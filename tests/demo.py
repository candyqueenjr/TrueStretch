"""Example data for pictures and tests: nobody's real PC, matches or accounts."""
from datetime import datetime, timedelta

from truestretch import optimizer as opt
from truestretch.optimizer_more import POWER


def matches(n=24, switch=12, gain=27):
    """`n` example matches, Optimize Max switched on after the `switch`-th."""
    maps = ["Ascent", "Duality", "Triad", "Bonsai", "Jam", "Infinity", "Pitt", "Juliett"]
    out, t0 = [], datetime(2026, 11, 10, 19, 0)
    for i in range(n):
        on = i >= switch
        out.append({"started": (t0 + timedelta(hours=9 * i)).isoformat(timespec="seconds"),
                    "map": maps[i % len(maps)], "minutes": 26 + i * 7 % 13, "rounds": 20,
                    "fps": float(204 + (gain if on else 0) + (i * 37 % 23) - 11),
                    "slow_share": 0.004 if on else 0.011, "latency": 5.2 if on else 6.1, "gpu_busy": 0.4,
                    "limit": "cpu", "hitches": 0, "stretch": "1440 × 1080", "optimized": on})
    return out


TODO = [  # id, group, title, now, target, impact, level, why
    ("game_dvr", "Windows", "Xbox Game Bar background recording", "On", "Off", "More FPS", 2,
     "Game Bar can keep recording the last minutes of gameplay in the background. That costs FPS and adds a little delay. "
     "Screenshots with Win+Alt+PrtScn keep working."),
    ("flip_model", "Windows", "Optimizations for windowed games", "Off", "On", "Lower input delay", 3,
     "TrueStretch runs VALORANT in Windowed fullscreen. This Windows 11 setting gives windowed games the same low delay as "
     "exclusive fullscreen."),
    ("power", "Windows", "Power mode", "Balanced", "Best performance", "More FPS", 3,
     "Windows runs the processor and graphics at full speed instead of saving power."),
    ("cpu_min", "Windows power", "Processor minimum state (plugged in)", "5%", "100%", "Steadier FPS", 3,
     "How slow Windows lets the processor run between frames. At 100% the CPU never clocks down while you play, which removes "
     "frame-time spikes in VALORANT (it's very CPU-heavy)."),
    ("usb_suspend", "Windows power", "USB selective suspend (plugged in)", "Enabled", "Disabled", "Consistent input", 2,
     "Lets Windows put USB ports to sleep. That can make a mouse or keyboard hitch for a moment when it wakes."),
    ("nv_latency", "Graphics card", "Low Latency Mode", "Off (game decides)", "On", "Lower input delay", 2,
     "Keeps the graphics card's queue of waiting frames to one. In VALORANT, NVIDIA Reflex (in game) takes over when it's on; "
     "this covers you when it isn't."),
    ("startup_Discord", "Startup apps", "Starts with Windows: Discord", "Starts with Windows", "Disabled",
     "Less background work", 2, "Opens every time Windows starts and keeps running in the background, using processor time and memory while you play. "
     "Disabling only stops the automatic start — you can still open it yourself, and Undo turns it back on."),
    ("startup_Spotify", "Startup apps", "Starts with Windows: Spotify", "Starts with Windows", "Disabled",
     "Less background work", 2, "Opens every time Windows starts and keeps running in the background, using processor time and memory while you play. "
     "Disabling only stops the automatic start — you can still open it yourself, and Undo turns it back on."),
    ("pointer", "Mouse", "Enhance pointer precision (mouse acceleration)", "On", "Off", "Consistent aim", 3,
     "Makes the cursor move further when you move the mouse faster. VALORANT uses raw input in matches, so this mostly keeps "
     "your menus and desktop aim consistent with your in-game aim."),
]
RIGHT = [("Windows", ["Game Mode", "Hardware-accelerated GPU scheduling", "Refresh rate of your screen", "Page file"]),
         ("Graphics card", ["Power management mode", "Vertical sync", "Preferred refresh rate",
                            "Texture filtering - Quality", "Max Frame Rate (driver cap)"]),
         ("VALORANT files", ["VSync in VALORANT", "Shadow quality", "Effects quality", "Texture quality",
                             "Post-processing quality", "View distance", "HDR output", "Dynamic resolution"]),
         ("Startup apps", ["Steam", "Epic Games Launcher"]), ("Network", ["Windows Update uploads to other PCs"])]
IN_GAME = [("Multithreaded Rendering", "On", 3), ("NVIDIA Reflex Low Latency", "On + Boost", 3), ("Bloom", "Off", 1)]


def items(fixed=False, back=()):
    """Example settings; `fixed`: all done but the ids in `back`."""
    out = []
    for iid, group, title, now, target, impact, level, why in TODO:
        ok = fixed and iid not in back
        out.append(opt.Item(iid, group, title, why, target if ok else now, target, opt.DONE if ok else opt.IMPROVE,
                            impact, level, _apply=lambda: None))
    known = {t[0] for t in TODO}
    out += [opt.Item(p[0], "Windows power", p[1], p[6], "100%", "100%", opt.DONE, p[7], p[8]) for p in POWER[:9]
            if p[0] not in known]
    for group, titles in RIGHT:
        out += [opt.Item(f"ok_{group}_{t}", group, t, "", "Right", "Right", opt.DONE, "More FPS", 2) for t in titles]
    out += [opt.Item(f"ingame_{n}", "Inside VALORANT", t, "", "Game default", want, opt.IN_GAME, "", level,
                     note="VALORANT → Settings → Video → Graphics Quality.",
                     group_note="Read from your last VALORANT session. These live in your Riot account, so only the game can change them — set each "
                                "one as shown.")
            for n, (t, want, level) in enumerate(IN_GAME)]
    return out


def undo(back=()):
    """The undo file of a player who optimized everything two days ago; the ids in `back` were in place since."""
    when = (datetime.now() - timedelta(days=2)).isoformat(timespec="seconds")
    return {t[0]: {"time": when, "title": t[2], "group": t[1], "from": t[3], "to": t[4], "impact": t[5], "held": True}
            for t in TODO}


def optimize(page, state=""):
    """Put the Optimize page into an example state (nothing on the PC changes): "" = things to do, back = three settings
    changed back, done = nothing left, first = done and no match played since, result = right after Optimize."""
    from truestretch.ui.optimize_page import summarize
    back = ("game_dvr", "cpu_min", "startup_Discord") if state == "back" else ()
    page.opt.items = items(fixed=bool(state) and state != "open", back=back)
    page.opt.scanned_at = page.opt.scanned_at or datetime.now()
    page.opt._save_undo(undo() if state in ("back", "done", "first", "result") else {})
    page.records = matches(12, 12) if state in ("first", "result") else matches() if state else []
    page.last_run, page.results = None, {}
    page.selected, page.unticked, page.show_all = set(), set(), False
    page.open = {"Windows"} if state == "open" else {"back"} if state == "back" else set()
    if state == "result":
        page.last_run = summarize([(i, True, "") for i in page.opt.items if i.id in {t[0] for t in TODO}])
        page.last_run["score"] = (71, 100)
    if state == "open":
        page.records = []
    page._scanned = True
    page._sync_selection()
    page._set_busy(False)
    page.render()


# ---- Something is wrong ----------------------------------------------------------------------------------------------

class FakeEngine:
    """What repair.py asks an engine, without a screen, driver or game behind it. Change the fields, then ask."""

    def __init__(self, **changes):
        from types import SimpleNamespace as NS
        from truestretch.display import Mode
        self.values = {"width": 1440, "height": 1080, "auto_match": True, "auto_scaling": True, "prepared": True}
        self.native = Mode(1920, 1080, 144)
        self.games = {"valorant": NS(name="VALORANT")}
        self.info = {"valorant": NS(installed=True)}
        self.running = {"valorant": False}
        self.state_, self.stretched, self.paused, self.drivers = "menu", False, False, False
        self.status, self.accepts, self.unprepared, self.restart = None, True, False, False
        self.letterboxed = 0            # settings files that still have the bars switched on
        self.prepare_error = self.stretch_error = None
        self.leftover = False
        self.reverts = True
        self.changed = NS(emit=lambda: None)
        self.calls = []
        for key, value in changes.items():
            assert hasattr(self, key), key
            setattr(self, key, value)

    def gs(self, _gid):
        return self.values

    def save(self):
        self.calls.append("save")

    def native_mode(self, _gid):
        return self.native

    def display_for(self, _gid):
        from types import SimpleNamespace as NS
        return NS(device="\\\\.\\DISPLAY1")

    def session_status(self, _gid):
        return self.status

    def repair_scaling(self, _gid):
        self.calls.append("scaling")
        return self.accepts

    def monitor_drivers_on(self, _gid=None):
        return self.drivers

    def selected_targets(self, _gid):
        from types import SimpleNamespace as NS
        return [NS(path=NS(exists=lambda: True), stretched=i >= self.letterboxed) for i in range(3)]

    def prepare(self, _gid):
        self.calls.append("prepare")
        if self.prepare_error:
            raise self.prepare_error

    def match_state(self, _gid):
        return self.state_ if self.running["valorant"] else "not running"

    def is_stretched(self, _gid=None):
        return self.stretched

    def stretch_now(self, _gid, _why=""):
        self.calls.append("stretch")
        if self.stretch_error:
            raise self.stretch_error
        self.stretched = True

    def toggle_stretch(self, _gid):
        self.calls.append("toggle")
        self.stretched, self.paused = not self.stretched, self.stretched

    def stretch_levels(self, gid):
        from truestretch.games.valorant import Valorant
        w, h = self.native.size
        return [(p.width, p.height, w / p.width, p.note) for p in Valorant().presets_for(w, h)]

    def size_needs_restart(self, _gid):
        return self.restart

    def _works_unprepared(self, _gid):
        return self.unprepared

    def revert_display(self, _why=""):
        self.calls.append("revert")
        self.stretched = self.stretched and not self.reverts
        return self.reverts

    def fix_leftover_stretch(self, _gid, _when=""):
        self.calls.append("leftover")
        return self.leftover


def wrong(win, state):
    """The "Something is wrong" window with an example answer: nothing on the PC is asked, switched or repaired."""
    from truestretch import display, hotkeys, repair, sound
    from truestretch.display import Mode
    from truestretch.ui.wrong_dialog import WrongDialog
    d = WrongDialog(win, "valorant")
    small = state.startswith("small")           # the smallest the window gets
    d.shot_size = (720, 480) if small else (980, 516) if state == "low" else (980, 596)
    d.resize(*d.shot_size)
    state = "" if state == "low" else state.removeprefix("small").removeprefix("-")
    if not state:
        return d
    key = {"still": "bars", "drivers": "bars", "taken": "keys", "sound-fine": "sound"}.get(state, state)
    d.btn_back.show()
    d.btn_report.show()
    d.key = key
    if key == "keys":
        clash = state == "taken"
        shown = hotkeys.State("ctrl+alt" if clash else "auto", "ctrl+alt", ("toggle",) if clash else (), (),
                              {"ctrl+alt": ("toggle",) if clash else (), "ctrl+alt+shift": ("more",) if clash else (), "ctrl+shift": ()})
        real, win.look_at_keys, change = win.look_at_keys, lambda: shown, win.change_hotkeys
        win.change_hotkeys = lambda _choice: None
        d._show_keys()
        win.look_at_keys, win.change_hotkeys = real, change
        if not clash:
            d._pressed("toggle")
    elif key == "sound":
        real, sound.verdict = sound.verdict, lambda w, _h, _a="": real(w, True, "Main account")
        d._show_sound("" if state == "sound-fine" else "Windows Sonic")
        sound.verdict = real
    elif key == "code":
        d._show_code()
        d.code_field.setText("VAN 9003")
    else:
        e = FakeEngine(drivers=state == "drivers", letterboxed=3 if state == "bars" else 0, leftover=True)
        if key == "letterbox":
            e.running["valorant"], e.state_, e.stretched = True, "in match", True
        if key == "slim":
            e.values["auto_match"] = False
        if key == "blurry":
            e.values.update(width=1280, height=960)
        real = display.current_mode, display.native_size
        display.current_mode, display.native_size = lambda _d=None: Mode(1920, 1080, 144), lambda _d=None: (1920, 1080)
        d._show(repair.bars(e, "valorant", state == "still") if key == "bars" else getattr(repair, key)(e, "valorant"))
        display.current_mode, display.native_size = real
    d.picture.move_.setDuration(1)
    return d
