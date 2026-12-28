"""TrueStretch's place in Windows: the Start menu, the list of installed apps, and removing TrueStretch again.

TrueStretch stays one file that runs from wherever the player keeps it. It is never copied to another folder by itself:
programs that quietly copy themselves are what virus scanners look for. So "in the Start menu" is a shortcut to that
file plus an entry under Windows' Settings > Apps > Installed apps, both for this Windows user only (no permission
needed), and both follow the file when it is moved and opened again.

Removing: undoall.py puts the PC back first. Then, when TrueStretch has closed, the settings go to the Recycle Bin.
Windows doesn't let a running program delete itself, and the usual ways around that (a hidden command that waits and
deletes) are again what scanners look for. So the program and its unpacked files end up in one folder, Explorer opens
with it selected, and the player presses Delete."""

import json
import logging
import os
import subprocess
import tempfile
import winreg
from dataclasses import dataclass, field
from pathlib import Path

from . import APP_NAME, VERSION, paths, updater
from .paths import log
from .system import RUN_KEY, known_folder, reg_get, set_startup

ENTRY_KEY = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_NAME}"
PROGRAMS = "{A77F5D77-2E2B-44C3-A6A2-ABA601054A51}"          # this user's Start menu > Programs
HOME = "https://truestretch.pro/"


def program():
    """TrueStretch.exe as the player keeps it, or None (running from source)."""
    return updater.installed_exe()


def in_temp(exe):
    """Opened from inside a .zip (or by a test): Windows runs a copy in its temp folder that is gone tomorrow."""
    try:
        return Path(tempfile.gettempdir()).resolve() in Path(exe).resolve().parents
    except OSError:
        return False


def available():
    exe = program()
    return exe is not None and not in_temp(exe)


def shortcut_path():
    folder = known_folder(PROGRAMS)
    return folder / f"{APP_NAME}.lnk" if folder else None


def _entry():
    """The program file the Windows entry points to, or None when there is no entry."""
    icon = reg_get(winreg.HKEY_CURRENT_USER, ENTRY_KEY, "DisplayIcon")
    return Path(icon) if icon else None


def listed():
    link = shortcut_path()
    return _entry() is not None or bool(link and link.exists())


def _make_link(target, link):
    from PySide6.QtCore import QFile
    link.unlink(missing_ok=True)                 # QFile.link never overwrites
    if not QFile.link(str(target), str(link)):
        raise OSError("Windows didn't create the Start menu entry.")


def _write_entry(exe):
    try:
        size_kb = max(1, exe.stat().st_size // 1024)
    except OSError:
        size_kb = 0
    texts = {"DisplayName": APP_NAME, "DisplayVersion": VERSION, "Publisher": "candyqueenjr", "DisplayIcon": str(exe),
             "InstallLocation": str(exe.parent), "UninstallString": f'"{exe}" --uninstall', "URLInfoAbout": HOME}
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, ENTRY_KEY, 0, winreg.KEY_SET_VALUE) as key:
        for name, value in texts.items():
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
        for name, value in {"NoModify": 1, "NoRepair": 1, "EstimatedSize": size_kb}.items():
            winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)


def add():
    """Start menu + Installed apps. Raises OSError with a sentence when Windows refuses; then neither is left behind."""
    exe, link = program(), shortcut_path()
    if not available() or link is None:
        raise OSError("This copy of TrueStretch can't be added to the Start menu.")
    try:
        _make_link(exe, link)
        _write_entry(exe)
    except OSError:
        remove()
        raise
    log.info("Added to the Start menu and Installed apps: %s", exe)


def remove():
    link = shortcut_path()
    if link:
        link.unlink(missing_ok=True)
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, ENTRY_KEY)
    except FileNotFoundError:
        pass


def _startup_program():
    """The program file that starts with Windows, or None."""
    command = reg_get(winreg.HKEY_CURRENT_USER, RUN_KEY, APP_NAME) or ""
    if command.startswith('"'):
        return Path(command[1:].partition('"')[0])
    return Path(command.partition(" --")[0]) if command else None


def follow():
    """Every start: when TrueStretch.exe was moved or renamed, "start with Windows" and the Start menu pointed at a file
    that is gone, and said nothing. They follow the file now. A second copy never takes them over from one that still exists.
    Returns what was put right ("startup", "entry")."""
    exe, done = program(), []
    if not available():
        return done
    try:
        old = _startup_program()
        if old is not None and not old.exists():
            set_startup(True)
            done.append("startup")
        entry = _entry()
        if entry is not None:
            here = os.path.normcase(str(entry)) == os.path.normcase(str(exe))
            version = reg_get(winreg.HKEY_CURRENT_USER, ENTRY_KEY, "DisplayVersion")
            if not here and not entry.exists():
                add()
                done.append("entry")
            elif here and version != VERSION:             # after an update
                _write_entry(exe)
    except OSError as exc:
        log.warning("Couldn't bring the Windows entries up to date: %s", exc)
    if done:
        log.info("TrueStretch was moved to %s: %s put right", exe, " and ".join(done))
    return done


# ---- removing ---------------------------------------------------------------------------------------------------

@dataclass
class Removal:
    """What happens when TrueStretch has closed. data: the settings folder, or None to keep it. files: shortcuts.
    program: the .exe. folder: the unpacked files (or, for the one-command install, everything)."""
    data: Path = None
    files: list = field(default_factory=list)
    program: Path = None
    folder: Path = None

    @property
    def one_folder(self):
        """True when the .exe can be put into the folder (same drive), so there is one thing to delete."""
        if self.program is None or self.folder is None:
            return True
        try:
            return self.folder.is_dir() and os.stat(self.program).st_dev == os.stat(self.folder).st_dev
        except OSError:
            return False


def plan(keep_settings=False):
    data = None if keep_settings else paths.DATA_DIR
    root = updater.source_root()
    if root is not None:                                     # the one-command install: one folder, two launchers
        try:
            made = json.loads((root / updater.SOURCE_MARKER).read_text(encoding="utf-8")).get("shortcuts", [])
        except (OSError, ValueError, AttributeError):
            made = []
        ours = [Path(p) for p in made if isinstance(p, str) and Path(p).name == f"{APP_NAME}.pyw"]
        return Removal(data, ours, None, root)
    exe = program()
    local = os.environ.get("LOCALAPPDATA")
    folder = Path(local) / APP_NAME if exe is not None and local else None
    return Removal(data, [], exe, folder)


def _to_bin(path):
    from PySide6.QtCore import QFile
    return bool(QFile.moveToTrash(str(path)))


def _close_logs():
    for handler in list(log.handlers):
        if isinstance(handler, logging.FileHandler):
            handler.close()
            log.removeHandler(handler)


def show_selected(path):
    subprocess.Popen(f'explorer.exe /select,"{path}"')


def finish(removal, to_bin=_to_bin, show=show_selected):
    """The last thing this process does, after the window, the engine and the settings are closed. Nothing is erased for
    good: settings and launchers go to the Recycle Bin, the program is left to the player. Returns what Explorer shows."""
    log.info("Removing TrueStretch: settings %s", "to the Recycle Bin" if removal.data else "kept")
    for path in removal.files:
        if path.exists():
            to_bin(path)
    if removal.data is not None and removal.data.is_dir():
        _close_logs()
        if not to_bin(removal.data):                         # one file in use stops the whole folder: take the others
            for child in list(removal.data.iterdir()):
                to_bin(child)
    shown = []
    program_file = removal.program
    if program_file is not None and removal.one_folder and removal.folder is not None:
        target = removal.folder / program_file.name
        try:
            if target.exists():
                raise FileExistsError(target)
            os.rename(program_file, target)                  # allowed while it runs; deleting isn't
            program_file = None
        except OSError as exc:
            log.warning("The program stays where it is: %s", exc)
    if program_file is not None and program_file.exists():
        shown.append(program_file)
    if removal.folder is not None and removal.folder.is_dir():
        shown.append(removal.folder)
    for path in shown:
        try:
            show(path)
        except OSError as exc:
            log.warning("Explorer didn't open: %s", exc)
    return shown
