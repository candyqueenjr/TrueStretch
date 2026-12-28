"""End-to-end with the COMPILED exe: Uninstall in Windows' Installed apps (TrueStretch.exe --uninstall) reaches the copy that is
already running and opens its Remove window. Nothing is removed. Isolated APPDATA + user name, so the real app is untouched."""
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

BUILD = Path(os.environ["LOCALAPPDATA"]) / "TrueStretch-build" / "nuitka" / "TrueStretch.exe"
TMP = Path(tempfile.mkdtemp(prefix="ts-e2e-remove-"))
exe = TMP / "TrueStretch.exe"
shutil.copy(BUILD, exe)
env = dict(os.environ, APPDATA=str(TMP / "appdata"), USERNAME="ts-e2e-remove")
log = TMP / "appdata" / "TrueStretch" / "logs" / "truestretch.log"
fails = []


def check(c, t):
    print(("PASS " if c else "FAIL ") + t)
    c or fails.append(t)


def text():
    return log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""


def until(words, seconds):
    end = time.time() + seconds
    while time.time() < end and words not in text():
        time.sleep(0.5)
    return words in text()


def ours():
    """Process ids of the copies started here: their command line names this test's own temp folder."""
    out = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-CimInstance Win32_Process -Filter \"Name like 'TrueStretch%'\" | "
                          "ForEach-Object { \"$($_.ProcessId)|$($_.CommandLine)\" }"], capture_output=True, text=True).stdout
    return [line.split("|", 1)[0] for line in out.splitlines() if str(TMP).lower() in line.lower()]


try:
    subprocess.Popen([str(exe), "--minimized"], env=env)
    check(until("Watchdog started", 60), "the compiled program starts")
    time.sleep(3)
    check("Added to the Start menu" not in text() and "put right" not in text(), "a copy in the temp folder enters itself nowhere")
    second = subprocess.run([str(exe), "--uninstall"], env=env, timeout=60)
    check(second.returncode == 0, "the second start hands over and ends")
    check(until("Remove TrueStretch opened", 20), "the running copy opens Remove TrueStretch")
    time.sleep(2)
    check("Unexpected error" not in text(), "no error in the log")
    check(exe.is_file() and log.parent.parent.is_dir(), "nothing is removed before the player says so")
finally:
    for pid in ours():
        subprocess.run(["taskkill", "/F", "/PID", pid], capture_output=True)
    time.sleep(2)
    shutil.rmtree(TMP, ignore_errors=True)
print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED")
