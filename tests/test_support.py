"""Support file (truestretch/support.py) with fakes: no real screens, logs or Desktop are read or written.

What a player sends us must help and must not leak: TrueStretch's own logs + settings, a PC summary, and only the
display-related lines of VALORANT's log with ids and links scrubbed (no chat, no account ids, no nicknames).
"""
import json
import os
import sys
import tempfile
import types
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from truestretch import support                                      # noqa: E402

FAILED = []


def check(c, t):
    print(("PASS " if c else "FAIL ") + t)
    if not c:
        FAILED.append(t)


tmp = Path(tempfile.mkdtemp(prefix="ts-support-"))

# ---- the game log: only display lines, ids and links scrubbed ----------------------------------------------------
game_logs = tmp / "Logs"
game_logs.mkdir()
log = game_logs / "ShooterGame.log"
log.write_text("\n".join([
    "[2026.12.13-10.00.00:000][  0]Log file open, 12/13/26 10:00:00",
    "[2026.12.13-10.00.01:000][  1]LogInit: Branch: release-13.11",
    "[2026.12.13-10.00.02:000][  2]LogChat: Sneaky: gg wp everyone",
    "[2026.12.13-10.00.03:000][  3]LogShooterGameUserSettings: Resolution changed to: 1920x1080",
    "[2026.12.13-10.00.03:500][  3]LogShooterGameUserSettings: Loading settings for 0f3a5c1e-1234-4abc-9def-0123456789ab",
    "[2026.12.13-10.00.04:000][  4]LogMapLoadModel: Update: [Map Name: Ascent | Changed: FALSE] [Map Ready: TRUE]",
    "[2026.12.13-10.00.05:000][  5]Party_FetchPlayer puuid 0f3a5c1e-1234-4abc-9def-0123456789ab",
    "[2026.12.13-10.00.06:000][  6]QueryName: [Pregame_GetMatch], URL [GET https://glz-eu-1.eu.a.pvp.net/pregame/v1/"
    "players/0f3a5c1e-1234-4abc-9def-0123456789ab]",
    "[2026.12.13-10.00.07:000][  7]LogGameFlowStateManager: Transitioning from InGame to MainMenu",
]), encoding="utf-8")
kept = support._game_log_lines(log)
check("Branch: release-13.11" in kept and "Resolution changed to" in kept and "Map Ready: TRUE" in kept
      and "Transitioning from InGame" in kept and "Pregame_GetMatch" in kept, "the display/match lines are kept")
check("gg wp" not in kept and "Sneaky" not in kept, "chat lines are left out")
check("0f3a5c1e" not in kept and "<id>" in kept, "account ids are replaced by <id>")
check("https://" not in kept and "<url>" in kept, "links are replaced by <url>")
check("Party_FetchPlayer" not in kept, "lines that aren't about the display are left out")
check(support._game_log_lines(tmp / "missing.log") == "", "a missing log gives an empty text, no error")

# ---- the Desktop: the user's Desktop (also inside OneDrive), else the home folder --------------------------------
home = tmp / "home"
(home / "OneDrive" / "Desktop").mkdir(parents=True)
old_profile = os.environ.get("USERPROFILE")
os.environ["USERPROFILE"] = str(home)
check(support._desktop() == home / "OneDrive" / "Desktop", "a OneDrive Desktop is found")
(home / "Desktop").mkdir()
check(support._desktop() == home / "Desktop", "the plain Desktop comes first")
os.environ["USERPROFILE"] = str(tmp / "nobody")
check(support._desktop() == Path.home(), "no Desktop folder: the home folder")
if old_profile is None:
    os.environ.pop("USERPROFILE", None)
else:
    os.environ["USERPROFILE"] = old_profile

# ---- the summary and the zip, with a fake engine and fake screens -------------------------------------------------
support.display = types.SimpleNamespace(
    list_displays=lambda: [types.SimpleNamespace(device="\\\\.\\DISPLAY1", title="Main", gpu="Fake GPU",
                                                 vendor="nvidia", native=(1920, 1080))],
    current_mode=lambda dev: "1920x1080@144")
support.displayconfig = types.SimpleNamespace(monitors=lambda: [types.SimpleNamespace(
    device="\\\\.\\DISPLAY1", name="Fake monitor", connection="DisplayPort", native=(1920, 1080), native_hz=144,
    scaling="Full-screen")])


class FakeEngine:
    games = {"valorant": object()}
    running = {"valorant": False}
    pc = types.SimpleNamespace(cpu="Fake CPU", ram_gb=16)

    def gs(self, gid):
        return {"width": 1440, "height": 1080, "nicknames": {"abc": "My main account"}}

    def checks(self, gid):
        return [types.SimpleNamespace(key="scaling", ok=True, detail="Full-screen")]


s = support.summary(FakeEngine())
check(s["version"] and s["displays"][0]["current"] == "1920x1080@144", "the summary lists each screen and its mode")
check(s["monitors"][0]["hz"] == 144 and s["monitors"][0]["connection"] == "DisplayPort", "and each monitor")
check(s["games"]["valorant"]["settings"]["width"] == 1440, "the game's settings are in the summary")
check("nicknames" not in s["games"]["valorant"]["settings"], "account nicknames are left out")
check(s["games"]["valorant"]["checks"] == [("scaling", True, "Full-screen")], "the checks are in the summary")
check(s["pc"]["cpu"] == "Fake CPU", "the PC summary is included")

app_logs = tmp / "applogs"
app_logs.mkdir()
(app_logs / "truestretch.log").write_text("app log", encoding="utf-8")
(app_logs / "truestretch.log.1").write_text("older app log", encoding="utf-8")
settings = tmp / "settings.json"
ACC = "0123abcd-4567-89ef-0123-456789abcdef-eu"
settings.write_text(json.dumps({"app": {"theme": "dark"}, "games": {"valorant": {
    "width": 1440, "nicknames": {ACC: "My main account"}, "account_numbers": {ACC: 1}, "excluded": [ACC], "not_mine": [ACC, ACC],
    "setups": [{"name": "For Anna", "size": [1440, 1080]}]}}}), encoding="utf-8")
(app_logs / "truestretch.log").write_text(f"app log Set up My main account in {ACC}", encoding="utf-8")
support.LOG_DIR, support.SETTINGS_FILE, support.STATE_FILE = app_logs, settings, tmp / "no-session.json"
support.GAME_LOG_DIR = game_logs
out_dir = tmp / "desk"
out_dir.mkdir()
support._desktop = lambda: out_dir
path = support.create_support_file(FakeEngine())
check(path.parent == out_dir and path.name.startswith("TrueStretch-support-") and path.suffix == ".zip",
      "the support file is a zip on the Desktop")
with zipfile.ZipFile(path) as z:
    names = set(z.namelist())
    check({"summary.json", "logs/truestretch.log", "logs/truestretch.log.1", "settings.json",
           "valorant/ShooterGame-display.txt"} <= names, f"the zip holds the summary, logs and settings ({sorted(names)})")
    check("no-session.json" not in names, "a missing session file is skipped")
    check(json.loads(z.read("summary.json"))["games"]["valorant"]["settings"]["height"] == 1080,
          "summary.json reads back")
    own = json.loads(z.read("settings.json"))["games"]["valorant"]
    everything = " ".join(z.read(n).decode("utf-8", "replace") for n in names)
    check(own["width"] == 1440 and own["excluded"] == 1 and own["not_mine"] == 2 and own["setups"] == [{"size": [1440, 1080]}],
          "settings.json says how many accounts, not which")
    check("0123abcd" not in everything and "My main account" not in everything and "For Anna" not in everything,
          "no account code and no name the player gave, in no file of the zip")
    game_txt = z.read("valorant/ShooterGame-display.txt").decode("utf-8")
    check("gg wp" not in game_txt and "0f3a5c1e" not in game_txt, "the zipped game log has no chat and no ids")

settings.write_text("not json", encoding="utf-8")
check(support._settings_file().startswith("unreadable"), "damaged settings are reported, never copied")
settings.unlink()
check(support._settings_file() is None, "no settings file yet: left out")

print("\n" + (f"{len(FAILED)} FAILED" if FAILED else "ALL PASSED"))
sys.exit(1 if FAILED else 0)
