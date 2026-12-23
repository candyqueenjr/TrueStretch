"""Test stretch (3.7.8), with a fake screen: the player answers with a picture, the desktop always goes back (also when
the window fails or VALORANT starts), the answer belongs to one screen and one size, black bars set the scaling again, a
size refused while the monitor drivers were on is asked for again, and the tour's scan findings land on the right row."""
import os
import sys
import tempfile
import types
from pathlib import Path

os.environ["APPDATA"] = tempfile.mkdtemp(prefix="ts-stretch-")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QEvent, Qt, QTimer                       # noqa: E402
from PySide6.QtGui import QKeyEvent                                 # noqa: E402
from PySide6.QtWidgets import QApplication                          # noqa: E402

app = QApplication([])
from truestretch import display, engine as eng, health, monitors    # noqa: E402
from truestretch.display import Mode                                # noqa: E402
from truestretch.ui import stretch_test, welcome                    # noqa: E402

fails = []


def check(c, t):
    print(("PASS " if c else "FAIL ") + t)
    c or fails.append(t)


class FakeEngine:
    def __init__(self):
        self.running, self.on, self.log = {}, False, []
        self.settings = types.SimpleNamespace(app={"confirm_seconds": 15})
        self.fail = None

    def stretch_now(self, gid, reason):
        if self.fail:
            raise eng.StretchError(self.fail)
        self.on = True
        return types.SimpleNamespace(mode=Mode(1440, 1080, 144))

    def native_mode(self, gid):
        return Mode(1920, 1080, 144)

    def is_stretched(self, gid=None):
        return self.on

    def revert_display(self, reason):
        self.on = False
        self.log.append("back")

    def repair_scaling(self, gid):
        self.log.append("repair")

    def remember_test(self, gid, answer):
        self.log.append(answer)


def play(engine, act):
    """Run the test and do `act(dialog)` once its window is open."""
    def go():
        act(app.activeModalWidget())
    QTimer.singleShot(50, go)
    return stretch_test.run(engine, "valorant")


e = FakeEngine()
r = play(e, lambda d: d.fills.click())
check(r.answer == "fills" and r.back and e.log == ["back", "fills"], "clicking the full picture: fills, desktop back")
e = FakeEngine()
r = play(e, lambda d: d.bars.click())
check(r.answer == "bars" and e.log == ["back", "repair", "bars"], "black bars: back first, then the scaling is set again")
e = FakeEngine()
r = play(e, lambda d: d.reject())
check(r.answer == "none" and "repair" not in e.log, "Esc / Switch back now is no answer, not 'black bars'")


def key(k):
    return QKeyEvent(QEvent.KeyPress, k, Qt.NoModifier)


def enter_then_time_out(d):
    app.sendEvent(d, key(Qt.Key_Return))
    enter_then_time_out.still_open = d.isVisible()
    d.remaining = 1
    d._tick()


r = play(FakeEngine(), enter_then_time_out)
check(enter_then_time_out.still_open and r.answer == "none", "Enter without looking answers nothing; the countdown ends it")
r = play(FakeEngine(), lambda d: app.sendEvent(d.fills, key(Qt.Key_Return)))
check(r.answer == "fills", "Enter on a picture picked with the keyboard counts")
e = FakeEngine()


def game_starts(d):
    e.on = False                    # the engine switched back: VALORANT is starting
    d._tick()


r = play(e, game_starts)
check(r.answer == "none" and r.back, "VALORANT starting during the test closes the window")
e = FakeEngine()
real = stretch_test.StretchTestDialog
stretch_test.StretchTestDialog = lambda *a: 1 / 0
try:
    stretch_test.run(e, "valorant")
    crashed = False
except ZeroDivisionError:
    crashed = True
stretch_test.StretchTestDialog = real
check(crashed and not e.on, "even when the window fails the desktop goes back")
e = FakeEngine(); e.fail = "No size"
check(stretch_test.run(e, "valorant").answer == "error" and not e.log, "no size on this screen: an error, nothing changed")
e.running["valorant"] = True
check(stretch_test.run(e, "valorant").answer == "running" and not e.on, "never while VALORANT is open")

# ---- the pictures --------------------------------------------------------------------------------------------------
full, bars = stretch_test.ScreenPicture(1.33), stretch_test.ScreenPicture(1.33, bars=True)


def edge(widget):
    c = widget.grab().toImage().pixelColor(14, 60)
    return c.red() + c.green() + c.blue()


check(edge(bars) == 0 and edge(full) > 100, "the black bars picture is black at the edge, the full one isn't")

# ---- the answer belongs to a screen and a size -----------------------------------------------------------------------
A = r"\\?\DISPLAY#AAA1111#5&111&0&UID100#{x}"
B = r"\\?\DISPLAY#BBB2222#5&222&0&UID200#{x}"


def screen(device, monitor):
    return types.SimpleNamespace(device=device, monitor=monitor)


s = eng.Engine.__new__(eng.Engine)
gs = {"width": 1440, "height": 1080}
s.gs, s.save = (lambda gid: gs), (lambda: None)
screens = [screen("D1", A), screen("D2", B)]
real_list, display.list_displays = display.list_displays, lambda: screens
s.display_for = lambda gid: screens[0]
test = lambda: eng.Engine.test_result(s, "v")
check(test() == "", "never tested")
s.remember_test("v", "none")
check(test() == "", "no answer is not remembered")
s.remember_test("v", "fills")
check(test() == "fills", "remembered")
screens[0].device, screens[1].device = "D2", "D1"
check(test() == "fills", "Windows renumbered the screens: still the same monitor")
s.display_for = lambda gid: screens[1]
check(test() == "", "the other screen isn't tested")
s.display_for = lambda gid: screens[0]
gs["height"] = 960
check(test() == "" and s._test_check("v") == [], "another size isn't tested")
gs["height"] = 1080
s.remember_test("v", "bars")
c = s._test_check("v")
check(len(c) == 1 and c[0].needs_player and c[0].ok is None, "black bars: a warning before Play, not a block")
gs["stretch_test"] = "damaged"
check(test() == "", "a damaged entry counts as not tested")
display.list_displays = real_list

# ---- monitor drivers turned off: sizes refused before are asked for again ----------------------------------------------
dev = types.SimpleNamespace(instance_id="X", disabled=False)
s._create_tried, s._resolved = {(1440, 1080, "D1")}, {"v": 1}
s.monitor_devices, s.notify = (lambda: [(None, dev)]), (lambda *a, **k: None)
s.changed = types.SimpleNamespace(emit=lambda: None)
real_set, real_ok = monitors.set_enabled, monitors.pnputil_supported
monitors.pnputil_supported = lambda: True
monitors.set_enabled = lambda *a: setattr(dev, "disabled", True) or 0
type(s).changed, keep = s.__dict__["changed"], eng.Engine.changed
s.set_monitor_drivers(False)
type(s).changed = keep
monitors.set_enabled, monitors.pnputil_supported = real_set, real_ok
check(not s._create_tried and not s._resolved, "after the monitor drivers change, a refused size is tried again")

# ---- scan findings -----------------------------------------------------------------------------------------------------
H = lambda k, st, fix=None: health.Health(k, "g", k, st, "", "Do" if fix else None, fix)
rows = [(welcome.OK, "x")] * 7
fixes, others = welcome.scan_findings(rows, [
    H("launcher", health.WARN), H("vanguard", health.WARN), H("security", health.WARN, print), H("omen", health.WARN, print),
    H("driver_nvidia", health.WARN, print), H("driver_intel", health.WARN, print), H("test", health.WARN),
    H("ram", health.GOOD)], "nvidia")
check(rows[0] == (welcome.WARN, "launcher") and rows[1][0] == welcome.OK, "a finding turns its own row into a warning")
check(fixes[6].key == "security" and fixes[3].key == "driver_nvidia", "the row offers the finding that has a fix")
check([o.key for o in others] == ["omen", "driver_intel"], "the rest gets its own line; the tour's own test isn't listed")

print("\n" + ("ALL PASSED" if not fails else f"{len(fails)} FAILED: " + "; ".join(fails)))
sys.exit(1 if fails else 0)
