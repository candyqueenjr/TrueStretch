"""Setups: the player's stretch under a name ("Ranked", "Fun"), back with one click.

A setup keeps the size (with the screen it was saved on), Game Color and, on laptops, Play Mode. The list `setups` lives in the
game's settings; only plain settings are touched here. Which setup is in use is never stored: it is the one that matches what is
set right now, so it can't be wrong after a tile, a hotkey or a switch changed something."""

from . import gamecolor
from .screensizes import carried

MOST = 6
NAME = 24                               # characters
IDEAS = ("Ranked", "Fun", "Practice")   # offered as names


def clean(name):
    return " ".join(str(name or "").split())[:NAME].strip()


def entries(gs):
    """The saved list itself, without anything damaged and without a name twice."""
    saved, good, names = gs.get("setups"), [], set()
    for e in saved if isinstance(saved, list) else []:
        if (isinstance(e, dict) and isinstance(e.get("name"), str) and clean(e["name"]) == e["name"] != ""
                and e["name"].casefold() not in names and _size(e.get("size")) and _size(e.get("native"))):
            names.add(e["name"].casefold())
            good.append(e)
    if not isinstance(saved, list) or len(good) != len(saved):
        saved = gs["setups"] = good[:MOST]
    return saved


def _size(value):
    return isinstance(value, (list, tuple)) and len(value) == 2 and all(isinstance(v, int) and 0 < v < 20000 for v in value)


def find(gs, name):
    return next((e for e in entries(gs) if e["name"].casefold() == clean(name).casefold()), None)


def now(gs, native, play_mode=None):
    """What a setup saved at this moment would keep. play_mode: None on a desktop PC."""
    level = gs.get("game_color_level")
    return {"size": [int(gs["width"]), int(gs["height"])], "native": list(native), "refresh": gs.get("refresh", "max"),
            "color": bool(gs.get("game_color")), "level": level if level in gamecolor.LEVEL_PERCENT else "medium",
            "play_mode": play_mode}


def save(gs, name, what):
    """Keep `what` under this name; a setup of that name is replaced where it stands. None: no name, or the list is full."""
    name, saved = clean(name), entries(gs)
    if not name:
        return None
    entry = find(gs, name)
    if entry is None:
        if len(saved) >= MOST:
            return None
        entry = {}
        saved.append(entry)
    entry.clear()
    entry.update(name=name, **what)
    return entry


def rename(gs, name, new):
    """False when there is no name, or another setup has it."""
    entry, other, new = find(gs, name), find(gs, new), clean(new)
    if entry is None or not new or (other is not None and other is not entry):
        return False
    entry["name"] = new
    return True


def delete(gs, name):
    entry = find(gs, name)
    if entry is not None:
        entries(gs).remove(entry)
    return entry is not None


def size_on(entry, native, presets):
    """The size this setup gives a screen: the same one, or players just as wide on a screen of another shape."""
    return tuple(carried(entry["size"], entry["native"], native, presets))


def in_use(entry, gs, native, presets, play_mode=None):
    """True when everything this setup keeps is set right now."""
    if size_on(entry, native, presets) != (int(gs["width"]), int(gs["height"])):
        return False
    if tuple(entry["native"]) == tuple(native) and entry.get("refresh", "max") != gs.get("refresh", "max"):
        return False
    if bool(entry.get("color")) != bool(gs.get("game_color")):
        return False
    if entry.get("color") and entry.get("level", "medium") != gs.get("game_color_level", "medium"):
        return False
    return play_mode is None or entry.get("play_mode") is None or bool(entry["play_mode"]) == bool(play_mode)
