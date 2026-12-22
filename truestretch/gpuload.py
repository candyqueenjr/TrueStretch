"""What other programs take from the graphics card while you play.

A video on the second screen, a chat app or a recorder shares the graphics card with VALORANT, and nothing in the game
shows it. Windows counts the work of every program per part of the card (the numbers behind Task Manager's GPU column,
`\\GPU Engine(*)\\Utilization Percentage`); this module reads them through Windows' performance counters (pdh.dll).

* `snapshot()` - about a second of measuring, for "right now".
* `Recorder` - while a match runs, one reading every 20 seconds in its own thread. Windows averages the time between
  two readings by itself, so the result covers the whole match and costs about a millisecond per reading.

Read-only, no administrator rights, nothing of the game is opened. The result stays in memory: nothing is saved."""

import ctypes
import os
import re
import threading
import time
import winreg
from ctypes import wintypes
from dataclasses import dataclass, field

from .paths import log
from .system import process_names

COUNTER = r"\GPU Engine(*)\Utilization Percentage"
INSTANCE = re.compile(r"pid_(\d+)_luid_(0x[0-9a-f]+_0x[0-9a-f]+)_phys_(\d+)_eng_(\d+)_engtype_(.*)", re.I)
SAMPLE_S = 20.0             # one reading per this many seconds during a match
MIN_MATCH_S = 60.0          # shorter than this says nothing about a match
NOTICE = 1.0                # percent: below this a program isn't worth a line
HEAVY = 10.0                # percent: together at least this much = worth doing something about it

# Windows itself, the game and its launcher helpers, TrueStretch: never "another program"
IGNORED = {"dwm.exe", "csrss.exe", "system", "", "truestretch.exe", "valorant-win64-shipping.exe", "valorant.exe",
           "vgc.exe", "vgtray.exe", "riotclientservices.exe", "riotclientux.exe", "riotclientuxrender.exe",
           "riot client.exe", "riotclientcrashhandler.exe"}
NAMES = {"chrome.exe": "Google Chrome", "msedge.exe": "Microsoft Edge", "firefox.exe": "Firefox", "opera.exe": "Opera",
         "brave.exe": "Brave", "vivaldi.exe": "Vivaldi", "discord.exe": "Discord", "obs64.exe": "OBS Studio",
         "spotify.exe": "Spotify", "steamwebhelper.exe": "Steam", "steam.exe": "Steam",
         "wallpaper64.exe": "Wallpaper Engine", "wallpaper32.exe": "Wallpaper Engine", "explorer.exe": "Windows Explorer",
         "msedgewebview2.exe": "A Windows web window", "nvcontainer.exe": "NVIDIA overlay",
         "nvidia overlay.exe": "NVIDIA overlay", "nvidia share.exe": "NVIDIA overlay", "vlc.exe": "VLC",
         "medal.exe": "Medal", "outplayed.exe": "Outplayed", "epicgameslauncher.exe": "Epic Games Launcher",
         "ms-teams.exe": "Microsoft Teams", "telegram.exe": "Telegram", "whatsapp.exe": "WhatsApp",
         "searchhost.exe": "Windows Search", "textinputhost.exe": "Windows", "shellexperiencehost.exe": "Windows",
         "startmenuexperiencehost.exe": "Windows", "claude.exe": "Claude"}
WINDOWS = {"Windows", "Windows Explorer", "Windows Search", "A Windows web window"}      # nothing a player should close
BROWSERS = {"Google Chrome", "Microsoft Edge", "Firefox", "Opera", "Brave", "Vivaldi"}


@dataclass
class App:
    name: str
    share: float                # percent of the card's drawing time (the part VALORANT needs)
    video: float = 0.0          # percent of the video player part (doesn't slow the game down much)
    recording: float = 0.0      # percent of the video recorder part
    screens: tuple = ()         # DISPLAYn names its windows are on


@dataclass
class Load:
    apps: list = field(default_factory=list)     # biggest first
    seconds: float = 0.0
    match: bool = False                          # measured during a match (else: just now)

    @property
    def total(self):
        return min(100.0, sum(a.share for a in self.apps))

    @property
    def heavy(self):
        return self.total >= HEAVY


# ---- words ---------------------------------------------------------------------------------------------------------

def percent(value):
    value = min(100.0, value)
    return "under 1%" if value < 1 else f"{value:.0f}%"


def title(load):
    if not load.apps:
        return ("Nothing else used your graphics card in your last match" if load.match
                else "Nothing else is using your graphics card")
    total = percent(sum(round(a.share) for a in load.apps) or load.total)      # what the lines below add up to
    return (f"Other programs took {total} of your graphics card in your last match" if load.match
            else f"Other programs take {total} of your graphics card right now")


def app_line(app, screen_titles=None):
    """'Google Chrome 12% · playing a video · on Example 27'."""
    parts = [f"{app.name} {percent(app.share)}"]
    if app.recording >= NOTICE:
        parts.append("recording or streaming")
    elif app.video >= NOTICE:
        parts.append("playing a video")
    where = [screen_titles[s] for s in app.screens if s in (screen_titles or {})]
    if len(screen_titles or {}) > 1 and len(where) == 1:
        parts.append(f"on {where[0]}")
    return " · ".join(parts)


def advice(load):
    """One sentence for the biggest program; "" while the load is too small to matter."""
    if not load.heavy:
        return ""
    top = next((a for a in load.apps if a.name not in WINDOWS), None)
    if top is None:
        return ""
    if top.recording >= NOTICE:
        return f"{top.name} is recording or streaming: turn that off when you don't need it."
    if top.name in BROWSERS:
        return ("Pause the video or close the busy tabs before you play." if top.video >= NOTICE
                else "Close the tabs you don't need before you play.")
    if top.name == "Discord":
        return "Turn off Hardware Acceleration in Discord's settings: it then leaves the graphics card to VALORANT."
    if top.name == "Wallpaper Engine":
        return "Set Wallpaper Engine to pause while you play."
    return f"Close {top.name} before you play if you don't need it."


# ---- turning Windows' rows into programs ---------------------------------------------------------------------------

def app_name(exe):
    exe = (exe or "").lower()
    if exe in NAMES:
        return NAMES[exe]
    stem = re.sub(r"\.exe$", "", exe)
    return stem[:1].upper() + stem[1:]


def _kind(engine):
    e = engine.lower().replace(" ", "")
    if "encode" in e:
        return "recording"
    if "decode" in e or "videoprocessing" in e:
        return "video"
    if e.startswith(("3d", "compute", "graphics", "highprioritycompute", "highpriority3d")):
        return "share"
    return None                                             # copying, security chips...: not the game's part


def game_card(rows, names, game_exes):
    """The graphics card the game draws on ({LUID}), or None when the game isn't drawing."""
    exes = {e.lower() for e in game_exes}
    best = {}
    for pid, luid, _node, engine, value in rows:
        if _kind(engine) == "share" and names.get(pid, "").lower() in exes:
            best[luid] = best.get(luid, 0.0) + value
    luid = max(best, key=best.get, default=None)
    return {luid} if luid and best[luid] >= NOTICE else None


def programs(rows, names, card=None, windows=None, own_pid=None, ignored=IGNORED):
    """[App] from (pid, luid, node, engine type, percent) rows: every process of a program together, on `card` (a set
    of LUIDs) if it is known. A card has several parts working side by side, so a program's share is its busiest part, not the sum."""
    work, screens = {}, {}
    for pid, luid, node, engine, value in rows:
        kind, exe = _kind(engine), names.get(pid, "").lower()
        if not kind or not exe or exe in ignored or pid == own_pid or (card and luid not in card):
            continue
        name = app_name(exe)
        nodes = work.setdefault(name, {}).setdefault(kind, {})
        nodes[(luid, node)] = nodes.get((luid, node), 0.0) + value
    for pid, device in (windows or {}).items():
        for d in device:
            screens.setdefault(app_name(names.get(pid, "")), set()).add(d)
    out = []
    for name, kinds in work.items():
        top = {k: min(100.0, max(v.values())) for k, v in kinds.items()}
        out.append(App(name, top.get("share", 0.0), top.get("video", 0.0), top.get("recording", 0.0),
                       tuple(sorted(screens.get(name, ())))))
    return sorted(out, key=lambda a: -a.share)


def worth_showing(apps):
    return [a for a in apps if a.share >= NOTICE or a.recording >= NOTICE]


# ---- Windows' performance counters ---------------------------------------------------------------------------------

class _VALUE(ctypes.Structure):
    _fields_ = [("CStatus", wintypes.DWORD), ("doubleValue", ctypes.c_double)]


class _ITEM(ctypes.Structure):
    _fields_ = [("szName", wintypes.LPWSTR), ("value", _VALUE)]


PDH_FMT_DOUBLE, PDH_MORE_DATA = 0x200, 0x800007D2


class Counter:
    """The GPU engine counter of every process. The first `read()` is always empty: a percentage needs two readings.
    Used by one thread only (the one that opened it)."""

    def __init__(self):
        self.pdh = ctypes.WinDLL("pdh")
        H, P = wintypes.HANDLE, ctypes.POINTER
        self.pdh.PdhOpenQueryW.argtypes = [wintypes.LPCWSTR, ctypes.c_size_t, P(H)]
        self.pdh.PdhAddEnglishCounterW.argtypes = [H, wintypes.LPCWSTR, ctypes.c_size_t, P(H)]
        self.pdh.PdhCollectQueryData.argtypes = [H]
        self.pdh.PdhGetFormattedCounterArrayW.argtypes = [H, wintypes.DWORD, P(wintypes.DWORD), P(wintypes.DWORD),
                                                          ctypes.c_void_p]
        self.pdh.PdhCloseQuery.argtypes = [H]
        for fn in ("PdhOpenQueryW", "PdhAddEnglishCounterW", "PdhCollectQueryData", "PdhGetFormattedCounterArrayW"):
            getattr(self.pdh, fn).restype = wintypes.DWORD
        self.query, self.counter = H(), H()
        self._first = True
        if self.pdh.PdhOpenQueryW(None, 0, ctypes.byref(self.query)):
            raise OSError("Windows' performance counters aren't available")
        rc = self.pdh.PdhAddEnglishCounterW(self.query, COUNTER, 0, ctypes.byref(self.counter))
        if rc:
            self.close()
            raise OSError(f"this Windows doesn't count graphics card use (0x{rc:08X})")

    def read(self):
        """[(pid, luid, node, engine type, percent)] since the previous read."""
        if self.pdh.PdhCollectQueryData(self.query):
            return []
        if self._first:
            self._first = False
            return []
        for _ in range(4):                                  # programs come and go between the two calls
            size, count = wintypes.DWORD(0), wintypes.DWORD(0)
            rc = self.pdh.PdhGetFormattedCounterArrayW(self.counter, PDH_FMT_DOUBLE, ctypes.byref(size),
                                                       ctypes.byref(count), None)
            if rc != PDH_MORE_DATA:
                return []
            size.value += 4096
            buf = ctypes.create_string_buffer(size.value)
            rc = self.pdh.PdhGetFormattedCounterArrayW(self.counter, PDH_FMT_DOUBLE, ctypes.byref(size),
                                                       ctypes.byref(count), buf)
            if rc == 0:
                items = ctypes.cast(buf, ctypes.POINTER(_ITEM))
                return parse([(items[i].szName, items[i].value.doubleValue) for i in range(count.value)
                              if items[i].value.CStatus in (0, 1)])
            if rc != PDH_MORE_DATA:
                return []
        return []

    def close(self):
        if self.query:
            self.pdh.PdhCloseQuery(self.query)
            self.query = None


def parse(items):
    rows = []
    for name, value in items:
        m = INSTANCE.match(name or "")
        if m and value > 0:
            rows.append((int(m[1]), m[2].lower(), f"{m[3]}.{m[4]}", m[5], float(value)))
    return rows


def card_luids():
    """{LUID as the counters write it: card name} of every graphics card, from Windows' DirectX records. Windows keeps
    records of earlier drivers too; those have no LUID (0) and are left out."""
    out = {}
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\DirectX") as root:
            for i in range(winreg.QueryInfoKey(root)[0]):
                try:
                    with winreg.OpenKey(root, winreg.EnumKey(root, i)) as key:
                        luid = int(winreg.QueryValueEx(key, "AdapterLuid")[0])
                        if luid:
                            out[f"0x{luid >> 32 & 0xFFFFFFFF:08x}_0x{luid & 0xFFFFFFFF:08x}"] = str(
                                winreg.QueryValueEx(key, "Description")[0])
                except (OSError, ValueError, TypeError):
                    continue
    except OSError:
        pass
    return out


def _plain(name):
    return re.sub(r"\((R|TM)\)|\s+", "", name or "", flags=re.I).lower()


def find_card(name, luids=None):
    """The LUIDs that belong to the graphics card with this name, or None when Windows doesn't say."""
    known = card_luids() if luids is None else luids
    return {luid for luid, desc in known.items() if name and _plain(desc) == _plain(name)} or None


# ---- which screen a program is on ----------------------------------------------------------------------------------

class _MONITORINFOEXW(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                ("dwFlags", wintypes.DWORD), ("szDevice", wintypes.WCHAR * 32)]


def window_screens():
    """{pid: {DISPLAYn, ...}} of the windows that can be seen (not minimized, not hidden)."""
    user32, dwm = ctypes.WinDLL("user32"), ctypes.WinDLL("dwmapi")
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = [proto, wintypes.LPARAM]
    for fn in ("IsWindowVisible", "IsIconic"):
        getattr(user32, fn).argtypes = [wintypes.HWND]
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    user32.MonitorFromWindow.restype = wintypes.HANDLE
    user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_MONITORINFOEXW)]
    dwm.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    found = {}

    def each(hwnd, _):
        rect, pid, cloaked = wintypes.RECT(), wintypes.DWORD(), wintypes.DWORD()
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return True
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        if rect.right - rect.left < 160 or rect.bottom - rect.top < 120:
            return True
        dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), 4)       # DWMWA_CLOAKED: on another desktop
        info = _MONITORINFOEXW()
        info.cbSize = ctypes.sizeof(info)
        monitor = user32.MonitorFromWindow(hwnd, 0)
        if not cloaked.value and monitor and user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            found.setdefault(pid.value, set()).add(info.szDevice)
        return True

    user32.EnumWindows(proto(each), 0)
    return found


# ---- measuring -----------------------------------------------------------------------------------------------------

def snapshot(card_name="", game_exes=(), seconds=1.0, counter=Counter, names=process_names, windows=window_screens,
             sleep=time.sleep):
    """What other programs take right now. Blocks for `seconds`: call it from a worker thread. Raises OSError."""
    c = counter()
    try:
        c.read()
        sleep(seconds)
        rows, who = c.read(), names()
    finally:
        c.close()
    card = game_card(rows, who, game_exes) or (find_card(card_name) if card_name else None)
    return Load(worth_showing(programs(rows, who, card, windows(), os.getpid())), seconds)


class Average:
    """The time-weighted average of several readings."""

    def __init__(self):
        self.seconds, self._sum, self._screens = 0.0, {}, {}

    def add(self, apps, seconds):
        self.seconds += seconds
        for a in apps:
            s = self._sum.setdefault(a.name, [0.0, 0.0, 0.0])
            for i, v in enumerate((a.share, a.video, a.recording)):
                s[i] += v * seconds
            if a.screens:
                self._screens[a.name] = a.screens

    def load(self):
        t = self.seconds or 1.0
        apps = [App(n, s[0] / t, s[1] / t, s[2] / t, self._screens.get(n, ())) for n, s in self._sum.items()]
        return Load(worth_showing(sorted(apps, key=lambda a: -a.share)), self.seconds, match=True)


class Recorder:
    """Measures one match in the background. `start()` when the map has loaded, `stop()` when it's over; `done(load)`
    is then called from the worker thread (not at all for a match that was too short to say something)."""

    def __init__(self, done, game_exes=(), sample_s=SAMPLE_S, min_s=MIN_MATCH_S, counter=Counter, names=process_names,
                 windows=window_screens, clock=time.monotonic):
        self.done, self.game_exes = done, tuple(game_exes)
        self.sample_s, self.min_s = sample_s, min_s
        self._counter, self._names, self._windows, self._clock = counter, names, windows, clock
        self._stop = self._thread = None

    @property
    def active(self):
        return self._thread is not None

    def start(self):
        if self.active:
            return
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(self._stop,), name="gpu-load", daemon=True)
        self._thread.start()

    def stop(self):
        """Ends the measurement without waiting for the thread."""
        if self.active:
            self._stop.set()
            self._thread = None

    def _run(self, stop):
        try:
            average, c = Average(), self._counter()
            try:
                c.read()
                last, over = self._clock(), False
                while not over:
                    over = stop.wait(self.sample_s)
                    now = self._clock()
                    if over and now - last < min(2.0, self.sample_s):
                        break                               # too short after the previous reading to mean anything
                    rows, who = c.read(), self._names()
                    card = game_card(rows, who, self.game_exes)
                    if card:                                # the game is drawing: this is a stretch of real playing
                        average.add(programs(rows, who, card, self._windows(), os.getpid()), now - last)
                    last = now
            finally:
                c.close()
            if average.seconds >= self.min_s:
                self.done(average.load())
        except Exception as exc:                            # a missing counter must never disturb a match
            log.info("Graphics card use of other programs not measured: %s", exc)
