"""Finding VALORANT and the Riot Client, and looking after its settings files (truestretch/games/valorant.py), plus the
safe file writing and logging in truestretch/paths.py. Everything happens in a temporary folder with invented files: the
registry, the real game and the real settings are never touched."""
import json
import logging
import os
import sys
import tempfile
import types
from pathlib import Path

tmp = Path(tempfile.mkdtemp(prefix="ts-valorant-"))
os.environ["APPDATA"] = str(tmp / "appdata")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from truestretch import paths                                      # noqa: E402
from truestretch.backups import BackupManager                      # noqa: E402
from truestretch.games import valorant as v                        # noqa: E402
from truestretch.games.base import InstallInfo                     # noqa: E402

fails = []


def check(ok, text):
    print(("PASS " if ok else "FAIL ") + text)
    if not ok:
        fails.append(text)


def put(path, text=""):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


# ---- a PC made of folders ------------------------------------------------------------------------------------------
drive = tmp / "drive"
v.RIOT_METADATA, v.RIOT_INSTALLS = tmp / "meta", tmp / "RiotClientInstalls.json"
v.CONFIG_ROOT, v.LOG_DIR = tmp / "config", tmp / "logs"
registry = {}
v.reg_get = lambda root, path, name, default=None: registry.get((path, name), default)
v.reg_set = lambda root, path, name, value: registry.__setitem__((path, name), value)
v.reg_delete = lambda root, path, name: registry.pop((path, name), None)
v.fixed_drives = lambda: [str(drive)]
game = v.Valorant()

info = game.detect()
check(not info.installed and info.install_dir is None and info.launcher is None and not info.extra["downloading"],
      "a PC without VALORANT: nothing found, no crash")
check(not game.quick_installed() and not game.quick_launcher(), "...the quick checks agree")
check(game.targets(info) == [] and game.current_settings(info) is None, "...no settings files")

live = drive / v.COMMON_INSTALL_DIRS[0]
exe = put(live / v.GAME_EXE_REL)
client = put(drive / v.COMMON_CLIENT_PATHS[0])
info = game.detect()
check(info.installed and info.found_via == "drive scan" and info.launcher == client,
      "found in the usual folders when Windows and Riot have no record")
check(game.quick_installed() and game.quick_launcher(), "...by the quick checks too")

other = tmp / "elsewhere" / "VALORANT" / "live"
put(other / v.GAME_EXE_REL)
rc = put(tmp / "elsewhere" / "Riot Client" / "RiotClientServices.exe")
v.fixed_drives = lambda: []
v.RIOT_INSTALLS.write_text("{ broken", encoding="utf-8")
check(not game.detect().installed and not game.quick_installed() and not game.quick_launcher(),
      "Riot's list is unreadable: not found, no crash")
v.RIOT_INSTALLS.write_text(json.dumps({"associated_client": {str(other).replace("\\", "/") + "/": str(rc)}}),
                           encoding="utf-8")
info = game.detect()
check(info.installed and info.found_via == "Riot Client installs list" and info.launcher == rc,
      "found through the Riot Client's own list (with / in the paths)")
check(game.quick_installed() and game.quick_launcher(), "...by the quick checks too")
v.RIOT_INSTALLS.write_text(json.dumps({"rc_default": str(rc)}), encoding="utf-8")
check(game.detect().launcher == rc, "the Riot Client alone is found by its default entry")

put(v.RIOT_METADATA / "valorant.live.product_settings.yaml",
    f'product_install_full_path: "{str(other)}"\nsettings:\n    region: "EU"\n')
info = game.detect()
check(info.installed and info.found_via == "Riot product settings" and info.region == "EU",
      "found through Riot's product settings, with the region")
check(game.quick_installed(), "...by the quick check too")

path = v.UNINSTALL_PATHS[0][1]
half = tmp / "half" / "VALORANT" / "live"
half.mkdir(parents=True)
registry[(path, "InstallLocation")] = str(half)
registry[(path, "UninstallString")] = f'"{rc}" --uninstall-product=valorant'
info = game.detect()
check(info.found_via == "Windows uninstall registry" and not info.installed and info.extra["downloading"]
      and info.launcher == rc, "a folder without the game in it is a download in progress, not an install")
put(half / v.GAME_EXE_REL)
check(game.detect().installed and game.quick_installed(), "...and counts as soon as the game itself is there")

# ---- VALORANT's own log --------------------------------------------------------------------------------------------
A1, A2 = "11111111-2222-3333-4444-555555555555", "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
put(v.LOG_DIR / "ShooterGame.log", f"Branch: release-13.11\nLogged in user changed: {A1}\nLogged in user changed: {A2}\n")
put(v.LOG_DIR / "ShooterGame-backup.log", "")
info = game.detect()
check(info.extra["last_signed_in"] == A2 and info.extra["version"] == "13.11",
      "the last account that signed in and the game version come from the log")

# ---- settings files ------------------------------------------------------------------------------------------------
INI = f"[{v.SECTION}]\nbShouldLetterbox=%s\nResolutionSizeX=1920\nResolutionSizeY=1080\nFullscreenMode=%s\nFrameRateLimit=%s\n"
f1 = put(v.CONFIG_ROOT / f"{A1}-eu" / "WindowsClient" / "GameUserSettings.ini", INI % ("True", 0, "144.0"))
f2 = put(v.CONFIG_ROOT / f"{A2}-eu" / "WindowsClient" / "GameUserSettings.ini", INI % ("True", 0, "oops"))
put(v.CONFIG_ROOT / "WindowsClient" / "GameUserSettings.ini", INI % ("True", 0, "0"))
(v.CONFIG_ROOT / "CrashReportClient").mkdir()
put(v.CONFIG_ROOT / "note.txt", "not a folder")
targets = game.targets(info)
check(len(targets) == 3 and targets[-1].is_default, "two accounts and the default file, the default last")
by_key = {t.key: t for t in targets}
t1, t2 = by_key[f"{A1}-eu"], by_key[f"{A2}-eu"]
check(t2.last_signed_in and not t1.last_signed_in and t1.label == "Account 11111111 · EU", "the account you played last is marked")
now = game.current_settings(info)
check(now["account"].key == t2.key and now["black_bars"] and not now["ready"] and now["fps_limit"] == "Unlimited",
      "what the game is set to now, for the last account (a broken FPS number counts as unlimited)")

backups = BackupManager(tmp / "backups", keep=5)
omen = put(f1.parent / "OmenAI" / "1" / "GameUserSettings.ini", INI % ("True", 0, "144.0"))
original, omen_original = f1.read_bytes(), omen.read_bytes()
prefs = {"window_mode": "windowed_fullscreen", "lock_config": True}
check(not game.target_ready(t1, 1920, 1080, prefs), "a fresh file isn't ready to stretch")
game.apply_target(t1, 1920, 1080, prefs, backups, ("MONITOR\\AAA1111\\{x}\\0001", 1))
text = f1.read_text(encoding="utf-8")
check(game.target_ready(t1, 1920, 1080, prefs) and "bShouldLetterbox=False" in text and "DefaultMonitorIndex=1" in text,
      "Play sets Fill, the window mode and the chosen screen")
check(v.is_read_only(f1), "lock_config keeps the game from changing it")
check("bShouldLetterbox=False" in omen.read_text(encoding="utf-8"), "OMEN AI's copy gets the same values")
check(game.restore_target(t1, backups, (1920, 1080)) == "restored from the original backup"
      and f1.read_bytes() == original and omen.read_bytes() == omen_original,
      "Restore puts both files back byte for byte")

game.apply_target(t1, 1920, 1080, prefs, backups)
game.reset_target(t1, backups)
check(not f1.exists(), "Reset deletes the file after a backup")
gone = {t.key: t for t in game.targets(info)}[f"{A1}-eu"]
check("reset" in gone.current, "a reset account stays in the list")
game.apply_target(gone, 1920, 1080, {"window_mode": "windowed_fullscreen"}, backups)
check(f1.exists() and game.target_ready(gone, 1920, 1080, prefs), "...and Play writes a fresh file for it")
f1.unlink()
check(game.restore_target(gone, backups, (1920, 1080)) == "restored from the original backup" and f1.read_bytes() == original,
      "Restore brings a deleted file back from the backup")
empty = BackupManager(tmp / "no-backups", keep=5)
said = game.restore_target(t2, empty, (1920, 1080))
check("no backup found" in said and "bShouldLetterbox=True" in f2.read_text(encoding="utf-8"),
      "no backup: normal resolution with VALORANT's own black bars")
f2.unlink()
check("nothing to restore" in game.restore_target(t2, empty, (1920, 1080)), "no file and no backup: nothing to do")

# ---- Windows tweaks --------------------------------------------------------------------------------------------------
fso, gpu = game.tweaks(InstallInfo(game_exe=exe))
registry[(v.LAYERS_KEY, str(exe))] = "~ RUNASADMIN"
fso.set_on(True)
check(fso.is_on() and "RUNASADMIN" in registry[(v.LAYERS_KEY, str(exe))], "fullscreen optimizations: other flags are kept")
fso.set_on(False)
check(not fso.is_on() and registry[(v.LAYERS_KEY, str(exe))] == "~ RUNASADMIN", "...and left alone when turned off")
registry.pop((v.LAYERS_KEY, str(exe)))
fso.set_on(True)
fso.set_on(False)
check((v.LAYERS_KEY, str(exe)) not in registry, "...an empty entry is removed")
registry[(v.GPU_PREF_KEY, str(exe))] = "AutoHDREnable=1;"
gpu.set_on(True)
check(gpu.is_on() and "AutoHDREnable=1" in registry[(v.GPU_PREF_KEY, str(exe))], "graphics choice: Auto HDR is kept")
gpu.set_on(False)
check(not gpu.is_on() and "AutoHDREnable=1" in registry[(v.GPU_PREF_KEY, str(exe))], "...also when turned off")
registry.clear()
gpu.set_on(True)
gpu.set_on(False)
check(not registry, "...an empty entry is removed")
check(all(t.unavailable_reason for t in game.tweaks(InstallInfo())), "no game: the tweaks say why they're off")

# ---- starting the game -----------------------------------------------------------------------------------------------
started = []
real_popen = v.subprocess
v.subprocess = types.SimpleNamespace(Popen=started.append)
game.launch(InstallInfo(launcher=rc), {"patchline": "pbe"})
check(started == [[str(rc), "--launch-product=valorant", "--launch-patchline=pbe"]], "Play starts the Riot Client with VALORANT")
try:
    game.launch(InstallInfo(), {})
    check(False, "no Riot Client: refused")
except FileNotFoundError as exc:
    check("Riot Client" in str(exc) and len(started) == 1, "no Riot Client: refused in plain words")
v.subprocess = real_popen

# ---- paths.py: a file is either the old or the new one, never half ---------------------------------------------------
target = put(tmp / "safe" / "settings.json", "old")
paths.atomic_write_text(target, "new")
check(target.read_text() == "new" and len(list(target.parent.iterdir())) == 1, "a safe write leaves no temporary file")
real_replace = paths.os.replace


def refuse(_src, _dst):
    raise PermissionError("in use")


paths.os.replace = refuse
try:
    paths.atomic_write_text(target, "half")
    check(False, "a refused write is reported")
except PermissionError:
    check(target.read_text() == "new" and len(list(target.parent.iterdir())) == 1,
          "a refused write keeps the old file and cleans up after itself")
finally:
    paths.os.replace = real_replace
check(paths.resource_path("assets").is_dir(), "bundled files are found when run from source")
sys._MEIPASS = str(tmp)
check(paths.resource_path("x") == tmp / "x", "...and inside a packaged app")
del sys._MEIPASS
handlers = list(paths.log.handlers)
paths.setup_logging("test.log")
paths.log.info("hello")
for h in [h for h in paths.log.handlers if h not in handlers]:
    h.flush()
    paths.log.removeHandler(h)
    h.close()
check("hello" in (paths.LOG_DIR / "test.log").read_text(encoding="utf-8") and str(paths.LOG_DIR).startswith(str(tmp)),
      "logging writes to its own file in the data folder")
logging.shutdown()

print("ALL PASSED" if not fails else f"FAILED: {len(fails)}")
sys.exit(1 if fails else 0)
