"""3.8.1: the picture follows the match, the small window for the second monitor, "Play when I close it" and Check again
in the background. Everything with fakes: no game, screen, driver or window of the real program is touched."""
import os
import sys
import tempfile
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="ts-live-")
os.environ["TRUESTRETCH_SCENE"] = str(ROOT / "docs/assets/app/scene-1.jpg")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(ROOT))
from PySide6.QtCore import QObject, QPoint, QRect, Qt, Signal                # noqa: E402
from PySide6.QtTest import QTest                                             # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton, QWidget             # noqa: E402
app = QApplication([])
from truestretch import display, engine as eng, hotkeys, session, undoall    # noqa: E402
from truestretch.display import Mode                                         # noqa: E402
from truestretch.games.valorant import Valorant                              # noqa: E402
from truestretch.ui import live, main_window, mini_window                    # noqa: E402
from truestretch.ui.base_page import check_again_button                      # noqa: E402
from truestretch.ui.stretch_view import StretchView                          # noqa: E402

fails = []
GID, NATIVE = "valorant", Mode(1920, 1080, 144)
val = Valorant()


def check(ok, what):
    print(("PASS " if ok else "FAIL ") + what)
    if not ok:
        fails.append(what)


class FakeEngine(QObject):
    screen_choices = lambda self, gid: []            # noqa: E731  (one screen: nothing to choose)

    changed = Signal()

    def __init__(self):
        super().__init__()
        self.conf = {"width": 1440, "height": 1080, "auto_match": True}
        self.games = {GID: types.SimpleNamespace(name="VALORANT", presets_for=val.presets_for)}
        self.settings = types.SimpleNamespace(app={"auto_update": False}, saves=0)
        self.settings.save = lambda: setattr(self.settings, "saves", self.settings.saves + 1)
        self.state = types.SimpleNamespace(data={}, stretched=False)
        self.running, self.paused, self.where, self.reason, self.wait = {GID: False}, False, "menu", None, None
        self.signed, self.said, self.taken = False, [], []

    def gs(self, _gid):
        return self.conf

    def native_mode(self, _gid):
        return NATIVE

    def resolved_mode(self, _gid):
        return Mode(self.conf["width"], self.conf["height"], 144), True

    def match_state(self, _gid):
        return self.where

    def display_for(self, _gid):
        return types.SimpleNamespace(device="GAME")

    def notify(self, level, text, **_):
        self.said.append((level, text))

    def scan_pc(self):
        time.sleep(0.2)
        return "scan"

    def apply_scan(self, found):
        self.taken.append(found)

    def session_status(self, _gid):
        if self.wait is not None:
            return session.waiting("VALORANT", self.wait)
        if not self.running[GID]:
            return None
        m = Mode.from_list(self.state.data.get("mode")) if self.state.stretched else None
        return session.playing("VALORANT", self.where, f"{m.width} × {m.height}" if m else None, self.reason, self.signed,
                               self.paused, self.conf["auto_match"])


e = FakeEngine()


def now(where="menu", stretched=None, reason=None, paused=False, auto=True, wait=None, signed=False, running=True):
    e.running[GID], e.where, e.reason, e.paused, e.wait, e.signed = running, where, reason, paused, wait, signed
    e.conf["auto_match"] = auto
    e.state.stretched, e.state.data = bool(stretched), {"mode": [*stretched, 144]} if stretched else {}
    return live.describe(e, GID)


# ---- what the picture says ----------------------------------------------------------------------------------------
check(now(running=False) is None, "no game: the picture compares as before")
s = now("in match", (1440, 1080))
check((s.tone, s.word) == (live.STRETCHED, "1.33× wider") and abs(s.factor - 4 / 3) < 0.001,
      "in a match: stretched now, and exactly as wide as the game")
check(s.keys == [("more", "wider, 1.50×"), ("less", "less, 1.23×"), ("toggle", "normal")], "the three keys say what they give")
e.conf["width"] = 1080
s = now("in match", (1440, 1080))
check(s.word == "1.33× wider", "the label follows the desktop, not the size that was just clicked")
check([k for k, _ in s.keys] == ["less", "toggle"], "the strongest level offers no 'wider'")
e.conf["width"] = 1568
check([k for k, _ in now("in match", (1568, 1080)).keys] == ["more", "toggle"], "the lightest offers no 'less'")
check(now("in match", (1500, 1080)).word == "1.28× wider", "an own size gets its own number")
e.conf["width"] = 1440
s = now()
check(s.word == "Normal" and s.factor == 1.0 and "1440 × 1080, 1.33× wider" in s.line, "in the menu: normal, and what comes next")
s = now(paused=True)
check(s.word == "Paused" and s.keys == [("toggle", "turn it back on")] and "stays normal" in s.line, "paused for the next match")
check(now(auto=False).line.startswith("Automatic stretching is off"), "stretching by hand is said in the menu")
for kw in ({}, {"paused": True}, {"auto": False}):
    s = now("in match", **kw)
    check(s.tone == live.WARNING and s.keys == [("toggle", "stretch now")] and s.factor == 1.0, f"in a match, not stretched ({kw})")
for reason in ("first", "not_prepared", "undone", "drivers_on", "not_ready", "locked"):
    s = now(reason=reason, signed=True)
    check(s.tone == live.WARNING and s.again and s.line and s.caption == "Not stretched" and len(s.word) <= 16 and len(s.line) < 75,
          f"not stretched: the reason in two words and one sentence ({reason}: {s.word})")
check(not now(reason="first").again, "a first session without a sign-in: nothing to press yet")
check(now(wait=3).word == "VALORANT" and now(wait=99).word == "Riot Client" and now(wait=99).tone == live.WARNING,
      "starting, then: look at the Riot Client")
check(all(now(w, reason=r).tip for w in ("starting", "menu", "in match") for r in (None, "locked")), "every state has its whole explanation")

# ---- the picture and its bar ----------------------------------------------------------------------------------------
view = StretchView()
view.setFixedSize(820, 236)
view.show()
view.set_stretch(4 / 3, "1920 × 1080", "1.33× wider")
clicked = []
view.acted.connect(clicked.append)
view.set_live(now("in match", (1280, 1080)))
QTest.qWait(320)
check(abs(view.factor - 1.5) < 0.001 and view.bar.isVisible(), "the picture glides to the match's own width")
split = view.split
QTest.mouseClick(view, Qt.LeftButton, pos=QPoint(600, 40))
QTest.keyClick(view, Qt.Key_Left)
check(view.split == split and not view.moved, "nothing to drag during a session")
hints = view.bar.hints
check(hints["toggle"][1].text() == hotkeys.label("toggle"), "the bar names the live hotkeys")
hints["toggle"][1].click()
check(clicked == ["toggle"], "a click on a key does the same as the key")
check(all(h.geometry().right() <= view.width() for h, _k, _t in hints.values() if h.isVisible()), "all keys fit a small window")
real_state = hotkeys._current
hotkeys._current = hotkeys.State(active="ctrl+alt+shift")
view.set_live(now("in match", (1440, 1080)))
app.processEvents()
check(all(h.geometry().right() <= view.width() for h, _k, _t in hints.values() if h.isVisible()), "...also the long Ctrl+Alt+Shift ones")
hotkeys._current = hotkeys.State(missing=("toggle",))
view.set_live(now("in match", (1440, 1080)))
check(hints["toggle"][1].text() == "Normal" and hints["toggle"][2].text() == "", "a key another program holds becomes a plain button")
hotkeys._current = real_state
view.set_live(now(reason="locked"))
check(view.bar.again.isVisible() and not view.bar.cancel.isVisible() and not any(h.isVisible() for h, _k, _t in hints.values()),
      "not stretched: one sentence and one button")
view.set_live(now(reason="locked"), waiting=True)
check(view.bar.cancel.isVisible() and not view.bar.again.isVisible() and "starts again by itself" in view.bar.line.text(),
      "...then: close the game whenever you like, or cancel")
for state in (now("in match", (1440, 1080)), now(), now(reason="first"), now(wait=99)):
    view.set_live(state)
    pic = view.grab().toImage()
    check(pic.width() == 820 and pic.pixelColor(400, 90).lightness() > 0, f"drawn: {state.key}")
keep, view.pixmap = view.pixmap, type(view.pixmap)()
view.set_live(now("in match", (1440, 1080)))
pic = view.grab().toImage()
check(pic.pixelColor(410, 90) != pic.pixelColor(700, 90), "offline: a plain figure, still as wide as the game's players")
view.pixmap = keep
view.set_live(None)
QTest.qWait(320)
check(abs(view.factor - 4 / 3) < 0.001 and not view.bar.isVisible() and view.stretch_text() == "1.33× wider",
      "the game has closed: comparing again")
view.tested = True
view.grab()
view.close()


# ---- the window's part ------------------------------------------------------------------------------------------------
class Win(QWidget):
    """The real methods of MainWindow on a bare widget."""
    play_says = property(lambda self: self.play_btn.text())

    def __init__(self):
        super().__init__()
        self.engine, self.gid, self.mini, self._again, self._checking = e, GID, None, {}, False
        self.play_btn = QPushButton("Play stretched", self)
        self.played, self.keys, self.fronted = [], [], []
        self.play = lambda gid: self.played.append(gid)
        self._on_hotkey = self.keys.append
        self._refresh_top = lambda: None
        self.bring_to_front = lambda: self.fronted.append(1)


for name in ("check_again", "_show_checking", "open_mini", "mini_closed", "stretch_action", "waits_to_play", "play_when_closed",
             "_game_state", "CHECK_LIMIT_S", "AGAIN_S", "AGAIN_WAIT_MS"):
    setattr(Win, name, getattr(main_window.MainWindow, name))
Win.AGAIN_WAIT_MS = 30
win = Win()

win.stretch_action("again")
check(win.waits_to_play(GID), "Play when I close it: remembered")
e.running[GID] = False
win._game_state(GID, False)
check(win.played == [] and not win.waits_to_play(GID), "the game gets time to save its files first")
QTest.qWait(120)
check(win.played == [GID], "...then it starts again by itself, once")
win.stretch_action("again")
win.stretch_action("again")
win._game_state(GID, False)
QTest.qWait(80)
check(win.played == [GID], "pressed twice = taken back: nothing starts")
win.play_when_closed(GID)
win._again[GID] = time.monotonic() - 1
win._game_state(GID, False)
QTest.qWait(80)
check(win.played == [GID], "closed much later: VALORANT doesn't surprise anybody")
win.play_when_closed(GID)
win._game_state(GID, False)
e.running[GID] = True
QTest.qWait(80)
check(win.played == [GID], "started by hand meanwhile: not a second time")
win.stretch_action("more")
check(win.keys == ["more"], "wider / less / normal go the same way as the hotkeys")

again = check_again_button(win)
again.setParent(win)
began = time.time()
again.click()
check(time.time() - began < 0.15 and again.text() == "Checking…" and not again.isEnabled(), "Check again: the window doesn't stand still")
win.check_again()
for _ in range(100):
    QTest.qWait(10)
    if e.taken:
        break
check(e.taken == ["scan"] and again.text() == "Check again" and again.isEnabled(), "...one look, and the button is back")
Win.CHECK_LIMIT_S = 0.05
again.click()
QTest.qWait(120)
check(again.isEnabled() and e.said[-1][0] == "warning", "a PC that doesn't answer: said, the button works again")
QTest.qWait(300)
check(e.taken == ["scan"], "the late answer changes nothing")


def broken():
    raise OSError("driver")


Win.CHECK_LIMIT_S, e.scan_pc, count = 20, broken, len(e.said)
again.click()
for _ in range(200):
    QTest.qWait(10)
    if again.isEnabled():
        break
check(len(e.said) == count + 1 and again.isEnabled(), f"a failing look never leaves the button on Checking… ({len(e.said) - count}, {again.isEnabled()})")


# ---- the small window ---------------------------------------------------------------------------------------------------
class Screen:
    def __init__(self, x, y, w, h):
        self.r = QRect(x, y, w, h)

    def geometry(self):
        return self.r

    def availableGeometry(self):
        return self.r.adjusted(0, 0, 0, -48)


one, two = Screen(0, 0, 1920, 1080), Screen(1920, 0, 2560, 1440)
spot = mini_window.place(None, [one, two], one)
check(two.availableGeometry().contains(spot), "it opens on the screen the game isn't on")
check(one.availableGeometry().contains(mini_window.place(None, [one, two], two)), "...whichever that is")
check(one.availableGeometry().contains(mini_window.place(None, [one], one)), "one screen: in its corner")
check(mini_window.place([2000, 100, 420, 400], [one, two], one) == QRect(2000, 100, 420, 400), "it comes back where the player left it")
check(one.availableGeometry().contains(mini_window.place([2000, 100, 420, 400], [one], one)), "that screen is gone: on one that's there")
check(mini_window.place(["x", 1], [one], one).width() == mini_window.SIZE[0], "damaged settings: the normal place")
small = mini_window.place(None, [Screen(0, 0, 360, 400)], one)
check(small.width() <= 400, "a tiny screen isn't a problem")
real_pos = display.desktop_position
display.desktop_position = lambda _d=None: (1920, 0)
check(mini_window.game_screen(e, GID, [one, two]) is two, "the game's screen is found by its place on the desktop")
display.desktop_position = lambda _d=None: None
check(mini_window.game_screen(e, GID, [one, two]) is one, "can't tell: the main one")

now(running=False)
win.open_mini()
m = win.mini
check(m.isVisible() and e.settings.app["mini_window"] is True, "it opens, and will come back with the next game")
check(not m.windowFlags() & Qt.WindowStaysOnTopHint, "a plain window: never on top of the game")


def shown():
    """(button text, is it the red one, can it be pressed)"""
    e.changed.emit()
    b = m.main if m.main.isVisible() else m.calm
    check(m.main.isVisible() != m.calm.isVisible(), "one main button at a time") if m.main.isVisible() == m.calm.isVisible() else None
    return b.text(), b is m.main, b.isEnabled()


check(shown() == ("Play stretched", True, True) and m.view.live.word == "1.33× wider", "no game: play from here")
pressed = []
win.play_btn.clicked.connect(lambda: pressed.append(1))
m.main.click()
check(pressed == [1], "...which is the big Play button")
win.play_btn.setText("Riot Client")
now(wait=99, running=False)
check(shown()[0] == "Show Riot Client", "waiting: the Riot Client, written out")
win.play_btn.setText("Get VALORANT")
now(running=False)
check(shown()[0] == "Get VALORANT" and m.view.live.caption == "Not installed yet", "not installed")
win.play_btn.setText("In game")
win.play_btn.setEnabled(False)
now()
check(shown() == ("Skip next match", False, True), "menu: skip the next match")
now(paused=True)
check(shown()[0] == "Stretch again" and "Paused" in m.line.text(), "...and take it back")
now("in match", (1440, 1080))
check(shown() == ("Back to normal", False, True) and m.view.live.tone == live.STRETCHED, "in a match: back to normal")
win.keys.clear()
for b in (m.calm, m.more, m.less):
    b.click()
check(win.keys == ["toggle", "more", "less"], "the buttons do what the hotkeys do")
e.conf["width"] = 1080
shown()
check(not m.more.isEnabled() and "strongest" in m.more.toolTip() and m.less.isEnabled(), "the strongest level: no wider")
e.conf["width"] = 1440
now("in match")
check(shown() == ("Stretch now", True, True), "in a match, normal: stretch now")
now("starting")
check(shown() == ("In game", False, False), "still loading: nothing to press")
now(reason="locked")
check(shown() == ("Play when I close it", True, True), "can't stretch: one button")
m.main.click()
check(win.waits_to_play(GID) and shown()[0] == "Cancel" and "starts again" in m.line.text(), "...and its answer")
m.calm.click()
check(not win.waits_to_play(GID), "taken back from here too")
m.open_app.click()
check(win.fronted == [1], "Open TrueStretch")
m.resize(340, 320)
app.processEvents()
check(m.width() == 340 and all(b.geometry().right() < 340 for b in (m.more, m.open_app)), "everything fits its smallest size")
m.showMinimized()
m.open()
check(not m.isMinimized(), "opening it again brings it back")
m.setGeometry(50, 60, 420, 380)
m.shut()
check(win.mini is None and e.settings.app["mini_window"] and e.settings.app["mini_place"] == [50, 60, 420, 380],
      "TrueStretch quits: it remembers its place and comes back with the next game")
real_screens = main_window.QApplication.screens
main_window.QApplication.screens = staticmethod(lambda: [1])
win._game_state(GID, True)
check(win.mini is None, "one screen: it doesn't open by itself behind the game")
main_window.QApplication.screens = staticmethod(lambda: [1, 2])
win._game_state(GID, True)
check(win.mini is not None and win.mini.testAttribute(Qt.WA_ShowWithoutActivating), "second screen: there with the game, without taking the keyboard")
win.mini.close()
win._game_state(GID, True)
check(win.mini is None and e.settings.app["mini_window"] is False, "closed by the player: it stays closed")
main_window.QApplication.screens = real_screens

# an update never pulls the small window away
from truestretch.ui.update import QuietUpdater                      # noqa: E402
q = types.SimpleNamespace(enabled=lambda: True, release=1, pending_exe=None, busy=False, engine=None,
                          window=types.SimpleNamespace(isVisible=lambda: False, isMinimized=lambda: False, mini=object()))
check("small window" in QuietUpdater.why_not(q), "a quiet update waits while the small window is open")

# ---- "tested" is forgotten together with the settings it was tested with ---------------------------------------------------
fake = types.SimpleNamespace(gs=lambda _g: conf, settings=types.SimpleNamespace(save=lambda: None))
conf = {"stretch_test": {"answer": "fills"}, "prepared": True}
undoall.finish(fake, [GID], ["startup"])
check("stretch_test" in conf, "undoing only the autostart keeps the test")
undoall.finish(fake, [GID], ["monitors"])
check("stretch_test" not in conf and conf["undone"], "Undo everything forgets 'Tested'")

# ---- what Check again says ---------------------------------------------------------------------------------------------------
real_list = display.list_displays
display.list_displays = lambda: [1, 2]
s = types.SimpleNamespace(games=e.games, info={GID: types.SimpleNamespace(installed=True, extra={})},
                          targets=lambda _g: [types.SimpleNamespace(is_default=d) for d in (False, False, True)])
check(eng.Engine.scan_text(s) == "Checked: VALORANT found, 2 accounts, 2 screens.", "Check again says what it found")
s.info[GID].installed = False
check("isn't on this PC" in eng.Engine.scan_text(s), "...also when the game is missing")
s.info[GID].extra["downloading"] = True
check("still downloading" in eng.Engine.scan_text(s), "...or on its way")
display.list_displays = real_list

# ---- the small window says whose size it is ----
from types import SimpleNamespace as _NS                                  # noqa: E402
from truestretch.ui.mini_window import MiniWindow as _Mini                 # noqa: E402
_two = [_NS(title="Example 24", chosen=False), _NS(title="Built-in screen", chosen=True)]
for _choices, _want in ((_two, " on Built-in screen"), (_two[1:], ""), ([], "")):
    _said = _Mini._where(_NS(gid=GID, engine=_NS(screen_choices=lambda gid, c=_choices: c)))
    check(_said == _want, f"{len(_choices)} screens: small window says {_want!r}")

print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED")
sys.exit(1 if fails else 0)
