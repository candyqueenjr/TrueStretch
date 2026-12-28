"""Windows helpers: running processes, registry, drives, startup entry, opening things."""

import ctypes
import os
import platform
import re
import subprocess
import sys
import winreg
from ctypes import wintypes
from pathlib import Path

from . import APP_NAME
from .paths import is_frozen

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


TH32CS_SNAPPROCESS = 0x2
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


class SHELLEXECUTEINFOW(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("fMask", ctypes.c_ulong), ("hwnd", wintypes.HWND),
                ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR),
                ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE),
                ("lpIDList", ctypes.c_void_p), ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
                ("dwHotKey", wintypes.DWORD), ("hIconOrMonitor", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]


shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(SHELLEXECUTEINFOW)]
shell32.ShellExecuteExW.restype = wintypes.BOOL
SEE_MASK_NOCLOSEPROCESS, SEE_MASK_FLAG_NO_UI = 0x40, 0x400
ERROR_CANCELLED, WAIT_TIMEOUT = 1223, 0x102


def run_elevated(commands, hwnd=None, timeout=60, what="the administrator command"):
    """Runs cmd lines (joined with &) with ONE administrator prompt (UAC) and waits for them to finish.
    Returns the exit code of the last command. Raises PermissionError when the player declines the prompt,
    OSError when Windows can't start it, TimeoutError when it's still running after `timeout` seconds (the
    process is left alone - it may still finish). Shared by the monitor-driver switch and Optimize Max."""
    info = SHELLEXECUTEINFOW()
    info.cbSize = ctypes.sizeof(SHELLEXECUTEINFOW)
    info.fMask = SEE_MASK_NOCLOSEPROCESS | SEE_MASK_FLAG_NO_UI
    info.hwnd = hwnd
    info.lpVerb = "runas"
    info.lpFile = "cmd.exe"
    info.lpParameters = '/c "' + " & ".join(commands) + '"'
    info.nShow = 0                      # SW_HIDE
    if not shell32.ShellExecuteExW(ctypes.byref(info)):
        err = ctypes.get_last_error()
        if err == ERROR_CANCELLED:
            raise PermissionError("Administrator permission was declined.")
        raise OSError(err, f"Couldn't start {what} (error {err}).")
    if not info.hProcess:               # nothing to wait for (shouldn't happen with NOCLOSEPROCESS)
        return 0
    try:
        waited = kernel32.WaitForSingleObject(info.hProcess, int(timeout * 1000))
        if waited == WAIT_TIMEOUT:
            raise TimeoutError(f"{what[0].upper() + what[1:]} is still running after {timeout} seconds.")
        code = wintypes.DWORD()
        kernel32.GetExitCodeProcess(info.hProcess, ctypes.byref(code))
        return code.value
    finally:
        kernel32.CloseHandle(info.hProcess)


# Plain words for the exit codes Windows' own tools (reg.exe, pnputil) give back.
ADMIN_CODE_WORDS = {1: "Windows refused the change", 2: "Windows couldn't find that setting",
                    5: "Windows denied access to that setting", 87: "Windows didn't accept the value"}
OK_CODES = (0, 3010)                    # 3010 = done, takes effect after a restart


def code_words(code):
    """A failed administrator command's exit code in words, for the result card."""
    if code is None:
        return "Windows didn't say whether it worked"
    return ADMIN_CODE_WORDS.get(code, f"Windows reported error {code}")


# Windows error numbers players actually meet, in words (instead of "[WinError 5] Access is denied: 'C:\\...'").
WINERROR_WORDS = {
    2: "A file TrueStretch needed wasn't there any more. Press Check again.",
    3: "A folder TrueStretch needed wasn't there any more. Press Check again.",
    5: "Windows denied access. Another program (or your antivirus) may be holding it, or it needs administrator "
       "permission.",
    32: "Another program is using that file right now. Close it (VALORANT, the Riot Client) and try again.",
    33: "Another program is using that file right now. Close it (VALORANT, the Riot Client) and try again.",
    112: "Your drive is full. Free some space and try again.",
    1223: "Administrator permission was declined.",
    1460: "Windows didn't answer in time. Try again in a moment.",
}


def count(n, word, many=None):
    """'1 account' / '3 accounts' for player-facing text (never 'account(s)'). `many` for irregular plurals."""
    return f"{n} {word if n == 1 else (many or word + 's')}"


def plain_error(exc):
    """An exception as one sentence a player can act on. TrueStretch's own errors (StretchError, the worded
    OSErrors) already read like that and pass through; Windows' raw ones ([WinError N] ... 'C:\\path') don't."""
    if isinstance(exc, TimeoutError) and not getattr(exc, "winerror", None):
        return str(exc)
    code = getattr(exc, "winerror", None)
    if code in WINERROR_WORDS:
        return WINERROR_WORDS[code]
    if isinstance(exc, PermissionError) and getattr(exc, "errno", None) is not None:
        return WINERROR_WORDS[5]
    if isinstance(exc, FileNotFoundError):
        return WINERROR_WORDS[2]
    text = str(exc).strip()
    raw = re.match(r"^\[(?:WinError|Errno) (-?\d+)\]\s*(.*)$", text)
    if raw:                                         # an unlisted Windows error: its own words, without the path
        words = raw.group(2).split(": '")[0].split(': "')[0].rstrip(". ")
        return f"Windows said: {words or 'error ' + raw.group(1)}."
    return text or "Windows reported an error (the details are in the log)."


def batch_with_codes(commands, out_file):
    """The cmd lines for run_elevated with, after each command, a line that appends "index:exit code:" to out_file.
    cmd.exe on its own only returns the LAST command's code, so one failed change in a batch could pass as done.
    `call echo %^errorlevel%` expands the code when that line runs, not when the whole line is read."""
    lines = []
    for i, command in enumerate(commands):
        lines += [command, f'call echo {i}:%^errorlevel%:>>"{out_file}"']
    return lines


def read_codes(out_file, count):
    """[exit code or None] per command from batch_with_codes' file (None = never got there / unreadable)."""
    codes = [None] * count
    try:
        text = Path(out_file).read_text(encoding="mbcs", errors="replace")
    except OSError:
        return codes
    for line in text.splitlines():
        parts = line.strip().split(":")
        if len(parts) >= 2:
            try:
                i, code = int(parts[0]), int(parts[1])
            except ValueError:
                continue
            if 0 <= i < count:
                codes[i] = code
    return codes


def run_elevated_each(commands, hwnd=None, timeout=60, what="the administrator command", runner=None):
    """Like run_elevated (one UAC prompt for all), but returns one exit code per command (None = unknown).
    Raises like run_elevated. runner: run_elevated (tests pass a fake)."""
    import shutil
    import tempfile
    runner = runner or run_elevated
    folder = Path(tempfile.mkdtemp(prefix="ts-admin-"))       # fresh, random name: nothing else writes there
    out_file = folder / "codes.txt"
    if any(ch in str(out_file) for ch in '%"!^&'):            # a path cmd would mangle: no per-command codes
        try:
            last = runner(list(commands), hwnd, timeout, what)
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        return [None] * (len(commands) - 1) + [last] if commands else []
    try:
        last = runner(batch_with_codes(commands, out_file), hwnd, timeout, what)
        codes = read_codes(out_file, len(commands))
        if commands and all(c is None for c in codes):    # no file (a fake runner, a write that failed)
            codes[-1] = last
        return codes
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def process_names():
    """{process id: program file name} of every running process."""
    names = {}
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snap or snap == INVALID_HANDLE_VALUE:
        return names
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            names[entry.th32ProcessID] = entry.szExeFile
            ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snap)
    return names


def running_processes():
    """Lower-case exe names of every running process."""
    return {name.lower() for name in process_names().values()}


def process_paths(exe_name):
    """Full program-file paths of every running process called exe_name (case-insensitive), e.g. every copy of
    TrueStretch.exe and the unpack folder each one really runs from. Processes we may not query are skipped."""
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    paths = []
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snap or snap == INVALID_HANDLE_VALUE:
        return paths
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            if entry.szExeFile.lower() == exe_name.lower():
                handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, entry.th32ProcessID)
                if handle:
                    try:
                        buf = ctypes.create_unicode_buffer(32768)
                        size = wintypes.DWORD(len(buf))
                        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)) and size.value:
                            paths.append(Path(buf.value))
                    finally:
                        kernel32.CloseHandle(handle)
            ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snap)
    return paths


def fixed_drives():
    """Local hard drives, e.g. ['C:\\', 'D:\\']."""
    mask = kernel32.GetLogicalDrives()
    drives = []
    for i in range(26):
        if mask & (1 << i):
            root = f"{chr(65 + i)}:\\"
            if kernel32.GetDriveTypeW(root) == 3:  # DRIVE_FIXED
                drives.append(root)
    return drives


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                ("Data4", ctypes.c_ubyte * 8)]


def known_folder(folder_id):
    """One of Windows' own folders (Desktop, Start menu ...) by its id, also when the player or OneDrive moved it."""
    import uuid
    u = uuid.UUID(folder_id)
    guid = _GUID(u.fields[0], u.fields[1], u.fields[2], (ctypes.c_ubyte * 8)(*u.bytes[8:]))
    out = ctypes.c_wchar_p()
    if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(out)) != 0:
        return None
    try:
        return Path(out.value)
    finally:
        ctypes.windll.ole32.CoTaskMemFree(out)


def reg_get(root, path, name, default=None):
    try:
        with winreg.OpenKey(root, path) as key:
            return winreg.QueryValueEx(key, name)[0]
    except OSError:
        return default


def reg_set(root, path, name, value):
    with winreg.CreateKeyEx(root, path, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)


def reg_delete(root, path, name):
    try:
        with winreg.OpenKey(root, path, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, name)
    except FileNotFoundError:
        pass


def flags_with(raw, name, value):
    """Windows keeps some per-app graphics settings as one string of "Name=Value;" pairs (DirectX
    UserGpuPreferences: GpuPreference, AutoHDREnable, AppStatus, SwapEffectUpgradeEnable ...). Returns that string
    with `name` set to `value` (value None removes it) and every other pair kept exactly as Windows wrote it.
    Returns "" when nothing is left."""
    pairs = [p for p in (raw or "").split(";") if p.strip()]
    kept = [p for p in pairs if p.split("=", 1)[0].strip().lower() != name.lower()]
    if value is not None:
        kept.append(f"{name}={value}")
    return ";".join(kept) + ";" if kept else ""


def flag_value(raw, name):
    """The value of one "Name=Value" pair in such a string, or None if it isn't there."""
    for p in (raw or "").split(";"):
        k, _, v = p.partition("=")
        if k.strip().lower() == name.lower():
            return v.strip()
    return None


def launch_command(*extra):
    """Command line that starts this app (packaged .exe or source)."""
    if is_frozen():
        # A one-file .exe runs from a temporary unpack folder; relaunch the real TrueStretch.exe instead.
        original = Path(sys.argv[0])
        exe = original if original.suffix.lower() == ".exe" and original.is_file() else Path(sys.executable)
        return [str(exe), *extra]
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    main = Path(__file__).resolve().parent.parent / "main.py"
    return [str(pythonw if pythonw.exists() else sys.executable), str(main), *extra]


def startup_enabled():
    return reg_get(winreg.HKEY_CURRENT_USER, RUN_KEY, APP_NAME) is not None


def set_startup(enabled):
    if enabled:
        reg_set(winreg.HKEY_CURRENT_USER, RUN_KEY, APP_NAME, subprocess.list2cmdline(launch_command("--minimized")))
    else:
        reg_delete(winreg.HKEY_CURRENT_USER, RUN_KEY, APP_NAME)


def restart_windows(delay_s=5):
    """Ask Windows to restart (shutdown.exe /r, no /f: a program with unsaved work can still say no)."""
    subprocess.Popen(["shutdown.exe", "/r", "/t", str(int(delay_s))],
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def windows_version():
    build = sys.getwindowsversion().build
    name = "Windows 11" if build >= 22000 else f"Windows {platform.release()}"
    return f"{name} (build {build})"


def system_prefers_dark():
    value = reg_get(winreg.HKEY_CURRENT_USER,
                    r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "AppsUseLightTheme", 1)
    return value == 0


def open_path(path):
    path = Path(path)
    if not path.exists() and path.suffix == "":
        path.mkdir(parents=True, exist_ok=True)
    os.startfile(path)


def reveal_file(path):
    subprocess.Popen(["explorer.exe", "/select,", str(path)])


def open_uri(uri):
    os.startfile(uri)


def open_store_app(app_id):
    subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{app_id}"])


def store_app_family(package_name):
    """PackageFamilyName of an installed Store app (it differs between PCs), or None."""
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command", f"(Get-AppxPackage -Name '{package_name}').PackageFamilyName"],
            capture_output=True, text=True, timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        family = out.stdout.strip().splitlines()
        return family[0].strip() if family else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def open_installed_store_app(package_name, app_id):
    """Open a Store app by package name, looking up this PC's real app id. Raises FileNotFoundError."""
    family = store_app_family(package_name)
    if not family:
        raise FileNotFoundError(f"{package_name} isn't installed on this PC.")
    open_store_app(f"{family}!{app_id}")


def set_dark_title_bar(hwnd, dark):
    try:
        value = ctypes.c_int(1 if dark else 0)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(wintypes.HWND(hwnd), 20, ctypes.byref(value), ctypes.sizeof(value))
    except (AttributeError, OSError):
        pass
