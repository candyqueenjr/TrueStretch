"""Undo everything TrueStretch changed on this PC, in one go: what there is to undo, and undoing it step by step.

plan() only reads. Each step is undone and then checked by looking again; a step that fails never stops the others,
and what it would have restored stays saved so it can be tried again."""

from dataclasses import dataclass
from pathlib import Path

from . import screensizes
from .paths import log
from .system import set_startup, startup_enabled

# What stays, and why - said openly in the dialog instead of pretending it's gone.
STAYS = ("Stays as it is: the stretched size in your graphics driver's list and its full-screen scaling (harmless "
         "outside VALORANT), switches you set yourself under VALORANT › Advanced, and your backups, match history and "
         "TrueStretch settings.")
STAYS_IN_DRIVER = ("Stays as it is: the stretched size in your graphics driver's list and its full-screen scaling (harmless "
                   "outside VALORANT), and switches you set yourself under VALORANT › Advanced.")


@dataclass
class Step:
    key: str
    title: str
    detail: str
    run: callable           # run(hwnd) -> None; raises OSError / StretchError with a sentence when it fails
    left: callable          # left() -> True while there is still something to undo
    admin: bool = False     # Windows will ask for permission


@dataclass
class Result:
    step: Step
    ok: bool
    message: str = ""


def _changed_targets(engine, gid):
    """Settings files that differ from the copy made before TrueStretch first touched them. Files TrueStretch never
    changed (no original) are left alone, unlike Restore normal, which resets those to safe values."""
    out = []
    for t in engine.targets(gid):
        original = engine.backups.original(gid, t.key)
        try:
            if original and (not t.path.exists() or t.path.read_bytes() != Path(original).read_bytes()):
                out.append(t)
        except OSError:
            log.warning("Couldn't compare %s with its original", t.path)
    return out


def plan(engine, opt):
    """[Step] for everything that is in place right now, in the order it must be undone."""
    steps = []

    if engine.state.stretched:
        def desktop(_hwnd):
            engine.revert_display("undo everything")
        steps.append(Step("desktop", "Desktop resolution", "Back to your normal resolution", desktop,
                          lambda: engine.state.stretched))

    from . import gamecolor, playmode
    if engine.color_settings()[0] or engine.color_active() or gamecolor.read_saved().get("backend"):
        def color(_hwnd):
            engine.set_color(enabled=False)
            engine.color.off()
            gamecolor.restore_saved()          # a level left over from a restore that failed earlier
        steps.append(Step("color", "Game Color", "Off, and your normal colours back", color,
                          lambda: engine.color_settings()[0] or engine.color_active()
                          or bool(gamecolor.read_saved().get("backend"))))

    pm = getattr(engine, "playmode", None)
    if (pm is not None and pm.active) or playmode.read_saved():
        def power_mode(_hwnd):
            if pm is not None:
                pm.tick(False)
            playmode.restore_saved()
        steps.append(Step("power", "Play Mode", "Windows' power mode back to your own", power_mode,
                          lambda: (pm is not None and pm.active) or bool(playmode.read_saved())))

    # Optimize Max before the settings files: some of its changes are inside those files, and the originals win.
    changes = opt.changes()
    if changes:
        n = len(changes)

        def optimizer(hwnd):
            opt.undo(None, hwnd)
            if opt.last_undo_failed:
                raise OSError("Couldn't put back: " + ", ".join(opt.last_undo_failed[:4])
                              + (" and more" if len(opt.last_undo_failed) > 4 else "")
                              + ". They stay in Your changes on the Optimize page.")
        steps.append(Step("optimizer", "Optimize Max", f"{n} setting{'s' if n != 1 else ''} back to the exact value "
                          "from before", optimizer, lambda: bool(opt.changes()),
                          admin=any(e.get("admin") for e in opt._undo_data().values())))

    for gid, game in engine.games.items():
        if game.coming_soon:
            continue
        targets = _changed_targets(engine, gid)
        if targets:
            n = len(targets)

            def files(_hwnd, gid=gid, game=game):
                normal = engine.normal_mode(gid)
                size = normal.size if normal else (1920, 1080)
                failed = []
                for t in _changed_targets(engine, gid):
                    try:
                        # today's file is kept as a backup first: going back to the original is itself undoable
                        if t.path.exists():
                            engine.backups.create(gid, t.key, t.label, t.path)
                        game.restore_target(t, engine.backups, size)
                    except OSError as exc:
                        log.warning("Undo everything: %s not restored: %s", t.path, exc)
                        failed.append(engine.target_name(gid, t))
                if failed:
                    raise OSError("Couldn't put back: " + ", ".join(failed))
            steps.append(Step(f"files:{gid}", f"{game.name} settings files",
                              f"{n} file{'s' if n != 1 else ''} back to how {'they were' if n != 1 else 'it was'} "
                              "before TrueStretch (today's version is kept in Backups)", files,
                              lambda gid=gid: bool(_changed_targets(engine, gid))))

    off = [dev for _, dev in engine.monitor_devices() if dev and dev.disabled]
    if off:
        n = len(off)
        steps.append(Step("monitors", "Monitor drivers", f"{n} turned-off monitor driver{'s' if n != 1 else ''} back "
                          "on", lambda hwnd: engine.set_monitor_drivers(True, hwnd),
                          lambda: any(dev and dev.disabled for _, dev in engine.monitor_devices()), admin=True))

    if startup_enabled():
        def startup(_hwnd):
            set_startup(False)
            engine.settings.app["start_with_windows"] = False
        steps.append(Step("startup", "Start with Windows", "TrueStretch no longer starts by itself", startup,
                          startup_enabled))
    return steps


def why_not(engine):
    """Why it can't run right now, in a sentence - or None."""
    for gid, game in engine.games.items():
        if engine.running.get(gid):
            return f"Close {game.name} first — it's using these settings right now."
    return None


# Change the screen, the colours or Qt-owned objects: these run on the UI thread, the slow rest in a worker.
UI_STEPS = ("desktop", "color", "power", "startup")


def run_step(step, hwnd=None):
    try:
        step.run(hwnd)
    except Exception as exc:            # StretchError, OSError, PermissionError (prompt declined), driver errors
        log.warning("Undo everything: %s failed: %s", step.key, exc)
        from .system import plain_error
        return Result(step, False, plain_error(exc))
    try:
        if step.left():
            note = ("Restart your PC to finish." if step.key == "monitors" else "Not all of it could be put back.")
            return Result(step, False, note)
    except Exception:
        log.exception("Checking %s after undo failed", step.key)
        return Result(step, False, "Couldn't check whether it worked.")
    return Result(step, True)


def finish(engine, gid_list, keys):
    """After undoing: don't quietly set the game up or stretch again until the player presses Play stretched."""
    if any(k.startswith("files:") or k == "monitors" for k in keys):
        for gid in gid_list:
            gs = engine.gs(gid)
            gs["prepared"] = False
            gs["undone"] = True
            screensizes.forget_tests(gs)    # tested with settings that are gone now
    engine.settings.save()
