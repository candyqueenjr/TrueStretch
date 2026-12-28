"""TrueStretch's place in Windows and removing it again: Start menu + Installed apps, entries that follow a moved file, what
a second copy says to the first, a scanner taking an update away, the Remove window, and what happens after closing.
A test key in the registry and temp folders only: nothing of a real TrueStretch is read or changed."""
import os
import sys
import tempfile
import winreg
from pathlib import Path
from types import SimpleNamespace as NS

TMP = Path(tempfile.mkdtemp(prefix="ts-place-"))
os.environ["APPDATA"] = str(TMP / "appdata")
os.environ["LOCALAPPDATA"] = str(TMP / "local")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication                                     # noqa: E402
app = QApplication([])
from truestretch import VERSION, paths, place, single, system, undoall, updater     # noqa: E402

fails = []


def check(c, t):
    print(("PASS " if c else "FAIL ") + t)
    c or fails.append(t)


HKCU = winreg.HKEY_CURRENT_USER
TESTKEY = r"Software\TrueStretch-test"
place.ENTRY_KEY = TESTKEY + r"\Uninstall"
place.RUN_KEY = system.RUN_KEY = TESTKEY + r"\Run"
menu = TMP / "menu"
menu.mkdir()
place.known_folder = lambda _id: menu
home = TMP / "Downloads folder"
home.mkdir()
exe = home / "TrueStretch.exe"
PING = Path(os.environ["SystemRoot"]) / "System32" / "PING.EXE"      # a real program: Windows makes no shortcut to a broken one
exe.write_bytes(PING.read_bytes())
check(place.in_temp(exe) and not place.in_temp(Path.home() / "Downloads" / "TrueStretch.exe"), "opened from inside a .zip = Windows' temp folder")
now = {"exe": exe}
updater.installed_exe = lambda: now["exe"]
check(not place.available() and place.follow() == [], "a copy in the temp folder never puts itself anywhere")
in_temp, place.in_temp = place.in_temp, lambda _exe: False                     # the rest of this test lives in the temp folder
system.launch_command = lambda *extra: [str(now["exe"]), *extra]
real = system.known_folder(place.PROGRAMS)
check(real is not None and real.name.lower() == "programs", "the real Start menu folder is found (only looked up)")


def value(name):
    return system.reg_get(HKCU, place.ENTRY_KEY, name)


# ---- Start menu and Installed apps
check(place.available() and not place.listed(), "not listed before the player says so")
place.add()
link = menu / "TrueStretch.lnk"
check(link.is_file() and place.listed(), "the Start menu entry is there")
from PySide6.QtCore import QFile                                               # noqa: E402
check(os.path.samefile(QFile.symLinkTarget(str(link)), exe), "it opens this very file")
check(value("UninstallString") == f'"{exe}" --uninstall' and value("DisplayVersion") == VERSION and value("DisplayName") == "TrueStretch",
      "Installed apps: name, version, and Uninstall opens the Remove window")
check(value("NoModify") == 1 and value("EstimatedSize") == PING.stat().st_size // 1024, "Installed apps: size in KB, no Change button")
place.add()
check(link.is_file(), "adding twice is fine")
place.remove()
check(not link.exists() and value("DisplayName") is None and not place.listed(), "off again: nothing is left behind")
place.remove()
make, place._make_link = place._make_link, lambda *_: (_ for _ in ()).throw(OSError("no"))
try:
    place.add()
    check(False, "a refusal is reported")
except OSError:
    check(not place.listed(), "Windows refuses the shortcut: reported, no half entry")
place._make_link = make

# ---- the file moves, the entries follow
place.add()
system.set_startup(True)
check(place.follow() == [], "nothing moved: nothing to do")
moved = TMP / "Games" / "TrueStretch.exe"
moved.parent.mkdir()
os.rename(exe, moved)
now["exe"] = moved
check(place.follow() == ["startup", "entry"], "moved and opened again: both are put right")
check(place._startup_program() == moved and os.path.samefile(QFile.symLinkTarget(str(link)), moved) and value("DisplayIcon") == str(moved),
      "starting with Windows, the Start menu and Installed apps point to the new place")
second = TMP / "second.exe"
second.write_bytes(b"MZ")
now["exe"] = second
check(place.follow() == [] and value("DisplayIcon") == str(moved), "a second copy never takes over from one that still exists")
now["exe"] = moved
system.reg_set(HKCU, place.ENTRY_KEY, "DisplayVersion", "1.0.0")
check(place.follow() == [] and value("DisplayVersion") == VERSION, "after an update Installed apps shows the new version")
system.reg_set(HKCU, place.RUN_KEY, "TrueStretch", rf"{TMP}\gone.exe --minimized")
check(place._startup_program() == TMP / "gone.exe" and place.follow() == ["startup"], "an entry without quotes is read too")
system.set_startup(False)
place.remove()
check(place.follow() == [], "a player who never asked for entries gets none")
now["exe"] = None
check(not place.available() and place.follow() == [], "from source: nothing")
try:
    place.add()
    check(False, "from source add() refuses")
except OSError as exc:
    check("can't be added" in str(exc), "from source add() refuses in words")
now["exe"] = moved

# ---- what a second start says
check(single.read(b"show") == ("show", None) and single.read(b"") == ("show", None) and single.read(b"[1]") == ("show", None),
      "an older version, silence or nonsense: come to the front")
check(single.read(single.message([], moved)) == ("show", None), "the same version: come to the front")
check(single.read(single.message(["x", "--uninstall"], moved)) == ("remove", None), "Uninstall in Windows opens Remove in the running copy")


def said(version, path):
    import json
    return single.read(json.dumps({"do": "show", "version": version, "exe": str(path)}).encode())


check(said("99.0.0", moved) == ("show", moved), "a newer copy is named")
check(said("0.1.0", moved)[1] is None and said("99.0.0", TMP / "no.exe")[1] is None and said("99.0.0", "TrueStretch.exe")[1] is None
      and said("99.0.0", TMP / "appdata")[1] is None, "an older copy, a missing file, no full path: ignored")

# ---- an update that a virus scanner takes away
old = updater.old_copy(moved)
os.rename(moved, old)
check(updater.roll_back(moved) and moved.is_file() and not old.exists(), "the scanner deleted the new file: the old version is put back")
moved.write_bytes(b"MZ")
old.write_bytes(b"MZold")
check(updater.roll_back(moved) and moved.read_bytes() == b"MZold", "the new file didn't start: the old version is put back")
failed = moved.with_name("TrueStretch.failed.exe")
check(failed.exists(), "the refused file is set aside")
updater.cleanup_after_update()
check(not failed.exists() and moved.exists(), "and gone at the next start")
from truestretch.ui import update as update_ui                                 # noqa: E402
told = []
window = NS(engine=NS(notify=lambda level, text, **_: told.append(text)))
os.rename(moved, old)
update_ui._update_failed(window, moved, None)
check("took the new version" in told[-1] and "put back" in told[-1] and moved.exists(), "the player is told what happened")
moved.write_bytes(b"MZ")
update_ui._update_failed(window, moved, None)
check("didn't start" in told[-1] and "put back" not in told[-1], "nothing is claimed that didn't happen")

# ---- the plan for removing
folder = Path(os.environ["LOCALAPPDATA"]) / "TrueStretch"
(folder / "3.8.5.0").mkdir(parents=True)
(folder / "3.8.5.0" / "TrueStretch.exe").write_bytes(b"MZ")
p = place.plan()
check(p.program == moved and p.folder == folder and p.data == paths.DATA_DIR and p.one_folder, "the .exe: program, unpacked files, settings")
check(place.plan(keep_settings=True).data is None, "settings can stay")
check(not place.Removal(program=moved, folder=TMP / "none").one_folder, "no unpacked files: two places at most")
check(place.Removal(folder=folder).one_folder, "one-command install: always one folder")

# ---- after closing
data = paths.DATA_DIR
(data / "backups").mkdir(parents=True)
(data / "settings.json").write_text("{}")
paths.setup_logging()
binned, shown = [], []


def to_bin(path, ok=True):
    binned.append(Path(path))
    return ok


got = place.finish(place.plan(keep_settings=True), to_bin, shown.append)
check(binned == [] and data.is_dir(), "kept settings are not touched")
check(got == [folder] == shown and (folder / "TrueStretch.exe").is_file() and not moved.exists(), "one folder is left, with the program in it")
(folder / "TrueStretch.exe").rename(moved)
got = place.finish(place.plan(), to_bin, shown.append)
check(binned == [data], "the settings go to the Recycle Bin as one folder")
(folder / "TrueStretch.exe").rename(moved)
binned.clear()
place.finish(place.plan(), lambda path: to_bin(path, False), shown.append)
check(binned[0] == data and {b.name for b in binned[1:]} >= {"backups", "settings.json"}, "one file in use: the others still go")
(folder / "TrueStretch.exe").rename(moved)
(folder / "TrueStretch.exe").write_bytes(b"other")
shown.clear()
got = place.finish(place.plan(keep_settings=True), to_bin, shown.append)
check(got == [moved, folder] == shown and (folder / "TrueStretch.exe").read_bytes() == b"other", "never overwrites: then both are shown")


def broken(_path):
    raise OSError("no explorer")


check(place.finish(place.plan(keep_settings=True), to_bin, broken), "Explorer doesn't open: no crash at the very end")
root = TMP / "TrueStretch-src"
root.mkdir()
launcher, foreign = TMP / "TrueStretch.pyw", TMP / "mine.txt"
launcher.write_text("")
foreign.write_text("")
import json                                                                    # noqa: E402
(root / "install.json").write_text(json.dumps({"shortcuts": [str(launcher), str(foreign), 5]}))
updater.source_root = lambda: root
p = place.plan()
check(p.files == [launcher] and p.folder == root and p.program is None, "one-command install: only our own launchers, nothing else on the list")
binned.clear()
check(place.finish(place.plan(keep_settings=True), to_bin, shown.append) == [root] and binned == [launcher], "launchers to the Recycle Bin, folder shown")
(root / "install.json").write_text("broken")
check(place.plan().files == [], "unreadable list: nothing is touched")
updater.source_root = lambda: None

# ---- the window
from truestretch.ui import theme                                               # noqa: E402
from truestretch.ui.remove_dialog import NEEDS_SETTINGS, RemoveDialog          # noqa: E402
theme.load_fonts()
app.setStyleSheet(theme.stylesheet())
from PySide6.QtWidgets import QWidget                                          # noqa: E402


class Window(QWidget):
    busy = False

    def is_busy(self):
        return self.busy

    def run_background(self, _caption, work, done):
        done(work(), None)
        return True

    def after_undo_everything(self):
        pass


engine = NS(games={}, running={}, settings=NS(save=lambda: None, app={}))
state = {"left": False}
undone = []


def step(key, admin=False):
    return undoall.Step(key, key.title(), "back", lambda _h: undone.append(key), lambda: state["left"], admin)


def dialog(*steps):
    undoall.plan = lambda *_: list(steps)
    undone.clear()
    return RemoveDialog(engine, win, None)


win = Window()
d = dialog(step("optimizer"), step("startup"))
check(not d.btn_go.isHidden() and d.btn_go.text() == "Remove TrueStretch" and d.box.isChecked(), "the list, one button, settings ticked")
check(not d.rows["startup"][0].isEnabled(), "starting with Windows can't be kept for a program that is gone")
d.rows["optimizer"][0].setChecked(False)
check(not d.box.isEnabled() and not d.box.isChecked() and d.box.text() == NEEDS_SETTINGS, "keeping a change keeps the backups it needs")
d.rows["optimizer"][0].setChecked(True)
check(d.box.isEnabled() and d.box.isChecked(), "ticked again: settings can go")
place.add()
d._go()
check(undone == ["startup", "optimizer"] and d.finished_undo and d.removal is None, "everything is put back, TrueStretch is still here")
check(place.listed(), "nothing is removed before the last click")
d.grab()
d._go()
check(d.removal is not None and d.removal.data == paths.DATA_DIR and not place.listed(), "last click: Windows entries gone, the rest after closing")
state["left"] = True
d = dialog(step("optimizer"))
d._go()
check(not d.finished_undo and d.btn_go.isHidden() and "stays" in d.intro.text() and d.removal is None, "something didn't go back: TrueStretch stays")
state["left"] = False
d = dialog()
check(not d.btn_go.isHidden() and d.scroll.isHidden(), "nothing to put back: no empty list")
d.box.setChecked(False)
d._go()
check(d.finished_undo and "One key to press" == d.title.text(), "straight to the last step")
d.reject()
check(d.removal is None, "Keep TrueStretch: nothing happens")
engine.games, engine.running = {"valorant": NS(name="VALORANT")}, {"valorant": True}
d = dialog(step("optimizer"))
check(not d.btn_go.isEnabled() and "Close VALORANT" in d.intro.text(), "not while VALORANT runs")
engine.games, engine.running = {}, {}

for sub in (r"\Uninstall", r"\Run", ""):
    try:
        winreg.DeleteKey(HKCU, TESTKEY + sub)
    except OSError:
        pass
import shutil                                                                  # noqa: E402
place._close_logs()
shutil.rmtree(TMP, ignore_errors=True)
print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED")
sys.exit(bool(fails))
