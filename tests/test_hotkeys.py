"""Hotkeys (2.9.0): automatic fallback when another program holds a key, labels the window shows, the player's own
choice, and that nothing half-registered is left behind. Hardware-free: Windows' RegisterHotKey is a fake."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from truestretch import hotkeys as hk          # noqa: E402

fails = []


def check(c, t):
    print(("PASS " if c else "FAIL ") + t)
    c or fails.append(t)


class FakeWindows:
    """Keys held by 'other programs' are refused, like RegisterHotKey does."""

    def __init__(self, taken=()):
        self.taken = set(taken)        # {(mods, vk)}
        self.ours = {}                 # id -> (mods, vk)

    def register(self, hwnd, hid, mods, vk):
        key = (mods & ~hk.MOD_NOREPEAT, vk)
        if key in self.taken or key in self.ours.values() or hid in self.ours:
            return False
        self.ours[hid] = key
        return True

    def unregister(self, hwnd, hid):
        self.ours.pop(hid, None)


CA = hk.MOD_CONTROL | hk.MOD_ALT
CAS = CA | hk.MOD_SHIFT
CS = hk.MOD_CONTROL | hk.MOD_SHIFT
S = ord("S")

# Everything free: Ctrl+Alt as always.
w = FakeWindows()
keys = hk.Hotkeys(w.register, w.unregister)
st = keys.apply(1, "auto")
check(st.ok and st.active == "ctrl+alt" and not st.taken, "all free: Ctrl+Alt, nothing skipped")
check(sorted(w.ours.values()) == sorted([(CA, S), (CA, hk.VK_UP), (CA, hk.VK_DOWN)]), "the three keys are registered")
check(hk.label("toggle") == "Ctrl+Alt+S" and hk.label("more") == "Ctrl+Alt+↑" and hk.label("less") == "Ctrl+Alt+↓",
      "labels name the keys")
check("Automatic" not in st.summary() and "Ctrl+Alt+S switches" in st.summary(), "summary names the working keys")
check(hk.which(hk.BASE_ID) == "toggle" and hk.which(hk.BASE_ID + 2) == "less" and hk.which(hk.BASE_ID + 3) is None
      and hk.which(5) is None, "WM_HOTKEY ids map to actions; other ids are ignored")

# Ctrl+Alt+S held by a recording app: the whole set moves to Ctrl+Alt+Shift, by itself.
w = FakeWindows(taken={(CA, S)})
keys = hk.Hotkeys(w.register, w.unregister)
st = keys.apply(1, "auto")
check(st.ok and st.active == "ctrl+alt+shift" and st.taken == ("ctrl+alt",), "Ctrl+Alt+S taken: falls back to Ctrl+Alt+Shift")
check(sorted(w.ours.values()) == sorted([(CAS, S), (CAS, hk.VK_UP), (CAS, hk.VK_DOWN)]),
      "no half set left behind (Ctrl+Alt+Up/Down given back)")
check(hk.label("toggle") == "Ctrl+Alt+Shift+S", "labels follow the fallback")
check(st.fell_back and "Ctrl+Alt is already used by another program" in st.summary(), "summary says why")

# Both automatic sets taken: never Ctrl+Shift by itself; keep what works and say what doesn't.
w = FakeWindows(taken={(CA, S), (CAS, hk.VK_UP)})
keys = hk.Hotkeys(w.register, w.unregister)
st = keys.apply(1, "auto")
check(not st.ok and st.active == "ctrl+alt" and st.missing == ("toggle",), "nothing fully free: Ctrl+Alt without S")
check(all(m != CS for m, _ in w.ours.values()), "Ctrl+Shift is never taken automatically (it selects text elsewhere)")
check(len(w.ours) == 2 and "won't work" in st.summary() and "Ctrl+Alt+S" in st.summary(),
      "the free keys are kept and the missing one is named")

# The player's own choice is used as is.
w = FakeWindows()
keys = hk.Hotkeys(w.register, w.unregister)
st = keys.apply(1, "ctrl+shift")
check(st.ok and st.active == "ctrl+shift" and hk.label("more") == "Ctrl+Shift+↑", "chosen Ctrl+Shift is used")
st = keys.apply(1, "ctrl+alt")
check(st.ok and sorted(w.ours.values()) == sorted([(CA, S), (CA, hk.VK_UP), (CA, hk.VK_DOWN)]),
      "changing the choice gives the old keys back first")
w.taken.add((CA, hk.VK_DOWN))
st = keys.apply(1, "ctrl+alt")
check(not st.ok and st.missing == ("less",) and st.active == "ctrl+alt",
      "a chosen set is not swapped for another; the missing key is reported")
keys.release()
check(not w.ours, "release() gives every key back")

# A broken unregister doesn't stop release.
keys = hk.Hotkeys(w.register, lambda h, i: (_ for _ in ()).throw(OSError("gone")))
keys.apply(1, "ctrl+alt+shift")
keys.release()
check(True, "release survives an unregister error")
check([k for k, _ in hk.CHOICES] == ["auto", "ctrl+alt", "ctrl+alt+shift", "ctrl+shift"], "Settings choices")
check(hk.set_name("ctrl+alt+shift") == "Ctrl+Alt+Shift" and hk.set_name("x") == "Ctrl+Alt", "set names")
check(hk.order("nonsense") == hk.AUTO_ORDER, "an unknown saved choice behaves like Automatic")

print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
