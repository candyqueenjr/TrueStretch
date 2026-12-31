"""UI layout rules (2.0.1), checked on the real window drawn offscreen: failing checks read as problems, the
Get VALORANT button appears only when the game is missing, the top navigation keeps readable labels at every
window width, the Settings tab bar is centred over its pages, the Optimize score card stays compact on a narrow
window, the Matches stat cards line up, and the My PC page survives a failing display read without going blank.
Needs VALORANT closed (it builds an Engine); nothing on the PC is changed."""
import logging
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ["APPDATA"] = tempfile.mkdtemp(prefix="ts-ui-")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["TRUESTRETCH_SCENE"] = str(Path(__file__).resolve().parents[1] / "docs/assets/app/scene-1.jpg")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import example_game                                         # noqa: E402
GAME = example_game.make()          # an invented VALORANT: the same result on every PC

from PySide6.QtWidgets import QApplication, QLabel, QPushButton  # noqa: E402

app = QApplication([])
logging.getLogger().addHandler(logging.NullHandler())      # the deliberate failure below is logged, not printed

example_game.use(GAME)
from truestretch import displayconfig                       # noqa: E402
from truestretch.engine import Check, Engine                # noqa: E402
from truestretch.games import GAMES                         # noqa: E402
from truestretch.settings import Settings                   # noqa: E402
from truestretch.ui import theme                            # noqa: E402
from truestretch.ui.main_window import MainWindow           # noqa: E402

fails = []


def check(c, t):
    print(("PASS " if c else "FAIL ") + t)
    c or fails.append(t)


def pump(seconds=0.25):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


# ---- Check wording -----------------------------------------------------------
ok = Check("installed", "VALORANT installed", True, "", problem="VALORANT not found")
bad = Check("installed", "VALORANT installed", False, "", problem="VALORANT not found")
warn = Check("monitors", "Monitor drivers off", None, "", problem="Monitor drivers still on")
plain = Check("x", "Something", False, "")
check(ok.headline == "VALORANT installed", "a passing check keeps its title")
check(bad.headline == "VALORANT not found", "a failing check reads as the problem")
check(warn.headline == "Monitor drivers still on", "a warning check reads as the problem too")
check(plain.headline == "Something", "a check without problem wording falls back to its title")

# ---- the real window ----------------------------------------------------------
settings = Settings({g.id: g.default_settings() for g in GAMES})
settings.app["onboarded"] = True
settings.app["auto_update"] = False
theme.load_fonts()
theme.set_theme("dark")
app.setStyleSheet(theme.stylesheet())
engine = Engine(settings)
engine.timer.stop()
win = MainWindow(engine)
win.show()
pump()
game = win.pages["game:valorant"]
installed = engine.info["valorant"].installed
checks = engine.checks("valorant")
check(all(c.problem for c in checks), "every game-page check has problem wording")
check(all(c.headline != c.title for c in checks if c.ok is not True),
      "failing checks never show their success title")
check((win.play_btn.text() == "Get VALORANT") == (not installed), "the top button is Get VALORANT exactly when the game is missing")
info = engine.info["valorant"]
check(installed and info.launcher, "the example game is found")
real_launcher, info.installed, info.launcher = info.launcher, False, None        # a PC without VALORANT and Riot Client
engine.changed.emit()
pump(0.1)
check(win.play_btn.text() == "Get VALORANT", "without the game the top button gets it")
check("version" not in game.subtitle.text(), "no version is claimed for a game that isn't installed")
check("not found" not in game.checks_line.text().lower(), "the missing game isn't repeated in the check line")
from truestretch import health                              # noqa: E402
check(not any("Riot Client" in i.title for i in health.checks(engine, "valorant")), "My PC: the Riot Client comes with the game, it isn't a second problem")
info.installed, info.launcher = True, None
check(any("Riot Client not found" in i.title for i in health.checks(engine, "valorant")), "a game without its Riot Client is still a problem")
info.launcher = real_launcher
engine.changed.emit()
pump(0.1)


def nav_fits():
    return all(b.width() >= b.sizeHint().width() and b.text() == b.property("full_text")
               for b in win.nav_buttons.values())


for w, h in ((1280, 800), (900, 620), (1100, 760), (1280, 800)):
    win.resize(w, h)
    pump(0.3)
    check(win.width() == w, f"the window really is {w} px wide (no layout forcing it wider)")
    check(nav_fits(), f"all five navigation labels are shown unclipped at {w} px")

# Settings tab bar centred over the pages (it used to hug the left edge).
win.navigate("settings")
win.resize(1280, 800)
pump(0.3)
shell = win.pages["settings"]
bar = shell.tabs
centre = bar.mapTo(win, bar.rect().center()).x()
check(abs(centre - win.width() / 2) < 40, f"Settings tabs are centred (centre at {centre} of {win.width()})")
shell.show_tab("about")
pump(0.1)
check(shell.stack.currentWidget() is shell.about, "show_tab switches the page under the tab bar")
shell.show_tab("general")

# Optimize score card compact at 900 px: score and counts side by side, buttons below.
win.navigate("optimize")
page = win.pages["optimize"]
for _ in range(600):
    pump(0.05)
    if page._scanned and not page.busy:
        break
win.resize(900, 620)
pump(0.4)
seg_texts = {k: b.text() for k, b in page.filter_seg.buttons.items()}
todo_rows = sum(1 for i in page.opt.items if i.state == "improve")
check(seg_texts["todo"] == f"To do  {todo_rows}" and seg_texts["all"] == f"Everything  {len(page.opt.items)}",
      f"the filter tabs carry the counts, To do = what Optimize can do ({seg_texts})")
for _w in (900, 1280):
    win.resize(_w, 620 if _w == 900 else 800)
    pump(0.3)
    _bottom = page.btn_scan.mapTo(win, page.btn_scan.rect().bottomLeft()).y()
    check(page.score.mapTo(win, page.score.rect().bottomLeft()).y() < win.height() - 60 and _bottom < 320
          and (not todo_rows or page.btn_apply.mapTo(win, page.btn_apply.rect().bottomLeft()).y() < 480),
          f"score, headline and button are on the first screen ({_w} px)")

# Matches stat cards: captions on one line even when one card's subtitle wraps.
win.navigate("matches")
mp = win.pages["matches"]
for _ in range(200):
    pump(0.05)
    if mp._loaded and not mp.busy:
        break
mp.records = []
mp.render()
win.resize(900, 620)
pump(0.3)
tops = [c.body.itemAt(0).widget().mapTo(win, c.body.itemAt(0).widget().rect().topLeft()).y()
        for c in mp.cards.values()]
check(max(tops) - min(tops) <= 2, f"Matches captions line up at 900 px (tops {tops})")

# My PC: a failing display read leaves the page intact with a note, not an empty card.
win.resize(1280, 800)
win.navigate("mypc")
pump(0.5)
pc = win.pages["mypc"]
rows_before = pc.health_box.count()
check(rows_before > 0, f"My PC shows {rows_before} health group(s)")
screen_widgets = [pc.screens.body.itemAt(i).widget() for i in range(pc.screens.body.count())]
screen_widgets = [w for w in screen_widgets if w is not None]
check(len(screen_widgets) >= 2 and all(w.isVisible() for w in screen_widgets),
      f"the screen rows are visible right after opening the page ({len(screen_widgets)} widgets)")
check(pc.screens.height() > 120, f"the screens card has its real height right away ({pc.screens.height()} px)")
check(bool(pc.doc_title.text()) and pc.doc_icon.pixmap() is not None,
      f"My PC › VALORANT crashes & error codes says how the last sessions ended ({pc.doc_title.text()[:60]})")
pc.code_input.setText("van 9003"); pc._explain(); pump(0.05)
check(pc.code_box.isVisible() and pc.code_title.text().startswith("VAN 9003: Secure Boot")
      and pc.code_link.isVisible(), "typing an error code shows Riot's meaning, what to do and Riot's guide")
pc.code_input.setText("hello"); pc._explain(); pump(0.05)
check(pc.code_box.isVisible() and "for example" in pc.code_title.text() and not pc.code_link.isVisible(),
      "text without a code asks for one")
pc.code_input.clear(); pump(0.05)
check(not pc.code_box.isVisible(), "clearing the box hides the answer")
heights = [pc.health_box.itemAt(i).widget().height() for i in range(pc.health_box.count())]
check(len(set(heights)) > 1 or heights[0] < 400, f"health cards aren't all stretched to one size ({heights})")
real_monitors = displayconfig.monitors


def broken():
    raise OSError("display API unavailable (test)")


displayconfig.monitors = broken
try:
    pc.refresh()
    pump(0.3)
    texts = []
    for i in range(pc.screens.body.count()):
        item = pc.screens.body.itemAt(i)
        lay = item.layout()
        if lay is not None:
            for j in range(lay.count()):
                w = lay.itemAt(j).widget()
                if w is not None and hasattr(w, "text"):
                    texts.append(w.text())
    check(any("Couldn't read your screens" in t for t in texts), "a failing screens read shows a plain note")
    check(any("Your screens" in t for t in texts), "the screens card keeps its heading")
    check(pc.health_box.count() == rows_before, "the health groups are still there after the failure")
finally:
    displayconfig.monitors = real_monitors
pc.refresh()
pump(0.3)
check(pc.screens.body.count() > 2, "the screens come back on the next refresh")

# ---- Servers tab (2.1): the ping board ----------------------------------------------------------------------------
from datetime import datetime, timedelta                    # noqa: E402

win.resize(900, 620)
pump(0.3)
win.navigate("game:valorant")
game.show_tab("servers")                 # old name: goes to Performance › Servers since 3.0
pump(0.3)
perf = win.pages["performance"]
check(win._current == "performance" and perf.tabs.tabText(perf.tabs.currentIndex()) == "Servers",
      "Servers lives on the Performance page")
servers = win.pages["servers"].servers
for _ in range(80):                       # the board loads in a thread; big real logs take more than 0.3 s
    if servers.board.isVisible():
        break
    pump(0.1)
check(servers.isVisible() and servers.board.isVisible(), "the Servers page shows the ping board")
_pods = {f"aws-x{i}-prod.eu-gp-city{i}-1": 20 + i * 9 for i in range(14)}
servers.set_demo([{"when": "2026-11-21T20:00:00", "pods": _pods, "preferred": []}], None, now=datetime(2026, 11, 22))
check(servers.board.height() >= servers.board.minimumSizeHint().height() and servers.legend.y() >= servers.board.geometry().bottom(),
      "a long server list has its full height at once: the line below never runs into it")
_spots = []
for _n in (2, 14, 5, 14, 1, 14):                      # any list after any other: never a line in its old place (3.9.1)
    servers.set_demo([{"when": "2026-11-21T20:00:00", "pods": dict(list(_pods.items())[:_n]), "preferred": []}], None,
                     now=datetime(2026, 11, 22))
    _spots.append(servers.legend.y() >= servers.board.geometry().bottom())
check(all(_spots), f"...whatever was shown before ({_spots})")
servers._demo = False
demo = []
base = {"aws-euc1-prod.eu-gp-frankfurt-1": 24, "aws-euw3-prod.eu-gp-paris-1": 31, "aws-ksa1-prod.eu-gp-riyadh-1": 98,
        "aws-apne1-prod.eu-gp-tokyo-1": 251}
t0 = datetime(2026, 11, 12, 18, 30)
for i in range(5):
    demo.append({"when": (t0 + timedelta(days=i)).isoformat(timespec="seconds"),
                 "pods": {pod: ms + i % 3 for pod, ms in base.items()}, "preferred": ["aws-euc1-prod.eu-gp-frankfurt-1"]})
servers.set_demo(demo, {"region": "eu", "name": "Europe", "entries": [], "older": [], "checked": t0}, now=t0 + timedelta(days=5))
pump(0.3)
game.settle()
pump(0.2)
check(len(servers.board.rows) == 4 and servers.board.rows[0]["city"] == "Frankfurt", "the board lists every server, lowest first")
check(servers.board.height() >= servers.board.HEAD + 4 * servers.board.ROW, f"the board is tall enough for its rows ({servers.board.height()} px)")
check(servers.cards["server"].value.text() == "25 ms" and "Frankfurt" in servers.cards["server"].sub.text(),
      f"the 'Your server' card shows VALORANT's pick ({servers.cards['server'].value.text()})")
check(servers.cards["steady"].value.text() == "24–26 ms" and "steady" in servers.cards["steady"].sub.text(),
      f"the steadiness card shows the spread ({servers.cards['steady'].value.text()} / {servers.cards['steady'].sub.text()})")
check(servers.insights.count() >= 2, f"insights are shown ({servers.insights.count()})")
check(servers.status_badge.isVisible() and servers.status_badge.text() == "All good", "Riot status: All good")
servers._on_status({"region": "eu", "name": "Europe", "entries": [{"title": "live"}], "older": [], "checked": t0}, "")
pump(0.1)
check(servers.status_badge.text() == "All good", "a late live status reply doesn't replace the example data (shots, tests)")
check(servers.width() <= 900 and servers.board.width() >= 500, f"the board fits a 900 px window ({servers.board.width()} px)")
cards = [c for c in servers.cards.values()]
check(all(c.isVisible() and c.height() < 160 for c in cards), f"stat cards are compact ({[c.height() for c in cards]})")
win.resize(1280, 800)
pump(0.3)
check(servers.board.width() >= 900, f"the board grows with the window ({servers.board.width()} px)")
servers.set_demo([], None)
pump(0.2)
check(servers.cards["server"].value.text() == "–" and servers.insights.count() == 1 and not servers.status_badge.isVisible(),
      "without measurements the tab explains what will appear")

win.quit()
# ---- background steps keep the window alive (2.2.0) -------------------------------
import threading                                              # noqa: E402
win.resize(1280, 800); pump(0.1)
seen = {}


def slow_work():
    seen["thread"] = threading.current_thread().name
    time.sleep(0.3)
    return "ok"


def done(result, error):
    seen["result"], seen["error"], seen["done_thread"] = result, error, threading.current_thread().name


started = win.run_background("Turning monitor drivers off", slow_work, done)
check(started and win.play_btn.text() == "Working…" and not win.play_btn.isEnabled(),
      "while a background step runs, PLAY says Working… and is disabled")
check(win.top_status.text().upper().startswith("TURNING MONITOR DRIVERS OFF"),
      f"the top badge shows the step ({win.top_status.text()})")
check(win.run_background("Second", slow_work, done) is False, "a second step is refused while one runs")
pump(0.8)
check(seen.get("result") == "ok" and seen.get("error") is None, f"the result reaches done() ({seen})")
check(seen.get("thread") != "MainThread" and seen.get("done_thread") == "MainThread",
      f"work ran off the UI thread, done() on it ({seen.get('thread')}, {seen.get('done_thread')})")
check(win._busy is None and win.play_btn.text() != "Working…", "PLAY is back to normal afterwards")


def failing_work():
    raise OSError("pnputil said no")


seen.clear()
win.run_background("Turning monitor drivers off", failing_work, done)
pump(0.5)
check(isinstance(seen.get("error"), OSError) and seen.get("result") is None,
      "an exception in the worker reaches done() as error")
check(win._busy is None, "busy state cleared after a failure too")

# ---- display reads are cached inside a refresh (2.2.0) ----------------------------
from truestretch import display as _display, readcache     # noqa: E402
counts = {"displays": 0, "monitors": 0}
orig_ld, orig_mon = _display._list_displays, displayconfig._monitors


def counting_ld():
    counts["displays"] += 1
    return orig_ld()


def counting_mon():
    counts["monitors"] += 1
    return orig_mon()


_display._list_displays, displayconfig._monitors = counting_ld, counting_mon
try:
    win.navigate("game:valorant"); pump(0.1)
    counts.update(displays=0, monitors=0)
    win.refresh_all(); pump(0.05)
    check(counts["displays"] <= 1 and counts["monitors"] <= 1,
          f"one refresh of the VALORANT page lists the displays {counts['displays']}x and queries monitors "
          f"{counts['monitors']}x (was 5 / 8)")
    counts.update(displays=0, monitors=0)
    win.navigate("mypc"); pump(0.1)
    check(counts["displays"] <= 1 and counts["monitors"] <= 1,
          f"opening My PC lists the displays {counts['displays']}x and queries monitors {counts['monitors']}x "
          "(was 6 / 9)")
    check(not readcache.active(), "no cache is left active after a refresh")
finally:
    _display._list_displays, displayconfig._monitors = orig_ld, orig_mon

# ---- Optimize: Set in game filter (2.2.0) -----------------------------------------
win.navigate("optimize"); pump(0.1)
opt_page = win.pages["optimize"]
check("in_game" in opt_page.filter_seg.buttons and opt_page.filter_seg.buttons["in_game"].text().startswith("Set in game"),
      "Optimize has a Set in game filter")
win.resize(900, 620); pump(0.2)
seg = opt_page.filter_seg
_was_shown = win.isVisible()
win.show(); pump(0.1)
check(not seg.isVisible(), 'the full list is folded until it is asked for')
opt_page.lines['right'].toggled.emit('right'); pump(0.2)
check(seg.isVisible() and opt_page.filter == 'all', 'Show every setting opens the whole list')
# 3.7.5: a filter click never shows the rows squeezed into the old list's height, and short titles keep one line
for _size in ((900, 620), (1280, 800)):
    win.resize(*_size); pump(0.2)
    seg.buttons["todo"].click(); pump(0.3)
    seg.buttons["all"].click()
    _first = [r.height() for r in opt_page.rows]
    pump(0.5)
    check(_first and _first == [r.height() for r in opt_page.rows],
          f"Optimize › Everything has its final row heights at once ({_size[0]} px)")
    _over = [r.item.title for r in opt_page.rows for b in r.title.parentWidget().children()
             if b is not r.title and getattr(b, "isVisible", lambda: False)() and hasattr(b, "geometry")
             and b.geometry().intersects(r.title.geometry())]
    check(not _over, f"no title runs into its badge ({_size[0]} px) {_over[:3]}")
    _one = [r for r in opt_page.rows if r.title.minimumWidth() > 0]
    check(_one and all(r.title.width() >= r.title.minimumWidth() for r in _one),
          f"short titles have the width they need ({_size[0]} px)")
check(all(b.width() >= b.sizeHint().width() - 2 for b in seg.buttons.values()) and seg.width() <= 880,
      f"the five filter buttons fit at 900 px (segment {seg.width()} px)")
opt_page._toggle_line("right"); pump(0.1)
check(not seg.isVisible() and not opt_page.show_all, "and folds it again")
win.setVisible(_was_shown)
win.resize(1280, 800); pump(0.1)

# ---- Color tab (2.3.0): Game Color ------------------------------------------------
# A fake driver: the real one is exercised in test_gamecolor.py; nothing on this PC changes here.
from truestretch import gamecolor                           # noqa: E402
from truestretch.gamecolor import GameColor, Screen         # noqa: E402


class _FakeColor:
    def __init__(self):
        self.level, self.sets = 50, []

    def find(self, device):
        return self, Screen("nvidia", "FAKE", device or "FAKE", self.level, 50, 0, 100), None

    def make(self, name):
        return self

    def set_level(self, key, level):
        self.sets.append(level)
        self.level = level


fake_color, front_exe = _FakeColor(), {"exe": None}
orig_find = gamecolor.find_screen
gamecolor.find_screen = fake_color.find
engine.color = GameColor(find=fake_color.find, make=fake_color.make, front=lambda: front_exe["exe"])
win.show()                                                  # win.quit() above hid it
try:
    for w, h in ((900, 620), (1280, 800)):
        win.resize(w, h); pump(0.1)
        win.navigate("game:valorant"); game.show_tab("color"); pump(0.3)
        ct = game.color
        check(game.tabs.tabText(game.tabs.currentIndex()) == "Game setup" and ct.isVisible(),
              f"Game Color is under VALORANT › Game setup ({w} px)")
        check(ct.width() <= game.tabs.width() and ct.level.width() >= ct.level.sizeHint().width() - 2,
              f"the Color tab and its four strength buttons fit at {w} px")
    check(ct.state.text() == "Off" and not ct.toggle.isChecked(), "Game Color starts off")
    check(not ct.preview.active and ct.preview.percent > 0,
          "off: the second strip still shows the chosen strength ('if turned on'), not two identical strips")
    check("NVIDIA digital vibrance — normal 50 %, in VALORANT 75 %" in ct.screen_line.text(),
          f"the screen line says what will happen ({ct.screen_line.text()})")
    check(ct.try_btn.isEnabled(), "Preview is offered while VALORANT is closed")
    ct.toggle.setChecked(True); pump(0.1)
    check(engine.gs("valorant")["game_color"] is True, "the toggle is saved")
    check(ct.state.text().startswith("Ready"), "on but the game isn't in front: Ready")
    ct.level.buttons["strong"].click(); pump(0.1)
    check(engine.gs("valorant")["game_color_level"] == "strong" and "85 %" in ct.screen_line.text(),
          "Strong = 85 % and saved")
    check(ct.preview.percent == 70 and ct.preview.active, "the before/after strip follows the strength")
    engine.running["valorant"] = True
    front_exe["exe"] = "valorant-win64-shipping.exe"
    engine._tick_color(); pump(0.1)
    check(fake_color.level == 85 and engine.color_active(), "VALORANT in front: the boost is on")
    game.refresh(); pump(0.05)
    check(ct.state.text() == "On now" and not ct.try_btn.isEnabled(), "the tab says On now; no preview in game")
    check("normal 50 %" in ct.screen_line.text(), "while on, the tab still shows the normal level (not 85)")
    front_exe["exe"] = "explorer.exe"
    engine._tick_color()
    check(fake_color.level == 50 and not engine.color_active(), "alt-tab: back to normal")
    front_exe["exe"] = "valorant-win64-shipping.exe"
    engine._tick_color()
    engine.running["valorant"] = False
    engine._tick_color()
    check(fake_color.level == 50, "the game closing turns it off")
    engine._tick_color()
    check(fake_color.sets == [85, 50, 85, 50], f"no extra driver calls ({fake_color.sets})")
    ct.toggle.setChecked(False); pump(0.05)
finally:
    gamecolor.find_screen = orig_find

# Opening a tab refreshes it (Display used to keep what it had at the last engine change).
game.show_tab("resolution"); pump(0.05)
game.desktop_now.setText("")
game.show_tab("display"); pump(0.1)
check(game.desktop_now.text() != "", f"opening the Display tab fills it ({game.desktop_now.text()})")

# ---- Optimize (2.4.0): result card, Your changes, restart reminder ---------------------------------
from truestretch import optimizer as _opt                     # noqa: E402
from truestretch.ui import optimize_page as _op               # noqa: E402

win.navigate("optimize"); pump(0.1)
op = win.pages["optimize"]
for _ in range(600):
    pump(0.05)
    if op._scanned and not op.busy:
        break
saved_undo = op.opt._undo_data()                              # temp APPDATA: empty, but keep the rule
fx = [_opt.Item(f"fx{n}", "Windows", f"Fake {n}", "", "Off", "On", _opt.DONE, imp, 2, restart=(n == 2))
      for n, imp in enumerate(["More FPS", "More FPS", "Lower input delay", "Steadier FPS"])]
bad = _opt.Item("fxbad", "Network", "Fake broken", "", "Off", "On", _opt.IMPROVE, "Stable ping", 2)
op.last_run = _op.summarize([(i, True, "") for i in fx] + [(bad, False, "Windows still reports Off")])
op.filter = "todo"
op.render(); pump(0.1)
cards = [w for w in op.findChildren(_op.ResultCard) if w.isVisible()]
check(len(cards) == 1, "after Optimize a result card is shown on the To do view")
txt = " ".join(lb.text() for lb in cards[0].findChildren(QLabel)) if cards else ""
check("4 of 5 changes worked" in txt and "Fake broken" in txt and "Windows still reports Off" in txt
      and "after a restart" in txt, "it says what worked, what didn't (with the reason) and that a restart is needed")
check("MORE FPS" in txt and "Fake 0, Fake 1" in txt and "LOWER INPUT DELAY" in txt and "Fake 2" in txt,
      "it names the changes under what each one improves")
check("SCORE" not in txt, "a result without a score change shows no score badge")
op.last_run["score"] = (62, 91)
op.render(); pump(0.1)
_card = next(w for w in op.findChildren(_op.ResultCard) if w.isVisible())
check(any(lb.text() == "SCORE 62 → 91" for lb in _card.findChildren(QLabel)),
      "the result card says what the changes did to the score (62 → 91)")
op.last_run["score"] = (91, 91)
op.render(); pump(0.1)
_card = next(w for w in op.findChildren(_op.ResultCard) if w.isVisible())
check(not any("SCORE" in lb.text() for lb in _card.findChildren(QLabel)), "no badge when the score didn't move")
cards = [_card]
# The score card says what the ticked rows are worth before anything is changed.
_real_items, _real_sel = op.opt.items, set(op.selected)
op.opt.items = [_opt.Item("sa", "Windows", "A", "", "On", "On", _opt.DONE, level=3),
                _opt.Item("sb", "Windows", "B", "", "Off", "On", _opt.IMPROVE, level=3, _apply=lambda: None),
                _opt.Item("sc", "Windows", "C", "", "Off", "On", _opt.IMPROVE, level=3, _apply=lambda: None)]
op.selected = {"sb", "sc"}
op.update_count()
check((op.score.now, op.score.after) == (33, 100) and op.btn_apply.text() == "Optimize (2)",
      f"two ticked rows: 33 → 100 ({op.score.words()!r})")
op.selected = {"sb"}
op.update_count()
check((op.score.now, op.score.after) == (33, 67), f"one row unticked: the preview drops ({op.score.words()!r})")
op.selected = set()
op.update_count()
check(op.score.after is None and op.score.toolTip(), "nothing ticked: only the score (tooltip explains it)")
op.opt.items, op.selected = _real_items, _real_sel
op.update_count()
check(not any(b.text() == "Technical details" for b in op.findChildren(QPushButton)),
      "rows have no per-row Technical details button (the report has every value)")
_notes = [lb.text() for lb in op.findChildren(QLabel) if "last VALORANT session" in lb.text()]
check(len(_notes) <= 1 and all("read from" not in r.item.note for r in op.rows if r.item.group == "Inside VALORANT"),
      "the Inside VALORANT sentence is shown once under the heading, not per row")
win.resize(900, 620); pump(0.3)
card = cards[0] if cards else None
check(card is not None and card.width() <= op.viewport().width() and all(
    b.geometry().right() <= card.width() for b in card.findChildren(_op.Badge)),
    "the result card and its tags fit at 900 px")
op.verticalScrollBar().setValue(0)
op._show_result(); pump(0.1)
top = card.mapTo(op.viewport(), card.rect().topLeft()).y() if card else -1
check(card is not None and 0 <= top < op.viewport().height(), f"after Optimize the card is scrolled into view ({top})")
win.resize(1280, 800); pump(0.1)
op.dismiss_result(); pump(0.1)
check(not [w for w in op.findChildren(_op.ResultCard) if w.isVisible()], "Dismiss removes the card")

# Your changes: count on the button, list, two-step Undo all.
now = datetime.now().isoformat(timespec="seconds")
op.opt._save_undo({"game_mode": {"time": now, "title": "Game Mode", "from": "Off", "to": "On", "group": "Windows"},
                   "hags": {"time": now, "title": "GPU scheduling", "admin": True, "restart": True,
                            "undo_cmds": ["x"]}})
op.render(); pump(0.05)
check(op.btn_changes.text() == "Your changes (2)" and op.btn_changes.isEnabled(), "the button counts the changes")
check(op.restart_note.isVisible() and "GPU scheduling" in op.restart_note.text(),
      "the score card reminds to restart for a change that needs it")
asked = []
orig_undo = op.undo
op.undo = lambda ids: asked.append(ids)
dlg = _op.ChangesDialog(op)
dlg.show(); pump(0.1)
check(set(dlg.undo_buttons) == {"game_mode", "hags"}, "Your changes lists every change with its own Undo")
dtxt = " ".join(lb.text() for lb in dlg.findChildren(QLabel))
check("Off → On" in dtxt and "changed today" in dtxt and "RESTART TO FINISH" in dtxt,
      "each change shows from → to, when, and a pending restart")
dlg.btn_all.click(); pump(0.05)
check(asked == [] and dlg.btn_all.text().startswith("Yes, undo all"), "Undo all asks for a second click first")
dlg.btn_all.click(); pump(0.05)
check(asked == [None], "the second click undoes everything")
dlg2 = _op.ChangesDialog(op)
dlg2.show(); pump(0.05)
dlg2.undo_buttons["game_mode"].click(); pump(0.05)
check(asked[-1] == ["game_mode"], "Undo on one row undoes just that change")
op.undo = orig_undo
op.opt._save_undo(saved_undo)
op.render(); pump(0.05)
check(op.btn_changes.text() == "Your changes" and not op.btn_changes.isEnabled() and not op.restart_note.isVisible(),
      "no changes: button disabled, no reminder")

# ---- 2.5.0: VALORANT not installed -> one clear card, found again by itself -----------------------------------
from pathlib import Path as _P                                  # noqa: E402
from truestretch import updater as _upd                        # noqa: E402
from truestretch.games.base import InstallInfo                 # noqa: E402

val = engine.games["valorant"]
real_detect, real_quick = val.detect, val.quick_installed
seen = []
engine.message.connect(lambda level, text: seen.append((level, text)))
fake_dir = _P(os.environ["APPDATA"]) / "Riot Games" / "VALORANT" / "live"
installed_now = [False]


def fake_detect():
    if installed_now[0]:
        return InstallInfo(installed=True, install_dir=fake_dir, launcher=fake_dir / "RiotClientServices.exe",
                           extra={"version": "13.11"})
    return InstallInfo(launcher=fake_dir / "RiotClientServices.exe", extra={"version": None})


val.detect = fake_detect
calls = []
val.quick_installed = lambda: (calls.append(1), installed_now[0])[1]
engine.refresh(quiet=True)
win.navigate("game:valorant"); game.show_tab("resolution")
win.resize(1280, 800)
pump(0.3)
_keys_link = next(b for b in game.findChildren(QPushButton) if b.text() == "Change hotkeys")
_keys_link.click(); pump(0.3)
_general = win.pages["general"]
check(win._current == "settings" and win.pages["settings"].current() is _general
      and _general.hotkeys_group.visibleRegion().boundingRect().height() > 20,
      "Stretch tab › Change hotkeys opens Settings scrolled to the Hotkeys group")
win.navigate("game:valorant"); game.show_tab("resolution"); pump(0.1)
game.refresh(); win._refresh_top(); pump(0.1)
check(not game.status.isVisible(), "no extra 'not installed' badge: the card says it once (3.0)")
check("isn't on this pc yet" in game.summary_title.text().lower(), "the card says the game isn't installed yet")
check("by itself" in game.summary_detail.text(), "the card says TrueStretch notices the install by itself")
check(not game.btn_apply.isVisible() and not game.btn_restore.isVisible(),
      "Test stretch / Restore normal are hidden without the game (no dead buttons)")
check(win.play_btn.text() == "Get VALORANT", "Get VALORANT is offered (the big top button)")
_other = [c for c in engine.checks("valorant") if c.key != "installed" and c.needs_player]
check("not found" not in game.checks_line.text().lower()
      and (any(w in game.checks_line.text().lower() for w in ("ready", "nothing else to fix")) if not _other
           else game.checks_line.text().startswith("Also:")),
      "the check line sums up what else there is instead of repeating 'not found'")
check(game.checks_grid.isVisible() == (len(_other) > 1), "one problem fits on the line; the list opens for more")
check(not game.checks_toggle.isVisible(), "no 'Show' button next to Get VALORANT")
check(win.play_btn.text() == "Get VALORANT" and win.play_btn.isEnabled(), "the big button becomes Get VALORANT")
check("Rescan" not in win.play_btn.toolTip(), "the Play tooltip no longer asks for a Rescan")

engine._install_check = 0.0
check(engine._watch_installs(force=True) == [] and len(calls) == 1, "a missing game is looked for (cheap check)")
calls.clear()
check(engine._watch_installs() == [] and not calls, "…but not again before the interval is up")
val.quick_installed = lambda: (calls.append(1), time.sleep(0.6), installed_now[0])[2]   # a sleeping drive
engine._watch_installs(force=True)
_slow_every = engine._install_every
engine._watch_installs(force=True)
check(_slow_every == 30 and engine._install_every == 60, "a slow install check backs off (15 -> 30 -> 60 s)")
val.quick_installed = lambda: (calls.append(1), installed_now[0])[1]
engine._watch_installs(force=True)
check(engine._install_every == 15, "a fast one goes back to every 15 s")
calls.clear()
installed_now[0] = True
seen.clear()
check(engine._watch_installs(force=True) == ["valorant"], "an install is noticed without pressing Rescan")
check(engine.info["valorant"].installed, "the full detection ran after the cheap check said yes")
check(any(level == "success" and ("found it by itself" in text or "Restart your PC once" in text)
          for level, text in seen), "the player is told VALORANT was found (and to restart if Vanguard isn't running)")
calls.clear()
check(engine._watch_installs(force=True) == [] and not calls, "nothing is checked once every game is installed")
pump(0.1)
game.refresh(); win._refresh_top(); pump(0.1)
check(win.play_btn.text() != "Get VALORANT" and game.btn_apply.isVisible(), "the page turns into the normal page by itself")
check(win.top_status.text() != "VALORANT NOT INSTALLED", "the top bar badge clears")
check("13.11" in game.subtitle.text(), "the version shows once the game is installed")
# running means installed: a game that starts while marked missing makes the next poll look at once
installed_now[0] = False
engine.refresh(quiet=True)
engine._install_check = 1e12
engine.running["valorant"] = False
real_running = val.is_running
val.is_running = lambda procs: True
installed_now[0] = True
engine._poll()
check(engine._install_check == 0.0, "a game that starts while marked missing triggers a look at once")
val.is_running = real_running
engine.running["valorant"] = False
engine._launch_started.clear()
val.detect, val.quick_installed = real_detect, real_quick
engine.refresh(quiet=True)

# ---- 2.6.0: one verdict, attention first, Undo everything ----------------------------------------------------
import threading as _t                                          # noqa: E402
from truestretch import health as _h, undoall as _ua            # noqa: E402
from truestretch.engine import Check as _C                      # noqa: E402
from truestretch.ui.undo_dialog import UndoEverythingDialog     # noqa: E402

real_checks = engine.checks
warned = [_C("launcher", "Riot Client found", None, "d", problem="Riot Client not found"),
          _C("monitors", "Monitor drivers off", None, "d", problem="Monitor drivers still on", auto=True),
          _C("configs", "Settings", False, "0 of 2 selected", problem="No account ticked"),
          _C("scaling", "Scaling", None, "Automatic scaling is off", problem="Stretch scaling isn't automatic")]
engine.checks = lambda gid: warned
rows = {i.key: i for i in _h.checks(engine, "valorant")}
check(rows["launcher"].status == _h.WARN and rows["configs"].status == _h.BAD and rows["scaling"].status == _h.WARN,
      "My PC takes its verdict from the VALORANT page's checks")
check(rows["configs"].title == "No account ticked", "a problem on the VALORANT page is named the same on My PC")
check("monitor_driver" not in rows or rows["monitor_driver"].status not in (_h.BAD, _h.WARN),
      "what Play does by itself is never counted as a problem")
warned.append(_C("new", "Something", False, "d", problem="New problem"))
check(any(i.title == "New problem" and i.status == _h.BAD for i in _h.checks(engine, "valorant")),
      "a problem My PC has no row for still appears there")
engine.checks = real_checks
keys = {i.key for i in _h.checks(engine, "valorant")}
check(not keys & {"power", "gamemode", "hybrid", "refresh", "fso"}, "FPS settings are counted on Optimize only")
oo = win.pages["optimize"].opt
opt_row = next(i for i in _h.checks(engine, "valorant", oo) if i.key == "optimize")
todo = sum(1 for i in oo.items if i.state == "improve")
check((str(todo) in opt_row.title) if todo else opt_row.status == _h.GOOD, "My PC shows Optimize's own count")
win.resize(1280, 800)
win.navigate("mypc")
pump(0.3)
pc = win.pages["mypc"]
check(pc.health_box.itemAt(0).widget().y() < pc.screens.y(), "what needs attention comes before hardware and screens")
last = pc.health_box.count() - 1
before = pc.health_box.itemAt(last).widget().height()
pc.passed_toggle.click()
pump(0.3)
check(pc.health_box.itemAt(last).widget().height() > before + 100, "passed checks unfold")
pc.passed_toggle.click()
pump(0.3)
bp = win.pages["settings"].backups
bp.refresh()
check(bp.btn_restore.isHidden() == (not bp.backups), "no dead buttons on an empty Backups page")

ran, place = [], {"a": True, "b": True, "color": True}


def _mk(key, fail=False):
    def go(_hwnd):
        ran.append((key, _t.current_thread() is _t.main_thread()))
        if fail:
            raise OSError("no thanks")
        place[key] = False
    return _ua.Step(key, key.upper(), "detail", go, lambda: place[key])


real_plan = _ua.plan
_ua.plan = lambda *_: [_mk("color"), _mk("a"), _mk("b", fail=True)]
dlg = UndoEverythingDialog(engine, win, oo)
dlg.show()
pump(0.1)
check(dlg.btn_go.text() == "Undo everything" and dlg.btn_go.isEnabled(), "Undo everything starts with all ticked")
dlg.rows["b"][0].setChecked(False)
check(dlg.btn_go.text() == "Undo 2 of 3", "unticking changes the button")
dlg.rows["b"][0].setChecked(True)
engine.running["valorant"] = True
dlg._go()
check(not ran and "Close VALORANT" in dlg.intro.text(), "nothing is undone while VALORANT runs")
engine.running["valorant"] = False
dlg._go()
dlg.reject()
check(dlg.isVisible(), "the window can't be closed halfway")
for _ in range(100):
    pump(0.02)
    if not dlg.working:
        break
check(ran == [("color", True), ("a", False), ("b", False)],
      "screen steps run on the UI thread, slow ones in the background")
check(dlg.title.text() == "2 of 3 undone" and "no thanks" in dlg.rows["b"][2].text(),
      "a failure is named on its row")
dlg.reject()
pump(0.05)
check(not dlg.isVisible(), "afterwards it closes")
_ua.plan = lambda *_: []
dlg = UndoEverythingDialog(engine, win, oo)
check(dlg.btn_go.isHidden(), "nothing to undo: no button")
_ua.plan = real_plan
op = win.pages["optimize"]
win.navigate("optimize")
pump(0.1)
check(op.opt.items and op.show_item(op.opt.items[-1].id) is not None and op.filter == "all",
      "a row can be shown whatever the filter")

# a Riot Client that comes back is noticed too
there = [False]
val.detect = lambda: InstallInfo(installed=True, install_dir=fake_dir, extra={},
                                 launcher=fake_dir / "R.exe" if there[0] else None)
real_ql, val.quick_launcher = val.quick_launcher, lambda: there[0]
engine.refresh(quiet=True)
seen.clear()
engine._watch_installs(force=True)
check(not any("Riot Client" in t for _, t in seen), "a missing Riot Client is looked for quietly")
there[0] = True
engine._watch_installs(force=True)
check(any("Riot Client is back" in t for _, t in seen), "and the player is told when it's back")
val.detect, val.quick_launcher = real_detect, real_ql
engine.refresh(quiet=True)

# the real cheap check is cheap
t0 = time.perf_counter()
real_quick()
check(time.perf_counter() - t0 < 0.25, "Valorant.quick_installed takes well under a poll interval")

# ---- 2.5.0: quiet updates ---------------------------------------------------------------------------------------
qu = win.quiet_updates
restarts, quits = [], []
qu.can_install = lambda: True
qu.restart = lambda exe, minimized=False: restarts.append((exe, minimized))
win.quit = lambda: quits.append(1)
real_install = _upd.install
installs = []
_upd.install = lambda release, progress=None: (installs.append(release.version), _P("C:/x/TrueStretch.exe"))[1]
rel = _upd.Release("9.9.9", "v9.9.9", "notes", "https://example.invalid", "https://example.invalid/x.exe", 1, "0" * 64)
settings.app["auto_update"] = True
settings.app["quiet_update"] = True
win.show(); pump(0.1)
check(qu.offer(rel), "a new version is offered for a quiet install")
pump(0.1)
check(qu.why_not() == "the window is open" and not installs, "nothing installs while the window is open")
engine.running["valorant"] = True
win.hide(); pump(0.1)
check(qu.why_not() == "a game is running" and not qu.try_now() and not installs,
      "nothing installs while VALORANT runs")
engine.running["valorant"] = False
engine.state.data["stretched"] = True
check(qu.why_not() == "the desktop is stretched", "nothing installs while the desktop is stretched")
engine.state.data.pop("stretched")
check(qu.why_not() is None, "in the tray with no game running it's a good moment")
check(qu.try_now(), "the quiet install starts")
for _ in range(100):
    pump(0.02)
    if restarts:
        break
pump(0.4)
check(installs == ["9.9.9"], "the release was downloaded and installed (checked like Update now)")
check(restarts and restarts[0][1] is True, "the new version starts in the tray, not on screen")
check(quits == [1], "the old version quits after starting the new one")
# a game started while it downloaded: the restart waits
restarts.clear(); quits.clear()
qu.release = rel
engine.running["valorant"] = True
qu._done(_P("C:/x/TrueStretch.exe"), None)
pump(0.05)
check(not restarts and qu.pending_exe is not None, "a game that started during the download delays the restart")
engine.running["valorant"] = False
check(qu.try_now() and restarts, "the restart happens at the next safe moment")
pump(0.4)
# failures are left to the Update now button
restarts.clear(); quits.clear()
qu.release = rel
qu._done(None, _upd.UpdateError("network down"))
check("9.9.9" in qu.failed and qu.release is None, "a failed quiet install is remembered")
check(not qu.offer(rel), "the same version isn't retried quietly (Update now still works)")
qu.failed.clear()
check(settings.app.get("quiet_update_tried") == "9.9.9", "the quiet try is saved with the version")
check(not qu.offer(rel), "after a restart a version already tried quietly is never installed quietly again (no loop)")
rel2 = _upd.Release("9.9.10", "v9.9.10", "", "", "", 1, "0" * 64)
check(qu.offer(rel2), "a newer version is offered again")
qu.timer.stop(); qu.release = None
settings.app.pop("quiet_update_tried", None)
settings.app["quiet_update"] = False
check(not qu.offer(rel), "Settings → Install updates by itself off: no quiet install")
settings.app["quiet_update"] = True
qu.can_install = lambda: False
check(not qu.offer(rel), "a developer checkout never installs quietly")
_upd.install = real_install
qu.timer.stop()
qu.release = qu.pending_exe = None
settings.app["auto_update"] = False
sp = win.pages["settings"].general
sp.refresh(); pump(0.05)
check(sp.update_seg.value() == "off", "update checks off: Keep TrueStretch updated shows Off")
check(not quits and not restarts, "no stray restarts")

# ---- 2.7.0: the card lives on the Stretch tab, stretch figures, toggles, update notes, welcome ----------------
from PySide6.QtCore import QPoint                                # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter               # noqa: E402
from truestretch.display import Mode as _Mode                    # noqa: E402
from truestretch.ui import update as _upd_ui, widgets as _w      # noqa: E402
from truestretch.ui.main_window import ConfirmResolutionDialog   # noqa: E402

val.detect, val.quick_installed = fake_detect, lambda: installed_now[0]
installed_now[0] = False
engine.refresh(quiet=True)
win.show(); win.navigate("game:valorant"); win.resize(900, 620); pump(0.3)
for name in game.TAB_KEYS:
    game.show_tab(name); pump(0.1)
    y = game.tabs.tabBar().mapTo(win, QPoint(0, 0)).y()
    check(y < 190, f"the tabs stay right under the header on {name} ({y} px at 900x620)")
    check(game.summary_title.isVisible() == (name == "resolution"), f"the card shows only on the Stretch tab ({name})")
_need = [c for c in engine.checks("valorant") if c.key != "installed" and c.needs_player]
check(game.tabs.tabIcon(0).isNull() != bool(_need), "the Stretch tab carries a warning only when something needs the player")
real_checks, engine.checks = engine.checks, lambda gid: [Check("a", "A", True, "")]
installed_now[0] = True
engine.refresh(quiet=True); game.refresh(); pump(0.05)
check(game.tabs.tabIcon(0).isNull(), "the warning goes away when nothing needs the player")
engine.checks = lambda gid: [Check("a", "A", False, "", problem="A is broken")]
game.refresh()
check(not game.tabs.tabIcon(0).isNull(), "a failing check flags the Stretch tab")
engine.checks = real_checks
engine.refresh(quiet=True)

native = _Mode(1920, 1080, 144)
check(abs(_w.stretch_factor(native, 1440, 1080) - 4 / 3) < 1e-6, "1440x1080 on 16:9 is 1.33x wider")
check(abs(_w.stretch_factor(native, 1280, 720) - 1) < 1e-6, "the same shape in a smaller size isn't stretched")
check(_w.stretch_factor(None, 1440, 1080) is None and _w.stretch_factor(native, 0, 1080) is None,
      "an unknown screen or size draws no figure instead of a wrong one")


def ink_width(factor):
    img = QImage(120, 80, QImage.Format_ARGB32)
    img.fill(0)
    painter = QPainter(img)
    _w.draw_figure(painter, 60, 8, 62, factor, QColor("#ffffff"))
    painter.end()
    cols = [x for x in range(120) if any(img.pixelColor(x, y).alpha() > 128 for y in range(80))]
    return cols[-1] - cols[0] + 1


widths = [ink_width(f) for f in (1.0, 1.225, 1.333, 1.5, 1.778)]
check(widths == sorted(set(widths)), f"the figures get wider with every stretch level {widths}")
check(abs(widths[-1] / widths[0] - 1.778) < 0.12, "the widest figure is drawn to scale")

t = _w.ToggleSwitch(True)
img = QImage(t.size(), QImage.Format_ARGB32)
img.fill(0)
t.render(img)
check(img.pixelColor(38, 11) != img.pixelColor(30, 11), "a switched-on toggle has track on both sides of its knob")

title, body = _upd_ui.player_notes("## TrueStretch 3.0.0 — Big one\n\n### What's new\n- A thing\n\n### Verify your "
                                   "download\n```\nSHA-256  AB\n```\n\nAlready using TrueStretch? It updates itself.")
check(title == "Big one" and "A thing" in body and "SHA" not in body and "Already" not in body and "```" not in body,
      "the update window shows what changed, without the hash block")
check(_upd_ui.player_notes("### Verify your download\nx\n### What's fixed\n- y") == ("", "### What's fixed\n- y"),
      "notes after the hash block are kept")
check(_upd_ui.player_notes(None) == ("", "") and _upd_ui.player_notes("plain") == ("", "plain"),
      "empty and plain notes work")

dlg = ConfirmResolutionDialog(win, native, 15)
dlg.timer.stop(); dlg.show(); pump(0.1)
left = min(lb.mapTo(dlg, QPoint(0, 0)).x() for lb in dlg.findChildren(QLabel) if "Keep this" in lb.text())
check(left < 90, f"the Keep this resolution question sits next to its icon (x = {left})")
dlg.hide()

from truestretch.ui.welcome import WelcomeDialog                  # noqa: E402
installed_now[0] = False
engine.refresh(quiet=True)
# 3.7.4: while VALORANT downloads the tour says so, without "isn't installed" or a Get VALORANT button
_missing = val.detect


def _loading():
    info = _missing()
    info.extra["downloading"] = True
    return info


val.detect = _loading
engine.refresh(quiet=True)
wd = WelcomeDialog(engine, win)
wd.show()


def scan():
    """The look at the PC, with its worker thread and the row animation."""
    wd._go(1)
    for _ in range(200):
        pump(0.05)
        if wd._scanned:
            return


scan()
_shown = lambda: [b.text() for b in wd.findChildren(QPushButton) if b.isVisible()]
check("still downloading" in " ".join(lb.text() for lb in wd.findChildren(QLabel) if lb.isVisible()).lower()
      and "Get VALORANT" not in _shown(), "the tour knows a download is under way")
wd._go(4); pump(0.1)
check("still downloading" in wd.done_text.text() and "says Downloading" in wd.done_tips[0].text(),
      "...and its last step points at the right button")
val.detect = _missing
engine.refresh(quiet=True); pump(0.1)
scan()
texts = lambda: " ".join(lb.text() for lb in wd.findChildren(QLabel) if lb.isVisible())
check("Not on this PC yet" in texts() and "Get VALORANT" in _shown(), "the tour says the game is missing")
wd._go(4); pump(0.1)
check("Press Get VALORANT" in texts() and "Press Play stretched" not in texts() and "Almost there" in texts(),
      "game missing: the last step points at Get VALORANT, with today's page names")
scan()
installed_now[0] = True
engine.refresh(quiet=True); pump(0.1)
check("Not on this PC" not in texts() and str(fake_dir) in texts(), "the tour notices the install by itself")
wd._go(4); pump(0.1)
check("You're all set" in texts() and "Press Play stretched" in texts(), "the last step follows")
check(not wd.done_text.text().startswith("All set"), "the last step doesn't say 'all set' twice (3.7.0)")
engine.running["valorant"] = True
engine.changed.emit(); pump(0.1)
check("close it first" in wd.done_tips[0].text() and "close" not in wd.done_text.text(),
      "VALORANT open during the tour: close it first, then Play")
engine.running["valorant"] = False
engine.changed.emit(); pump(0.1)
wd._go(2); pump(0.1)
check(wd.tiles and all(tile.toolTip() for tile, _ in wd.tiles), "the tour's size tiles say who each size is for (3.7.0)")

# 3.7.8: the tour tests the stretch on this screen. The answers are played: the desktop isn't touched.
from truestretch.ui import stretch_test, welcome                    # noqa: E402
engine.gs("valorant").pop("stretch_test", None)
answers, asked, real_run = [], [], stretch_test.run


def _fake_run(eng, gid, parent=None):
    answer = answers.pop(0)
    asked.append(answer)
    eng.remember_test(gid, answer)
    return stretch_test.Result(answer)


stretch_test.run = _fake_run
wd._go(3); pump(0.1)
check(wd.next.text() == "Test my screen" and "Skip" in _shown(), "the tour offers the test, and it can be skipped")
answers[:] = ["none", "bars", "bars", "fills"]
wd._next(); pump(0.3)
check(wd.stack.currentIndex() == 3 and "No answer" in texts() and wd.next.text() == "Test again",
      "no answer: neutral, try again")
wd._next(); pump(0.3)
check("look once more" in texts() and "What you saw" in texts(), "black bars: fixed by itself, look again")
engine.changed.emit(); pump(0.1)
check("Your last test showed black bars" in game.checks_line.text() or any(
      r.title.text() == "Your last test showed black bars" for r in game.check_rows), "...and the Stretch tab says so")
wd._go(4); pump(0.1)
check("One thing left" in texts() and "all set" not in texts(), "never 'all set' after black bars")
wd._go(3); wd._next(); pump(0.3)
check("Still black bars" in texts() and "Restart your PC once" in texts(), "bars twice: what helps then")
wd._next(); pump(0.3)
check("Your screen stretches" in texts() and wd.next.text() == "Next" and "Skip" not in _shown(), "it fills: go on")
wd._next(); pump(0.1)
check(wd.stack.currentIndex() == 4 and "fills your screen" in texts() and "all set" in texts(), "the end names the result")
check("Tested: it fills your screen" in game.summary_detail.text(), "the Stretch tab remembers it")
check(game.view.tested and [t.tested for t, p in game.tiles if t.isChecked()] in ([True], []) and
      sum(t.tested for t, _ in game.tiles) + game.custom_tile.tested == 1, "...on the picture and on that size's tile (3.8.1)")
_w = engine.gs("valorant")["width"]
engine.gs("valorant")["width"] = 1280
check(engine.test_result("valorant") == "", "another size counts as not tested")
engine.gs("valorant")["width"] = _w
engine.running["valorant"] = True
engine.gs("valorant").pop("stretch_test", None)
wd._go(3); pump(0.1)
check("open right now" in texts() and wd.next.text() == "Next", "VALORANT open: no test, the tour goes on")
engine.running["valorant"] = False
engine.changed.emit(); pump(0.1)
check(wd.next.text() == "Test again" and "Skip" in _shown(), "...and offers it once VALORANT is closed")

# Vanguard: a warning before the game, never a contradiction while it runs
from truestretch import health as _checks                          # noqa: E402
_was = engine.pc.vanguard_installed, engine.pc.vanguard_running
engine.pc.vanguard_installed, engine.pc.vanguard_running = True, False
_van = lambda: ([c.ok for c in engine.checks("valorant") if c.key == "vanguard"],
                [h.title for h in _checks.checks(engine, "valorant") if h.key == "vanguard"])
check(_van() == ([None], ["Vanguard anti-cheat isn't running"]), "Vanguard off: a title that names the problem")
engine.running["valorant"] = True
check(_van() == ([], ["Vanguard anti-cheat running"]), "VALORANT is running: no Vanguard warning")
engine.running["valorant"] = False
engine.pc.vanguard_installed, engine.pc.vanguard_running = _was

# the main window's own Test stretch: bars -> fixed -> asked again -> "Something is wrong" only after the second time
shown_help, real_ask = [], win._ask
win._ask, game.troubleshoot = (lambda *a: True), (lambda problem=None, still=False: shown_help.append((problem, still)))
answers[:] = ["bars", "fills"]
win.test_stretch("valorant")
check(not answers and not shown_help, "Test stretch: fixed after the first black bars, fine the second time")
answers[:] = ["bars", "bars"]
win.test_stretch("valorant")
check(shown_help == [("bars", True)], "bars twice: Something is wrong opens on the black bars, with the next steps")
win._ask = real_ask
del game.troubleshoot
stretch_test.run = real_run
engine.gs("valorant").pop("stretch_test", None)

# a graphics driver that never answers: the tour goes on with what was read at the start
real_scan, welcome.SCAN_TIMEOUT_S = engine.scan_pc, 0.3
engine.scan_pc = lambda: time.sleep(3)
_began = time.time()
wd._go(1)
check(time.time() - _began < 0.5 and not wd.next.isEnabled(), "a slow scan doesn't freeze the window")
pump(1.8)
check(wd._scanned and wd.next.isEnabled(), "...and doesn't keep the player waiting")
pump(1.8)
check(wd._scanned and engine.pc is not None, "the late answer changes nothing")
engine.scan_pc, welcome.SCAN_TIMEOUT_S = real_scan, 20
wd.hide()

# ---- 3.7.4: from Play to the match - the card, the button, the tray --------------------------------------------
import time as _time                                              # noqa: E402
win.navigate("game:valorant"); game.show_tab("resolution"); win.resize(1280, 800)


def _live():
    engine.changed.emit(); pump(0.1)
    shown = game.view.live
    return (shown.word if shown else game.summary_caption.text(), shown.tip if shown else game.summary_title.text(),
            win.play_btn.text(), win.play_btn.isEnabled())


real_launch, launched = val.launch, []
val.launch = lambda info, g: launched.append(1)
engine._launch_started["valorant"] = _time.monotonic()
cap, title, btn, on = _live()
check(title.startswith("Starting VALORANT…") and btn == "Starting…" and not on, "just pressed Play: starting, one launch only")
engine._launch_started["valorant"] -= 60
cap, title, btn, on = _live()
check(title.startswith("Look at the Riot Client") and cap == "Riot Client" and btn == "Show Riot Client" and on,
      "no game after 45 s: the card and the button point at the Riot Client")
win.play_btn.click()
check(launched == [1] and engine.is_launching("valorant"), "Show Riot Client only asks the client again")
win.resize(900, 620); pump(0.1)
check(win.play_btn.text() == "Riot Client" and win.play_btn.sizeHint().width() <= win.play_btn.width(),
      "...and its short label fits the small window")
win.resize(1280, 800)
engine._launch_started.clear()
engine.running["valorant"] = True
engine._first_run.add("valorant")
cap, title, btn, on = _live()
check("First session" in title and "READY" not in cap.upper() and win.top_status.text() == "NOT STRETCHED",
      "a first session says so on the card, not 'Ready to play'")
engine._first_run.clear()
engine._session_note["valorant"] = "not_prepared"
check("isn't stretched" in _live()[1] and "press Play stretched" in win.play_btn.toolTip(),
      "started outside: the card and the button's tooltip say what to do")
engine._session_note.clear()
check(win.tray is None or len(win.tray.toolTip()) <= 127, "the tray tooltip fits Windows' limit")
_fine, engine.checks = engine.checks, lambda gid: []
_live()
check(game.action_card.isHidden() and game.view.bar.isVisible() and game.view.live.key == "loading",
      "while the game runs the picture is the status: no card around it (3.8.1)")
check(game.status.isHidden(), "...and the picture says it, not a badge above it too")
game.show_tab("setup"); _live()
check(game.status.isVisible(), "on the other tabs the badge says it")
game.show_tab("resolution"); _live()
engine.checks = lambda gid: [Check("x", "Fine", False, "", problem="Something to fix")]
_live()
check(game.action_card.isVisible() and game.stretch_layout.indexOf(game.action_card) == 1
      and "before your next game" in game.summary_caption.text(), "something to fix during a session: under the sizes, for the next game")
engine.checks = _fine
engine.running["valorant"] = False
cap, title, btn, on = _live()
check(game.action_card.isVisible() and game.checks_bar.isVisible() and game.view.live is None, "...it is back when the game has closed")
check(("Ready to play" in cap or "to fix" in cap) and " on " in title and btn == "Play stretched",
      "afterwards the card is about the next game again")
# a Riot Client that is missing is found out before anything is changed
_asked, _prepared = [], []
real_ask, real_prepare = win._ask, engine.prepare
win._ask = lambda *a: _asked.append(a) or False
engine.prepare = lambda gid: _prepared.append(gid)


def _no_client():
    info = real_found()
    info.launcher = None
    return info


real_found, val.detect = val.detect, _no_client
engine.refresh(quiet=True)
win.play("valorant")
check(len(_asked) == 1 and "Riot Client" in _asked[0][0] and not _prepared and len(launched) == 1,
      "no Riot Client: Play offers it and changes nothing")
val.detect = real_found
win._ask, engine.prepare, val.launch = real_ask, real_prepare, real_launch

val.detect, val.quick_installed = real_detect, real_quick
engine.refresh(quiet=True)

# ---- Aim tab (2.8.0): accounts side by side -----------------------------------------
# Example accounts and invented files only; nothing is read from this PC's VALORANT folder.
from datetime import datetime as _dt                              # noqa: E402
from truestretch import aim as _aim                               # noqa: E402
from truestretch.games.base import ConfigTarget as _Target         # noqa: E402
from truestretch.ui.aim_tab import Account as AccountInfo          # noqa: E402
from datetime import timedelta as _delta                          # noqa: E402
from PySide6.QtWidgets import QPushButton as _QPB2                 # noqa: E402

_cross = _aim.Crosshair(name="Small cross", color=(0, 255, 0), outline=False,
                        inner=_aim.Lines(show=True, thickness=2, length=4, length_vertical=4, offset=2, opacity=1),
                        outer=_aim.Lines(show=False))
_dot = _aim.Crosshair(name="Dot", color=(0, 255, 255), dot=True, dot_size=3, inner=_aim.Lines(show=False),
                      outer=_aim.Lines(show=False))
_mixed = [_aim.Aim("a", "Main account", 0.35, 1.0, 1.0, True, _cross, 4, last_signed_in=True),
          _aim.Aim("b", "Second account", 0.5, 1.0, 1.0, False, _dot, 2),
          _aim.Aim("c", "Third account", 0.35, 1.0, 1.0, True, _cross, 1)]


def _words(widget):
    return " ".join(lbl.text() for lbl in widget.findChildren(QLabel))


at = game.aim
for w, h in ((1280, 800), (900, 620)):
    win.resize(w, h); win.navigate("game:valorant"); game.show_tab("aim"); at.set_demo(_mixed); pump(0.3)
    check(game.tabs.tabText(game.tabs.currentIndex()) == "Game setup" and at.isVisible(),
          f"Aim is under VALORANT › Game setup ({w} px)")
    bar = game.tabs.tabBar()
    check(bar.count() == 3 and bar.tabRect(2).right() <= game.tabs.width(), f"the three tabs fit at {w} px")
    check(at.width() <= game.tabs.width() and all(r.isVisible() and r.width() <= at.width() for r in at.rows),
          f"the three account rows fit at {w} px")
    check(all(r.sound.geometry().right() <= r.width() and r.sens.geometry().left() > r.preview.geometry().right()
              and r.title.width() >= r.title.sizeHint().width() for r in at.rows),
          f"crosshair, full name and the three numbers sit side by side at {w} px")
check(at.state.text() == "2 differences" and at.state.property("badge") == "warning", "the badge counts what differs")
shown = _words(at)
check("Second account turns 1.43× faster than Main account" in shown and "Sensitivity: Aim to 0.35" in shown,
      "the odd account is named with what to type in the game")
check("3D sound isn't the same everywhere" in shown and "different crosshairs" in shown,
      "sound and crosshair differences are listed")
rows = {r.aim.name: r for r in at.rows}
check(rows["Main account"].sens.value.text() == "0.35" and "46.7 cm" in _words(rows["Main account"].sens),
      "each row shows the sensitivity and the turn distance")
check(rows["Second account"].differs == [rows["Second account"].sens, rows["Second account"].sound]
      and not rows["Main account"].differs and not rows["Third account"].differs,
      "only the values that differ from the last account are highlighted")
# naming an account right where it is compared (3.7.5)
_row = at.rows[1]
check(_row.btn_name.isVisible() and _row.name_edit.isHidden(), "each account has a pencil next to its name")
_row.btn_name.click(); pump(0.05)
check(_row.name_edit.isVisible() and _row.title.isHidden() and _row.name_edit.text() == _row.aim.name,
      "the pencil turns the name into a text field")
_row.name_edit.setText("  Smurf   EU "); _row.name_edit.editingFinished.emit(); pump(0.2)
check(engine.gs("valorant")["nicknames"].get(_row.aim.key) == "Smurf EU" and _row.name_edit.isHidden(),
      "Enter saves the name for the whole app")
engine.rename_account("valorant", _row.aim.key, "", "Account 1")
check(_row.aim.key not in engine.gs("valorant")["nicknames"], "an empty name brings VALORANT's own ID back")
at.set_demo(_mixed); pump(0.1)
check(len({r.preview.zoom for r in at.rows}) == 1 and at.rows[0].preview.zoom >= 1,
      "every crosshair is drawn at the same enlargement, so they can be compared")
img = QImage(at.rows[0].preview.size(), QImage.Format_ARGB32)
at.rows[0].preview.render(img)
mid = img.width() // 2
check(img.pixelColor(mid + int(3 * at.rows[0].preview.zoom), mid).green() > 200
      and img.pixelColor(mid, mid).green() < 100 and img.pixelColor(3, 3).green() < 100,
      "the crosshair is painted in its colour, with the gap in the middle")

check(not at.converter.isVisible() and at.convert_toggle.text() == "Show", "the converter for other games is folded (3.7.5)")
at.convert_toggle.click(); pump(0.1)
check(at.converter.isVisible() and at.convert_toggle.text() == "Hide" and at.value.isVisible(), "...Show opens it")
check(at.value.text() == "0.35" and at.source.currentData() == "valorant",
      "the converter starts with the last account's sensitivity")
conv = dict((k, t) for k, _n, t in at.conversions())
check(conv == {"cs2": "1.114", "apex": "1.114", "overwatch": "3.712"}, f"0.35 converts to the other games ({conv})")
check("46.7 cm" in at.turn_line.text() and "eDPI 280" in at.turn_line.text(),
      "turn distance and eDPI under the converter")
at.copy_buttons["cs2"].click(); pump(0.05)
check(app.clipboard().text() == "1.114", "Copy puts the number on the clipboard")
at.source.setCurrentIndex(1); at.value.setText("2"); at._convert(touched=True)
conv = dict((k, t) for k, _n, t in at.conversions())
check(conv == {"valorant": "0.629", "apex": "2", "overwatch": "6.667"} and "eDPI" not in at.turn_line.text(),
      f"it converts from another game too ({conv})")
at.value.setText(""); at._convert(touched=True)
check(all(t == "–" for _k, _n, t in at.conversions()) and not at.copy_buttons["apex"].isEnabled(),
      "nothing typed: no numbers and nothing to copy")
at.set_demo([_aim.Aim("a", "Main account", 0.4, 1.0, 1.0, True, _cross, 1, last_signed_in=True)]); pump(0.1)
check(at.value.text() == "" and at.state.text() == "One account",
      "what the player typed is kept when the accounts change")

at.dpi.setValue(1600); pump(0.1)
check(engine.gs("valorant")["mouse_dpi"] == 1600, "the mouse DPI is saved")
at.set_demo(_mixed); pump(0.1)
check("23.3 cm" in _words(at.rows[0]), "the turn distance follows the DPI")
at.dpi.setValue(800)
at.set_demo([_aim.Aim(a.key, a.name, 0.35, 1.0, 1.0, True, _cross, 1, a.last_signed_in) for a in _mixed]); pump(0.1)
check(at.state.text() == "All aim the same" and at.state.property("badge") == "success"
      and "All 3 accounts aim the same" in _words(at), "matching accounts get a green verdict")
# mouse check (3.7.0): a button in the Aim card, the result remembered, Raw Input Buffer named per account
check(at.btn_mouse.isVisible() and at.btn_mouse.text() == "Check my mouse" and not at.mouse_rate.isVisible(),
      "Aim offers Check my mouse before any check")
from truestretch import mouse as _mouse                          # noqa: E402
_mouse.register, _mouse.unregister = (lambda _hwnd: True), (lambda: True)     # no real Raw Input in a test
_md = at.check_mouse(); pump(0.1)
check(_md.isVisible() and _md.pad.text == "Move your mouse", "Check my mouse opens the mouse check")
_md.set_demo(8000); pump(0.1)
check(_md.pad.text == "8000 Hz" and "Raw Input Buffer" in _words(_md), "the dialog shows the rate and the advice")
_md.accept(); pump(0.2)
check(engine.gs("valorant")["mouse_hz"] == 8000 and at.mouse_rate.isVisible()
      and at.mouse_rate.text() == "Mouse: 8000 Hz" and at.btn_mouse.text() == "Check again",
      "after the check the Aim card shows the rate")
check("Turn on Raw Input Buffer" in _words(at) and "Main account" in _words(at),
      "an 8000 Hz mouse names the accounts without Raw Input Buffer")
engine.gs("valorant")["mouse_hz"] = 1000; at.set_demo(at.aims); pump(0.1)
check("Raw Input Buffer" not in _words(at), "a 1000 Hz mouse adds nothing to the Aim findings")
engine.gs("valorant").pop("mouse_hz", None); engine.gs("valorant").pop("mouse_checked", None)
at.set_demo([]); pump(0.1)
check(at.btn_mouse.isVisible(), "the mouse check is there even before any account played")
check(at.state.text() == "No accounts yet" and not at.new_row.isVisible() and not at.dpi_box.isVisible()
      and "appear here by themselves" in _words(at), "no accounts: a plain explanation, no empty list")

# reading through the engine: one invented account folder, plus the default file that must be skipped
_root = Path(tempfile.mkdtemp(prefix="ts-aimui-"))
_ini = _root / "acc-eu" / "WindowsClient" / "GameUserSettings.ini"
_ini.parent.mkdir(parents=True)
_ini.write_text("[x]\n")
(_root / "acc-eu" / "Windows").mkdir()
(_root / "acc-eu" / "Windows" / "RiotUserSettings.ini").write_text(
    "[Settings]\nEAresFloatSettingName::MouseSensitivity=0.42\nEAresBoolSettingName::EnableHRTF=False\n")


def _target(key, path, **kw):
    return _Target(key=key, label=f"Account {key}", path=path, last_used=_dt(2026, 1, 1), current="",
                   stretched=False, read_only=False, **kw)


real_targets, engine.targets = engine.targets, lambda gid: [
    _target("acc-eu", _ini, last_signed_in=True),
    _target("_default", _root / "WindowsClient" / "GameUserSettings.ini", is_default=True)]
at._demo, at._key = False, None
at.refresh(); pump(0.1)
check(len(at.aims) == 1 and abs(at.aims[0].sens - 0.42) < 1e-9 and at.aims[0].hrtf is False
      and at.aims[0].name.startswith("Account ") and "acc" not in at.aims[0].name and at.aims[0].found,
      "the tab reads each account's own file and skips the default-for-new-accounts file")
check(at.rows[0].sound.value.text() == "Off" and "standard crosshair" in at.rows[0].preview.toolTip(),
      "an account without a saved crosshair says so")
# one list for everything about an account (3.9.1): name, when it played, stretched or not, someone else's
_day = _dt.now().replace(hour=15, minute=41)
_acc = {"a": AccountInfo("a", played=_day), "b": AccountInfo("b", played=_day - _delta(days=1)),
        "c": AccountInfo("c", named=False, played=_dt(2025, 3, 2), state="bars")}
at.set_demo(_mixed, _acc); pump(0.1)
r1, r2, r3 = at.rows
check("Played today, 15:41" in _words(r1) and "Signed in last" in _words(r1) and "Played yesterday" in _words(r2)
      and "Played 02 Mar 2025" in _words(r3), "each account says when it was played")
check(r1.btn_name.text() == "" and r3.btn_name.text() == "Name it", "an account without a name asks for one in words")
check([r.state.text() for r in at.rows] == ["Ready", "Ready", "With Play"], "accounts that differ say how")
_off = [b for b in at.findChildren(_QPB2) if b.text() == "Not my account" and b.isVisible()]
check(len(_off) == 1, "a difference can be answered with Not my account, offered once per account")
_off[0].click(); pump(0.1)
check(at.state.text() == "All aim the same" and "Both accounts aim the same" in _words(at) and not at.rows[1].differs
      and at.rows[1].btn_mine.isVisible(), "someone else's account isn't compared any more")
at.rows[1].btn_mine.click(); pump(0.1)
check(at.state.text() == "2 differences", "It's mine compares it again")
r1 = at.rows[0]
r1.btn_name.click(); r1.name_edit.setText("Half a na"); at._key = None; at.refresh(); pump(0.05)
check(at.rows[0] is r1 and r1.name_edit.text() == "Half a na", "a refresh never takes the list away while a name is typed")
r1.name_edit.setText("Main account"); r1.name_edit.editingFinished.emit(); pump(0.05)
check(not r1.editing(), "...and it goes on afterwards")
at._demo, at._key = False, None
at.refresh(); pump(0.1)
_row, _gs = at.rows[0], engine.gs("valorant")
check(at.new_row.isVisible() and at.new_toggle.isChecked(), "accounts that sign in later have one quiet line")
_row.used.click(); pump(0.4)
check("acc-eu" in _gs["excluded"] and "Stays normal" in _words(at.rows[0]) and not at.rows[0].used.isChecked(),
      "the switch leaves an account normal")
at.rows[0].used.click(); pump(0.4)
check("acc-eu" not in _gs["excluded"] and at.rows[0].used.isChecked(), "...and stretches it again")
at.new_toggle.click(); pump(0.3)
check("_default" in _gs["excluded"], "new accounts can stay normal too")
at.new_toggle.click(); pump(0.3)
_gs["account_numbers"] = {}
engine.targets = real_targets
_known = engine.targets("valorant")
_codes = [t.key for t in _known if not t.is_default]
check([engine.usual_name("valorant", t) for t in _known if not t.is_default] == ["Account 1 · EU", "Account 2 · NA"]
      or sorted(engine.usual_name("valorant", t)[:9] for t in _known if not t.is_default) == ["Account 1", "Account 2"],
      "accounts are numbered, their code is never shown")
_was = dict(_gs["account_numbers"])
engine.targets = lambda gid: list(reversed(real_targets(gid)))
check([engine.usual_name("valorant", t)[:9] for t in engine.targets("valorant") if not t.is_default]
      == [f"Account {_was[k]}" for k in reversed(_codes)], "and keep their number when another one played last")
engine.targets = real_targets
check(engine.account_name("valorant", _codes[0], "x").startswith("Account ") and engine.account_name("valorant", "gone", "Account 99") == "Account 99"
      and engine.account_name("nogame", "x", "Old") == "Old", "Backups uses the same names; a deleted account keeps its old one")
game.show_tab("resolution"); pump(0.05)

# ---- 2.9.0: hotkeys skip keys another program holds; every hint names the working keys -----------------------
from truestretch import hotkeys as _hk                                  # noqa: E402
from truestretch.ui.wrong_dialog import WrongDialog                      # noqa: E402
from PySide6.QtWidgets import QLabel as _QLabel                         # noqa: E402

_held = {}
_taken = {(_hk.MOD_CONTROL | _hk.MOD_ALT, ord("S"))}                    # a recording app holds Ctrl+Alt+S


def _fake_reg(h, i, m, k):
    key = (m & ~_hk.MOD_NOREPEAT, k)
    if key in _taken:
        return False
    _held[i] = key
    return True


if win._hotkeys is not None:
    win._hotkeys.release()                     # give this PC's real keys back; fakes from here on
win._hotkeys = _hk.Hotkeys(_fake_reg, lambda h, i: _held.pop(i, None))
settings.app["hotkeys"] = "auto"
hs = win._register_hotkey()
check(hs.ok and hs.active == "ctrl+alt+shift" and len(_held) == 3, "Ctrl+Alt+S taken: the window falls back by itself")
win.refresh_all(); pump(0.05)
check("Ctrl+Alt+Shift+↑" in game.size_hint.text() and "Ctrl+Alt+Shift+S" in game.auto_hint.text(),
      "the Stretch tab names the keys that work")
check("Ctrl+Alt+S " not in game.size_hint.text() + game.auto_hint.text(), "no hint promises the taken keys")
sp = win.pages["settings"].general
sp.refresh(); pump(0.05)
check(sp.hotkey_combo.currentData() == "auto" and sp.hotkey_combo.count() == 4, "Settings: Automatic selected, 4 choices")
check("already used by another program" in sp.hotkey_hint.text(), "Settings says why the keys moved")
dlg = WrongDialog(win, "valorant", "letterbox")
said = " ".join(lb.text() for lb in dlg.findChildren(_QLabel))
check("Ctrl+Alt+Shift+S twice" in said, "Something is wrong names the working keys")
dlg.choose("keys")
said = " ".join(lb.text() for lb in dlg.findChildren(_QLabel))
check("Another program holds Ctrl+Alt, so" in said and said.count("Taken") == 1 and said.count("Yours") == 1,
      "the key page says which set is taken and which one is yours")
_toggled = []
_toggle, engine.toggle_stretch = engine.toggle_stretch, lambda gid: _toggled.append(gid)
win._on_hotkey("toggle")
check(dlg.lamps["toggle"].lit and not dlg.lamps["more"].lit and not _toggled, "a key pressed here lights up and switches nothing")
dlg.reject()
win._on_hotkey("toggle")
check(_toggled == ["valorant"] and win.key_test is None, "...and works as always once the window is closed")
engine.toggle_stretch = _toggle
dlg.deleteLater()
sp.hotkey_combo.setCurrentIndex(sp.hotkey_combo.findData("ctrl+shift")); pump(0.05)
check(settings.app["hotkeys"] == "ctrl+shift" and _hk.label("toggle") == "Ctrl+Shift+S",
      "picking keys in Settings saves them and registers them at once")
check(sorted(_held.values()) == sorted([(_hk.MOD_CONTROL | _hk.MOD_SHIFT, k) for k in (ord("S"), 0x26, 0x28)]),
      "only the chosen keys are held afterwards")
sp.refresh(); pump(0.05)
check("select text" in sp.hotkey_hint.text(), "Ctrl+Shift carries its warning")
check("Ctrl+Shift+S" in game.auto_hint.text(), "the Stretch tab follows the change")
_taken.add((_hk.MOD_CONTROL | _hk.MOD_SHIFT, 0x28))
win.change_hotkeys("ctrl+shift"); sp.refresh(); pump(0.05)
check(not win.hotkey_ok and "won't work" in sp.hotkey_hint.text(), "a missing key is shown in Settings")
check("Free right now: Ctrl+Alt+Shift." in sp.hotkey_hint.text(), "...with the keys that are free")
check(sp.hotkey_hint.styleSheet() != "", "…in the warning colour")
win._hotkeys.release()
settings.app["hotkeys"] = "auto"

# ---- Power tab (2.10.0): Laptop Play Mode ------------------------------------------------
from truestretch import playmode as _pm                      # noqa: E402
from truestretch.display import Display as _Display           # noqa: E402
from truestretch.pcinfo import Gpu as _Gpu                    # noqa: E402

_BAL = "00000000-0000-0000-0000-000000000000"
_gpus = [_Gpu("NVIDIA GeForce RTX 4060 Laptop GPU", "nvidia", "1"), _Gpu("Intel Iris Xe Graphics", "intel", "1")]
_panel = _Display("\\\\.\\DISPLAY1", "Intel Iris Xe Graphics", True, 1, "Built-in screen", "Built-in screen", True)
_ext = _Display("\\\\.\\DISPLAY2", "NVIDIA GeForce RTX 4060 Laptop GPU", False, 2, "Example 27", "HDMI")
_ext_slow = _Display("\\\\.\\DISPLAY2", "Intel Iris Xe Graphics", False, 2, "Example 27", "HDMI")


class _FakePower:
    """Windows' power mode and charger for the engine: nothing on this PC is touched."""
    def __init__(self):
        self.mode, self.state, self.sets = _BAL, _pm.Power(True, False, 87), []

    def get(self):
        return self.mode

    def put(self, guid):
        self.mode = guid
        self.sets.append(guid)

    def power(self):
        return self.state


_fp = _FakePower()
_real_power = _pm.power
_pm.power = _fp.power
engine.playmode = _pm.PlayMode(get=_fp.get, put=_fp.put, power=_fp.power, fast=lambda: False,
                               path=Path(os.environ["APPDATA"]) / "playmode-test.json")
engine.battery = _pm.BatteryWatch()
engine.power = _fp.state
pt = game.power
for w, h in ((1280, 800), (900, 620)):
    win.resize(w, h); win.navigate("game:valorant"); game.show_tab("power")
    pt.set_demo(_fp.state, _pm.screens([_panel, _ext], _gpus, _panel.device), _BAL, False); pump(0.3)
    check(game.tabs.tabText(game.tabs.currentIndex()) == "Game setup" and pt.isVisible(),
          f"Play Mode is under VALORANT › Game setup on a laptop ({w} px)")
    bar = game.tabs.tabBar()
    check(bar.count() == 3 and bar.tabRect(2).right() <= game.tabs.width(), f"the three tabs still fit at {w} px")
    check(pt.width() <= game.tabs.width() and all(r.isVisible() and r.width() <= pt.width() for r in pt.rows),
          f"both screen rows fit at {w} px")
check(pt.state.text() == "Ready — turns on in game" and pt.source.text() == "Plugged in · battery 87%",
      "plugged in on Balanced: ready, with the charger and battery level")
check("Balanced" in pt.mode_line.text() and "Best performance" in pt.mode_line.text(),
      "the tab says which mode it raises from and to")
check(pt.toggle.isChecked() and pt.warn_toggle.isChecked() and pt.limit_value.text() == "Off"
      and pt.warn_row.isVisible() and not pt.limit_row.isVisible(),
      "both switches on by default; VALORANT's own battery limit hidden while it's off (3.4.0)")
check(len(pt.rows) == 2 and pt.rows[0].pick is None and pt.rows[1].pick is not None
      and "fastest there" in pt.screens_summary.text(), "the screen wired to the card offers Play on this screen")
_gs = engine.gs("valorant")
_before_display = {k: _gs.get(k, d) for k, d in (("display", "primary"), ("display_monitor", ""))}
import dataclasses as _dc                                    # noqa: E402
from truestretch import display as _disp, gpuload as _gl     # noqa: E402
_real_list, _MON = _disp.list_displays, "\\\\?\\DISPLAY#AAA1111#5&111&0&UID100#{x}"
_disp.list_displays = lambda: [_panel, _dc.replace(_ext, monitor=_MON)]
_gs["display_monitor"] = "\\\\?\\DISPLAY#BBB2222#5&222&0&UID200#{x}"        # another screen was chosen before
pt.rows[1].pick.click(); pump(0.1)
check(_gs.get("display") == _ext.device, "Play on this screen picks that screen for VALORANT")
check(_gs.get("display_monitor") == _MON, "...and remembers the monitor itself, not the one chosen before (3.7.7)")
_disp.list_displays = _real_list
_gs.update(_before_display)
engine.save()
game.refresh(); pump(0.05)
check(game.tabs.tabIcon(1).isNull(), "plugged in: no warning icon on the tab")

_fp.state = _pm.Power(True, True, 54, 80)
engine.power = _fp.state
pt.set_demo(_fp.state, _pm.screens([_panel, _ext_slow], _gpus, _ext_slow.device), _BAL, True)
game.refresh(); pump(0.1)
check(pt.state.text() == "Plug in to play" and pt.state.property("badge") == "warning"
      and pt.source.text() == "On battery · 54% · about 1 h 20 min left", "on battery: the tab says plug in")
check(pt.limit_value.text().startswith("On") and pt.limit_row.isVisible() and pt.needs_attention(),
      "VALORANT's battery cap is shown when it's on")
check(pt.rows[1].note.level == "warn" and "isn't connected to your graphics card" in pt.screens_summary.text(),
      "a screen through the built-in chip is a warning")
check(game.tabs.tabIcon(1).isNull(), "on battery: no warning icon on the tab (the laptop section says it)")
_bc = [c for c in engine.checks("valorant") if c.key == "battery"]
check(not _bc, "on battery is not a 'thing to fix before you play' any more (3.0)")
_fp.state = _pm.Power(True, False, 60)
engine.power = _fp.state
check(not [c for c in engine.checks("valorant") if c.key == "battery"], "plugged in: no battery line at all")

pt.set_demo(_pm.Power(False), _pm.screens([_ext_slow], _gpus, _ext_slow.device, laptop=False), _BAL, None); pump(0.1)
check(pt.source.text().startswith("Desktop PC") and not pt.warn_row.isVisible() and not pt.limit_row.isVisible(),
      "desktop PC: no battery rows")
check(not pt.mode_card.isVisible() and not pt.group.isVisible() and pt.screens_card.isVisible(),
      "desktop PC: Your screens without the laptop cards")
check("motherboard" in pt.rows[0].headline.text() and "your PC" in pt.intro.text()
      and "Windows saves" in pt.intro.toolTip(),
      "desktop PC with the monitor in the motherboard port is told so")
pt.set_demo(_pm.Power(False), [], _BAL, None); pump(0.1)
check(not pt.screens_card.isVisible(), "one screen on one graphics card: no screens card")

# Other programs on the graphics card (3.7.7)
_busy = _gl.Load([_gl.App("Google Chrome", 12.4, 6.0, 0.0, (_ext.device,)), _gl.App("Discord", 3.0)], 900, match=True)
_two = [_dc.replace(_panel, gpu="NVIDIA GeForce RTX 4060"), _ext]
_rates = {_panel.device: (75, 75), _ext.device: (144, 144)}
_notes = _pm.screens(_two, _gpus[:1], _panel.device, False, _rates)
for w, h in ((1280, 800), (900, 620)):
    win.resize(w, h)
    pt.set_demo(_pm.Power(False), _notes, _BAL, None, _busy); pump(0.2)
    lr = pt.load_row
    check(lr.isVisible() and lr.width() <= pt.width() and lr.check.geometry().right() <= lr.width(),
          f"the other programs row fits at {w} px")
check("15% of your graphics card in your last match" in lr.title.text() and "Example 27" in lr.apps.text()
      and "Pause the video" in lr.advice.text() and lr.advice.isVisible(), "what took how much, where, and what to do")
check(pt.rows[1].pick is not None and "144 Hz" in pt.screens_summary.text(), "the smoother screen offers Play on this screen")
pt.set_demo(_pm.Power(False), _notes, _BAL, None, _gl.Load([], 1.0)); pump(0.1)
check("Nothing else" in lr.title.text() and not lr.apps.isVisible() and not lr.advice.isVisible(), "nothing found: one line")
pt.set_demo(_pm.Power(False), [], _BAL, None, _busy); pump(0.1)
check(pt.screens_card.isVisible() and pt.screens_title.text() == "Your graphics card"
      and not pt.screens_summary.isVisible(), "one screen, busy match: the card explains it without a screen list")
pt._demo = None
_real_snapshot = _gl.snapshot
engine.gpu_load = None
_gl.snapshot = lambda *a, **k: _gl.Load([_gl.App("Discord", 4.0)], 1.0)
pt.check_load()
check(not lr.check.isEnabled() and "Checking" in lr.title.text(), "Check now: the button waits while it measures")
pump(0.3)
check(engine.gpu_load and "4%" in lr.title.text() and lr.check.isEnabled(), "...and shows the result")


def _no_counter(*_a, **_k):
    raise OSError("no counter")


_gl.snapshot, engine.gpu_load = _no_counter, None
pt.check_load(); pump(0.3)
check("doesn't count" in lr.apps.text() and lr.check.isEnabled(), "Windows without the counter: said in plain words")
_gl.snapshot = _real_snapshot
from truestretch import health as _health                     # noqa: E402
engine._keep_match_load(_busy)
_row = [c for c in _health.checks(engine, "valorant") if c.key == "gpu_load"]
check(_row and _row[0].status == _health.WARN and "Google Chrome 12%" in _row[0].detail, "My PC names it after the match")
_row[0].fix(win); pump(0.2)
check(game.tabs.currentIndex() == 1, "...and Show me opens Game setup")
engine._keep_match_load(_gl.Load([_gl.App("Discord", 3.0)], 900, match=True))
check(not [c for c in _health.checks(engine, "valorant") if c.key == "gpu_load"], "a few percent: My PC stays quiet")
win.navigate("game:valorant"); game.show_tab("power")
pt.set_demo(_pm.Power(True, False, 87), [], _pm.BEST, None); pump(0.1)
check(pt.state.text() == "Already full power", "already on Best performance: said, nothing to raise")
pt.set_demo(_pm.Power(True, False, 87), [], "", None); pump(0.1)
check(pt.state.text() == "Not needed here", "Windows without the slider: said")

# the engine: raised when VALORANT runs, back when it closes, battery sentences through the normal messages
_msgs = []
engine.message.connect(lambda level, text: _msgs.append((level, text)))
pt._demo = None
_fp.state = _pm.Power(True, False, 87)
engine.running["valorant"] = True
engine._tick_power(force=True); pump(0.05)
check(_fp.mode == _pm.BEST and engine.play_mode_active(), "VALORANT running: the engine raises the power mode")
check(any("Play Mode" in t and "Balanced" in t for _, t in _msgs) and settings.app.get("play_mode_seen"),
      "the first time it says what it did")
win._refresh_footer()
check("FULL POWER ON" in win.footer_state.text(), "the footer shows FULL POWER ON")
_n = len(_msgs)
_fp.state = _pm.Power(True, True, 86, 90)
engine._tick_power(force=True); pump(0.05)
check(any(l == "warning" and "Charger unplugged (86%)" in t for l, t in _msgs[_n:]), "charger pulled mid-game: warned")
check(engine.pc.on_battery, "…and the pages know it at once")
settings.app["battery_warnings"] = False
_n = len(_msgs)
_fp.state = _pm.Power(True, True, 15, 10)
engine._tick_power(force=True)
check(not _msgs[_n:], "battery warnings switched off: silence")
settings.app["battery_warnings"] = True
engine.running["valorant"] = False
engine._tick_power(force=True)
check(engine.playmode.active and _fp.mode == _pm.BEST, "closed on battery: waits for the charger")
_fp.state = _pm.Power(True, False, 16)
engine._tick_power(force=True); pump(0.05)
check(_fp.mode == _BAL and not engine.playmode.active, "charger back: the player's Balanced mode returns")
win._refresh_footer()
check("FULL POWER ON" not in win.footer_state.text(), "the footer note is gone")
_sets = len(_fp.sets)
game.show_tab("power"); pt.toggle.click(); pump(0.1)
check(settings.app["play_mode"] is False, "the switch on the tab turns Play Mode off")
engine.running["valorant"] = True
engine._tick_power(force=True)
check(len(_fp.sets) == _sets and _fp.mode == _BAL, "switched off: VALORANT starts and nothing is raised")
engine.set_play_mode(True)
check(_fp.mode == _pm.BEST, "switched on while VALORANT runs: raised at once")
engine.shutdown()
check(_fp.mode == _BAL, "quitting TrueStretch while VALORANT runs puts the power mode back")
engine.running["valorant"] = False
engine.battery.reset()
_pm.power = _real_power


# ---- Design pass 3.2.1: one name per action, no repeated status, plain account words --------------------------
from PySide6.QtWidgets import QPushButton as _QPB            # noqa: E402
_names = {b.text().lower() for b in win.findChildren(_QPB)}
check(not _names & {"rescan", "scan again", "re-check display"} and "check again" in _names,
      "every re-read button is called Check again")
win.navigate("game:valorant"); game.show_tab("resolution"); game.refresh(); pump(0.1)
check(game.avail.isHidden() == bool(engine.stretch_mode("valorant")), "the size row shows only when the size needs a word")
_size = win.size()
win.resize(1000, 640)
win.navigate("game:valorant")
game.show_tab("setup")
pump(0.1)
game.verticalScrollBar().setValue(game.verticalScrollBar().maximum())
_down = game.verticalScrollBar().value()
game.tabs.setCurrentIndex(0)
pump(0.1)
check(_down > 0 and game.verticalScrollBar().value() == 0, "a tab opens at its top, not where the last one was scrolled to")
win.resize(_size)
_custom = game.custom_row.isHidden()
game.custom_row.setVisible(True)
win.grab()
check(all(s.lineEdit().width() >= 60 for s in (game.custom_w, game.custom_h)), "custom size: the numbers are readable")
game.custom_row.setVisible(not _custom)
_keep = engine.gs("valorant")["width"], engine.gs("valorant")["height"]
for _tile, _preset in list(game.tiles):
    engine.gs("valorant").update(width=_preset.width, height=_preset.height)
    game.refresh()
    if game.view.target > 1.004:
        check(game.view.stretch_text() == _preset.aspect, f"picture and tile agree: {_preset.aspect}")
engine.gs("valorant").update(width=_keep[0], height=_keep[1])
game.refresh()
check(game.avail.isHidden() or "works on" not in game.avail.title.text(),
      "a size that simply works isn't repeated under the tiles (the ready card says it)")
check(len(game.size_hint.text()) < 90 and game.size_hint.toolTip(),
      "the size intro is one short line, details in the tooltip")

# ---- 3.6.1 Sunday polish: one Check again on the Stretch tab, a tooltip per size, plain plurals ----------------
_again = [b for b in game.findChildren(_QPB) if b.text().lower() == "check again" and b.isVisibleTo(game)]
check(len(_again) == 1, f"the VALORANT page shows one Check again, not two ({len(_again)})")
check(game.tiles and all(tile.toolTip() for tile, _ in game.tiles), "every stretch size tile says who it's for")
check(not any("most" in t.toolTip() for t, p in game.tiles), "no size claims to be what most players use: nobody counted")
from truestretch.ui.optimize_page import changes as _changes  # noqa: E402
from truestretch.system import count as _count               # noqa: E402
check(_changes(1) == "1 change" and _changes(3) == "3 changes" and _count(0, "account") == "0 accounts",
      "notifications say 1 change / 3 changes, never change(s)")
import re as _re                                              # noqa: E402
_src = "".join(f.read_text(encoding="utf-8") for f in (Path(__file__).resolve().parent.parent / "truestretch").rglob("*.py"))
check(not _re.search(r'f"[^"\n]*\}\s\w+\(s\)', _src), "no player text says 'thing(s)'")


# ---- 3.3.1 safety: worker messages reach the activity list on the UI thread; Windows shutdown ------------------
import threading as _th                                      # noqa: E402
_n = len(engine.history)
_wt = _th.Thread(target=lambda: engine._from_worker.emit("info", "worker says hi"))
_wt.start(); _wt.join()
check(len(engine.history) == _n, "a background thread's message is not added from that thread")
pump(0.1)
check(engine.history and engine.history[-1][2] == "worker says hi",
      "it is added on the UI thread a moment later (match report, Audit 2 F14)")


class _FakeColor:
    preview_until = 5.0
    applied = None

    def __init__(self):
        self.calls = []

    def off(self):
        self.calls.append("off")

    def tick(self, *a, **k):
        self.calls.append("tick")


class _FakePM:
    active = True

    def __init__(self):
        self.calls = []

    def tick(self, running, *a, **k):
        self.calls.append(running)


_real_color, _real_pm = engine.color, engine.playmode
engine.color, engine.playmode = _FakeColor(), _FakePM()
try:
    engine.session_ending()
    check(engine.color.calls == ["off"] and engine.color.preview_until == 0.0 and engine.playmode.calls == [False],
          "Windows shutting down puts Game Color and Play Mode back (Audit 2 F7)")
    engine._tick_color()
    engine._tick_power(force=True)
    check(engine.color.calls == ["off"] and engine.playmode.calls == [False],
          "and the next polls don't turn them on again while Windows shuts down")
    check(engine._ending_until > 0, "the app keeps running (a shutdown can be cancelled)")
finally:
    engine.color, engine.playmode = _real_color, _real_pm
    engine._ending_until = 0.0

# ---- 3.4.0: Thursday simplify - fewer rows, one sentence + tooltip ----------------------------------------------
from truestretch.ui import pages as _pages                       # noqa: E402
sp = win.pages["settings"].general
win.navigate("settings"); pump(0.1)
_app = engine.settings.app
_saved_upd = (_app.get("auto_update", True), _app.get("quiet_update", True))
for mode, want in (("ask", (True, False)), ("off", (False, False)), ("auto", (True, True))):
    sp.update_seg.set_value(mode); sp._update_mode(mode); pump(0.02)
    check((_app["auto_update"], _app["quiet_update"]) == want and sp.update_seg.value() == mode
          and sp.update_hint.text() == _pages.UPDATE_HINTS[mode], f"Keep TrueStretch updated: {mode} sets both switches")
for a, q, mode in ((True, True, "auto"), (True, False, "ask"), (False, True, "off"), (False, False, "off")):
    check(_pages.update_mode({"auto_update": a, "quiet_update": q}) == mode, f"saved switches {a}/{q} read as {mode}")
_app["auto_update"], _app["quiet_update"] = _saved_upd
sp.refresh()
_sw = _words(sp)
check(not hasattr(sp, "t_minimized") and "Start minimized" not in _sw, "Settings: no Start minimized row")
check(not hasattr(sp, "confirm_secs") and not hasattr(sp, "keep") and "Switch back after" not in _sw
      and "backups to keep" not in _sw, "Settings: no Switch back after / backups-to-keep combos")
check("Support file" not in [lb.text() for lb in sp.findChildren(QLabel)] and "Report a problem" in _sw,
      "Settings: support file and the bug form share one row")
check(len(sp.t_reports.row.findChildren(QLabel)[-1].text()) < 60 and sp.t_reports.row.toolTip(),
      "Match report: one short sentence, details in the tooltip")
check(sp.t_status.row.toolTip() and "region code" in sp.t_status.row.toolTip(), "Riot status: privacy detail kept in the tooltip")
win.navigate("game:valorant"); game.show_tab("color"); pump(0.2)
for name, tab in (("Color", game.color), ("Power", game.power), ("Aim", game.aim)):
    check(not any(lb.text().startswith("Fair play") or "Does someone else" in lb.text()
                  for lb in tab.findChildren(QLabel)), f"{name}: no footnote under the tab (3.4.0)")
check("Fair play" in " ".join(lb.toolTip() for lb in game.color.findChildren(QLabel)), "Color: fair play moved into the intro tooltip")
check("Fair play" in game.power.intro.toolTip(), "Power: fair play moved into the intro tooltip")
check(not hasattr(game, "timeout_combo") and "Give up waiting" not in _words(game), "Launch: no Give up waiting row")
check("identity" not in game.gpu_line.text().lower() and "scaling now" not in game.gpu_line.text(),
      "Your graphics: plain words, no driver jargon")

win.resize(1280, 800); win.navigate("game:valorant")
_tails = {}
for _name in ("resolution", "color", "launch"):
    game.show_tab(_name); pump(0.3)
    _open = game.tabs.currentWidget()
    _tails[_name] = _open.height() - _open.sizeHint().height()
check(all(t < 120 for t in _tails.values()), f"every VALORANT tab ends where its content ends, no empty scroll ({_tails})")

# ---- 3.8.3 (was 3.6.0, Advanced): an unplugged chosen screen stays visible above the picture ------------------------------------------------
_gs = engine.gs("valorant")
_saved_display = _gs.get("display", "primary")
_gs["display"] = r"\\.\DISPLAY99"
game.show_tab("resolution"); game.refresh()
check(game.strip.tiles and game.strip.tiles[-1].line() == "Not connected" and not game.strip.tiles[-1].isEnabled()
      and not game.strip.isHidden(), "a second screen that isn't plugged in is shown as 'Not connected', the choice kept")
check(engine.chosen_screen_missing("valorant"), "...and the engine knows it uses the main screen for now")
_gs["display"] = _saved_display
game.refresh()
check(all(t.line() != "Not connected" for t in game.strip.tiles), "...the main display shows normally")
win.resize(900, 620); pump(0.3)
_last = game.custom_tile.mapTo(game.viewport(), game.custom_tile.rect().bottomLeft()).y()
check(game.custom_tile.compact and len({t.y() for t, _p in game.tiles} | {game.custom_tile.y()}) == 1,
      "900 x 620: all five sizes in one row")
check(_last <= game.viewport().height() or not game.action_card.isHidden() and game.stretch_layout.indexOf(game.action_card) == 0,
      f"...and on screen without scrolling ({_last} of {game.viewport().height()} px)")
win.resize(1280, 800); pump(0.3)
check(not game.custom_tile.compact, "1280 px: the tiles are big again")

# ---- 3.8.3: VALORANT is there but wasn't found: the player shows the folder -----------------------------------------
from PySide6.QtWidgets import QFileDialog as _FD, QMessageBox as _MB   # noqa: E402
_was, _dialogs = (engine.info["valorant"].installed, _FD.getExistingDirectory, _MB.information, engine.use_folder), []
engine.info["valorant"].installed = False
game.refresh()
check(not game.btn_find.isHidden(), "not found: 'It's on this PC' is offered next to the sentence")
_MB.information = lambda *a: _dialogs.append(a[2])
try:
    _FD.getExistingDirectory = lambda *a: ""
    check(win.find_game("valorant") is False and not _dialogs, "closing the folder window says nothing")
    _FD.getExistingDirectory = lambda *a: os.environ["APPDATA"]
    check(win.find_game("valorant") is False and "VALORANT.exe" in _dialogs[0], "a wrong folder: told which one it should be")
    engine.use_folder = lambda gid, folder: True
    check(win.find_game("valorant") is True and len(_dialogs) == 1, "the right folder: no window in the way")
finally:
    engine.info["valorant"].installed, _FD.getExistingDirectory, _MB.information, _real_use = _was
    del engine.use_folder
game.refresh()
check(game.btn_find.isHidden() == engine.info["valorant"].installed, "found: the button is gone")

# ---- 3.6.0: started in the tray with Windows, the start-up notices wait for the window --------------------------
from truestretch import hotkeys as _hk                         # noqa: E402
from truestretch.ui import main_window as _mw                  # noqa: E402
_said = []
engine.message.connect(lambda level, text: _said.append((level, text)))
_real_current = _mw.hotkeys.current
_mw.hotkeys.current = lambda: type("S", (), {"ok": False, "fell_back": False, "active": None,
                                             "summary": lambda self: "Hotkeys are taken by another program"})()
try:
    win.hide()
    win._notices_done = False
    win.started_in_tray = True
    win.show()
    pump(0.9)
    _n = [t for _, t in _said if "Hotkeys are taken" in t]
    check(len(_n) == 1, "started in the tray: the hotkey warning appears when the window first opens")
    win.hide()
    win.show()
    pump(0.9)
    check(len([t for _, t in _said if "Hotkeys are taken" in t]) == 1, "...only once, not at every open")
finally:
    _mw.hotkeys.current = _real_current
    win.started_in_tray = False

# ---- 3.7.0 Monday design pass --------------------------------------------------------------------------------
from truestretch.ui.widgets import ToggleSwitch as _TS        # noqa: E402
from truestretch.ui.theme import palette as _pal              # noqa: E402
_off = _TS(False); _off.resize(40, 22)
_img = _off.grab().toImage()
_edge, _track = _img.pixelColor(0, 11).name(), _img.pixelColor(32, 11).name()
check(_edge != _track, f"an off switch has a visible outline ({_edge} around {_track})")
_on = _TS(True); _on.resize(40, 22)
check(_on.grab().toImage().pixelColor(0, 11).name() == _pal()["text"].lower(), "an on switch stays a solid block")
mp.records = []
mp.render()
check(mp.tree.topLevelItemCount() == 1 and mp.tree.topLevelItem(0).isFirstColumnSpanned(),
      "no matches yet: the sentence spans the whole table instead of being cut in the first column")
_sib = [lb.text() for lb in game.gpu_line.parentWidget().findChildren(QLabel)]
check("Your graphics" in _sib, "Advanced › Your graphics: the GPU line sits under its title, not squeezed on the right")

# ---- Wednesday 12-16: Matches table fits a small window; short Optimize values stay on one line -----------------
win.navigate("matches")
mp.records = [{"started": "2026-12-15T20:00:00", "map": "Ascent", "minutes": 34, "fps": 241.0, "slow_share": 0.004,
               "latency": 6.2, "limit": "gpu", "stretch": "1440 x 1080"}]
mp.render()
win.resize(900, 620)
pump(0.3)
check(mp.tree.width() < mp.tree.NARROW and mp.tree.isColumnHidden(6) and mp.tree.isColumnHidden(7),
      f"Matches at 900 px: Limited by + Stretch step aside (table {mp.tree.width()} px)")
_row = mp.tree.topLevelItem(0)
check("graphics card" in _row.toolTip(1) and "1440 x 1080" in _row.toolTip(1),
      f"...and every row's tooltip still says them ({_row.toolTip(1)!r})")
_hbar = mp.tree.horizontalScrollBar()
check(not _hbar.isVisible() or _hbar.maximum() <= 40, f"no wide sideways scroll at 900 px (max {_hbar.maximum()})")
win.resize(1280, 800)
pump(0.3)
check(not mp.tree.isColumnHidden(6) and not mp.tree.isColumnHidden(7), "at 1280 px all columns are back")
mp.records = [dict(mp.records[0], stretch=None)]
mp.render()
check(mp.tree.isColumnHidden(7) and not mp.tree.isColumnHidden(6), "no stretch size known: only Stretch hidden")
mp.records = []
mp.render()
from truestretch.ui import optimize_page as _op            # noqa: E402
from truestretch import optimizer as _opt                  # noqa: E402
_page = win.pages["optimize"]
_it = _opt.Item(id="t", group="windows", title="Keyboard shortcuts", why="", current="Off now, on at sign-in",
                target="Off", state=_opt.IMPROVE)
_r = _op.ItemRow(_page, _it, set())
_vals = [lb for lb in _r.findChildren(QLabel) if lb.text() == _it.current]
_need = _vals[0].fontMetrics().horizontalAdvance(_it.current) if _vals else 0
check(_vals and (_vals[0].minimumWidth() >= _need or _vals[0].minimumWidth() == _op.VALUE_ONE_LINE),
      f"Optimize: a short NOW value gets room for one line ({_need} px text, min {_vals[0].minimumWidth() if _vals else '?'})")

# ---- 3.7.2 (Thursday simplify): fewer cards, one sentence first ------------------------------------------------
from truestretch.ui.widgets import Card as _Card                 # noqa: E402
def _card_of(w):
    while w is not None and not (isinstance(w, _Card) and w.objectName() == "Card"):
        w = w.parentWidget()
    return w
win.resize(1280, 800); win.navigate("game"); pump(0.1)
game.show_tab("display"); pump(0.2)
_disp = game._sections["display"]
_cards = [c for c in _disp.findChildren(_Card) if c.objectName() == "Card"]
check(len(_cards) == 2, f"Advanced › Display: 2 cards (was 4: Display, Switching back, Graphics driver, Windows link) - {len(_cards)}")
check(_card_of(game.revert_exit) is _card_of(game.normal_combo) is _card_of(game.revert_app),
      "the two Switch back toggles sit in the Display card")
_texts = [lb.text() for lb in _disp.findChildren(QLabel)]
check("Right now" not in _texts, "no 'Right now' row (the bottom bar shows the desktop size)")
check(game.normal_combo.toolTip().startswith("Your desktop right now:"), f"the current desktop is in the tooltip ({game.normal_combo.toolTip()})")
check(any(b.text().lower() == "windows display settings" and _card_of(b) is _card_of(game.auto_scaling_toggle)
          for b in _disp.findChildren(QPushButton)), "Windows display settings is a row of the Graphics driver card")
check(all(len(t) <= 90 for t in _texts if t), f"Display tab: every visible sentence is short (longest {max(map(len, _texts))})")
_launch = game._sections["launch"]
_lc = [c for c in _launch.findChildren(_Card) if c.objectName() == "Card"]
check(len(_lc) == 1 and all(_card_of(t) is _card_of(game.patch_combo) for t in game.tweak_toggles.values()),
      f"Launching + Windows tweaks are one card ({len(_lc)})")

# My PC: technical details + activity folded into one "For support" card
win.navigate("mypc"); pump(0.3)
pc = win.pages["mypc"]
check(not pc.support_box.isVisible() and pc.support_toggle.text() == "Show", "My PC › For support starts folded")
check(pc.support_box.isAncestorOf(pc.tech) and pc.support_box.isAncestorOf(pc.activity),
      "technical details and activity live inside the support card")
pc._toggle_support(); pump(0.1)
check(pc.support_box.isVisible() and pc.support_toggle.text() == "Hide" and pc.tech.isVisible(), "Show opens it")
pc._toggle_support(); pump(0.05)
check(not pc.support_box.isVisible(), "Hide folds it again")
check(len(pc.summary_detail.text()) < 70 and "Optimize" in pc.summary_detail.toolTip(),
      f"the summary line is one short sentence ({pc.summary_detail.text()})")

# Power › Your screens: a well-wired screen says it once (detail in the tooltip); a slow one keeps its advice
pt = game.power
pt.set_demo(_pm.Power(True, False, 87), _pm.screens([_Display("\\\\.\\DISPLAY3", "NVIDIA GeForce RTX 4060 Laptop GPU", False, 3, "Example 24", "DP"), _ext_slow], _gpus, _ext_slow.device), _BAL, None); pump(0.1)
_good = [r for r in pt.rows if r.note.level == "good"]
_warn = [r for r in pt.rows if r.note.level == "warn"]
check(_good and all(r.detail.isHidden() and "fastest" in r.toolTip() or r.note.faster for r in _good),
      "good screen rows: no repeated 'fastest way' line, it's in the tooltip")
check(_warn and all(not r.detail.isHidden() for r in _warn), "a screen on the slow port still shows how to fix it")
pt.set_demo(_pm.Power(True, False, 87), [], _pm.BEST, None); pump(0.1)
check(pt.mode_line.text().count(". ") == 0 and "Balanced" in pt.mode_line.toolTip(),
      f"already Best performance: one sentence, the tip behind it ({pt.mode_line.text()})")

# Aim: no footnote under the converter
check(not any(lb.text().startswith("TrueStretch only reads these settings") for lb in game.aim.findChildren(QLabel)),
      "Aim: the read-only footnote moved into the intro tooltip")

# 3.8.4: the stretch as a picture, the own size on its tile, whose size the small window means
from truestretch.ui import live as _live                      # noqa: E402
from truestretch.ui import stretch_view as _sv                # noqa: E402
from PySide6.QtGui import QImage as _QImage, QPixmap as _QPixmap   # noqa: E402
_gs, _native = engine.gs("valorant"), engine.native_mode("valorant")
_kept_size, _kept_pic, _kept_view = (_gs["width"], _gs["height"]), _sv._kept, game.view.pixmap
_gs["width"], _gs["height"] = _native.width - 210, _native.height
win.navigate("game:valorant"); game.show_tab("resolution"); game.refresh(); pump(0.1)
_f = _native.width / (_native.width - 210)
check(game.custom_tile.isChecked() and game.custom_tile.subtitle.endswith(_live.wide(_f)),
      f"an own size says how much wider it is ({game.custom_tile.subtitle})")
game.view.pixmap = _QPixmap()
check(game.share_dialog() is None, "no game picture on this PC: no Share window")
_img = _QImage(3840, 900, _QImage.Format_RGB32); _img.fill(0x445566)
game.view.pixmap = _sv._kept = _QPixmap.fromImage(_img)
_d = game.share_dialog()
check(_d is not None and _d.stretch.size == (_native.width - 210, _native.height) and _d.stretch.native == _native.size
      and abs(_d.stretch.factor - _f) < 0.001 and _d.image is not None, "Share draws exactly the size that is chosen")
_d.deleteLater()
_gs["width"] = _native.width
game.refresh()
check(game.share_dialog() is None and game.custom_tile.subtitle.endswith("No stretch"), "the screen's own size: nothing to share, and it says so")
_gs["width"], _gs["height"] = _kept_size
_sv._kept, game.view.pixmap = _kept_pic, _kept_view
game.refresh()

print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED")
sys.exit(1 if fails else 0)
