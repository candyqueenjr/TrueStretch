"""Updater mechanics against a fake GitHub API on localhost: newer/older detection, checksum, swap, rollback."""
import hashlib, http.server, json, os, shutil, sys, tempfile, threading
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="ts-upd-"))
PAYLOAD = b"MZ" + os.urandom(300_000)                 # stands in for the new TrueStretch.exe
state = {"version": "v9.9.9", "sha": hashlib.sha256(PAYLOAD).hexdigest(), "digest": True, "update_copy": False}


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        port = self.server.server_address[1]
        if self.path == "/latest":
            asset = {"name": "TrueStretch.exe", "size": len(PAYLOAD),
                     "browser_download_url": state.get("download") or f"http://127.0.0.1:{port}/exe"}
            if state["digest"]:
                asset["digest"] = "sha256:" + state["sha"]
            assets = [asset, {"name": "TrueStretch.exe.sha256",
                                "browser_download_url": state.get("sidecar") or f"http://127.0.0.1:{port}/sha"}]
            if state["update_copy"]:   # the byte-identical copy updates use, so TrueStretch.exe counts only people
                assets.insert(0, dict(asset, name="TrueStretch-update.exe",
                                      browser_download_url=f"http://127.0.0.1:{port}/upd"))
            body = json.dumps({"tag_name": state["version"], "body": "## Fixed\n- things",
                               "html_url": "https://example.invalid", "assets": assets}).encode()
        elif self.path in ("/exe", "/upd"):
            body = PAYLOAD
        elif self.path == "/sha":
            body = f"{state['sha']}  TrueStretch.exe\n".encode()
        else:
            self.send_response(404); self.end_headers(); return
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ["TRUESTRETCH_UPDATE_URL"] = f"http://127.0.0.1:{srv.server_address[1]}/latest"
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
from truestretch import updater

fails = []
def check(c, t):
    print(("PASS " if c else "FAIL ") + t); c or fails.append(t)

r = updater.latest_release()
check(r.version == "9.9.9" and r.newer, "newer version detected (digest)")
state["digest"] = False
r = updater.latest_release()
check(r.sha256 == state["sha"], "checksum read from .sha256 file when there is no digest")
check(r.download.endswith("/exe"), "older releases: updates download TrueStretch.exe")
state["update_copy"] = True
r = updater.latest_release()
check(r.download.endswith("/upd") and r.sha256 == state["sha"],
      "updates download TrueStretch-update.exe when the release has it (download counter = people)")
state["update_copy"] = False
state["version"] = "v1.0.0"
check(not updater.latest_release().newer, "same version = up to date")
state["version"] = "v0.9.0"
check(not updater.latest_release().newer, "older version = up to date")
check(updater.parse_version("v1.10.0") > updater.parse_version("1.9.9"), "1.10.0 > 1.9.9")

# install into a fake TrueStretch.exe (a copy of the old bytes)
state["version"] = "v9.9.9"
exe = TMP / "TrueStretch.exe"
exe.write_bytes(b"OLD")
updater.installed_exe = lambda: exe
r = updater.latest_release()
seen = []
updater.install(r, lambda d, t: seen.append((d, t)))
check(exe.read_bytes() == PAYLOAD, "new exe in place")
check(updater.old_copy(exe).read_bytes() == b"OLD", "old exe kept as TrueStretch.old.exe until next start")
check(seen and seen[-1][0] == len(PAYLOAD), "progress reported")
updater.cleanup_after_update()
check(not updater.old_copy(exe).exists(), "old copy removed on next start")

# corrupted download: refused, current version untouched
exe.write_bytes(b"CURRENT")
r = updater.latest_release()
r.sha256 = "0" * 64
try:
    updater.install(r)
    check(False, "bad checksum refused")
except updater.UpdateError as exc:
    check(exe.read_bytes() == b"CURRENT", f"bad checksum refused, current exe untouched ({exc})")
check(not list(TMP.glob("*.part")) and not (TMP / "TrueStretch.new.exe").exists(), "no leftovers after refusal")

# Where updates may come from (Audit 2 F10): GitHub over HTTPS or a test server on this PC, nothing else.
for url, want in [("https://api.github.com/repos/candyqueenjr/TrueStretch/releases/latest", True),
                  ("https://github.com/candyqueenjr/TrueStretch/releases/download/v3.7.0/TrueStretch-update.exe", True),
                  ("https://codeload.github.com/candyqueenjr/TrueStretch/zip/refs/tags/v3.7.0", True),
                  ("http://127.0.0.1:8123/latest", True), ("http://localhost:1/exe", True),
                  ("http://github.com/candyqueenjr/TrueStretch/releases/download/v1/TrueStretch.exe", False),
                  ("https://github.com.evil.example/TrueStretch.exe", False), ("https://evil.example/latest", False),
                  ("https://user@evil.example/github.com", False), ("file:///C:/TrueStretch.exe", False),
                  ("ftp://127.0.0.1/x", False), ("", False), (None, False), ("https://[::1", False)]:
    check(updater.trusted(url) == want, f"trusted({url!r}) is {want}")
state["download"] = "https://evil.example/TrueStretch.exe"
try:
    updater.latest_release()
    check(False, "a release pointing outside GitHub is refused")
except updater.UpdateError as exc:
    check("outside GitHub" in str(exc), f"a release pointing outside GitHub is refused ({exc})")
state["download"] = None
state["digest"] = False
state["sidecar"] = "https://evil.example/TrueStretch.exe.sha256"
try:
    updater.latest_release()
    check(False, "a checksum file outside GitHub is never read")
except updater.UpdateError as exc:
    check("no checksum" in str(exc), f"a checksum file outside GitHub is never read ({exc})")
state["sidecar"] = None
state["digest"] = True

# offline
os.environ["TRUESTRETCH_UPDATE_URL"] = "http://127.0.0.1:1/latest"
import importlib
importlib.reload(updater)
try:
    updater.latest_release()
    check(False, "offline handled")
except updater.UpdateError:
    check(True, "offline -> quiet UpdateError (no crash)")

# An address put into the environment by another program is ignored: TrueStretch keeps asking GitHub.
os.environ["TRUESTRETCH_UPDATE_URL"] = "https://evil.example/latest"
os.environ["TRUESTRETCH_SOURCE_ZIP_URL"] = "https://evil.example/{tag}.zip"
importlib.reload(updater)
check(updater.API_LATEST == "https://api.github.com/repos/candyqueenjr/TrueStretch/releases/latest",
      f"untrusted TRUESTRETCH_UPDATE_URL ignored ({updater.API_LATEST})")
check(updater.SOURCE_ZIP == "https://github.com/candyqueenjr/TrueStretch/archive/refs/tags/{tag}.zip",
      f"untrusted TRUESTRETCH_SOURCE_ZIP_URL ignored ({updater.SOURCE_ZIP})")
os.environ["TRUESTRETCH_UPDATE_URL"] = "http://localhost:9/latest"
os.environ["TRUESTRETCH_SOURCE_ZIP_URL"] = "http://127.0.0.1:9/{tag}.zip"
importlib.reload(updater)
check(updater.API_LATEST == "http://localhost:9/latest" and updater.SOURCE_ZIP == "http://127.0.0.1:9/{tag}.zip",
      "a test server on this PC is still allowed (the compiled-exe update gate uses one)")
del os.environ["TRUESTRETCH_UPDATE_URL"], os.environ["TRUESTRETCH_SOURCE_ZIP_URL"]
importlib.reload(updater)
check(updater.API_LATEST.startswith("https://api.github.com/"), "no override: GitHub")


# Unpack-folder cleanup (%LOCALAPPDATA%\TrueStretch\<version>): other versions go, the running one and any folder
# another running copy still uses stay, nothing outside version folders is touched.
image = updater.running_image()
check(image.is_file() and image.name.lower() in ("python.exe", "pythonw.exe"),
      f"running_image() is this process's program file ({image.name}; a venv launcher runs the base python.exe)")
cache = TMP / "cache"
current = cache / "1.2.0.0"
busy = cache / "1.0.0.0"
for name in ("1.1.1.0", "1.2.0.0", "1.3.0", "1.0.0.0", "9", "logs", "1.2.0.0.bak"):
    (cache / name).mkdir(parents=True)
    (cache / name / "TrueStretch.exe").write_bytes(b"MZ")
    (cache / name / "PySide6").mkdir()
    (cache / name / "PySide6" / "Qt6Core.dll").write_bytes(b"x")
(cache / "notes.txt").write_text("keep")
import ctypes
GENERIC_READ, OPEN_EXISTING, INVALID = 0x80000000, 3, ctypes.c_void_p(-1).value
handle = ctypes.windll.kernel32.CreateFileW(str(busy / "TrueStretch.exe"), GENERIC_READ, 0, None, OPEN_EXISTING, 0, None)
check(handle not in (None, INVALID), "exclusive handle held on the 'busy' folder's exe (like a running copy)")
check(updater.in_use(busy) and not updater.in_use(cache / "1.1.1.0") and not updater.in_use(cache / "logs"),
      "in_use(): locked exe = in use; free exe / no exe = not in use")
from truestretch.system import process_paths
mine = process_paths(Path(sys.executable).name)
check(any(p.resolve() == image.resolve() for p in mine), f"process_paths() lists this process's program file ({len(mine)} python processes)")
check(updater.in_use(cache / "1.3.0", images=[cache / "1.3.0" / "TrueStretch.exe"]), "in_use(): a running copy's program file inside the folder = in use")
check(not updater.in_use(cache / "1.3.0", images=[cache / "1.3.0.1" / "TrueStretch.exe", cache / "1.3" / "x.exe"]),
      "in_use(): a copy running from a folder with a similar name doesn't count")
check(updater.in_use(cache / "1.1.1.0", images=[str(cache / "1.1.1.0" / "TrueStretch.exe").upper()]) is True, "in_use(): path case ignored")
# the program file is deleted first, so a copy we somehow missed stops the removal before its other files are touched
import tempfile as _tf
held = cache / "1.3.0" / "held"
held.mkdir()
h2 = ctypes.windll.kernel32.CreateFileW(str(cache / "1.3.0" / "TrueStretch.exe"), 0x80000000, 0, None, 3, 0, None)
check(not updater._remove_version_folder(cache / "1.3.0") and (cache / "1.3.0" / "PySide6" / "Qt6Core.dll").exists(),
      "locked program file -> folder left completely intact")
ctypes.windll.kernel32.CloseHandle(h2)
del _tf
check(updater.remove_old_versions(cache, TMP / "elsewhere" / "1.2.0.0") == [], "current outside the cache -> nothing removed")
check(updater.remove_old_versions(TMP / "missing", (TMP / "missing") / "1.2.0.0") == [], "missing cache -> nothing removed")
check(sorted(p.name for p in cache.iterdir()) == ["1.0.0.0", "1.1.1.0", "1.2.0.0", "1.2.0.0.bak", "1.3.0", "9", "logs", "notes.txt"],
      "nothing deleted by the refused calls")
gone = updater.remove_old_versions(cache, current)
check(sorted(f.name for f in gone) == ["1.1.1.0", "1.3.0"], f"other versions removed: {sorted(f.name for f in gone)}")
check(sorted(p.name for p in cache.iterdir()) == ["1.0.0.0", "1.2.0.0", "1.2.0.0.bak", "9", "logs", "notes.txt"],
      f"kept: current, in-use, non-version folders, files: {sorted(p.name for p in cache.iterdir())}")
check((current / "PySide6" / "Qt6Core.dll").exists() and (busy / "PySide6" / "Qt6Core.dll").exists(), "kept folders intact")
check(updater.remove_old_versions(str(cache).upper(), str(current).lower()) == [], "case-insensitive paths, second run: nothing left to remove")
ctypes.windll.kernel32.CloseHandle(handle)
check(updater.remove_old_versions(cache, current) == [busy], "once that copy has exited its folder goes too")

srv.shutdown()
shutil.rmtree(TMP, ignore_errors=True)
# restart_into: the new version waits for this one; a quiet update (2.5.0) starts it in the tray
import subprocess as _sp                                      # noqa: E402
_started = []
_real_popen = _sp.Popen
_sp.Popen = lambda cmd, **kw: _started.append(cmd)
try:
    updater.restart_into(Path("C:/x/TrueStretch.exe"))
    updater.restart_into(Path("C:/x/TrueStretch.exe"), minimized=True)
finally:
    _sp.Popen = _real_popen
check(_started[0][-3:] == ["--wait-pid", str(os.getpid()), "--updated"], "restart_into passes --wait-pid and --updated")
check("--minimized" not in _started[0], "a normal update restarts with the window")
check(_started[1][-1] == "--minimized" and "--updated" in _started[1], "a quiet update restarts in the tray")

print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED")
