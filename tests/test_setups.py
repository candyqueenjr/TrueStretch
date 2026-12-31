"""Setups (truestretch/setups.py, Engine.use_setup, ui/setup_strip.py): size, colours and laptop power under a name. Also what an
account's file date says after TrueStretch wrote it. An invented game and invented monitors: nothing on the PC is switched."""
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ["APPDATA"] = tempfile.mkdtemp(prefix="ts-setups-")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import example_game                                                 # noqa: E402

GAME = example_game.make()
from PySide6.QtWidgets import QApplication, QLabel                  # noqa: E402

app = QApplication([])
example_game.use(GAME)
from truestretch import display, engine as eng, playmode, setups    # noqa: E402
from truestretch.display import Display, Mode                       # noqa: E402
from truestretch.games import GAMES                                 # noqa: E402
from truestretch.inifile import IniFile                             # noqa: E402
from truestretch.settings import Settings                           # noqa: E402

fails = []


def check(ok, text):
    print(("PASS " if ok else "FAIL ") + text)
    if not ok:
        fails.append(text)


# ---- the list itself --------------------------------------------------------------------------------------------------
FHD, WUXGA = (1920, 1080), (1920, 1200)
game = GAMES[0]


def fresh(w=1440, h=1080, **more):
    return {"width": w, "height": h, "refresh": "max", "game_color": False, "game_color_level": "medium", "setups": [], **more}


gs = fresh()
check(setups.save(gs, "  Ranked   EU ", setups.now(gs, FHD))["name"] == "Ranked EU", "a name is tidied")
check(setups.save(gs, "   ", setups.now(gs, FHD)) is None and len(gs["setups"]) == 1, "no name, no setup")
check(len(setups.save(gs, "x" * 90, setups.now(gs, FHD))["name"]) == setups.NAME, "a long name is cut")
setups.delete(gs, "x" * 24)
gs.update(width=1080, game_color=True)
setups.save(gs, "ranked eu", setups.now(gs, FHD))
check(len(gs["setups"]) == 1 and gs["setups"][0]["size"] == [1080, 1080], "the same name replaces the setup, in any case")
for i in range(9):
    setups.save(gs, f"S{i}", setups.now(gs, FHD))
check(len(gs["setups"]) == setups.MOST, "six setups at most")
check(setups.save(gs, "S1", setups.now(gs, FHD)) is not None, "...one of them can still be replaced")
check(not setups.rename(gs, "S1", "S2") and not setups.rename(gs, "S1", " ") and not setups.rename(gs, "gone", "New"),
      "another setup's name, no name, or an unknown setup: nothing is renamed")
check(setups.rename(gs, "S1", "s1") and setups.rename(gs, "s1", "Fun") and setups.find(gs, "FUN"), "renamed, also only the capitals")
check(setups.delete(gs, "Fun") and not setups.delete(gs, "Fun"), "deleted once")
gs["setups"] = [{"name": "Good", "size": [1440, 1080], "native": [1920, 1080]}, {"name": "good", "size": [1, 1], "native": [1, 1]}, 7,
                {"name": ""}, {"name": "No size"}, {"name": "Odd", "size": ["a", 0], "native": [1920, 1080]}]
check([e["name"] for e in setups.entries(gs)] == ["Good"], "a damaged list keeps what is whole")
gs["setups"] = "broken"
check(setups.entries(gs) == [] and gs["setups"] == [], "...or starts again")

# ---- which one is in use, and on another screen --------------------------------------------------------------------------
gs = fresh()
e = setups.save(gs, "Ranked", setups.now(gs, FHD, True))
fhd, wux = game.presets_for(*FHD), game.presets_for(*WUXGA)
check(setups.in_use(e, gs, FHD, fhd, True), "right after saving it is the one in use")
for change in ({"width": 1280}, {"game_color": True}, {"refresh": 60}):
    check(not setups.in_use(e, {**gs, **change}, FHD, fhd, True), f"not any more after {change}")
check(not setups.in_use(e, gs, FHD, fhd, False) and setups.in_use(e, gs, FHD, fhd, None),
      "Play Mode counts on a laptop, never on a desktop PC")
check(setups.in_use(e, {**gs, "game_color_level": "max"}, FHD, fhd, True), "a strength that isn't switched on makes no difference")
size = setups.size_on(e, WUXGA, wux)
check(size[1] == 1200 and abs(1920 / size[0] - 1920 / 1440) < 0.05, f"a screen of another shape: players just as wide, its own height ({size})")

# ---- the engine ---------------------------------------------------------------------------------------------------------
screens = [Display(r"\\.\DISPLAY1", "Example GPU", True, 1, "Example 1", "HDMI", False, FHD, "")]
display.list_displays = lambda: list(screens)
display.available_modes = lambda device=None: [Mode(w, h, 144) for w, h in (screens[0].native, (1440, 1080), (1080, 1080))]
display.current_mode = display.saved_mode = lambda device=None: Mode(*screens[0].native, 144)
display.mode_accepted = lambda mode, device=None: True
display.set_mode = display.back_to_native = display.restore_saved_mode = lambda *a, **k: None
settings = Settings({g.id: g.default_settings() for g in GAMES})
settings.app.update(onboarded=True, auto_update=False)
engine = eng.Engine(settings)
engine.timer.stop()
engine.power = playmode.Power(False)
gid, gs = "valorant", engine.gs("valorant")
gs.update(width=1440, height=1080, game_color=True, game_color_level="medium")
check(engine.setup_choices(gid) == [] and engine.save_setup(gid, "Ranked"), "saved through the engine")
gs.update(width=1080, game_color_level="max")
engine.save_setup(gid, "Fun")
c = engine.setup_choices(gid)
check([(x.name, x.size, x.color, x.chosen, x.play_mode) for x in c] ==
      [("Ranked", (1440, 1080), "medium", False, None), ("Fun", (1080, 1080), "max", True, None)], "the page gets both, with the one in use")
check(engine.use_setup(gid, "Ranked") and (gs["width"], gs["game_color"], gs["game_color_level"]) == (1440, True, "medium"),
      "one click: size and colours together")
check(Settings({g.id: g.default_settings() for g in GAMES}).game(gid)["setups"][1]["name"] == "Fun", "kept on disk")
check(not engine.use_setup(gid, "Gone") and gs["width"] == 1440, "a setup that isn't there changes nothing")

engine.power = playmode.Power(True, False, 90)
settings.app["play_mode"] = True
engine.save_setup(gid, "Ranked")
settings.app["play_mode"] = False
check(engine.setup_choices(gid)[0].play_mode is True and not engine.setup_choices(gid)[0].chosen, "on a laptop Play Mode belongs to it")
engine.use_setup(gid, "Ranked")
check(settings.app["play_mode"] is True, "...and comes back with it")
engine.use_setup(gid, "Fun")
check(settings.app["play_mode"] is True, "a setup saved on a desktop PC leaves it alone")
settings.app["play_mode"] = True

done, engine.stretch_now = [], lambda g, reason="": done.append((gs["width"], reason))
engine.is_stretched = lambda g=None: True
engine.use_setup(gid, "Ranked")
check(done == [(1440, "Ranked")], "in a match the picture follows right away")
engine.use_setup(gid, "Ranked")
check(len(done) == 1, "...only when the size changes")


def refuse(_gid, _reason=""):
    raise eng.StretchError("Windows refused")


said = []
engine.message.connect(lambda level, text: said.append((level, text)))
engine.stretch_now = refuse
engine.use_setup(gid, "Fun")
check(("error", "Windows refused") in said, "a refused size is said")
del engine.is_stretched, engine.stretch_now

screens[0] = Display(r"\\.\DISPLAY1", "Example GPU", True, 1, "Example 1", "HDMI", False, WUXGA, "")
engine._color_device = (0, None)
engine.use_setup(gid, "Ranked")
check(gs["height"] == 1200 and next(x for x in engine.setup_choices(gid) if x.name == "Ranked").chosen, "on a 16:10 screen it uses that screen's height")
screens[0] = Display(r"\\.\DISPLAY1", "Example GPU", True, 1, "Example 1", "HDMI", False, FHD, "")
gs.update(width=1440, height=1080)
display_for, engine.display_for = engine.display_for, lambda g: None
check(engine.setup_choices(gid) == [] and engine.setup_now(gid) is None and not engine.save_setup(gid, "X") and not engine.use_setup(gid, "Fun"),
      "no screen can be asked: nothing is offered and nothing breaks")
engine.display_for = display_for

# ---- the row on the Stretch tab --------------------------------------------------------------------------------------------
from truestretch.ui import setup_strip, theme                       # noqa: E402
from truestretch.ui.main_window import MainWindow                   # noqa: E402

theme.load_fonts()
gs["setups"] = []
win = MainWindow(engine)
win.show()


def pump(seconds=0.1):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


win.navigate("game:valorant")
page = win.pages["game:valorant"]
page.refresh()
pump()
check(page.setups.isHidden() and page.view.can_keep, "no setups: no row, the button on the picture offers the first one")


class Named(setup_strip.SetupDialog):
    typed = "Ranked"

    def exec(self):
        self.edit.setText(self.typed)
        return self.btn_save.isEnabled()


from truestretch.ui import game_page                                # noqa: E402
game_page.SetupDialog = Named
page.view.kept.emit()
pump()
check(page.setups.isVisible() and [t.choice.name for t in page.setups.tiles] == ["Ranked"] and not page.view.can_keep,
      "saved: its tile is there, the button on the picture is gone")
check(page.setups.tiles[0].isChecked() and page.setups.add.isHidden(), "it is in use, so there is nothing more to save")
page._pick_size(1080, 1080)
pump()
check(not page.setups.tiles[0].isChecked() and page.setups.add.isVisible(), "another size: not in use any more, and it can be saved too")
Named.typed = "Fun"
page.setups.add.click()
pump()
check([t.choice.name for t in page.setups.tiles] == ["Ranked", "Fun"] and page.setups.tiles[1].isChecked(), "the second one")
page.setups.tiles[0].click()
pump()
check(gs["width"] == 1440 and page.setups.tiles[0].isChecked(), "one click on a tile uses it")
page._pick_size(1280, 1080)
tile = page.setups.tiles[0]
actions = {a.text(): a for a in tile.menu().actions()}
check(list(actions) == ["Save what is set now here", "Rename", "Delete"] and actions["Save what is set now here"].isEnabled(), "its own menu")
actions["Save what is set now here"].trigger()
pump()
check(setups.find(gs, "Ranked")["size"] == [1280, 1080] and page.setups.tiles[0].isChecked(), "a setup can be changed")
Named.typed = "Comp"
page.setups.tiles[0].chosen_action.emit("rename")
pump()
check([t.choice.name for t in page.setups.tiles] == ["Comp", "Fun"], "renamed")
if win.tray:
    win._refresh_tray()
    win._fill_tray_setups()
    check([(a.text(), a.isChecked()) for a in win.tray_setups.actions()] == [("Comp", True), ("Fun", False)] and win.tray_setups_action.isVisible(),
          "the tray menu has them too")
page.setups.tiles[0].chosen_action.emit("delete")
page.setups.tiles[0].chosen_action.emit("delete")
pump()
check(gs["setups"] == [] and page.setups.isHidden() and page.view.can_keep, "all deleted: the row is gone again")

d = setup_strip.SetupDialog(eng.SetupChoice("", FHD, (1440, 1080), "medium", True, True), ["Ranked"], win)
words = " ".join(x.text() for x in d.findChildren(QLabel))
check("1440 × 1080, 1.33× wider" in words and "Vivid colours, medium" in words and "Full power" in words, "the window says what is kept")
check(d.name() == "Fun" and [b.text() for b in d.ideas] == ["Fun", "Practice"], "the first free name is filled in: Enter is enough")
d.edit.setText("ranked")
check(d.btn_save.text() == "Replace it" and not d.note.isHidden(), "a name that is there: it says it replaces that one")
d.edit.setText("  ")
check(not d.btn_save.isEnabled(), "no name: nothing to save")
r = setup_strip.SetupDialog(eng.SetupChoice("Fun", FHD, (1440, 1080), "", None, True), ["Ranked", "Fun"], win, "Fun")
r.edit.setText("Ranked")
check(not r.btn_save.isEnabled() and not r.note.isHidden(), "renaming never takes another setup's name")
r.edit.setText("FUN")
check(r.btn_save.isEnabled(), "...its own in capitals is fine")
check(setup_strip.size_words(eng.SetupChoice("", FHD, (1920, 1080), "", None, True)) == "1920 × 1080, no stretch"
      and setup_strip.color_words(eng.SetupChoice("", FHD, (1920, 1080), "", None, True)) == "Normal colours", "a normal setup is fine too")

# ---- "Last played" is when the game wrote the file, not when TrueStretch did ---------------------------------------------------
t = next(x for x in engine.targets(gid) if not x.is_default)
long_ago = time.time() - 12 * 86400
os.utime(t.path, (long_ago, long_ago))
ini = IniFile(t.path)
ini.set("/Script/ShooterGame.ShooterGameUserSettings", {"ResolutionSizeX": 1234})
ini.save()
check(abs(t.path.stat().st_mtime - long_ago) < 2 and "1234" in t.path.read_text(), "writing an account's file keeps its date")
new = t.path.with_name("New.ini")
made = IniFile(new)
made.set("X", {"a": 1})
made.save()
check(new.is_file() and time.time() - new.stat().st_mtime < 60, "a new file simply gets today's")

win.close()
print("\n" + ("ALL PASSED" if not fails else f"{len(fails)} FAILED: " + "; ".join(fails)))
sys.exit(1 if fails else 0)
