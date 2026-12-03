"""Laptop Play Mode (2.10.0): the power mode is raised only while the game runs and only while plugged in, the
player's own mode comes back (also after a crash, also when the charger was out at that moment), a mode the player
picked by hand is left alone, battery warnings are said once, and every screen is matched to its graphics chip.
Hardware-free (Windows' power calls are fakes, files in a temporary folder) plus one real round trip of the power
mode on PCs that have the slider and are plugged in - put back exactly as it was."""
import os
import sys
import tempfile
from pathlib import Path

os.environ["APPDATA"] = tempfile.mkdtemp(prefix="ts-playmode-")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from truestretch import playmode as pm                      # noqa: E402
from truestretch.display import Display                     # noqa: E402
from truestretch.pcinfo import Gpu                          # noqa: E402

fails = []


def check(c, t):
    print(("PASS " if c else "FAIL ") + t)
    c or fails.append(t)


BALANCED = "00000000-0000-0000-0000-000000000000"
BETTER = "3af9b8d9-7c97-431d-ad78-34a8bfea439f"
TMP = Path(tempfile.mkdtemp(prefix="ts-playmode-files-"))


class FakeWindows:
    """One power mode per power source, like Windows keeps them; set changes the one in use."""

    def __init__(self, ac=BALANCED, dc=BALANCED, on_battery=False, laptop=True, fast=False, broken=False):
        self.modes = {"ac": ac, "dc": dc}
        self.on_battery, self.laptop, self.fast, self.broken = on_battery, laptop, fast, broken
        self.sets = []

    def src(self):
        return "dc" if self.on_battery else "ac"

    def get(self):
        if self.broken:
            raise OSError("no slider")
        return self.modes[self.src()]

    def put(self, guid):
        if self.broken:
            raise OSError("no slider")
        self.modes[self.src()] = guid
        self.sets.append((self.src(), guid))

    def power(self):
        return pm.Power(self.laptop, self.on_battery, 80, None, False)


def make(win, name="playmode.json"):
    path = TMP / name
    return pm.PlayMode(get=win.get, put=win.put, power=win.power, fast=lambda: win.fast, path=path), path


# ---- raise while the game runs, back afterwards -------------------------------
win = FakeWindows()
mode, path = make(win, "a.json")
check(mode.tick(False) is None and not win.sets and not path.exists(), "game closed: nothing is touched")
check(mode.tick(True) == "raised" and win.modes["ac"] == pm.BEST, "game starts: power mode goes to Best performance")
check(path.exists() and pm.read_saved(path)["ac"] == BALANCED, "the mode from before is on disk")
check(mode.active and mode.previous == BALANCED, "…and known to the window")
check(mode.tick(True) is None and len(win.sets) == 1, "raised once, not on every tick")
check(mode.tick(False) == "restored" and win.modes["ac"] == BALANCED, "game closes: the player's mode is back")
check(not path.exists() and not mode.active, "nothing left on disk afterwards")
check(win.modes["dc"] == BALANCED, "the battery mode was never changed")

# ---- nothing to raise ----------------------------------------------------------
win = FakeWindows(ac=pm.BEST)
mode, path = make(win, "b.json")
check(mode.tick(True) is None and mode.why_not == "already" and not win.sets and not path.exists(),
      "already on Best performance: nothing changed, nothing to undo later")
win = FakeWindows(fast=True)
mode, path = make(win, "c.json")
check(mode.tick(True) is None and mode.why_not == "plan" and not win.sets, "High performance plan: left alone")
win = FakeWindows(on_battery=True)
mode, path = make(win, "d.json")
check(mode.tick(True) is None and mode.why_not == "battery" and not win.sets, "on battery: battery values untouched")
win.on_battery = False
check(mode.tick(True) == "raised" and win.sets == [("ac", pm.BEST)], "charger plugged in mid-game: raised then")

# ---- charger out when the game closes ------------------------------------------
win.on_battery = True
check(mode.tick(False) is None and mode.active and path.exists(),
      "game closed on battery: the plugged-in mode can't be set yet, so it waits")
check(win.modes == {"ac": pm.BEST, "dc": BALANCED}, "the battery mode still isn't touched while waiting")
win.on_battery = False
check(mode.tick(False) == "restored" and win.modes["ac"] == BALANCED and not path.exists(),
      "charger back: the plugged-in mode returns to the player's own")

# ---- the player moves the slider while playing ----------------------------------
win = FakeWindows()
mode, path = make(win, "e.json")
mode.tick(True)
win.modes["ac"] = BETTER
check(mode.tick(False) == "restored" and win.modes["ac"] == BETTER and not path.exists(),
      "a mode picked by hand during the game is left alone")

# ---- crash: the next start (or the guard) puts it back ---------------------------
win = FakeWindows()
mode, path = make(win, "f.json")
mode.tick(True)
again, _ = make(win, "f.json")                       # TrueStretch starts again, the game is gone
check(again.active and again.tick(False) == "restored" and win.modes["ac"] == BALANCED,
      "after a crash the next start puts the power mode back")
mode, path = make(win, "g.json")
mode.tick(True)
check(not pm.restore_saved(only_owner=-5, get=win.get, put=win.put, power=win.power, path=path)
      and win.modes["ac"] == pm.BEST, "the guard ignores a change made by another TrueStretch")
check(pm.restore_saved(only_owner=os.getpid(), get=win.get, put=win.put, power=win.power, path=path)
      and win.modes["ac"] == BALANCED and not path.exists(), "the guard puts back its own TrueStretch's change")
check(not pm.restore_saved(get=win.get, put=win.put, power=win.power, path=path), "nothing saved: nothing to do")

# ---- Windows refuses / damaged file ----------------------------------------------
win = FakeWindows(broken=True)
mode, path = make(win, "h.json")
check(mode.tick(True) == "failed" and mode.failed and not mode.active and not path.exists(),
      "Windows without the slider: reported once, nothing saved")
check(mode.tick(True) is None, "…and not tried again every two seconds")
bad = TMP / "bad.json"
for text in ("{not json", '["list"]', '{"ac": 5}', '{"ac": "not-a-guid"}'):
    bad.write_text(text, encoding="utf-8")
    check(pm.read_saved(bad) == {}, f"damaged playmode.json is ignored: {text}")
win = FakeWindows()
mode, path = make(win, "i.json")
mode.tick(True)
win.broken = True
check(mode.tick(False) is None and mode.active and path.exists(), "putting back failed: kept for the next try")
win.broken = False
check(mode.tick(False) == "restored" and win.modes["ac"] == BALANCED, "…and the next try works")

# ---- battery warnings --------------------------------------------------------------
P = pm.Power
watch = pm.BatteryWatch()
check(watch.events(P(True, False, 90), False) == [], "game not running: silence")
check(watch.events(P(False), True) == [], "desktop PC: silence")
check(watch.events(P(True, False, 90), True) == [], "started plugged in: silence")
ev = watch.events(P(True, True, 88, 95), True)
check(len(ev) == 1 and ev[0][0] == "warning" and "Charger unplugged (88%)" in ev[0][1], "charger pulled: said once")
check(watch.events(P(True, True, 87, 90), True) == [], "…and not again on the next reading")
ev = watch.events(P(True, True, 20, 25), True)
check(len(ev) == 1 and "Battery at 20% (about 25 min left)" in ev[0][1], "battery low: said with the time left")
check(watch.events(P(True, True, 18, 20), True) == [], "…once")
ev = watch.events(P(True, False, 19), True)
check(len(ev) == 1 and ev[0][0] == "success" and "Charger connected" in ev[0][1], "charger back: said")
ev = watch.events(P(True, True, 19, 20), True)
check(len(ev) == 2 and "unplugged" in ev[0][1] and "Battery at 19%" in ev[1][1],
      "pulled again while low: both the unplug and the low warning")
watch = pm.BatteryWatch()
ev = watch.events(P(True, True, 54), True)
check(len(ev) == 1 and "starting on battery (54%)" in ev[0][1], "game started on battery: said at once")
ev = watch.events(P(True, True, 53, None, True), True)
check(len(ev) == 1 and "battery saver is on" in ev[0][1], "battery saver switched on: said once")
check(watch.events(P(True, True, 52, None, True), True) == [], "…once")
watch.events(P(True, True, 52), False)
check(watch.was_battery is None, "game closed: the next session starts fresh")
ev = pm.BatteryWatch().events(P(True, True, 15, 12, True), True)
check(len(ev) == 2 and "battery saver is on now" in ev[1][1] and not any("saver is on —" in t for _, t in ev),
      "low with battery saver: one sentence covers both")

check(pm.time_left(25) == "about 25 min" and pm.time_left(83) == "about 1 h 20 min"
      and pm.time_left(120) == "about 2 h" and pm.time_left(None) == "" and pm.time_left(0) == "", "time left in words")
check(pm.battery_text(P(False)) == "Desktop PC — always on mains power", "desktop wording")
check(pm.battery_text(P(True, False, 87)) == "Plugged in · battery 87%", "plugged-in wording")
check(pm.battery_text(P(True, True, 54, 80)) == "On battery · 54% · about 1 h 20 min left", "battery wording")
check(pm.battery_text(P(True, True, None)) == "On battery · level unknown", "unknown level isn't shown as a number")

# ---- screens -------------------------------------------------------------------------
NV = Gpu("NVIDIA GeForce RTX 4060 Laptop GPU", "nvidia", "1", None, 8)
INTEL = Gpu("Intel Iris Xe Graphics", "intel", "1", None, None)
AMD = Gpu("AMD Radeon RX 7600S", "amd", "1", None, 8)
panel = Display(r"\\.\DISPLAY1", "Intel Iris Xe Graphics", True, 1, "Built-in screen", "Built-in screen", True)
hdmi_nv = Display(r"\\.\DISPLAY2", "NVIDIA GeForce RTX 4060 Laptop GPU", False, 2, "Example 27", "HDMI")
hdmi_intel = Display(r"\\.\DISPLAY2", "Intel Iris Xe Graphics", False, 2, "Example 27", "HDMI")
panel_nv = Display(r"\\.\DISPLAY1", "NVIDIA GeForce RTX 4060 Laptop GPU", True, 1, "Built-in screen",
                   "Built-in screen", True)

check(pm.screens([panel], [NV], panel.device) == [] and pm.screens([panel], [INTEL], panel.device) == [],
      "one graphics card: nothing to say")
check(pm.fast_vendors([NV, INTEL]) == {"nvidia"} and pm.fast_vendors([AMD, INTEL]) == {"amd"}
      and pm.fast_vendors([AMD, AMD]) == set() and pm.fast_vendors([NV, AMD]) == {"nvidia"}, "which card is the fast one")
notes = pm.screens([panel], [NV, INTEL], panel.device)
check(len(notes) == 1 and notes[0].level == "info" and notes[0].plays and "Normal for laptops" in notes[0].detail
      and "NVIDIA GeForce RTX 4060" in notes[0].detail and "Laptop GPU" not in notes[0].detail,
      "laptop screen on the built-in chip: normal, not a warning")
check(pm.screens_summary(notes)[0] == "info", "…and the summary agrees")
notes = pm.screens([panel, hdmi_nv], [NV, INTEL], panel.device)
check([n.level for n in notes] == ["info", "good"] and notes[1].faster and "play here" in notes[1].detail
      and not notes[0].faster, "external screen wired to the card while playing on the laptop screen: offered")
check(pm.screens_summary(notes)[0] == "info" and "fastest there" in pm.screens_summary(notes)[1], "summary names it")
notes = pm.screens([panel, hdmi_nv], [NV, INTEL], hdmi_nv.device)
check(notes[1].plays and not notes[1].faster and pm.screens_summary(notes)[0] == "good",
      "already playing on the screen wired to the card: all good")
notes = pm.screens([panel, hdmi_intel], [NV, INTEL], hdmi_intel.device)
check(notes[1].level == "warn" and "other video port" in notes[1].detail and pm.screens_summary(notes)[0] == "warn",
      "external screen through the built-in chip: warning with what to try")
notes = pm.screens([hdmi_intel], [NV, INTEL], hdmi_intel.device, laptop=False)
check(notes[0].level == "warn" and "motherboard" in notes[0].headline and "port on the graphics card" in notes[0].detail,
      "desktop PC with the monitor in the motherboard port: said plainly")
notes = pm.screens([panel_nv, hdmi_nv], [NV, INTEL], panel_nv.device)
check(all(n.level == "good" for n in notes) and not any(n.faster for n in notes),
      "both screens on the card: nothing to switch")
check(pm.screens([], [NV, INTEL]) == [] and pm.screens_summary([]) == ("good", ""), "no screens read: no card")

# ---- VALORANT's own battery limit ----------------------------------------------------
ini = TMP / "RiotUserSettings.ini"
ini.write_text("[Settings]\nEAresBoolSettingName::LimitFramerateOnBattery=False\n", encoding="utf-8")
check(pm.battery_limit(ini) is False, "battery limit off is read")
ini.write_text("[Settings]\nEAresBoolSettingName::LimitFramerateOnBattery=True\n", encoding="utf-8")
check(pm.battery_limit(ini) is True, "battery limit on is read")
ini.write_text("[Settings]\nEAresIntSettingName::Other=1\n", encoding="utf-8")
check(pm.battery_limit(ini) is None and pm.battery_limit(TMP / "missing.ini") is None,
      "never touched or no file: game default, not a guess")

# ---- the real power mode, there and back -----------------------------------------------
p = pm.power()
check(isinstance(p.laptop, bool) and (p.percent is None or 0 <= p.percent <= 100), "the real power source can be read")
try:
    before = pm.overlay_get()
except OSError as exc:
    before = None
    print(f"INFO  no power mode slider here ({exc}) - real round trip skipped")
if before is not None and (p.on_battery or pm.fast_plan() or "--ci" in sys.argv or os.environ.get("CI")):
    print("INFO  on battery, a fixed power plan or CI - real round trip skipped")
elif before is not None:
    start = BALANCED if before.lower() == pm.BEST else before
    try:
        pm.overlay_set(start)
        real = pm.PlayMode(path=TMP / "real.json")
        check(real.tick(True) == "raised" and pm.overlay_get().lower() == pm.BEST,
              f"REAL: {pm.mode_name(start)} -> Best performance while the game runs")
        check(real.tick(False) == "restored" and pm.overlay_get().lower() == start.lower(),
              f"REAL: back to {pm.mode_name(start)} when it closes")
    finally:
        pm.overlay_set(before)
    check(pm.overlay_get().lower() == before.lower(), "REAL: this PC's power mode is exactly as before")

print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED")
sys.exit(1 if fails else 0)
