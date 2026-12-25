"""Optimize Max since 3.8.2: settings that changed back (noticed, told once, set again, left alone), undo data that covers
a second power plan and a new account, one before / after calculation for every page, and the first card (score now → after,
one line per group). Hardware-free: example settings only, nothing on the PC is read or changed."""
import os
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

os.environ["APPDATA"] = tempfile.mkdtemp(prefix="ts-board-")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import demo                                                     # noqa: E402
from truestretch import health, history, powerplan              # noqa: E402
from truestretch import optimizer as opt                        # noqa: E402
from truestretch import optimizer_more as more                  # noqa: E402
from truestretch.optimizer import DONE, IMPROVE, Item, Optimizer   # noqa: E402

fails = []


def check(c, t):
    print(("PASS " if c else "FAIL ") + t)
    c or fails.append(t)


class FakeEngine:
    pc = object()


pc_value = {"a": "On", "b": "5%", "r": "Off"}         # what the pretend PC has right now
START = dict(pc_value)
WANT = {"a": "Off", "b": "100%", "r": "On"}


def fake_steps(_pc):
    def row(k, restart=False):
        ok = pc_value[k] == WANT[k]
        return Item(k, "Windows", f"Setting {k}", "", pc_value[k], WANT[k], DONE if ok else IMPROVE, "More FPS", 2,
                    restart=restart, _apply=lambda: pc_value.__setitem__(k, WANT[k]), _snapshot=lambda v=pc_value[k]: v,
                    _restore=lambda d: pc_value.__setitem__(k, d))
    return [("all", lambda: [row("a"), row("b"), row("r", restart=True)])]


real_boot = opt.boot_time
opt.boot_time = lambda: datetime.now() - timedelta(days=1)
o = Optimizer(FakeEngine())
o.steps = fake_steps
o.scan()
check(o.went_back() == [] and not opt.UNDO_FILE.exists(), "nothing was ever set: nothing changed back, no file written")
o.apply(["a", "b"])
check(all(o._undo_data()[k]["held"] for k in "ab") and o.went_back() == [], "after Optimize both are noted as in place")

pc_value["a"] = "On"                                  # what a Windows update does
o.scan()
check([i.id for i in o.went_back()] == ["a"], "a setting that an update put back is found")
row = health.optimizer_row(o, "g")
check(row.status == health.WARN and "1 FPS setting changed back" == row.title, f"My PC says so ({row.title})")
o.apply(["a"])
check(pc_value["a"] == "Off" and o.went_back() == [], "set again: nothing left")
check(o._undo_data()["a"]["data"] == "On" and o._undo_data()["a"]["from"] == "On", "the first original is still the original")

pc_value.update(a="On", b="50%")
o.scan()
o.leave(["a"])
check([i.id for i in o.went_back()] == ["b"] and o.left_ids() == {"a"}, "Leave them: that one is not reported again")
check(o.went_back()[0].current == "50%", "a third value (not the old one) counts too")
o.apply(["a", "b"])
check(not o.left_ids(), "setting it again ends the exception")
o.undo()
check(pc_value == START and o.changed_ids() == set(), "Undo puts the exact values from before back")

# a change that never worked is not "changed back"
real_steps = o.steps


def stubborn(pc):
    items = real_steps(pc)[0][1]()
    items[0]._apply = lambda: None                    # accepted by Windows, but nothing changes
    return [("all", lambda: items)]


o.steps = stubborn
o.scan()
res = o.apply(["a"])
check(res[0][1] is False and o.went_back() == [], "a change Windows never took is a failure, not a change back")
o.steps = real_steps
o.undo()

# a setting that needs a restart: due again when it is set again
o.scan()
o.apply(["r"])
check(o.restart_pending() == ["Setting r"], "first time: a restart is due")
data = o._undo_data()
data["r"]["time"] = (datetime.now() - timedelta(days=5)).isoformat(timespec="seconds")
o._save_undo(data)
check(o.restart_pending() == [], "Windows has restarted since: nothing due")
pc_value["r"] = "Off"
o.scan()
check([i.id for i in o.went_back()] == ["r"], "it changed back")
o.apply(["r"])
check(o.restart_pending() == ["Setting r"], "set again: the restart is due once more (was never said until 3.8.2)")
o.undo()
opt.boot_time = real_boot

# another recommendation is not a change back
o.scan()
o.apply(["b"])
WANT["b"] = "90%"
o.scan()
check(o.went_back() == [], "a new target (another screen, a new version) is a to-do, not a change back")
WANT["b"] = "100%"
o.undo()

# VALORANT files: an account that is new since then
files = Item("val", "VALORANT files", "Shadows", "", "Medium", "Low", IMPROVE, level=2, _apply=lambda: None, off={"new.ini"})
o.items = [files]
o._save_undo({"val": {"held": True, "to": "Low", "from": "Medium", "data": {"old.ini": {"k": "2"}}}})
check(o.went_back() == [], "only a new account differs: nothing changed back")
files.off = {"old.ini", "new.ini"}
check(o.went_back() == [files], "the account from before differs: it changed back")
files.blocked = "Close VALORANT first"
check(o.went_back() == [], "nothing is reported that can't be set right now")
check(opt._both({"old.ini": 1}, {"old.ini": 9, "new.ini": 2}) == {"old.ini": 1, "new.ini": 2},
      "undo data: first originals win, new accounts join")

# a laptop: the power mode plugged in and the one on battery are two settings
from truestretch import playmode                                # noqa: E402
real_power, source = playmode.power, playmode.Power(True, False, 80)
playmode.power = lambda: source
try:
    mode = Item("power", "Windows", "Power mode", "", "Best performance", "Best performance", DONE, _apply=lambda: None)
    o.items = [mode]
    o._save_undo({"power": {"to": "Best performance", "from": "Balanced", "data": "x"}})
    o._note_held()
    mode.state, mode.current = IMPROVE, "Balanced"
    check(o.went_back() == [mode], "plugged in as before and lower: it changed back")
    source = playmode.Power(True, True, 80)
    check(o.went_back() == [], "the charger is out: that is Windows' other mode, not a change back")
finally:
    playmode.power = real_power

# power plans: set again on another plan, undo writes both
writes = []
real_write = powerplan.write_ac
powerplan.write_ac = lambda sub, setting, value, scheme=None: writes.append((scheme, value))
try:
    first = {"scheme": "A", "value": 5}
    both = more._power_merge(first, {"scheme": "B", "value": 10})
    check(more._power_merge(both, {"scheme": "B", "value": 100}) == both and more._power_merge(first, {"scheme": "A", "value": 100}) == first,
          "a plan whose original is known is never overwritten")
    more._power_restore("s", "x", both)
    check(sorted(writes) == [("A", 5), ("B", 10)], f"Undo puts both plans back ({writes})")
    check(more._power_merge(5, {"scheme": "B", "value": 1}) == 5, "undo entries of old versions stay as they are")

    def gone(sub, setting, value, scheme=None):
        if scheme == "B":
            raise OSError("plan deleted")
        writes.append((scheme, value))
    writes.clear()
    powerplan.write_ac = gone
    more._power_restore("s", "x", both)
    check(writes == [("A", 5)], "a plan that was deleted doesn't stop the other one")
finally:
    powerplan.write_ac = real_write

# ---- before / after: one calculation --------------------------------------------------------------------------
ba = history.before_after(demo.matches())
check(len(ba["off"]) == len(ba["on"]) == 10 and ba["switched"] and 0.11 < ba["change"] < 0.15, "10 matches on each side, +13 %")
check(history.verdict(ba)[0] == "more", "a gain is called a gain")
check(history.before_after([]) is None, "no matches: nothing")
only = history.before_after(demo.matches(6, 6))
check(only["after"] is None and only["change"] is None and history.verdict(only)[0] == "play", "no match since: play one")
check(history.verdict(history.before_after(demo.matches(6, 0)))[0] == "alone", "no match from before: said so")
check(history.verdict(history.before_after(demo.matches(gain=2)))[0] == "same", "1 % is called the same, not a gain")
check(history.verdict(history.before_after(demo.matches(gain=-30)))[0] == "less", "a loss is called a loss")
short = [dict(r, minutes=0.3) for r in demo.matches()]
check(history.before_after(short)["change"] is None, "a few seconds of play are no comparison")
capped = history.before_after([dict(r, limit="cap" if r["optimized"] else "cpu") for r in demo.matches()])
check(history.verdict(capped)[0] == "capped", "at the player's own FPS limit no percentage is claimed")
mixed = demo.matches()
mixed[2]["optimized"] = True
check(not history.before_after(mixed)["switched"], "switched on, off and on again is no clean before / after")

# ---- the card ------------------------------------------------------------------------------------------------
from PySide6.QtCore import QEvent, QPointF, Qt                    # noqa: E402
from PySide6.QtGui import QKeyEvent, QMouseEvent                  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel                # noqa: E402

app = QApplication([])
from truestretch.ui import theme                                 # noqa: E402
from truestretch.ui.fps_chart import FpsChart                    # noqa: E402
from truestretch.ui.optimize_board import GroupLine, ScorePanel, groups, summary   # noqa: E402
from truestretch.ui.optimize_page import ChangesDialog, OptimizePage   # noqa: E402
from PySide6.QtCore import QObject, Signal                        # noqa: E402

theme.load_fonts()
app.setStyleSheet(theme.stylesheet())


class PageEngine(QObject):
    history_changed = Signal()

    class settings:
        app = {}
        saved = 0

        @classmethod
        def save(cls):
            cls.saved += 1

    running, pc, info, games = {}, None, {}, {}

    def notify(self, level, text):
        said.append((level, text))


class Window:
    def __init__(self):
        self.told, self.went = [], []

    def tell_back(self, n):
        self.told.append(n)

    def navigate(self, key):
        self.went.append(key)

    def show_game(self, gid, tab):
        self.went.append((gid, tab))


def pump(s=0.05):
    end = time.time() + s
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


said = []
opt.UNDO_FILE.unlink(missing_ok=True)
engine, window = PageEngine(), Window()
page = OptimizePage(engine, window)
page._scanned = True                                 # never the real scan
check(page.score.words() == "Score: not checked yet" and page.btn_apply.isEnabled() is False, "before the first check: no number, no button")
page.resize(1280, 800)
page.show()
demo.optimize(page)
pump()
check(page.headline.text() == "9 settings hold VALORANT back", page.headline.text())
check(page.score.now < 100 and page.score.after == 100 and page.btn_apply.text() == "Optimize (9)", page.score.words())
check(list(page.lines) == ["Windows", "Windows power", "Startup apps", "Mouse", "Graphics card", "game", "right"]
      or set(page.lines) == {"Windows", "Windows power", "Startup apps", "Mouse", "Graphics card", "game", "right"},
      f"one line per group ({list(page.lines)})")
check(page.bar.isHidden() and not page.rows, "the long list is folded")
check(page.btn_changes.isHidden() and not page.undo_hint.isHidden(), "nothing changed yet: only the promise that it can be undone")

line = page.lines["Windows"]
line.check.click()
pump()
check(page.btn_apply.text() == "Optimize (6)" and page.score.after < 100, "a group unticked: button and score follow")
line.check.click()
check(page.btn_apply.text() == "Optimize (9)", "and ticked again")
page.select("game_dvr", False)
check(line.check.checkState() == Qt.PartiallyChecked, "one setting left out: the group is half ticked")
line.check.click()
check(line.check.checkState() == Qt.Checked and "game_dvr" in page.selected, "a click on a half-ticked group ticks all of it")

pos = QPointF(300, 20)
line.head.mouseReleaseEvent(QMouseEvent(QEvent.MouseButtonRelease, pos, line.head.mapToGlobal(pos), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
pump()
check([r.item.id for r in page.rows] == ["flip_model", "power", "game_dvr"], "a click opens the settings of the group, biggest first")
page.rows[0].check.click()
check(page.btn_apply.text() == "Optimize (8)", "ticks inside a group count")
page.show_item("flip_model")
pump()
twice = [r for r in page.rows if r.item.id == "flip_model"]
check(len(twice) == 2 and not any(r.check.isChecked() for r in twice), "the same setting in the full list has the same tick")
twice[0].check.click()
check(all(r.check.isChecked() for r in twice), "and both follow a click")
head = page.lines["Windows"].head
head.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Return, Qt.NoModifier))
check("Windows" not in page.open, "Enter closes a group")
page.go("power"), page.go("matches")
check(window.went == [("valorant", "power"), "matches"], "rows lead to the part they talk about")

# changed back
demo.optimize(page, "back")
pump()
check(page.headline.text() == "3 settings changed back" and page.btn_apply.text() == "Set again (3)", page.headline.text())
check(not page.btn_leave.isHidden() and "back" in page.lines, "with a way to leave them")
check(not page.proof.isHidden() and "+13%" in page.chart.words(), f"your own FPS before and after ({page.chart.words()})")
dialog = ChangesDialog(page)
check(sum(lb.text() == "CHANGED BACK" for lb in dialog.findChildren(QLabel)) == 3, "Your changes marks the same three")
page.hide()
page._tell_back()
page._tell_back()
check(window.told == [3], "told once while nobody looks, not at every check")
page.show()
page.leave_back()
check(page.opt.went_back() == [] and page.btn_leave.isHidden() and page.btn_apply.isEnabled() is False,
      "Leave them: the headline goes, nothing is ticked")
page._tell_back()
check(window.told == [3] and engine.settings.app["told_back"] == [], "nothing more to say")

demo.optimize(page, "done")
check(page.headline.text() == "Your PC is ready for VALORANT" and page.btn_apply.isHidden() and page.score.after is None,
      "all done: no dead button")
demo.optimize(page, "first")
check("204" in page.chart.words() and "with" not in page.chart.words() and "Play a match" in page.proof_text.text(),
      f"no match since: the empty half says what to do ({page.chart.words()})")
engine.running = {"valorant": True}
page.opt.items[4].blocked = "Close VALORANT first"
page.refresh()
check("VALORANT is running" in page.headline_sub.text(), "while VALORANT runs the card says what waits")
engine.running = {}
page.opt.items[4].blocked = ""
page.refresh()
check("VALORANT is running" not in page.headline_sub.text(), "and stops saying it")
page._set_busy(True, "Starting scan")
check(page.headline.text() == "Checking your PC" and not page.btn_apply.isEnabled(), "checking: said, and nothing to press")
page._set_busy(False)
page.render()

# the parts, drawn in both themes
for name in ("dark", "light"):
    theme.set_theme(name)
    for data in (None, ba, only, history.before_after(demo.matches(6, 0)), capped, history.before_after(demo.matches(gain=-30))):
        chart = FpsChart()
        chart.resize(700, 236)
        chart.set_comparison(data) if data else chart.set_records([])
        check(not chart.grab().isNull(), f"chart drawn ({name}: {chart.words()})")
        if data is ba:
            rect, rec = chart._bars[0]
            at = rect.center()
            chart.mouseMoveEvent(QMouseEvent(QEvent.MouseMove, at, at, Qt.NoButton, Qt.NoButton, Qt.NoModifier))
            check("FPS" in chart.toolTip(), f"a bar names its match ({chart.toolTip()})")
            chart.grab()
            chart.leaveEvent(QEvent(QEvent.Leave))
    chart = FpsChart()
    chart.set_records(demo.matches(), ba)
    check(chart.ba is ba, "Matches: divided where Optimize Max was switched on")
    chart.set_records(mixed, history.before_after(mixed))
    check(chart.ba is None and not chart.grab().isNull(), "Matches: on and off mixed is drawn plainly")
    for args in ((None,), (72, 100), (100, 100), (40, 60)):
        panel = ScorePanel()
        panel.set(*args)
        check(not panel.grab().isNull(), f"score drawn ({name}: {panel.words()})")
theme.set_theme("dark")
panel = ScorePanel()
panel.show()
panel.set(50, 80)
panel.set(50, 100)
pump(0.4)
check(round(panel._shown) == 100, "the second number glides to its value")

items = demo.items()
check(summary([i for i in items if i.id == "pointer"]) == "Enhance pointer precision: On → Off", "one setting: now → after")
check([g for g, _, _ in groups(items)][0] == "Windows", "the group that matters most comes first")
small = GroupLine("Windows", "Windows", [i for i in items if i.group == "Windows" and i.state == IMPROVE], right=4)
small.resize(500, 42)
small.show()
pump()
check(small.count.isHidden() and small.about.text().endswith("…") and small.about.toolTip(), "small window: names first, the rest in the tooltip")
stuck = Item("v", "VALORANT files", "Shadows", "", "High", "Low", IMPROVE, blocked="Close VALORANT first", _apply=lambda: None)
check(GroupLine("v", "VALORANT files", [stuck]).about.whole == "Close VALORANT first", "a group that has to wait says why")

print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
