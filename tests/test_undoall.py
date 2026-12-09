"""Undo everything: the plan, the order, real files put back byte for byte, failures that keep what's needed, and a
failed administrator undo keeping its originals. Fakes only: no screen, driver, registry or game is touched."""
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS

os.environ["APPDATA"] = tempfile.mkdtemp(prefix="ts-undoall-")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from truestretch import optimizer as opt_mod, undoall           # noqa: E402
from truestretch.backups import BackupManager                   # noqa: E402

fails = []


def check(c, t):
    print(("PASS " if c else "FAIL ") + t)
    c or fails.append(t)


TMP = Path(os.environ["APPDATA"])
ORIGINAL = b"[a]\r\nx=1\r\n"


class Game:
    id, name, coming_soon = "valorant", "VALORANT", False

    def restore_target(self, t, backups, size):
        t.path.write_bytes(backups.original("valorant", t.key).read_bytes())


class Opt:
    last_undo_failed = ()

    def __init__(self):
        self.data = {"x": {"admin": True}}

    def changes(self):
        return list(self.data)

    def _undo_data(self):
        return self.data

    def undo(self, ids, hwnd):
        log.append("optimizer")
        # an Optimize Max change lives inside a settings file: the original file must win afterwards
        t1.path.write_bytes(b"optimizer wrote this")
        if not self.last_undo_failed:
            self.data = {}


class Engine:
    def __init__(self):
        self.games = {"valorant": Game()}
        self.running = {}
        self.state = NS(stretched=True)
        self.color = NS(off=lambda: None)
        self.color_on = True
        self.backups = BackupManager(TMP / "backups")
        self.settings = NS(app={}, save=lambda: log.append("saved"))
        self.devs = [NS(disabled=True), NS(disabled=False)]
        self._gs = {"prepared": True}

    def gs(self, gid):
        return self._gs

    def targets(self, gid):
        return [t1, t2]

    def target_name(self, gid, t):
        return t.label

    def normal_mode(self, gid):
        return None

    def monitor_devices(self):
        return [(None, d) for d in self.devs]

    def color_settings(self):
        return self.color_on, 50

    def color_active(self):
        return False

    def set_color(self, enabled):
        self.color_on = enabled

    def revert_display(self, why):
        self.state.stretched = False

    def set_monitor_drivers(self, on, hwnd):
        log.append("monitors")
        for d in self.devs:
            d.disabled = False


log = []
t1 = NS(key="k1", label="Main", path=TMP / "one.ini")
t2 = NS(key="k2", label="Untouched", path=TMP / "two.ini")
engine, opt = Engine(), Opt()
t1.path.write_bytes(ORIGINAL)
engine.backups.create("valorant", "k1", "Main", t1.path)
t1.path.write_bytes(b"stretched")
t2.path.write_bytes(b"never changed by TrueStretch")
startup = [True]
undoall.startup_enabled = lambda: startup[0]
undoall.set_startup = lambda on: startup.__setitem__(0, on)

steps = undoall.plan(engine, opt)
keys = [s.key for s in steps]
check(keys == ["desktop", "color", "optimizer", "files:valorant", "monitors", "startup"], f"the whole plan ({keys})")
check(t1.path.read_bytes() == b"stretched" and engine.state.stretched and startup[0], "planning changes nothing")
check([s.key for s in steps if s.admin] == ["optimizer", "monitors"], "permission prompts are announced")
check("1 file " in next(s for s in steps if s.key.startswith("files")).detail,
      "only files TrueStretch changed are listed")
engine.running["valorant"] = True
check("Close VALORANT" in (undoall.why_not(engine) or ""), "refused while VALORANT runs")
engine.running.clear()
check(undoall.why_not(engine) is None, "allowed when it's closed")
results = [undoall.run_step(s) for s in steps]
check(all(r.ok for r in results), "every step works and is checked")
check(t1.path.read_bytes() == ORIGINAL, "the settings file is byte for byte the original")
check(t2.path.read_bytes() == b"never changed by TrueStretch", "a file TrueStretch never changed is left alone")
check(any(b.kind == "auto" and b.path.read_bytes() == b"optimizer wrote this" for b in engine.backups.list()),
      "the version from before the undo is kept as a backup")
check(not any(d.disabled for d in engine.devs) and not startup[0] and not engine.color_on,
      "monitor drivers, start-up and colour are back")
undoall.finish(engine, ["valorant"], keys)
check(engine._gs == {"prepared": False, "undone": True}, "it isn't quietly set up again before the next Play")
check(undoall.plan(engine, opt) == [], "afterwards there's nothing left to undo")

# ---- failures ------------------------------------------------------------------------------------------------
bad = undoall.Step("x", "X", "d", lambda h: None, lambda: True)
check(not undoall.run_step(bad).ok, "a step that changed nothing is not reported as done")


def boom(_h):
    raise PermissionError("Administrator permission was declined.")


r = undoall.run_step(undoall.Step("monitors", "M", "d", boom, lambda: True))
check(not r.ok and "declined" in r.message, "a declined prompt is reported, not raised")
opt.data = {"x": {}}
opt.last_undo_failed = ("Game Mode",)
r = undoall.run_step(next(s for s in undoall.plan(engine, opt) if s.key == "optimizer"))
check(not r.ok and "Game Mode" in r.message and opt.data, "a failed Optimize Max undo is named and kept")
only = Engine()
undoall.finish(only, ["valorant"], ["startup"])
check(only._gs == {"prepared": True}, "undoing only the start-up entry doesn't disarm stretching")

# ---- Optimizer.undo: a failed administrator command must keep the originals (it used to drop them) -------------
o = opt_mod.Optimizer(NS(running={}, games={}))
o.items = [opt_mod.Item("dummy", "Windows", "Dummy", "", "", "", opt_mod.DONE, "", 1)]
o.scan = lambda *a: o.items
real = opt_mod.run_elevated
for code, kept in ((1, True), (0, False), (3010, False)):
    o._save_undo({"svc": {"admin": True, "title": "Service", "undo_cmds": ["x"], "data": None}})
    opt_mod.run_elevated = lambda cmds, hwnd, *a, code=code, **k: code
    done = o.undo(None)
    check((o.changed_ids() == {"svc"}) == kept and (done == []) == kept,
          f"exit code {code}: originals {'kept' if kept else 'cleared'}")
    check(("Service" in o.last_undo_failed) == kept, f"exit code {code}: reported correctly")
opt_mod.run_elevated = real
o._save_undo({})

print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED")
sys.exit(1 if fails else 0)
