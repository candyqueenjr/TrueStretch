"""Optimize Max undo without the scan (2.4.0): every change keeps a self-describing backup in the undo file, so Undo
puts the exact original back even when a later scan no longer lists the setting (VALORANT uninstalled, power plan
switched, program removed). Also: the "Your changes" list, the restart reminder, the after-Optimize summary and the
Delivery Optimization check. Hardware-free: only a scratch key under HKCU\\Software\\TrueStretchTest is written
(and deleted); administrator commands and power-plan writes are captured, not run."""
import os
import sys
import tempfile
import winreg
from datetime import datetime, timedelta
from pathlib import Path

os.environ["APPDATA"] = tempfile.mkdtemp(prefix="ts-undo-")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from truestretch import optimizer as opt                      # noqa: E402
from truestretch import optimizer_more as more                # noqa: E402
from truestretch import powerplan                             # noqa: E402
from truestretch.optimizer import DONE, HKCU, IMPROVE, Item, reg_spec   # noqa: E402

fails = []


def check(c, t):
    print(("PASS " if c else "FAIL ") + t)
    c or fails.append(t)


KEY = r"Software\TrueStretchTest\Undo"


def wipe():
    for sub in (KEY, r"Software\TrueStretchTest"):
        try:
            winreg.DeleteKey(HKCU, sub)
        except OSError:
            pass


def values():
    out = {}
    try:
        with winreg.OpenKey(HKCU, KEY) as k:
            i = 0
            while True:
                try:
                    n, v, t = winreg.EnumValue(k, i)
                except OSError:
                    break
                out[n] = (v, t)
                i += 1
    except OSError:
        pass
    return out


wipe()
with winreg.CreateKeyEx(HKCU, KEY, 0, winreg.KEY_SET_VALUE) as k:
    winreg.SetValueEx(k, "Text", 0, winreg.REG_SZ, "original")
    winreg.SetValueEx(k, "Blob", 0, winreg.REG_BINARY, bytes([2, 0, 0, 0, 9, 8, 7]))
    # "Missing" deliberately absent: undo must delete it again
before = values()


def apply_change():
    with winreg.CreateKeyEx(HKCU, KEY, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, "Text", 0, winreg.REG_SZ, "optimized")
        winreg.SetValueEx(k, "Blob", 0, winreg.REG_BINARY, bytes([3]) + bytes(11))
        winreg.SetValueEx(k, "Missing", 0, winreg.REG_DWORD, 1)


def make_item():
    done = values().get("Text", ("",))[0] == "optimized"
    return Item("t_reg", "Windows", "Test setting", "", "optimized" if done else "original", "optimized",
                DONE if done else IMPROVE, "More FPS", 2, fallback=reg_spec(HKCU, KEY, "Text", "Blob", "Missing"),
                _apply=apply_change, _snapshot=lambda: "own-snapshot",
                _restore=lambda d: (_ for _ in ()).throw(AssertionError("item restore must not run")))


o = opt.Optimizer(None)
listed = {"on": True}


def fake_scan(progress=None):
    o.items = [make_item()] if listed["on"] else []
    o.scanned_at = datetime.now()
    return o.items


o.scan = fake_scan
o.scan()
results = o.apply(["t_reg"])
check(results and results[0][1], "the change is applied and verified")
entry = o._undo_data()["t_reg"]
check(entry.get("from") == "original" and entry.get("to") == "optimized" and entry.get("group") == "Windows",
      "the undo entry keeps what changed (from → to, group) for the Your changes list")
fb = entry.get("fallback") or {}
check(fb.get("kind") == "reg" and fb["backup"][0][2]["Blob"][0] == {"hex": "02000000090807"}
      and fb["backup"][0][2]["Missing"] is None, "the backup is JSON-safe (binary as hex, missing value as None)")

listed["on"] = False                       # the next scan doesn't produce the item any more
o.items = []
done = o.undo()
check(done == ["t_reg"], "Undo works although the scan no longer lists the setting")
check(values() == before, f"registry byte-identical after the fallback undo ({values()} vs {before})")
check(not o.changed_ids(), "the undo file is empty afterwards")
check(not o.last_undo_failed, "nothing reported as failed")

# An old-format entry (no fallback) for a missing item is still reported, not silently dropped.
o._save_undo({"old": {"time": "2026-11-01T10:00:00", "title": "Old change", "data": 1}})
o.undo()
check(o.last_undo_failed == ("Old change",) and "old" in o.changed_ids(),
      "an entry without a backup and without its item is reported and kept")
o._save_undo({})

# Admin changes: the undo commands are stored when the change is made.
def real_cmds(cmds):
    """The player's commands without the per-command exit-code lines run_elevated_each adds (3.3.1)."""
    return [c for c in cmds if not c.startswith("call echo ")]


ran = []
opt.run_elevated = lambda cmds, hwnd=None, *a, **k: ran.append(list(cmds)) or 0
admin_item = Item("t_admin", "Network", "Admin test", "", "A", "B", IMPROVE, "Stable ping", 2, admin=True,
                  restart=True, _admin_cmds=["cmd-apply"], _snapshot=lambda: 8,
                  _admin_undo=lambda d: [f"cmd-undo-{d}"])
listed["on"] = False
o.items = [admin_item]
o.scan = lambda progress=None: o.items
o.apply(["t_admin"])
e2 = o._undo_data().get("t_admin", {})
check(ran and real_cmds(ran[0]) == ["cmd-apply"], "admin change runs its command elevated")
check(e2.get("undo_cmds") == ["cmd-undo-8"] and e2.get("restart") is True,
      "admin entry keeps its undo commands and the restart flag")
check(o.restart_pending() == ["Admin test"], "a restart-needing change is reminded until Windows restarts")
data = o._undo_data()
data["t_admin"]["time"] = (opt.boot_time() - timedelta(minutes=5)).isoformat(timespec="seconds")
o._save_undo(data)
check(o.restart_pending() == [], "a change made before the last restart is not reminded any more")
o.items = []
o.scan = lambda progress=None: []
ran.clear()
o.undo()
check([real_cmds(r) for r in ran] == [["cmd-undo-8"]], f"admin undo uses the stored commands when the item is gone ({ran})")

# A failed admin change that left the value alone is not listed as a change (2.9.0).
opt.run_elevated = lambda cmds, hwnd=None, *a, **k: 1
fail_item = Item("t_admin_fail", "Network", "Admin fail", "", "A", "B", IMPROVE, "Stable ping", 2, admin=True,
                 restart=True, _admin_cmds=["cmd-apply"], _snapshot=lambda: 3, _admin_undo=lambda d: ["cmd-undo"])
o._save_undo({})
o.items = [fail_item]
o.scan = lambda progress=None: o.items           # the re-scan still reports "A"
res = o.apply(["t_admin_fail"])
check(res and not res[0][1], "a failed admin change is reported as failed")
check("t_admin_fail" not in o._undo_data() and o.restart_pending() == [],
      "a failed admin change that changed nothing leaves no entry (no phantom in Your changes / restart note)")
half = Item("t_admin_fail", "Network", "Admin fail", "", "half", "B", IMPROVE, "Stable ping", 2, admin=True,
            _admin_cmds=["cmd-apply"], _snapshot=lambda: 3, _admin_undo=lambda d: ["cmd-undo"])
o.items = [fail_item]
o.scan = lambda progress=None: [half]            # the value moved although the command reported an error
o.apply(["t_admin_fail"])
check("t_admin_fail" in o._undo_data(), "a failed admin change that DID move the value keeps its undo entry")
o._save_undo({})
# Exit code 3010 means "done, restart needed" - a success for apply exactly as it is for undo (2.10.0).
opt.run_elevated = lambda cmds, hwnd=None, *a, **k: 3010
later = Item("t_admin_3010", "Network", "Admin restart", "", "A", "B", IMPROVE, "Stable ping", 2, admin=True,
             _admin_cmds=["cmd-apply"], _snapshot=lambda: 3, _admin_undo=lambda d: ["cmd-undo"])
done_now = Item("t_admin_3010", "Network", "Admin restart", "", "B", "B", DONE, "Stable ping", 2, admin=True)
o.items = [later]
o.scan = lambda progress=None: [done_now]
res = o.apply(["t_admin_3010"])
check(res and res[0][1], "an admin change that ends with 'restart needed' (3010) counts as done")
check(o._undo_data().get("t_admin_3010", {}).get("restart") is True, "…and is remembered as waiting for a restart")
o._save_undo({})
opt.run_elevated = lambda cmds, hwnd=None, *a, **k: ran.append(list(cmds)) or 0

# ---- One exit code per administrator command (3.3.1, Audit 2 F4) --------------------------------------------
import re                                                         # noqa: E402
import subprocess                                                 # noqa: E402
from truestretch import system                                    # noqa: E402


def fake_cmd(codes_by_cmd):
    """A run_elevated stand-in that behaves like cmd.exe: runs each line, writes the per-command code lines."""
    def run(cmds, hwnd=None, *a, **k):
        last = 0
        for line in cmds:
            m = re.match(r'call echo (\d+):%\^errorlevel%:>>"(.+)"$', line)
            if m:
                with open(m.group(2), "a", encoding="ascii") as f:
                    f.write(f"{m.group(1)}:{last}: \n")
                last = 0
            else:
                last = codes_by_cmd.get(line, 0)
        return last
    return run


check(system.code_words(5) == "Windows denied access to that setting" and system.code_words(1234).endswith("1234"),
      "exit codes are said in words")
opt.run_elevated = fake_cmd({"cmd-a": 5, "cmd-b": 0})
item_a = Item("t_a", "Network", "First admin", "", "A", "B", IMPROVE, "Stable ping", 2, admin=True, restart=True,
              _admin_cmds=["cmd-a"], _snapshot=lambda: 1, _admin_undo=lambda d: ["undo-a"])
item_b = Item("t_b", "Network", "Second admin", "", "A", "B", IMPROVE, "Stable ping", 2, admin=True, restart=True,
              _admin_cmds=["cmd-b"], _snapshot=lambda: 1, _admin_undo=lambda d: ["undo-b"])
o._save_undo({})
o.items = [item_a, item_b]
o.scan = lambda progress=None: o.items           # restart items: the re-scan still says "A"
res = {r[0].id: r for r in o.apply(["t_a", "t_b"])}
check(not res["t_a"][1] and "denied access" in res["t_a"][2],
      f"the FIRST command failing is reported for its own item, in words ({res['t_a'][2]!r})")
check(res["t_b"][1], "the second item, whose command worked, is done")
check(set(o._undo_data()) == {"t_b"}, "only the change that worked is in Your changes (no phantom first one)")
o._save_undo({"t_a": {"admin": True, "title": "First admin", "undo_cmds": ["undo-a"], "data": 1},
              "t_b": {"admin": True, "title": "Second admin", "undo_cmds": ["undo-b"], "data": 1}})
o.items = []
o.scan = lambda progress=None: []
opt.run_elevated = fake_cmd({"undo-a": 0, "undo-b": 2})
done = o.undo()
check(done == ["t_a"] and set(o._undo_data()) == {"t_b"} and o.last_undo_failed == ("Second admin",),
      "undo keeps only the change whose command failed (it used to keep or drop all of them)")
o._save_undo({})


def timeout_runner(cmds, hwnd=None, *a, **k):
    raise TimeoutError("The administrator command is still running after 60 seconds.")


opt.run_elevated = timeout_runner
o.items = [item_a]
o.scan = lambda progress=None: o.items
res = o.apply(["t_a"])
check(res and not res[0][1] and "Check again" in res[0][2], "a timed-out admin change says to check again")
check("t_a" in o._undo_data(), "and keeps its undo entry (the command may still finish)")
o._save_undo({})
opt.run_elevated = lambda cmds, hwnd=None, *a, **k: ran.append(list(cmds)) or 0

# Raw Windows errors reach the player in words (3.3.1).
pe = system.plain_error
check(pe(PermissionError(13, "Access is denied", "C:/Users/someone/f.ini", 5)).startswith("Windows denied access")
      and "someone" not in pe(PermissionError(13, "Access is denied", "C:/Users/someone/f.ini", 5)),
      "access denied in words, without the file path")
check("Another program is using" in pe(OSError(22, "The process cannot access the file", "f", 32)),
      "a file in use says to close the program")
check(pe(OSError(22, "Something odd", "C:/x", 4321)) == "Windows said: Something odd.",
      "an unlisted Windows error keeps its words but drops the path")
check(pe(OSError("Couldn't start pnputil (error 2).")) == "Couldn't start pnputil (error 2).",
      "TrueStretch's own worded errors pass through")
check(pe(OSError()).endswith("in the log)."), "an empty error still says something")


def denied():
    raise PermissionError(13, "Access is denied", "C:/Users/someone/Documents/x.ini", 5)


plain_item = Item("t_plain", "Windows", "Plain test", "", "A", "B", IMPROVE, "x", 1, _apply=denied,
                  _snapshot=lambda: 1, _restore=lambda d: None)
o._save_undo({})
o.items = [plain_item]
o.scan = lambda progress=None: o.items
res = o.apply(["t_plain"])
check(res and not res[0][1] and res[0][2].startswith("Windows denied access"),
      f"a failed Optimize change says why in words ({res[0][2]!r})")
o._save_undo({})

# The real cmd.exe (not elevated): the code lines really record each command's own exit code.
folder = Path(tempfile.mkdtemp(prefix="ts-codes-"))
out = folder / "codes.txt"
lines = system.batch_with_codes(["cmd /c exit 5", "cmd /c exit 3010", "cmd /c exit 0", "cmd /c exit -2"], out)
subprocess.run('cmd.exe /c "' + " & ".join(lines) + '"', capture_output=True, timeout=30)
got = system.read_codes(out, 4)
check(got == [5, 3010, 0, -2], f"real cmd.exe records every command's own exit code ({got})")
check(system.read_codes(folder / "missing.txt", 2) == [None, None], "no file -> unknown, never a guess")

# Power-plan and power-mode fallbacks.
writes = []
orig_write = powerplan.write_ac
powerplan.write_ac = lambda sub, setting, value: writes.append((sub, setting, value))
try:
    opt.run_fallback({"kind": "power", "sub": "SUB_PROCESSOR", "setting": "PROCTHROTTLEMIN", "value": 5})
finally:
    powerplan.write_ac = orig_write
check(writes == [("SUB_PROCESSOR", "PROCTHROTTLEMIN", 5)], "power-plan fallback writes the saved value")
try:
    opt.run_fallback({"kind": "nonsense"})
    check(False, "an unknown backup kind raises")
except ValueError:
    check(True, "an unknown backup kind raises (reported as failed, never ignored)")

# Every real registry/power item carries a fallback.
power_items = more.power_items(type("PC", (), {"laptop": False})())
check(all(i.fallback.get("kind") == "power" for i in power_items if i._apply),
      f"all {len([i for i in power_items if i._apply])} power-plan rows carry a power fallback")
for fn in (opt._game_mode, opt._game_dvr, opt._pointer, more.transparency_item):
    it = fn()
    check(it.fallback.get("kind") == "reg", f"{it.id} carries a registry fallback")
check(opt._pointer().fallback.get("after") == "mouse", "mouse acceleration fallback re-applies the live setting")

# changes(): newest first with readable fields.
o._save_undo({"a": {"time": "2026-11-20T10:00:00", "title": "First", "from": "On", "to": "Off", "group": "Windows"},
              "b": {"time": "2026-11-26T10:00:00", "title": "Second"}, "c": {"title": "No time"}})
ch = o.changes()
check([c["id"] for c in ch] == ["b", "a", "c"], "Your changes: newest first, entries without a time last")
check(ch[1]["from"] == "On" and ch[1]["to"] == "Off" and ch[0]["from"] == "", "old entries without from/to still list")
o._save_undo({})

# Delivery Optimization check.
it = more.delivery_item({"mode": 1, "provider": 99, "upload_pct": 50})
check(it.state == DONE, "local network only: already optimal")
it = more.delivery_item({"mode": 3, "provider": 8, "upload_pct": 50})
check(it.state == IMPROVE and it.admin and it.restart and "/d 1" in it._admin_cmds[0], "internet uploads: to do (admin)")
check(it._admin_undo(it._snapshot())[0].endswith("/d 3 /f"), "undo puts 'PCs on the internet' back when set in Settings")
it = more.delivery_item({"mode": 3, "provider": 99})
check("reg delete" in it._admin_undo(it._snapshot())[0], "undo deletes the value when it was Windows' default")
it = more.delivery_item({"mode": 3, "provider": 5})
check(it.state == "info" and not it.can_apply, "set by a policy: shown, never changed")
check(more.delivery_item(None) is None and more.delivery_item({"mode": "x"}) is None, "no data: no row")
check("HKU\\S-1-5-20" in more.DO_KEY, "writes the per-machine Delivery Optimization setting Windows Settings uses")

# After-Optimize summary.
from truestretch.ui.optimize_page import summarize            # noqa: E402
a = Item("x", "Windows", "A", "", "", "", DONE, "More FPS", 2)
b = Item("y", "Windows", "B", "", "", "", DONE, "More FPS", 2, restart=True)
c = Item("z", "Windows", "C", "", "", "", DONE, "Lower input delay", 2)
d = Item("w", "Windows", "D", "", "", "", IMPROVE, "Stable ping", 2)
s = summarize([(a, True, ""), (b, True, ""), (c, True, ""), (d, False, "Windows still reports Off")])
check([i.title for i in s["done"]] == ["A", "B", "C"] and s["failed"][0][1].startswith("Windows"),
      "summary splits done and failed")
check(s["impacts"] == [("More FPS", 2), ("Lower input delay", 1)], "summary counts what improves, most first")
check(s["restart"] == ["B"], "summary lists what needs a restart")

wipe()
print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
