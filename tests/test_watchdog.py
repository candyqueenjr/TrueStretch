"""The guard process (truestretch/watchdog.py) with fakes: no real screen, process or session file is touched.

When TrueStretch closes, crashes or is killed while the desktop is stretched, the guard must put the normal size back
- but only after VALORANT has closed, never when the player chose to stay stretched, never when a newer TrueStretch
took over, and never by falling back to the stretched mode. Game Color and Play Mode never outlive TrueStretch.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from truestretch import display, watchdog                            # noqa: E402

FAILED = []


def check(c, t):
    print(("PASS " if c else "FAIL ") + t)
    if not c:
        FAILED.append(t)


tmp = Path(tempfile.mkdtemp(prefix="ts-watchdog-"))
state_file = tmp / "session.json"
DEAD_PID = 999999                               # no such process: "TrueStretch has ended" at once
NATIVE = [1920, 1080, 144]
calls = []
fake = {"game": [], "set_mode_error": None, "color_error": None, "scaling_error": None}


def fake_set_mode(mode, device=None, **kw):
    calls.append(("set_mode", (mode.width, mode.height), device))
    if fake["set_mode_error"]:
        raise display.DisplayError(fake["set_mode_error"])


def fake_restore_saved(device=None):
    calls.append(("saved_mode", device))


def fake_scaling(device, value):
    calls.append(("scaling", device, value))
    if fake["scaling_error"]:
        raise OSError(fake["scaling_error"])


def fake_color(only_owner=None):
    calls.append(("color", only_owner))
    if fake["color_error"]:
        raise RuntimeError(fake["color_error"])
    return True


def fake_power(only_owner=None):
    calls.append(("power", only_owner))
    return False


def fake_processes():
    # each call pops one answer: VALORANT running for a few checks, then closed
    return fake["game"].pop(0) if fake["game"] else set()


sleeps = []
watchdog.STATE_FILE = state_file
watchdog.display.set_mode = fake_set_mode
watchdog.display.restore_saved_mode = fake_restore_saved
watchdog.displayconfig.set_scaling = fake_scaling
watchdog.gamecolor.restore_saved = fake_color
watchdog.playmode.restore_saved = fake_power
watchdog.running_processes = fake_processes
watchdog.time.sleep = lambda s: sleeps.append(s)


def session(**kw):
    state_file.write_text(json.dumps(kw), encoding="utf-8")


def run(**kw):
    calls.clear()
    sleeps.clear()
    fake.update({"game": [], "set_mode_error": None, "color_error": None, "scaling_error": None})
    fake.update(kw)
    watchdog.run(DEAD_PID)
    return calls


def saved():
    try:
        return json.loads(state_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


# ---- nothing to undo ---------------------------------------------------------------------------------------------
session()
c = run()
check(("color", DEAD_PID) in c and ("power", DEAD_PID) in c, "Game Color and Play Mode are put back for this pid")
check(not [x for x in c if x[0] in ("set_mode", "saved_mode")], "not stretched: the desktop is left alone")
state_file.unlink()
c = run()
check(not [x for x in c if x[0] == "set_mode"], "no session file at all: nothing happens, no crash")
state_file.write_text("{ broken", encoding="utf-8")
c = run()
check(not [x for x in c if x[0] == "set_mode"] and state_file.read_text() == "{ broken",
      "a broken session file is read as nothing to do and left as it is")

# ---- the player chose to stay stretched --------------------------------------------------------------------------
session(stretched=True, keep_on_exit=True, previous=NATIVE, device="\\\\.\\DISPLAY1")
c = run()
check(not [x for x in c if x[0] == "set_mode"] and saved()["stretched"], "keep_on_exit: stays stretched")

# ---- a newer TrueStretch took over -------------------------------------------------------------------------------
session(stretched=True, owner=os.getpid(), previous=NATIVE, device="\\\\.\\DISPLAY1")
c = run()
check(not [x for x in c if x[0] == "set_mode"] and saved()["stretched"],
      "another running TrueStretch owns the session: the guard steps aside")
session(stretched=True, owner=DEAD_PID - 1, previous=NATIVE, device="\\\\.\\DISPLAY1")
c = run()
check(("set_mode", (1920, 1080), "\\\\.\\DISPLAY1") in c, "the recorded owner is gone too: the guard restores")

# ---- the normal case: wait for VALORANT, then restore ------------------------------------------------------------
session(stretched=True, owner=DEAD_PID, previous=NATIVE, device="\\\\.\\DISPLAY1", previous_scaling=2)
game = {"valorant-win64-shipping.exe", "explorer.exe"}
c = run(game=[game, game, game, {"explorer.exe"}])
order = [x[0] for x in c]
check(len(sleeps) == 3, f"waits while VALORANT runs (checked every 2 s, {len(sleeps)} waits)")
check(order.index("color") < order.index("set_mode"), "the colour goes back at once, the desktop after the game")
check(("set_mode", (1920, 1080), "\\\\.\\DISPLAY1") in c, "the stored previous mode on the stored screen")
check(("scaling", "\\\\.\\DISPLAY1", 2) in c, "the previous scaling is put back")
check(saved() == {}, "the session record is cleared after restoring")

# ---- fallbacks: never the stretched mode -------------------------------------------------------------------------
session(stretched=True, device="\\\\.\\DISPLAY2")
c = run()
check(("saved_mode", "\\\\.\\DISPLAY2") in c and not [x for x in c if x[0] == "set_mode"],
      "no previous mode recorded: Windows' saved mode is used")
check(saved() == {}, "cleared after the fallback too")
session(stretched=True, previous=NATIVE, device="\\\\.\\DISPLAY1")
c = run(set_mode_error="mode not supported")
check([x[0] for x in c][-1] == "saved_mode", "the driver refuses the old mode: Windows' saved mode instead")
check(not [x for x in c if x[0] == "scaling"], "no scaling recorded: scaling left alone")

# ---- Windows renumbered the screens while VALORANT ran (3.7.5) ----------------------------------------------------
real_name = watchdog.display.current_name
watchdog.display.current_name = lambda device, monitor="": "\\\\.\\DISPLAY2" if monitor == "MON-A" else device
session(stretched=True, previous=NATIVE, device="\\\\.\\DISPLAY1", monitor="MON-A", previous_scaling=2)
c = run()
check(("set_mode", (1920, 1080), "\\\\.\\DISPLAY2") in c and ("scaling", "\\\\.\\DISPLAY2", 2) in c,
      "the stretched monitor is restored under its new number")


def _no_lookup(device, monitor=""):
    raise OSError("no display driver")


watchdog.display.current_name = _no_lookup
session(stretched=True, previous=NATIVE, device="\\\\.\\DISPLAY1", monitor="MON-A")
c = run()
check(("set_mode", (1920, 1080), "\\\\.\\DISPLAY1") in c, "the lookup fails: the recorded name is used")
watchdog.display.current_name = real_name

# ---- errors never crash the guard --------------------------------------------------------------------------------
session(stretched=True, previous=NATIVE, device="\\\\.\\DISPLAY1", previous_scaling=3)
c = run(color_error="driver gone", scaling_error="CCD failed")
check(("set_mode", (1920, 1080), "\\\\.\\DISPLAY1") in c, "a colour error doesn't stop the desktop restore")
check(saved().get("stretched"), "a failed scaling restore keeps the record (TrueStretch repairs it at its next start)")

# ---- start_for: the guard is started outside TrueStretch's job, with fallbacks ---------------------------------
import subprocess  # noqa: E402
tries = []
real_popen = subprocess.Popen


def popen(cmd, creationflags=0, **kw):
    tries.append(creationflags)
    if creationflags & watchdog.CREATE_BREAKAWAY_FROM_JOB:
        raise OSError("access denied (job without breakaway)")
    return None


subprocess.Popen = popen
watchdog.subprocess.Popen = popen
try:
    ok = watchdog.start_for(4242)
    check(ok and len(tries) == 2 and not tries[1] & watchdog.CREATE_BREAKAWAY_FROM_JOB,
          "breakaway refused: started detached without it")
    tries.clear()
    watchdog.subprocess.Popen = lambda cmd, creationflags=0, **kw: (tries.append(creationflags),
                                                                    (_ for _ in ()).throw(OSError("no")))[1]
    check(not watchdog.start_for(4242) and len(tries) == 3, "all three ways fail: False, no crash")
finally:
    subprocess.Popen = real_popen
    watchdog.subprocess.Popen = real_popen
cmd = watchdog.launch_command("--watchdog", "4242")
check(cmd[-2:] == ["--watchdog", "4242"], "the guard is told which TrueStretch to watch")
check(watchdog._alive(os.getpid()) and not watchdog._alive(DEAD_PID), "_alive: this process yes, a dead pid no")

print("\nALL PASSED" if not FAILED else f"\n{len(FAILED)} FAILED")
sys.exit(1 if FAILED else 0)
