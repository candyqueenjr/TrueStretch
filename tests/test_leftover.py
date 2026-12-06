"""The 2026-12-06 bug, replayed with a fake screen (nothing on this PC changes):
1. adding a custom 1080 x 1080 resolution left the desktop at 1080 x 1080 and putting it back failed silently;
2. Play started VALORANT on that stretched desktop;
3. Test stretch remembered 1080 x 1080 as "normal", and the switch back SAVED it as Windows' resolution.
Each step is now guarded: the desktop is always put back, a leftover stretch is fixed before launch / at start /
after the game closes, a stretched size is never "previous", and nothing can save a stretched size in Windows."""
import os
import sys
import tempfile
import types
from pathlib import Path

os.environ["APPDATA"] = tempfile.mkdtemp(prefix="ts-leftover-")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from truestretch import display, displayconfig, engine as eng, settings          # noqa: E402
from truestretch.display import Mode                                                # noqa: E402

fails = []


def check(c, t):
    print(("PASS " if c else "FAIL ") + t)
    c or fails.append(t)


DEV = r"\\.\DISPLAY1"
NATIVE = (1920, 1080)

# ---- what counts as stretched ---------------------------------------------------------------------------------------
check(display.is_stretch_like((1080, 1080), NATIVE) and display.is_stretch_like((1440, 1080), NATIVE)
      and display.is_stretch_like((1280, 960), NATIVE), "1080×1080, 1440×1080 and 1280×960 are stretched sizes")
check(not display.is_stretch_like((1920, 1080), NATIVE) and not display.is_stretch_like((1600, 900), NATIVE)
      and not display.is_stretch_like((2560, 1440), NATIVE), "native, 1600×900 (same shape) and bigger sizes are not")


class Screen:
    """A fake display: current mode, Windows' saved mode, which modes the driver refuses."""

    def __init__(self, current, saved, refuse=()):
        self.current, self.saved, self.refuse, self.calls = current, saved, set(refuse), []

    def install(self):
        self.real = {n: getattr(display, n) for n in ("current_mode", "saved_mode", "native_size", "_available_modes",
                                                      "available_modes")}
        display.current_mode = lambda device=None: self.current
        display.saved_mode = lambda device=None: self.saved
        display.native_size = lambda device=None: NATIVE
        modes = [Mode(1920, 1080, 75), Mode(1920, 1080, 60), Mode(1080, 1080, 75), Mode(1440, 1080, 75)]
        display._available_modes = lambda device=None: modes
        display.available_modes = lambda device=None: modes
        self.real_cds = display.user32.ChangeDisplaySettingsExW
        display.user32 = types.SimpleNamespace(ChangeDisplaySettingsExW=self.cds,
                                               EnumDisplaySettingsW=self.real_user32.EnumDisplaySettingsW)
        return self

    real_user32 = display.user32

    def cds(self, device, dm_ref, hwnd, flags, param):
        dm = dm_ref._obj
        mode = Mode(dm.dmPelsWidth, dm.dmPelsHeight, dm.dmDisplayFrequency)
        if mode in self.refuse:
            return -2                                     # DISP_CHANGE_BADMODE
        if flags == display.CDS_TEST:
            return 0
        self.calls.append((mode, bool(flags & display.CDS_UPDATEREGISTRY)))
        self.current = mode
        if flags & display.CDS_UPDATEREGISTRY:
            self.saved = mode
        return 0

    def remove(self):
        for n, fn in self.real.items():
            setattr(display, n, fn)
        display.user32 = self.real_user32


def stub_engine():
    s = types.SimpleNamespace(running={}, messages=[], changed=types.SimpleNamespace(emit=lambda: 0))
    s.state = settings.SessionState()
    s.state.clear()
    s.notify = lambda level, text, **k: s.messages.append((level, text))
    s.is_launching = lambda gid: False
    s.display_for = lambda gid: types.SimpleNamespace(device=DEV)
    s.gs = lambda gid: {"normal": "previous"}
    for name in ("leftover_stretch", "fix_leftover_stretch", "_put_back", "_revert_target"):
        setattr(s, name, types.MethodType(getattr(eng.Engine, name), s))
    s._stretch_like = eng.Engine._stretch_like
    return s


# ---- nothing can save a stretched size in Windows ---------------------------------------------------------------------
scr = Screen(Mode(1920, 1080, 75), Mode(1920, 1080, 75)).install()
try:
    display.set_mode(Mode(1080, 1080, 75), DEV, persist=True)
    check(scr.calls == [(Mode(1080, 1080, 75), False)] and scr.saved == Mode(1920, 1080, 75),
          "set_mode(persist=True) with a stretched size switches but does NOT save it in Windows")
    display.set_mode(Mode(1920, 1080, 75), DEV, persist=True)
    check(scr.saved == Mode(1920, 1080, 75) and scr.calls[-1] == (Mode(1920, 1080, 75), True),
          "the normal resolution is still saved as before")
finally:
    scr.remove()

captured = {}
orig = (displayconfig.user32, displayconfig._query, displayconfig._info)


class _P:
    def __init__(self):
        self.sourceInfo = types.SimpleNamespace(adapterId=0, id=0)
        self.targetInfo = types.SimpleNamespace(scaling=1)


def _fake_info(obj, kind, adapter, ident):
    obj.viewGdiDeviceName = DEV
    return True


scr = Screen(Mode(1080, 1080, 75), Mode(1920, 1080, 75)).install()
try:
    displayconfig.user32 = types.SimpleNamespace(SetDisplayConfig=lambda n, p, nm, m, fl: captured.update(flags=fl) or 0)
    displayconfig._query = lambda: ([_P()], [], 1, 0)
    displayconfig._info = _fake_info
    displayconfig.set_scaling(DEV, displayconfig.SCALING_STRETCHED)          # save=True asked for
    check(not captured["flags"] & displayconfig.SDC_SAVE_TO_DATABASE,
          "scaling change while the screen is stretched: not saved (it would save the stretched size)")
finally:
    displayconfig.user32, displayconfig._query, displayconfig._info = orig
    scr.remove()

# ---- the morning of 2026-12-06: desktop AND Windows' saved resolution left at 1080 × 1080 -------------------------------
scr = Screen(Mode(1080, 1080, 75), Mode(1080, 1080, 75), refuse={Mode(1920, 1080, 75)}).install()
try:
    s = stub_engine()
    fixed = s.fix_leftover_stretch("valorant", "test")
    check(fixed and scr.current.size == NATIVE and scr.saved.size == NATIVE,
          f"leftover stretch fixed: desktop and saved resolution back to 1920 × 1080 (75 Hz refused -> {scr.current})")
    check(any(level == "warning" and "1080 × 1080" in text for level, text in s.messages), "...and the player is told")
    scr.current = scr.saved = Mode(1080, 1080, 75)
    s.running = {"valorant": True}
    check(not s.fix_leftover_stretch("valorant") and scr.current.size == (1080, 1080),
          "never while VALORANT runs (then the stretch is TrueStretch's own job)")
    s.running = {}
    s.state.mark_stretched("valorant", DEV, Mode(1920, 1080, 75), Mode(1080, 1080, 75))
    check(not s.fix_leftover_stretch("valorant"), "never when TrueStretch itself has the stretch on record")
    s.state.clear()

    # a stretched size is never the size to go back to
    s.state.mark_stretched("valorant", DEV, Mode(1080, 1080, 75), Mode(1440, 1080, 75))
    target = s._revert_target("valorant", DEV)
    check(target.size == NATIVE, f"Test stretch from a stretched desktop goes back to 1920 × 1080, not 1080 × 1080 ({target})")
    s.state.clear()

    # adding a custom resolution: the desktop is put back even when the old mode is refused
    scr.current, scr.saved = Mode(1080, 1080, 75), Mode(1920, 1080, 75)     # the driver switched; Windows' saved is fine
    s._put_back(DEV, Mode(1920, 1080, 75))
    check(scr.current.size == NATIVE and scr.saved.size == NATIVE and not scr.calls[-1][1],
          f"after adding the custom size the desktop goes back to native, without saving anything ({scr.current})")

    # only Windows' saved resolution is stretched (the desktop looks fine now, but a restart would stretch it)
    scr.current, scr.saved = Mode(1920, 1080, 75), Mode(1080, 1080, 75)
    check(s.fix_leftover_stretch("valorant") and scr.saved.size == NATIVE,
          "a stretched size saved in Windows is fixed even when the desktop looks normal")
    check(not s.fix_leftover_stretch("valorant"), "nothing to do when everything is normal")
finally:
    scr.remove()
    settings.SessionState().clear()

print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED")
sys.exit(1 if fails else 0)
