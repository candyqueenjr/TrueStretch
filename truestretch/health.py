"""PC check: every finding explained in plain words, with a fix where TrueStretch can do it."""

from dataclasses import dataclass

from . import display, displayconfig, gpuload, security
from .display import Mode
from .pcinfo import DRIVER_PAGES, disk_free_gb
from .guides import open_omen
from .system import open_uri, running_processes

GOOD, WARN, BAD, INFO = "good", "warn", "bad", "info"


@dataclass
class Health:
    key: str
    group: str
    title: str
    status: str
    detail: str
    fix_label: str = None
    fix: callable = None   # fix(window) -> None, or an undo callable when the screen changed
    background: str = None  # caption shown while fix() runs in a worker thread (admin prompts, pnputil)


def _months(days):
    return max(1, round(days / 30))


def checks(engine, gid, optimizer=None):
    game, info, gs, pc = engine.games[gid], engine.info[gid], engine.gs(gid), engine.pc
    out = []
    add = out.append

    # ---- the game ---------------------------------------------------------
    g = "VALORANT"
    if info.installed:
        version = info.extra.get("version")
        add(Health("installed", g, f"{game.name} is installed", GOOD,
                   f"Found in {info.install_dir}" + (f" · version {version}" if version else "") + "."))
    else:
        add(Health("installed", g, f"{game.name} isn't installed", BAD,
                   "TrueStretch looked in the Windows app list, the Riot Client's records and every drive. "
                   "Install VALORANT with the Riot Client — TrueStretch notices it by itself within a few seconds.",
                   "Get VALORANT", lambda w: open_uri("https://playvalorant.com/download/")))
    targets = engine.targets(gid)
    if targets:
        accounts = sum(1 for t in targets if not t.is_default)
        add(Health("configs", g, f"{accounts} account{'s' if accounts != 1 else ''} found", GOOD,
                   "VALORANT keeps one settings file per account on this PC. TrueStretch stretches the ones "
                   "switched on under Game setup, Your accounts, and backs each one up first."))
    else:
        add(Health("configs", g, "No VALORANT settings yet", INFO,
                   "VALORANT creates its settings the first time you sign in. Just press Play stretched: after that "
                   "first session TrueStretch sets them up by itself, and from the next start it's stretched."))
    if info.launcher:
        add(Health("launcher", g, "Riot Client found", GOOD,
                   "Used to start VALORANT when you press Play stretched."))
    elif info.installed:                    # without the game it's no problem of its own: installing VALORANT brings it
        add(Health("launcher", g, "Riot Client not found", WARN,
                   "Stretching still works, but you'll need to start VALORANT yourself."))
    vanguard_up = pc.vanguard_running or engine.running.get(gid)       # VALORANT can't run without it
    if pc.vanguard_installed:
        add(Health("vanguard", g, "Vanguard anti-cheat " + ("running" if vanguard_up else "isn't running"),
                   GOOD if vanguard_up else WARN,
                   "Riot's anti-cheat is ready. TrueStretch never touches the game or Vanguard — only your "
                   "display and VALORANT's own settings file." if vanguard_up else
                   "Restart your PC: VALORANT won't start until Vanguard runs, and it only starts with Windows."))
    elif info.installed:
        add(Health("vanguard", g, "Vanguard anti-cheat missing", BAD,
                   "VALORANT needs Vanguard. Start VALORANT through the Riot Client to reinstall it, then restart."))
    add(security_row(g))
    current = game.current_settings(info) if info.installed else None
    if current:
        bars = ("Windowed fullscreen + Fill — ready" if current["ready"] else
                f"{current['mode']} + {'Fill' if current['fill'] else 'Letterbox'} — Play stretched fixes this")
        add(Health("ingame", g, f"In game now: {bars}", GOOD if current["ready"] else INFO,
                   f"{current['mode']} · FPS limit {current['fps_limit']} · VSync "
                   f"{'on' if current['vsync'] else 'off'}. This is what the last signed-in account is set to."))

    # ---- stretched resolution ---------------------------------------------
    g = "Stretched resolution"
    d = engine.display_for(gid)
    device = d.device if d else None
    modes = display.available_modes(device)
    w, h = int(gs["width"]), int(gs["height"])
    where = d.title if d else "your screen"
    native = engine.native_mode(gid, modes)
    if native and w >= native.width:
        add(Health("aspect", g, f"{w} × {h} isn't narrower than your screen", BAD,
                   "Nothing gets stretched. Pick a stretch level on the Stretch tab (1440 × 1080 is classic).",
                   "Choose level", lambda win: win.show_game(gid, tab="resolution")))
    elif native and h != native.height:
        add(Health("aspect", g, f"Height {h} differs from your screen ({native.height})", WARN,
                   "The picture gets blurry. Keep the screen's height and only make it narrower.",
                   "Choose level", lambda win: win.show_game(gid, tab="resolution")))
    mode = engine.stretch_mode(gid, modes)
    if mode:
        listed = bool(display.refresh_rates(modes, w, h))
        add(Health("resolution", g, f"{w} × {h} works on {where}", GOOD,
                   f"Your graphics driver accepts it at {mode.hz} Hz" + ("." if listed else
                   " (as a custom resolution — Windows doesn't list it, which is normal with the monitor drivers off).")))
    else:
        fallback = engine.closest_mode(gid, modes)
        add(Health("resolution", g, f"{w} × {h} is added when you play", GOOD if fallback else WARN,
                   "Play stretched adds it to your graphics driver automatically"
                   + (f"; if the driver refuses, TrueStretch uses {fallback.width} × {fallback.height} instead "
                      "(closest stretch your screen has)." if fallback else
                      ". Your screen offers no lower resolution to fall back on — update the graphics driver.")))
    nv = _nvidia_scaling(d)
    if nv is not None:
        add(Health("scaling", g, f"NVIDIA scaling: {nv.scaling_name}", GOOD if nv.stretches else WARN,
                   "The driver stretches lower resolutions to fill the screen." if nv.stretches else
                   "With Aspect ratio / No scaling the driver adds black bars at the sides. TrueStretch sets "
                   "Full-screen when you press Play — or do it now.",
                   None if nv.stretches else "Set Full-screen",
                   None if nv.stretches else (lambda win: engine._ensure_gpu_fullscreen(engine.display_for(gid)))))
    else:
        mon = displayconfig.monitor_for(device) if device else None
        add(Health("scaling", g, "Stretch scaling: set when you play", GOOD if mon else INFO,
                   "TrueStretch sets your graphics driver to stretch (Full panel / Stretch) and asks Windows to "
                   "stretch the picture when a match loads."))

    devs = [dv for _, dv in engine.monitor_devices() if dv]
    on = [dv for dv in devs if not dv.disabled]
    if devs and not on:
        add(Health("monitor_driver", g, "Monitor drivers are off (needed)", GOOD,
                   "VALORANT can't read your screen's real 16:9 shape, so it doesn't squeeze the stretched picture "
                   "back. Your screens keep working; brightness keys may not work on some laptops until you turn "
                   "them back on.", "Turn back on", lambda win: engine.set_monitor_drivers(True, int(win.winId())),
                   background="Turning monitor drivers back on"))
    elif on:
        add(Health("monitor_driver", g, f"Monitor driver{'s' if len(on) > 1 else ''} still on", WARN,
                   "Nothing to do: Play stretched turns it off before VALORANT starts. Windows asks for permission "
                   "once; with the driver off the game can't squeeze the stretched picture back. On now: "
                   f"{', '.join(dv.description for dv in on)}.",
                   "Turn off (admin)", lambda win: engine.set_monitor_drivers(False, int(win.winId())),
                   background="Turning monitor drivers off"))

    # ---- other programs that rewrite game / display settings ----------------
    g = "Other programs"
    procs = running_processes()
    omen_copies = [c for t in engine.targets(gid) for c in getattr(game, "optimizer_copies", lambda t: [])(t)]
    if omen_copies or "omencommandcenterbackground.exe" in procs:
        add(Health("omen", g, "HP OMEN Gaming Hub (OMEN AI) changes VALORANT's settings", WARN,
                   "Safest: OMEN Gaming Hub › OMEN AI › turn optimization off for VALORANT. OMEN AI keeps its own "
                   "copy of VALORANT's settings and puts it back over the real file (that's how Fullscreen, an old "
                   "monitor or lower graphics came back); TrueStretch updates OMEN's copy too.", "Open OMEN Gaming Hub", lambda win: _open(open_omen, engine)))
    if "nvidia overlay.exe" in procs or "nvidia app.exe" in procs:
        add(Health("nvapp", g, "NVIDIA App is installed", INFO,
                   "If VALORANT is “Optimized” in the NVIDIA App (Graphics › VALORANT), it can reset the "
                   "display mode and resolution. Leave VALORANT on its own settings so TrueStretch's stay."))

    # ---- screens ----------------------------------------------------------
    g = "Screen quality"
    displays = display.list_displays()
    best = {}
    for dd in displays:
        dm = display.available_modes(dd.device)
        size = dd.native or (display.current_mode(dd.device) or Mode(1920, 1080, 60)).size
        r = display.refresh_rates(dm, *size)
        best[dd.device] = (r[0] if r else 0, dm)
    if d:
        mine = best.get(device, (0, None))[0]
        for other in displays:
            if other.device == device:
                continue
            hz = best.get(other.device, (0, None))[0]
            if hz >= mine + 20:
                add(Health("better_screen", g, f"{other.title} supports {hz} Hz", INFO,
                           f"That's smoother than {where} ({mine} Hz), where VALORANT plays now.",
                           "Choose screen", lambda win: win.show_game(gid, tab="screens")))

    # ---- performance ------------------------------------------------------
    g = "Performance"
    if optimizer is not None:
        add(optimizer_row(optimizer, g))
    if pc.laptop and pc.on_battery:
        add(Health("battery", g, f"Running on battery ({pc.battery_percent}%)", WARN,
                   "Plug in your charger before playing: on battery, Windows and your graphics card slow down "
                   "to save power, which costs a lot of FPS."))
    elif pc.laptop:
        add(Health("battery", g, "Charger plugged in", GOOD, "Your laptop can run at full speed."))
    heard = sound_row(engine, gid, g)
    if heard is not None:
        add(heard)
    load = engine.gpu_load
    if load is not None and load.match and load.heavy:
        add(Health("gpu_load", g, gpuload.title(load), WARN,
                   f"Most of it: {gpuload.app_line(load.apps[0])}. " + gpuload.advice(load),
                   "Show me", lambda win: win.show_game(gid, tab="screens")))
    for gpu in pc.gpus[:2]:
        age = gpu.driver_age_days
        when = gpu.driver_date.strftime("%B %Y") if gpu.driver_date else "an unknown date"
        if age is not None and age > 180:
            add(Health(f"driver_{gpu.vendor}", g, f"{gpu.name}: driver is {_months(age)} months old", WARN,
                       f"Driver {gpu.friendly_driver} is from {when}. New drivers often fix stutters and add "
                       "game fixes.", "Get latest driver",
                       lambda win, v=gpu.vendor: open_uri(DRIVER_PAGES.get(v, DRIVER_PAGES["nvidia"]))))
        else:
            add(Health(f"driver_{gpu.vendor}", g, f"{gpu.name}: driver {gpu.friendly_driver}", GOOD,
                       f"Released {when} — recent enough."))

    if pc.ram_gb:
        add(Health("ram", g, f"{round(pc.ram_gb)} GB memory",GOOD if pc.ram_gb >= 8 else WARN,
                   "Plenty for VALORANT." if pc.ram_gb >= 8 else
                   "VALORANT recommends at least 8 GB. Close other programs (browsers, Discord overlays) while "
                   "playing."))
    if info.install_dir:
        free = disk_free_gb(info.install_dir)
        if free is not None and free < 15:
            add(Health("disk", g, f"Only {free:g} GB free on drive {info.install_dir.drive}", WARN,
                       "VALORANT updates need free space. Free up at least 15 GB so patches don't fail."))
    return _same_verdict(engine, gid, out)


# My PC row -> check of the VALORANT page that answers the same question
SHARED = {"installed": "installed", "configs": "configs", "launcher": "launcher", "vanguard": "vanguard",
          "resolution": "resolution", "monitor_driver": "monitors", "scaling": "scaling",
          "battery": "battery"}


def _same_verdict(engine, gid, items):
    """The VALORANT page and My PC must never disagree: rows about the same thing take their status from
    Engine.checks(), and what Play stretched does by itself is a note, not something to fix."""
    by_key = {c.key: c for c in engine.checks(gid)}
    shown = set()
    for item in items:
        c = by_key.get(SHARED.get(item.key))
        if c is None:
            continue
        shown.add(c.key)
        if c.ok is True:
            if item.status in (WARN, BAD):      # e.g. NVIDIA scaling not set yet, but Play sets it
                item.status = INFO
        else:
            item.status = INFO if c.auto else (BAD if c.ok is False else WARN)
            if item.title and item.key in ("configs", "resolution", "scaling") and not c.auto:
                item.title, item.detail = c.problem or c.title, c.detail + "."
    for c in by_key.values():                   # never a problem on one page that the other doesn't mention
        if c.needs_player and c.key not in shown:
            items.insert(0, Health(c.key, "VALORANT", c.headline, BAD if c.ok is False else WARN, c.detail + "."))
    return items


def sound_row(engine, gid, group):
    """Two 3D sounds at once (Riot advises against it). Only a warning or a passed check, never homework."""
    windows = getattr(engine.pc, "spatial", None)
    target = engine._session_target(gid)
    if windows is None or target is None:
        return None
    from . import aim, sound
    from .riotsettings import riot_settings_path
    v = sound.verdict(windows, aim.read(riot_settings_path(target.path)).hrtf, engine.target_name(gid, target))
    if not v.problem:
        return Health("sound", group, "3D sound isn't doubled", GOOD, v.title + ".")
    return Health("sound", group, v.title, WARN, v.detail, "Show me",
                  lambda w: w.pages[f"game:{gid}"].troubleshoot("sound"))


def optimizer_row(opt, group):
    """FPS settings are counted in one place only - Optimize Max. My PC shows its result and links to it."""
    go = ("Open Optimize", lambda w: w.navigate("optimize"))
    if not opt.scanned_at:
        return Health("optimize", group, "FPS settings: not checked yet", INFO,
                      "Optimize Max looks at every Windows, driver and game setting that affects FPS and input "
                      "delay. Open it once to see your score.", *go)
    back = len(opt.went_back())
    if back:
        return Health("optimize", group, f"{back} FPS setting{'s' if back != 1 else ''} changed back", WARN,
                      "An update of Windows, a driver or a program can do that. Optimize sets "
                      f"{'them' if back != 1 else 'it'} again with one click.", *go)
    todo = sum(1 for i in opt.items if i.state == "improve")
    if todo:
        return Health("optimize", group, f"Optimize Max: {todo} setting{'s' if todo != 1 else ''} to do", INFO,
                      f"Your score is {opt.score()} of 100. These only affect FPS and input delay — stretched res "
                      "works either way.", *go)
    return Health("optimize", group, f"Optimize Max: nothing left to do ({opt.score()} of 100)", GOOD,
                  "Every FPS and input delay setting TrueStretch can change is at its best value.")


def security_row(group, readiness=None):
    """Riot's TPM + Secure Boot rule (VALORANT 13.11): read-only, with Riot's own guides as the fix."""
    try:
        r = readiness or security.check()
        status = GOOD if r.ready else (WARN if r.missing else INFO)
        guides, title, detail = r.guides, r.title(), r.detail()
    except Exception as exc:                    # never let a firmware read break the page
        return Health("security", group, "TPM / Secure Boot: couldn't check", INFO, str(exc))
    if not guides:
        return Health("security", group, title, status, detail)
    label = guides[0][0] if len(guides) == 1 else "Open Riot's guides"
    return Health("security", group, title, status, detail, label,
                  lambda w, urls=[u for _, u in guides]: [open_uri(u) for u in urls])


def verdict(items):
    """(level, sentence) used by My PC for what the checks add up to."""
    counts = summary(items)
    if counts[BAD]:
        n = counts[BAD]
        return BAD, f"{n} thing{'s' if n != 1 else ''} to fix before stretched res works"
    if counts[WARN]:
        n = counts[WARN]
        return WARN, f"{n} thing{'s' if n != 1 else ''} to look at"
    return GOOD, "Everything is ready"


def _open(opener, engine):
    try:
        opener()
    except OSError as exc:
        engine.notify("warning", str(exc))


def _nvidia_scaling(d):
    """The NVIDIA driver's own scaling for this screen, or None (not NVIDIA / NVAPI unavailable)."""
    if not d or d.vendor != "nvidia":
        return None
    try:
        from . import nvidia
        pos = display.desktop_position(d.device)
        return next((t for t in nvidia.NvApi().targets() if pos and (t.x, t.y) == pos), None)
    except OSError:
        return None


def summary(items):
    counts = {GOOD: 0, WARN: 0, BAD: 0, INFO: 0}
    for i in items:
        counts[i.status] += 1
    return counts
