"""2x-resolution screenshots + focused crops for the website and README.
SITE_ONLY=color,servers writes only those files (the others are still rendered, not saved)."""
import os, sys, tempfile, time
from pathlib import Path
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="ts-site-")
os.environ["QT_SCALE_FACTOR"] = "2"
os.environ["TRUESTRETCH_SCENE"] = str(Path(__file__).resolve().parents[1] / "docs/assets/app/scene-1.jpg")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QPA_FONTDIR"] = "C:/Windows/Fonts"
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
from PySide6.QtWidgets import QApplication
app = QApplication([])
from truestretch.settings import Settings
from truestretch.games import GAMES
from truestretch.engine import Engine
from truestretch.ui import theme
from truestretch.ui.main_window import MainWindow
sys.path.insert(0, str(Path(__file__).resolve().parent))
import demo                                                  # noqa: E402
from datetime import datetime, timedelta                     # noqa: E402
from truestretch.ui.widgets import Card

# Public pictures: a neutral monitor name and an example install, whatever this PC has (nothing is changed on it).
from truestretch import display, engine as engine_mod            # noqa: E402
from truestretch.games.base import InstallInfo                   # noqa: E402
from truestretch.games.valorant import Valorant                  # noqa: E402
_sizes = {r"\\.\DISPLAY1": (1920, 1080), r"\\.\DISPLAY2": (1920, 1200)}
_screens = [display.Display(r"\\.\DISPLAY1", "Example graphics card", True, 1, "Example 24", "HDMI", False, (1920, 1080),
                            r"\\?\DISPLAY#AAA1111#5&1&0&UID100#{x}"),
            display.Display(r"\\.\DISPLAY2", "Example graphics card", False, 2, "Built-in screen", "Built-in screen", True,
                            (1920, 1200), r"\\?\DISPLAY#BBB2222#5&1&0&UID200#{x}")]
display.list_displays = lambda: list(_screens)
display.available_modes = lambda device=None: [display.Mode(*_sizes.get(device, (1920, 1080)), 144), display.Mode(1440, 1080, 144)]
display.current_mode = display.saved_mode = lambda device=None: display.Mode(*_sizes.get(device, (1920, 1080)), 144)
display.mode_accepted = lambda mode, device=None: True
display.native_size = lambda device=None: _sizes.get(device, (1920, 1080))
_dir = Path("C:/Riot Games/VALORANT/live")
Valorant.detect = lambda self: InstallInfo(installed=True, install_dir=_dir, launcher=_dir / "x.exe")
Valorant.quick_installed = lambda self: True
engine_mod.Engine.checks = lambda self, gid: [engine_mod.Check(str(i), "Ready", True, "") for i in range(6)]

OUT = Path(__file__).resolve().parents[1] / "docs" / "assets" / "screens"
OUT.mkdir(parents=True, exist_ok=True)
settings = Settings({g.id: g.default_settings() for g in GAMES})
settings.app["onboarded"] = True
settings.app["auto_update"] = False
settings.app["theme"] = "dark"          # never this PC's own light/dark setting
theme.load_fonts(); theme.set_theme("dark")
app.setStyleSheet(theme.stylesheet())
e = Engine(settings); e.timer.stop()
gs = e.gs("valorant")
gs["width"], gs["height"] = 1440, 1080
gs["nicknames"] = {t.key: ("Main account" if i == 0 else f"Account {i + 1}") for i, t in enumerate(e.targets("valorant"))}
win = MainWindow(e)
win.setWindowOpacity(0.0)
win.resize(1360, 860)
win.show()
win.apply_theme()


def pump(seconds=0.4):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.02)


def card_of(widget):
    while widget is not None and not isinstance(widget, Card):
        widget = widget.parentWidget()
    return widget


def save(widget, name):
    """Whole window, or a crop of one panel taken from the window render (so the real background is included)."""
    from PySide6.QtCore import QPoint, QRect
    pump(0.3)
    win.toast.hide()
    if widget is win:
        img = win.grab()
    else:
        scroller = widget.parentWidget()
        while scroller is not None and not hasattr(scroller, "ensureWidgetVisible"):
            scroller = scroller.parentWidget()
        if scroller is not None:
            y = widget.mapTo(scroller.widget(), QPoint(0, 0)).y()
            scroller.verticalScrollBar().setValue(max(0, y - 16))
            pump(0.3)
        top_left = widget.mapTo(win, QPoint(0, 0))
        stack_top = win.stack.mapTo(win, QPoint(0, 0)).y()
        y0 = max(top_left.y() - 12, stack_top)
        bottom = min(top_left.y() + widget.height() + 12, stack_top + win.stack.height())
        img = win.grab(QRect(top_left.x() - 12, y0, widget.width() + 24, bottom - y0))
    only = [n for n in os.environ.get("SITE_ONLY", "").split(",") if n]
    if only and name.rsplit(".", 1)[0] not in only:
        return
    img.save(str(OUT / name))
    print("saved", name, img.width(), "x", img.height())


win.navigate("game:valorant")
pump()
save(win, "app.png")
game = win.pages["game:valorant"]
save(game.view.parentWidget(), "stretch.png")          # the picture and the sizes under it
win.navigate("optimize")
page = win.pages["optimize"]
for _ in range(400):
    pump(0.05)
    if page._scanned and not page.busy:
        break
pump()
demo.optimize(page, "open")                               # example settings, one group open
save(page.hero, "optimize.png")
demo.optimize(page, "done")
save(page.proof, "fps-before-after.png")
win.navigate("matches")
mp = win.pages["matches"]
for _ in range(200):
    pump(0.05)
    if mp._loaded and not mp.busy:
        break
mp.records = demo.matches()                                # example history, not anyone's real matches
mp.render()
save(win, "matches.png")
# Example ping measurements for the website (nobody's real connection): Europe, 9 game starts, Frankfurt preferred.
base = {"aws-euc1-prod.eu-gp-frankfurt-1": 24, "aws-euw3-prod.eu-gp-paris-1": 31, "aws-euw2-prod.eu-gp-london-1": 36,
        "aws-waw1-prod.eu-gp-warsaw-1": 38, "aws-eun1-prod.eu-gp-stockholm-1": 42, "aws-eus2-prod.eu-gp-madrid-1": 47,
        "aws-ist1-prod.eu-gp-istanbul-2": 61, "aws-ksa1-prod.eu-gp-riyadh-1": 98, "aws-aps1-prod.eu-gp-mumbai-1": 142,
        "aws-afs1-prod.eu-gp-capetown-1": 171, "aws-apne1-prod.eu-gp-tokyo-1": 251}
pings, t0 = [], datetime(2026, 11, 12, 18, 30)
for i in range(9):
    pings.append({"when": (t0 + timedelta(hours=27 * i)).isoformat(timespec="seconds"),
                  "pods": {pod: ms + (i * 7 + len(pod)) % 5 - 2 for pod, ms in base.items()},
                  "preferred": ["aws-euc1-prod.eu-gp-frankfurt-1"]})
win.navigate("servers")                                        # Performance › Servers since 3.0
srv = win.pages["servers"].servers
pump()
srv.set_demo(pings, {"region": "eu", "name": "Europe", "entries": [], "older": [],
                     "checked": datetime(2026, 11, 22, 20, 15)}, now=datetime(2026, 11, 22, 20, 0))
win.pages["servers"].settle()
pump(0.6)
save(card_of(srv.board), "servers.png")
win.navigate("game:valorant")
# Game Color with an example NVIDIA screen (the website must not depend on the PC that renders it).
from truestretch.gamecolor import Screen                       # noqa: E402
gs.update(game_color=True, game_color_level="medium")
e.color_screen = lambda gid="valorant": (Screen("nvidia", "demo", "demo", 50, 50, 0, 100), None)
game.show_tab("color")
game.color.screen = None
game.refresh(); game.settle()
pump(0.6)
save(card_of(game.color.preview), "color.png")
# Aim with example accounts (nobody's real settings).
from truestretch.aim import Aim, Crosshair, Lines              # noqa: E402
_cross = Crosshair(name="Small cross", color=(0, 255, 0), outline=False,
                   inner=Lines(show=True, thickness=2, length=4, length_vertical=4, offset=2, opacity=1),
                   outer=Lines(show=False))
_dot = Crosshair(name="Dot", color=(0, 255, 255), outline=True, outline_opacity=1, dot=True, dot_size=3,
                 inner=Lines(show=False), outer=Lines(show=False))
game.show_tab("aim")
game.aim.set_demo([Aim("a", "Main account", 0.35, 1.0, 1.0, True, _cross, 4, last_signed_in=True),
                   Aim("b", "Second account", 0.5, 1.0, 1.0, False, _dot, 2),
                   Aim("c", "Ranked with friends", 0.35, 1.0, 1.0, True, _cross, 1)])
game.refresh(); game.settle()
pump(0.6)
save(card_of(game.aim.dpi), "aim.png")
# Power tab with an example laptop (nobody's real hardware).
from truestretch import playmode                                 # noqa: E402
from truestretch.display import Display                          # noqa: E402
from truestretch.gpuload import App, Load                        # noqa: E402
from truestretch.pcinfo import Gpu as _Gpu                       # noqa: E402
_gpus = [_Gpu("NVIDIA GeForce RTX 4060 Laptop GPU", "nvidia", "1"), _Gpu("Intel Iris Xe Graphics", "intel", "1")]
_panel = Display("DISPLAY1", "Intel Iris Xe Graphics", True, 1, "Built-in screen", "Built-in screen", True)
_ext = Display("DISPLAY2", "NVIDIA GeForce RTX 4060 Laptop GPU", False, 2, "Example 27", "HDMI")
e.power = playmode.Power(True, False, 87)
game.show_tab("power")
game.power.set_demo(e.power, playmode.screens([_panel, _ext], _gpus, _panel.device,
                                                       rates={"DISPLAY1": (144, 144), "DISPLAY2": (165, 165)}),
                    "00000000-0000-0000-0000-000000000000", False,
                    Load([App("Google Chrome", 12.4, 6.0, 0.0, ("DISPLAY2",)), App("Discord", 3.1, 0.0, 0.0, ("DISPLAY2",))],
                         1900, match=True))
game.refresh(); game.settle()
pump(0.6)
save(card_of(game.power.screens_summary), "power.png")
# My PC with an example computer.
from truestretch import health                                   # noqa: E402
from truestretch.pcinfo import Gpu, PcInfo                       # noqa: E402
from truestretch.ui import mypc_page                             # noqa: E402
e.pc = PcInfo(windows="Windows 11", cpu="Example 8-core processor", cores=16, ram_gb=16, power_mode="Best performance",
              gpus=[Gpu("Example graphics card", "other", "1.0", vram_gb=8)], scanned_at=datetime(2026, 11, 22, 20, 0))
health.checks = lambda *_: [health.Health(str(i), "Game", "Ready", health.GOOD, "") for i in range(12)]
from dataclasses import replace                                  # noqa: E402
mypc_page.display.list_displays = lambda: [replace(_screens[0], name="Main monitor", connection="")]
# The crash doctor reads this PC's own VALORANT logs: show example sessions instead (privacy, and the same picture on
# every PC that builds the site).
from truestretch import doctor                                   # noqa: E402
_example_sessions = [doctor.Session(datetime(2026, 11, 22, 18 - i, 0), datetime(2026, 11, 22, 18 - i, 45), True)
                     for i in range(6)]
mypc_page.doctor.report = lambda *a, **k: doctor.Report(_example_sessions, [])
win.navigate("mypc")
win._refresh_page(win.pages["mypc"])
pump(0.8)
save(win, "mypc.png")
win.quit()

# Lighter copies for the website and README (they show the .webp; the lightbox keeps the .png).
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import webp as _webp                                   # noqa: E402
for _n, _a, _b in _webp.convert():
    print("webp", _n, _a // 1024, "->", _b // 1024, "KB")
