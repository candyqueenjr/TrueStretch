"""Something is wrong: what each picture finds and repairs (a fake engine: no screen, driver or game), the sound check, the
hotkey look, and the window itself."""
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace as NS

TMP = Path(tempfile.mkdtemp(prefix="ts-wrong-"))
os.environ["APPDATA"] = str(TMP)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
from PySide6.QtCore import Qt                                                # noqa: E402
from PySide6.QtGui import QImage, QPainter                                   # noqa: E402
from PySide6.QtCore import QRectF                                            # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel, QWidget                  # noqa: E402
app = QApplication([])
from truestretch import display, health, hotkeys, repair, session, sound     # noqa: E402
from truestretch.display import DisplayError, Mode                           # noqa: E402
from truestretch.engine import MonitorDriversOn, StretchError                # noqa: E402
from truestretch.repair import FINE, FIXED, NOTE, TODO                       # noqa: E402
from truestretch.ui import theme, wrong_dialog as wd                         # noqa: E402
from demo import FakeEngine                                                  # noqa: E402

fails = []
G = "valorant"


def check(c, t):
    print(("PASS " if c else "FAIL ") + t)
    c or fails.append(t)


def states(a):
    return [s.state for s in a.steps]


def said(a):
    return a.title + " " + " ".join(s.text for s in a.steps)


def playing(state="in match", **kw):
    e = FakeEngine(**kw)
    e.running[G], e.state_ = True, state
    return e


CLOSE_IT = session.playing("VALORANT", "menu", reason="drivers_on")
FIRST = session.playing("VALORANT", "starting", reason="first")

# ---- black bars at the sides
e = FakeEngine()
a = repair.bars(e, G)
check(states(a) == [FIXED] and a.action == "test" and e.calls == ["scaling"], "bars: scaling set again, then look again")
e = FakeEngine()
e.values["auto_scaling"] = False
a = repair.bars(e, G)
check(e.values["auto_scaling"] and states(a) == [FIXED, FIXED], "bars: automatic scaling was off, on again")
a = repair.bars(FakeEngine(accepts=False), G)
check(states(a) == [TODO] and "refused" in said(a), "bars: Windows refuses, never called repaired")
e = FakeEngine(drivers=True, letterboxed=3)
a = repair.bars(e, G)
check(a.action == "drivers" and "prepare" not in e.calls and a.waits, "bars: monitor drivers on, the prompt only after a click")
e = FakeEngine(letterboxed=2)
a = repair.bars(e, G)
check("prepare" in e.calls and "2 VALORANT settings files" in said(a) and a.fixed, "bars: switched off in the game's files")
e = FakeEngine(letterboxed=2)
e.values["undone"] = True
repair.bars(e, G)
check("prepare" not in e.calls, "bars: after Restore normal the game's files stay as they are")
check(repair.bars(FakeEngine(letterboxed=1, prepare_error=MonitorDriversOn("x")), G).action == "drivers", "bars: drivers found late")
a = repair.bars(FakeEngine(letterboxed=1, prepare_error=StretchError("No files.")), G)
check("No files." in said(a) and a.waits, "bars: an error is said")
a = repair.bars(FakeEngine(), G, still=True)
check(states(a)[-2:] == [TODO, TODO] and "Restart" in said(a) and "Picture size" in said(a), "bars twice: restart, then the monitor's menu")
a = repair.bars(playing(status=CLOSE_IT), G)
check(a.action == "again" and "monitor drivers" in said(a), "bars in a session that can't: play again when closed")
check(repair.bars(playing(), G).action == "", "bars in a match: look at the game")
e = FakeEngine(letterboxed=3)
e.info[G].installed = False
check(repair.bars(e, G).action == "test" and "prepare" not in e.calls, "bars without the game: only the screen")

# ---- bars above and below
e = playing(stretched=True)
e.values["auto_match"] = False
a = repair.letterbox(e, G)
check(a.refit and e.values["auto_match"] and states(a) == [FIXED, FIXED], "letterbox in a match: switched once, automatic on again")
a = repair.letterbox(FakeEngine(), G)
check(not a.refit and hotkeys.label("toggle") in said(a) and set(states(a)) == {NOTE}, "letterbox without a match: what to press then")
check(repair.letterbox(playing(status=CLOSE_IT), G).action == "again", "letterbox in a session that can't")

# ---- not stretched
e = FakeEngine()
e.values.update(width=1920, height=1080)
a = repair.slim(e, G)
check(e.values["width"] == 1440 and states(a)[0] == FIXED and "1.33×" in said(a), "slim: a size that doesn't stretch becomes 4:3")
e = FakeEngine(native=Mode(2560, 1600, 60))
e.values.update(width=2560, height=1600)
repair.slim(e, G)
check((e.values["width"], e.values["height"]) == (2048, 1600) or e.values["width"] < 2560, "...on another screen too")
a = repair.slim(FakeEngine(), G)
check(a.action == "test" and states(a) == [FINE, NOTE], "slim: all set up, nothing invented")
e = FakeEngine()
e.values["undone"] = True
check(repair.slim(e, G).action == "play", "slim: put back to normal, Play stretched turns it on")
e = FakeEngine()
e.values["prepared"] = False
check(repair.slim(e, G).action == "play", "slim: never started with Play stretched")
e.unprepared = True
check(repair.slim(e, G).action == "test", "...unless the player set it up by hand")
e = playing()
a = repair.slim(e, G)
check(e.stretched and "wasn't stretched" in said(a) and not a.refit, "slim in a match: stretched now")
a = repair.slim(playing(stretch_error=StretchError("Refused.")), G)
check(a.waits and "Refused." in said(a), "...and an error is said")
check(repair.slim(playing(stretched=True), G).refit, "slim although stretched: switched once")
e = playing("menu", paused=True)
a = repair.slim(e, G)
check(not e.paused and states(a) == [FIXED, FINE], "slim in the menu: the pause is over")
check(repair.slim(playing(status=CLOSE_IT), G).action == "again", "slim in a session that can't")
check(repair.slim(playing("starting", status=FIRST), G).title and repair.slim(playing("starting", status=FIRST), G).waits,
      "slim in the very first session: sign in first")
e = FakeEngine()
e.info[G].installed = False
check("isn't on this PC" in said(repair.slim(e, G)), "slim without the game")

# ---- blurry
e = FakeEngine()
e.values.update(width=1280, height=960)
a = repair.blurry(e, G)
check((e.values["width"], e.values["height"]) == (1440, 1080) and a.fixed, "blurry: another height, same stretch at the screen's own")
a = repair.blurry(FakeEngine(), G)
check(a.action == "lighter" and not a.fixed, "blurry: the size is right, a lighter one is offered")
e = FakeEngine()
e.values["width"] = 1568
check(repair.blurry(e, G).action == "", "...not below the lightest")
check("restart" in said(repair.blurry(FakeEngine(restart=True), G)).lower(), "blurry: the driver needs a restart")

# ---- the desktop is stretched
now = {"mode": Mode(1920, 1080, 144), "error": None}
display.current_mode, display.native_size = (lambda _d=None: now["mode"]), (lambda _d=None: (1920, 1080))


def back(_device=None, persist=True):
    if now["error"]:
        raise now["error"]
    return Mode(1920, 1080, 144)


display.back_to_native = back
e = FakeEngine(stretched=True)
check(repair.stuck(e, G).fixed and not e.stretched, "stuck: switched back")
check(repair.stuck(FakeEngine(stretched=True, reverts=False), G).waits, "stuck: Windows refuses, said")
e = playing(stretched=True)
check(repair.stuck(e, G).action == "normal" and e.stretched, "stuck during a match: only after a click")
check(repair.stuck(FakeEngine(leftover=True), G).fixed, "stuck: a leftover from before")
check(repair.stuck(FakeEngine(), G).action == "display", "stuck: the desktop is fine, Scale is the other reason")
now["mode"] = Mode(1600, 900, 60)
a = repair.stuck(FakeEngine(), G)
check(a.action == "native" and "1600 × 900" in said(a), "stuck: another size, the player decides")
check(repair.use_native(FakeEngine(), G).fixed, "...and the button switches")
now["error"] = DisplayError("Refused.")
try:
    repair.use_native(FakeEngine(), G)
    check(False, "an error reaches the window")
except StretchError as exc:
    check("Refused" in str(exc), "an error reaches the window")

# ---- sound
S = "{B53D940C-B846-4831-9F76-D102B9B725A0}"
check(sound.format_name(S) == "Windows Sonic" and sound.format_name(sound.NONE) == "" == sound.format_name("")
      and sound.format_name("{12345678-0000-0000-0000-000000000000}") == "Spatial sound", "formats by the names players know")
v = {(w, h): sound.verdict(w, h, "Main") for w in ("Windows Sonic", "", None) for h in (True, False, None)}
check([k for k, x in v.items() if x.problem] == [("Windows Sonic", True)], "only both together is a problem")
check(v["", True].key == "game" and not v["", True].fix and v["", False].key == "none", "one or none is fine")
check(v["Windows Sonic", False].key == "windows" and "Auto-Detect" in v["Windows Sonic", False].fix, "Windows' own needs Auto-Detect (Riot 8.0)")
check(v[None, True].key == "unknown" and "both" not in v[None, True].title, "Windows doesn't say: no claim")
found = sound.windows_format()
check(found is None or isinstance(found, str), f"Windows answers on this PC without a crash ({found!r})")
real_rt, sound._WinRt = sound._WinRt, lambda: (_ for _ in ()).throw(OSError("no combase"))
check(sound.windows_format() is None, "older Windows: unknown, no error")
sound._WinRt = real_rt
opened = []
sound.open_uri, sound.subprocess.Popen = opened.append, lambda args: opened.append(args)
build, sound.sys = sound.sys, NS(getwindowsversion=lambda: NS(build=26100))
sound.open_settings()
sound.sys = NS(getwindowsversion=lambda: NS(build=19045))
sound.open_settings()
sound.sys = build
check(opened == ["ms-settings:sound-defaultoutputproperties", ["control.exe", "mmsys.cpl"]], "the right Windows page, also on Windows 10")

ini = TMP / "acc" / "Windows"
ini.mkdir(parents=True)
(TMP / "acc" / "WindowsClient").mkdir()
target = NS(path=TMP / "acc" / "WindowsClient" / "GameUserSettings.ini")
eng = NS(pc=NS(spatial="Windows Sonic"), _session_target=lambda g: target, target_name=lambda g, t: "Main")
hrtf = lambda on: (ini / "RiotUserSettings.ini").write_text(f"[Settings]\nEAresBoolSettingName::EnableHRTF={on}\n")   # noqa: E731
hrtf(True)
row = health.sound_row(eng, G, "VALORANT")
check(row.status == health.WARN and "Main" in row.detail and row.fix, "My PC warns when both are on")
hrtf(False)
check(health.sound_row(eng, G, "VALORANT").status == health.GOOD, "...and only then")
eng.pc.spatial = None
check(health.sound_row(eng, G, "VALORANT") is None, "unknown: no row")

# ---- hotkeys: which are free
held, taken = {}, set()


def register(_h, i, mods, vk):
    key = (mods & ~hotkeys.MOD_NOREPEAT, vk)
    if key in taken or key in held.values():
        return False
    held[i] = key
    return True


CTRL_ALT, CTRL_SHIFT = hotkeys.MOD_CONTROL | hotkeys.MOD_ALT, hotkeys.MOD_CONTROL | hotkeys.MOD_SHIFT
keys = hotkeys.Hotkeys(register, lambda _h, i: held.pop(i, None))
keys.apply(1, "auto")
s = keys.look(1)
check(s.free == {"ctrl+alt": (), "ctrl+alt+shift": (), "ctrl+shift": ()} and s.ok and len(held) == 3, "all free, and ours are back")
taken.add((CTRL_ALT, ord("S")))
s = keys.look(1)
check(s.free["ctrl+alt"] == ("toggle",) and s.active == "ctrl+alt+shift" and s.fell_back, "a taken key is found and avoided")
s = keys.apply(1, "ctrl+alt")
check(s.missing == ("toggle",) and "Free right now: Ctrl+Alt+Shift and Ctrl+Shift." in s.summary() and len(held) == 2,
      "a choice that is taken names the free ones")
taken |= {(m, ord("S")) for m in (CTRL_SHIFT, CTRL_ALT | hotkeys.MOD_SHIFT)}
check("Pick other keys here" in keys.apply(1, "ctrl+alt").summary(), "none free: no empty promise")

# ---- the window
theme.load_fonts()


class Window(QWidget):
    def __init__(self, engine):
        super().__init__()
        self.engine, self.did, self.key_test, self.state = engine, [], None, hotkeys.State(free={k: () for k, *_ in hotkeys.SETS})
        for name in ("test_stretch", "play_when_closed", "change_hotkeys"):
            setattr(self, name, lambda *a, n=name: self.did.append(n))
        self.play = lambda gid, launch=True: self.did.append(f"play {launch}")
        self.stretch_action = lambda action, gid: self.did.append(action)
        self.waits_to_play = lambda gid: False
        self.report_problem = lambda: self.did.append("report")
        self.look_at_keys = lambda: self.state


def pump(seconds=0.05):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


def text(d):
    return " ".join(lb.text() for lb in d.page.findChildren(QLabel))


e = FakeEngine()
e.notify = lambda *a, **k: None
e._session_target, e.target_name = (lambda g: target), (lambda g, t: "Main")
e.step_stretch = lambda g, way: e.values.update(width=1568)
e.toggle = e.toggle_stretch
w = Window(e)
d = wd.WrongDialog(w, G)
d.setAttribute(Qt.WA_DontShowOnScreen)
d.show()
check(len(d.tiles) == 8 and d.stack.currentIndex() == 0 and not d.btn_action.isVisible(), "eight pictures, no wrong button")
d.tiles["bars"].click()
check(d.stack.currentIndex() == 1 and d.btn_action.text() == "TEST STRETCH" and d.btn_action.isVisible(), "a click: the answer and its button")
d.picture.move_.setDuration(20)
pump(0.6)
check(d.picture.done == 1.0, "repaired: the picture changes")
d.btn_action.click()
check(not d.isVisible() and d.after and not w.did, "Test stretch: this window closes first")
d.after()
check(w.did == ["test_stretch"], "...then the test opens")

d = wd.WrongDialog(w, G, "bars", True)
pump(0.5)
check("Picture size" in text(d) and d.picture.done == 0.0, "bars again: next steps, and the picture stays broken")
d.back()
check(d.stack.currentIndex() == 0 and d.key is None, "back to the pictures")
e.drivers = True
d.choose("bars")
d._act()
w.did.clear()
d.after()
check(w.did == ["play False"], "monitor drivers: prepared, the game isn't started")
e.drivers = False

wd.REFIT_MS = 30
e.running[G], e.state_, e.stretched, e.calls = True, "in match", True, []
real_shot, wd.QTimer = wd.QTimer, wd.QTimer
e_timer = QWidget()                                                      # singleShot wants a QObject as context


class ShotTimer(wd.QTimer):
    @staticmethod
    def singleShot(ms, *rest):
        real_shot.singleShot(ms, rest[-1])


wd.QTimer = ShotTimer
d = wd.WrongDialog(w, G, "letterbox")
check(not e.stretched, "in a match: normal first...")
pump(0.15)
check(e.stretched and not e.paused and e.calls[-2:] == ["toggle", "stretch"], "...and stretched again by itself")
d.choose("letterbox")
e.state_ = "menu"
pump(0.15)
check(not e.stretched, "the match ended in between: the menu isn't stretched")
wd.QTimer = real_shot
e.running[G], e.paused = False, False

d.choose("blurry")
d._act()
check("1568 × 1080" in text(d) and not d.btn_action.isVisibleTo(d), "a lighter stretch is used and said")
now.update(mode=Mode(1600, 900, 60), error=None)
d.choose("stuck")
d._act()
check("1920 × 1080 now" in text(d), "the screen's own size by a click")
now["error"] = DisplayError("Refused.")
d.choose("stuck")
d._act()
check("Refused." in text(d), "refused: said in the window")
real_slim, repair.slim = repair.slim, lambda *_: 1 / 0
d.choose("slim")
check("That didn't work" in text(d), "a repair that throws never takes the help away")
repair.slim = real_slim

d.choose("code")
d.code_field.setText("VAN 9003")
check("Secure Boot" in d.code_meaning.text() and d.code_fix.text(), "an error code is explained while typing")
d.code_field.setText("")
check(d.code_meaning.text() == "", "...and gone with the text")

d.choose("keys")
w.key_test("more")
check(d.lamps["more"].lit and not d.lamps["less"].lit, "a key that arrives lights up")
d.choose("code")
check(w.key_test is None, "another page: the keys work as always")
w.state = hotkeys.State("ctrl+shift", "ctrl+shift", ("less",), (), {"ctrl+alt": (), "ctrl+alt+shift": (), "ctrl+shift": ("less",)})
w.did.clear()
d.choose("keys")
check(w.did == ["change_hotkeys"], "a chosen set that is taken: free keys are picked by themselves")
w.state = hotkeys.State("auto", "ctrl+alt", ("less",), (), {"ctrl+alt": ("less",), "ctrl+alt+shift": ("less",), "ctrl+shift": ()})
w.did.clear()
d.choose("keys")
check(not w.did and "keys that are free" in text(d), "only Ctrl+Shift is free: the player decides")
d._use_keys("ctrl+shift")
check(w.did == ["change_hotkeys"], "...with one click")

answers = ["Windows Sonic"]
sound.windows_format = lambda: answers[0]
hrtf(True)
d.choose("sound")
pump(0.3)
check(d.verdict.key == "both" and d.btn_action.text() == "OPEN WINDOWS SOUND" and d.listen.isActive(), "two 3D sounds: found")
opened.clear()
d._act()
check(len(opened) == 1 and d.isVisibleTo(None) is not None, "...and the Windows page opens")
answers[0] = ""
d._hear()
pump(0.3)
check(d.verdict.key == "game" and not d.btn_action.isVisibleTo(d), "switched off in Windows: noticed by itself")
kept = d.picture
d._hear()
pump(0.3)
check(d.picture is kept, "nothing new: the page isn't rebuilt")
d.back()
check(not d.listen.isActive(), "listening ends with the page")
d._show_sound("Windows Sonic")
check(d.stack.currentIndex() == 0, "a late answer doesn't open the page again")
d._report()
check("report" in w.did, "Still wrong: support file and form")
d.reject()

for name in ("dark", "light"):
    theme.set_theme(name)
    for key in wd.TITLES:
        shots = []
        for done in (0.0, 1.0):
            image = QImage(300, 180, QImage.Format_ARGB32)
            image.fill(0)
            painter = QPainter(image)
            wd.draw_problem(painter, QRectF(0, 0, 300, 180), key, done)
            painter.end()
            shots.append(image)
        check(shots[0] != QImage(300, 180, QImage.Format_ARGB32) and (key == "code" or shots[0] != shots[1]),
              f"{name}: the picture of {key} is drawn and changes when repaired")

print("ALL PASSED" if not fails else f"{len(fails)} FAILED")
sys.exit(bool(fails))
