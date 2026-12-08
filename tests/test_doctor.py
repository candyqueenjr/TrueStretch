"""Crash & error doctor: Riot's meaning for typed error codes, how the last game sessions ended (fake logs in the real
format) and crash reports (fake Unreal crash folders). Read-only, nothing on this PC is touched."""
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ["APPDATA"] = tempfile.mkdtemp(prefix="ts-doctor-")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from truestretch import doctor          # noqa: E402

fails = []


def check(c, t):
    print(("PASS " if c else "FAIL ") + t)
    c or fails.append(t)


# ---- error codes ------------------------------------------------------------------------------------------------------
a = doctor.explain("VAN 9003")
check(a.code == "VAN 9003" and a.known and "Secure Boot" in a.meaning and a.url == doctor.VAN_GUIDE,
      "VAN 9003 = Secure Boot, with Riot's Vanguard guide")
check(doctor.explain("van9001").meaning == "TPM 2.0 is off", "lower case and no space work (van9001)")
check(doctor.explain("VAN -81").code == "VAN -81" and doctor.explain("VAN -81").known, "negative VAN codes")
b = doctor.explain("29")
check(b.code == "VAL 29" and "firewall" in b.meaning and b.url == doctor.VAL_GUIDE, "a bare number is Riot's VAL list")
check(doctor.explain("Error code: VAL 5").meaning.startswith("Your account was signed in"), "text around the code")
check(doctor.explain("-81").code == "VAL -81", "a bare negative number keeps its minus")
check(doctor.explain("12").meaning == "A problem with the Riot Client", "codes 8-21 share one meaning")
check(doctor.explain("VALORANT error 61").meaning.startswith("You've been banned"), "'VALORANT' isn't read as VAL+ORANT")
r = doctor.explain("VAN: RESTRICTION: 3")
check(r.known and "security feature" in r.meaning, "named VAN: RESTRICTION errors")
check("removing the program" in doctor.explain("VAN: Incompatible Software").fix, "VAN: Incompatible Software")
u = doctor.explain("VAN 4242")
check(not u.known and "Riot has a page" in u.fix and u.url == doctor.VAN_GUIDE, "an unknown VAN code points to Riot")
check(not doctor.explain("VAL 999").known, "an unknown VAL code says so")
check(doctor.explain("") is None and doctor.explain("help") is None, "no code -> None (the card asks for one)")
check(all(m and f for m, f in doctor.CODES.values()), "every code has a meaning and a fix")

# ---- sessions -----------------------------------------------------------------------------------------------------------
logs = Path(tempfile.mkdtemp(prefix="ts-doctor-logs-"))


def log(name, opened, closed=None, age=0):
    body = f"Log file open, {opened}\n[2026.12.07-04.00.00:000][  0]LogInit: hello\n" + "x" * 5000 + "\n"
    if closed:
        body += f"[2026.12.07-18.07.53:376][893]Log file closed, {closed}\n"
    p = logs / name
    p.write_text(body, encoding="utf-8")
    t = time.time() - age
    os.utime(p, (t, t))


log("ShooterGame.log", "12/07/26 08:39:23", "12/07/26 22:07:53", age=0)
log("ShooterGame-backup-2026.12.07-04.39.05.log", "12/07/26 07:57:52", None, age=100)          # crashed
log("ShooterGame-backup-2026.12.06-22.52.12.log", "12/07/26 02:45:13", "12/07/26 02:52:12", age=200)
ss = doctor.sessions(logs)
check(len(ss) == 3 and [s.clean for s in ss] == [True, False, True], "closed / not closed read from the last line")
check(ss[0].started.hour == 8 and ss[0].ended.hour == 22, "open and close times parsed (local, MM/DD/YY)")
check(ss[1].ended is not None, "a session that didn't close gets the log's last write time")
check(len(doctor.sessions(logs, running=True)) == 2, "the live log of a running game is skipped")
check(doctor.sessions(logs / "missing") == [], "no log folder -> no sessions")
check(len(doctor.sessions(logs, limit=1)) == 1, "limit")

# ---- crash reports ------------------------------------------------------------------------------------------------------
crash_dir = logs.parent / (logs.name + "-Crashes")
(crash_dir / "UECC-Windows-1").mkdir(parents=True)
(crash_dir / "UECC-Windows-1" / "CrashContext.runtime-xml").write_text(
    "<FGenericCrashContext><RuntimeProperties><ErrorMessage>D3D Device Removed: DXGI_ERROR_DEVICE_HUNG"
    "</ErrorMessage></RuntimeProperties></FGenericCrashContext>", encoding="utf-8")
(crash_dir / "UECC-Windows-2").mkdir()                                                       # no context file
t = time.time() - 50
os.utime(crash_dir / "UECC-Windows-2", (t, t))
cs = doctor.crashes(crash_dir)
check(len(cs) == 2 and cs[0].cause == "The graphics driver stopped responding" and "driver" in cs[0].advice,
      "a device-removed crash is explained as the graphics driver")
check(cs[1].cause == "VALORANT crashed", "a crash without details still counts")
check(doctor._cause("Ran out of video memory")[0] == "Ran out of graphics memory", "video memory")
check(doctor._cause("Out of memory allocating 64 MB")[0] == "Ran out of memory", "system memory")
check(doctor.crashes(crash_dir / "nope") == [], "no crash folder -> nothing")

# ---- report -------------------------------------------------------------------------------------------------------------
game = Path(tempfile.mkdtemp(prefix="ts-doctor-game-"))
(game / "Logs").mkdir()
(game / "Crashes").mkdir()
rep = doctor.report(game / "Logs")
check(rep.sessions == [] and rep.crashes == [] and rep.unexpected == [], "a PC that never ran VALORANT: empty report")
rep = doctor.report(logs)
check(len(rep.unexpected) == 1, "report counts the unexpected endings")

print(f"\n{'ALL PASSED' if not fails else f'{len(fails)} FAILED'}")
sys.exit(1 if fails else 0)
