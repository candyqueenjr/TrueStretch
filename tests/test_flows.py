"""New-player flows (3.1.0), tested with fakes - no screen, driver, game or restart is touched:
the welcome scan uses calm "handled for you" rows instead of warnings and shows Riot's TPM 2.0 / Secure Boot rule,
a stretch size the driver saved but Windows lists only after a restart is explained as such (not "can't add"),
time the PC spends asleep doesn't count toward "VALORANT didn't start in time", and Optimize doesn't pre-tick
changes that need a restart.
3.6.0: VALORANT started outside Play stretched is explained once (and a not-set-up session doesn't flicker the
desktop), a first session notices the sign-in, and an unplugged chosen screen falls back to the main one out loud."""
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
check(rows[0][0] == welcome.WARN and "notices by itself" in rows[0][1], "game missing: the one warning that needs the player")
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
check(rows[6] == (welcome.WARN, "Restart your PC: VALORANT needs Vanguard running"),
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
                             opt=types.SimpleNamespace(items=[item("a"), item("b", restart=True), item("c")],
                                                       went_back=lambda: [], left_ids=lambda: set()))
OptimizePage._sync_selection(page)
check(page.selected == {"a", "c"}, "after a scan: everything ticked except the change that needs a restart")
page.selected.add("b")
OptimizePage._sync_selection(page)
check("b" in page.selected, "...a restart change the player ticked stays ticked")

# ---- 3.6.0: VALORANT started outside Play stretched (Riot Client, a shortcut) -----------------------------------
def start_stub(prepared=True, undone=False, drivers_on=False, ready=True, accounts=("a",), last=None, first=False,
               outside_seen=False):
    s = types.SimpleNamespace()
    s.messages = []
    s.notify = lambda level, text, routine=False: s.messages.append((level, text, routine))
    gs = {"prepared": prepared, "width": 1440, "height": 1080}
    if undone:
        gs["undone"] = True
    s.gs = lambda gid: gs
    s.settings = types.SimpleNamespace(app={"outside_hint_shown": outside_seen}, save=lambda: None)
    s.games = {"valorant": types.SimpleNamespace(name="VALORANT", target_ready=lambda t, w, h, g: ready)}
    s._first_run = {"valorant"} if first else set()
    s._not_set_up, s._signed_in_seen, s._sign_in_check = set(), set(), 0.0
    s.SIGN_IN_CHECK_S = eng.Engine.SIGN_IN_CHECK_S
    s.monitor_drivers_on = lambda gid=None: drivers_on
    s.native_mode = lambda gid, modes=None: NATIVE
    s.targets_list = [types.SimpleNamespace(key=k, is_default=False, last_signed_in=(k == last),
                                            path=Path(__file__)) for k in accounts]
    s.selected_targets = lambda gid: [types.SimpleNamespace(key="_default", is_default=True,
                                                            path=Path(__file__))] + s.targets_list
    s.changed = types.SimpleNamespace(emit=lambda: None)
    for name in ("start_check", "_session_target", "_watch_first_sign_in", "_works_unprepared"):
        setattr(s, name, types.MethodType(getattr(eng.Engine, name), s))
    return s


s = start_stub()
check(s.start_check("valorant", launched=False) is None and not s.messages,
      "set up and started from the Riot Client: nothing to say, it stretches by itself")
s = start_stub(prepared=False, ready=False)
check(s.start_check("valorant", launched=False) == "not_prepared" and len(s.messages) == 1
      and "Play stretched" in s.messages[0][1] and s.messages[0][2] is False,
      "never set up, started outside: one sentence, as a real notification the first time")
check(s.settings.app["outside_hint_shown"], "...remembered")
s = start_stub(prepared=False, ready=False, outside_seen=True)
s.start_check("valorant", launched=False)
check(s.messages and s.messages[0][2] is True, "...after that it's a routine line in the window, never a pop-up")
s = start_stub(prepared=False, undone=True)
check(s.start_check("valorant", launched=False) is None and not s.messages,
      "the player turned stretching off (Restore): silence")
s = start_stub(drivers_on=True)
check(s.start_check("valorant", launched=False) == "drivers_on" and "monitor drivers" in s.messages[0][1],
      "Windows turned the monitor drivers back on: said at start, with what fixes it")
s = start_stub(ready=False)
check(s.start_check("valorant", launched=False) == "not_ready" and "valorant" in s._not_set_up
      and "sets them back when you close" in s.messages[0][1],
      "VALORANT changed its own settings: this session isn't stretched (no flicker), fixed on close")
s = start_stub(ready=False, first=True)
check(s.start_check("valorant", launched=True) is None and not s.messages,
      "first session: already explained by Play stretched, nothing twice")
s = start_stub(accounts=("old", "new"), last="new")
check(s._session_target("valorant").key == "new", "the account signed in last is the one checked")
s = start_stub(accounts=())
check(s._session_target("valorant") is None and s.start_check("valorant", launched=False) is None,
      "no account yet (only the default file): nothing to judge, nothing said")

# _follow_match skips stretching while the session isn't set up
w = types.SimpleNamespace(poll=lambda: True, in_match=True, map="Ascent")
f = types.SimpleNamespace(watchers={"valorant": w}, _first_run=set(), _not_set_up={"valorant"},
                          _check_locked=lambda gid, wt: None, gs=lambda gid: {}, paused=False,
                          is_stretched=lambda gid=None: False, changed=types.SimpleNamespace(emit=lambda: None))
f.stretch_now = lambda gid, reason="": f.__dict__.setdefault("stretched", True)
eng.Engine._follow_match(f, "valorant")
check(not getattr(f, "stretched", False), "a match in a not-set-up session doesn't switch the desktop")
f._not_set_up = set()
eng.Engine._follow_match(f, "valorant")
check(getattr(f, "stretched", False), "...a set-up session still does")

# ---- 3.6.0: first session, the player signs in ----------------------------------------------------------------------
s = start_stub(accounts=(), first=True)
check(not s._watch_first_sign_in("valorant", now=10.0), "first session, not signed in yet: nothing")
s.targets_list.append(types.SimpleNamespace(key="new", is_default=False, last_signed_in=False, path=Path(__file__)))
check(not s._watch_first_sign_in("valorant", now=12.0), "looked again only every few seconds")
check(s._watch_first_sign_in("valorant", now=16.0) and "Close VALORANT and press Play stretched" in s.messages[-1][1],
      "signed in: one note that a restart now gives a stretched game")
check(not s._watch_first_sign_in("valorant", now=30.0) and len(s.messages) == 1, "...said once")
s = start_stub(first=False)
check(not s._watch_first_sign_in("valorant", now=99.0), "not a first session: never looks")

# ---- 3.6.0: the chosen screen isn't connected -------------------------------------------------------------------
c = types.SimpleNamespace(gs=lambda gid: {"display": r"\\.\DISPLAY3"})
real_list = eng.display.list_displays
try:
    eng.display.list_displays = lambda: [types.SimpleNamespace(device=r"\\.\DISPLAY1")]
    check(eng.Engine.chosen_screen_missing(c, "valorant"), "second screen chosen but unplugged: noticed")
    eng.display.list_displays = lambda: [types.SimpleNamespace(device=r"\\.\DISPLAY1"),
                                         types.SimpleNamespace(device=r"\\.\DISPLAY3")]
    check(not eng.Engine.chosen_screen_missing(c, "valorant"), "...plugged in: fine")
    c.gs = lambda gid: {"display": "primary"}
    check(not eng.Engine.chosen_screen_missing(c, "valorant"), "main display chosen: never missing")
finally:
    eng.display.list_displays = real_list

print("ALL PASSED" if not fails else f"FAILED: {len(fails)}")
sys.exit(1 if fails else 0)
