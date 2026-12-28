"""Updates from GitHub Releases (free hosting): check for a newer version, download it, verify its SHA-256 and swap
the running .exe in place. Nothing is sent to GitHub except an anonymous request for the latest release."""

import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from . import APP_NAME, VERSION
from .paths import is_frozen, log
from .system import launch_command, process_paths

REPO = "candyqueenjr/TrueStretch"
RELEASES_PAGE = f"https://github.com/{REPO}/releases/latest"
# Updates come only from GitHub over HTTPS. The one exception is a test server on this PC itself (the release gate
# tests/e2e_update.py runs the compiled exe against one). Anything else - an address put into the environment by
# another program, or a release that suddenly points somewhere else - is refused, so nobody can feed TrueStretch an
# .exe and a matching checksum from their own server.
GITHUB_HOSTS = {"api.github.com", "github.com", "codeload.github.com"}
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


def trusted(url):
    """True for a GitHub HTTPS address or a test server on this PC."""
    try:
        parts = urllib.parse.urlsplit(url or "")
        host = (parts.hostname or "").lower()
    except ValueError:
        return False
    if parts.scheme == "https" and host in GITHUB_HOSTS:
        return True
    return parts.scheme in ("http", "https") and host in LOCAL_HOSTS


def _address(env_name, default):
    """The default GitHub address, or the environment's override when it is trusted (tests only)."""
    url = os.environ.get(env_name)
    if url and not trusted(url.replace("{tag}", "v0")):
        log.warning("Ignoring %s: updates only come from GitHub", env_name)
        return default
    return url or default


API_LATEST = _address("TRUESTRETCH_UPDATE_URL", f"https://api.github.com/repos/{REPO}/releases/latest")
ASSET_NAME = "TrueStretch.exe"
# The same file published a second time. Updates download this copy, so TrueStretch.exe's download count on GitHub
# counts only people who clicked Download (the website's counter), not every installed copy updating itself.
UPDATE_ASSET = "TrueStretch-update.exe"
USER_AGENT = f"{APP_NAME}-Updater/{VERSION}"
TIMEOUT = 20


class UpdateError(Exception):
    pass


@dataclass
class Release:
    version: str
    tag: str
    notes: str
    url: str                  # release page
    download: str             # .exe asset
    size: int
    sha256: str               # expected hash (lower-case hex)

    @property
    def newer(self):
        return parse_version(self.version) > parse_version(VERSION)


def parse_version(text):
    nums = re.findall(r"\d+", text or "")
    return tuple(int(n) for n in nums[:3]) + (0,) * (3 - len(nums[:3]))


def _get(url, accept="application/vnd.github+json"):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
    return urllib.request.urlopen(req, timeout=TIMEOUT)


def latest_release():
    """The newest published release, or raises UpdateError."""
    try:
        with _get(API_LATEST) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:       # offline, GitHub down, rate-limited ...
        raise UpdateError(f"Couldn't reach GitHub ({exc}).") from exc
    assets = {a.get("name"): a for a in data.get("assets", [])}
    exe = assets.get(UPDATE_ASSET) or assets.get(ASSET_NAME)   # older releases have only TrueStretch.exe
    if not exe:
        raise UpdateError("The latest release has no TrueStretch.exe.")
    if not trusted(exe.get("browser_download_url")):
        raise UpdateError("The latest release points to a download outside GitHub, so it wasn't used.")
    sha = ""
    digest = exe.get("digest") or ""                       # GitHub adds "sha256:<hex>" to every asset
    if digest.startswith("sha256:"):
        sha = digest.split(":", 1)[1].lower()
    side = assets.get(ASSET_NAME + ".sha256")
    if not sha and side and trusted(side.get("browser_download_url")):
        try:
            with _get(side["browser_download_url"], "application/octet-stream") as resp:
                sha = resp.read().decode("ascii", "ignore").split()[0].lower()
        except Exception as exc:
            raise UpdateError(f"Couldn't read the checksum ({exc}).") from exc
    if not re.fullmatch(r"[0-9a-f]{64}", sha):
        raise UpdateError("The latest release has no checksum, so it can't be verified.")
    tag = data.get("tag_name", "")
    return Release(version=tag.lstrip("vV"), tag=tag, notes=(data.get("body") or "").strip(),
                   url=data.get("html_url") or RELEASES_PAGE, download=exe["browser_download_url"],
                   size=int(exe.get("size") or 0), sha256=sha)


def installed_exe():
    """The real TrueStretch.exe on disk, or None when running from source."""
    if not is_frozen():
        return None
    exe = Path(launch_command()[0])
    return exe if exe.suffix.lower() == ".exe" and exe.is_file() else None


SOURCE_MARKER = "install.json"
SOURCE_ZIP = _address("TRUESTRETCH_SOURCE_ZIP_URL", f"https://github.com/{REPO}/archive/refs/tags/{{tag}}.zip")


def source_root():
    """%LOCALAPPDATA%\\TrueStretch-src when running from the one-command install (install.ps1), else None.
    A developer's checkout never qualifies: it needs app\\ + install.json + launcher.pyw around it."""
    if is_frozen():
        return None
    app = Path(__file__).resolve().parent.parent
    root = app.parent
    if app.name == "app" and (root / SOURCE_MARKER).is_file() and (root / "launcher.pyw").is_file():
        return root
    return None


def can_install():
    return installed_exe() is not None or source_root() is not None


def old_copy(exe):
    return exe.with_name(f"{exe.stem}.old{exe.suffix}")


def _fetch(url, tmp, progress=None, size=0):
    """Downloads `url` to `tmp`; returns the SHA-256 (hex). progress(done_bytes, total_bytes) is called as it goes."""
    h = hashlib.sha256()
    done = 0
    try:
        with _get(url, "application/octet-stream") as resp, open(tmp, "wb") as f:
            total = int(resp.headers.get("Content-Length") or size or 0)
            while True:
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                h.update(chunk)
                done += len(chunk)
                if progress:
                    progress(done, total)
    except Exception as exc:
        tmp.unlink(missing_ok=True)
        raise UpdateError(f"Download failed ({exc}).") from exc
    return h.hexdigest()


def download(release, dest, progress=None):
    """Downloads to `dest` and checks the SHA-256. progress(done_bytes, total_bytes) is called as it goes."""
    tmp = dest.with_name(dest.name + ".part")
    if _fetch(release.download, tmp, progress, release.size) != release.sha256:
        tmp.unlink(missing_ok=True)
        raise UpdateError("The download didn't match its checksum, so it wasn't installed. Try again later.")
    os.replace(tmp, dest)
    return dest


def install_source(release, progress=None, root=None):
    """One-command install: download the release's source, check it, and leave it in app.new. launcher.pyw puts it
    in place of app\\ at the next start (files of the running version can't be swapped while they're in use).
    Returns the launcher to restart into."""
    import shutil
    import zipfile
    root = root or source_root()
    if root is None:
        raise UpdateError("This copy of TrueStretch can't update itself.")
    zpath = root / "update.zip"
    staging = root / "app.staging"
    new = root / "app.new"
    _fetch(SOURCE_ZIP.format(tag=release.tag), zpath, progress)
    try:
        shutil.rmtree(staging, ignore_errors=True)
        with zipfile.ZipFile(zpath) as z:
            z.extractall(staging)
        tops = [p for p in staging.iterdir() if p.is_dir()]
        if len(tops) != 1 or not (tops[0] / "main.py").is_file():
            raise UpdateError("The downloaded source doesn't look like TrueStretch.")
        init = (tops[0] / "truestretch" / "__init__.py").read_text(encoding="utf-8")
        m = re.search(r'VERSION = "([^"]+)"', init)
        if not m or parse_version(m.group(1)) != parse_version(release.version):
            raise UpdateError(f"The downloaded source is version {m.group(1) if m else '?'}, "
                              f"not {release.version}.")
        shutil.rmtree(new, ignore_errors=True)
        os.replace(tops[0], new)
    except (OSError, zipfile.BadZipFile) as exc:
        raise UpdateError(f"Couldn't unpack the update ({exc}).") from exc
    finally:
        shutil.rmtree(staging, ignore_errors=True)
        zpath.unlink(missing_ok=True)
    log.info("Update %s staged in %s", release.version, new)
    return root / "launcher.pyw"


def install(release, progress=None):
    """Download, verify and put the new .exe in place of this one. Returns the path to start. The running .exe is
    renamed (Windows allows that) and deleted on the next start. A one-command (source) install stages the new
    source instead and returns its launcher."""
    exe = installed_exe()
    if exe is None:
        if source_root() is not None:
            return install_source(release, progress)
        raise UpdateError("Updates install only into the packaged TrueStretch.exe.")
    new = exe.with_name(f"{exe.stem}.new{exe.suffix}")
    try:
        download(release, new, progress)
    except OSError as exc:
        raise UpdateError(f"Can't write next to {exe.name} ({exc}).") from exc
    old = old_copy(exe)
    try:
        old.unlink(missing_ok=True)
    except OSError:
        pass
    try:
        os.replace(exe, old)
    except OSError as exc:
        new.unlink(missing_ok=True)
        raise UpdateError(f"Couldn't replace {exe.name} ({exc}).") from exc
    try:
        os.replace(new, exe)
    except OSError as exc:
        os.replace(old, exe)                       # roll back: the old version keeps working
        raise UpdateError(f"Couldn't put the new version in place ({exc}).") from exc
    log.info("Updated %s to %s", exe, release.version)
    return exe


def restart_into(exe, minimized=False):
    """Start the new version; it waits for this process to quit before it takes over. minimized: it starts in the
    tray (a quiet update while TrueStretch wasn't on screen must not pop the window up)."""
    flags = 0x00000008 | 0x00000200          # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    cmd = [str(exe)]
    if Path(exe).suffix.lower() == ".pyw":   # source install: the launcher swaps in the update, then starts it
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        cmd = [str(pythonw if pythonw.exists() else sys.executable), str(exe)]
    extra = ["--minimized"] if minimized else []
    subprocess.Popen([*cmd, "--wait-pid", str(os.getpid()), "--updated", *extra], creationflags=flags,
                     close_fds=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


HANDSHAKE_S = 45          # how long the old version waits to hear that the new one really started


def _started_file():
    from .paths import DATA_DIR
    return DATA_DIR / "update-started.json"


def mark_started():
    """Called by a version started by an update, first thing: tells the old version it may quit now."""
    import time
    from .paths import atomic_write_text
    try:
        atomic_write_text(_started_file(), json.dumps({"version": VERSION, "pid": os.getpid(), "time": time.time()}))
    except OSError as exc:
        log.warning("Couldn't confirm the update start: %s", exc)


def started_since(t0):
    """True when a new version said it started after time.time() == t0."""
    try:
        data = json.loads(_started_file().read_text(encoding="utf-8"))
        return float(data.get("time", 0)) >= t0
    except (OSError, ValueError, TypeError, AttributeError):
        return False


def roll_back(exe):
    """The new version never started (blocked by antivirus or Smart App Control, broken download): put the previous
    TrueStretch.exe back so it keeps working. A virus scanner may also have taken the new file away: before 3.8.5 that
    stopped here, and the player was left with no TrueStretch.exe at all. True when done. The one-command (source)
    install needs nothing: its launcher only swaps the new files in when it can start them."""
    exe = Path(exe)
    if exe.suffix.lower() != ".exe":
        return False
    old = old_copy(exe)
    if not old.exists():
        return False
    failed = exe.with_name(f"{exe.stem}.failed{exe.suffix}")
    try:
        if exe.exists():
            failed.unlink(missing_ok=True)
            os.replace(exe, failed)
        os.replace(old, exe)
    except OSError as exc:
        log.warning("Rolling the update back failed: %s", exc)
        return False
    log.warning("The new version didn't start; %s is the previous version again", exe)
    return True


def cleanup_after_update():
    """Delete the previous version left behind by an update (it may still be in use for a few seconds)."""
    exe = installed_exe()
    if not exe:
        root = source_root()
        if root:
            import shutil
            shutil.rmtree(root / "app.old", ignore_errors=True)
            (root / "update.zip").unlink(missing_ok=True)
        return
    for leftover in (old_copy(exe), exe.with_name(f"{exe.stem}.failed{exe.suffix}"),
                     exe.with_name(f"{exe.stem}.new{exe.suffix}"),
                     exe.with_name(f"{exe.stem}.new{exe.suffix}.part")):
        try:
            leftover.unlink(missing_ok=True)
        except OSError:
            pass
    # The .exe unpacks itself once per version into %LOCALAPPDATA%\TrueStretch\<version> (not Temp - Windows
    # Defender's machine learning flags programs launched from Temp). Remove older versions' folders.
    local = os.environ.get("LOCALAPPDATA")
    if local:
        removed = remove_old_versions(Path(local) / APP_NAME, running_image().parent)
        if removed:
            log.info("Removed %d older unpack folder(s): %s", len(removed), ", ".join(f.name for f in removed))


VERSION_FOLDER = re.compile(r"\d+(\.\d+){1,3}")


def running_image():
    """The program file this process really runs from. For the one-file .exe that is the unpacked copy in
    %LOCALAPPDATA%\\TrueStretch\\<version>\\ - NOT sys.executable / sys.argv[0], which Nuitka points at the outer
    TrueStretch.exe the player double-clicked (that is what launch_command() wants, and why the old cleanup that
    compared sys.executable's folder with the cache never deleted anything)."""
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(32768)
        n = ctypes.windll.kernel32.GetModuleFileNameW(None, buf, len(buf))
        if 0 < n < len(buf):
            return Path(buf.value)
    except (AttributeError, OSError):
        pass
    return Path(sys.executable)


def _inside(path, folder):
    return os.path.normcase(str(path)).startswith(os.path.normcase(str(folder)).rstrip("\\") + "\\")


def in_use(folder, images=None):
    """True when a TrueStretch is still running from that unpack folder. Two independent checks: a running copy's
    program file is inside the folder (images = process_paths(ASSET_NAME), looked up if not given), and Windows
    refuses to open a running program file for writing. Either one means 'leave it alone'."""
    folder = Path(folder)
    if images is None:
        images = process_paths(ASSET_NAME)
    if any(_inside(p, folder) for p in images):
        return True
    exe = folder / ASSET_NAME
    if not exe.is_file():
        return False
    try:
        with open(exe, "r+b"):
            return False
    except OSError:
        return True


def _remove_version_folder(folder):
    """The program file goes first: Windows can't delete a running program, so a copy we somehow missed stops the
    whole removal before anything else in its folder is touched. Returns True when the folder is gone."""
    import shutil
    exe = folder / ASSET_NAME
    try:
        exe.unlink(missing_ok=True)
    except OSError:
        return False
    shutil.rmtree(folder, ignore_errors=True)
    return not folder.exists()


def remove_old_versions(cache, current):
    """Deletes the other versions' unpack folders inside cache (%LOCALAPPDATA%\\TrueStretch), keeping the folder
    this process runs from (current) and any folder another running copy still uses. Only acts when current really
    is a version folder inside cache. Returns the folders that are gone."""
    cache, current = Path(cache), Path(current)
    removed = []
    if not cache.is_dir() or os.path.normcase(str(current.parent)) != os.path.normcase(str(cache)):
        return removed
    images = process_paths(ASSET_NAME)
    for folder in cache.iterdir():
        if not (folder.is_dir() and VERSION_FOLDER.fullmatch(folder.name)):
            continue
        if os.path.normcase(str(folder)) == os.path.normcase(str(current)) or in_use(folder, images):
            continue
        if _remove_version_folder(folder):
            removed.append(folder)
    return removed


def wait_for_pid(pid, seconds=20):
    SYNCHRONIZE = 0x00100000
    import ctypes
    handle = ctypes.windll.kernel32.OpenProcess(SYNCHRONIZE, False, pid)
    if handle:
        ctypes.windll.kernel32.WaitForSingleObject(handle, int(seconds * 1000))
        ctypes.windll.kernel32.CloseHandle(handle)


def cli_update():
    """`TrueStretch.exe --update`: check, install if newer and start the new version - no window needed."""
    try:
        release = latest_release()
    except UpdateError as exc:
        log.warning("Update check failed: %s", exc)
        return 1
    if not release.newer:
        log.info("Up to date (%s, latest %s)", VERSION, release.version)
        return 0
    log.info("Updating %s -> %s", VERSION, release.version)
    try:
        exe = install(release)
    except UpdateError as exc:
        log.warning("Update failed: %s", exc)
        return 1
    restart_into(exe)
    return 0


if __name__ == "__main__":
    r = latest_release()
    print(r, "newer" if r.newer else "up to date")
    sys.exit(0)
