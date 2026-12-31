"""Screenshots of every screen at several window sizes and in both themes (real fonts, invisible window).

    SHOT_SIZES   1440x900,1100x760,900x620          window sizes
    SHOT_THEMES  dark                                dark, light or dark,light
    SHOT_PAGES   see ALL_PAGES                       pages, tabs and dialogs to capture
    SHOT_OUT     tests/out                           where the PNGs go
    SHOT_SCROLL  0                                   0.5 / 1: scroll long pages to the middle / bottom

SHOT_PREFIX=1: the theme in every file name, also with one theme (tools/qa.py runs the themes side by side).
SHOT_SCREENS=2560x1600,1920x1080: invented monitors of these sizes instead of the real ones (the first is the main one), to
see every screen shape. SHOT_SCREENS defaults to a desk monitor and a laptop screen for the page game:valorant:two only.
SHOT_LANG=es: the app in that language; texts without a translation are listed in <SHOT_OUT>/unknown.txt.
SHOT_PUBLIC=1: neutral monitor names (for anything published, e.g. the social videos).
Pages: game:valorant (+ :ready / :custom / :offline / :problems / :servers / :color / :aim / :aim-same / :power / :power-battery / :power-desktop / :accounts / :display / :launch), optimize (example settings; + :open / :back / :done / :first / :result / :everything), matches (example data), matches:empty, mypc, settings (+ :backups / :about).
Dialogs: welcome:0 … welcome:4, update, troubleshoot, confirm, report, changes (example Your changes list), mouse (:8000),
mini (the small window; :match / :menu / :first ...), share (:tall / :saved).
Never run while VALORANT is running (it constructs an Engine)."""
import os, sys, tempfile, time
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace as NS
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="ts-shots-")
SCALE = float(os.environ.get("SHOT_SCALE", "1"))
if SCALE != 1:
    os.environ["QT_SCALE_FACTOR"] = str(SCALE)
os.environ.setdefault("TRUESTRETCH_SCENE", str(Path(__file__).resolve().parents[1] / "docs/assets/app/scene-1.jpg"))
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import example_game
GAME = example_game.make()              # an invented VALORANT: the same pictures on every PC, with or without the game
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
from PySide6.QtWidgets import QApplication, QDialog
app = QApplication([])
example_game.use(GAME)
import shutil                                                # noqa: E402
from truestretch.games.valorant import Valorant as _Game      # noqa: E402
for copy in GAME.glob("VALORANT/Saved/Config/*/WindowsClient/OmenAI"):
    shutil.rmtree(copy)
_detect = _Game.detect


def _usual_place(self):
    """The invented game, shown where most players have it (never a folder of this PC in a picture)."""
    info = _detect(self)
    info.install_dir = Path("C:/Riot Games/VALORANT/live")
    return info


_Game.detect = _usual_place
from truestretch import display, updater
from truestretch.settings import Settings
from truestretch.games import GAMES
from truestretch.engine import Engine
from truestretch.ui import theme
sys.path.insert(0, str(Path(__file__).resolve().parent))
import demo                                                  # noqa: E402
from truestretch.ui.main_window import ConfirmResolutionDialog, MainWindow

if os.environ.get("SHOT_PUBLIC"):   # pictures that get published (social videos): never this PC's monitor names
    _own_title = display.Display.title.fget                       # the example screens keep their invented names
    display.Display.title = property(lambda self: _own_title(self) if self.built_in or self.name.startswith("Example")
                                     else "Main monitor" if self.primary else "Second monitor")

def invent_screens(spec):
    """Invented monitors for this process: nothing on the PC is asked or switched."""
    sizes = [tuple(int(v) for v in s.split("x")) for s in spec.split(",")]
    names = [("Example 24", "HDMI", False), ("Built-in screen", "Built-in screen", True), ("Example 27", "DisplayPort", False)]
    fakes = [display.Display(rf"\\.\DISPLAY{i + 1}", "NVIDIA GeForce RTX 4060", i == 0, i + 1, *names[i % 3], size,
                             "\\\\?\\DISPLAY#AAA%d#5&1&0&UID%d#{x}" % (i, 100 + i)) for i, size in enumerate(sizes)]
    if len(sizes) == 1 and sizes[0] in ((1366, 768), (2560, 1600), (1920, 1200)):
        import dataclasses
        fakes = [dataclasses.replace(fakes[0], name="Built-in screen", connection="Built-in screen", built_in=True)]
    by_name = {f.device: f for f in fakes}

    def modes(device=None):
        w, h = by_name.get(device, fakes[0]).native
        listed = [(w, h), (round(h * 4 / 3), h), (1280, 960), (1024, 768)]
        return [display.Mode(a, b, hz) for a, b in listed if a <= w and b <= h for hz in (144, 60)]
    display.list_displays = lambda: list(fakes)
    display.available_modes = modes
    display.current_mode = display.saved_mode = lambda device=None: modes(device)[0]
    display.mode_accepted = lambda mode, device=None: True
    display.native_size = lambda device=None: by_name.get(device, fakes[0]).native
    display.set_mode = display.back_to_native = display.restore_saved_mode = lambda *a, **k: None


REAL_DISPLAY = {n: getattr(display, n) for n in ("list_displays", "available_modes", "current_mode", "saved_mode", "mode_accepted",
                                                 "native_size", "set_mode", "back_to_native", "restore_saved_mode")}
if os.environ.get("SHOT_SCREENS"):
    invent_screens(os.environ["SHOT_SCREENS"])

OUT = Path(os.environ.get("SHOT_OUT", str(Path(__file__).resolve().parent / "out")))
OUT.mkdir(parents=True, exist_ok=True)
SIZES = [tuple(int(v) for v in s.split("x")) for s in os.environ.get("SHOT_SIZES", "1440x900,1100x760,900x620").split(",")]
THEMES = os.environ.get("SHOT_THEMES", "dark").split(",")
ALL_PAGES = ("game:valorant,game:valorant:servers,game:valorant:color,game:valorant:aim,game:valorant:power,game:valorant:power-battery,game:valorant:power-desktop,game:valorant:accounts,game:valorant:setups,game:valorant:setups-changed,game:valorant:setups-two,game:valorant:live-setups,game:valorant:display,game:valorant:launch,"
             "optimize,optimize:open,optimize:back,optimize:done,optimize:first,optimize:result,optimize:everything,matches,"
             "matches:empty,mypc,settings,settings:backups,settings:about,welcome:0,welcome:1,welcome:2,welcome:3,welcome:3-fills,welcome:3-bars,welcome:3-still,welcome:4,"
             "game:valorant:ready,game:valorant:two,game:valorant:unplugged,game:valorant:missing,welcome:1-missing,game:valorant:custom,game:valorant:offline,game:valorant:problems,"
             "game:valorant:tested,game:valorant:bars,game:valorant:live-waiting,game:valorant:live-first,game:valorant:live-menu,game:valorant:live-match,"
             "game:valorant:live-starting,game:valorant:live-outside,game:valorant:live-again,game:valorant:live-paused,game:valorant:live-native,game:valorant:live-offline,"
             "mini,mini:match,mini:menu,mini:first,"
             "share,share:tall,share:saved,setup,setup:laptop,setup:same,setup:rename,undoall,remove,remove:nothing,remove:last,remove:two,remove:partial,"
             "welcome:1-downloading,welcome:4-downloading,welcome:4-bars,update,troubleshoot,troubleshoot:bars,troubleshoot:still,troubleshoot:drivers,troubleshoot:letterbox,troubleshoot:slim,troubleshoot:blurry,troubleshoot:stuck,troubleshoot:keys,troubleshoot:taken,troubleshoot:sound,troubleshoot:sound-fine,troubleshoot:code,troubleshoot:low,troubleshoot:small,troubleshoot:small-still,troubleshoot:small-taken,confirm,report,mouse,mouse:8000")
PAGES = os.environ.get("SHOT_PAGES", ALL_PAGES).split(",")
SCROLL = float(os.environ.get("SHOT_SCROLL", "0"))
settings = Settings({g.id: g.default_settings() for g in GAMES})
settings.app["onboarded"] = True
settings.app["auto_update"] = False
theme.load_fonts(); theme.set_theme(THEMES[0])
from truestretch import language                              # noqa: E402
from truestretch.ui import translate                         # noqa: E402
language.unknown = set()                                     # SHOT_LANG=es: what still came up in English goes into a file
settings.app["language"] = translate.use(os.environ.get("SHOT_LANG", "en"))
app.setStyleSheet(theme.stylesheet())
e = Engine(settings); e.timer.stop()
e.pc.vanguard_installed = True                               # part of the invented game
gs = e.gs("valorant")
gs["width"], gs["height"] = 1440, 1080
gs["nicknames"] = {t.key: ("Main account" if i == 0 else f"Account {i + 1}") for i, t in enumerate(e.targets("valorant"))}
from truestretch import place as _place                     # noqa: E402
_place.available, _place.listed = (lambda: True), (lambda: False)     # like the .exe; the Start menu isn't read or changed
win = MainWindow(e)
from truestretch.gpuload import Load as _Load                 # noqa: E402
e.gpu_load = _Load([], 1.0)                                 # never the programs of this PC in a picture
win.setWindowOpacity(0.0)
win.show()
win.apply_theme()


def pump(seconds=0.3):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.02)


def wait_for(cond, tries=400):
    for _ in range(tries):
        pump(0.05)
        if cond():
            return


def demo_pings():
    """Example ping measurements (nobody's real connection): Europe, 9 game starts, Frankfurt preferred and lowest."""
    base = {"aws-euc1-prod.eu-gp-frankfurt-1": 24, "aws-euw3-prod.eu-gp-paris-1": 31, "aws-euw2-prod.eu-gp-london-1": 36,
            "aws-waw1-prod.eu-gp-warsaw-1": 38, "aws-eun1-prod.eu-gp-stockholm-1": 42, "aws-eus2-prod.eu-gp-madrid-1": 47,
            "aws-ist1-prod.eu-gp-istanbul-2": 61, "aws-ksa1-prod.eu-gp-riyadh-1": 98, "aws-aps1-prod.eu-gp-mumbai-1": 142,
            "aws-afs1-prod.eu-gp-capetown-1": 171, "aws-apne1-prod.eu-gp-tokyo-1": 251}
    demo, t0 = [], datetime(2026, 11, 12, 18, 30)
    for i in range(9):
        pods = {pod: ms + (i * 7 + len(pod)) % 5 - 2 for pod, ms in base.items()}
        demo.append({"when": (t0 + timedelta(hours=27 * i)).isoformat(timespec="seconds"), "pods": pods,
                     "preferred": ["aws-euc1-prod.eu-gp-frankfurt-1"]})
    return demo


def demo_power(kind="power"):
    """Example laptop / PC for the Power tab (nobody's real hardware): (Power, notes, power mode, battery limit, what
    other programs took from the graphics card)."""
    from truestretch import playmode
    from truestretch.gpuload import App, Load
    D1, D2 = r"\\.\DISPLAY1", r"\\.\DISPLAY2"
    match = Load([App("Google Chrome", 12.4, 6.0, 0.0, (D2,)), App("Discord", 3.1, 0.0, 0.0, (D2,))], 1900, match=True)
    from truestretch.display import Display
    from truestretch.pcinfo import Gpu
    gpus = [Gpu("NVIDIA GeForce RTX 4060 Laptop GPU", "nvidia", "1"), Gpu("Intel Iris Xe Graphics", "intel", "1")]
    panel = Display(r"\\.\DISPLAY1", "Intel Iris Xe Graphics", True, 1, "Built-in screen", "Built-in screen", True)
    balanced = "00000000-0000-0000-0000-000000000000"
    if kind == "power-battery":
        ext = Display(r"\\.\DISPLAY2", "Intel Iris Xe Graphics", False, 2, "Example 27", "HDMI")
        return (playmode.Power(True, True, 54, 80, False), playmode.screens([panel, ext], gpus, ext.device),
                balanced, True, Load([App("Discord", 2.0, 0.0, 0.0, (D1,))], 1.0))
    if kind == "power-desktop":
        gpus = [Gpu("NVIDIA GeForce RTX 4060", "nvidia", "1")]
        one = Display(D1, "NVIDIA GeForce RTX 4060", True, 1, "Example 24", "HDMI")
        two = Display(D2, "NVIDIA GeForce RTX 4060", False, 2, "Example 27", "DisplayPort")
        return (playmode.Power(False), playmode.screens([one, two], gpus, one.device, laptop=False,
                                                        rates={D1: (75, 75), D2: (144, 144)}), balanced, None, match)
    ext = Display(r"\\.\DISPLAY2", "NVIDIA GeForce RTX 4060 Laptop GPU", False, 2, "Example 27", "HDMI")
    return (playmode.Power(True, False, 87, None, False), playmode.screens([panel, ext], gpus, panel.device,
                                                                               rates={D1: (144, 144), D2: (165, 165)}),
            balanced, False, match)


def demo_aims(same=False):
    """Example accounts (nobody's real settings): the second one turns faster unless `same`."""
    from truestretch.aim import Aim, Crosshair, Lines
    dot = Crosshair(name="Dot", color=(0, 255, 255), outline=True, outline_opacity=1, dot=True, dot_size=3,
                    inner=Lines(show=False), outer=Lines(show=False))
    cross = Crosshair(name="Small cross", color=(0, 255, 0), outline=False, dot=False,
                      inner=Lines(show=True, thickness=2, length=4, length_vertical=4, offset=2, opacity=1),
                      outer=Lines(show=False))
    return [Aim("a", "Main account", 0.35, 1.0, 1.0, True, cross, 4, last_signed_in=True),
            Aim("b", "Second account", 0.35 if same else 0.5, 1.0, 1.0, True if same else False,
                cross if same else dot, 2),
            Aim("c", "Ranked with friends", 0.35, 1.0, 1.0, True, cross, 1)]


def demo_accounts(kind="aim"):
    """What the list says besides the aim. "accounts": one without a name, one someone else's, one left normal."""
    from truestretch.ui.aim_tab import Account
    t = datetime.now().replace(hour=15, minute=41)
    if kind != "accounts":
        return {k: Account(k, played=t - timedelta(days=d)) for k, d in (("a", 0), ("b", 1), ("c", 12))}
    return {"a": Account("a", played=t), "b": Account("b", played=t - timedelta(days=1), mine=False, used=False),
            "c": Account("c", named=False, played=t - timedelta(days=12), state="bars")}


def demo_setups(kind):
    """Example setups; "changed": something else is set now. For the page and nothing else (never saved)."""
    from truestretch import setups
    native = e.native_mode("valorant").size
    presets = e.games["valorant"].presets_for(*native)
    gs["setups"] = []
    base = dict(refresh="max", play_mode=None, native=list(native))
    setups.save(gs, "Ranked", dict(base, size=[gs["width"], gs["height"]], color=True, level="medium"))
    setups.save(gs, "Fun", dict(base, size=[presets[-1].width, presets[-1].height], color=True, level="max"))
    setups.save(gs, "Practice", dict(base, size=[presets[0].width, presets[0].height], color=False, level="medium"))
    gs.update(game_color=kind != "changed", game_color_level="medium")


def demo_status():
    return {"region": "eu", "name": "Europe", "entries": [], "older": [], "checked": datetime(2026, 11, 22, 20, 15)}


FAKE_RELEASE = updater.Release(
    version="9.9.9", tag="v9.9.9", url="https://example.invalid/release", download="", size=23_000_000, sha256="",
    notes="## TrueStretch 9.9.9 — Example\n\n**What's new**\n- An example entry for the screenshot.\n- Another one.\n\n"
          "**What's fixed**\n- A fix.\n\nAlready using TrueStretch? It updates itself.")


def _raise(text):
    def run(_hwnd):
        raise OSError(text)
    return run


def demo_live(kind=""):
    """Example moments between Play stretched and the end of a game (nothing is started): live-starting, -waiting,
    -first, -outside, -locked, -menu, -paused, -match, -native. Empty: the game isn't running."""
    for box in (e._launch_started, e._session_note, e._first_run, e._signed_in_seen):
        box.clear()
    e.running["valorant"], e._start_checked = kind not in ("", "starting", "waiting"), {"valorant"}
    e.state.data.pop("stretched", None)
    e.paused = kind == "paused"
    win._again.clear()
    watcher = e.watchers["valorant"]
    watcher.reset()
    if kind in ("starting", "waiting"):
        e._launch_started["valorant"] = time.monotonic() - (3600 if kind == "waiting" else 0)
    elif kind == "first":
        e._first_run.add("valorant")
        e._signed_in_seen.add("valorant")
    elif kind == "outside":
        e._session_note["valorant"] = "not_prepared"
    elif kind == "again":                   # the player has pressed "Play when I close it"
        e._session_note["valorant"] = "locked"
        win._again["valorant"] = time.monotonic() + 600
    if kind in ("menu", "first", "outside", "again", "paused"):
        watcher.map, watcher.ready = "MainMenuV2", True
    elif kind == "native":
        watcher.map, watcher.ready = "Ascent", True
    elif kind == "match":                   # only in memory: never saved, the screen isn't touched
        watcher.map, watcher.ready = "Ascent", True
        e.state.data.update(stretched=True, game="valorant", mode=[1440, 1080, 144])


_real_checks = e.checks


def demo_stretch(kind):
    """States of the Stretch tab: ready (nothing to fix), custom (own size), offline (no picture yet), problems (two)."""
    import dataclasses
    fine = lambda gid: [dataclasses.replace(c, ok=True) for c in _real_checks(gid)]      # noqa: E731
    two = lambda gid: [dataclasses.replace(c, ok=False if i < 2 else True, auto=False)   # noqa: E731
                       for i, c in enumerate(_real_checks(gid))]
    e.checks = {"": _real_checks, "problems": two}.get(kind, fine)
    gs["width"], gs["height"] = (1350, 1080) if kind == "custom" else (1440, 1080)
    view = win.pages["game:valorant"].view
    from truestretch.ui.stretch_view import picture
    view.pixmap = type(view.pixmap)() if kind == "offline" else picture()
    view.ready.emit()


def make_dialog(key):
    kind, _, arg = key.partition(":")
    if kind == "welcome" and arg.endswith(("-downloading", "-missing")):     # on its way in the Riot Client, or not there
        info = e.info["valorant"]
        was = info.installed, info.extra.get("downloading")
        info.installed, info.extra["downloading"] = False, arg.endswith("-downloading")
        from truestretch.ui.welcome import WelcomeDialog
        d = WelcomeDialog(e, win)
        gs.pop("stretch_test", None)
        real, e.scan_pc = e.scan_pc, lambda: (e.pc, dict(e.info))
        d._go(int(arg.split("-")[0]))
        wait_for(lambda: d._scanned or d.stack.currentIndex() != 1, 60)
        info.installed, info.extra["downloading"], e.scan_pc = *was, real
        return d
    if kind == "mini":                        # the small window for the second monitor
        from truestretch.ui.mini_window import SIZE, MiniWindow
        demo_live(arg)
        demo_stretch("ready")
        d = MiniWindow(e, win, "valorant")
        d.resize(*SIZE)
        return d
    if kind == "changes":
        page = win.pages["optimize"]
        if not page._scanned:
            win.navigate("optimize")
            wait_for(lambda: page._scanned and not page.busy)
        demo.optimize(page, "back")
        from truestretch.ui.optimize_page import ChangesDialog
        return ChangesDialog(page)
    if kind == "welcome":
        from truestretch.ui.welcome import WelcomeDialog
        from truestretch.ui.stretch_test import Result
        d = WelcomeDialog(e, win)
        step, _, state = arg.partition("-")
        gs.pop("stretch_test", None)
        if state:                                 # an example answer: the desktop isn't touched
            answer = "fills" if state == "fills" else "bars"
            e.remember_test("valorant", answer)
            d.test, d.bars_seen = Result(answer), 2 if state == "still" else 1
        d._go(int(step or 0))
        wait_for(lambda: d._scanned or d.stack.currentIndex() != 1, 60)
        return d
    if kind == "update":
        from truestretch.ui.update import UpdateDialog
        return UpdateDialog(FAKE_RELEASE, win)
    if kind == "share":                       # Show your friends: :tall, and :saved = after pressing Copy (nothing is copied)
        demo_live()
        demo_stretch("ready")
        win.navigate("game:valorant")
        win.pages["game:valorant"].refresh()
        d = win.pages["game:valorant"].share_dialog()
        if arg == "tall":
            d.shape.set_value("tall")
            d._draw()
        if arg == "saved":
            d.saved = Path("example.png")
            d.btn_show.show()
            d._say("Saved as VALORANT stretched 1440x1080.png.")
        return d
    if kind == "setup":                       # Save as a setup: :laptop, :same = a name that is there, :rename
        from truestretch.engine import SetupChoice
        from truestretch.ui.setup_strip import SetupDialog
        c = SetupChoice("Fun" if arg == "rename" else "", (1920, 1080), (1440, 1080), "medium", True if arg == "laptop" else None, True)
        d = SetupDialog(c, ["Ranked", "Fun"] if arg in ("same", "rename") else [], win, "Fun" if arg == "rename" else "")
        if arg == "same":
            d.edit.setText("Ranked")
        return d
    if kind == "troubleshoot":
        return demo.wrong(win, arg)
    if kind == "confirm":
        if arg == "change":
            return ConfirmResolutionDialog(win, display.Mode(1920, 1080, 144), 15)
        from truestretch.ui.stretch_test import StretchTestDialog
        return StretchTestDialog(win, display.Mode(1440, 1080, 144), 15)
    if kind in ("undoall", "remove"):         # example steps: nothing is read from or changed on the PC
        from truestretch import place, undoall
        from truestretch.ui.remove_dialog import RemoveDialog
        from truestretch.ui.undo_dialog import UndoEverythingDialog
        S = lambda k, t, d, adm=False, bad="": undoall.Step(k, t, d, (lambda h: None) if not bad else _raise(bad),
                                                            lambda: False, adm)
        real, undoall.plan = undoall.plan, lambda *_: [
            S("optimizer", "Optimize Max", "8 settings back to the exact value from before", True),
            S("files:valorant", "VALORANT settings files", "4 files back to how they were before TrueStretch (today's "
              "version is kept in Backups)"),
            S("monitors", "Monitor drivers", "2 turned-off monitor drivers back on", True,
              "Administrator permission was declined. Monitor drivers weren't changed." if arg == "partial" else ""),
            S("startup", "Start with Windows", "TrueStretch no longer starts by itself")][:0 if arg == "nothing" else 9]
        d = (RemoveDialog if kind == "remove" else UndoEverythingDialog)(e, win, None)
        undoall.plan = real
        if kind == "remove":
            exe = Path("C:/Example/TrueStretch.exe")
            place.plan = lambda keep_settings=False: NS(program=exe, folder=exe.parent, one_folder=arg != "two", data=exe.parent)
            if arg == "nothing":
                return d
        if arg:
            win.after_undo_everything = lambda: None
            d._done([undoall.run_step(s) for s in d.steps], None)
        return d
    if kind == "mouse":                       # example reports: no Raw Input is registered for a picture
        from truestretch import mouse
        from truestretch.ui.mouse_dialog import MouseCheckDialog
        mouse.register, mouse.unregister = (lambda _hwnd: True), (lambda: True)
        d = MouseCheckDialog(win, None, "valorant", [None, False])
        d.set_demo(int(arg or 1000))
        d.timer.setInterval(10 ** 6)          # keep the example result on screen
        return d
    if kind == "report":
        page = win.pages["optimize"]
        if not page._scanned:
            win.navigate("optimize")
            wait_for(lambda: page._scanned and not page.busy)
        from PySide6.QtWidgets import QPlainTextEdit
        from truestretch.ui.widgets import button, hbox, label, vbox
        d = QDialog(win)
        d.setWindowTitle("TrueStretch — Technical report")
        d.resize(860, 620)
        report = QPlainTextEdit(page.opt.report())
        report.setReadOnly(True)
        report.setStyleSheet('font-family:"Cascadia Mono","Consolas"; font-size:9pt;')
        d.setLayout(vbox(label("Every value TrueStretch read, where it read it, and every change made this session. "
                               "Your Riot account ID is hidden.", "Muted", wrap=True), report,
                         hbox(button("Copy", "copy"), button("Save to Desktop", "download"), None,
                              button("Close"), spacing=8), spacing=12, margins=(20, 18, 20, 16)))
        return d
    return None


def split_page(page):
    """'game:valorant:accounts' -> ('game:valorant', 'accounts'); 'settings:backups' -> ('settings', 'backups')."""
    parts = page.split(":")
    if parts[0] == "game":
        return ":".join(parts[:2]), (parts[2] if len(parts) > 2 else "")
    return parts[0], (parts[1] if len(parts) > 1 else "")


MIN_SIZE, MAX_SIZE = win.minimumSize(), win.maximumSize()


def fit(w, h):
    """Resize the window for a picture. Windows won't let a window grow past the screen (a 900x1500 picture at
    scale 1.2 came out 1061 px tall on a 1080p screen), so a size the resize didn't reach is forced."""
    win.setMinimumSize(MIN_SIZE)
    win.setMaximumSize(MAX_SIZE)
    win.resize(w, h)
    pump(0.4)
    if (win.width(), win.height()) != (w, h):
        win.setFixedSize(w, h)
        pump(0.4)


def shoot_page(page, w, h, prefix):
    key, tab = split_page(page)
    win.navigate(key)
    if key == "optimize":
        opt_page = win.pages["optimize"]
        wait_for(lambda: opt_page._scanned and not opt_page.busy)
        demo.optimize(opt_page, "" if tab == "everything" else tab)
        if tab == "everything":
            opt_page._toggle_line("right")
    elif key == "matches":
        mp = win.pages["matches"]
        wait_for(lambda: mp._loaded and not mp.busy, 200)
        mp.records = [] if tab == "empty" else demo.matches()
        mp.render()
    elif key.startswith("game:"):
        gs.pop("stretch_test", None)
        if tab in ("tested", "bars"):             # an example answer of Test stretch: the desktop isn't touched
            e.remember_test("valorant", "fills" if tab == "tested" else "bars")
            tab = "resolution"
        demo_live("match" if tab == "live-setups" else tab[5:] if tab.startswith("live-") else "")
        kept = {k: (list(v) if isinstance(v, list) else v) for k, v in gs.items()}
        saved = tab.split("setups")[1].lstrip("-") if "setups" in tab else None
        if saved is not None:
            tab = "two" if saved == "two" else "live-match" if tab == "live-setups" else "ready"
        special = tab if tab in ("two", "unplugged", "missing") else ""
        if special in ("two", "unplugged"):       # a desk monitor and a laptop screen, each with its own size
            invent_screens("1920x1080,1920x1200")
            gs.update(width=1440, height=1080, display="primary", display_monitor="", screen_sizes=[])
            e.follow_size("valorant", say=False)
            e.choose_screen("valorant", r"\\.\DISPLAY2")
            if special == "unplugged":
                invent_screens("1920x1080")
                e.follow_size("valorant", say=False)
            tab = "ready"
        was_installed = e.info["valorant"].installed
        if special == "missing":
            e.info["valorant"].installed, tab = False, "ready"
        if tab.startswith("live-") and tab.endswith("offline"):
            demo_live("match")
        state = "offline" if tab == "live-offline" else tab if tab in ("ready", "custom", "offline", "problems") else ""
        if special in ("two", "unplugged"):
            size = gs["width"], gs["height"]
        demo_stretch(state)
        if special in ("two", "unplugged"):
            gs["width"], gs["height"] = size
        if saved is not None:
            demo_setups(saved)
        win.pages[key].show_tab("resolution" if state or tab.startswith("live-") else "aim" if tab == "aim-same" else "power" if tab.startswith("power") else
                                tab or "resolution")
        if tab.startswith("power"):
            example = demo_power(tab)
            win.engine.power = example[0]          # the tab's warning icon follows the example charger too
            win.pages[key].power.set_demo(*example)
            win.pages[key]._sections["power"].setVisible(True)
        else:
            from truestretch import playmode as _pm
            win.engine.power = _pm.Power(True, False, 87)
        if tab in ("aim", "aim-same", "accounts"):
            aims = demo_aims(same=tab == "aim-same")
            if tab == "accounts":
                aims[2].name = "Account 3 · EU"
            win.pages[key].aim.set_demo(aims, demo_accounts(tab))
        if tab == "servers":
            win.navigate("servers")
            win.pages["servers"].servers.set_demo(demo_pings(), demo_status(), now=datetime(2026, 11, 22, 20, 0))
        if tab == "color":                      # shown switched on (settings only - the screen isn't touched)
            win.engine.gs("valorant").update(game_color=True, game_color_level="medium")
        win.pages[key].refresh()
        win._refresh_footer()
    elif key == "settings":
        win.pages["settings"].show_tab(tab or "general")
        win.pages["settings"].refresh()
    fit(w, h)
    win.toast.hide()
    if SCROLL:                                  # SHOT_SCROLL=0.5 / 1: the middle / bottom of long pages
        from PySide6.QtWidgets import QScrollArea
        for area in win.findChildren(QScrollArea):
            if area.isVisible():
                bar = area.verticalScrollBar()
                bar.setValue(int(bar.maximum() * SCROLL))
        pump(0.2)
    page_done = key.startswith("game:") and special
    if tab.startswith("live-"):
        demo_live()                             # the next page is photographed without a running game
    name = f"{prefix}{page.replace(':', '-')}-{w}x{h}{'-s%d' % int(SCROLL * 100) if SCROLL else ''}.png"
    win.grab().save(str(OUT / name))
    print("saved", name)
    if key.startswith("game:") and saved is not None and not page_done:
        gs.update(kept)
        gs.pop("setups", None)
    if page_done:
        e.info["valorant"].installed = was_installed
        gs.update(kept)
        if not os.environ.get("SHOT_SCREENS"):
            for n, fn in REAL_DISPLAY.items():
                setattr(display, n, fn)
        win._refresh_top()


def shoot_dialog(page, prefix):
    d = make_dialog(page)
    if d is None:
        return
    d.setWindowOpacity(0.0)
    d.show()
    if hasattr(d, "shot_size"):                      # the pretend screen may be smaller than a real one
        d.resize(*d.shot_size)
    pump(0.5)
    name = f"{prefix}{page.replace(':', '-')}.png"
    d.grab().save(str(OUT / name))
    print("saved", name)
    if page.startswith("mini"):
        demo_live()
    d.hide()
    d.deleteLater()
    pump(0.1)


DIALOGS = ("welcome", "update", "troubleshoot", "confirm", "report", "changes", "undoall", "mouse", "mini", "share", "remove", "setup")
for theme_name in THEMES:
    prefix = f"{theme_name}-" if len(THEMES) > 1 or os.environ.get("SHOT_PREFIX") else ""
    if theme.palette() is not theme.resolve(theme_name):
        settings.app["theme"] = theme_name
        win.apply_theme()
        pump(0.8)                                   # pages are rebuilt on a theme change
    for page in PAGES:
        if page.split(":")[0] in DIALOGS:
            win.resize(*SIZES[0])
            pump(0.2)
            shoot_dialog(page, prefix)
            continue
        for w, h in SIZES:
            shoot_page(page, w, h, prefix)
if language.code() != "en":
    (OUT / "unknown.txt").write_text("\n".join(repr(t) for t in sorted(language.unknown)), encoding="utf-8")
    print(len(language.unknown), "texts without a translation")
win.quit()
