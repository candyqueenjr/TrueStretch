"""The screen VALORANT is played on is remembered by the monitor itself, not by Windows' DISPLAY1 / DISPLAY2 number
(truestretch/display.py locate, Engine.choose_screen / follow_screen). Invented monitors only: nothing on the PC is read
or switched."""
import os
import sys
import tempfile
import types
from pathlib import Path

os.environ["APPDATA"] = tempfile.mkdtemp(prefix="ts-screens-")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from truestretch import display, engine as eng, settings          # noqa: E402
from truestretch.display import Display, Mode                      # noqa: E402

fails = []


def check(ok, text):
    print(("PASS " if ok else "FAIL ") + text)
    if not ok:
        fails.append(text)


GUID = "#{e6f07b5f-ee97-4a90-b076-33f57bf4eaa7}"
D1, D2, D3 = (rf"\\.\DISPLAY{n}" for n in (1, 2, 3))


def path(model, uid, parent="5&111&0"):
    return rf"\\?\DISPLAY#{model}#{parent}&UID{uid}{GUID}"


def screen(device, monitor, primary=False):
    return Display(device=device, gpu="Example GPU", primary=primary, number=int(device[-1]), monitor=monitor)


DESK, SIDE = path("AAA1111", 100), path("BBB2222", 200)
now = []
real = (display.list_displays, display.current_mode, display.set_mode, display.available_modes, display.native_size,
        display.restore_saved_mode)
display.list_displays = lambda: sorted(now, key=lambda d: not d.primary)


def connect(*screens):
    now[:] = screens


def found(device, monitor=""):
    d = display.locate(device, monitor)
    return d.device if d else None


try:
    # ---- finding a monitor again -----------------------------------------------------------------------------------
    connect(screen(D1, DESK, True), screen(D2, SIDE))
    check(found(D2, SIDE) == D2, "nothing changed: the same screen")
    check(found(D2) == D2 and found(D3) is None, "chosen before 3.7.5 (no monitor stored): found by name, as before")
    connect(screen(D1, SIDE), screen(D2, DESK, True))
    check(found(D2, SIDE) == D1, "Windows swapped DISPLAY1 and DISPLAY2: the same monitor is found under its new number")
    check(found(D2, SIDE.upper()) == D1, "upper / lower case in the path doesn't matter")
    connect(screen(D1, DESK, True), screen(D3, SIDE))
    check(found(D2, SIDE) == D3, "back from the dock as DISPLAY3: found")
    connect(screen(D1, DESK, True), screen(D2, path("CCC3333", 300)))
    check(found(D2, SIDE) is None, "another monitor has its old number: not mistaken for it")
    connect(screen(D1, DESK, True))
    check(found(D2, SIDE) is None, "unplugged: not connected")
    connect(screen(D1, DESK, True), screen(D2, path("BBB2222", 300)))
    check(found(D3, SIDE) == D2, "the same monitor on another port: found by its model")
    connect(screen(D1, path("BBB2222", 300), True), screen(D2, path("BBB2222", 400)))
    check(found(D3, SIDE) is None and found(D2, SIDE) == D2,
          "two identical monitors on new ports: only the old number can tell them apart")

    # ---- monitor drivers off: Windows may not name the monitor -------------------------------------------------------
    connect(screen(D1, "#?#UID200"), screen(D2, "#?#UID100", True))
    check(found(D2, SIDE) == D1, "drivers off, no path: the connector still finds it after a swap")
    connect(screen(D1, path("Default_Monitor", 100), True), screen(D2, path("Default_Monitor", 200)))
    check(found(D1, SIDE) == D2, "drivers off, 'Default_Monitor': found by the connector")
    connect(screen(D1, "", True), screen(D2, ""))
    check(found(D2, SIDE) == D2, "Windows says nothing about the screens: the name decides")
    check(display.current_name(D2, SIDE) == D2 and display.current_name(D3, SIDE) == D3 and display.current_name(D3) == D3,
          "current_name: the old name when the monitor can't be found")

    # ---- the engine's choice ------------------------------------------------------------------------------------------
    gs, saves = {"display": "primary", "display_monitor": ""}, []
    e = types.SimpleNamespace(gs=lambda gid: gs, save=lambda: saves.append("ui"),
                              settings=types.SimpleNamespace(save=lambda: saves.append("file")))
    for name in ("_chosen_screen", "choose_screen", "follow_screen", "display_for", "chosen_screen_missing"):
        setattr(e, name, types.MethodType(getattr(eng.Engine, name), e))
    e.follow_size = lambda *a, **k: False                 # the size that goes with the screen: test_screen_sizes.py
    connect(screen(D1, DESK, True), screen(D2, SIDE))
    check(e.display_for("v").device == D1 and not e.chosen_screen_missing("v"), "main screen chosen: the main screen")
    e.choose_screen("v", D2)
    check(gs == {"display": D2, "display_monitor": SIDE} and saves == ["ui"], "choosing a screen stores the monitor too")
    e.follow_screen("v")
    check(saves == ["ui"], "nothing changed: nothing saved again")
    connect(screen(D1, SIDE), screen(D2, DESK, True))
    check(e.display_for("v").device == D1 and not e.chosen_screen_missing("v"),
          "after a swap the engine stretches the chosen monitor, not the one that has its old number")
    e.follow_screen("v")
    check(gs["display"] == D1 and saves[-1] == "file", "...and the settings follow")
    connect(screen(D1, path("CCC3333", 300)), screen(D2, DESK, True))
    check(e.chosen_screen_missing("v") and e.display_for("v").device == D2,
          "unplugged while another monitor takes its number: the main screen is used, and it is said")
    before = dict(gs)
    e.follow_screen("v")
    e.choose_screen("v", "missing")
    check(gs == before, "the choice is kept for when that monitor comes back")
    connect(screen(D1, "#?#UID200"), screen(D2, DESK, True))
    e.follow_screen("v")
    check(gs["display_monitor"] == SIDE, "the full path is never replaced by the connector number alone")
    gs.update(display=D2, display_monitor="")
    connect(screen(D1, DESK, True), screen(D2, SIDE))
    e.follow_screen("v")
    check(gs["display_monitor"] == SIDE, "a choice from an older version learns its monitor by itself")
    e.choose_screen("v", "primary")
    check(gs == {"display": "primary", "display_monitor": ""}, "back to the main screen forgets the monitor")

    # ---- switching back after Windows renumbered the screens mid-match -----------------------------------------------
    modes = {D1: Mode(1440, 1080, 75), D2: Mode(1920, 1080, 144)}
    switched = []

    def set_mode(mode, device=None, persist=True):
        switched.append((device, mode.size))
        modes[device] = mode

    display.current_mode, display.set_mode = modes.get, set_mode
    display.available_modes = lambda device=None: [Mode(1920, 1080, 75), Mode(1440, 1080, 75)]
    display.native_size = lambda device=None: (1920, 1080)
    connect(screen(D1, SIDE), screen(D2, DESK, True))                   # it was DISPLAY2 when it was stretched
    state = settings.SessionState()
    state.mark_stretched("valorant", D2, Mode(1920, 1080, 75), Mode(1440, 1080, 75), SIDE)
    check(state.data["monitor"] == SIDE, "the session remembers which monitor is stretched")
    stub = types.SimpleNamespace(state=state, games={"valorant": None}, gs=lambda gid: {}, _revert_error_shown=False,
                                 notify=lambda *a, **k: None, changed=types.SimpleNamespace(emit=lambda: None),
                                 _stretch_like=eng.Engine._stretch_like, follow_size=lambda *a, **k: False)
    stub._revert_target = types.MethodType(eng.Engine._revert_target, stub)
    stub._revert_failed = lambda *a: False
    check(eng.Engine.revert_display(stub, "test") and switched == [(D1, (1920, 1080))],
          f"the stretched monitor goes back to normal, the other one is left alone ({switched})")
    check(not state.stretched, "...and the record is cleared")
finally:
    (display.list_displays, display.current_mode, display.set_mode, display.available_modes, display.native_size,
     display.restore_saved_mode) = real

print("ALL PASSED" if not fails else f"FAILED: {len(fails)}")
sys.exit(1 if fails else 0)
