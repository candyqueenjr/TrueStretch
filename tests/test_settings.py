"""settings.py and the Windows helpers of system.py that no other test runs: merging saved settings, damaged files, the
session record, start with Windows, administrator commands, store apps, restart. Everything Windows would do is a fake;
files live in a temporary folder. Nothing on the PC is changed; safe everywhere, also on a build server."""
import ctypes
import json
import os
import sys
import tempfile
import winreg
from pathlib import Path
from types import SimpleNamespace

os.environ["APPDATA"] = tempfile.mkdtemp(prefix="ts-settings-")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from truestretch import settings as st, system as sy          # noqa: E402
from truestretch.display import Mode                          # noqa: E402

fails = []


def check(c, t):
    print(("PASS " if c else "FAIL ") + t)
    c or fails.append(t)


GAMES = {"valorant": {"width": 1440, "height": 1080, "nicknames": {}, "deep": {"a": 1, "b": 2}}}
FILE, STATE = st.SETTINGS_FILE, st.STATE_FILE
FILE.parent.mkdir(parents=True, exist_ok=True)
check(str(FILE).startswith(os.environ["APPDATA"]), "the test uses its own folder, not the player's settings")

# ---- settings.json -------------------------------------------------------------------------------------------------
s = st.Settings(GAMES)
check(s.app == st.APP_DEFAULTS and s.game("valorant") == GAMES["valorant"], "first start: the defaults")
s.app["theme"] = "light"
s.game("valorant")["deep"]["a"] = 9
s.save()
check(st.APP_DEFAULTS["theme"] == "dark" and GAMES["valorant"]["deep"]["a"] == 1, "changing settings never changes the defaults")
again = st.Settings(GAMES)
check(again.app["theme"] == "light" and again.game("valorant")["deep"] == {"a": 9, "b": 2}, "saved and read back")
FILE.write_text("\ufeff" + json.dumps({"app": {"theme": "light", "old_key": 1}, "games": {"valorant": {"deep": {"b": 5}}}}),
                encoding="utf-8")
old = st.Settings(GAMES)
check(old.app["auto_update"] is True and old.app["theme"] == "light" and old.game("valorant")["deep"] == {"a": 1, "b": 5},
      "a file from an older version (with a BOM): its values kept, new settings filled in")
FILE.write_text("{broken", encoding="utf-8")
broken = st.Settings(GAMES)
check(broken.app == st.APP_DEFAULTS and FILE.with_suffix(".broken.json").read_text("utf-8") == "{broken" and not FILE.exists(),
      "a damaged file: defaults, and the damaged one is kept")
broken.app["theme"] = "light"
broken.reset()
check(broken.app["theme"] == "dark" and json.loads(FILE.read_text("utf-8"))["app"]["theme"] == "dark", "reset is saved")

# ---- session.json --------------------------------------------------------------------------------------------------
state = st.SessionState()
check(not state.stretched, "no session record: not stretched")
state.keep_on_exit()
check(not STATE.exists(), "nothing to keep: nothing written")
state.mark_stretched("valorant", "DISPLAY1", Mode(1920, 1080, 144), Mode(1440, 1080, 144), "path")
state.mark_stretched("valorant", "DISPLAY1", Mode(1440, 1080, 144), Mode(1280, 1080, 144), "path")
read = st.SessionState()
check(read.stretched and read.data["previous"] == [1920, 1080, 144] and read.data["mode"] == [1280, 1080, 144],
      "another level while stretched: the player's own resolution is still the one to go back to")
read.remember("scaling", 1)
read.remember("scaling", 2)
check(st.SessionState().data["scaling"] == 1, "a value from before is stored only the first time")
read.keep_on_exit()
check(st.SessionState().data["keep_on_exit"] is True, "stay stretched after quitting: the guard can read it")
read.clear()
check(not st.SessionState().stretched, "cleared")
STATE.write_text("[1, 2]", encoding="utf-8")
check(st.SessionState().data == {}, "a session file that isn't a record is ignored")
STATE.write_text("{x", encoding="utf-8")
check(st.SessionState().data == {} and STATE.with_suffix(".broken.json").exists(), "a damaged one is kept aside")


def refuse(*_a, **_k):
    raise OSError(112, "disk full")


real_write, st.atomic_write_text = st.atomic_write_text, refuse
s.save()
state.clear()
st.atomic_write_text = real_write
check(True, "a full drive: logged, never a crash")


# ---- administrator commands (a fake Windows) -----------------------------------------------------------------------
class FakeShell:
    def __init__(self, ok=True, process=77):
        self.ok, self.process, self.seen = ok, process, None

    def ShellExecuteExW(self, ref):                             # noqa: N802 (Windows' name)
        info = ref._obj
        self.seen = (info.lpVerb, info.lpFile, info.lpParameters, info.nShow)
        info.hProcess = self.process
        return self.ok


class FakeKernel:
    def __init__(self, waited=0, code=3):
        self.waited, self.code, self.closed = waited, code, 0

    def WaitForSingleObject(self, _h, _ms):                     # noqa: N802
        return self.waited

    def GetExitCodeProcess(self, _h, ref):                      # noqa: N802
        ref._obj.value = self.code

    def CloseHandle(self, _h):                                  # noqa: N802
        self.closed += 1


real_shell, real_kernel = sy.shell32, sy.kernel32


def elevated(shell, kernel, **kw):
    sy.shell32, sy.kernel32 = shell, kernel
    try:
        return sy.run_elevated(["one", "two"], **kw)
    except OSError as exc:                                      # PermissionError and TimeoutError are OSErrors
        return exc
    finally:
        sy.shell32, sy.kernel32 = real_shell, real_kernel


sh, k = FakeShell(), FakeKernel()
check(elevated(sh, k) == 3 and sh.seen == ("runas", "cmd.exe", '/c "one & two"', 0) and k.closed == 1,
      "one prompt for all commands, hidden window, exit code handed back")
check(elevated(FakeShell(process=None), FakeKernel()) == 0, "nothing to wait for")
k = FakeKernel(waited=sy.WAIT_TIMEOUT)
out = elevated(FakeShell(), k, timeout=2, what="the change")
check(isinstance(out, TimeoutError) and "The change is still running after 2 seconds" in str(out) and k.closed == 1,
      "still running: said in words, the process is left alone")
ctypes.set_last_error(sy.ERROR_CANCELLED)
out = elevated(FakeShell(ok=False), FakeKernel())
check(isinstance(out, PermissionError) and "declined" in str(out), "the player pressed No")
ctypes.set_last_error(5)
out = elevated(FakeShell(ok=False), FakeKernel())
check(isinstance(out, OSError) and "error 5" in str(out), "Windows couldn't start it")
check(sy.code_words(None).startswith("Windows didn't say") and "denied" in sy.code_words(5) and "77" in sy.code_words(77),
      "exit codes in words")
check(sy.plain_error(TimeoutError("still running")) == "still running" and "denied" in sy.plain_error(PermissionError(13, "x"))
      and "wasn't there" in sy.plain_error(FileNotFoundError("x")) and "log" in sy.plain_error(OSError("")), "errors in words")

# ---- processes, start with Windows, opening things -----------------------------------------------------------------
check(sy.process_names().get(os.getpid(), "").lower() in sy.running_processes(), "this process is in the list, by number and name")
sy.kernel32 = SimpleNamespace(CreateToolhelp32Snapshot=lambda *_a: 0)
check(sy.process_names() == {} and sy.running_processes() == set() and sy.process_paths("x.exe") == [], "no list from Windows: empty")
sy.kernel32 = real_kernel
reg, ran = {}, []
keep = {n: getattr(sy, n) for n in ("reg_get", "reg_set", "reg_delete", "subprocess", "is_frozen", "store_app_family")}
real_argv, real_startfile = sys.argv, getattr(os, "startfile", None)
try:
    sy.reg_get = lambda _r, _p, name, default=None: reg.get(name, default)
    sy.reg_set = lambda _r, _p, name, value: reg.__setitem__(name, value)
    sy.reg_delete = lambda _r, _p, name: reg.pop(name, None)
    sy.set_startup(True)
    check(sy.startup_enabled() and "--minimized" in reg[sy.APP_NAME] and "main.py" in reg[sy.APP_NAME], "start with Windows: on, in the tray")
    sy.set_startup(False)
    check(not sy.startup_enabled(), "...and off")
    check(sy.system_prefers_dark() is False, "Windows' light theme is the default")
    reg["AppsUseLightTheme"] = 0
    check(sy.system_prefers_dark() is True, "Windows' dark theme is seen")
    exe = Path(os.environ["APPDATA"]) / "TrueStretch.exe"
    exe.write_bytes(b"")
    sy.is_frozen, sys.argv = (lambda: True), [str(exe)]
    check(sy.launch_command("--x") == [str(exe), "--x"], "the .exe starts the real file again, not its unpack folder")
    sys.argv = ["gone.exe"]
    check(sy.launch_command() == [sys.executable], "...or the running program when that file is gone")
    sy.subprocess = SimpleNamespace(Popen=lambda cmd, **_k: ran.append(cmd), CREATE_NO_WINDOW=0)
    sy.restart_windows(7)
    check(ran[-1] == ["shutdown.exe", "/r", "/t", "7"], "Restart now never forces programs to close")
    sy.reveal_file("a.txt")
    sy.store_app_family = lambda name: "Fam_1" if name == "Known" else None
    sy.open_installed_store_app("Known", "App")
    check(ran[-1][1] == "shell:AppsFolder\\Fam_1!App" and ran[-2][1] == "/select,", "a store app opens by this PC's own id")
    try:
        sy.open_installed_store_app("Other", "App")
        check(False, "a store app that isn't installed")
    except FileNotFoundError as exc:
        check("isn't installed" in str(exc), "a store app that isn't installed says so")
    os.startfile = lambda target: ran.append(target)
    folder = Path(os.environ["APPDATA"]) / "new"
    sy.open_path(folder)
    sy.open_uri("ms-settings:display")
    check(folder.is_dir() and ran[-2:] == [folder, "ms-settings:display"], "a folder is made before it's opened")
finally:
    sys.argv = real_argv
    if real_startfile:
        os.startfile = real_startfile
    for n, v in keep.items():
        setattr(sy, n, v)
answers = {"Known": "Fam_1\n", "None": ""}


def fake_run(cmd, **_k):
    if "Slow" in cmd[-1]:
        raise keep["subprocess"].TimeoutExpired(cmd, 15)
    return SimpleNamespace(stdout=next(v for k, v in answers.items() if k in cmd[-1]))


sy.subprocess = SimpleNamespace(run=fake_run, TimeoutExpired=keep["subprocess"].TimeoutExpired, CREATE_NO_WINDOW=0)
check([sy.store_app_family(n) for n in ("Known", "None", "Slow")] == ["Fam_1", None, None], "store app lookup: found, missing, no answer")
sy.subprocess = keep["subprocess"]
test_key = r"Software\TrueStretchTest_settings"
sy.reg_set(winreg.HKEY_CURRENT_USER, test_key, "a", "1")
check(sy.reg_get(winreg.HKEY_CURRENT_USER, test_key, "a") == "1", "registry helper: written and read (own test key)")
sy.reg_delete(winreg.HKEY_CURRENT_USER, test_key, "a")
sy.reg_delete(winreg.HKEY_CURRENT_USER, test_key, "a")
winreg.DeleteKey(winreg.HKEY_CURRENT_USER, test_key)
check(sy.reg_get(winreg.HKEY_CURRENT_USER, test_key, "a", "gone") == "gone", "...and removed again, twice is fine")

print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED")
sys.exit(1 if fails else 0)
