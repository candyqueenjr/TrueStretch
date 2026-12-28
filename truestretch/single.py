"""Two copies of TrueStretch at once: what a second start says to the one that is already running.

Only one runs at a time. Until 3.8.4 a second start could only say "come to the front". So a player who downloaded a new version
and opened it, while the old one sat next to the clock, saw the old window and thought the download was broken."""

import json
from pathlib import Path

from . import VERSION
from .updater import parse_version

SHOW, REMOVE = "show", "remove"


def message(argv, exe):
    """What this start asks for, as bytes for the running copy. Older versions only notice that somebody called."""
    return json.dumps({"do": REMOVE if "--uninstall" in argv else SHOW, "version": VERSION,
                       "exe": str(exe) if exe else ""}).encode("utf-8")


def read(data):
    """(what to do, program file of a newer copy or None). Anything unreadable means: come to the front."""
    try:
        said = json.loads(bytes(data).decode("utf-8"))
        what = REMOVE if said.get("do") == REMOVE else SHOW
        version, exe = str(said.get("version", "")), Path(str(said.get("exe") or ""))
    except (ValueError, AttributeError, UnicodeDecodeError):
        return SHOW, None
    newer = parse_version(version) > parse_version(VERSION)
    if what == SHOW and newer and exe.is_absolute() and exe.suffix.lower() == ".exe" and exe.is_file():
        return what, exe
    return what, None
