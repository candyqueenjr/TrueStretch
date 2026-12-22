"""Laptop Play Mode: full power only while VALORANT runs, battery warnings, and which graphics chip each screen
is wired to.

Three things a laptop player otherwise finds out the hard way:

* **Full power while playing.** Windows' power mode ("Best performance" on the Settings → Power slider) is raised
  when VALORANT starts and put back to the player's own mode when it closes, so the laptop stays quiet and cool the
  rest of the day. Only the *plugged in* value is touched - TrueStretch never changes battery values. The mode that
  was there before is written to playmode.json first, so a crash or a power cut is undone at the next start (and by
  the guard process). If the player moves the slider while VALORANT runs, their choice is left alone.
  Windows keeps one power mode per power source and `PowerSetActiveOverlayScheme` changes the one in use, so the
  plugged-in mode can only be put back while plugged in: unplugged at that moment, it waits for the charger.
* **Battery warnings.** Started on battery, charger pulled out mid-game, battery low, battery saver on - said
  once each, in words, when it happens (`BatteryWatch`).
* **Screens.** On a laptop with two graphics chips every screen is wired to one of them. A screen wired to the
  integrated chip gets VALORANT's frames copied over from the fast card; a port wired straight to the card skips
  that (`screens`).

Read-only extra: VALORANT's own "Limit FPS on Battery" switch (`EAresBoolSettingName::LimitFramerateOnBattery` in
RiotUserSettings.ini, seen in real files of release-13.10)."""

import ctypes
import json
import os
import uuid
import winreg
from dataclasses import dataclass

from . import pcinfo, riotsettings
from .paths import DATA_DIR, atomic_write_text, log

PLAY_FILE = DATA_DIR / "playmode.json"
BEST = "ded574b5-45a0-4f42-8737-46345c09c238"          # "Best performance" on Windows' power mode slider
FAST_PLANS = ("8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c", "e9a42b02-d5df-448d-aa00-03f14749eb61")
LOW_BATTERY = 20                                        # percent; Windows' battery saver starts here by default
BATTERY_KEY = riotsettings.BOOL + "LimitFramerateOnBattery"
WHERE_BATTERY_LIMIT = "Settings → Video → General → Limit FPS on Battery"


# ---- power source -----------------------------------------------------------

@dataclass
class Power:
    laptop: bool = False        # has a battery
    on_battery: bool = False
    percent: int = None
    minutes: int = None         # Windows' estimate of the time left on battery; None when it has none
    saver: bool = False         # Windows battery saver is on


def power():
    """The power source right now (one cheap Windows call, no cache)."""
    s = pcinfo.SYSTEM_POWER_STATUS()
    try:
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)):
            return Power()
    except (OSError, AttributeError):
        return Power()
    laptop = s.BatteryFlag not in (128, 255)
    on_battery = laptop and s.ACLineStatus == 0
    seconds = s.BatteryLifeTime
    return Power(laptop, on_battery, s.BatteryLifePercent if s.BatteryLifePercent <= 100 else None,
                 seconds // 60 if on_battery and 0 < seconds < 0x7FFFFFFF else None,
                 laptop and s.SystemStatusFlag == 1)


def time_left(minutes):
    """'about 1 h 20 min' / 'about 25 min'; '' when Windows has no estimate."""
    if not minutes or minutes <= 0:
        return ""
    if minutes < 60:
        return f"about {minutes} min"
    hours, rest = divmod(int(minutes), 60)
    rest -= rest % 5
    return f"about {hours} h" + (f" {rest} min" if rest else "")


def battery_text(p):
    """One line for the page: 'Plugged in · battery 87%'."""
    if not p.laptop:
        return "Desktop PC — always on mains power"
    pct = f"{p.percent}%" if p.percent is not None else "level unknown"
    if not p.on_battery:
        return f"Plugged in · battery {pct}"
    left = time_left(p.minutes)
    return f"On battery · {pct}" + (f" · {left} left" if left else "")


# ---- Windows power mode -----------------------------------------------------

class _GUID(ctypes.Structure):
    _fields_ = [("raw", ctypes.c_ubyte * 16)]


def overlay_get():
    """The power mode of the power source in use, as a GUID string."""
    g = _GUID()
    try:
        rc = ctypes.windll.powrprof.PowerGetActualOverlayScheme(ctypes.byref(g))
    except (OSError, AttributeError) as exc:
        raise OSError("this version of Windows has no power mode slider") from exc
    if rc != 0:
        raise OSError("Windows didn't say which power mode is on")
    return str(uuid.UUID(bytes_le=bytes(g.raw)))


def overlay_set(text):
    g = _GUID.from_buffer_copy(uuid.UUID(text).bytes_le)
    try:
        fn = ctypes.windll.powrprof.PowerSetActiveOverlayScheme
    except (OSError, AttributeError) as exc:
        raise OSError("this version of Windows has no power mode slider") from exc
    fn.argtypes = [_GUID]
    if fn(g) != 0:
        raise OSError("Windows didn't accept the power mode")


def mode_name(guid):
    return pcinfo.POWER_MODES.get((guid or "").lower(), "your own mode")


def fast_plan():
    """True on the High / Ultimate performance plans: they have no slider and already run at full speed."""
    try:
        plan = pcinfo.reg_get(winreg.HKEY_LOCAL_MACHINE, pcinfo.POWER_KEY, "ActivePowerScheme")
    except OSError:
        return False
    return (plan or "").lower() in FAST_PLANS


def read_saved(path=None):
    try:
        data = json.loads((path or PLAY_FILE).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        log.warning("playmode.json unreadable: %s", exc)
        return {}
    if not isinstance(data, dict) or not isinstance(data.get("ac"), str):
        return {}
    try:
        uuid.UUID(data["ac"])
    except ValueError:
        return {}
    return data


def _write_saved(data, path=None):
    atomic_write_text(path or PLAY_FILE, json.dumps(data, indent=2))


def _clear_saved(path=None):
    try:
        (path or PLAY_FILE).unlink()
    except FileNotFoundError:
        pass
    except OSError as exc:
        log.warning("Couldn't remove playmode.json: %s", exc)


class PlayMode:
    """Raises Windows' power mode while the game runs and puts the player's own mode back afterwards.

    `tick(want)` is called every couple of seconds: want = the feature is on and the game is running. It returns
    "raised", "restored", "failed" or None (nothing happened)."""

    def __init__(self, get=overlay_get, put=overlay_set, power=power, fast=fast_plan, path=None):
        self._get, self._put, self._power, self._fast, self._path = get, put, power, fast, path
        self.saved = read_saved(path)       # {"ac": mode before, "owner": pid} while raised
        if "ac" in self.saved and self.saved.get("owner") != os.getpid():
            # Taken over from a copy that ended: this copy's guard process must be the one that puts it back.
            self.saved["owner"] = os.getpid()
            try:
                _write_saved(self.saved, path)
            except OSError as exc:
                log.warning("Couldn't take over playmode.json: %s", exc)
        self.failed = None                  # why raising didn't work; cleared when the player flips the switch
        self.why_not = ""                   # why nothing needed raising ("already", "battery", "plan")
        self._warned = False

    @property
    def active(self):
        """The power mode is raised (or still waiting to be put back)."""
        return "ac" in self.saved

    @property
    def previous(self):
        return self.saved.get("ac")

    def tick(self, want):
        p = self._power()
        if want:
            if self.active or self.failed:
                return None
            if p.on_battery:
                self.why_not = "battery"            # battery values are never changed
                return None
            if self._fast():
                self.why_not = "plan"
                return None
            try:
                current = self._get().lower()
                if current == BEST:
                    self.why_not = "already"
                    return None
                self.saved = {"ac": current, "owner": os.getpid()}
                _write_saved(self.saved, self._path)          # before the change: a crash can always be undone
                self._put(BEST)
            except OSError as exc:
                self.failed = str(exc)
                self.saved = {}
                _clear_saved(self._path)
                log.warning("Play Mode: couldn't raise the power mode: %s", exc)
                return "failed"
            self.why_not = ""
            log.info("Play Mode: power mode %s -> Best performance", mode_name(current))
            return "raised"
        if not self.active or p.on_battery:
            return None                              # the plugged-in mode can only be set while plugged in
        return self.restore()

    def restore(self):
        """Put the mode from before back - unless the player picked another one meanwhile."""
        previous = self.saved["ac"]
        try:
            if self._get().lower() == BEST:
                self._put(previous)
                log.info("Play Mode: power mode back to %s", mode_name(previous))
            else:
                log.info("Play Mode: the power mode was changed by hand; left alone")
        except OSError as exc:
            if not self._warned:
                self._warned = True
                log.warning("Play Mode: couldn't put the power mode back (%s); trying again", exc)
            return None
        self._warned = False
        self.saved = {}
        _clear_saved(self._path)
        return "restored"


def restore_saved(only_owner=None, get=overlay_get, put=overlay_set, power=power, path=None):
    """Put back the mode stored in playmode.json (the guard process, after TrueStretch died). True when done."""
    saved = read_saved(path)
    if not saved or (only_owner is not None and saved.get("owner") != only_owner):
        return False
    if power().on_battery:
        return False                                 # waits for the charger; TrueStretch does it at its next start
    if get().lower() == BEST:
        put(saved["ac"])
    _clear_saved(path)
    return True


# ---- battery warnings -------------------------------------------------------

class BatteryWatch:
    """Turns power readings into the few sentences worth showing a player while the game runs. Each is said once:
    started on battery, charger pulled, charger back, battery low (once per time on battery)."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.was_battery = None       # None = no reading yet in this game session
        self.low_told = False
        self.saver_told = False

    def events(self, p, running, game="VALORANT"):
        """[(level, text)] for this reading."""
        if not running or not p.laptop:
            self.reset()
            return []
        out = []
        pct = f" ({p.percent}%)" if p.percent is not None else ""
        if self.was_battery is None:
            if p.on_battery:
                out.append(("warning", f"{game} is starting on battery{pct}. Plug in your charger: on battery your "
                                       "laptop holds back its processor and graphics card, which costs a lot of "
                                       "FPS."))
        elif p.on_battery and not self.was_battery:
            out.append(("warning", f"Charger unplugged{pct} — {game} runs slower on battery. Plug it back in to get "
                                   "your FPS back."))
        elif self.was_battery and not p.on_battery:
            out.append(("success", "Charger connected — your laptop is back at full speed."))
            self.low_told = self.saver_told = False
        self.was_battery = p.on_battery
        if p.on_battery:
            low = p.percent is not None and p.percent <= LOW_BATTERY
            if low and not self.low_told:
                self.low_told = True
                self.saver_told = self.saver_told or p.saver
                left = time_left(p.minutes)
                out.append(("warning", f"Battery at {p.percent}%" + (f" ({left} left)" if left else "") + " — plug "
                            "in before the next round." + (" Windows' battery saver is on now and slows the "
                                                           "laptop down further." if p.saver else "")))
            elif p.saver and not self.saver_told:
                self.saver_told = True
                out.append(("warning", "Windows' battery saver is on — it slows the laptop down to save power. Plug "
                                       "in your charger for full speed."))
        return out


# ---- which graphics chip each screen is wired to ----------------------------

@dataclass
class ScreenNote:
    device: str
    title: str
    gpu: str
    built_in: bool
    level: str            # good | info | warn
    headline: str
    detail: str
    plays: bool = False   # VALORANT plays on this screen
    faster: bool = False  # wired to the fast card while the game's screen isn't: worth switching to
    wiring: str = ""      # the level of the connection alone (level also counts a screen below its full Hz)
    hz: int = None        # what the screen runs at now
    max_hz: int = None    # what it can do at its own resolution
    smoother: bool = False   # clearly more Hz than the game's screen: worth switching to


def fast_vendors(gpus):
    """Vendors of the dedicated card(s) when the PC has an integrated chip next to one; empty when it has a single
    card or the two can't be told apart."""
    vendors = {g.vendor for g in gpus}
    if "nvidia" in vendors and len(vendors) > 1:
        return {"nvidia"}
    if "amd" in vendors and "intel" in vendors:
        return {"amd"}
    return set()


def _short(gpu):
    """'NVIDIA GeForce RTX 4060 Laptop GPU' -> 'NVIDIA GeForce RTX 4060'."""
    return gpu.replace(" Laptop GPU", "").strip() or "graphics card"


SMOOTHER_HZ = 20          # a second screen needs this many Hz more before moving the game there is worth a line
STILL_OTHER = " If VALORANT still opens on the other one, make this your main display in Windows."


def screens(displays, gpus, game_device=None, laptop=True, rates=None):
    """One note per screen: which graphics chip drives it, how many Hz it runs at (`rates`: {device: (now, most)})
    and whether the game is on the right one. [] when there is nothing to choose: one screen on one graphics card."""
    fast = fast_vendors(gpus)
    rates = rates or {}
    if not displays or (not fast and (len(displays) < 2 or not rates)):
        return []
    card = next((g.name for g in gpus if g.vendor in fast), "graphics card")
    card = _short(card)
    notes = []
    for d in displays:
        on_card = d.vendor in fast
        plays = bool(game_device) and d.device == game_device
        chip = _short(d.gpu)
        if not fast:
            level, head = "good", ""
            detail = "Your PC has one graphics card, so every port is equally fast."
        elif on_card and d.built_in:
            level, head = "good", f"Wired straight to the {card}"
            detail = "The fastest way: every frame goes from the graphics card directly to the screen."
        elif on_card:
            level, head = "good", f"Plugged into a port wired straight to the {card}"
            detail = "The fastest way: every frame goes from the graphics card directly to this screen."
        elif d.built_in:
            level, head = "info", f"Runs through the {chip}"
            detail = (f"Normal for laptops: VALORANT still renders on the {card}. The finished picture takes a short "
                      "detour through the built-in chip; Play stretched sets the graphics card for you.")
        elif not laptop:
            level, head = "warn", f"Plugged into the motherboard, not into the {card}"
            detail = (f"This screen runs on the {chip} built into the processor, so VALORANT's frames are copied "
                      f"over from the {card} — or the game runs on the slow chip altogether. Move the cable to a "
                      "port on the graphics card itself (the row of ports lower down on the back of the PC): this "
                      "line turns green and the FPS go up.")
        else:
            level, head = "warn", f"Plugged into a port that runs through the {chip}"
            detail = (f"Every frame is copied from the {card} to the built-in chip first, which can cost FPS and "
                      "adds a little delay. Try your laptop's other video port (HDMI, USB-C or DisplayPort): when "
                      "it is wired to the graphics card, this line turns green.")
        note = ScreenNote(d.device, d.title, d.gpu, d.built_in, level, head, detail, plays, wiring=level)
        note.hz, note.max_hz = rates.get(d.device, (None, None))
        if note.hz and note.max_hz and note.hz < note.max_hz - 1:
            note.headline = f"{note.hz} Hz now, can do {note.max_hz} Hz" + (f"  ·  {head}" if head else "")
            if plays and level != "warn":
                note.level = "warn"
                note.detail = f"Performance › Optimize switches it to {note.max_hz} Hz for you."
        elif note.hz:
            note.headline = f"{note.hz} Hz" + (f"  ·  {head}" if head else "")
        notes.append(note)
    playing = next((n for n in notes if n.plays), None)
    most = (playing.max_hz or 0) if playing else 0
    if playing and most:
        for n in notes:
            if not n.plays and (n.max_hz or 0) >= most + SMOOTHER_HZ:
                n.smoother = True
                n.detail = (f"Smoother than {playing.title}: up to {n.max_hz} pictures per second instead of {most}."
                            + STILL_OTHER)
    if playing and fast and not next(d for d in displays if d.device == playing.device).vendor in fast:
        for n in notes:
            # not when it would cost the player Hz: 60 Hz on the fast port is no gain over a 144 Hz laptop screen
            if n.level == "good" and not n.plays and not n.smoother and (n.max_hz or most) > most - SMOOTHER_HZ:
                n.faster = True
                n.detail = (f"VALORANT plays on {playing.title} now. This screen skips the detour through the "
                            "built-in chip — play here for the most FPS.")
    return notes


def screens_summary(notes):
    """(level, sentence) for the card's first line."""
    if not notes:
        return "good", ""
    playing = next((n for n in notes if n.plays), notes[0])
    if playing.wiring == "warn":
        return "warn", f"{playing.title} isn't connected to your graphics card directly."
    best = max((n for n in notes if n.smoother), key=lambda n: n.max_hz, default=None)
    if best:
        return "info", f"{best.title} is smoother ({best.max_hz} Hz) than the screen VALORANT plays on ({playing.max_hz} Hz)."
    if playing.hz and playing.max_hz and playing.hz < playing.max_hz - 1:
        return "warn", f"{playing.title} runs below its full speed."
    if any(n.faster for n in notes):
        return "info", "One of your screens is wired straight to the graphics card — VALORANT runs fastest there."
    if playing.level == "good" and not playing.headline.count("graphics") and playing.hz:
        return "good", f"VALORANT plays on your smoothest screen, {playing.title}."
    if playing.level == "good":
        return "good", f"{playing.title} is wired straight to your graphics card."
    return "info", f"{playing.title} runs through the built-in chip, as on most laptops."


# ---- VALORANT's own battery limit (read-only) --------------------------------

def battery_limit(riot_path):
    """VALORANT's 'Limit FPS on Battery': True, False, or None when the account never touched it / no file."""
    return riotsettings._bool(riotsettings.read(riot_path, [BATTERY_KEY]).get(BATTERY_KEY))
