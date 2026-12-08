"""Crash & error doctor (read-only): did VALORANT's recent sessions end normally, did it leave crash reports, and what
does an error code mean.

Nothing here changes the game, its files or Vanguard. Three sources:

* `%LOCALAPPDATA%\\VALORANT\\Saved\\Logs\\ShooterGame*.log` - every game session starts with
  `Log file open, 12/07/26 08:39:23` and, when the game shuts down normally, ends with
  `[...]Log file closed, 12/07/26 22:07:53` (checked on 6 real logs, 2026-12-08). A log without that last line
  belongs to a session that crashed, froze or was ended from outside (power loss, Task Manager). The current log of a
  running game is still open, so it is skipped then.
* `%LOCALAPPDATA%\\VALORANT\\Saved\\Crashes\\<folder>` - Unreal Engine's crash reports. Only the date and a short cause
  (from `<ErrorMessage>` in CrashContext.runtime-xml, when there is one) are shown; the raw text can hold paths and
  names, so it never leaves this module.
* `CODES` - Riot's own meanings and fixes, in plain words, from Riot's support pages (read 2026-12-08):
  support.riotgames.com/en-us/valorant/performance/error-codes-and-solutions-in-valorant (VAL / bare numbers) and
  support.riotgames.com/en-us/riot/performance/vanguard-error-codes (VAN, one article per code).
"""

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

VAL_GUIDE = "https://support.riotgames.com/en-us/valorant/performance/error-codes-and-solutions-in-valorant"
VAN_GUIDE = "https://support.riotgames.com/en-us/riot/performance/vanguard-error-codes"

_RESTART = "Close VALORANT and the Riot Client completely, then start them again."
_RESTART_PC = "Restart your PC, then start the Riot Client again."
_REINSTALL_VG = ("If it keeps happening: uninstall Riot Vanguard (Windows Settings › Apps), restart your PC and start "
                 "VALORANT — it installs Vanguard again.")
_STATUS = "If it keeps happening, check Riot's server status — it may be a problem on Riot's side."
_STARTUP = ("Something went wrong while VALORANT was starting", _RESTART + " " + _STATUS)
_STORE = ("VALORANT couldn't load what you own (agents, skins, wallet)", _RESTART + " " + _STATUS)
_CHAT = ("Chat or voice didn't start", _RESTART)
_CONN = ("Connection error", _RESTART)
_VM = ("VALORANT or Vanguard is running inside a virtual machine",
       "Riot doesn't allow that. Install VALORANT on a normal Windows installation instead.")
_HWID = ("Hardware ban", "Riot banned this PC's hardware, usually for about 4 months. Only Riot can help: send them "
                         "a support ticket.")

# (kind, code) -> (what it means, what to do). kind "VAL" also answers a bare number (Riot's list is "Code #").
CODES = {
    ("VAL", 0): _CONN, ("VAL", 1): _CONN, ("VAL", 38): _CONN,
    ("VAL", 4): ("Your Riot ID isn't valid", "Change your Riot ID in your Riot account settings, then sign in again."),
    ("VAL", 5): ("Your account was signed in somewhere else", "Sign out on every device, then sign in again here."),
    ("VAL", 6): ("Vanguard disconnected", _RESTART_PC + " " + _REINSTALL_VG),
    ("VAL", 7): ("Couldn't connect to Riot's session service",
                 "Your account may have a suspension — check your email from Riot. It can also be a problem on "
                 "Riot's side: check Riot's server status."),
    **{("VAL", n): ("A problem with the Riot Client", _RESTART) for n in range(8, 22)},
    ("VAL", 29): ("A network problem — usually a firewall blocking VALORANT",
                  "Allow VALORANT and the Riot Client through your firewall (Windows Security › Firewall & network "
                  "protection › Allow an app), and in any other security program you use."),
    ("VAL", 31): ("Couldn't get your player name", _RESTART),
    ("VAL", 33): ("The Riot Client was closed", "Start the Riot Client again, then VALORANT."),
    ("VAL", 39): ("The server is unavailable (maintenance)", "Wait and try again later."),
    ("VAL", 43): ("Something timed out", _RESTART),
    ("VAL", 44): ("Vanguard didn't start", _RESTART + " " + _REINSTALL_VG),
    ("VAL", 45): ("Vanguard needs a restart", _RESTART_PC + " " + _REINSTALL_VG),
    ("VAL", 46): ("Planned downtime", "Riot is working on its servers. Try again later."),
    ("VAL", 49): _CHAT, ("VAL", 50): _CHAT, ("VAL", 53): _CHAT,
    ("VAL", 51): ("Couldn't create a party", _RESTART),
    ("VAL", 52): ("Couldn't load the players' skill information", _RESTART + " " + _STATUS),
    ("VAL", 54): ("VALORANT couldn't load its content", _RESTART),
    **{("VAL", n): _STARTUP for n in (55, 56, 57, 58, 60, 63, 64, 65, 66)},
    ("VAL", 59): ("A problem with the login queue", _RESTART + " " + _STATUS),
    ("VAL", 61): ("You've been banned from VALORANT", "Only Riot can help: send them a support ticket."),
    ("VAL", 62): ("VALORANT couldn't reach its game servers", _RESTART + " Check your internet connection too."),
    ("VAL", 67): ("Friends and chat didn't load", _RESTART),
    **{("VAL", n): _STORE for n in (68, 69, 70)},
    ("VAL", -81): ("A service didn't start", _RESTART_PC + " If it keeps happening, uninstall Riot Vanguard and "
                                                           "VALORANT, then install both again."),
    ("VAL", 128): ("Connection error", _RESTART_PC + " If it keeps happening, uninstall Riot Vanguard and VALORANT, "
                                                     "then install both again."),
    ("VAL", 138): _VM,
    ("VAL", 152): _HWID,

    ("VAN", -1): ("Vanguard couldn't start, or a service it needs isn't available",
                  "Uninstall Riot Vanguard (Windows Settings › Apps), restart your PC and start VALORANT — it "
                  "installs Vanguard again."),
    ("VAN", -81): ("Vanguard has trouble starting or staying connected", _RESTART_PC + " " + _REINSTALL_VG),
    **{("VAN", n): ("Vanguard couldn't confirm your PC is ready to play, or hit a problem while starting",
                    _RESTART_PC + " " + _REINSTALL_VG) for n in (0, 6, 84)},
    ("VAN", 57): ("Vanguard isn't running", _RESTART_PC + " " + _REINSTALL_VG),
    ("VAN", 59): ("Vanguard hit a problem while talking to the Riot Client", _RESTART_PC + " " + _REINSTALL_VG),
    ("VAN", 68): ("Vanguard lost its connection while the game was running",
                  _RESTART + " Check your internet connection too."),
    ("VAN", 128): ("Vanguard couldn't finish one of its startup checks", _RESTART_PC + " " + _REINSTALL_VG),
    ("VAN", 138): _VM,
    ("VAN", 152): _HWID,
    ("VAN", 185): ("A connection problem between VALORANT, the Riot Client and Vanguard",
                   "Sign out on your other devices, close the Riot Client completely (it may have been open for "
                   "days) and restart your PC."),
    ("VAN", 1067): ("Vanguard hit an unexpected problem while starting", _RESTART_PC + " " + _REINSTALL_VG),
    ("VAN", 9001): ("TPM 2.0 is off",
                    "Vanguard needs TPM 2.0. Turn it on in your PC's BIOS/UEFI settings (often called fTPM, PTT or "
                    "Security Device) — Riot's guide shows how. The checks at the top of My PC show whether it's on."),
    ("VAN", 9002): ("Windows Exploit Protection is off",
                    "Turn it back on: Windows Security › App & browser control › Exploit protection settings › "
                    "set every system setting to 'Use default (On)', then restart your PC."),
    ("VAN", 9003): ("Secure Boot is off",
                    "Vanguard needs Secure Boot on Windows 11. Turn it on in your PC's BIOS/UEFI settings — Riot's "
                    "guide shows how. The checks at the top of My PC show whether it's on."),
    ("VAN", 9005): ("Vanguard needs TPM 2.0 and UEFI firmware for Virtualization-based Security",
                    "Turn on TPM 2.0 and UEFI boot in your PC's BIOS/UEFI settings — Riot's guide shows how."),
    ("VAN", 9006): ("Windows is too old", "Vanguard needs Windows 10 20H1 or newer. Install the Windows updates "
                                          "(Settings › Windows Update)."),
    ("VAN", 9090): ("TPM 2.0 couldn't start (for example after it was cleared)",
                    "Restart your PC. If it stays, set TPM 2.0 up again in your PC's BIOS/UEFI settings — Riot's "
                    "guide shows how."),
}
_NAMED = {
    "RESTRICTION": ("Vanguard needs a security feature that is off on this PC (such as TPM 2.0, Secure Boot or "
                    "Memory integrity)", "The message says which one. Riot's guide shows how to turn it on."),
    "INCOMPATIBLE SOFTWARE": ("A program or driver on this PC doesn't work with Vanguard",
                              "Riot says removing the program it names is usually the fastest fix."),
}


@dataclass
class Answer:
    code: str           # as it should be shown: "VAN 9003", "VAL 29"
    known: bool
    meaning: str
    fix: str
    url: str


def explain(text):
    """Riot's meaning for an error code typed by the player ('VAN 81', 'van9003', 'VAL 29', '29', 'VAN: RESTRICTION:
    3'). None when the text holds no code at all."""
    raw = " ".join((text or "").upper().replace(":", " ").split())
    if not raw:
        return None
    for name, (meaning, fix) in _NAMED.items():
        if name in raw:
            return Answer(f"VAN {name.title()}", True, meaning, fix, VAN_GUIDE)
    m = re.search(r"(?:(VAN|VAL)\s*)?(-?\d{1,5})(?!\d)", raw)
    if not m:
        return None
    kind, number = (m.group(1) or "VAL"), int(m.group(2))
    url = VAN_GUIDE if kind == "VAN" else VAL_GUIDE
    shown = f"{kind} {number}"
    if (kind, number) in CODES:
        meaning, fix = CODES[(kind, number)]
        return Answer(shown, True, meaning, fix, url)
    if kind == "VAN":
        return Answer(shown, False, "A Vanguard error that isn't in TrueStretch's list",
                      _RESTART_PC + " If it comes back, Riot has a page for each VAN code — open Riot's guide.", url)
    return Answer(shown, False, "An error that isn't in Riot's public list",
                  _RESTART + " If it comes back, open Riot's guide or send Riot a support ticket.", url)


# ---- sessions & crash reports -----------------------------------------------------------------------------------

_OPEN = re.compile(r"Log file open, (\d\d/\d\d/\d\d \d\d:\d\d:\d\d)")
_CLOSED = re.compile(r"Log file closed, (\d\d/\d\d/\d\d \d\d:\d\d:\d\d)")


@dataclass
class Session:
    started: datetime | None
    ended: datetime | None       # last write of the log when it didn't close normally
    clean: bool


@dataclass
class Crash:
    when: datetime
    cause: str
    advice: str


def _stamp(text):
    try:
        return datetime.strptime(text, "%m/%d/%y %H:%M:%S")
    except ValueError:
        return None


_cache = {}                      # path -> ((size, mtime), Session): logs are big, read each one once


def _read_session(path):
    st = path.stat()
    key = (st.st_size, st.st_mtime)
    if path in _cache and _cache[path][0] == key:
        return _cache[path][1]
    with open(path, "rb") as f:
        head = f.read(200).decode("utf-8", "replace")
        f.seek(max(0, st.st_size - 600))
        tail = f.read().decode("utf-8", "replace")
    opened, closed = _OPEN.search(head), _CLOSED.search(tail)
    session = Session(_stamp(opened.group(1)) if opened else None,
                      _stamp(closed.group(1)) if closed else datetime.fromtimestamp(st.st_mtime), bool(closed))
    _cache[path] = (key, session)
    return session


def sessions(log_dir, running=False, limit=8):
    """The last `limit` game sessions, newest first. The live log of a running game is left out (it isn't closed
    yet). Unreadable files are skipped."""
    log_dir = Path(log_dir)
    try:
        files = sorted(log_dir.glob("ShooterGame*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return []
    out = []
    for path in files:
        if running and path.name == "ShooterGame.log":
            continue
        try:
            out.append(_read_session(path))
        except OSError:
            continue
        if len(out) >= limit:
            break
    return out


def _cause(message):
    m = (message or "").lower()
    if any(k in m for k in ("out of video memory", "outofvideomemory")):
        return ("Ran out of graphics memory",
                "Lower Material and Texture quality in VALORANT and close other programs that use the graphics card.")
    if any(k in m for k in ("device removed", "device_removed", "gpu crashed", "d3d device", "dxgi_error",
                            "device hung", "device_hung")):
        return ("The graphics driver stopped responding",
                "Update your graphics driver and undo any graphics-card overclock.")
    if "out of memory" in m or "ran out of memory" in m:
        return ("Ran out of memory", "Close other programs while you play and keep the Windows page file on "
                                     "(Optimize Max checks it).")
    return ("VALORANT crashed", "Update your graphics driver, undo any overclock and close overlay programs.")


def crashes(crash_dir, limit=5):
    """Unreal Engine crash reports VALORANT left, newest first: date, short cause and advice only."""
    crash_dir = Path(crash_dir)
    try:
        folders = sorted((p for p in crash_dir.iterdir() if p.is_dir()), key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return []
    out = []
    for folder in folders[:limit]:
        message = ""
        try:
            ctx = folder / "CrashContext.runtime-xml"
            if ctx.is_file():
                m = re.search(r"<ErrorMessage>(.*?)</ErrorMessage>", ctx.read_text("utf-8", "replace")[:200_000], re.S)
                message = m.group(1) if m else ""
            when = datetime.fromtimestamp(folder.stat().st_mtime)
        except OSError:
            continue
        out.append(Crash(when, *_cause(message)))
    return out


@dataclass
class Report:
    sessions: list
    crashes: list

    @property
    def unexpected(self):
        return [s for s in self.sessions if not s.clean]


def report(log_dir, running=False):
    crash_dir = Path(log_dir).parent / "Crashes"
    return Report(sessions(log_dir, running), crashes(crash_dir))
