"""Safety nets added in 2.0, tested without touching the real screen, registry or game files:
switching back only forgets the stretch once the screen has really left it (and retries otherwise), the guard
process respects "stay stretched after quitting", in-match scaling is never saved to Windows' display database,
crash-safe writes, damaged files are set aside instead of silently wiping data, and a settings file that can't be
decoded exactly is never written back."""
import json
import os
import sys
import tempfile
import types
from pathlib import Path

os.environ["APPDATA"] = tempfile.mkdtemp(prefix="ts-safety-")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from truestretch import display, displayconfig, engine as eng, paths, settings, watchdog   # noqa: E402
from truestretch.display import DisplayError, Mode                                            # noqa: E402
from truestretch.inifile import IniFile                                                        # noqa: E402

fails = []


def check(c, t):
    print(("PASS " if c else "FAIL ") + t)
    c or fails.append(t)


NATIVE, STRETCH = Mode(1920, 1080, 144), Mode(1440, 1080, 144)


class FakeScreen:
    """Stands in for the display module functions revert_display uses."""

    def __init__(self, current=STRETCH, refuse=False, ignore=False):
        self.current, self.refuse, self.ignore = current, refuse, ignore
        self.calls = []

    def current_mode(self, device=None):
        return self.current

    def available_modes(self, device=None):
        return [NATIVE, STRETCH]

    def set_mode(self, mode, device=None, persist=True):
        self.calls.append(("set", mode, persist))
        if self.refuse:
            raise DisplayError("refused")
        if not self.ignore:
            self.current = mode

    def native_size(self, device=None):
        return NATIVE.size

    def restore_saved_mode(self, device=None):
        self.calls.append(("saved",))
        if not self.ignore:
            self.current = NATIVE


def stub_engine(screen):
    s = types.SimpleNamespace()
    s.state = settings.SessionState()
    s.state.mark_stretched("valorant", r"\\.\DISPLAY1", NATIVE, STRETCH)
    s.games = {"valorant": None}
    s.gs = lambda gid: {"normal": "previous", "width": 1440, "height": 1080}
    s.messages = []
    s.notify = lambda level, text, **kw: s.messages.append((level, text))
    s.changed = types.SimpleNamespace(emit=lambda: None)
    s._revert_retry, s._revert_error_shown = None, False
    s._revert_target = types.MethodType(eng.Engine._revert_target, s)
    s._revert_failed = types.MethodType(eng.Engine._revert_failed, s)
    s._stretch_like = eng.Engine._stretch_like
    s.follow_size = lambda *a, **k: s.messages.append(("size", "looked up again")) and False
    return s


real = {name: getattr(display, name) for name in ("current_mode", "available_modes", "set_mode", "restore_saved_mode",
                                                  "native_size")}
real_scaling = displayconfig.set_scaling
displayconfig.set_scaling = lambda *a, **k: True


def use(screen):
    for name in real:
        setattr(display, name, getattr(screen, name))


try:
    # 1. normal switch back
    screen = FakeScreen()
    use(screen)
    s = stub_engine(screen)
    ok = eng.Engine.revert_display(s, "test")
    check(ok and screen.current == NATIVE and not s.state.stretched, "switch back: native again, stretch forgotten")

    # 2. the screen can't be read (driver reset): keep the record and retry later
    screen = FakeScreen(current=None)
    use(screen)
    s = stub_engine(screen)
    ok = eng.Engine.revert_display(s, "test")
    check(not ok and s.state.stretched and s._revert_retry, "screen unreadable: stretch kept on record, retry planned")
    check(sum(1 for lvl, _ in s.messages if lvl == "error") == 1, "...and the player is told once")
    eng.Engine.revert_display(s, "again")
    check(sum(1 for lvl, _ in s.messages if lvl == "error") == 1, "...not again on the retry")

    # 3. Windows refuses the mode: fall back to Windows' saved mode (never stretched)
    screen = FakeScreen(refuse=True)
    use(screen)
    s = stub_engine(screen)
    ok = eng.Engine.revert_display(s, "test")
    check(ok and ("saved",) in screen.calls and screen.current == NATIVE, "refused: saved-mode fallback used")

    # 4. nothing works: the stretch stays on record (the guard process and the retry still know about it)
    screen = FakeScreen(refuse=True, ignore=True)
    use(screen)
    s = stub_engine(screen)
    ok = eng.Engine.revert_display(s, "test")
    check(not ok and s.state.stretched, "still stretched after every attempt: not forgotten")

    # 5. the player already switched to something else: nothing forced, record cleared
    screen = FakeScreen(current=Mode(1600, 900, 60))
    use(screen)
    s = stub_engine(screen)
    ok = eng.Engine.revert_display(s, "test")
    check(ok and not screen.calls and not s.state.stretched, "desktop no longer stretched: left alone, record cleared")
finally:
    for name, fn in real.items():
        setattr(display, name, fn)
    displayconfig.set_scaling = real_scaling

# ---- in-match scaling is applied without saving -------------------------------------------------------------------
captured = {}
fake_user32 = types.SimpleNamespace(SetDisplayConfig=lambda n, p, nm, m, flags: captured.setdefault("flags", flags)
                                    and 0 or 0)
orig_user32, orig_query, orig_info = displayconfig.user32, displayconfig._query, displayconfig._info


class Path_:
    def __init__(self):
        self.sourceInfo = types.SimpleNamespace(adapterId=0, id=0)
        self.targetInfo = types.SimpleNamespace(scaling=1)


def fake_info(obj, kind, adapter, ident):
    obj.viewGdiDeviceName = r"\\.\DISPLAY1"
    return True


try:
    # a normal (not stretched) screen, whatever this PC or the CI machine really has
    _real_cm, _real_ns = display.current_mode, display.native_size
    display.current_mode = lambda device=None: Mode(1920, 1080, 60)
    display.native_size = lambda device=None: (1920, 1080)
    displayconfig.user32 = fake_user32
    displayconfig._query = lambda: ([Path_()], [], 1, 0)
    displayconfig._info = fake_info
    displayconfig.set_scaling(r"\\.\DISPLAY1", displayconfig.SCALING_STRETCHED, save=False)
    no_save = captured.pop("flags")
    displayconfig.set_scaling(r"\\.\DISPLAY1", displayconfig.SCALING_STRETCHED)
    with_save = captured.pop("flags")
    check(not no_save & displayconfig.SDC_SAVE_TO_DATABASE, "in-match scaling: not saved to Windows' display database")
    check(bool(with_save & displayconfig.SDC_SAVE_TO_DATABASE), "normal scaling change: still saved")
finally:
    displayconfig.user32, displayconfig._query, displayconfig._info = orig_user32, orig_query, orig_info
    display.current_mode, display.native_size = _real_cm, _real_ns

# ---- the guard process respects "stay stretched after quitting" ---------------------------------------------------
st = settings.SessionState()
st.mark_stretched("valorant", r"\\.\DISPLAY1", NATIVE, STRETCH)
st.keep_on_exit()
reverted = []
orig_set = display.set_mode
display.set_mode = lambda *a, **k: reverted.append(a)
try:
    watchdog.run(999999)                 # a pid that doesn't exist: "TrueStretch has ended"
finally:
    display.set_mode = orig_set
check(not reverted and json.loads(paths.STATE_FILE.read_text())["stretched"], "watchdog leaves a kept stretch alone")
settings.SessionState().clear()

# ---- crash-safe writes & damaged files ----------------------------------------------------------------------------
target = Path(os.environ["APPDATA"]) / "atomic.txt"
paths.atomic_write_text(target, "one")
paths.atomic_write_text(target, "two")
leftovers = [p for p in target.parent.iterdir() if p.name.startswith(".atomic.txt.")]
check(target.read_text() == "two" and not leftovers, "atomic write replaces the file and leaves no temp files")

paths.STATE_FILE.write_text("{ broken", encoding="utf-8")
st = settings.SessionState()
check(st.data == {} and paths.STATE_FILE.with_suffix(".broken.json").exists(),
      "damaged session.json is set aside (kept as .broken.json)")

from truestretch import optimizer as opt          # noqa: E402
opt.UNDO_FILE.write_text("[1, 2", encoding="utf-8")
o = opt.Optimizer(types.SimpleNamespace())
o.items = []
check(o._undo_data() == {} and o.undo_broken, "damaged undo file: detected")
try:
    o.apply(["anything"])
    blocked = False
except OSError:
    blocked = True
check(blocked, "...and Optimize refuses to run, so the original values can't be overwritten")

# ---- settings files that can't be decoded exactly are never written back -------------------------------------------
ini_path = Path(os.environ["APPDATA"]) / "GameUserSettings.ini"
ini_path.write_bytes(b"[ScalabilityGroups]\r\nsg.ResolutionQuality=100\r\n")
ini = IniFile(ini_path)
ini.set("ScalabilityGroups", {"sg.ResolutionQuality": "75"})
ini.save()
check(IniFile(ini_path).get("ScalabilityGroups", ["sg.ResolutionQuality"]) == {"sg.ResolutionQuality": "75"}
      and ini_path.read_bytes().endswith(b"\r\n"), "normal ini: saved, CRLF kept")
ini = IniFile(ini_path)
ini.lossy = True                      # what the reader sets when the bytes couldn't be decoded exactly
try:
    ini.save()
    refused = False
except OSError:
    refused = True
check(refused, "lossy ini: refused instead of writing '?' into the player's file")

# ---- 3.0: one failing poll step never stops Game Color / Play Mode from switching back ---------------------------
ran = []
p = types.SimpleNamespace(_poll_errors=set(), notify=lambda *a, **k: ran.append("notify"))


def boom():
    raise OSError("log unreadable")


boom.__name__ = "_poll"
p._poll = boom
p._retry_revert = lambda: ran.append("revert")
p._tick_color = lambda: ran.append("color")
p._tick_power = lambda: ran.append("power")
p._tick_gpu_load = lambda: ran.append("load")
p._watch_installs = lambda: ran.append("installs")
eng.Engine.poll(p)
eng.Engine.poll(p)
check(ran.count("color") == 2 and ran.count("power") == 2 and ran.count("revert") == 2,
      "a step that keeps failing doesn't stop the colour / power / switch-back steps")
check(ran.count("notify") == 1, "...and its error is shown once")

# ---- 3.0: Restore normal really stops stretching ---------------------------------------------------------------------
gs = {"prepared": True, "width": 1440, "height": 1080}
r = types.SimpleNamespace(games={"valorant": types.SimpleNamespace(name="VALORANT",
                                                                   restore_target=lambda *a: "restored")},
                          running={}, state=types.SimpleNamespace(stretched=False), _first_run={"valorant"},
                          settings=types.SimpleNamespace(save=lambda: None), changed=types.SimpleNamespace(emit=lambda: 0),
                          messages=[])
r.gs = lambda gid: gs
r.normal_mode = lambda gid: None
r.selected_targets = lambda gid: []
r.display_for = lambda gid: None
r.notify = lambda level, text, **k: r.messages.append(text)
orig_cm = display.current_mode
display.current_mode = lambda device=None: None
try:
    eng.Engine.restore(r, "valorant")
finally:
    display.current_mode = orig_cm
check(gs["prepared"] is False and gs["undone"] is True and not r._first_run,
      "Restore normal: the next match no longer stretches and closing the game writes nothing back")

# ---- 3.0: the hotkey in VALORANT's menus pauses auto-stretch instead of stretching the desktop -----------------------
h = types.SimpleNamespace(running={"valorant": True}, paused=False, notify=lambda *a, **k: None,
                          changed=types.SimpleNamespace(emit=lambda: 0), stretched=[])
h.is_stretched = lambda gid: False
h.match_state = lambda gid: "menu"
h.stretch_now = lambda gid, why: h.stretched.append(why)
eng.Engine.toggle_stretch(h, "valorant")
check(not h.stretched and h.paused, "hotkey in the menu: no stretch (VALORANT would lock itself), auto-stretch paused")
h.match_state = lambda gid: "in match"
h.paused = False
eng.Engine.toggle_stretch(h, "valorant")
check(h.stretched == ["hotkey"], "hotkey in a match: stretches")

# ---- 3.0: power-plan undo goes back into the plan that was changed ----------------------------------------------------
from truestretch import optimizer_more, powerplan          # noqa: E402
writes = []
orig_write, orig_active = powerplan.write_ac, powerplan.active_scheme
powerplan.write_ac = lambda sub, setting, value, scheme=None: writes.append((value, scheme))
powerplan.active_scheme = lambda: "balanced-guid"
try:
    snap = optimizer_more._power_snapshot(7)
    powerplan.active_scheme = lambda: "high-performance-guid"      # the player switched plans before Undo
    optimizer_more._power_restore("sub", "setting", snap)
    optimizer_more._power_restore("sub", "setting", 5)              # an undo entry from an older version
finally:
    powerplan.write_ac, powerplan.active_scheme = orig_write, orig_active
check(writes[0] == (7, "balanced-guid"), "power undo writes into the plan that was changed, not the active one")
check(writes[1] == (5, None), "...and undo entries saved by older versions still work")

# ---- 3.0: an update whose new version never starts is rolled back -------------------------------------------------------
from truestretch import updater                              # noqa: E402
folder = Path(tempfile.mkdtemp(prefix="ts-rollback-"))
exe = folder / "TrueStretch.exe"
exe.write_bytes(b"new version that won't start")
updater.old_copy(exe).write_bytes(b"old version")
check(updater.roll_back(exe) and exe.read_bytes() == b"old version", "roll back: the previous exe is put back")
check(not updater.roll_back(folder / "launcher.pyw"), "...a source install needs no roll back")
import time as _time                                          # noqa: E402
t0 = _time.time()
check(not updater.started_since(t0 + 1), "no start confirmation yet")
updater.mark_started()
check(updater.started_since(t0), "the new version's start confirmation is seen")

# ---- 3.0: stretch sizes keep the screen's own height ---------------------------------------------------------------------
from truestretch.games import GAMES                           # noqa: E402
v = GAMES[0]
check([(p.width, p.height) for p in v.presets_for(2560, 1440)][1] == (1920, 1440),
      "a 1440p screen gets 1920 × 1440 as Classic 4:3 (not the 1080p sizes)")

# ---- 3.3.1: Undo takes away an ini section that Optimize Max added (it used to leave an empty header) ----------
_sec_dir = Path(tempfile.mkdtemp(prefix="ts-sec-"))
for _name, _raw in (("crlf", b"[A]\r\nx=1\r\n"), ("blank-end", b"[A]\r\nx=1\r\n\r\n"), ("no-newline", b"[A]\nx=1"),
                    ("empty", b"")):
    _f = _sec_dir / f"{_name}.ini"
    _f.write_bytes(_raw)
    _ini = IniFile(_f)
    _tail, _had = _ini.trailing(), _ini.has_section("ScalabilityGroups")
    _ini.set("ScalabilityGroups", {"sg.ShadowQuality": "0"})
    _ini.save()
    _ini = IniFile(_f)
    _ini.set("ScalabilityGroups", {"sg.EffectsQuality": "0"})      # a second change into the same section
    _ini.save()
    _ini = IniFile(_f)                                               # undo newest first
    _ini.remove("ScalabilityGroups", ["sg.EffectsQuality"])
    check(not _ini.drop_section_if_empty("ScalabilityGroups", _tail), f"{_name}: a section still in use is kept")
    _ini.remove("ScalabilityGroups", ["sg.ShadowQuality"])
    check(not _had and _ini.drop_section_if_empty("ScalabilityGroups", _tail), f"{_name}: the empty section goes")
    _ini.save()
    check(_f.read_bytes() == _raw, f"{_name}: the file is byte-identical after undo ({_f.read_bytes()!r})")
_f = _sec_dir / "had-empty.ini"
_f.write_bytes(b"[A]\r\nx=1\r\n\r\n[ScalabilityGroups]\r\n")
check(IniFile(_f).has_section("ScalabilityGroups"), "an empty section that was already there is seen (and kept)")

print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED")
sys.exit(1 if fails else 0)
