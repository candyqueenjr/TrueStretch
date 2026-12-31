"""Aim settings per VALORANT account: sensitivity, scoped multipliers, crosshair and 3D sound, side by side.

Read-only. VALORANT keeps these in the Riot account and leaves a copy per account on the PC
(`…\\Saved\\Config\\<account>\\Windows\\RiotUserSettings.ini`, see riotsettings.py) - the copy is as of the last
time that account played here. Writing it would be overwritten by the cloud copy, so TrueStretch shows the numbers,
says which account is the odd one out and what to type in the game.

Key names were read from real files of several accounts (release-13.10): `MouseSensitivity`, `MouseSensitivityADS`,
`MouseSensitivityZoomed`, `EnableHRTF`, and `SavedCrosshairProfileData` (a JSON document inside a quoted string:
`currentProfile` + `profiles[]`, each with `primary` → colour, outline, centre dot, `innerLines`, `outerLines`).
A missing key means the game default, which is shown as such instead of guessing a number.

Turn distance: VALORANT turns 0.07° per mouse count at sensitivity 1, so a full turn takes 360 / (0.07 × sens)
counts, and counts / DPI inches. The other games' degrees per count: Counter-Strike 2 and Apex Legends 0.022
(Source `m_yaw`), Overwatch 2 0.0066."""

import json
from dataclasses import dataclass
from pathlib import Path

from . import riotsettings
from .riotsettings import BOOL, FLOAT

STRING = "EAresStringSettingName::"
KEYS = [FLOAT + "MouseSensitivity", FLOAT + "MouseSensitivityADS", FLOAT + "MouseSensitivityZoomed",
        BOOL + "EnableHRTF", STRING + "SavedCrosshairProfileData", BOOL + "RawInputBufferEnabled"]
GAMES = [("valorant", "VALORANT", 0.07), ("cs2", "Counter-Strike 2", 0.022), ("apex", "Apex Legends", 0.022),
         ("overwatch", "Overwatch 2", 0.0066)]
YAW = {key: yaw for key, _, yaw in GAMES}
DEFAULT_DPI, MIN_DPI, MAX_DPI = 800, 100, 32000
SAME = 0.005                                  # sensitivities within half a percent count as the same
WHERE_MOUSE, WHERE_AUDIO = "Settings → General → Mouse", "Settings → Audio → Sounds"


@dataclass(frozen=True)
class Lines:
    show: bool = False
    thickness: float = 2
    length: float = 6
    length_vertical: float = 6
    offset: float = 3
    opacity: float = 1.0


@dataclass(frozen=True)
class Crosshair:
    """What the game draws while standing still (firing and movement spread are left out)."""
    name: str = ""
    color: tuple = (255, 255, 255)
    outline: bool = True
    outline_thickness: float = 1
    outline_opacity: float = 0.5
    dot: bool = False
    dot_size: float = 2
    dot_opacity: float = 1.0
    inner: Lines = Lines(show=True, opacity=0.8)
    outer: Lines = Lines(show=True, thickness=2, length=2, length_vertical=2, offset=10, opacity=0.35)
    hidden: bool = False

    def shape(self):
        """Everything except the name: two accounts with the same shape see the same crosshair."""
        return (self.color, self.outline, self.outline_thickness, round(self.outline_opacity, 2), self.dot,
                self.dot_size, round(self.dot_opacity, 2), self._lines(self.inner), self._lines(self.outer),
                self.hidden)

    @staticmethod
    def _lines(lines):
        if not lines.show or lines.opacity <= 0.01 or (lines.length <= 0 and lines.length_vertical <= 0):
            return None                                     # invisible lines: their other numbers don't matter
        return (lines.thickness, lines.length, lines.length_vertical, lines.offset, round(lines.opacity, 2))

    def extent(self):
        """Pixels from the centre to the farthest thing drawn (for scaling a preview)."""
        reach = [self.dot_size / 2 if self.dot else 0]
        for lines in (self.inner, self.outer):
            if self._lines(lines):
                reach.append(lines.offset + max(lines.length, lines.length_vertical))
        return max(reach) + (self.outline_thickness if self.outline else 0)


@dataclass
class Aim:
    """One account's aim settings. None = not stored on this PC (the game default applies)."""
    key: str = ""
    name: str = ""
    sens: float = None
    ads: float = None
    zoomed: float = None
    hrtf: bool = None
    crosshair: Crosshair = None
    profiles: int = 0
    last_signed_in: bool = False
    found: bool = True                 # False: this account has no settings copy on the PC yet
    raw_buffer: bool = None            # Raw Input Buffer (mouse.py); None = never changed = off


def _f(value, default=None):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if number == number and abs(number) != float("inf") else default


def _lines(data, fallback):
    if not isinstance(data, dict):
        return fallback
    return Lines(show=bool(data.get("bShowLines", fallback.show)),
                 thickness=_f(data.get("lineThickness"), fallback.thickness),
                 length=_f(data.get("lineLength"), fallback.length),
                 length_vertical=_f(data.get("lineLengthVertical"), _f(data.get("lineLength"), fallback.length)),
                 offset=_f(data.get("lineOffset"), fallback.offset),
                 opacity=_f(data.get("opacity"), fallback.opacity))


def _color(data, fallback):
    if not isinstance(data, dict):
        return fallback
    return tuple(int(max(0, min(255, _f(data.get(c), 255)))) for c in "rgb")


def parse_crosshairs(raw):
    """(current Crosshair or None, number of saved profiles) from the SavedCrosshairProfileData value. The value is
    a JSON document wrapped in a quoted, backslash-escaped string. Anything unreadable gives (None, 0)."""
    if not raw:
        return None, 0
    text = raw.strip()
    try:
        if text.startswith('"'):
            try:
                text = json.loads(text)                     # proper string literal → the inner document
            except ValueError:
                text = text.strip('"').replace('\\"', '"')
        data = json.loads(text) if isinstance(text, str) else text
        profiles = data.get("profiles") or []
        index = int(data.get("currentProfile", 0))
        profile = profiles[index if 0 <= index < len(profiles) else 0]
        primary = profile.get("primary") or {}
    except (ValueError, TypeError, AttributeError, IndexError, KeyError):
        return None, 0
    base = Crosshair()
    custom = bool(primary.get("bUseCustomColor"))
    return Crosshair(
        name=str(profile.get("profileName") or "").strip()[:40],
        color=_color(primary.get("colorCustom" if custom else "color"), base.color),
        outline=bool(primary.get("bHasOutline", base.outline)),
        outline_thickness=_f(primary.get("outlineThickness"), base.outline_thickness),
        outline_opacity=_f(primary.get("outlineOpacity"), base.outline_opacity),
        dot=bool(primary.get("bDisplayCenterDot", base.dot)),
        dot_size=_f(primary.get("centerDotSize"), base.dot_size),
        dot_opacity=_f(primary.get("centerDotOpacity"), base.dot_opacity),
        inner=_lines(primary.get("innerLines"), base.inner),
        outer=_lines(primary.get("outerLines"), base.outer),
        hidden=bool(primary.get("bHideCrosshair", False))), len(profiles)


def read(path, key="", name="", last_signed_in=False):
    """One account's Aim from its RiotUserSettings.ini; `found` is False when there is no such file."""
    values = riotsettings.read(path, KEYS)
    try:
        found = bool(path) and Path(path).is_file()
    except OSError:
        found = False
    crosshair, count = parse_crosshairs(values.get(KEYS[4]))
    positive = lambda v: v if v is not None and v > 0 else None            # noqa: E731
    return Aim(key=key, name=name, sens=positive(_f(values.get(KEYS[0]))), ads=positive(_f(values.get(KEYS[1]))),
               zoomed=positive(_f(values.get(KEYS[2]))), hrtf=riotsettings._bool(values.get(KEYS[3])),
               crosshair=crosshair, profiles=count, last_signed_in=last_signed_in, found=found,
               raw_buffer=riotsettings._bool(values.get(KEYS[5])))


# ---- numbers ---------------------------------------------------------------------------------------------------

def fmt(value, places=3):
    """0.300000012 → '0.3', 1.00122 → '1.001', 3.0 → '3', 280 with no decimals → '280'."""
    text = f"{value:.{places}f}"
    if "." in text:                                 # never strip the zeros of a whole number (280 stays 280)
        text = text.rstrip("0").rstrip(".")
    return text if text not in ("", "-0") else "0"


def clamp_dpi(dpi):
    try:
        return int(max(MIN_DPI, min(MAX_DPI, int(dpi))))
    except (TypeError, ValueError):
        return DEFAULT_DPI


def turn_cm(sens, dpi, game="valorant"):
    """Centimetres of mouse movement for a full 360° turn; None when it can't be worked out."""
    if not sens or sens <= 0 or not dpi or dpi <= 0:
        return None
    return 360.0 / (YAW[game] * sens) / dpi * 2.54


def edpi(sens, dpi):
    return sens * dpi if sens and dpi else None


def convert(value, source, target):
    """The sensitivity in `target` that turns exactly as far per mouse movement as `value` does in `source`."""
    if not value or value <= 0:
        return None
    return value * YAW[source] / YAW[target]


def same(a, b):
    """Two sensitivities that feel the same (within half a percent); two missing values are the same too."""
    if a is None or b is None:
        return a is b
    return abs(a - b) <= SAME * max(a, b)


def reference(aims):
    """The account the others are compared with: the one that signed in last, else the first with a sensitivity."""
    known = [a for a in aims if a.sens]
    return next((a for a in known if a.last_signed_in), known[0] if known else None)


@dataclass
class Finding:
    level: str          # "ok", "warning" or "info"
    title: str
    text: str = ""
    key: str = ""       # the one account this is about: the player can say it isn't theirs


def findings(aims, dpi=DEFAULT_DPI):
    """What a player should know after looking at all accounts together, most important first."""
    known = [a for a in aims if a.sens]
    ref = reference(aims)
    if ref is None or len(known) < 2:
        return []
    out = []
    for a in known:
        if a is ref or same(a.sens, ref.sens):
            continue
        ratio = a.sens / ref.sens
        faster = f"{fmt(ratio, 2)}× faster" if ratio > 1 else f"{fmt(1 / ratio, 2)}× slower"
        cm_a, cm_ref = turn_cm(a.sens, dpi), turn_cm(ref.sens, dpi)
        out.append(Finding("warning", f"{a.name} turns {faster} than {ref.name}",
                           f"To match, set Sensitivity: Aim to {fmt(ref.sens)} there (VALORANT → {WHERE_MOUSE}). "
                           f"A full turn then takes {fmt(cm_ref, 1)} cm of mouse movement, not {fmt(cm_a, 1)} cm.", a.key))
    for a in known:
        if a is ref or not same(a.sens, ref.sens):
            continue                                        # a different base sensitivity is already the headline
        if not same(a.zoomed, ref.zoomed) and (a.zoomed or ref.zoomed):
            out.append(Finding("warning", f"{a.name} is scoped differently from {ref.name}",
                               f"To match, set Scoped Sensitivity Multiplier to {_mult(ref.zoomed)} there, not "
                               f"{_mult(a.zoomed)} (VALORANT → {WHERE_MOUSE}).", a.key))
    on = [a.name for a in known if a.hrtf is True]
    off = [a.name for a in known if a.hrtf is False]
    if on and off:
        odd = [a.key for a in known if a is not ref and a.hrtf is (not ref.hrtf)] if ref.hrtf is not None else []
        out.append(Finding("warning", "3D sound isn't the same everywhere",
                           f"{_names(off)} {'plays' if len(off) == 1 else 'play'} without it, so footsteps sound "
                           f"different there. VALORANT → {WHERE_AUDIO} → Enable HRTF.", odd[0] if len(odd) == 1 else ""))
    shapes = {a.crosshair.shape() for a in known if a.crosshair}
    if len(shapes) > 1:
        out.append(Finding("info", "Your accounts use different crosshairs",
                           "To use one everywhere, export it in VALORANT → Settings → Crosshair and import it on the "
                           "other account."))
    if not any(f.level == "warning" for f in out):
        out.insert(0, Finding("ok", "Both accounts aim the same" if len(known) == 2 else f"All {len(known)} accounts aim the same",
                              f"Sensitivity {fmt(ref.sens)} everywhere"
                              + (f" - a full turn is {fmt(turn_cm(ref.sens, dpi), 1)} cm of mouse movement."
                                 if dpi else ".")))
    return out


def _mult(value):
    return f"×{fmt(value, 2)}" if value else "the game default"


def _names(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
