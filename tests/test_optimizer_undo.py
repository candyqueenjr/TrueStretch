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
check(s["by_impact"] == [("More FPS", ["A", "B"]), ("Lower input delay", ["C"])],
      "summary names the changes under what they improve")
check(s["restart"] == ["B"], "summary lists what needs a restart")

# ---- 3.5.0: new power-plan rows (processor maximum state, Intel / AMD graphics power plan), with a fake plan ------
plan = {}
orig_read = powerplan.read_ac
orig_intel_screen = more.intel_screen
more.intel_screen = lambda: True          # (the Intel row on a PC whose Intel chip drives no screen: tested below)
powerplan.read_ac = lambda sub, setting, scheme=None: plan.get((powerplan.as_uuid(sub), powerplan.as_uuid(setting)))


def _set(sub, setting, value):
    plan[(powerplan.as_uuid(sub), powerplan.as_uuid(setting))] = value


try:
    by_id = {i.id: i for i in more.power_items(type("PC", (), {"laptop": True})())}
    check("intel_gfx" not in by_id and "amd_gfx" not in by_id and "wifi_power" not in by_id,
          "no Intel / AMD graphics power setting in the plan: no row at all")
    check(by_id["cpu_max"].state == "unavailable", "processor maximum state missing from the plan: shown as unavailable")
    _set("SUB_PROCESSOR", "PROCTHROTTLEMAX", 99)
    _set(more.INTEL_GFX_SUB, more.INTEL_GFX_SETTING, 1)
    _set(more.AMD_GFX_SUB, more.AMD_GFX_SETTING, 0)
    by_id = {i.id: i for i in more.power_items(type("PC", (), {"laptop": True})())}
    cm = by_id["cpu_max"]
    check(cm.state == IMPROVE and cm.current == "99%" and cm.target == "100%" and cm.level == 3 and cm.can_apply,
          "processor maximum state 99% -> to do, target 100%, high impact")
    check("warmer" in cm.note, "laptop note on the processor row")
    ig = by_id["intel_gfx"]
    check(ig.state == IMPROVE and ig.current == "Balanced" and ig.target == "Maximum performance",
          "Intel graphics power plan Balanced -> to do, target Maximum performance")
    ag = by_id["amd_gfx"]
    check(ag.state == IMPROVE and ag.current == "Force power-saving graphics" and ag.target == "Optimize performance",
          "AMD switchable graphics on power saving -> to do")
    check(all(by_id[k].fallback == {"kind": "power", "sub": s, "setting": st} for k, s, st in
              (("cpu_max", "SUB_PROCESSOR", "PROCTHROTTLEMAX"), ("intel_gfx", more.INTEL_GFX_SUB, more.INTEL_GFX_SETTING),
               ("amd_gfx", more.AMD_GFX_SUB, more.AMD_GFX_SETTING))), "the new rows carry a power fallback for Undo")
    writes = []
    orig_write = powerplan.write_ac
    powerplan.write_ac = lambda sub, setting, value, scheme=None: writes.append((sub, setting, value, scheme))
    try:
        cm._apply(); ig._apply(); ag._apply()
    finally:
        powerplan.write_ac = orig_write
    check([w[:3] for w in writes] == [("SUB_PROCESSOR", "PROCTHROTTLEMAX", 100),
                                      (more.INTEL_GFX_SUB, more.INTEL_GFX_SETTING, 2),
                                      (more.AMD_GFX_SUB, more.AMD_GFX_SETTING, 2)],
          "apply writes 100% / Maximum performance / Optimize performance into the plugged-in values")
    _set("SUB_PROCESSOR", "PROCTHROTTLEMAX", 100)
    _set(more.INTEL_GFX_SUB, more.INTEL_GFX_SETTING, 2)
    _set(more.AMD_GFX_SUB, more.AMD_GFX_SETTING, 3)
    by_id = {i.id: i for i in more.power_items(type("PC", (), {"laptop": False})())}
    check(by_id["cpu_max"].state == DONE and by_id["intel_gfx"].state == DONE, "100% / Maximum performance -> optimized")
    check(by_id["amd_gfx"].state == DONE and by_id["amd_gfx"].current == "Maximize performance",
          "AMD 'Maximize performance' counts as optimized too (never pushed down to 'Optimize')")
    check(all("powrprof" in i.debug[0] for i in by_id.values()), "the new rows name the API in the technical report")
    check(powerplan.as_uuid("PROCTHROTTLEMAX") == powerplan.as_uuid("bc5038f7-23e0-4960-96da-33abaf5935ec"),
          "PROCTHROTTLEMAX is powercfg's alias for Maximum processor state")
    check(len([r for r in more.panel_items("intel") if r.title == "Power plan for graphics"]) == 0,
          "Intel panel list drops 'Power plan for graphics' when the power plan has the Intel setting")
    plan.clear()
    check(any(r.title == "Power plan for graphics" for r in more.panel_items("intel")),
          "...and keeps it when the plan hasn't got it")
    check(all(r.group_note for r in more.panel_items("amd")), "panel rows carry the group's one-sentence note")
finally:
    powerplan.read_ac = orig_read

# ---- 3.5.0: one row for the three accessibility shortcuts, with fake Windows answers ------------------------------
from truestretch import accesskeys as ak                      # noqa: E402

fake = {}            # feature id -> (live dwFlags, registry Flags or None)
calls = []


class _Live:
    def __init__(self, flags):
        self.dwFlags = flags


orig_ak = (ak.read, ak.registry_flags, ak.set_hotkey, ak.snapshot, ak.restore)
ak.read = lambda f: _Live(fake[f.id][0])
ak.registry_flags = lambda f: fake[f.id][1]
ak.set_hotkey = lambda f, on: calls.append(("set", f.id, on)) or fake.__setitem__(
    f.id, ((fake[f.id][0] | ak.HOTKEY) if on else (fake[f.id][0] & ~ak.HOTKEY), 0 if not on else ak.HOTKEY))
ak.snapshot = lambda f: {"live": {"dwFlags": fake[f.id][0]}, "registry": {"Flags": [str(fake[f.id][1]), 1]}}
ak.restore = lambda f, d: calls.append(("restore", f.id, d["live"]["dwFlags"]))
try:
    fake.update({"sticky": (ak.HOTKEY, ak.HOTKEY), "filter": (ak.HOTKEY, ak.HOTKEY), "toggle": (ak.HOTKEY, ak.HOTKEY)})
    rows = more.accessibility_hotkey_items()
    check(len(rows) == 1 and rows[0].id == "hotkeys", "the three shortcuts are one row")
    hk = rows[0]
    check(hk.state == IMPROVE and hk.current == "On" and hk.target == "Off" and hk.can_apply,
          "all three shortcuts on (fresh Windows): On -> Off")
    check(hk.fallback == {"kind": "hotkeys"}, "the row carries a hotkeys fallback")
    snap = hk._snapshot()
    check(set(snap) == {"sticky", "filter", "toggle"} and all("live" in v for v in snap.values()),
          "the snapshot keeps every shortcut's own original")
    hk._apply()
    check([c for c in calls if c[0] == "set"] == [("set", "sticky", False), ("set", "filter", False),
                                                   ("set", "toggle", False)], "apply turns each shortcut off")
    hk2 = more.accessibility_hotkey_items()[0]
    check(hk2.state == DONE and hk2.current == "Off", "re-scan: Off -> optimized")
    calls.clear()
    hk._restore(snap)
    check(sorted(c[1] for c in calls) == ["filter", "sticky", "toggle"] and all(c[2] & ak.HOTKEY for c in calls),
          "undo puts all three originals back")
    calls.clear()
    opt.run_fallback({"kind": "hotkeys", "value": {"toggle": snap["toggle"]}})
    check(calls == [("restore", "toggle", snap["toggle"]["live"]["dwFlags"])],
          "the undo file alone can put a shortcut back (fallback)")

    fake.update({"sticky": (ak.ON | ak.HOTKEY, ak.ON | ak.HOTKEY), "filter": (0, ak.HOTKEY), "toggle": (ak.HOTKEY, 0)})
    hk = more.accessibility_hotkey_items()[0]
    check(hk.state == IMPROVE and hk.current == "1 of 2 on" and "You use Sticky Keys" in hk.note,
          f"a feature in use is left alone and named; the others are counted ({hk.current})")
    calls.clear()
    hk._apply()
    check(sorted(c[1] for c in calls) == ["filter", "toggle"], "apply never touches the feature in use")
    fake.update({"sticky": (0, 0), "filter": (0, 0), "toggle": (0, ak.HOTKEY)})
    hk = more.accessibility_hotkey_items()[0]
    check(hk.state == IMPROVE and hk.current == "Off now, on at sign-in",
          "a shortcut stored for the next sign-in still counts")
    fake.update({"sticky": (0, 0), "filter": (0, 0), "toggle": (0, 0)})
    check(more.accessibility_hotkey_items()[0].state == DONE, "all off: optimized")
    fake.update({"sticky": (ak.ON, ak.ON), "filter": (ak.ON, ak.ON), "toggle": (ak.ON, ak.ON)})
    hk = more.accessibility_hotkey_items()[0]
    check(hk.state == "info" and hk.current == "In use" and not hk.can_apply, "every feature in use: info only")

    # Undo entries written before 3.5.0 (one per shortcut) are still put back.
    calls.clear()
    o.items = more.accessibility_hotkey_items()
    o._save_undo({"hotkey_sticky": {"time": "2026-12-01T10:00:00", "title": "Sticky Keys shortcut (Shift × 5)",
                                    "data": {"live": {"dwFlags": 0x1F}, "registry": {}}}})
    real_scan = o.scan
    o.scan = lambda progress=None: o.items
    try:
        done = o.undo()
    finally:
        o.scan = real_scan
    check(done == ["hotkey_sticky"] and calls == [("restore", "sticky", 0x1F)] and not o.changed_ids(),
          "an old per-shortcut undo entry restores that shortcut and leaves the file")
finally:
    ak.read, ak.registry_flags, ak.set_hotkey, ak.snapshot, ak.restore = orig_ak

# ---- 3.7.3: cooling policy, hybrid-processor scheduling, hard-drive sleep, Intel row only where it matters -------
from truestretch import pcinfo                                # noqa: E402

plan = {}
orig_read, orig_hybrid, orig_ps = powerplan.read_ac, pcinfo.hybrid_cpu, more._ps_json
powerplan.read_ac = lambda sub, setting, scheme=None: plan.get((powerplan.as_uuid(sub), powerplan.as_uuid(setting)))
ps_calls = []


class _Info:
    def __init__(self, folder):
        self.install_dir = folder


class _Eng:
    def __init__(self, folder):
        self.info = {"valorant": _Info(folder)}


def _rows(laptop=True, engine=None):
    return {i.id: i for i in more.power_items(type("PC", (), {"laptop": laptop})(), engine)}


try:
    pcinfo.hybrid_cpu = lambda: False
    more._ps_json = lambda script: ps_calls.append(script) or [{"FriendlyName": "Fast SSD", "MediaType": "SSD",
                                                                 "BusType": "NVMe"}]
    more._DRIVES.clear()
    by_id = _rows()
    check(not {"cooling", "hybrid_sched", "disk_idle"} & set(by_id),
          "cooling / fast cores / hard drive: no row when the plan hasn't got the setting")
    _set("SUB_PROCESSOR", "SYSCOOLPOL", 0)
    _set("SUB_PROCESSOR", "SCHEDPOLICY", 3)
    _set("SUB_DISK", "DISKIDLE", 1200)
    by_id = _rows(engine=_Eng(r"D:\Riot Games\VALORANT\live"))
    cool = by_id["cooling"]
    check(cool.state == IMPROVE and cool.current == "Slows the processor first" and cool.target == "Fans first"
          and cool.can_apply, "cooling on Passive -> to do, target fans first")
    check("warmer" not in cool.note and "battery life is untouched" in cool.note,
          "the cooling row says only the plugged-in value changes")
    check("hybrid_sched" not in by_id, "a processor with one kind of core gets no fast-cores row")
    check("disk_idle" not in by_id and len(ps_calls) == 1, "VALORANT on an SSD: no hard-drive row (one disk lookup)")
    _rows(engine=_Eng(r"D:\Riot Games\VALORANT\live"))
    check(len(ps_calls) == 1, "the disk lookup is remembered per drive letter")
    check(more.storage_item(_Eng(r"D:\Riot Games\VALORANT\live")).state == DONE and len(ps_calls) == 1,
          "the drive row of Your PC uses the same lookup")

    pcinfo.hybrid_cpu = lambda: True
    more._ps_json = lambda script: ps_calls.append(script) or [{"FriendlyName": "Big HDD", "MediaType": 3,
                                                                 "BusType": "SATA"}]
    by_id = _rows(engine=_Eng(r"E:\Games\VALORANT\live"))
    hy, dk = by_id["hybrid_sched"], by_id["disk_idle"]
    check(hy.state == IMPROVE and hy.current == "Efficient cores only" and hy.target == "Automatic" and hy.level == 3,
          "fast + efficient cores, games kept on the efficient ones -> to do, high impact")
    check(dk.state == IMPROVE and dk.current == "Stops after 20 min" and dk.target == "Never stops",
          "VALORANT on a hard drive that Windows stops after 20 minutes -> to do")
    check("E" in ps_calls[-1] and "DriveLetter E" in ps_calls[-1], "the lookup asks about VALORANT's own drive")
    st = more.storage_item(_Eng(r"E:\Games\VALORANT\live"))
    check(st.state == "info" and "hard drive" in st.title and st.current == "Big HDD", "Your PC still names the hard drive")
    check(all(by_id[k].fallback == {"kind": "power", "sub": s, "setting": t} for k, s, t in
              (("cooling", "SUB_PROCESSOR", "SYSCOOLPOL"), ("hybrid_sched", "SUB_PROCESSOR", "SCHEDPOLICY"),
               ("disk_idle", "SUB_DISK", "DISKIDLE"))), "the three rows carry a power fallback for Undo")
    writes = []
    orig_write = powerplan.write_ac
    powerplan.write_ac = lambda sub, setting, value, scheme=None: writes.append((sub, setting, value, scheme))
    try:
        cool._apply(); hy._apply(); dk._apply()
        snap = dk._snapshot()
        dk._restore(snap)
    finally:
        powerplan.write_ac = orig_write
    check([w[:3] for w in writes[:3]] == [("SUB_PROCESSOR", "SYSCOOLPOL", 1), ("SUB_PROCESSOR", "SCHEDPOLICY", 5),
                                         ("SUB_DISK", "DISKIDLE", 0)],
          "apply writes Active / Automatic / never into the plugged-in values")
    check(snap["value"] == 1200 and writes[3][:3] == ("SUB_DISK", "DISKIDLE", 1200),
          "undo writes the exact number of seconds back")
    for value, name in ((0, "All cores"), (1, "Fast cores only"), (2, "Prefers fast cores"), (5, "Automatic")):
        _set("SUB_PROCESSOR", "SCHEDPOLICY", value)
        row = _rows()["hybrid_sched"]
        check(row.state == DONE and row.current == name, f"'{name}' counts as optimized and is left alone")
    _set("SUB_PROCESSOR", "SCHEDPOLICY", 4)
    check(_rows()["hybrid_sched"].state == IMPROVE, "'Prefers efficient cores' -> to do")
    _set("SUB_PROCESSOR", "SYSCOOLPOL", 1)
    _set("SUB_DISK", "DISKIDLE", 0)
    by_id = _rows(engine=_Eng(r"E:\Games\VALORANT\live"))
    check(by_id["cooling"].state == DONE and by_id["disk_idle"].state == DONE
          and by_id["disk_idle"].current == "Never stops", "fans first / never stops -> optimized")
    check(more._minutes(45) == "Stops after 45 s" and more._minutes(0) == "Never stops", "short times read in seconds")
    more._ps_json = lambda script: None
    more._DRIVES.clear()
    check("disk_idle" not in _rows(engine=_Eng(r"E:\Games\VALORANT\live")),
          "Windows won't say what kind of drive it is: no hard-drive row")
    check("disk_idle" not in _rows(engine=_Eng("")) and "disk_idle" not in _rows(engine=None)
          and "disk_idle" not in _rows(engine=_Eng(r"\\server\share\VALORANT")),
          "VALORANT not installed / no engine / a network path: no hard-drive row")
    for alias, guid in (("SYSCOOLPOL", "94d3a615-a899-4ac5-ae2b-e4d8f634367f"),
                        ("SCHEDPOLICY", "93b8b6dc-0698-4d1c-9ee4-0644e900c85d"),
                        ("DISKIDLE", "6738e2c4-e8a5-4a42-b16a-e040e769756e"),
                        ("SUB_DISK", "0012ee47-9041-4b5d-9b77-535fba8b1442")):
        check(powerplan.as_uuid(alias) == powerplan.as_uuid(guid), f"{alias} is powercfg's alias for {guid[:8]}…")

    # The Intel graphics row: laptops always (the Intel chip puts every frame on the screen); a desktop only when a
    # screen is plugged into it.
    _set(more.INTEL_GFX_SUB, more.INTEL_GFX_SETTING, 1)
    more.intel_screen = lambda: False
    check("intel_gfx" in _rows(laptop=True), "laptop: the Intel graphics row stays")
    check("intel_gfx" not in _rows(laptop=False), "desktop with no screen on the Intel chip: no Intel row")
    more.intel_screen = lambda: True
    check("intel_gfx" in _rows(laptop=False), "desktop with a screen on the Intel chip: the row is there")
    more.intel_screen = orig_intel_screen
    from truestretch import display as _display
    orig_list = _display.list_displays
    try:
        _display.list_displays = lambda: [type("D", (), {"vendor": "nvidia"})()]
        check(more.intel_screen() is False, "intel_screen: only an NVIDIA screen -> no")
        _display.list_displays = lambda: [type("D", (), {"vendor": "nvidia"})(), type("D", (), {"vendor": "intel"})()]
        check(more.intel_screen() is True, "intel_screen: one screen on the Intel chip -> yes")
        _display.list_displays = lambda: []
        check(more.intel_screen() is True, "intel_screen: no screen list -> unknown counts as yes")

        def _boom():
            raise RuntimeError("display read failed")
        _display.list_displays = _boom
        check(more.intel_screen() is True, "intel_screen: a failing display read never hides the row")
    finally:
        _display.list_displays = orig_list
finally:
    powerplan.read_ac, pcinfo.hybrid_cpu, more._ps_json = orig_read, orig_hybrid, orig_ps
    more.intel_screen = orig_intel_screen
    more._DRIVES.clear()


# hybrid processors: efficiency classes from Windows' CPU-set list (entries carry their own size)
def _cpu_sets(classes, size=32):
    out = b""
    for c in classes:
        entry = bytearray(size)
        entry[0:4] = size.to_bytes(4, "little")
        entry[18] = c
        out += bytes(entry)
    return out


check(pcinfo.efficiency_classes(_cpu_sets([0] * 16)) == {0}, "16 equal cores: one efficiency class")
check(pcinfo.efficiency_classes(_cpu_sets([1] * 8 + [0] * 8)) == {0, 1}, "8 fast + 8 efficient: two classes")
check(pcinfo.efficiency_classes(b"") == set() and pcinfo.efficiency_classes(bytes(40)) == set(),
      "an empty or broken list is read as nothing (never an endless loop)")
check(pcinfo.hybrid_cpu() in (True, False), f"hybrid_cpu answers on this PC ({pcinfo.hybrid_cpu()})")

# the score the ticked rows are worth
o.items = [Item("a", "Windows", "A", "", "On", "On", DONE, level=3),
           Item("b", "Windows", "B", "", "Off", "On", IMPROVE, level=3, _apply=lambda: None),
           Item("c", "Windows", "C", "", "Off", "On", IMPROVE, level=2, _apply=lambda: None),
           Item("d", "Windows", "D", "", "Off", "On", IMPROVE, level=2, _apply=lambda: None, blocked="VALORANT is running"),
           Item("e", "Inside VALORANT", "E", "", "Off", "On", "in_game", level=3)]
check(o.score() == 30, f"score counts what is done, by impact ({o.score()})")
check(o.score(after=["b"]) == 60 and o.score(after=["b", "c"]) == 80, "score(after=…) adds the ticked rows")
check(o.score(after=["b", "c", "d", "e", "nope"]) == 80, "blocked rows, in-game rows and unknown ids add nothing")

wipe()
print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
