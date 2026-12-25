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
     "Game Bar can keep recording the last minutes of gameplay in the background."),
    ("flip_model", "Windows", "Optimizations for windowed games", "Off", "On", "Lower input delay", 3,
     "TrueStretch runs VALORANT in Windowed fullscreen. This gives it the short path to the screen."),
    ("power", "Windows", "Power mode", "Balanced", "Best performance", "More FPS", 3,
     "Windows runs the processor and graphics card at full speed instead of saving power."),
    ("cpu_min", "Windows power", "Processor minimum state (plugged in)", "5%", "100%", "Steadier FPS", 3,
     "At 100% the processor never clocks down between frames."),
    ("usb_suspend", "Windows power", "USB selective suspend (plugged in)", "Enabled", "Disabled", "Consistent input", 2,
     "Lets Windows put USB ports to sleep. That can make a mouse hitch for a moment when it wakes."),
    ("nv_latency", "Graphics card", "Low Latency Mode", "Off (game decides)", "On", "Lower input delay", 2,
     "Keeps the graphics card's queue of waiting frames to one."),
    ("startup_Discord", "Startup apps", "Starts with Windows: Discord", "Starts with Windows", "Disabled",
     "Less background work", 2, "Opens every time Windows starts and keeps running in the background."),
    ("startup_Spotify", "Startup apps", "Starts with Windows: Spotify", "Starts with Windows", "Disabled",
     "Less background work", 2, "Opens every time Windows starts and keeps running in the background."),
    ("pointer", "Mouse", "Enhance pointer precision (mouse acceleration)", "On", "Off", "Consistent aim", 3,
     "Windows moves the pointer further when you move the mouse faster."),
]
RIGHT = [("Windows", ["Game Mode", "Hardware-accelerated GPU scheduling", "Refresh rate of your screen", "Page file"]),
         ("Graphics card", ["Power management mode", "Vertical sync", "Threaded optimization", "Shader cache",
                            "Texture filtering quality", "Max Frame Rate (driver cap)"]),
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
                     group_note="These live in your Riot account, so only the game can change them. Set each one as shown.")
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
