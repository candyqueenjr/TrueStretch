"""From Play stretched to the end of the game (3.7.4), tested with fakes - no screen, driver, launcher or game is
touched: the Riot Client closed or busy while TrueStretch waits, what the card says in every moment of a session, a
game started without Play stretched (never a desktop switch for nothing), TrueStretch opened after the game, and the
engine's own switching rules (levels, hotkey, pause, the size to go back to, the locked-resolution warning)."""
import os
import sys
import tempfile
import types
from pathlib import Path

os.environ["APPDATA"] = tempfile.mkdtemp(prefix="ts-session-")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from truestretch import engine as eng, hotkeys, session               # noqa: E402
from truestretch.display import DisplayError, Mode                     # noqa: E402
from truestretch.games.valorant import Valorant                        # noqa: E402

fails = []
HERE = Path(__file__)
GID = "valorant"
NATIVE, STRETCH = Mode(1920, 1080, 144), Mode(1440, 1080, 144)
RIOT, GAME = {"riotclientservices.exe", "explorer.exe"}, {"valorant-win64-shipping.exe", "riotclientservices.exe"}


def check(c, t):
    print(("PASS " if c else "FAIL ") + t)
    c or fails.append(t)


# ---- is the Riot Client there? ------------------------------------------------------------------------------------
val = Valorant()
check(val.launcher_running(RIOT) is True, "the Riot Client is recognised")
check(val.launcher_running({"explorer.exe"}) is False, "...and its absence")
check(val.launcher_running(set()) is None, "an unreadable process list means 'can't tell', not 'closed'")

w = session.LaunchWatch()
check(w.check(False, 1, 600, 1) == session.WAIT and w.check(False, 25, 600, 25) == session.WAIT,
      "the Riot Client gets time to show up")
check(w.check(False, 31.5, 600, 31.5) == session.CLOSED, "...but not forever")
w = session.LaunchWatch()
w.check(True, 5, 600, 5)
check(w.check(False, 10, 600, 10) == session.WAIT and w.check(True, 20, 600, 20) == session.WAIT
      and w.check(False, 35, 600, 35) == session.WAIT, "a Riot Client that restarts itself to update isn't 'closed'")
check(w.check(False, 56, 600, 56) == session.CLOSED, "gone for 20 seconds: the player closed it")
w = session.LaunchWatch()
check(w.check(None, 500, 600, 500) == session.WAIT and w.check(None, 601, 600, 601) == session.TIMEOUT,
      "can't tell: only the long timeout counts")

# ---- the words -------------------------------------------------------------------------------------------------------
S = session.playing
check(not session.waiting("VALORANT", 3).stuck, "just pressed Play: nothing to do")
late = session.waiting("VALORANT", 60)
check(late.stuck and "Riot Client" in late.title and "Sign in" in late.detail and "updating" in late.detail,
      "nothing after 45 s: sign in or let it update, in the Riot Client")
st = S("VALORANT", "in match", "1440 × 1080")
check(st.key == "stretched" and st.kind == "accent" and "1440 × 1080" in st.title
      and hotkeys.label("more") in st.detail, "stretched: the size and the live hotkeys")
for reason, word in (("first", "Sign in"), ("not_prepared", "press Play stretched"), ("undone", "Stretching is off"),
                     ("drivers_on", "monitor drivers"), ("not_ready", "sets them back"), ("locked", "locked")):
    st = S("VALORANT", "menu", reason=reason)
    check(st.key == reason and word in f"{st.title} {st.detail}" and st.badge == "Not stretched",
          f"a session that can't stretch says why ({reason})")
check("Close VALORANT" in S("VALORANT", "menu", reason="first", signed_in=True).detail,
      "first session, signed in: what to do next stays on screen")
check(S("VALORANT", "menu").key == "menu" and "next match stretches" in S("VALORANT", "menu").title, "menu: set up")
check(S("VALORANT", "menu", paused=True).title == "Paused for the next match", "menu, paused by the hotkey")
check(S("VALORANT", "menu", auto=False).key == "by_hand", "automatic stretching off: said in the menu")
check(S("VALORANT", "starting").key == "loading", "the game is still loading")
check(S("VALORANT", "in match").key == "native" and S("VALORANT", "in match", paused=True).key == "paused"
      and S("VALORANT", "in match", auto=False).key == "by_hand", "in a match on the normal resolution: why")
every = [session.waiting("VALORANT", t) for t in (0, 60)] + [S("VALORANT", m, reason=r) for m in ("menu", "in match")
         for r in (None, "first", "not_prepared", "undone", "drivers_on", "not_ready", "locked")]
check(all(len(s.title) <= 45 and len(s.detail) <= 175 for s in every), "every text fits the card")


# ---- the engine while waiting -------------------------------------------------------------------------------------
class Signal:
    def __init__(self):
        self.count = 0

    def emit(self, *_):
        self.count += 1


def engine(prepared=True, undone=False, ready=True, drivers_on=False, accounts=1, running=False, **gs):
    s = types.SimpleNamespace(messages=[], changed=Signal(), reverted=[], stretched=[])
    s.notify = lambda level, text, routine=False: s.messages.append((level, text))
    conf = {"prepared": prepared, "width": 1440, "height": 1080, **gs}
    if undone:
        conf["undone"] = True
    s.conf = conf
    s.gs = lambda gid: conf
    s.settings = types.SimpleNamespace(app={}, save=lambda: None)
    s.launches = []
    s.games = {GID: types.SimpleNamespace(
        name="VALORANT", target_ready=lambda *a: ready, launcher_running=val.launcher_running,
        launch=lambda info, g: s.launches.append(1), presets_for=val.presets_for)}
    s.info, s.running = {GID: None}, {GID: running}
    s._launch_started, s._launch_watch, s._launch_stuck = {}, {}, set()
    s._session_note, s._start_checked, s._not_set_up = {}, set(), set()
    s._first_run, s._signed_in_seen, s._lock_warned, s.paused = set(), set(), {}, False
    s._resolved, s._create_tried, s._needs_restart = {}, set(), set()
    s.state = types.SimpleNamespace(stretched=False, data={})
    s.watchers = {GID: types.SimpleNamespace(in_match=False, map=None)}
    s.monitor_drivers_on = lambda gid=None: drivers_on
    s.native_mode = lambda gid, modes=None: NATIVE
    s.display_for = lambda gid: types.SimpleNamespace(device="D1")
    s.selected_targets = lambda gid: [types.SimpleNamespace(is_default=False, last_signed_in=True, path=HERE, key=str(i))
                                      for i in range(accounts)]
    s.revert_display = lambda why="": s.reverted.append(why)
    s.stretch_now = lambda gid, why="": s.stretched.append(why)
    for name in ("launch", "show_launcher", "is_launching", "session_reason", "session_status", "_watch_launch",
                 "_note_session", "_check_open_game", "_works_unprepared", "_session_target", "start_check",
                 "is_stretched", "match_state", "_follow_match", "step_stretch", "stretch_levels", "toggle_stretch",
                 "closest_mode", "_check_locked", "_revert_target", "_retry_revert", "needs_recovery", "_keep_level"):
        setattr(s, name, types.MethodType(getattr(eng.Engine, name), s))
    s._stretch_like = eng.Engine._stretch_like
    return s


s = engine()
check(s.session_status(GID) is None, "nothing going on: no session line")
s.launch(GID)
t0 = s._launch_started[GID]
check(s.launches == [1] and s.session_status(GID).key == "starting", "Play: starting")
emits = s.changed.count
check(s._watch_launch(GID, RIOT, t0 + 10) == session.WAIT and s.changed.count == emits, "waiting costs no redraw")
check(s._watch_launch(GID, RIOT, t0 + 50) == session.WAIT and s.changed.count == emits + 1
      and s._watch_launch(GID, RIOT, t0 + 51) == session.WAIT and s.changed.count == emits + 1,
      "after 45 s the window is redrawn once, to say what the Riot Client wants")
s._launch_started[GID] -= 60
before = s._launch_started[GID]
check(s.session_status(GID).stuck, "...and the status says so")
s.show_launcher(GID)
check(len(s.launches) == 2 and s._launch_started[GID] == before and not any("Launching" in t for _, t in s.messages[1:]),
      "Show Riot Client asks the client again without starting the wait over")
s._launch_started[GID] = t0
s._watch_launch(GID, {"explorer.exe"}, t0 + 60)
check(s.is_launching(GID), "the Riot Client just went away: wait a moment")
check(s._watch_launch(GID, {"explorer.exe"}, t0 + 81) == session.CLOSED and not s.is_launching(GID)
      and "Riot Client closed" in s.messages[-1][1] and s.messages[-1][0] == "info",
      "closed for good: Play is back at once (it used to be stuck for ten minutes)")
check(not s._launch_stuck and not s._launch_watch, "...with nothing left over")

s = engine()
s.launch(GID)
t0 = s._launch_started[GID]
check(s._watch_launch(GID, RIOT, t0 + 601) == session.TIMEOUT and s.messages[-1][0] == "info"
      and "set up to play stretched" in s.messages[-1][1], "a long update is no alarm: whenever it starts, it stretches")
s = engine()
s.launch(GID)
s.state.stretched, s.state.data = True, {"game": GID}
s._watch_launch(GID, RIOT, s._launch_started[GID] + 601)
check(s.reverted == ["game didn't start"], "a desktop left stretched goes back when the game never came")


def broken(info, g):
    raise OSError("missing")


s = engine()
s.games[GID].launch = broken
for call in (s.launch, s.show_launcher):
    try:
        call(GID)
        check(False, "a launcher that can't start is an error the window can show")
    except eng.StretchError as exc:
        check("missing" in str(exc), "a launcher that can't start is an error the window can show")

# ---- started without Play stretched ----------------------------------------------------------------------------------
s = engine(prepared=False, ready=False, running=True)
s._note_session(GID, s.start_check(GID, launched=False))
check(s.session_reason(GID) == "not_prepared" and GID in s._not_set_up, "never set up: remembered for the card")
s.watchers[GID] = types.SimpleNamespace(poll=lambda: True, in_match=True, map="Ascent", game_resolution=None)
s._follow_match(GID)
check(not s.stretched, "...and a match doesn't switch the desktop for nothing (it did before 3.7.4)")
s = engine(prepared=False, ready=True, running=True)
check(s.start_check(GID, launched=False) is None and GID not in s._not_set_up and not s.messages,
      "set up by hand without ever pressing Play: it keeps working, and nothing false is said")
s = engine(prepared=False, ready=True, drivers_on=True, running=True)
check(s.start_check(GID, launched=False) == "not_prepared", "right files but monitor drivers on: that can't stretch")
s = engine(prepared=False, accounts=0, running=True)
check(s.start_check(GID, launched=False) == "not_prepared", "no account yet and never set up: same")

# ---- TrueStretch opened while the game runs -------------------------------------------------------------------------
s = engine(prepared=False, ready=False, running=True)
s._check_open_game(GID)
check(s.session_status(GID).key == "not_prepared" and s.changed.count == 1, "a new player with VALORANT already open "
      "reads what to do")
s._check_open_game(GID)
check(s.changed.count == 1, "...looked at once")
s = engine(prepared=True, ready=False, running=True)
s._check_open_game(GID)
check(s.session_reason(GID) is None, "a restart of TrueStretch in the middle of a set-up session changes nothing")
s = engine(prepared=False, undone=True, running=True)
s._check_open_game(GID)
check(s.session_reason(GID) == "undone", "stretching turned off: the card says that instead")
s = engine(running=True)
s._first_run.add(GID)
check(s.session_reason(GID) == "first", "a first session is named as one")
s = engine(running=True)
s._lock_warned[GID] = (1440, 1080)
check(s.session_reason(GID) == "locked", "a locked resolution stays on the card, not only in a message")
s.state.stretched, s.state.data = True, {"game": GID, "mode": STRETCH.to_list()}
check(s.session_status(GID).title == "Stretched to 1440 × 1080", "a stretched desktop wins over everything")

# ---- levels, hotkey and pause ----------------------------------------------------------------------------------------
s = engine()
levels = [(lw, lh) for lw, lh, _, _ in s.stretch_levels(GID)]
check(levels == sorted(levels, reverse=True) and (1440, 1080) in levels, "levels run from least to most stretch")
s.step_stretch(GID, +1)
check(s.conf["width"] < 1440 and "next match" in s.messages[-1][1] and not s.stretched, "more: saved for the next match")
s.step_stretch(GID, -1)
check(s.conf["width"] == 1440, "less: one level back")
s.conf["width"] = levels[-1][0]
s.step_stretch(GID, +1)
check("strongest" in s.messages[-1][1] and s.conf["width"] == levels[-1][0], "already at the strongest")
s.conf["width"] = levels[0][0]
s.step_stretch(GID, -1)
check("lightest" in s.messages[-1][1], "already at the lightest")
s.state.stretched, s.state.data = True, {"game": GID}
s.step_stretch(GID, +1)
check(len(s.stretched) == 1, "while stretched the new level is used at once")
s.toggle_stretch(GID)
check(s.paused and s.reverted == ["hotkey"], "hotkey while stretched: normal, and paused for this match")
s = engine(running=True)
s.toggle_stretch(GID)
check(s.paused and not s.stretched, "hotkey in the menus never stretches the desktop, it pauses")
s.toggle_stretch(GID)
check(not s.paused and "next match" in s.messages[-1][1], "...and again: back on")
s = engine()
s.toggle_stretch(GID)
check(s.stretched == ["hotkey"], "hotkey without the game: stretch now")

# ---- the size to use and to go back to ------------------------------------------------------------------------------
modes = [NATIVE, Mode(1920, 1080, 60), Mode(1400, 1050, 60), Mode(1280, 960, 144), Mode(1280, 720, 144), Mode(800, 600, 60)]
s = engine()
real_modes, real_native = eng.display.available_modes, eng.display.native_size
try:
    best = s.closest_mode(GID, modes)
    check(best == Mode(1400, 1050, 60), f"the closest built-in 4:3 size is the sharpest one ({best})")
    check(s.closest_mode(GID, [NATIVE, Mode(1280, 720, 144)]) is None, "only 16:9 sizes: no stretch to offer")
    s.native_mode = lambda gid, modes=None: None
    check(s.closest_mode(GID, modes) is None, "a screen that doesn't answer: nothing")
    eng.display.available_modes = lambda device=None: modes
    eng.display.native_size = lambda device=None: (1920, 1080)
    s = engine()
    s.state.data = {"previous": Mode(1920, 1080, 60).to_list()}
    check(s._revert_target(GID, "D1") == Mode(1920, 1080, 60), "back to exactly what it was before")
    s.state.data = {"previous": STRETCH.to_list()}
    check(s._revert_target(GID, "D1") == NATIVE, "never back to a stretched size")
    s.conf["normal"] = "1280x720"
    check(s._revert_target(GID, "D1") == Mode(1280, 720, 144), "the normal resolution the player picked wins")
    s.conf["normal"] = "nonsense"
    check(s._revert_target(GID, "D1") == NATIVE, "a broken setting falls back to the screen's own size")
    eng.display.native_size = lambda device=None: None
    check(s._revert_target(GID, "D1") == NATIVE, "native size unknown: the biggest one")
    eng.display.available_modes = lambda device=None: []
    s.state.data = {}
    check(s._revert_target(GID, "D1") is None, "nothing known at all: no guess")
finally:
    eng.display.available_modes, eng.display.native_size = real_modes, real_native

# ---- locked resolution, retry, recovery ------------------------------------------------------------------------------
s = engine(running=True)
s._check_locked(GID, types.SimpleNamespace(game_resolution=(1920, 1080)))
check(not s.messages, "VALORANT at the native size: fine")
for _ in range(2):
    s._check_locked(GID, types.SimpleNamespace(game_resolution=(1440, 1080)))
check(len(s.messages) == 1 and "won't stretch this session" in s.messages[0][1], "locked to the stretched size: said once")

s = engine()
s._revert_retry = ("retry", 0.0)
s._retry_revert()
check(s._revert_retry is None and not s.reverted, "nothing stretched any more: the retry is dropped")
s.state.stretched, s.state.data, s._revert_retry = True, {"game": GID}, ("retry", 0.0)
s._retry_revert()
check(s.reverted == ["retry"], "a failed switch back is tried again")
check(s.needs_recovery(), "stretched with no game running: the next start offers to switch back")
s.running[GID], s.reverted[:] = True, []
s.watchers[GID] = types.SimpleNamespace(in_match=True, map="Ascent")
s._retry_revert()
check(not s.reverted and not s.needs_recovery(), "...but never in the middle of a match")

real_current = eng.display.current_mode
try:
    s = engine(running=True)
    s.state.stretched, s.state.data = True, {"game": GID, "device": "D1"}
    s.ensure_stretch_mode = lambda gid: STRETCH
    eng.display.current_mode = lambda device=None: Mode(1280, 1080, 144)
    s._keep_level(GID, types.SimpleNamespace(in_match=True))
    check(s.stretched == ["new stretch level"], "another tile clicked during a match: followed")

    def refuse(gid, why=""):
        raise eng.StretchError(str(DisplayError("no")))
    s.stretch_now = refuse
    s._keep_level(GID, types.SimpleNamespace(in_match=True))
    check(s.paused and s.messages[-1][0] == "error", "Windows refuses: said once, not every second")
finally:
    eng.display.current_mode = real_current

print("ALL PASSED" if not fails else f"FAILED: {len(fails)}")
sys.exit(1 if fails else 0)
