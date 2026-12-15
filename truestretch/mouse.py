"""Mouse check: how often the mouse reports to the PC (polling rate), measured while the player moves it, plus the
one VALORANT setting that depends on it (Raw Input Buffer).

How it measures: while the check window is open it registers for Windows Raw Input (usage page 1 / usage 2 = mouse,
`RegisterRawInputDevices`). Windows sends one WM_INPUT per report the mouse sends, without merging them like
WM_MOUSEMOVE does, so counting reports with movement per second while the mouse keeps moving gives the polling rate.
The busiest quarter-second slots count (a slow or paused hand gives fewer reports, never more), the result snaps to the rates
mice offer (125 … 8000 Hz) when it is within 15 %, and the registration is removed when the window closes.
Nothing is written anywhere except the result in TrueStretch's own settings.

Raw Input Buffer (VALORANT → Settings → General → Mouse): Riot's patch notes 3.07
(https://playvalorant.com/en-us/news/game-updates/valorant-patch-notes-3-07/) - "improves performance of input
device processing": a minor performance gain with identical input latency on standard gaming mice, a major gain with
8000 Hz mice, and 8000 Hz mice are supported with it on. Key `EAresBoolSettingName::RawInputBufferEnabled` in
RiotUserSettings.ini as seen in public configs (not on this PC's accounts: never changed there); a missing key =
the game default (off since it was added as a Beta setting)."""

import ctypes
import statistics
import sys
from ctypes import wintypes
from dataclasses import dataclass

from . import riotsettings
from .riotsettings import BOOL

RATES = (125, 250, 500, 1000, 2000, 4000, 8000)
SNAP = 0.15                     # a measured rate within 15 % of a standard one is that one
SLOT = 0.25                     # seconds per counting slot: long enough that reports Windows hands over in a
                                # burst (the window was busy drawing) still land in the slot they belong to
MIN_SLOTS = 4                   # 1 s of steady movement before a result counts
BUSY = 0.5                      # a slot counts when it has at least half the reports of the busiest one
HIGH = 4000                     # from here on Raw Input Buffer matters (Riot: major gain at 8000 Hz)
LOW = 500                       # below this a gaming mouse is usually set lower than it can do
KEY = BOOL + "RawInputBufferEnabled"
WHERE = "VALORANT → Settings → General → Mouse → Raw Input Buffer"


@dataclass
class Result:
    hz: int = 0                 # measured reports per second (0 = not enough movement yet)
    nominal: int = 0            # the standard rate it matches, 0 when it is between two
    slots: int = 0              # how many busy quarter-second slots the number comes from
    devices: int = 0            # how many different mice sent movement

    @property
    def ready(self):
        return self.hz > 0 and self.slots >= MIN_SLOTS

    @property
    def shown(self):
        return self.nominal or self.hz


def snap(hz):
    """The standard polling rate `hz` matches, or 0."""
    for rate in RATES:
        if abs(hz - rate) <= SNAP * rate:
            return rate
    return 0


class Sampler:
    """Collects (time, device, dx, dy) reports and works out the polling rate of the busiest mouse."""

    def __init__(self):
        self.times = {}         # device → [seconds]

    def add(self, t, device, dx, dy):
        if dx or dy:            # a report without movement (buttons, wheel) isn't a polling sample
            self.times.setdefault(device, []).append(t)

    def reset(self):
        self.times.clear()

    def result(self):
        if not self.times:
            return Result()
        times = max(self.times.values(), key=len)
        slots = {}
        for t in times:
            slots[int(t / SLOT)] = slots.get(int(t / SLOT), 0) + 1
        counts = sorted(slots.values(), reverse=True)
        busy = [c for c in counts if c >= BUSY * counts[0]]
        hz = round(statistics.median(busy) / SLOT) if busy else 0
        return Result(hz=hz, nominal=snap(hz), slots=len(busy), devices=len(self.times))


def raw_input_buffer(paths):
    """{path: True/False/None} Raw Input Buffer per account settings file (None = never changed = off)."""
    return {p: riotsettings._bool(riotsettings.read(p, [KEY]).get(KEY)) for p in paths}


@dataclass
class Advice:
    level: str                  # "ok", "warning" or "info"
    title: str
    text: str = ""


def advice(result, buffer_states=()):
    """What a player should do with the measured rate. `buffer_states` = Raw Input Buffer per account."""
    if not result.ready:
        return []
    rate = result.shown
    out = []
    states = list(buffer_states)
    off = [s for s in states if s is not True]
    if rate >= HIGH:
        if states and not off:
            out.append(Advice("ok", "Raw Input Buffer is on", f"Right for a {rate} Hz mouse."))
        else:
            out.append(Advice("warning", "Turn on Raw Input Buffer in VALORANT",
                              f"At {rate} Hz it saves a lot of processor time (Riot's own advice for 4000–8000 Hz "
                              f"mice). {WHERE}."))
    elif rate < LOW:
        out.append(Advice("info", f"{rate} Hz is on the slow side",
                          "Most gaming mice can report 1000 times a second: look for \"polling rate\" or "
                          "\"report rate\" in your mouse's own app. Office mice stay at 125 Hz - that's normal."))
    else:
        out.append(Advice("ok", f"{rate} Hz is a good polling rate",
                          "Raw Input Buffer is optional at this rate (a small gain, same input delay)."))
    if result.devices > 1:
        out.append(Advice("info", "More than one mouse moved",
                          "The number is for the one that moved most. Move only your gaming mouse for an exact "
                          "result."))
    return out


def account_advice(hz, aims):
    """The Aim tab's line after a mouse check: which accounts should turn on Raw Input Buffer (None = nothing)."""
    if not hz or hz < HIGH:
        return None
    names = [a.name for a in aims if a.found and a.raw_buffer is not True]
    if not names:
        return None
    who = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
    return Advice("warning", "Turn on Raw Input Buffer",
                  f"Your mouse reports {hz} times a second. Turn it on for {who}: {WHERE}.")


# ---- Windows Raw Input -----------------------------------------------------------------------------------------

WM_INPUT = 0x00FF
RID_INPUT = 0x10000003
RIM_TYPEMOUSE = 0
RIDEV_REMOVE = 0x00000001


class RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [("usUsagePage", wintypes.USHORT), ("usUsage", wintypes.USHORT), ("dwFlags", wintypes.DWORD),
                ("hwndTarget", wintypes.HWND)]


class RAWINPUTHEADER(ctypes.Structure):
    _fields_ = [("dwType", wintypes.DWORD), ("dwSize", wintypes.DWORD), ("hDevice", wintypes.HANDLE),
                ("wParam", wintypes.WPARAM)]


class RAWMOUSE(ctypes.Structure):
    # usFlags, then a ULONG-aligned union {ulButtons | usButtonFlags + usButtonData}: 2 bytes of padding first
    _fields_ = [("usFlags", wintypes.USHORT), ("_pad", wintypes.USHORT), ("usButtonFlags", wintypes.USHORT),
                ("usButtonData", wintypes.USHORT), ("ulRawButtons", wintypes.ULONG), ("lLastX", wintypes.LONG),
                ("lLastY", wintypes.LONG), ("ulExtraInformation", wintypes.ULONG)]


class RAWINPUT(ctypes.Structure):
    _fields_ = [("header", RAWINPUTHEADER), ("mouse", RAWMOUSE)]


def _user32():
    if sys.platform != "win32":
        return None
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.RegisterRawInputDevices.argtypes = [ctypes.POINTER(RAWINPUTDEVICE), wintypes.UINT, wintypes.UINT]
    user32.RegisterRawInputDevices.restype = wintypes.BOOL
    user32.GetRawInputData.argtypes = [wintypes.HANDLE, wintypes.UINT, ctypes.c_void_p, ctypes.POINTER(wintypes.UINT),
                                       wintypes.UINT]
    user32.GetRawInputData.restype = wintypes.UINT
    return user32


def register(hwnd):
    """Start receiving WM_INPUT for mice in window `hwnd`. False when Windows refuses (the check then says so)."""
    user32 = _user32()
    if user32 is None:
        return False
    dev = RAWINPUTDEVICE(1, 2, 0, wintypes.HWND(int(hwnd)))
    return bool(user32.RegisterRawInputDevices(ctypes.byref(dev), 1, ctypes.sizeof(dev)))


def unregister():
    user32 = _user32()
    if user32 is None:
        return False
    dev = RAWINPUTDEVICE(1, 2, RIDEV_REMOVE, None)
    return bool(user32.RegisterRawInputDevices(ctypes.byref(dev), 1, ctypes.sizeof(dev)))


def read_input(lparam):
    """(device, dx, dy) of a WM_INPUT mouse report, None for anything else."""
    user32 = _user32()
    if user32 is None:
        return None
    data = RAWINPUT()
    size = wintypes.UINT(ctypes.sizeof(data))
    got = user32.GetRawInputData(wintypes.HANDLE(lparam), RID_INPUT, ctypes.byref(data), ctypes.byref(size),
                                 ctypes.sizeof(RAWINPUTHEADER))
    if got in (0, 0xFFFFFFFF) or data.header.dwType != RIM_TYPEMOUSE:
        return None
    return data.header.hDevice or 0, data.mouse.lLastX, data.mouse.lLastY
