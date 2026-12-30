"""End-to-end with the COMPILED exe: a player whose language is Spanish gets a Spanish window (the language file is inside the .exe, and
the wrapped Qt calls work in the compiled program). Isolated APPDATA + user name, so the real app is untouched."""
import ctypes
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

BUILD = Path(os.environ["LOCALAPPDATA"]) / "TrueStretch-build" / "nuitka" / "TrueStretch.exe"
TMP = Path(tempfile.mkdtemp(prefix="ts-e2e-language-"))
exe = TMP / "TrueStretch.exe"
shutil.copy(BUILD, exe)
env = dict(os.environ, APPDATA=str(TMP / "appdata"), USERNAME="ts-e2e-language")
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


def titles():
    """The titles of every visible window on the desktop."""
    out = []
    user32 = ctypes.windll.user32

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def each(hwnd, _):
        if user32.IsWindowVisible(ctypes.c_void_p(hwnd)):
            buf = ctypes.create_unicode_buffer(300)
            user32.GetWindowTextW(ctypes.c_void_p(hwnd), buf, 300)
            out.append(buf.value)
        return True
    user32.EnumWindows(each, None)
    return out


WANT = "Te damos la bienvenida a TrueStretch"
try:
    log.parent.parent.mkdir(parents=True)
    (log.parent.parent / "settings.json").write_text(json.dumps({"app": {"language": "es", "auto_update": False}}), encoding="utf-8")
    subprocess.Popen([str(exe)], env=env)
    check(until("Watchdog started", 60), "the compiled program starts")
    check("Language: es" in text(), "it opens the Spanish language file inside the .exe")
    end = time.time() + 30
    while time.time() < end and WANT not in titles():
        time.sleep(0.5)
    check(WANT in titles(), "the welcome tour is Spanish")
    check("Unexpected error" not in text() and "couldn't be opened" not in text(), "no error in the log")
finally:
    for pid in ours():
        subprocess.run(["taskkill", "/F", "/PID", pid], capture_output=True)
    time.sleep(2)
    shutil.rmtree(TMP, ignore_errors=True)
print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED")
