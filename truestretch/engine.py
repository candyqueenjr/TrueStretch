"""The brain: applies / reverts stretched res for a game and watches the game process."""

import time
from dataclasses import dataclass
from datetime import datetime

from PySide6.QtCore import QObject, QTimer, Signal

from . import display, displayconfig, gamecolor, gpuload, hotkeys, monitors, pcinfo, playmode, screensizes, session, setups
from .backups import BackupManager
from .display import DisplayError, Mode
from .games import GAMES
from .paths import BACKUP_DIR, log
from .settings import SessionState
from .system import count, running_processes

POLL_MS = 500
SLEEP_GAP_S = 30           # a poll gap this long means the PC slept (the timer fires every POLL_MS when awake)
INSTALL_CHECK_S = 15          # how often a missing game is looked for again (cheap check, see Game.quick_installed)
INSTALL_CHECK_MAX_S = 120     # ... at most this rarely when the check keeps being slow
INSTALL_SLOW_S = 0.5          # a check slower than this backs off
VENDOR_NAMES = {"nvidia": "NVIDIA", "amd": "AMD", "intel": "Intel"}


class StretchError(Exception):
    pass


class MonitorDriversOn(StretchError):
    """The monitor drivers must be disabled before launch; the UI offers to do it (admin prompt)."""


@dataclass
class Check:
    key: str
    title: str
    ok: object          # True, False (blocking), or None (warning / needs the user)
    detail: str
    problem: str = ""   # how the line reads when the check fails ("VALORANT not found", not "VALORANT installed")
    auto: bool = False  # not done yet, but Play stretched does it by itself: nothing for the player to fix

    @property
    def needs_player(self):
        return self.ok is not True and not self.auto

    @property
    def headline(self):
        """The title to show: the problem wording when the check didn't pass, so a failing line never reads like
        a success next to a warning icon."""
        return self.problem if self.ok is not True and self.problem else self.title


@dataclass
class ScreenChoice:
    """One screen on the Stretch tab: what it is, and the size VALORANT gets on it."""
    device: str             # what choose_screen takes; "" when it isn't connected
    title: str
    native: tuple
    size: tuple
    chosen: bool
    connected: bool = True

    @property
    def factor(self):
        w, h = self.size
        return (self.native[0] / self.native[1]) / (w / h) if w and h else 1.0


@dataclass
class SetupChoice:
    """One saved setup as the pages show it, on the screen VALORANT is played on."""
    name: str
    native: tuple
    size: tuple
    color: str              # Game Color's strength, "" when it is off
    play_mode: object       # True / False, None on a desktop PC
    chosen: bool

    @property
    def factor(self):
        return max(1.0, (self.native[0] / self.native[1]) / (self.size[0] / self.size[1]))


@dataclass
class ApplyResult:
    display_changed: bool
    previous: Mode
    mode: Mode


class Engine(QObject):
    changed = Signal()                  # anything the UI shows may have changed
    message = Signal(str, str)          # level (info|success|warning|error), text
    game_state = Signal(str, bool)      # game id, running
    history_changed = Signal()          # a finished match was added to the match history
    ping_changed = Signal()             # new ping measurements were added to the ping history
    _match_load = Signal(object)        # gpuload.Load of a finished match, from the measuring thread
    _from_worker = Signal(str, str)     # (level, text) from a background thread -> notify() on the UI thread

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.games = {g.id: g for g in GAMES}
        self.backups = BackupManager(BACKUP_DIR, keep=settings.app["keep_backups"])
        self.state = SessionState()
        self.info = {}
        self.running = {}
        self.history = []
        self._ending_until = 0.0            # Windows shutting down: colour/power stay put back until then
        self._match_load.connect(self._keep_match_load)
        self._from_worker.connect(self.notify)   # queued: the activity list is only ever changed on the UI thread
        self._launch_started = {}
        self._launch_watch = {}             # gid -> session.LaunchWatch while waiting for the game
        self._launch_stuck = set()          # waiting so long that the Riot Client must be asking for something
        self._session_note = {}             # gid -> why the running session doesn't stretch (start_check)
        self._start_checked = set()         # running games whose start was looked at
        self.watchers = {g.id: g.match_watcher() for g in GAMES if hasattr(g, "match_watcher")}
        self.paused = False                 # hotkey can pause auto-stretch for the rest of a match
        self._resolved = {}                 # gid -> ((w, h, device), Mode really used)
        self._create_tried = set()          # sizes we already asked the driver to add this session
        self._needs_restart = set()         # sizes the driver saved that Windows lists only after a restart
        self._gpu_scaling_done = set()      # displays whose driver scaling was checked this session
        self._first_run = set()             # games started before they had any settings file
        self._not_set_up = set()            # games started (Riot Client, shortcut) with files that aren't ready
        self._signed_in_seen = set()        # first sessions where the new account's folder has turned up
        self._sign_in_check = 0.0           # last look for that folder (every few seconds, not every poll)
        self._lock_warned = {}              # gid -> resolution we already warned about
        self._revert_retry = None           # (reason, monotonic time) when switching back failed and must be retried
        self._revert_error_shown = False
        self._poll_errors = set()           # errors in poll() already reported (each shown once, never a flood)
        self._install_check = time.monotonic()   # last time a missing game was looked for again
        self.color = gamecolor.GameColor()  # Game Color: vivid colours only while the game is in front
        self._color_device = (0.0, None)    # (monotonic time, device) - the game's screen, looked up every 5 s
        try:
            if self.color.recover():
                log.info("Game Color left on by a crash was put back")
        except Exception:
            log.exception("Game Color recovery failed")
        self.playmode = playmode.PlayMode()     # full power only while the game runs (playmode.py)
        self.battery = playmode.BatteryWatch()
        self.power = playmode.power()       # the power source, read again every couple of seconds
        self._power_tick = 0.0
        self.gpu_load = None                # gpuload.Load: what other programs took from the graphics card
        self._gpu_recorder = None           # gpuload.Recorder while a match runs
        self._migrate_settings()
        for gid, game in self.games.items():
            game.folder_hint = self.gs(gid).get("game_folder") or None
        self.timer = QTimer(self)
        self.timer.setInterval(POLL_MS)
        self.timer.timeout.connect(self.poll)
        self.timer.start()
        self.refresh(quiet=True)

    def _migrate_settings(self):
        """One-time upgrade of setups saved before the 2026 method (4:3 / 5:4, exclusive Fullscreen, locked files)."""
        for gid, game in self.games.items():
            gs = self.gs(gid)
            if gs.get("_method_2026b"):
                continue
            w, h = int(gs.get("width", 0)), int(gs.get("height", 0))
            d = self.display_for(gid)
            native_w, native_h = d.native if d and d.native else (1920, 1080)
            if hasattr(game, "presets_for") and (not h or h != native_h or w >= native_w):
                best = game.presets_for(native_w, native_h)[1]   # keep the screen's own height: sharp, not blurry
                gs["width"], gs["height"] = best.width, best.height
            if "windowed_fullscreen" in getattr(game, "window_modes", {}):
                gs["window_mode"] = "windowed_fullscreen"
            gs["lock_config"] = False
            gs.setdefault("auto_match", True)
            gs["_method_2026b"] = True
        self.settings.save()

    # ---- general ----------------------------------------------------------

    def refresh(self, quiet=False):
        self.apply_scan(self.scan_pc(), quiet)

    def scan_pc(self):
        """Look at the PC, the games and what runs. Only reads and touches nothing of the engine, so a worker thread
        can do it (the welcome tour does); apply_scan() takes the result over on the UI thread."""
        try:
            pc = pcinfo.scan()
        except Exception:
            log.exception("PC scan failed")
            pc = pcinfo.PcInfo()
        info = {}
        for gid, game in self.games.items():
            try:
                info[gid] = game.detect()
            except Exception:  # detection must never take the app down
                log.exception("Detection failed for %s", gid)
                from .games.base import InstallInfo
                info[gid] = InstallInfo()
        return pc, info

    def apply_scan(self, found, quiet=False):
        self._resolved = {}
        self.pc, info = found
        self.info.update(info)
        procs = running_processes()             # asked now, not in scan_pc: a slow scan must not bring back old news
        for gid, game in self.games.items():
            self.running[gid] = game.is_running(procs)
            self.follow_screen(gid)
            self.follow_size(gid, say=not quiet)
        if not quiet:
            self.notify("info", self.scan_text())
        self.changed.emit()

    def scan_text(self):
        """What "Check again" found, in one line."""
        gid, screens = next(iter(self.games)), len(display.list_displays())
        name, info = self.games[gid].name, self.info[gid]
        accounts = sum(1 for t in self.targets(gid) if not getattr(t, "is_default", False)) if info.installed else 0
        found = f"{name} found, {count(accounts, 'account')}" if info.installed else (
            f"{name} is still downloading" if info.extra.get("downloading") else f"{name} isn't on this PC")
        return f"Checked: {found}, {count(screens, 'screen')}."

    def notify(self, level, text, routine=False):
        """routine=True: something that happens every round (stretched / back to native). It is logged and shown in
        the window if the player is looking at it, but never as a Windows notification over the game."""
        getattr(log, {"success": "info"}.get(level, level), log.info)(text)
        self.history.append((datetime.now(), level, text))
        del self.history[:-300]
        self.message.emit("routine" if routine else level, text)

    def gs(self, gid):
        return self.settings.game(gid)

    def save(self):
        self.settings.save()
        self.changed.emit()

    # ---- display ----------------------------------------------------------

    def display_for(self, gid):
        return self._chosen_screen(gid) or display.find_display(None)

    def _chosen_screen(self, gid):
        """The second screen the player picked, found by the monitor itself; None = main screen, or not connected."""
        gs = self.gs(gid)
        device = gs.get("display", "primary")
        return None if device == "primary" else display.locate(device, gs.get("display_monitor", ""))

    def choose_screen(self, gid, device):
        """The player picks a screen ("primary" or a DISPLAYn name): remember which monitor that is."""
        gs = self.gs(gid)
        d = None if device == "primary" else display.locate(device)
        if device != "primary" and d is None:
            return                                      # the "not connected" line: the choice stays as it is
        gs["display"], gs["display_monitor"] = device, d.monitor if d else ""
        self.follow_size(gid, say=False)                # the player sees it happen: no message
        self.save()

    def follow_screen(self, gid):
        """Keep the stored name and path of the chosen screen up to date (Windows renumbered it, it moved to another
        connector, or it was chosen before the path was remembered)."""
        d, gs = self._chosen_screen(gid), self.gs(gid)
        if d is None:
            return
        if gs.get("display") != d.device:
            log.info("The chosen screen is %s now (was %s)", d.device, gs.get("display"))
        path = getattr(d, "monitor", "")
        if not path or (path.startswith("#?#") and gs.get("display_monitor")):
            path = gs.get("display_monitor", "")        # never trade the full path for the connector number alone
        if (gs.get("display"), gs.get("display_monitor", "")) != (d.device, path):
            gs["display"], gs["display_monitor"] = d.device, path
            self.settings.save()

    def chosen_screen_missing(self, gid):
        """True when the player picked a second screen that isn't connected now (a laptop away from its desk):
        everything then falls back to the main screen."""
        gs = self.gs(gid)
        device = gs.get("display", "primary")
        return device != "primary" and display.locate(device, gs.get("display_monitor", "")) is None

    # ---- a size of its own for every monitor (screensizes.py) ---------------------------------------------------

    def _screen_facts(self, gid, d):
        """(the screen's own size, its stretch sizes), or (None, []) when Windows doesn't list any size."""
        size = d.native or next(iter(display.sizes(display.available_modes(d.device))), None)
        return (tuple(size), self.games[gid].presets_for(*size)) if size else (None, [])

    def follow_size(self, gid, say=True):
        """VALORANT is on another monitor than last time (docked, unplugged, or the player picked it): use the size that
        belongs to that monitor. Never while the desktop is stretched; it is looked at again when it's back."""
        if self.state.stretched or not hasattr(self.games[gid], "presets_for"):
            return False
        d = self.display_for(gid)
        if d is None:
            return False
        native, presets = self._screen_facts(gid, d)
        done = screensizes.follow(self.gs(gid), d, native, presets)
        if done:
            self.settings.save()
        if done != "moved":
            return False
        self._resolved.pop(gid, None)
        gs = self.gs(gid)
        log.info("Stretch size for this monitor: %s x %s", gs["width"], gs["height"])
        if say:
            self.notify("info", f"VALORANT is on {d.title} now, with that screen's own size: {gs['width']} × "
                                f"{gs['height']}.", routine=True)
        return True

    def screens_changed(self):
        """Windows added, removed or swapped a screen."""
        for gid in self.games:
            self.follow_screen(gid)
            self.follow_size(gid)
        self.changed.emit()

    def screen_choices(self, gid):
        """[ScreenChoice] for every connected screen, the main one first, and the player's own choice when it isn't
        connected."""
        gs, used, out = self.gs(gid), self.display_for(gid), []
        for d in display.list_displays():
            native, presets = self._screen_facts(gid, d)
            if native:
                out.append(ScreenChoice("primary" if d.primary else d.device, d.title, native,
                                        screensizes.size_for(gs, d, native, presets),
                                        bool(used and used.device == d.device)))
        if self.chosen_screen_missing(gid):
            entry = next((e for e in gs["screen_sizes"] if e.get("monitor") == gs.get("display_monitor")), {})
            out.append(ScreenChoice("", entry.get("name") or "Your other screen", tuple(entry.get("native") or (16, 9)),
                                    (0, 0), False, connected=False))
        return out

    def use_folder(self, gid, folder):
        """The player showed where the game is. True when it's really there; then it's used from now on."""
        game = self.games[gid]
        found = game.game_folder_in(folder)
        if found is None:
            return False
        self.gs(gid)["game_folder"] = game.folder_hint = str(found)
        self.settings.save()
        self.refresh(quiet=True)
        if self.info[gid].installed:
            self.notify("success", f"{game.name} found in {self.info[gid].install_dir}. Press Play stretched.")
        return bool(self.info[gid].installed)

    def modes_for(self, gid):
        d = self.display_for(gid)
        return display.available_modes(d.device if d else None)

    def stretch_mode(self, gid, modes=None):
        """The mode the desktop switches to in a match, or None if the driver won't accept that size."""
        gs = self.gs(gid)
        d = self.display_for(gid)
        device = d.device if d else None
        modes = modes if modes is not None else display.available_modes(device)
        w, h = int(gs["width"]), int(gs["height"])
        rates = display.refresh_rates(modes, w, h)
        wanted = gs.get("refresh", "max")
        if rates:
            return Mode(w, h, wanted if isinstance(wanted, int) and wanted in rates else rates[0])
        # Not listed: with the monitor drivers disabled the driver still accepts custom sizes. Try the screen's
        # own refresh rates from fastest down.
        native = self.native_mode(gid, modes)
        for hz in display.refresh_rates(modes, *native.size) if native else []:
            if display.mode_accepted(Mode(w, h, hz), device):
                return Mode(w, h, hz)
        return None

    def native_mode(self, gid, modes=None):
        """The screen's own resolution at its fastest refresh rate (what menus run at)."""
        d = self.display_for(gid)
        modes = modes if modes is not None else display.available_modes(d.device if d else None)
        if not modes:
            return None
        size = d.native if d and d.native and display.refresh_rates(modes, *d.native) else display.sizes(modes)[0]
        return Mode(*size, display.refresh_rates(modes, *size)[0])

    def normal_mode(self, gid, modes=None):
        """The mode to go back to when stretching ends."""
        gs = self.gs(gid)
        d = self.display_for(gid)
        modes = modes if modes is not None else display.available_modes(d.device if d else None)
        if not modes:
            return None
        choice = gs.get("normal", "previous")
        if choice != "previous":
            try:
                w, h = (int(v) for v in choice.lower().split("x"))
                rates = display.refresh_rates(modes, w, h)
                if rates:
                    return Mode(w, h, rates[0])
            except ValueError:
                pass
        if self.state.stretched:
            prev = Mode.from_list(self.state.data.get("previous"))
            if prev and prev in modes:
                return prev
        current = display.current_mode(d.device if d else None)
        stretched_size = (int(gs["width"]), int(gs["height"]))
        if current and current.size != stretched_size:
            return current
        biggest = display.sizes(modes)[0]
        return Mode(*biggest, display.refresh_rates(modes, *biggest)[0])

    # ---- status -----------------------------------------------------------

    def targets(self, gid):
        try:
            return self.games[gid].targets(self.info[gid])
        except Exception:
            log.exception("Listing config files failed")
            return []

    def selected_targets(self, gid):
        excluded = set(self.gs(gid).get("excluded", []))
        return [t for t in self.targets(gid) if t.key not in excluded]

    def target_name(self, gid, target):
        return self.gs(gid).get("nicknames", {}).get(target.key) or self.usual_name(gid, target)

    def usual_name(self, gid, target):
        """What an account is called until the player names it: "Account 2 · EU". VALORANT's files only know a code, so
        every account gets a number the first time it is seen (the one played last first) and keeps it."""
        if target.is_default:
            return target.label
        numbers = self.gs(gid).setdefault("account_numbers", {})
        if target.key not in numbers:
            for t in [*self.targets(gid), target]:
                if not t.is_default and t.key not in numbers:
                    numbers[t.key] = max(numbers.values(), default=0) + 1
            self.settings.save()
        region = target.label.partition("·")[2].strip()
        return f"Account {numbers[target.key]}" + (f" · {region}" if region else "")

    def account_name(self, gid, key, label):
        """The same for a backup, whose account may be gone from the PC (then: what it was called in the backup)."""
        gs = self.gs(gid) if gid in self.games else {}
        name = gs.get("nicknames", {}).get(key)
        target = None if name else next((t for t in self.targets(gid) if t.key == key), None) if gs else None
        return name or (self.usual_name(gid, target) if target is not None else label)

    def set_account_used(self, gid, key, on):
        """Stretch this account, or leave it normal."""
        excluded = set(self.gs(gid).get("excluded", []))
        (excluded.discard if on else excluded.add)(key)
        self.gs(gid)["excluded"] = sorted(excluded)
        self.save()

    def set_account_mine(self, gid, key, mine):
        """Someone else's account on this PC is meant to aim differently: it isn't compared any more."""
        others = set(self.gs(gid).get("not_mine", []))
        (others.discard if mine else others.add)(key)
        self.gs(gid)["not_mine"] = sorted(others)
        self.save()

    # ---- setups (setups.py) -----------------------------------------------

    def _setup_facts(self, gid):
        """(the screen's own size, its stretch sizes, Play Mode or None on a desktop PC)."""
        d = self.display_for(gid)
        native, presets = self._screen_facts(gid, d) if d else (None, [])
        return native, presets, bool(self.settings.app.get("play_mode", True)) if self.power.laptop else None

    def setup_choices(self, gid):
        """[SetupChoice] in the order they were saved."""
        native, presets, power = self._setup_facts(gid)
        gs, out = self.gs(gid), []
        for e in setups.entries(gs) if native else []:
            size = setups.size_on(e, native, presets)
            out.append(SetupChoice(e["name"], native, size, e["level"] if e.get("color") else "",
                                   e.get("play_mode") if power is not None else None,
                                   setups.in_use(e, gs, native, presets, power)))
        return out

    def setup_now(self, gid, name=""):
        """What would be saved now, as a SetupChoice; None while no screen can be asked."""
        native, _presets, power = self._setup_facts(gid)
        if not native:
            return None
        e = setups.now(self.gs(gid), native, power)
        return SetupChoice(name, native, tuple(e["size"]), e["level"] if e["color"] else "", power, True)

    def save_setup(self, gid, name):
        """Keep what is set now under this name (replaces a setup of that name). False: no name, or six are there."""
        native, _presets, power = self._setup_facts(gid)
        if not native or setups.save(self.gs(gid), name, setups.now(self.gs(gid), native, power)) is None:
            return False
        self.save()
        return True

    def rename_setup(self, gid, name, new):
        done = setups.rename(self.gs(gid), name, new)
        if done:
            self.save()
        return done

    def delete_setup(self, gid, name):
        if setups.delete(self.gs(gid), name):
            self.save()

    def use_setup(self, gid, name):
        """Size, colours and laptop power of this setup, all at once; in a match the picture follows right away."""
        gs, entry = self.gs(gid), setups.find(self.gs(gid), name)
        native, presets, power = self._setup_facts(gid)
        if entry is None or not native:
            return False
        size = setups.size_on(entry, native, presets)
        resize = size != (int(gs["width"]), int(gs["height"]))
        gs["width"], gs["height"] = size
        gs["refresh"] = entry.get("refresh", "max") if tuple(entry["native"]) == tuple(native) else "max"
        if power is not None and entry.get("play_mode") is not None and bool(entry["play_mode"]) != power:
            self.set_play_mode(entry["play_mode"])
        self.set_color(enabled=entry.get("color"), level=entry.get("level", "medium"), gid=gid)     # saves and refreshes
        if resize and self.is_stretched(gid):
            try:
                self.stretch_now(gid, entry["name"])
            except StretchError as exc:
                self.notify("error", str(exc))
        else:
            self.notify("info", f"{entry['name']} is set: {size[0]} × {size[1]}.", routine=True)
        return True

    def rename_account(self, gid, key, name, default=""):
        """The player's own name for an account, used everywhere. Empty or the default label = no name of its own."""
        name, names = " ".join(str(name or "").split())[:40], self.gs(gid).setdefault("nicknames", {})
        if name and name != default:
            names[key] = name
        else:
            names.pop(key, None)
        self.save()

    def checks(self, gid):
        game, info, gs = self.games[gid], self.info[gid], self.gs(gid)
        targets = self.targets(gid)
        selected = self.selected_targets(gid)
        mode = self.stretch_mode(gid)
        size = f"{gs['width']} × {gs['height']}"
        return [
            Check("installed", f"{game.name} installed", info.installed,
                  str(info.install_dir) if info.installed else f"{game.name} wasn't found on this PC.",
                  problem=f"{game.name} not found"),
            Check("configs", "Game settings files found", (bool(targets) and bool(selected)) or (None if not targets
                                                                                         else False),
                  f"{len(selected)} of {len(targets)} selected" if targets
                  else f"Set up automatically after your first {game.name} session",
                  problem="No account is switched on" if targets else "Settings files come with your first session",
                  auto=not targets),
            Check("launcher", "Riot Client found", True if info.launcher else None,
                  str(info.launcher) if info.launcher else "Needed only for the Play button.",
                  problem="Riot Client not found",
                  auto=not info.installed),          # it comes with the game: not a second thing to do
            Check("resolution", f"{size} works on your display", True if mode or self.closest_mode(gid) else False,
                  f"Ready at {mode.hz} Hz" if mode else
                  ("Saved in your graphics driver — exact after your next PC restart" if self.size_needs_restart(gid)
                   else "Added to your graphics driver automatically when you play" if self.closest_mode(gid) else
                   "Your screen doesn't offer any narrower resolution — update the graphics driver (My PC)"),
                  problem=f"{size} isn't available on your display"),
            Check("monitors", "Monitor drivers off", None if self.monitor_drivers_on(gid) else True,
                  "Play stretched turns them off (admin prompt)" if self.monitor_drivers_on(gid)
                  else "VALORANT can't read the 16:9 shape", problem="Monitor drivers still on", auto=True),
            self._scaling_check(gid),
        ] + self._test_check(gid) + ([] if self.running.get(gid) else self._vanguard_check(info)) + self._security_check(info)
        # (The game runs: Vanguard does too, whatever the last look at the PC said.)
        # (Being on battery is not "something to fix before you play": the laptop section says it, and a warning
        # here never went away on a laptop that's often unplugged.)

    def _test_check(self, gid):
        """Only after a Test stretch that showed black bars on this screen at this size: say it before the match does."""
        if self.test_result(gid) != "bars":
            return []
        return [Check("test", "Stretch tested", None, "Press Test stretch to look once more: TrueStretch has set the "
                      "scaling again. Restart your PC once if the bars stay",
                      problem="Your last test showed black bars")]

    def test_result(self, gid):
        """What the player saw in the last Test stretch: "fills", "bars", or "" when this screen wasn't tested at the
        size chosen now."""
        gs, d = self.gs(gid), self.display_for(gid)
        test = gs.get("stretch_test") or {}
        if not d or not isinstance(test, dict) or test.get("size") != [int(gs["width"]), int(gs["height"])]:
            return ""
        tested = display.locate(test.get("display"), test.get("monitor", ""))   # the monitor itself, not DISPLAYn
        return test.get("answer", "") if tested is not None and tested.device == d.device else ""

    def remember_test(self, gid, answer):
        """Keep the answer of a Test stretch ("fills" / "bars") for this screen and size."""
        gs, d = self.gs(gid), self.display_for(gid)
        if d and answer in ("fills", "bars"):
            gs["stretch_test"] = {"answer": answer, "size": [int(gs["width"]), int(gs["height"])],
                                  "display": d.device, "monitor": getattr(d, "monitor", "")}
            self.save()

    def _security_check(self, info):
        """Riot's TPM 2.0 + Secure Boot rule, the same check My PC shows: on Windows 11 VALORANT won't even start
        without them, so the Play screen must not say "nothing to fix" while one is off."""
        try:                                      # also before VALORANT is installed: it will block the game then
            from . import security
            r = security.check()
        except Exception:
            log.exception("TPM / Secure Boot check failed")
            return []
        if not r.missing:
            return []
        return [Check("security", "TPM 2.0 and Secure Boot on", False if r.windows11 else None, r.detail(),
                      problem=r.title())]

    def _vanguard_check(self, info):
        pc = self.pc
        if not pc or not info.installed:
            return []
        if not pc.vanguard_installed:
            return [Check("vanguard", "Vanguard ready", False, "Start VALORANT from the Riot Client to reinstall it, "
                          "then restart your PC", problem="Vanguard anti-cheat missing")]
        return [Check("vanguard", "Vanguard ready", True if pc.vanguard_running else None,
                      "Running" if pc.vanguard_running else "Restart your PC, then VALORANT can start",
                      problem="Vanguard isn't running")]

    def _scaling_check(self, gid):
        gs = self.gs(gid)
        mon = self.monitor(gid)
        title = "Picture stretched to full screen"
        problem = "Stretch scaling isn't automatic"
        if mon and mon.stretches:
            return Check("scaling", title, True, f"{mon.name}: scaling is set to stretch", problem=problem)
        if gs.get("auto_scaling", True):
            return Check("scaling", title, True, "TrueStretch turns stretch scaling on when you play", problem=problem)
        return Check("scaling", title, None, "Automatic scaling is off (Advanced tab) — set Full-screen scaling in your "
                                             "graphics driver, or turn it back on", problem=problem)

    def is_stretched(self, gid=None):
        return self.state.stretched and (gid is None or self.state.data.get("game") == gid)

    # ---- actions ----------------------------------------------------------

    def prepare(self, gid):
        """Everything that must be true BEFORE VALORANT starts (2026 method):
        monitor drivers disabled, the stretched size accepted by the driver, GPU scaling Full-screen,
        and the game on Windowed Fullscreen + Fill at the native resolution. The desktop stays native -
        the match watcher stretches it once a match has loaded."""
        game, gs = self.games[gid], self.gs(gid)
        if self.running.get(gid):
            raise StretchError(f"Close {game.name} first — it reads these settings only when it starts.")
        targets = self.selected_targets(gid)
        first_run = not self.targets(gid)
        if not targets and not first_run:
            raise StretchError("Every account is switched off, so nothing would be stretched. Switch one on under "
                               "Game setup, Your accounts.")
        if self.monitor_drivers_on(gid):
            raise MonitorDriversOn(
                "VALORANT must not see your monitor's real 16:9 shape, or it squeezes the picture back to normal. "
                "TrueStretch turns the monitor drivers off in Device Manager (one administrator prompt) — your "
                "screen keeps working, and they can be turned back on any time.")
        if "windowed_fullscreen" in getattr(game, "window_modes", {}):
            gs["window_mode"] = "windowed_fullscreen"     # the only mode that follows the desktop mid-match
        if self.chosen_screen_missing(gid):
            self.notify("info", "The screen you picked for VALORANT isn't connected, so TrueStretch stretches your "
                                "main screen this time. It goes back to your choice when that screen is plugged in.")
        self.follow_size(gid)
        mode = self.ensure_stretch_mode(gid)
        # VALORANT reads the desktop size when it starts: if anything left it stretched (a driver adding the custom
        # resolution, another program), VALORANT locks to that size. Put it back first.
        self.fix_leftover_stretch(gid, "before launch")
        native = self.native_mode(gid)
        d = self.display_for(gid)
        self._ensure_gpu_fullscreen(d)
        monitor = display.monitor_ref(d)
        nw, nh = native.size if native else (1920, 1080)
        for t in targets:
            try:
                game.apply_target(t, nw, nh, gs, self.backups, monitor)
            except OSError as exc:
                raise StretchError(f"Couldn't update {self.target_name(gid, t)}: {exc}") from exc
        if self.state.stretched:
            self.revert_display("starting fresh")
        self.paused = False
        gs["prepared"] = True
        gs.pop("undone", None)              # playing stretched again after Undo everything
        self.settings.save()
        if first_run:
            self._first_run.add(gid)
            self.notify("info", f"First time on this PC: {game.name} creates its settings when you sign in. Play "
                                "this session normally — when you close the game TrueStretch sets everything up, "
                                "and from the next start it stretches by itself.")
        else:
            self.notify("success", f"Ready: {game.name} starts at {nw} × {nh}; TrueStretch switches to {mode} "
                                   "as soon as a match has loaded.")
        self.changed.emit()
        return mode

    def create_custom_resolution(self, gid):
        """Adds the stretched size to the graphics driver - NVIDIA, AMD or Intel - like their control panels'
        'Custom resolution' page. Returns the usable Mode, or None when this driver can't (the caller falls back
        to the closest built-in mode, so the user never has to do it by hand)."""
        gs = self.gs(gid)
        w, h = int(gs["width"]), int(gs["height"])
        d = self.display_for(gid)
        native = self.native_mode(gid)
        if not d or not native:
            return None
        nw, nh = native.size
        before = display.current_mode(d.device)
        pos = display.desktop_position(d.device)
        try:
            if d.vendor == "nvidia":
                from . import nvidia
                api = nvidia.NvApi()
                display_id = api.display_id_at(*pos) if pos else None
                if display_id is None:
                    raise OSError("NVIDIA doesn't drive this screen")
                api.add_custom_resolution(display_id, w, h, native.hz)
            elif d.vendor == "amd":
                from . import amd
                api = amd.AmdApi()
                disp = api.display_for(d.device)
                if disp is None:
                    raise OSError("AMD doesn't drive this screen")
                rates = [before.hz] if before else []           # then the rate the screen runs at, then slower ones
                rates += display.refresh_rates(display.available_modes(d.device), nw, nh)
                api.add_custom_mode(disp, w, h, native.hz, nw, nh, rates)
            elif d.vendor == "intel":
                from . import intel
                api = intel.IntelApi()
                out = self._intel_output(api, d)
                if out is None:
                    raise OSError("Intel doesn't drive this screen")
                api.add_custom_mode(out, w, h)
            else:
                return None
        except (OSError, DisplayError) as exc:
            log.warning("Custom resolution %sx%s not created on %s: %s", w, h, d.vendor, exc)
            self._put_back(self._same_screen(gid, d.device, pos), before)
            return None
        # Some drivers switch the desktop to the new size while adding it. Put it back - and if the old mode is
        # refused (the monitor drivers were just turned off, so fewer refresh rates exist), go to the screen's own
        # resolution. The desktop was once left at 1080 × 1080 here without anyone noticing.
        device = self._same_screen(gid, d.device, pos)
        self._put_back(device, before)
        mode = self.stretch_mode(gid)
        if mode:
            self.notify("success", f"Custom resolution {mode} added to the {VENDOR_NAMES.get(d.vendor, d.vendor)} "
                                   "driver.")
        else:
            log.info("The driver saved %sx%s, but Windows won't use it until the next restart", w, h)
            self._needs_restart.add((w, h, device))
        return mode

    def _same_screen(self, gid, device, pos):
        """Windows can swap the names of two screens (DISPLAY1 <-> DISPLAY2) while a driver adds a size. Returns the
        name the screen at desktop position `pos` has now, and moves the player's choice of screen along with it."""
        now = next((x.device for x in display.list_displays() if pos and display.desktop_position(x.device) == pos),
                   device)
        if now != device:
            log.info("Windows renamed the screen %s to %s", device, now)
            gs = self.gs(gid)
            if gs.get("display") == device:
                gs["display"] = now
                self.settings.save()
        return now

    def _put_back(self, device, before):
        """Return the display to `before` (or to its own resolution when `before` is unknown, stretched or refused),
        without saving anything in Windows."""
        current = display.current_mode(device)
        if before and current == before and not self._stretch_like(device, before):
            return
        try:
            if before and not self._stretch_like(device, before):
                display.set_mode(before, device, persist=False)
                return
        except DisplayError as exc:
            log.warning("Couldn't go back to %s (%s); using the screen's own resolution", before, exc)
        try:
            display.back_to_native(device, persist=False)
        except DisplayError as exc:
            log.error("Couldn't put the desktop back after adding the custom resolution: %s", exc)

    @staticmethod
    def _stretch_like(device, mode):
        return bool(mode) and display.is_stretch_like(mode.size, display.native_size(device))

    def leftover_stretch(self, gid):
        """(current Mode or None, saved Mode or None): the desktop and/or Windows' saved resolution are at a stretched
        size while TrueStretch has no stretch on record (VALORANT can't be running then: that's TrueStretch's job)."""
        if self.state.stretched:
            return None, None
        d = self.display_for(gid)
        device = d.device if d else None
        current, saved = display.current_mode(device), display.saved_mode(device)
        return (current if self._stretch_like(device, current) else None,
                saved if self._stretch_like(device, saved) else None)

    def fix_leftover_stretch(self, gid, when=""):
        """Put the screen (and Windows' saved resolution) back to normal when either was left stretched with no
        stretch on record - by a driver, another program or an older TrueStretch. True when something was fixed."""
        if self.running.get(gid) or self.is_launching(gid):
            return False
        current, saved = self.leftover_stretch(gid)
        if not current and not saved:
            return False
        d = self.display_for(gid)
        device = d.device if d else None
        try:
            mode = display.back_to_native(device, persist=True)     # also fixes what Windows uses after a restart
        except DisplayError as exc:
            log.error("Leftover stretch %s / saved %s not fixed: %s", current, saved, exc)
            self.notify("error", f"Your screen is still at {current or saved} and Windows refused to switch back "
                                 f"({exc}). Open Windows display settings and pick your normal resolution.")
            return False
        what = f"Your desktop was left at {current}" if current else f"Windows had saved {saved} as your normal resolution"
        log.warning("Leftover stretch fixed (%s): current %s, saved %s -> %s", when, current, saved, mode)
        self.notify("warning", f"{what} — TrueStretch switched it back to {mode}.")
        self.changed.emit()
        return True

    def size_needs_restart(self, gid):
        """True when the graphics driver accepted the chosen size this session but Windows lists it only after a
        restart (seen on some NVIDIA/Intel drivers). Until then the closest built-in mode is used."""
        gs = self.gs(gid)
        d = self.display_for(gid)
        key = (int(gs["width"]), int(gs["height"]), d.device if d else None)
        return key in self._needs_restart and self.stretch_mode(gid) is None

    @staticmethod
    def _intel_output(api, d):
        mon = displayconfig.monitor_for(d.device)
        outs = api.outputs()
        out = next((o for o in outs if mon and o.target_id == mon.target_id), None)
        return out or (outs[0] if len(outs) == 1 else None)

    def closest_mode(self, gid, modes=None):
        """When the driver can't add the exact size: the built-in mode with the nearest stretch (same idea, e.g.
        1400 x 1050 or 1280 x 960 for 4:3), so stretching works on every PC without a graphics panel."""
        gs = self.gs(gid)
        d = self.display_for(gid)
        modes = modes if modes is not None else display.available_modes(d.device if d else None)
        native = self.native_mode(gid, modes)
        if not native:
            return None
        nw, nh = native.size
        w, h = int(gs["width"]), int(gs["height"])
        want = (nw / nh) / (w / h)
        best = None
        for mw, mh in display.sizes(modes):
            if mh < 600 or mh > nh or mw >= nw:
                continue
            factor = (nw / nh) / (mw / mh)
            if factor < 1.08:
                continue
            score = (round(abs(factor - want), 2), -mh)
            if best is None or score < best[0]:
                best = (score, mw, mh)
        if not best:
            return None
        _, mw, mh = best
        rates = display.refresh_rates(modes, mw, mh)
        hz = native.hz if native.hz in rates else rates[0]
        return Mode(mw, mh, hz)

    def resolved_mode(self, gid, modes=None):
        """(mode, exact) the desktop will really use for the chosen level on this screen, without changing
        anything: the exact size if the driver takes it, otherwise the closest built-in one."""
        exact = self.stretch_mode(gid, modes)
        if exact:
            return exact, True
        return self.closest_mode(gid, modes), False

    def ensure_stretch_mode(self, gid):
        """The mode to stretch to: the chosen size (added to the driver automatically if needed), or the
        closest built-in mode when this driver can't add it. Only raises if the screen has no usable mode."""
        gs = self.gs(gid)
        d = self.display_for(gid)
        key = (int(gs["width"]), int(gs["height"]), d.device if d else None)
        cached = self._resolved.get(gid)
        if cached and cached[0] == key:
            return cached[1]
        mode = self.stretch_mode(gid)
        if mode is None and key not in self._create_tried:
            self._create_tried.add(key)
            mode = self.create_custom_resolution(gid) or self.stretch_mode(gid)
        if mode is None:
            mode = self.closest_mode(gid)
            if mode is None:
                raise StretchError(f"Your screen doesn't offer any stretched resolution ({key[0]} × {key[1]} or "
                                   "similar). Update the graphics driver (Performance › My PC) and try again.")
            native = self.native_mode(gid)
            nw, nh = native.size if native else (1920, 1080)
            factor = (nw / nh) / (mode.width / mode.height)
            if key in self._needs_restart:
                self.notify("info", f"{key[0]} × {key[1]} is saved in your graphics driver — Windows uses it after "
                                    f"you restart your PC once. Until then TrueStretch uses {mode}.")
            elif mode.size != (key[0], key[1]):
                self.notify("info", f"Your graphics driver can't add {key[0]} × {key[1]}, so TrueStretch uses {mode} "
                                    f"— the closest stretch it has (models {factor:.2f}× wider).")
        self._resolved[gid] = (key, mode)
        return mode

    def _ensure_gpu_fullscreen(self, d):
        """Graphics-driver scaling = Full-screen / Full panel / Stretch. Without it the driver keeps the aspect
        ratio and you get black bars at the sides however the game is set. NVIDIA, AMD and Intel."""
        if not d or d.device in self._gpu_scaling_done:
            return
        try:
            if d.vendor == "nvidia":
                from . import nvidia
                api = nvidia.NvApi()
                pos = display.desktop_position(d.device)
                target = next((t for t in api.targets() if pos and (t.x, t.y) == pos), None)
                if target and not target.stretches:
                    api.set_scaling(nvidia.FULL_SCREEN_GPU, *pos)
                    self.notify("info", "NVIDIA scaling set to Full-screen.")
            elif d.vendor == "amd":
                from . import amd
                api = amd.AmdApi()
                disp = api.display_for(d.device)
                if disp and api.full_panel(disp):
                    self.notify("info", "AMD scaling set to Full panel.")
            elif d.vendor == "intel":
                from . import intel
                api = intel.IntelApi()
                out = self._intel_output(api, d)
                if out and api.supports_stretch(out) and api.scaling(out) != intel.SCALING_STRETCHED:
                    api.set_scaling(out, intel.SCALING_STRETCHED)
                    self.notify("info", "Intel scaling set to Stretch.")
        except OSError as exc:
            log.warning("%s scaling not set through the driver (Windows' own scaling covers it): %s", d.vendor, exc)
        self._gpu_scaling_done.add(d.device)

    def stretch_now(self, gid, reason=""):
        """Switch the desktop to the stretched resolution (VALORANT on Windowed Fullscreen follows it)."""
        self.follow_size(gid)                   # a screen was plugged in or out since the last look
        mode = self.ensure_stretch_mode(gid)
        d = self.display_for(gid)
        device = d.device if d else None
        previous = display.current_mode(device)
        if previous != mode:
            try:
                display.set_mode(mode, device, persist=False)
            except DisplayError as exc:
                # A driver update can drop a custom resolution we added earlier: forget what we cached so the next
                # try works it out (and re-adds it) from scratch instead of failing every match until a restart.
                cached = self._resolved.pop(gid, None)
                if cached:
                    self._create_tried.discard(cached[0])
                raise StretchError(str(exc)) from exc
        # A stretched size is never the size to go back to (a leftover stretch was once remembered as "normal" and
        # saved in Windows by the switch back).
        normal_before = previous if previous != mode and not self._stretch_like(device, previous) else None
        self.state.mark_stretched(gid, device, normal_before, mode, getattr(d, "monitor", ""))
        self._ensure_stretch_scaling(gid, d)
        self._ensure_gpu_fullscreen(d)
        self.notify("success", f"Stretched to {mode}" + (f" ({reason})." if reason else "."), routine=True)
        self.changed.emit()
        return ApplyResult(previous != mode, previous, mode)

    def stretch_levels(self, gid):
        """[(width, height, factor, note)] from least to most stretch, for this screen."""
        game = self.games[gid]
        native = self.native_mode(gid)
        nw, nh = native.size if native else (1920, 1080)
        if not hasattr(game, "presets_for"):
            return []
        return [(p.width, p.height, nw / p.width, p.note) for p in game.presets_for(nw, nh)]

    def step_stretch(self, gid, direction):
        """Hotkey "more" (direction=+1, Ctrl+Alt+Up by default) / "less" (-1). Applies at once if stretched now."""
        gs = self.gs(gid)
        levels = self.stretch_levels(gid)
        if not levels:
            return
        w = int(gs["width"])
        if direction > 0:
            nxt = next(((lw, lh, f, n) for lw, lh, f, n in levels if lw < w), None)
        else:
            nxt = next(((lw, lh, f, n) for lw, lh, f, n in reversed(levels) if lw > w), None)
        if not nxt:
            self.notify("info", "Already at the " + ("strongest" if direction > 0 else "lightest") + " stretch.")
            return
        gs["width"], gs["height"] = nxt[0], nxt[1]
        self.settings.save()
        label = f"{nxt[0]} × {nxt[1]} — {nxt[3]}, models {nxt[2]:.2f}× wider"
        if self.is_stretched(gid):
            self.stretch_now(gid, label)
        else:
            self.notify("info", f"Stretch level: {label}. Used from the next match (or press {hotkeys.label('toggle')}).")
        self.changed.emit()

    def toggle_stretch(self, gid):
        """Hotkey: stretch now / back to native now (and stop auto-stretch until the next match).
        In VALORANT's menus it never stretches the desktop: VALORANT would lock itself to the stretched size at the
        next agent select and stop stretching for the session. There it pauses / resumes auto-stretch instead."""
        if self.is_stretched(gid):
            self.paused = True
            self.revert_display("hotkey")
        elif self.running.get(gid) and self.match_state(gid) != "in match":
            self.paused = not self.paused
            self.notify("info", "Auto-stretch paused for this match." if self.paused else
                        "Auto-stretch is on: the next match stretches when the map has loaded.")
            self.changed.emit()
        else:
            self.paused = False
            self.stretch_now(gid, "hotkey")

    def match_state(self, gid):
        w = self.watchers.get(gid)
        if not w or not self.running.get(gid):
            return "not running"
        if w.in_match:
            return "in match"
        return "menu" if w.map else "starting"

    def monitor(self, gid):
        d = self.display_for(gid)
        try:
            return displayconfig.monitor_for(d.device) if d else None
        except OSError:                     # screen reconnecting, driver reset: unknown, not an error page
            log.warning("Reading the screen's scaling failed", exc_info=True)
            return None

    def monitor_drivers_on(self, gid=None):
        """True when any monitor driver is still enabled in Device Manager (the game could read the 16:9 shape)."""
        return any(dev and not dev.disabled for _, dev in self.monitor_devices())

    def _ensure_stretch_scaling(self, gid, d):
        """Makes the graphics driver stretch the picture to the full screen (no black bars)."""
        if not d or not self.gs(gid).get("auto_scaling", True):
            return False
        mon = displayconfig.monitor_for(d.device)
        if not mon or mon.stretches:
            return False
        try:
            # save=False: the desktop is stretched right now, and saving would write the stretched resolution into
            # Windows' display database (a power cut mid-match would then boot the PC stretched).
            ok = displayconfig.set_scaling(d.device, displayconfig.SCALING_STRETCHED, save=False)
            after = displayconfig.monitor_for(d.device)
            ok = ok and (after is None or after.stretches)
        except OSError:
            ok = False
        if ok:
            self.state.remember("previous_scaling", mon.scaling)
        return ok

    def repair_scaling(self, gid):
        """The player saw black bars: set the driver and Windows scaling again from scratch. True when Windows took it."""
        d = self.display_for(gid)
        if not d:
            return False
        self._gpu_scaling_done.discard(d.device)
        self._ensure_gpu_fullscreen(d)
        try:
            return bool(displayconfig.set_scaling(d.device, displayconfig.SCALING_STRETCHED))
        except OSError as exc:
            log.warning("Windows scaling not set: %s", exc)
            return False

    # ---- monitor drivers (Device Manager) ----------------------------------

    def monitor_devices(self):
        """[(displayconfig.Monitor, monitors.MonitorDevice or None)] for every active screen."""
        try:
            devices = monitors.list_monitor_devices()
            return [(m, monitors.device_for(m, devices)) for m in displayconfig.monitors()]
        except OSError:
            log.exception("Listing monitor devices failed")
            return []

    def set_monitor_drivers(self, enabled, hwnd=None):
        """Disable (or re-enable) every monitor in Device Manager. Disabled before launch, VALORANT can't read the
        screen's native 16:9 shape, so it doesn't squeeze the stretched picture back."""
        if not monitors.pnputil_supported():
            monitors.open_device_manager()
            raise StretchError("This Windows version can't do it automatically. Device Manager is open: expand "
                               "Monitors, right-click each monitor and choose Disable device.")
        targets = [dev.instance_id for _, dev in self.monitor_devices() if dev and dev.disabled == enabled]
        if not targets:
            self.notify("info", "Monitor drivers are already " + ("enabled." if enabled else "disabled."))
            return
        try:
            code = monitors.set_enabled(targets, enabled, hwnd)
        except PermissionError as exc:
            raise StretchError(f"{exc} Monitor drivers weren't changed.") from exc
        except TimeoutError as exc:
            raise StretchError("Windows is still changing the monitor drivers. Wait a moment and press Play "
                               "stretched again - or restart your PC if it doesn't finish.") from exc
        except OSError as exc:
            raise StretchError(str(exc)) from exc
        # The driver takes other sizes now: one it refused before (Test stretch with the monitor drivers still on) is
        # asked for again, instead of playing on the closest built-in size until TrueStretch restarts.
        self._create_tried.clear()
        self._resolved = {}
        still = [dev for _, dev in self.monitor_devices() if dev and dev.instance_id in targets
                 and dev.disabled != (not enabled)]
        if code == 3010 or still:
            self.notify("warning", "Done — restart your PC to finish changing the monitor drivers.")
        elif code != 0:
            raise StretchError(f"pnputil reported error {code}. Try it by hand in Device Manager.")
        else:
            self.notify("success", f"{count(len(targets), 'monitor driver')} " + ("turned back on." if enabled else
                                                                           "disabled."))
        self.changed.emit()

    # ---- settings file reset ----------------------------------------------

    def reset_configs(self, gid):
        """Video step 3: delete VALORANT's settings files (backed up first) so they start clean."""
        game = self.games[gid]
        if self.running.get(gid):
            raise StretchError(f"Close {game.name} first.")
        done = 0
        for t in self.selected_targets(gid):
            if not t.path.exists():
                continue
            try:
                game.reset_target(t, self.backups)
                done += 1
            except OSError as exc:
                raise StretchError(f"Couldn't reset {self.target_name(gid, t)}: {exc}") from exc
        self.notify("success", f"{count(done, 'settings file')} reset (backed up first). Press Play stretched and "
                               "TrueStretch writes fresh ones with your stretched resolution.")
        self.changed.emit()

    def set_stretch_scaling_now(self, gid):
        """Turn on stretch scaling without stretching the desktop (from the My PC page)."""
        d = self.display_for(gid)
        if not d:
            raise StretchError("No display found.")
        if not displayconfig.set_scaling(d.device, displayconfig.SCALING_STRETCHED):
            raise StretchError("Windows didn't accept the change. Set scaling to Full-screen in your graphics panel.")
        self.notify("success", f"Stretch scaling is on for {d.title}.")
        self.changed.emit()

    def _revert_target(self, gid, device):
        """The mode to go back to, worked out for the display that was really stretched (stored in the session),
        not whatever display is selected in the settings now."""
        modes = display.available_modes(device)
        choice = self.gs(gid).get("normal", "previous")
        if choice != "previous" and modes:
            try:
                w, h = (int(v) for v in choice.lower().split("x"))
                rates = display.refresh_rates(modes, w, h)
                if rates:
                    return Mode(w, h, rates[0])
            except ValueError:
                pass
        prev = Mode.from_list(self.state.data.get("previous"))
        if prev and (not modes or prev in modes) and not self._stretch_like(device, prev):
            return prev
        native = display.native_size(device)
        if modes and native and display.refresh_rates(modes, *native):
            return Mode(*native, display.refresh_rates(modes, *native)[0])
        if modes:
            biggest = display.sizes(modes)[0]
            return Mode(*biggest, display.refresh_rates(modes, *biggest)[0])
        return None

    def revert_display(self, reason=""):
        """Back to the normal resolution. Only forgets the stretch once the screen has really left it - if Windows
        refuses or the screen can't be read (driver reset, monitor reconnecting), the record stays and poll() tries
        again a few seconds later (and the guard process still knows to undo it)."""
        if not self.state.stretched:
            return False
        gid = self.state.data.get("game") or next(iter(self.games))
        device = display.current_name(self.state.data.get("device"), self.state.data.get("monitor", ""))
        stretched = Mode.from_list(self.state.data.get("mode"))
        current = display.current_mode(device)
        if current is None:
            return self._revert_failed(reason, "your screen didn't answer")
        if not stretched or current.size == stretched.size:
            target = self._revert_target(gid, device)
            error = None
            try:
                if target is None:
                    raise DisplayError("no normal resolution found")
                display.set_mode(target, device)
            except DisplayError as exc:
                error = exc
                try:
                    display.restore_saved_mode(device)   # Windows' saved mode: never stretched (persist=False)
                except DisplayError:
                    pass
            after = display.current_mode(device)
            if after is None or (stretched and after.size == stretched.size):
                return self._revert_failed(reason, str(error or "Windows didn't switch"))
            self.notify("success", f"Desktop back to {after}" + (f" ({reason})." if reason else "."), routine=True)
        previous_scaling = self.state.data.get("previous_scaling")
        if previous_scaling is not None and device:
            try:
                displayconfig.set_scaling(device, int(previous_scaling))
            except (OSError, ValueError):
                log.warning("Couldn't put the previous scaling mode back")
        self.state.clear()
        self._revert_retry = None
        self._revert_error_shown = False
        self.follow_size(gid)                   # it waited while the desktop was stretched
        self.changed.emit()
        return True

    def _revert_failed(self, reason, why):
        log.warning("Switching back failed (%s): %s", reason, why)
        self._revert_retry = (reason or "retry", time.monotonic() + 3)
        if not self._revert_error_shown:
            self._revert_error_shown = True
            self.notify("error", f"Couldn't switch your desktop back yet ({why}). TrueStretch keeps trying — or press "
                                 "Restore normal.")
        return False

    def restore(self, gid):
        game, gs = self.games[gid], self.gs(gid)
        if self.running.get(gid):
            raise StretchError(f"Close {game.name} first.")
        normal = self.normal_mode(gid)
        normal_size = normal.size if normal else (1920, 1080)
        # Restore means "stop": without this the next match stretched again, and closing the game wrote the
        # stretched values back into the files that were just restored.
        gs["prepared"] = False
        gs["undone"] = True
        screensizes.forget_tests(gs)        # the scaling goes back too: "tested, fills your screen" isn't true any more
        self._first_run.discard(gid)
        self.settings.save()
        failed = []
        for t in self.selected_targets(gid):
            try:
                game.restore_target(t, self.backups, normal_size)
            except OSError as exc:
                failed.append(f"{self.target_name(gid, t)} ({exc})")
        if failed:
            self.notify("error", "Couldn't restore: " + "; ".join(failed))
        else:
            self.notify("success", f"{game.name} is back to normal. Stretching is off until you press Play "
                                   "stretched again.")
        if self.state.stretched:
            self.revert_display("restored")
        else:
            d = self.display_for(gid)
            current = display.current_mode(d.device if d else None)
            if normal and current and current.size == (int(gs["width"]), int(gs["height"])):
                try:
                    display.set_mode(normal, d.device if d else None)
                    self.notify("success", f"Desktop back to {normal}.")
                except DisplayError as exc:
                    self.notify("error", str(exc))
        self.changed.emit()

    def launch(self, gid):
        game = self.games[gid]
        try:
            game.launch(self.info[gid], self.gs(gid))
        except OSError as exc:
            raise StretchError(str(exc)) from exc
        self._launch_started[gid] = time.monotonic()
        self._launch_watch[gid] = session.LaunchWatch()
        self._launch_stuck.discard(gid)
        self.notify("info", f"Launching {game.name} through the Riot Client…")
        self.changed.emit()

    def show_launcher(self, gid):
        """Still waiting for the game: ask the Riot Client again, which brings its window to the front (it often
        waits for a sign-in behind other windows). The wait goes on - nothing is prepared a second time."""
        try:
            self.games[gid].launch(self.info[gid], self.gs(gid))
        except OSError as exc:
            raise StretchError(str(exc)) from exc

    def is_launching(self, gid):
        return gid in self._launch_started and not self.running.get(gid)

    def session_reason(self, gid):
        """Why the running session doesn't stretch, or None when it does."""
        if gid in self._first_run:
            return "first"
        if self.gs(gid).get("undone"):
            return "undone"
        return "locked" if self._lock_warned.get(gid) else self._session_note.get(gid)

    def session_status(self, gid):
        """session.Status while the game starts or runs, None when there's nothing going on."""
        name = self.games[gid].name
        if self.running.get(gid):
            mode = Mode.from_list(self.state.data.get("mode")) if self.is_stretched(gid) else None
            return session.playing(name, self.match_state(gid), f"{mode.width} × {mode.height}" if mode else None,
                                   self.session_reason(gid), gid in self._signed_in_seen, self.paused,
                                   bool(self.gs(gid).get("auto_match", True)))
        if self.is_launching(gid):
            return session.waiting(name, time.monotonic() - self._launch_started[gid])
        return None

    # ---- watching ---------------------------------------------------------

    def poll(self):
        """Runs every half second. An error here must never take the app down or flood the screen: it's logged
        every time and shown once."""
        # Each step on its own: a step that keeps failing (say, reading the game log) must never stop Game Color or
        # Play Mode from switching back when the game goes to the background or closes.
        for step in (self._poll, self._retry_revert, self._tick_color, self._tick_power, self._tick_gpu_load,
                     self._watch_installs):
            try:
                step()
            except Exception as exc:
                key = f"{step.__name__}: {type(exc).__name__}: {exc}"
                if key not in self._poll_errors:
                    self._poll_errors.add(key)
                    log.exception("Watching the game failed (%s)", step.__name__)
                    self.notify("error", f"Something went wrong while watching the game ({exc}). TrueStretch keeps "
                                         "running; details are in the log.")

    def _watch_installs(self, force=False):
        """A game that wasn't on this PC is looked for again every few seconds, so installing VALORANT while
        TrueStretch is open needs no Rescan. Returns the games that turned up."""
        now = time.monotonic()
        if not force and now - self._install_check < getattr(self, "_install_every", INSTALL_CHECK_S):
            return []
        self._install_check = now
        missing = [gid for gid, game in self.games.items()
                   if not game.coming_soon and not (self.info.get(gid) and self.info[gid].installed)]
        # the game is there but its launcher wasn't (Riot Client reinstalled or repaired): Play needs it
        waiting = [gid for gid, game in self.games.items() if not game.coming_soon and gid not in missing
                   and not self.info[gid].launcher]
        found, launchers = [], []
        for gid in missing + waiting:
            try:
                if gid in missing and self.games[gid].quick_installed():
                    found.append(gid)
                elif gid in waiting and self.games[gid].quick_launcher():
                    launchers.append(gid)
            except Exception:
                log.exception("Install check failed for %s", gid)
        # It runs on the UI thread. A slow check (a sleeping hard drive spinning up for the folder test) would freeze
        # the window every 15 s, so a slow round doubles the wait (up to 2 minutes); a fast one goes back to 15 s.
        took = time.monotonic() - now
        every = getattr(self, "_install_every", INSTALL_CHECK_S)
        self._install_every = (min(INSTALL_CHECK_MAX_S, every * 2) if took > INSTALL_SLOW_S else INSTALL_CHECK_S)
        if took > INSTALL_SLOW_S:
            log.info("Install check took %.1f s: next one in %d s", took, self._install_every)
        if not found and not launchers:
            return []
        self.refresh(quiet=True)
        found = [gid for gid in found if self.info[gid].installed]
        for gid in found:
            pc = getattr(self, "pc", None)
            if pc is not None and not getattr(pc, "vanguard_running", True):
                # A fresh VALORANT install also installs Riot's anti-cheat, which only starts after a restart.
                self.notify("success", f"{self.games[gid].name} is installed. Restart your PC once (Riot's Vanguard "
                                       "starts only after a restart), then press Play stretched.")
            else:
                self.notify("success", f"{self.games[gid].name} is installed now — TrueStretch found it by itself "
                                       "and is ready. Press Play stretched.")
        for gid in launchers:
            if self.info[gid].launcher:
                self.notify("success", "The Riot Client is back — Play stretched can start VALORANT again.")
        return found

    # ---- Game Color -------------------------------------------------------

    COLOR_GAME = "valorant"

    def color_settings(self, gid=COLOR_GAME):
        gs = self.gs(gid)
        return bool(gs.get("game_color")), gamecolor.LEVEL_PERCENT.get(gs.get("game_color_level"), 50)

    def color_device(self, gid=COLOR_GAME, fresh=False):
        when, device = self._color_device
        if fresh or time.monotonic() - when > 5:
            d = self.display_for(gid)
            device = d.device if d else None
            self._color_device = (time.monotonic(), device)
        return device

    def color_screen(self, gid=COLOR_GAME):
        """(Screen, None) for the game's screen when it supports Game Color, else (None, reason in words)."""
        try:
            _, screen, reason = gamecolor.find_screen(self.color_device(gid, fresh=True))
        except Exception as exc:
            log.exception("Game Color check failed")
            return None, f"Couldn't ask the graphics driver ({exc})."
        if screen and self.color.applied and self.color.applied["device"].lower() == screen.device.lower():
            screen.level = self.color.applied["previous"]      # show the normal level, not the boosted one
        return screen, reason

    def set_color(self, enabled=None, level=None, gid=COLOR_GAME):
        gs = self.gs(gid)
        if enabled is not None:
            gs["game_color"] = bool(enabled)
        if level is not None:
            gs["game_color_level"] = level
        self.color.failed = None              # the player changed something: try again
        self.save()
        self._tick_color()

    def preview_color(self, gid=COLOR_GAME, seconds=4.0):
        """Show the chosen strength on the desktop for a few seconds (never while the game runs)."""
        if self.running.get(gid):
            return False
        self.color.preview(time.monotonic(), seconds)
        self._tick_color()
        QTimer.singleShot(int(seconds * 1000) + 100, self._tick_color)
        return True

    def color_active(self):
        return bool(self.color.applied)

    def _tick_color(self):
        gid = self.COLOR_GAME
        if gid not in self.games or time.monotonic() < self._ending_until:
            return
        enabled, percent = self.color_settings(gid)
        now = time.monotonic()
        if not self.color.applied and now >= self.color.preview_until and not (enabled and self.running.get(gid)):
            return                            # nothing on, nothing to turn on: no driver or window calls at all
        was = bool(self.color.applied)
        exes = {n.lower() for n in getattr(self.games[gid], "process_names", ())}
        error = self.color.tick(enabled and self.running.get(gid), percent, self.color_device(gid), exes, now)
        if error:
            self.notify("warning", f"Game Color is off for now: {error}")
        if was != bool(self.color.applied):
            self.changed.emit()

    # ---- Laptop Play Mode ---------------------------------------------------

    POWER_GAME = "valorant"
    POWER_TICK_S = 2.0

    def play_mode_on(self):
        """Laptops only: a desktop PC is always on full power, so changing its Windows power mode while the game runs
        gains nothing (it used to switch on for every PC after an update, without asking)."""
        return bool(self.power.laptop and self.settings.app.get("play_mode", True))

    def set_play_mode(self, on):
        self.settings.app["play_mode"] = bool(on)
        self.settings.save()
        self.playmode.failed = None             # the player changed something: try again
        self._tick_power(force=True)
        self.changed.emit()

    def play_mode_active(self):
        """Windows' power mode is raised for the game right now."""
        return self.playmode.active and bool(self.running.get(self.POWER_GAME))

    def _tick_power(self, force=False):
        """Every two seconds: follow the charger (the pages show it, the game page warns before Play), raise or
        put back the power mode, and say the few battery things worth saying while the game runs."""
        now = time.monotonic()
        if now < self._ending_until:                # Windows is shutting down: leave the power mode put back
            return
        if not force and now - self._power_tick < self.POWER_TICK_S:
            return
        self._power_tick = now
        gid = self.POWER_GAME
        running = bool(self.running.get(gid))
        before, p = self.power, playmode.power()
        self.power = p
        changed = (p.laptop, p.on_battery) != (before.laptop, before.on_battery)
        pc = getattr(self, "pc", None)
        if pc is not None and p.laptop:
            pc.on_battery, pc.battery_percent = p.on_battery, p.percent
        want = running and self.play_mode_on()
        if want or self.playmode.active:
            event = self.playmode.tick(want)
            if event == "raised":
                changed = True
                if not self.settings.app.get("play_mode_seen"):
                    self.settings.app["play_mode_seen"] = True
                    self.settings.save()
                    self.notify("info", "Play Mode: Windows is on Best performance while VALORANT runs and goes "
                                        f"back to {playmode.mode_name(self.playmode.previous)} when you close it.")
            elif event == "restored":
                changed = True
            elif event == "failed":
                changed = True
                self.notify("warning", f"Play Mode couldn't raise Windows' power mode ({self.playmode.failed}). "
                                       "Everything else works as usual.")
        for level, text in self.battery.events(p, running, self.games[gid].name if gid in self.games else "The game"):
            if self.settings.app.get("battery_warnings", True):
                self.notify(level, text)
        if changed:
            self.changed.emit()

    def _tick_gpu_load(self):
        """While a match runs, measure what other programs take from the graphics card (gpuload.Recorder: one reading
        every 20 seconds in its own thread). Shown on Your screens and My PC; never a notification."""
        gid = self.POWER_GAME
        watcher = self.watchers.get(gid)
        playing = bool(self.running.get(gid) and watcher and watcher.in_match)
        if playing and self._gpu_recorder is None:
            self._gpu_recorder = gpuload.Recorder(self._match_load.emit, self.games[gid].process_names)
            self._gpu_recorder.start()
        elif not playing and self._gpu_recorder is not None:
            self._gpu_recorder.stop()
            self._gpu_recorder = None

    def _keep_match_load(self, load):
        self.gpu_load = load
        log.info("%s", gpuload.title(load))
        self.changed.emit()

    def _battery_check(self):
        """On battery is the one thing Play stretched can't fix: say it before the match, not after."""
        p = self.power
        if not (p.laptop and p.on_battery):
            return []
        pct = f" ({p.percent}%)" if p.percent is not None else ""
        return [Check("battery", "Charger plugged in", None,
                      "On battery your laptop holds back its processor and graphics card — plug in for full FPS",
                      problem=f"Running on battery{pct}")]

    def _retry_revert(self):
        """A switch back that failed earlier is retried every few seconds - but never in the middle of a match."""
        if not self._revert_retry or not self.state.stretched:
            self._revert_retry = None
            return
        reason, when = self._revert_retry
        gid = self.state.data.get("game")
        if time.monotonic() < when or (gid and self.match_state(gid) == "in match"):
            return
        self.revert_display(reason)

    def _skip_sleep(self, now=None):
        """The PC slept (lid closed, sleep button) while VALORANT was starting: the time asleep must not count
        toward "didn't start in time". A poll gap longer than SLEEP_GAP_S moves every launch start forward by it."""
        now = time.monotonic() if now is None else now
        last, self._last_poll = getattr(self, "_last_poll", None), now
        if last is None or now - last < SLEEP_GAP_S:
            return 0.0
        gap = now - last
        for gid in self._launch_started:
            self._launch_started[gid] += gap
        if self._launch_started:
            log.info("PC was asleep for %.0f s while a game was starting: launch timeout extended", gap)
        return gap

    def _poll(self):
        self._skip_sleep()
        procs = running_processes()
        for gid, game in self.games.items():
            now, before = game.is_running(procs), self.running.get(gid, False)
            gs = self.gs(gid)
            if now != before:
                self.running[gid] = now
                self.game_state.emit(gid, now)
                if now:
                    launched = self._launch_started.pop(gid, None) is not None
                    self._launch_stuck.discard(gid)
                    self._start_checked.add(gid)
                    self._session_note.pop(gid, None)
                    self.notify("info", f"{game.name} started.")
                    if not (self.info.get(gid) and self.info[gid].installed):
                        self._install_check = 0.0     # running means installed: look again on this poll
                    self._lock_warned.pop(gid, None)
                    if gid in self.watchers:
                        self.watchers[gid].arm()          # the log still holds the last session until replaced
                    if self.is_stretched(gid):
                        self.revert_display(f"{game.name} is starting")   # it must start on the native desktop
                    try:
                        self._note_session(gid, self.start_check(gid, launched))
                    except Exception:
                        log.exception("Checking the game's settings at start failed")
                else:
                    self._not_set_up.discard(gid)
                    self._session_note.pop(gid, None)
                    self._start_checked.discard(gid)
                    self.notify("info", f"{game.name} closed.")
                    if gid in self.watchers:
                        self.watchers[gid].reset()
                    QTimer.singleShot(3000, lambda g=gid: self._after_close(g))   # the game saves as it exits
                    QTimer.singleShot(15000, lambda g=gid: self.report_match(g))
                    if self.is_stretched(gid) and gs.get("revert_on_exit", True):
                        self.revert_display(f"{game.name} closed")
                self.changed.emit()
            if now and gid in self.watchers:
                self._check_open_game(gid)
                self._watch_first_sign_in(gid)
                self._follow_match(gid)
            elif gid in self._launch_started:
                self._watch_launch(gid, procs)

    def _watch_launch(self, gid, procs, now=None):
        """Waiting for the game after Play stretched. The Riot Client was closed: stop waiting at once (the button
        used to stay on "Starting…" for ten minutes). It's still open: no alarm, it may be updating the game."""
        now = time.monotonic() if now is None else now
        game, gs = self.games[gid], self.gs(gid)
        waited = now - self._launch_started[gid]
        watch = self._launch_watch.setdefault(gid, session.LaunchWatch())
        result = watch.check(game.launcher_running(procs), waited, int(gs.get("launch_timeout_min", 10)) * 60, now)
        if result == session.WAIT:
            if waited >= session.HINT_S and gid not in self._launch_stuck:
                self._launch_stuck.add(gid)         # the card and the button say what to do; no pop-up for it
                self.changed.emit()
            return result
        self._launch_started.pop(gid)
        self._launch_watch.pop(gid, None)
        self._launch_stuck.discard(gid)
        if result == session.CLOSED:
            self.notify("info", f"The Riot Client closed before {game.name} started. Press Play stretched when you're "
                                "ready.")
        else:
            self.notify("info", f"{game.name} hasn't started yet. Start it whenever you like, here or in the Riot "
                                "Client: it's set up to play stretched.")
        if self.is_stretched(gid) and gs.get("revert_on_exit", True):
            self.revert_display("game didn't start")
        self.changed.emit()
        return result

    def _note_session(self, gid, reason):
        """Remember why this session doesn't stretch, for the card on the Stretch tab."""
        if reason:
            self._session_note[gid] = reason

    def _check_open_game(self, gid):
        """TrueStretch was opened while the game was already running: no start was seen, so look once. Only whether
        Play stretched was ever used counts here - the game rewrites its own files while it runs."""
        if gid in self._start_checked:
            return
        self._start_checked.add(gid)
        gs = self.gs(gid)
        if not gs.get("prepared") and not gs.get("undone") and gid not in self._first_run \
                and not self._works_unprepared(gid):
            self._not_set_up.add(gid)
            self._note_session(gid, "not_prepared")
            self.changed.emit()

    def _follow_match(self, gid):
        watcher = self.watchers[gid]
        changed = watcher.poll()
        self._check_locked(gid, watcher)
        if not changed:
            self._keep_level(gid, watcher)
            return
        gs = self.gs(gid)
        if watcher.in_match:
            if gid in self._first_run or gid in self._not_set_up:
                return                      # this session runs on settings TrueStretch didn't set: stretching the
                                            # desktop would only flicker the screen
            if gs.get("auto_match", True) and not gs.get("undone") and not self.paused and not self.is_stretched(gid):
                try:
                    self.stretch_now(gid, f"{watcher.map} loaded")
                except StretchError as exc:
                    self.notify("error", str(exc))
        else:
            self.paused = False
            if self.is_stretched(gid):
                self.revert_display("back to the menu")
            # VALORANT writes the last round's statistics a moment after the match ends.
            QTimer.singleShot(15000, lambda g=gid: self.report_match(g))
        self.changed.emit()

    def _session_target(self, gid):
        """The settings file VALORANT will most likely use this session: the account signed in last, else the newest
        account file. None when there's no account yet."""
        accounts = [t for t in self.selected_targets(gid) if not getattr(t, "is_default", False)]
        return next((t for t in accounts if getattr(t, "last_signed_in", False)), None) or (
            accounts[0] if accounts else None)

    def start_check(self, gid, launched):
        """The game has just started. With Play stretched everything is in place. Started from the Riot Client or a
        shortcut, it may not be: say once, in one sentence, what this session does and what happens next - instead
        of a session that silently doesn't stretch. Returns what was found (for tests): None when all is well."""
        game, gs = self.games[gid], self.gs(gid)
        if gid in self._first_run or gs.get("undone") or not hasattr(game, "target_ready"):
            return None                     # first session (already explained) or the player turned stretching off
        if not gs.get("prepared"):
            if launched or self._works_unprepared(gid):
                return None
            self._not_set_up.add(gid)       # or the desktop switched anyway when a match loaded, for nothing
            first_time = not self.settings.app.get("outside_hint_shown")
            self.settings.app["outside_hint_shown"] = True
            self.settings.save()
            self.notify("info", f"{game.name} started without Play stretched, so this session isn't stretched. "
                                "Start it with Play stretched (or the tray menu) to play stretched.",
                        routine=not first_time)
            return "not_prepared"
        if self.monitor_drivers_on(gid):
            self.notify("warning", "Windows turned your monitor drivers back on (it can, after an update), so "
                                   f"{game.name} shows black bars this session. Press Play stretched next time: it "
                                   "turns them off again.")
            return "drivers_on"
        target = self._session_target(gid)
        native = self.native_mode(gid)
        nw, nh = native.size if native else (1920, 1080)
        if target is not None and target.path.exists() and not game.target_ready(target, nw, nh, gs):
            self._not_set_up.add(gid)
            self.notify("warning", f"{game.name} changed its own display settings since your last stretched game "
                                   "(a patch or the in-game menu), so this session plays normally. TrueStretch "
                                   f"sets them back when you close {game.name}.")
            return "not_ready"
        return None

    def _works_unprepared(self, gid):
        """Play stretched was never pressed, but the player set everything up by hand: the stretch works then."""
        game = self.games[gid]
        target = self._session_target(gid)
        if target is None or not target.path.exists() or not hasattr(game, "target_ready"):
            return False
        native = self.native_mode(gid)
        nw, nh = native.size if native else (1920, 1080)
        return game.target_ready(target, nw, nh, self.gs(gid)) and not self.monitor_drivers_on(gid)

    SIGN_IN_CHECK_S = 5

    def _watch_first_sign_in(self, gid, now=None):
        """First session ever: VALORANT creates the account's settings folder when the player signs in. Say once that
        a restart now gives a stretched game - nobody has to wait for 'the next session' without knowing it."""
        if gid not in self._first_run or gid in self._signed_in_seen:
            return False
        now = time.monotonic() if now is None else now
        if now - self._sign_in_check < self.SIGN_IN_CHECK_S:
            return False
        self._sign_in_check = now
        if self._session_target(gid) is None:
            return False
        self._signed_in_seen.add(gid)
        name = self.games[gid].name
        self.notify("info", f"Signed in: TrueStretch can set up your account now. Close {name} and press Play "
                            "stretched to play stretched right away (this first session stays normal).")
        self.changed.emit()
        return True

    def report_match(self, gid="valorant"):
        """Add the match that just finished to the history and tell the player how it ran (in the background:
        reading the game's logs can take a moment)."""
        if getattr(self, "_reporting", False):
            return
        self._reporting = True

        def work():
            try:
                from . import history
                _, new = history.refresh_for(self, gid)
                if new:
                    self.history_changed.emit()
                    if self.settings.app.get("match_reports", True):
                        # Not self.notify(): that edits self.history, which the UI reads at the same moment.
                        self._from_worker.emit("info", history.report_text(new[-1]))
            except Exception:
                log.exception("Match report failed")
            try:
                from . import ping
                from .games.valorant import LOG_DIR
                before = len(ping.load())
                if len(ping.update(LOG_DIR)) != before:
                    self.ping_changed.emit()
            except Exception:
                log.exception("Ping history update failed")
            finally:
                self._reporting = False

        import threading
        threading.Thread(target=work, name="match-report", daemon=True).start()

    def _after_close(self, gid):
        """After the game exits: set up any account it created or changed (first sign-in, new account, the game or
        another program resetting the resolution), so the next start is stretched without the user doing anything."""
        game, gs = self.games[gid], self.gs(gid)
        if not self.running.get(gid):
            self.fix_leftover_stretch(gid, "after the game closed")
        if self.running.get(gid) or not gs.get("prepared") or not hasattr(game, "target_ready"):
            return
        first = gid in self._first_run
        self._first_run.discard(gid)
        self._signed_in_seen.discard(gid)
        self._not_set_up.discard(gid)
        native = self.native_mode(gid)
        nw, nh = native.size if native else (1920, 1080)
        d = self.display_for(gid)
        monitor = display.monitor_ref(d)
        fixed = []
        for t in self.selected_targets(gid):
            if not t.path.exists() or game.target_ready(t, nw, nh, gs):
                continue
            try:
                game.apply_target(t, nw, nh, gs, self.backups, monitor)
                fixed.append(self.target_name(gid, t))
            except OSError as exc:
                log.warning("Couldn't set up %s after the game closed: %s", t.path, exc)
        if fixed:
            self.notify("success", f"Set up {', '.join(fixed)} for stretching" + (
                " — your first session is done. From the next start VALORANT stretches by itself." if first else
                f" ({game.name} had changed the settings). The next start is stretched again."))
            self.changed.emit()

    def _check_locked(self, gid, watcher):
        """VALORANT re-reads the desktop size at start-up and when agent select loads. If the desktop was stretched
        at that moment (switched by hand, another program), it locks onto that size and won't stretch again until
        it restarts. Say so plainly instead of leaving the player guessing."""
        res = watcher.game_resolution
        if not res or res == self._lock_warned.get(gid):
            return
        gs = self.gs(gid)
        stretched_sizes = {(int(gs["width"]), int(gs["height"]))}
        if self.state.data.get("mode"):
            stretched_sizes.add(tuple(self.state.data["mode"][:2]))
        if res not in stretched_sizes:
            return                       # native, or the player picked something in VALORANT's own menu
        self._lock_warned[gid] = res
        self.notify("warning", f"VALORANT locked itself to {res[0]} × {res[1]} because the screen was stretched "
                               "while it loaded, so it won't stretch this session. Restart VALORANT (Play "
                               "stretched) and it stretches again.")

    def _keep_level(self, gid, watcher):
        """In a match and stretched, but the chosen level changed (tile clicked, app restarted): follow it."""
        if not (watcher.in_match and self.is_stretched(gid)) or self.paused:
            return
        current = display.current_mode(display.current_name(self.state.data.get("device"),
                                                            self.state.data.get("monitor", "")))
        try:
            wanted = self.ensure_stretch_mode(gid)
        except StretchError:
            return
        if current and current.size != wanted.size:
            try:
                self.stretch_now(gid, "new stretch level")
            except StretchError as exc:
                self.paused = True                 # don't retry every second
                self.notify("error", str(exc))

    def needs_recovery(self):
        return self.state.stretched and not any(self.running.values())

    ENDING_PAUSE_S = 60

    def session_ending(self):
        """Windows is shutting down / signing out (WM_QUERYENDSESSION -> Qt's commitDataRequest). Windows may end the
        process without aboutToQuit ever running, so put the colour boost and the power mode back now. The timer keeps
        running: if the shutdown is cancelled, the next poll simply turns them on again while VALORANT is in front."""
        log.info("Windows is shutting down or signing out: putting Game Color and Play Mode back")
        self._ending_until = time.monotonic() + self.ENDING_PAUSE_S   # still running after that = shutdown cancelled
        try:
            self.color.preview_until = 0.0
            self.color.off()
        except Exception:
            log.exception("Game Color off at shutdown failed")
        try:
            if self.playmode.active:
                self.playmode.tick(False)
        except Exception:
            log.exception("Play Mode off at shutdown failed")

    def shutdown(self):
        self.timer.stop()
        if self._gpu_recorder is not None:
            self._gpu_recorder.stop()
            self._gpu_recorder = None
        try:
            self.color.preview_until = 0.0
            self.color.off()                      # never leave the colour boost on after quitting
        except Exception:
            log.exception("Game Color off at exit failed")
        try:
            if self.playmode.active:
                self.playmode.tick(False)         # the power mode goes back with TrueStretch, not at the next start
        except Exception:
            log.exception("Play Mode off at exit failed")
        gid = self.state.data.get("game")
        if not self.state.stretched or gid not in self.games:
            return
        if not self.gs(gid).get("revert_on_app_exit", True):
            self.state.keep_on_exit()             # the guard process must not undo what the player chose to keep
        elif not any(self.running.values()):
            self.revert_display("app closed")
