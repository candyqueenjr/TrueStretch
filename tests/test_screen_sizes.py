"""A stretch size of its own for every monitor (truestretch/screensizes.py, Engine.follow_size), the sizes on every screen
shape, VALORANT in a folder of the player's own, and the tiles that show the screens. Invented monitors and folders only:
nothing on the PC is read or switched."""
import os
import sys
import tempfile
import types
from pathlib import Path

os.environ["APPDATA"] = tempfile.mkdtemp(prefix="ts-sizes-")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication                         # noqa: E402

app = QApplication([])
from truestretch import display, engine as eng, screensizes as ss  # noqa: E402
from truestretch.display import Display, Mode                      # noqa: E402
from truestretch.games import valorant as val                      # noqa: E402

fails = []


def check(ok, text):
    print(("PASS " if ok else "FAIL ") + text)
    if not ok:
        fails.append(text)


game = val.Valorant()
GUID = "#{e6f07b5f-ee97-4a90-b076-33f57bf4eaa7}"


def path(model, uid, parent="5&111&0"):
    return rf"\\?\DISPLAY#{model}#{parent}&UID{uid}{GUID}"


def screen(n, monitor, native, primary=False, gpu="Example GPU", name=None):
    return Display(rf"\\.\DISPLAY{n}", gpu, primary, n, name or f"Example {n}", "HDMI", False, native, monitor)


def fresh(w=1440, h=1080):
    return {"width": w, "height": h, "refresh": "max", "stretch_test": {}, "screen_sizes": [],
            "display": "primary", "display_monitor": ""}


def play_on(gs, d):
    return ss.follow(gs, d, d.native, game.presets_for(*d.native))


def size(gs):
    return gs["width"], gs["height"]


# ---- every screen remembers its own size ------------------------------------------------------------------------------
desk, laptop = screen(1, path("AAA1111", 100), (1920, 1080), True), screen(2, path("BBB2222", 200), (1920, 1200))
gs = fresh()
check(play_on(gs, desk) == "saved" and size(gs) == (1440, 1080), "first start with this version: the size stays as it is")
check(play_on(gs, desk) == "", "the same screen again: nothing to save")
check(play_on(gs, laptop) == "moved" and size(gs) == (1440, 1200),
      f"a new 16:10 screen starts as wide as the old one, at its own height {size(gs)}")
gs.update(width=1080, height=1200, refresh=60, stretch_test={"answer": "fills"})
check(play_on(gs, desk) == "moved" and size(gs) == (1440, 1080) and gs["refresh"] == "max" and gs["stretch_test"] == {},
      "back on the desk monitor: its own size, rate and test")
check(ss.size_for(gs, laptop, laptop.native, game.presets_for(*laptop.native)) == (1080, 1200),
      "the laptop's size is known while the desk monitor is used")
check(play_on(gs, laptop) == "moved" and size(gs) == (1080, 1200) and gs["refresh"] == 60
      and gs["stretch_test"] == {"answer": "fills"}, "...and comes back with it")
check(len(gs["screen_sizes"]) == 2 and sum(bool(e.get("now")) for e in gs["screen_sizes"]) == 1,
      "two screens, one of them in use")
ss.forget_tests(gs)
check("stretch_test" not in gs and all(not e["stretch_test"] for e in gs["screen_sizes"]), "Restore forgets every test")

# ---- monitor drivers off: Windows knows the connector only --------------------------------------------------------------
gs = fresh()
play_on(gs, desk)
off = screen(1, "#?#UID100", (1920, 1080), True)
check(play_on(gs, off) in ("", "saved") and size(gs) == (1440, 1080) and len(gs["screen_sizes"]) == 1,
      "Play turned the monitor drivers off: still the same screen")
check(gs["screen_sizes"][0]["monitor"] == desk.monitor, "...and the full name is kept, not traded for the connector")
other = screen(1, "#?#UID100", (2560, 1440), True)
check(play_on(gs, other) == "moved" and size(gs) == (1920, 1440), "a 1440p monitor on the same port gets a size of its own")
check(play_on(gs, off) == "moved" and size(gs) == (1440, 1080), "...and the 1080p one gets its size back")
card2 = screen(1, "#?#UID100", (1920, 1080), True, gpu="Other GPU")
check(ss.find(gs, card2, card2.native) is None, "the same connector number on another graphics card is another screen")
moved = screen(3, path("AAA1111", 300), (1920, 1080))
check(ss.find(gs, moved, moved.native)["monitor"] == desk.monitor, "the same monitor on another port is recognised")
check(ss.find(gs, laptop, laptop.native) is None, "another model isn't")
check(play_on(gs, screen(1, "", (1920, 1200))) == "" and size(gs) == (1440, 1080),
      "Windows says nothing about the screen: the size is left alone")

# ---- the size a new screen starts with ----------------------------------------------------------------------------------
P = game.presets_for
check(ss.carried((1440, 1080), (1920, 1080), (2560, 1440), P(2560, 1440)) == (1920, 1440), "1080p to 1440p: same stretch")
check(ss.carried((1280, 960), (1920, 1080), (2560, 1440), P(2560, 1440)) == (1920, 1440), "1280 × 960 becomes the sharp size")
check(ss.carried((1350, 1080), (1920, 1080), (2560, 1440), P(2560, 1440)) == (1800, 1440), "an own size keeps its stretch")
check(ss.carried((1350, 1080), (1920, 1080), (1920, 1080), P(1920, 1080)) == (1350, 1080), "same shape: exactly the same size")
check(ss.carried((1920, 1080), (1920, 1080), (2560, 1440), P(2560, 1440)) == (1920, 1440), "no stretch at all: the usual start")
check(ss.carried((1440, 1080), None, (2560, 1440), P(2560, 1440)) == (1920, 1440), "old screen unknown: the usual start")

# ---- damaged settings, many monitors ------------------------------------------------------------------------------------
for bad in (None, "x", [1, {}, {"monitor": "a"}, {"monitor": path("Q", 1), "width": 0, "height": 5}]):
    gs = fresh() | {"screen_sizes": bad}
    check(play_on(gs, desk) == "saved" and len(gs["screen_sizes"]) == 1 and size(gs) == (1440, 1080), f"damaged list {bad!r}")
gs = fresh()
for i in range(12):
    play_on(gs, screen(1, path(f"M{i}", 500 + i), (1920, 1080), True))
check(len(gs["screen_sizes"]) == ss.KEEP and gs["screen_sizes"][-1].get("now"), "only the last monitors are kept")

# ---- sizes on every screen shape ----------------------------------------------------------------------------------------
sizes = lambda w, h: {p.note: (p.width, p.height) for p in P(w, h)}                       # noqa: E731
check(sizes(1920, 1080) == {"Light": (1568, 1080), "Classic 4:3": (1440, 1080), "Strong": (1280, 1080), "Extreme": (1080, 1080)},
      "1080p: the sizes everybody knows, unchanged")
check(sizes(1920, 1200)["Light 4:3"] == (1600, 1200) and "Classic 4:3" not in sizes(1920, 1200),
      "16:10: 4:3 is 1600 × 1200, and the tile that isn't 4:3 doesn't say so")
check(sizes(3440, 1440)["Extreme 4:3"] == (1920, 1440) and "Classic" in sizes(3440, 1440), "21:9: 4:3 is 1920 × 1440")
for w, h in ((1366, 768), (1600, 900), (1920, 1080), (2560, 1440), (3840, 2160), (1920, 1200), (2560, 1600), (2560, 1080),
             (3440, 1440), (2256, 1504)):
    ps = P(w, h)
    for p in ps:
        real = w / p.width
        if abs(real - float(p.aspect.split("×")[0])) > 0.012 or ("4:3" in p.note) != (abs(p.width / h - 4 / 3) < 0.004) \
                or p.tip.startswith("Square") != (p.width == h):
            check(False, f"{w} × {h}: {p}")
    widths = [p.width for p in ps]
    check(widths == sorted(set(widths), reverse=True) and widths[0] < w, f"{w} × {h}: four different sizes, {widths}")

# ---- the engine: docked, unplugged, picked, stretched --------------------------------------------------------------------
connected = []
real = {n: getattr(display, n) for n in ("list_displays", "available_modes")}
display.list_displays = lambda: sorted(connected, key=lambda d: not d.primary)
display.available_modes = lambda device=None: [Mode(1920, 1080, 60)]
said, gs = [], fresh()
e = types.SimpleNamespace(games={"v": game}, gs=lambda _gid: gs, state=types.SimpleNamespace(stretched=False), _resolved={},
                          settings=types.SimpleNamespace(save=lambda: None), save=lambda: None,
                          notify=lambda level, text, routine=False: said.append((text, routine)),
                          changed=types.SimpleNamespace(emit=lambda: None))
for name in ("_chosen_screen", "choose_screen", "follow_screen", "display_for", "chosen_screen_missing", "follow_size",
             "_screen_facts", "screens_changed", "screen_choices"):
    setattr(e, name, types.MethodType(getattr(eng.Engine, name), e))
try:
    connected[:] = [desk, laptop]
    e.follow_size("v")
    e.choose_screen("v", laptop.device)
    check(size(gs) == (1440, 1200) and not said, "picking a screen brings its size at once, without a message")
    tiles = e.screen_choices("v")
    check([(t.size, t.chosen) for t in tiles] == [((1440, 1080), False), ((1440, 1200), True)], "both screens with their own size")
    gs.update(width=1280, height=1200)
    connected[:] = [desk]
    e.screens_changed()
    check(size(gs) == (1440, 1080) and len(said) == 1 and said[0][1] and "1440 × 1080" in said[0][0],
          "unplugged: the main screen's size, said once and only inside the window")
    tiles = e.screen_choices("v")
    check(len(tiles) == 2 and tiles[0].chosen and not tiles[1].connected and tiles[1].title == laptop.title,
          "the missing screen stays visible by name")
    e.screens_changed()
    check(len(said) == 1, "nothing new: nothing said")
    e.state.stretched = True
    connected[:] = [desk, laptop]
    e.screens_changed()
    check(size(gs) == (1440, 1080), "plugged in during a stretched match: the size waits")
    e.state.stretched = False
    check(e.follow_size("v") and size(gs) == (1280, 1200), "...and is there when the desktop is normal again")
    connected[:] = [desk]
    e.screens_changed()
    e.choose_screen("v", "primary")
    check(len(e.screen_choices("v")) == 1, "back on one screen for good: nothing left to choose")
    connected[:] = []
    check(e.follow_size("v") is False and e.screen_choices("v") == [], "no screen at all (driver restarting): nothing breaks")

    # ---- the tiles ---------------------------------------------------------------------------------------------------------
    from truestretch.ui import theme
    from truestretch.ui.screen_strip import ScreenStrip
    theme.set_theme("dark")
    strip, picked = ScreenStrip(), []
    strip.picked.connect(picked.append)
    connected[:] = [desk, laptop]
    strip.show_choices(e.screen_choices("v")[:1])
    check(strip.isHidden(), "one screen: no tiles")
    strip.show_choices(e.screen_choices("v"))
    check(not strip.isHidden() and [t.isChecked() for t in strip.tiles] == [True, False], "two screens: two tiles, the used one marked")
    strip.tiles[0].click()
    strip.tiles[1].click()
    check(picked == [laptop.device] and not strip.tiles[1].isChecked(), "a click asks for the other screen, once")
    check("1280 × 1200" in strip.tiles[1].accessibleName(), "each tile says its size, also to a screen reader")
    first = strip.tiles[0]
    e.choose_screen("v", laptop.device)
    strip.show_choices(e.screen_choices("v"))
    check(strip.tiles[0] is first and [t.isChecked() for t in strip.tiles] == [False, True], "the tiles are updated in place")
    connected[:] = [desk]
    strip.show_choices(e.screen_choices("v"))
    check(not strip.tiles[1].isEnabled() and strip.tiles[1].line() == "Not connected", "an unplugged screen can't be clicked")
    strip.resize(600, 60)
    check(not strip.grab().isNull(), "the tiles paint")
finally:
    for n, fn in real.items():
        setattr(display, n, fn)

# ---- VALORANT in a folder of the player's own ----------------------------------------------------------------------------
root = Path(tempfile.mkdtemp(prefix="ts-drive-"))
live = root / "My games" / "Riot Games" / "VALORANT" / "live"
exe = live / val.GAME_EXE_REL
exe.parent.mkdir(parents=True)
exe.write_bytes(b"x")
client = root / "My games" / "Riot Games" / "Riot Client" / "RiotClientServices.exe"
client.parent.mkdir()
client.write_bytes(b"x")
for picked_folder in (live, live.parent, live.parent.parent, root / "My games", live / "ShooterGame", exe.parent):
    check(game.game_folder_in(picked_folder) == live, f"picked {picked_folder.relative_to(root)}: found")
check(game.game_folder_in(root / "nothing") is None and game.game_folder_in("") is None, "a folder without the game: not taken")
check(game._search_drives([str(root / "no drive"), str(root)]) == live, "one folder deep on a drive: found without asking")

kept = {n: getattr(val, n) for n in ("reg_get", "RIOT_METADATA", "RIOT_INSTALLS", "fixed_drives", "LOG_DIR")}
drives = []
val.reg_get, val.RIOT_METADATA, val.RIOT_INSTALLS = (lambda *a, **k: None), root / "none", root / "none.json"
val.fixed_drives, val.LOG_DIR = (lambda: drives), root / "none"
try:
    info = game.detect()
    check(not info.installed and not info.extra["downloading"], "nowhere: not installed")
    drives[:] = [str(root)]
    info = game.detect()
    check(info.installed and info.install_dir == live and info.launcher == client, "found by itself, with the Riot Client next to it")
    drives[:] = []
    game.folder_hint = str(live)
    info = game.detect()
    check(info.installed and info.found_via == "folder you chose" and game.quick_installed(), "found in the folder the player chose")
    exe.unlink()
    check(not game.detect().installed and not game.quick_installed(), "the game was removed from there: not installed")
finally:
    game.folder_hint = None
    for n, fn in kept.items():
        setattr(val, n, fn)

print("ALL PASSED" if not fails else f"FAILED: {len(fails)}")
sys.exit(1 if fails else 0)
