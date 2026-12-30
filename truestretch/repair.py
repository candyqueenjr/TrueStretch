"""Something is wrong: the player clicks what the screen looks like, this module looks why and repairs what it can.

One function per picture. Each returns an Answer: what was looked at (and put right), and the one thing left to do. No
windows here, so every path is tested with a fake engine; ui/wrong_dialog.py draws it. Nothing closes the game, and a
Windows administrator prompt only ever follows a click on a button that says so."""

from dataclasses import dataclass, field

from . import display, hotkeys
from .display import DisplayError
from .engine import MonitorDriversOn, StretchError
from .system import count, plain_error

FIXED, FINE, TODO, NOTE = "fixed", "fine", "todo", "note"

# Buttons an answer can end with: key -> words on the button. ui/wrong_dialog.py knows what each does.
ACTIONS = {
    "test": "Test stretch", "play": "Play stretched", "again": "Play when I close it", "drivers": "Turn monitor drivers off",
    "normal": "Back to normal now", "native": "Use my screen's own size", "lighter": "Try a lighter stretch",
    "display": "Windows display settings", "sound": "Open Windows sound",
}


@dataclass
class Step:
    state: str              # fixed (TrueStretch just did it) | fine | todo (the player's turn) | note
    text: str


@dataclass
class Answer:
    title: str
    steps: list = field(default_factory=list)
    action: str = ""        # key of ACTIONS, "" = nothing left to press
    refit: bool = False     # switch to normal and back once: the window does it, with a pause in between

    @property
    def fixed(self):
        return any(s.state == FIXED for s in self.steps)

    @property
    def waits(self):
        return any(s.state == TODO for s in self.steps)


def _name(e, gid):
    return e.games[gid].name


def _installed(e, gid):
    info = e.info.get(gid)
    return bool(info and info.installed)


def _turn_on_auto(e, gid, steps):
    """Stretching by hand is the usual reason for a switch at the wrong moment."""
    gs = e.gs(gid)
    if not gs.get("auto_match", True):
        gs["auto_match"] = True
        e.save()
        steps.append(Step(FIXED, "Automatic stretching was off. It's on again and switches at the right moment."))


def _stuck_session(e, gid, steps):
    """The game runs, but not in a way that can stretch: say why. True when closing it and Play stretched solves it."""
    status = e.session_status(gid)
    if status is None or not (status.again or status.key == "first"):
        return False
    steps.append(Step(TODO, f"{status.title}. {status.detail}"))
    return status.again


def bars(e, gid, still=False):
    """Black strips left and right. still: a Test stretch showed them again after the repair."""
    gs, steps = e.gs(gid), []
    if not gs.get("auto_scaling", True):
        gs["auto_scaling"] = True
        e.save()
        steps.append(Step(FIXED, "Automatic scaling was off in Advanced. It's on again."))
    steps.append(Step(FIXED, "Scaling set to full screen again, in your graphics driver and in Windows.")
                 if e.repair_scaling(gid) else
                 Step(TODO, "Windows refused the scaling. Restart your PC once, then try again."))
    if e.running.get(gid):
        if _stuck_session(e, gid, steps):
            return Answer("This match can't fill the screen, the next one can", steps, "again")
        return Answer("Repaired. Look at the game now", steps)
    if _installed(e, gid):
        if e.monitor_drivers_on(gid):
            steps.append(Step(TODO, f"The monitor drivers are on, so {_name(e, gid)} can read the real shape of your screen. "
                                    "Your screen works without them."))
            return Answer("Found it: one Windows prompt is left", steps, "drivers")
        wrong = [t for t in e.selected_targets(gid) if t.path.exists() and not t.stretched]
        if wrong and not gs.get("undone"):
            try:
                e.prepare(gid)
                steps.append(Step(FIXED, f"Black bars were switched on in {count(len(wrong), 'VALORANT settings file')}. "
                                         "Switched off."))
            except MonitorDriversOn:
                return Answer("Found it: one Windows prompt is left", steps, "drivers")
            except StretchError as exc:
                steps.append(Step(TODO, plain_error(exc)))
    if still:
        steps += [Step(TODO, "Restart your PC once. Some graphics drivers only use the new scaling after that."),
                  Step(TODO, "Still there? Press the buttons on your monitor, find Picture size and pick Full or Wide.")]
        return Answer("Your screen or driver keeps the bars", steps, "test")
    return Answer("Repaired. Look again", steps, "test")


def letterbox(e, gid):
    """Black strips top and bottom in a match: the desktop switched before the round had loaded."""
    steps = []
    _turn_on_auto(e, gid, steps)
    if e.running.get(gid) and e.match_state(gid) == "in match":
        if _stuck_session(e, gid, steps):
            return Answer("This match can't be put right, the next one can", steps, "again")
        steps.append(Step(FIXED, "Switched to normal and back once, so VALORANT takes the new size."))
        return Answer("Look at the game now", steps, refit=True)
    steps += [Step(NOTE, "It happens when the screen switches before the round has loaded."),
              Step(NOTE, f"You're not in a match now. If you see it in a round, press {hotkeys.label('toggle')} twice, or "
                         "come back here and click this picture.")]
    return Answer("Quick to put right during the match", steps)


def slim(e, gid):
    """The picture fills the screen but players are as slim as ever: nothing is stretched, and why."""
    gs, name, steps = e.gs(gid), _name(e, gid), []
    native = e.native_mode(gid)
    if native and int(gs["width"]) * native.height >= native.width * int(gs["height"]) * 0.996:
        level = _level(e, gid, 4 / 3)
        if level:
            gs["width"], gs["height"] = level[0], level[1]
            e.save()
            steps.append(Step(FIXED, f"The size you had chosen doesn't stretch. Now it's {level[0]} × {level[1]}, "
                                     f"{level[2]:.2f}× wider."))
    _turn_on_auto(e, gid, steps)
    size = f"{gs['width']} × {gs['height']}"
    if e.running.get(gid):
        if _stuck_session(e, gid, steps):
            return Answer("This session can't stretch, the next one can", steps, "again")
        if e.match_state(gid) != "in match":
            if e.paused:
                e.paused = False
                steps.append(Step(FIXED, "The stretch was paused for the next match. It's on again."))
            steps.append(Step(FINE, f"You're in the menu. That always stays normal, your match stretches to {size}."))
            return Answer("Set up: the match will be stretched", steps)
        if e.is_stretched(gid):
            steps.append(Step(FIXED, "Switched to normal and back once, so VALORANT takes the new size."))
            return Answer("Look at the game now", steps, refit=True)
        e.paused = False
        try:
            e.stretch_now(gid, "repair")
            steps.append(Step(FIXED, f"Your match wasn't stretched. Now it is, to {size}."))
            return Answer("Look at the game now", steps)
        except StretchError as exc:
            steps.append(Step(TODO, plain_error(exc)))
            return Answer("Windows refused the size", steps, "display")
    if not _installed(e, gid):
        steps.append(Step(TODO, f"{name} isn't on this PC yet. The test shows your desktop stretched."))
        return Answer(f"Nothing to stretch without {name}", steps, "test")
    if gs.get("undone"):
        steps.append(Step(TODO, f"You put {name} back to normal, so nothing is stretched until you press Play stretched."))
        return Answer("Stretching is switched off", steps, "play")
    if not gs.get("prepared") and not e._works_unprepared(gid):
        steps.append(Step(TODO, f"{name} has to be started with Play stretched. From the Riot Client alone it stays normal."))
        return Answer("Start it with Play stretched", steps, "play")
    steps.append(Step(FINE, f"Ready: your next match stretches to {size} as soon as the map has loaded."))
    steps.append(Step(NOTE, "Menus, agent select and loading always look normal."))
    return Answer("Everything is set up", steps, "test")


def _level(e, gid, factor):
    """(width, height, factor, note) of the stretch size closest to `factor`."""
    levels = e.stretch_levels(gid)
    return min(levels, key=lambda level: abs(level[2] - factor)) if levels else None


def blurry(e, gid):
    gs, steps = e.gs(gid), []
    native = e.native_mode(gid)
    w, h = int(gs["width"]), int(gs["height"])
    if native and h != native.height and w and h:
        level = _level(e, gid, (native.width / native.height) / (w / h))
        if level:
            gs["width"], gs["height"] = level[0], level[1]
            e.save()
            steps.append(Step(FIXED, f"{w} × {h} has another height than your screen, and that blurs everything. Now it's "
                                     f"{level[0]} × {level[1]}: every line of your screen is used."))
            return Answer("Sharper from now on", steps, "" if e.running.get(gid) else "test")
    if e.size_needs_restart(gid):
        steps.append(Step(TODO, f"Your graphics driver has {w} × {h}, but Windows uses it only after a restart. Until then a "
                                "size close to it is used."))
        return Answer("Restart your PC once", steps)
    steps.append(Step(FINE, f"{w} × {h} has the same height as your screen. That is as sharp as this stretch gets."))
    steps.append(Step(NOTE, "Wider always means a little softer, because fewer columns fill the same screen."))
    lighter = any(level[0] > w for level in e.stretch_levels(gid))
    return Answer("Your size is right", steps, "lighter" if lighter else "")


def stuck(e, gid):
    """The desktop itself looks stretched."""
    steps, d = [], e.display_for(gid)
    if e.is_stretched(gid):
        if e.running.get(gid) and e.match_state(gid) == "in match":
            steps.append(Step(NOTE, "A match is running, so the whole screen is stretched. It goes back by itself in the menu."))
            return Answer("That's your match", steps, "normal")
        if e.revert_display("repair"):
            steps.append(Step(FIXED, "Your desktop was still stretched. It's back to normal."))
            return Answer("It's back to normal", steps)
        steps.append(Step(TODO, "Windows doesn't switch back yet. TrueStretch tries again every few seconds."))
        return Answer("Windows refuses at the moment", steps, "display")
    if e.fix_leftover_stretch(gid, "repair"):
        steps.append(Step(FIXED, "Your desktop had been left at a stretched size. It's back to normal."))
        return Answer("It's back to normal", steps)
    current = display.current_mode(d.device) if d else None
    native = display.native_size(d.device) if d else None
    if current and native and current.size != tuple(native):
        steps.append(Step(TODO, f"Your desktop is at {current.width} × {current.height}. Your screen is made for "
                                f"{native[0]} × {native[1]}."))
        return Answer("Your desktop uses another size", steps, "native")
    size = f"{current.width} × {current.height}" if current else "its own size"
    steps.append(Step(FINE, f"Your desktop is at {size}, exactly what your screen is made for."))
    steps.append(Step(NOTE, "Everything just looks big? That's Scale in Windows' display settings."))
    return Answer("Your desktop is normal", steps, "display")


def use_native(e, gid):
    """The button after stuck(): the player's desktop to the size the screen is made for. Raises StretchError."""
    d = e.display_for(gid)
    try:
        mode = display.back_to_native(d.device if d else None, persist=True)
    except DisplayError as exc:
        raise StretchError(plain_error(exc)) from exc
    e.changed.emit()
    return Answer("It's back to normal", [Step(FIXED, f"Your desktop is at {mode.width} × {mode.height} now.")])
