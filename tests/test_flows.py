"""New-player flows (3.1.0), tested with fakes - no screen, driver, game or restart is touched:
the welcome scan uses calm "handled for you" rows instead of warnings and shows Riot's TPM 2.0 / Secure Boot rule,
a stretch size the driver saved but Windows lists only after a restart is explained as such (not "can't add"),
time the PC spends asleep doesn't count toward "VALORANT didn't start in time", and Optimize doesn't pre-tick
changes that need a restart."""
import os
import sys
import tempfile
import types
from pathlib import Path

os.environ["APPDATA"] = tempfile.mkdtemp(prefix="ts-flows-")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from truestretch import engine as eng, security                    # noqa: E402
from truestretch.display import Mode                                 # noqa: E402

fails = []


def check(c, t):
    print(("PASS " if c else "FAIL ") + t)
    c or fails.append(t)


# ---- welcome scan rows ---------------------------------------------------------------------------------------------
from truestretch.ui import welcome                                   # noqa: E402


def fake_engine(installed=True, downloading=False, vanguard=(True, True), drivers_off=0, drivers=2, accounts=1):
    info = types.SimpleNamespace(installed=installed, install_dir=Path("D:/Games/Example") if installed else None,
                                 extra={"downloading": downloading})
    pc = types.SimpleNamespace(gpus=[types.SimpleNamespace(name="Example GPU", friendly_driver="1.0")],
                               windows="Windows 11", game_mode=True, power_mode="Balanced", power_plan=None,
                               vanguard_installed=vanguard[0], vanguard_running=vanguard[1])
    devs = [types.SimpleNamespace(disabled=i < drivers_off) for i in range(drivers)]
    targets = [types.SimpleNamespace(is_default=False) for _ in range(accounts)]
    return types.SimpleNamespace(info={"valorant": info}, pc=pc, targets=lambda gid: targets,
                                 monitor_devices=lambda: [(None, d) for d in devs])


screens = [types.SimpleNamespace(title="Example monitor")]
ready = security.check(tpm=(security.ON, "2.0"), secure_boot=security.ON, windows11=True)
no_sb_11 = security.check(tpm=(security.ON, "2.0"), secure_boot=security.OFF, windows11=True)
no_sb_10 = security.check(tpm=(security.ON, "2.0"), secure_boot=security.OFF, windows11=False)

rows = welcome.scan_summary(fake_engine(), "valorant", screens, ready)
check(len(rows) == len(welcome.SCAN_STEPS), "one result per scan step")
check(rows[4][0] == welcome.INFO and "turns them off for you" in rows[4][1],
      "monitor drivers still on: an info row (Play stretched handles it), not a warning")
check(rows[6] == (welcome.OK, "Vanguard is running · TPM 2.0 and Secure Boot on"), "anti-cheat all good: one line")

rows = welcome.scan_summary(fake_engine(drivers_off=2), "valorant", screens, ready)
check(rows[4][0] == welcome.OK, "monitor drivers all off: good")

rows = welcome.scan_summary(fake_engine(installed=False, accounts=0), "valorant", screens, no_sb_11)
check(rows[0][0] == welcome.WARN and "next step" in rows[0][1], "game missing: the one warning that needs the player")
check("Vanguard comes with VALORANT" in rows[6][1] and "not installed" not in rows[6][1],
      "game missing: no second 'Vanguard not installed' warning")
check(rows[6][0] == welcome.WARN and "Secure Boot is off" in rows[6][1],
      "Windows 11 with Secure Boot off: the tour says so (VALORANT won't start)")
check(rows[1][0] == welcome.INFO, "no accounts yet: info (set up after the first session), not a warning")

rows = welcome.scan_summary(fake_engine(), "valorant", screens, no_sb_10)
check(rows[6][0] == welcome.OK and "Secure Boot is off" in rows[6][1],
      "Windows 10: the rule is mentioned but doesn't turn the row into a warning")

rows = welcome.scan_summary(fake_engine(installed=False, downloading=True), "valorant", screens, ready)
check(rows[0][0] == welcome.INFO and "downloading" in rows[0][1], "still downloading: said plainly, no warning")

rows = welcome.scan_summary(fake_engine(vanguard=(True, False)), "valorant", screens, None)
check(rows[6] == (welcome.INFO, "Vanguard starts after your next PC restart"),
      "Vanguard installed but not running; unreadable TPM leaves the row alone")

# ---- a size the driver saved but Windows lists only after a restart ---------------------------------------------
NATIVE, CLOSEST = Mode(1920, 1080, 144), Mode(1280, 960, 144)


def stretch_stub(driver_saves):
    s = types.SimpleNamespace()
    s.messages = []
    s.notify = lambda level, text, **kw: s.messages.append((level, text))
    s._resolved, s._create_tried, s._needs_restart = {}, set(), set()
    s.gs = lambda gid: {"width": 1440, "height": 1080}
    s.display_for = lambda gid: types.SimpleNamespace(device=r"\\.\DISPLAY1", vendor="nvidia")
    s.stretch_mode = lambda gid, modes=None: None
    s.closest_mode = lambda gid, modes=None: CLOSEST
    s.native_mode = lambda gid, modes=None: NATIVE

    def create(gid):
        if driver_saves:
            s._needs_restart.add((1440, 1080, r"\\.\DISPLAY1"))
        return None
    s.create_custom_resolution = create
    s.ensure_stretch_mode = types.MethodType(eng.Engine.ensure_stretch_mode, s)
    s.size_needs_restart = types.MethodType(eng.Engine.size_needs_restart, s)
    return s


s = stretch_stub(driver_saves=True)
check(s.ensure_stretch_mode("valorant") == CLOSEST, "saved-but-not-listed size: the closest mode is used for now")
text = " ".join(t for _, t in s.messages)
check("after you restart your PC once" in text and "can't add" not in text,
      "...and the player hears 'restart once', not 'your driver can't'")
check(s.size_needs_restart("valorant"), "...the Play screen can say so too")

s = stretch_stub(driver_saves=False)
s.ensure_stretch_mode("valorant")
check(any("can't add" in t for _, t in s.messages) and not s.size_needs_restart("valorant"),
      "driver really refused: the old 'closest stretch' message")

# ---- sleep doesn't count toward the launch timeout ----------------------------------------------------------------
z = types.SimpleNamespace(_launch_started={"valorant": 100.0})
z._skip_sleep = types.MethodType(eng.Engine._skip_sleep, z)
z._skip_sleep(200.0)
z._skip_sleep(200.5)
check(z._launch_started["valorant"] == 100.0, "normal polling: launch start unchanged")
gap = z._skip_sleep(200.5 + 3600)
check(gap == 3600 and z._launch_started["valorant"] == 3700.0, "an hour asleep: the launch start moves an hour on")
z._skip_sleep(3801.0 + 10)
check(z._launch_started["valorant"] == 3700.0, "a 10 s hiccup is not sleep")

# ---- Optimize: restart-needed changes aren't pre-ticked -------------------------------------------------------------
from truestretch import optimizer as opt                              # noqa: E402
from truestretch.ui.optimize_page import OptimizePage                  # noqa: E402

item = lambda i, restart=False, state=opt.IMPROVE: types.SimpleNamespace(id=i, can_apply=True, state=state,
                                                                          restart=restart)
page = types.SimpleNamespace(selected=set(), unticked=set(),
                             opt=types.SimpleNamespace(items=[item("a"), item("b", restart=True), item("c")]))
OptimizePage._sync_selection(page)
check(page.selected == {"a", "c"}, "after a scan: everything ticked except the change that needs a restart")
page.selected.add("b")
OptimizePage._sync_selection(page)
check("b" in page.selected, "...a restart change the player ticked stays ticked")

print("ALL PASSED" if not fails else f"FAILED: {len(fails)}")
sys.exit(1 if fails else 0)
