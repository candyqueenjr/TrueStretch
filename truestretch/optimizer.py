"""Optimize Max: scans everything on this PC that affects VALORANT's FPS and input delay, lists every change
separately with what it is now, what it should be and why, applies only what the player picks, checks that each
change actually stuck, and can undo every one of them (the original value is kept the first time).

Only real, reversible settings are included - no "FPS boost" placebo, no security settings, no network hacks."""

import ctypes
import json
import subprocess
import winreg
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from . import display, pcinfo
from .inifile import IniFile, set_read_only
from .paths import DATA_DIR, atomic_write_text, log
from .system import (OK_CODES, code_words, count, flag_value, plain_error, flags_with, reg_delete, reg_get, reg_set, run_elevated,
                     run_elevated_each, running_processes)

UNDO_FILE = DATA_DIR / "optimizer-undo.json"
GAME_EXE = "VALORANT-Win64-Shipping.exe"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

DONE, IMPROVE, INFO, UNAVAILABLE, IN_GAME, OPTIONAL = ("done", "improve", "info", "unavailable", "in_game",
                                                      "optional")
GROUPS = ["Windows", "Windows power", "Graphics card", "VALORANT files", "Startup apps", "Background & overlays",
          "Network", "Mouse", "Inside VALORANT", "Inside AMD Software", "Inside Intel Graphics", "Your PC"]


@dataclass
class Item:
    id: str
    group: str
    title: str
    why: str
    current: str
    target: str
    state: str
    impact: str = ""                  # what it improves: "More FPS", "Lower input delay", ...
    level: int = 1                    # 3 high, 2 medium, 1 low
    note: str = ""                    # caveats: restart, admin, game must be closed
    admin: bool = False
    restart: bool = False
    debug: list = field(default_factory=list)       # technical details for the diagnostics view
    link: str = ""                    # for info items that point somewhere (driver download)
    group_note: str = ""              # one sentence shown once under the group's heading (not per row)
    blocked: str = ""                 # why it can't be applied right now
    go: tuple = ()                    # (button text, place) for a row that is about another part of TrueStretch
    off: object = None                # for rows covering several files: the paths that aren't at the target right now
    _apply: object = None             # callable() - does the change
    _snapshot: object = None          # callable() -> json-able undo data
    _restore: object = None           # callable(data) - puts the original back
    _merge: object = None             # callable(first, now) -> undo data covering both (another plan, a new account)
    _admin_cmds: list = field(default_factory=list)            # for admin items: cmd lines to run elevated
    _admin_undo: object = None        # callable(data) -> cmd lines
    # How to put the original back WITHOUT this scan's item (stored in the undo file when the change is made):
    # {"kind": "reg", "keys": [[root, key, [names]]], "after": "mouse"} | {"kind": "power", "sub", "setting"} |
    # {"kind": "overlay"}. Undo uses it when the item is gone (game uninstalled, plan switched, ...).
    fallback: dict = field(default_factory=dict)

    @property
    def can_apply(self):
        return bool(self.state in (IMPROVE, OPTIONAL) and not self.blocked and (self._apply or self._admin_cmds))


# ---- helpers ---------------------------------------------------------------------------------------------

HKCU, HKLM = winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE
ROOT_NAMES = {HKCU: "HKCU", HKLM: "HKLM"}


def _reg(root, key, name, default=None):
    return reg_get(root, key, name, default)


def _reg_dword(root, key, name, value):
    with winreg.CreateKeyEx(root, key, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, int(value))


def _reg_snapshot(root, key, *names):
    out = {}
    for n in names:
        try:
            with winreg.OpenKey(root, key) as k:
                value, kind = winreg.QueryValueEx(k, n)
            out[n] = [value, kind]
        except OSError:
            out[n] = None
    return out


def _reg_restore(root, key, data):
    for n, saved in data.items():
        if saved is None:
            reg_delete(root, key, n)
        else:
            with winreg.CreateKeyEx(root, key, 0, winreg.KEY_SET_VALUE) as k:
                winreg.SetValueEx(k, n, 0, saved[1], saved[0])


def reg_spec(root, key, *names, after=None):
    spec = {"kind": "reg", "keys": [[ROOT_NAMES[root], key, list(names)]]}
    if after:
        spec["after"] = after
    return spec


def _reg_backup(root, key, names):
    """Like _reg_snapshot, but JSON-safe for every value type (REG_BINARY is kept as hex)."""
    out = {}
    for n, saved in _reg_snapshot(root, key, *names).items():
        if saved is not None and isinstance(saved[0], (bytes, bytearray)):
            saved = [{"hex": bytes(saved[0]).hex()}, saved[1]]
        out[n] = saved
    return out


def _reg_put_back(root, key, data):
    clean = {}
    for n, saved in data.items():
        if saved is not None and isinstance(saved[0], dict) and "hex" in saved[0]:
            saved = [bytes.fromhex(saved[0]["hex"]), saved[1]]
        clean[n] = saved
    _reg_restore(root, key, clean)


ROOTS = {"HKCU": HKCU, "HKLM": HKLM}


SECTION_ADDED = ""        # key in a VALORANT ini snapshot: the section didn't exist (value: how the file ended)


def fallback_backup(item, snapshot):
    """What the undo file keeps so the change can be put back even if a later scan no longer lists the item."""
    spec = item.fallback or {}
    kind = spec.get("kind")
    try:
        if kind == "reg":
            out = {"kind": "reg", "backup": [[r, k, _reg_backup(ROOTS[r], k, names)] for r, k, names in spec["keys"]]}
            if spec.get("after"):
                out["after"] = spec["after"]
            return out
        if kind == "power":
            return {"kind": "power", "sub": spec["sub"], "setting": spec["setting"], "value": snapshot}
        if kind == "overlay":
            return {"kind": "overlay", "value": snapshot}
        if kind == "hotkeys":
            return {"kind": "hotkeys", "value": snapshot}
    except Exception:                       # the item's own snapshot is still there; never block the change
        log.exception("fallback backup for %s failed", item.id)
    return None


def run_fallback(fb):
    """Puts a change back from the undo file alone. Raises when it can't."""
    kind = fb.get("kind")
    if kind == "reg":
        for r, k, data in fb["backup"]:
            _reg_put_back(ROOTS[r], k, data)
        if fb.get("after") == "mouse":
            _mouse_apply_registry()
    elif kind == "power":
        from .optimizer_more import _power_restore
        _power_restore(fb["sub"], fb["setting"], fb["value"])
    elif kind == "overlay":
        _overlay_set(fb["value"])
    elif kind == "hotkeys":
        from .optimizer_more import _hotkeys_restore
        _hotkeys_restore(fb["value"])
    else:
        raise ValueError(f"unknown undo kind {kind!r}")


def boot_time():
    """When Windows last started (local datetime)."""
    from datetime import timedelta
    ticks = ctypes.windll.kernel32.GetTickCount64
    ticks.restype = ctypes.c_uint64
    return datetime.now() - timedelta(milliseconds=ticks())


def _dbg(root, key, name, value):
    return f"{ROOT_NAMES[root]}\\{key} → {name} = {value!r}"


# ---- Windows ---------------------------------------------------------------------------------------------

def _game_mode():
    key, name = r"Software\Microsoft\GameBar", "AutoGameModeEnabled"
    raw = _reg(HKCU, key, name)
    on = raw is None or raw != 0
    return Item("game_mode", "Windows", "Game Mode", "Windows gives the game priority over background work (updates, "
                "indexing) and avoids starting driver installs while you play.",
                "On" if on else "Off", "On", DONE if on else IMPROVE, "Steadier FPS", 2,
                debug=[_dbg(HKCU, key, name, raw)], fallback=reg_spec(HKCU, key, name),
                _apply=lambda: _reg_dword(HKCU, key, name, 1),
                _snapshot=lambda: _reg_snapshot(HKCU, key, name),
                _restore=lambda d: _reg_restore(HKCU, key, d))


def _game_dvr():
    k1, n1 = r"System\GameConfigStore", "GameDVR_Enabled"
    k2, n2 = r"Software\Microsoft\Windows\CurrentVersion\GameDVR", "AppCaptureEnabled"
    v1, v2 = _reg(HKCU, k1, n1), _reg(HKCU, k2, n2)
    on = (v1 is None or v1 != 0) or (v2 is not None and v2 != 0)

    def apply():
        _reg_dword(HKCU, k1, n1, 0)
        _reg_dword(HKCU, k2, n2, 0)

    return Item("game_dvr", "Windows", "Xbox Game Bar background recording",
                "Game Bar can keep recording the last minutes of gameplay in the background. That costs FPS and adds "
                "a little delay. Screenshots with Win+Alt+PrtScn keep working.",
                "On" if on else "Off", "Off", IMPROVE if on else DONE, "More FPS", 2,
                debug=[_dbg(HKCU, k1, n1, v1), _dbg(HKCU, k2, n2, v2)], _apply=apply,
                fallback={"kind": "reg", "keys": [["HKCU", k1, [n1]], ["HKCU", k2, [n2]]]},
                _snapshot=lambda: {"a": _reg_snapshot(HKCU, k1, n1), "b": _reg_snapshot(HKCU, k2, n2)},
                _restore=lambda d: (_reg_restore(HKCU, k1, d["a"]), _reg_restore(HKCU, k2, d["b"])))


class GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16), ("Data3", ctypes.c_uint16),
                ("Data4", ctypes.c_uint8 * 8)]

    @classmethod
    def parse(cls, text):
        import uuid
        u = uuid.UUID(text)
        g = cls(u.fields[0], u.fields[1], u.fields[2])
        for i, b in enumerate(u.bytes[8:]):
            g.Data4[i] = b
        return g

    def __str__(self):
        import uuid
        return str(uuid.UUID(bytes_le=bytes(self)))


BEST_PERFORMANCE = "ded574b5-45a0-4f42-8737-46345c09c238"


def _overlay_get():
    g = GUID()
    if ctypes.windll.powrprof.PowerGetActualOverlayScheme(ctypes.byref(g)) != 0:
        raise OSError("power mode unavailable")
    return str(g)


def _overlay_set(text):
    fn = ctypes.windll.powrprof.PowerSetActiveOverlayScheme
    fn.argtypes = [GUID]
    if fn(GUID.parse(text)) != 0:
        raise OSError("Windows didn't accept the power mode")


def _power(pc, engine=None):
    plan = (pc.power_plan or "")
    if plan in ("High performance", "Ultimate performance"):
        return Item("power", "Windows", "Power mode", "Windows runs the processor and graphics at full speed instead of "
                    "saving power.", plan, "Best performance", DONE, "More FPS", 3, debug=[f"power plan: {plan}"])
    try:
        current = _overlay_get()
    except (OSError, AttributeError) as exc:
        return Item("power", "Windows", "Power mode", "Windows runs at full speed instead of saving power.",
                    plan or "Unknown", "Best performance", UNAVAILABLE, "More FPS", 3,
                    note="This version of Windows has no power mode slider.", debug=[str(exc)])
    name = pcinfo.POWER_MODES.get(current.lower(), current)
    ok = current.lower() == BEST_PERFORMANCE
    play_mode = bool(engine is not None and getattr(engine, "play_mode_on", lambda: False)())
    why = ("Windows runs the processor and graphics card at full speed instead of saving power. The biggest single "
           "FPS gain on most laptops.")
    note = "Applies to the current power source (plugged in or battery)."
    state = DONE if ok else IMPROVE
    if not ok and play_mode:
        # Play Mode (Power tab) already raises it to Best performance whenever VALORANT runs and puts it back
        # afterwards - counting it as "to do" here would contradict the Power tab.
        state = DONE
        name = f"{name} · Best while VALORANT runs"
        note = ("Play Mode (VALORANT › Game setup) switches to Best performance while VALORANT runs and back "
                "when you close it. Turn Play Mode off there if you'd rather keep Best performance all the time.")
    elif not ok:
        note += (" Prefer full power only while you play? Turn on Play Mode under VALORANT › Game setup — it "
                 "switches by itself.")
    return Item("power", "Windows", "Power mode", why,
                name, "Best performance", state, "More FPS", 3,
                note=note,
                debug=[f"plan: {plan}", f"power mode overlay: {name}", f"play mode: {play_mode}"],
                _apply=lambda: _overlay_set(BEST_PERFORMANCE), _snapshot=lambda: current,
                fallback={"kind": "overlay"}, go=("Open Power", "power") if getattr(pc, "laptop", False) else (),
                _restore=lambda d: _overlay_set(d))


def _hags(pc):
    key, name = r"SYSTEM\CurrentControlSet\Control\GraphicsDrivers", "HwSchMode"
    raw = _reg(HKLM, key, name)
    if raw is None:
        return Item("hags", "Windows", "Hardware-accelerated GPU scheduling", "Lets the graphics card manage its own "
                    "memory, which lowers delay.", "Not supported", "On", UNAVAILABLE, "Lower input delay", 2,
                    note="Your graphics driver or Windows version doesn't offer it.", debug=[_dbg(HKLM, key, name, raw)])
    on = raw == 2
    cmd = f'reg add "HKLM\\{key}" /v {name} /t REG_DWORD /d 2 /f'
    return Item("hags", "Windows", "Hardware-accelerated GPU scheduling",
                "Lets the graphics card schedule its own work instead of Windows doing it, which lowers delay and "
                "helps NVIDIA Reflex.", "On" if on else "Off", "On", DONE if on else IMPROVE, "Lower input delay", 2,
                note="Needs administrator permission and a restart.", admin=True, restart=True,
                debug=[_dbg(HKLM, key, name, raw)], _admin_cmds=[cmd], _snapshot=lambda: raw,
                _admin_undo=lambda d: [f'reg add "HKLM\\{key}" /v {name} /t REG_DWORD /d {int(d or 1)} /f'])


def _windowed_opt():
    import sys
    key, name = r"Software\Microsoft\DirectX\UserGpuPreferences", "DirectXUserGlobalSettings"
    if sys.getwindowsversion().build < 22000:
        return Item("flip_model", "Windows", "Optimizations for windowed games", "", "Windows 10", "On", UNAVAILABLE,
                    "Lower input delay", 2, note="Windows 11 only.")
    raw = _reg(HKCU, key, name, "") or ""
    on = flag_value(raw, "SwapEffectUpgradeEnable") == "1"

    def apply():        # the other global flags in the string (VRROptimizeEnable, AutoHDREnable ...) are kept
        reg_set(HKCU, key, name, flags_with(_reg(HKCU, key, name, "") or "", "SwapEffectUpgradeEnable", "1"))

    return Item("flip_model", "Windows", "Optimizations for windowed games",
                "TrueStretch runs VALORANT in Windowed fullscreen. This Windows 11 setting gives windowed games the same "
                "low delay as exclusive fullscreen.", "On" if on else "Off", "On", DONE if on else IMPROVE,
                "Lower input delay", 3, debug=[_dbg(HKCU, key, name, raw)], _apply=apply,
                fallback=reg_spec(HKCU, key, name),
                _snapshot=lambda: _reg_snapshot(HKCU, key, name), _restore=lambda d: _reg_restore(HKCU, key, d))


def _gpu_pref(engine, pc):
    info = engine.info.get("valorant")
    exe = str(info.game_exe) if info and info.game_exe else None
    key = r"Software\Microsoft\DirectX\UserGpuPreferences"
    if len(pc.gpus) < 2:
        return Item("gpu_pref", "Windows", "VALORANT on the fast graphics card", "", "One graphics card",
                    "High performance", DONE, "More FPS", 3, note="Only matters on PCs with two graphics chips.")
    if not exe:
        return Item("gpu_pref", "Windows", "VALORANT on the fast graphics card", "", "VALORANT not found",
                    "High performance", UNAVAILABLE, "More FPS", 3)
    raw = _reg(HKCU, key, exe, "") or ""
    pref = flag_value(raw, "GpuPreference")
    on = pref == "2"
    current = {"2": "High performance", "1": "Power saving", "0": "Let Windows decide"}.get(pref, "Let Windows decide")

    def apply():        # Windows keeps its own flags in the same string (AutoHDREnable, AppStatus): keep them
        reg_set(HKCU, key, exe, flags_with(_reg(HKCU, key, exe, "") or "", "GpuPreference", "2"))

    return Item("gpu_pref", "Windows", "VALORANT on the fast graphics card",
                "Your PC has two graphics chips. This makes Windows always run VALORANT on the powerful one.",
                current, "High performance", DONE if on else IMPROVE,
                "More FPS", 3, debug=[_dbg(HKCU, key, exe, raw)],
                _apply=apply, fallback=reg_spec(HKCU, key, exe),
                _snapshot=lambda: _reg_snapshot(HKCU, key, exe), _restore=lambda d: _reg_restore(HKCU, key, d))


def _key_written(root, key):
    """When a registry key was last written (local time), or None."""
    try:
        with winreg.OpenKey(root, key) as k:
            ticks = winreg.QueryInfoKey(k)[2]                    # 100 ns since 1601-01-01 UTC
        return datetime.fromtimestamp((ticks - 116444736000000000) / 1e7)
    except (OSError, OverflowError, ValueError):
        return None


def _render_gpu(engine, log_path=None):
    """Read-only proof for laptops: which graphics chip VALORANT really got at its last start (from the game log)."""
    from . import rendergpu
    from .games.valorant import LOG_DIR
    info = rendergpu.last_start(log_path or LOG_DIR / "ShooterGame.log")
    kind = rendergpu.verdict(info)
    if not kind:
        return None
    chosen, fast = info["chosen"], info["fast"]
    when = f" ({info['started']:%d %b %H:%M})" if info["started"] else ""
    debug = [f"ShooterGame.log{when}: " + "; ".join(f"{a['index']}. {a['name']} {a['mb']} MB 0x{a['vendor']:04x}"
                                                    for a in info["adapters"]), f"chosen: {chosen['name']}"]
    title = "Graphics chip VALORANT used"
    if kind == "fast":
        return Item("render_gpu", "Windows", title, f"VALORANT's own log from its last start{when} confirms it ran on "
                    "your powerful graphics chip.", chosen["name"], "The fast chip", DONE, "More FPS", 3, debug=debug)
    if kind == "basic":
        return Item("render_gpu", "Windows", title, f"At its last start{when} VALORANT ran on Windows' basic display "
                    "driver - no graphics driver was in use, so FPS is very low. This usually means the graphics "
                    "driver is missing or crashed; reinstalling it or restarting the PC fixes it.",
                    chosen["name"], fast["name"] if fast else "Your graphics card", INFO, "More FPS", 3, debug=debug)
    exe = (engine.info.get("valorant").game_exe if engine.info.get("valorant") else None)
    key = r"Software\Microsoft\DirectX\UserGpuPreferences"
    pref = flag_value(_reg(HKCU, key, str(exe), "") or "", "GpuPreference") if exe else None
    written = _key_written(HKCU, key)
    if pref != "2":
        note = "“VALORANT on the fast graphics card” fixes this from the next time VALORANT starts."
    elif info["started"] and written and written > info["started"]:
        note = "The fast graphics card was set after that start - it is used from the next time VALORANT starts."
    else:
        note = ("VALORANT is already set to the fast graphics card, but the laptop gave it the built-in chip. Some "
                "laptops have a graphics mode switch in the manufacturer's app (Eco / iGPU only / Optimus).")
    return Item("render_gpu", "Windows", title, f"At its last start{when} VALORANT ran on the built-in graphics chip, "
                f"not on {fast['name']}. That costs a lot of FPS.", chosen["name"], fast["name"], INFO, "More FPS", 3,
                note=note, debug=debug)


def _fps_cap(engine):
    """The in-game 'Limit FPS Always' cap of the last signed-in account (float), or None when off/unknown."""
    try:
        from . import riotsettings as rs
        targets = [t for t in engine.selected_targets("valorant") if not t.is_default]
        main = next((t for t in targets if t.last_signed_in), targets[0] if targets else None)
        if not main:
            return None
        values = rs.read(rs.riot_settings_path(main.path), rs.FPS_KEYS)
        if not rs._bool(values.get(rs.FPS_KEYS[0])):
            return None
        return rs._num(values.get(rs.FPS_KEYS[1]))
    except Exception:                                # only refines the verdict; never worth failing the row
        return None


def _match_perf(engine, log_dir=None):
    """Read-only: how VALORANT really ran in the last match - average FPS, what limits it (graphics card, processor or
    the FPS cap), stutters and memory - from the game's own per-round statistics in its log. (Before and after Optimize
    Max is a picture since 3.8.2: history.before_after, ui/fps_chart.py.)"""
    from . import matchperf
    from .games.valorant import LOG_DIR
    info = matchperf.latest(log_dir or LOG_DIR)
    if not info:
        return None
    fps = info["fps"]
    kind = matchperf.limit(info, _fps_cap(engine))
    try:
        native = engine.native_mode("valorant")
        hz = native.hz if native else None
    except Exception:
        hz = None
    when = f" ({info['ended']:%d %b %H:%M})" if info["ended"] else ""
    busy = info["gpu_busy"]
    why = [f"VALORANT's own statistics for your last match{when}: {fps:.0f} FPS on average over {info['rounds']} "
           f"round{'s' if info['rounds'] != 1 else ''}."]
    if busy is not None and kind != "cap":
        why.append(f"The graphics card was busy {busy * 100:.0f}% of each frame.")
    if info.get("latency") is not None:
        why.append(f"Game delay: {info['latency']:.1f} ms per frame on average - the part of your input delay the "
                   "game itself adds (VALORANT's own 'engine latency'; mouse and monitor add theirs). More FPS "
                   "lowers it.")
    why.append({"gpu": "Your graphics card sets the FPS: lower graphics quality (Material, Texture, Detail) and the "
                       "stretched resolution give the most extra frames.",
                "cpu": "Your processor sets the FPS, not the graphics card - lowering graphics quality adds little. "
                       "Power settings, startup apps and background programs above matter most.",
                "both": "Processor and graphics card are both close to their limit.",
                "cap": "Your in-game FPS limit sets the FPS."}.get(kind, ""))
    game_thr, other_thr, cpus = matchperf.cpu_split(info)
    if kind in ("cpu", "both") and game_thr is not None and other_thr is not None:
        why.append(_cpu_sentence(game_thr, other_thr, cpus))
    notes = []
    slow = info["slow_share"]
    if slow is not None and slow >= 0.01:
        notes.append(f"{slow * 100:.0f}% of frames were slower than 60 FPS - those are the stutters you feel.")
    if info["memory"] is not None and info["memory"] >= 90:
        notes.append(_memory_note(info))
    if info["hitches"]:
        notes.append(f"{count(info['hitches'], 'shader stutter')}: the first match after a game or driver update is "
                     "normal, they go away.")
    debug = [f"{info['file']}: {info['rounds']} rounds, {info['minutes']:.1f} min, {fps:.1f} FPS, gpu busy "
             f"{busy if busy is None else round(busy, 3)}, slow {slow if slow is None else round(slow, 4)}, memory "
             f"{info['memory']}, hitches {info['hitches']}, limit {kind}, valorant MB {_mb(info['game_mb'])}, total MB "
             f"{_mb(info['total_mb'])}, others MB {_mb(info['others_mb'])}, engine latency {_ms(info.get('latency'))}, "
             f"cpu game {_ms(info.get('game_cpu'))}% sys {_ms(info.get('sys_cpu'))}% -> threads game {_ms(game_thr)} "
             f"others {_ms(other_thr)} of {cpus}"]
    return Item("match_perf", "Your PC", f"Your last match: {fps:.0f} FPS average", " ".join(w for w in why if w),
                f"{fps:.0f} FPS", f"{hz}+ FPS" if hz else "—", INFO, "More FPS", 2, note=" ".join(notes),
                debug=debug, go=("Your matches", "matches"))


def _cpu_sentence(game, others, cpus):
    """How the processor was shared during the match (from the game's own CPU lines), with what to do about it."""
    text = (f"Of your {cpus} processor threads, VALORANT itself kept about {game:.1f} busy on average and your other "
            f"programs about {others:.1f}.")
    if others >= 1.0:
        return text + (" That is processor time taken from the game: the Startup and Background checks above show "
                       "what to close.")
    return text + (" Other programs took little, so the processor's own speed sets your FPS - the power settings "
                   "above keep it at full speed.")


def _mb(v):
    return None if v is None else round(v)


def _ms(v):
    return None if v is None else round(v, 2)


def _gb(mb):
    gb = mb / 1024.0
    return f"{gb:.1f} GB" if gb < 10 else f"{gb:.0f} GB"


def _memory_note(info):
    """The 'memory was full' note, saying whether VALORANT itself or the other programs filled it (from the game's
    own 'Valorant Memory' lines; the plain advice when the log doesn't have them)."""
    full = f"Windows memory was {info['memory']:.0f}% full during the match"
    game, total, others = info.get("game_mb"), info.get("total_mb"), info.get("others_mb")
    if not game or not total or others is None:
        return full + " - close browsers and launchers before playing."
    used = f"{full}: VALORANT itself used {_gb(game)} of your {_gb(total)}, "
    if others >= game:
        return used + (f"other programs about {_gb(others)}. Close browsers, launchers and other apps before playing "
                       "- that frees the most.")
    return used + (f"other programs about {_gb(others)}. The game needs most of it: closing apps helps a little, "
                   "more memory (RAM) helps most.")


def _refresh(engine):
    gid = "valorant"
    d = engine.display_for(gid)
    native = engine.native_mode(gid)
    cur = display.current_mode(d.device if d else None)
    if not d or not native or not cur:
        return None
    stretched = engine.is_stretched(gid)
    best = native.hz
    ok = cur.hz >= best or stretched
    return Item("refresh", "Windows", f"Refresh rate of {d.title}",
                "Your screen can show more pictures per second than Windows is sending it. Higher refresh = smoother "
                "and shows enemies sooner.", f"{cur.hz} Hz", f"{best} Hz", DONE if ok else IMPROVE, "Smoother picture", 3,
                debug=[f"device {d.device}: current {cur}, best native {native}"],
                _apply=lambda: display.set_mode(display.Mode(cur.width, cur.height, best), d.device),
                _snapshot=lambda: cur.to_list(),
                _restore=lambda data: display.set_mode(display.Mode.from_list(data), d.device))


def _mouse_apply_registry():
    """Tells Windows to use the acceleration values now in the registry (no sign-out needed)."""
    key = r"Control Panel\Mouse"
    vals = []
    for n in ("MouseThreshold1", "MouseThreshold2", "MouseSpeed"):
        try:
            vals.append(int(str(_reg(HKCU, key, n, "0") or "0")))
        except ValueError:
            vals.append(0)
    arr = (ctypes.c_int * 3)(*vals)
    ctypes.windll.user32.SystemParametersInfoW(0x0004, 0, arr, 0x01 | 0x02)    # SPI_SETMOUSE, update + notify


def _pointer():
    key = r"Control Panel\Mouse"
    speed, t1, t2 = (_reg(HKCU, key, n) for n in ("MouseSpeed", "MouseThreshold1", "MouseThreshold2"))
    on = str(speed) != "0"

    def apply():
        for n in ("MouseSpeed", "MouseThreshold1", "MouseThreshold2"):
            reg_set(HKCU, key, n, "0")
        arr = (ctypes.c_int * 3)(0, 0, 0)
        ctypes.windll.user32.SystemParametersInfoW(0x0004, 0, arr, 0x01 | 0x02)   # SPI_SETMOUSE, update + notify

    def restore(data):
        _reg_restore(HKCU, key, data)
        _mouse_apply_registry()

    return Item("pointer", "Mouse", "Enhance pointer precision (mouse acceleration)",
                "Makes the cursor move further when you move the mouse faster. VALORANT uses raw input in matches, so "
                "this mostly keeps your menus and desktop aim consistent with your in-game aim.",
                "On" if on else "Off", "Off", IMPROVE if on else DONE, "Consistent aim", 1,
                debug=[_dbg(HKCU, key, "MouseSpeed", speed), _dbg(HKCU, key, "MouseThreshold1", t1),
                       _dbg(HKCU, key, "MouseThreshold2", t2)], _apply=apply,
                fallback=reg_spec(HKCU, key, "MouseSpeed", "MouseThreshold1", "MouseThreshold2", after="mouse"),
                _snapshot=lambda: _reg_snapshot(HKCU, key, "MouseSpeed", "MouseThreshold1", "MouseThreshold2"),
                _restore=restore)


# ---- NVIDIA driver (VALORANT's program profile only) ------------------------------------------------------

def _nvidia_items(pc):
    if not any(g.vendor == "nvidia" for g in pc.gpus):
        vendor = next((g.vendor for g in pc.gpus), "")
        return [Item("gpu_driver_profile", "Graphics card", "Graphics driver settings for VALORANT",
                     "", "—", "—", UNAVAILABLE, "", 1,
                     note=f"Driver profile tuning is available for NVIDIA cards ({vendor.upper() or 'your card'} uses "
                          "the in-game settings below).")]
    from . import nvdrs
    specs = [
        ("nv_power", "Power management mode", nvdrs.PREFERRED_PSTATE, nvdrs.PSTATE_PREFER_MAX,
         {1: "Prefer maximum performance", 5: "Normal", 0: "Adaptive"}, "Keeps the graphics card at full clock speed in "
         "VALORANT instead of slowing down between frames - steadier FPS, fewer drops.", "Steadier FPS", 3),
        ("nv_texture", "Texture filtering - Quality", nvdrs.QUALITY_ENHANCEMENTS, nvdrs.TEXTURE_HIGH_PERFORMANCE,
         {0x14: "High performance", 0xA: "Performance", 0: "Quality", 0xFFFFFFF6: "High quality"},
         "Uses faster texture filtering. You won't see a difference in VALORANT; the graphics card does less work.",
         "More FPS", 1),
        ("nv_vsync", "Vertical sync", nvdrs.VSYNCMODE, nvdrs.VSYNC_FORCE_OFF,
         {nvdrs.VSYNC_FORCE_OFF: "Off", nvdrs.VSYNC_APP: "Use the game's setting", 0x47814940: "On"},
         "VSync waits for the screen before showing each frame, which adds input delay. Forced off for VALORANT.",
         "Lower input delay", 3),
    ]
    from .optimizer_more import nvidia_extra_specs
    specs += nvidia_extra_specs()[0]
    items = []
    try:
        with nvdrs.Drs() as d:
            profile = d.app_profile(GAME_EXE, create_as="VALORANT (TrueStretch)")
            for iid, title, sid, want, names, why, impact, level in specs:
                value, loc = d.get(profile, sid)
                cur = names.get(value, "Driver default" if value is None else hex(value))
                if value is not None and loc not in (0, None):
                    cur += f" (from the {nvdrs.LOCATION_NAMES.get(loc, 'driver')})"

                def apply(sid=sid, want=want):
                    with nvdrs.Drs() as s:
                        p = s.app_profile(GAME_EXE, create_as="VALORANT (TrueStretch)")
                        s.set(p, sid, want)
                        s.save()

                def snapshot(sid=sid):
                    with nvdrs.Drs() as s:
                        v, location = s.get(s.app_profile(GAME_EXE, create_as="VALORANT (TrueStretch)"), sid)
                    return {"value": v if location == 0 else None}

                def restore(data, sid=sid):
                    with nvdrs.Drs() as s:
                        p = s.app_profile(GAME_EXE, create_as="VALORANT (TrueStretch)")
                        if data.get("value") is None:
                            s.delete(p, sid)
                        else:
                            s.set(p, sid, data["value"])
                        s.save()

                items.append(Item(iid, "Graphics card", f"NVIDIA: {title}", why, cur, names[want],
                                  DONE if value == want else IMPROVE, impact, level,
                                  note="Only VALORANT's program profile is changed; other games are untouched.",
                                  debug=[f"NVAPI DRS setting {sid:#010x} = {value if value is None else hex(value)}, "
                                         f"location {loc}"],
                                  _apply=apply, _snapshot=snapshot, _restore=restore))
    except OSError as exc:
        items.append(Item("nv_error", "Graphics card", "NVIDIA driver settings", "", "Couldn't read", "—", UNAVAILABLE,
                          note=f"The NVIDIA driver didn't answer ({exc}). Updating the driver usually fixes this.",
                          debug=[repr(exc)]))
    return items


# ---- VALORANT settings files ---------------------------------------------------------------------------

SG = [  # (key, title, why, level) - Unreal Engine scalability groups VALORANT keeps in GameUserSettings.ini
    ("sg.ShadowQuality", "Shadow quality", "Shadows are one of the most expensive things to draw.", 3),
    ("sg.EffectsQuality", "Effects quality", "Ability and smoke effects. Low keeps them clear and cheap.", 2),
    ("sg.PostProcessQuality", "Post-processing quality", "Screen-wide effects like bloom - extra work, no advantage.", 2),
    ("sg.TextureQuality", "Texture quality", "Lower texture detail; matters most on cards with little memory.", 1),
    ("sg.ShadingQuality", "Shading quality", "How detailed surfaces and materials are lit.", 2),
    ("sg.AntiAliasingQuality", "Anti-aliasing quality", "Edge smoothing work done every frame.", 1),
    ("sg.ViewDistanceQuality", "View distance", "How much detail far-away objects keep.", 1),
    ("sg.FoliageQuality", "Foliage quality", "Plants and small scenery details.", 1),
]
QUALITY_NAMES = {"0": "Low", "1": "Medium", "2": "High", "3": "Epic"}


def _valorant_items(engine):
    game = engine.games.get("valorant")
    info = engine.info.get("valorant")
    if not game or not info or not info.installed:
        return []
    targets = [t for t in engine.selected_targets("valorant") if t.path.exists()]
    if not targets:
        return [Item("val_files", "VALORANT files", "VALORANT graphics settings", "", "No settings yet", "—",
                     UNAVAILABLE, note="Play VALORANT once; then these can be optimized.")]
    running = engine.running.get("valorant")
    blocked = "Close VALORANT first — it saves its own settings when it closes." if running else ""
    from .games.valorant import SECTION
    items = []
    main = next((t for t in targets if t.last_signed_in), targets[0])    # stable: not "last file written"

    def writer(section, values):
        def apply():
            for t in targets:
                _write_ini(game, engine, t, section, values)
        return apply

    def snap(section, keys):
        def snapshot():          # every account file AND the copies HP OMEN AI keeps, so Undo restores all of them
            files = [t.path for t in targets] + [c for t in targets for c in game.optimizer_copies(t)]
            out = {}
            for f in files:
                ini = IniFile(f)
                out[str(f)] = {k: ini.get(section, keys).get(k) for k in keys}
                if not ini.has_section(section):
                    # The section will be added: remember how the file ended so Undo can take it away byte for byte.
                    out[str(f)][SECTION_ADDED] = ini.trailing()
            return out
        return snapshot

    def restore(section):
        def _restore(data):
            for path, values in data.items():
                p = Path(path)
                if p.exists():
                    set_read_only(p, False)
                    ini = IniFile(p)
                    values = dict(values)
                    added = values.pop(SECTION_ADDED, None)     # str: the section didn't exist before this change
                    present = {k: v for k, v in values.items() if v is not None}
                    missing = [k for k, v in values.items() if v is None]
                    if present:
                        ini.set(section, present)
                    if missing:                      # the key didn't exist before: remove it again
                        ini.remove(section, missing)
                    if added is not None:            # and the section it went into: removed once it's empty
                        ini.drop_section_if_empty(section, added)
                    ini.save()
        return _restore

    def per_account(section, key):
        """{target: raw value} for every account, and the label shown: the last signed-in account's value, plus how
        many other accounts differ."""
        values = {str(t.path): IniFile(t.path).get(section, [key]).get(key) for t in targets}
        names = {str(t.path): engine.target_name("valorant", t) for t in targets}
        return values, [f"{names[p]}: {key} = {v!r}" for p, v in values.items()]

    def shown(values, names):
        raw = values.get(str(main.path))
        text = names.get(raw, raw) if raw is not None else "Not set"
        others = {v for p, v in values.items() if p != str(main.path) and v is not None and v != raw}
        return text + (" (other accounts differ)" if others else "")

    values, dbg = per_account(SECTION, "bUseVSync")
    any_on = any((v or "False").lower() == "true" for v in values.values())
    items.append(Item("val_vsync", "VALORANT files", "VSync in VALORANT", "Waits for the screen before every frame - "
                      "adds input delay. Competitive players keep it off.",
                      shown({t: ("On" if (v or "False").lower() == "true" else "Off") for t, v in values.items()}, {}),
                      "Off", IMPROVE if any_on else DONE, "Lower input delay", 3, blocked=blocked,
                      note=f"All {count(len(targets), 'account')} on this PC.", debug=dbg,
                      _apply=writer(SECTION, {"bUseVSync": "False"}), _snapshot=snap(SECTION, ["bUseVSync"]),
                      _merge=_both, off={p for p, v in values.items() if (v or "False").lower() == "true"},
                      _restore=restore(SECTION)))
    for key, title, why, level in SG:
        values, dbg = per_account("ScalabilityGroups", key)
        if all(v is None for v in values.values()):
            continue
        all_low = all(v in (None, "0") for v in values.values())
        items.append(Item(f"val_{key}", "VALORANT files", title, why + " Set to Low for maximum FPS.",
                          shown(values, QUALITY_NAMES), "Low", DONE if all_low else IMPROVE, "More FPS", level,
                          blocked=blocked, note=f"All {count(len(targets), 'account')} on this PC.", debug=dbg,
                          _apply=writer("ScalabilityGroups", {key: "0"}), _merge=_both,
                          off={p for p, v in values.items() if v not in (None, "0")},
                          _snapshot=snap("ScalabilityGroups", [key]), _restore=restore("ScalabilityGroups")))
    from .optimizer_more import MORE_VALORANT
    for section, key, title, want, names, why, impact, level in MORE_VALORANT:
        values, dbg = per_account(section, key)
        if all(v is None for v in values.values()):
            continue
        ok = all(v in (None, want) for v in values.values())
        items.append(Item(f"val_{key}", "VALORANT files", title, why, shown(values, names), names.get(want, want),
                          DONE if ok else IMPROVE, impact, level, blocked=blocked,
                          note=f"All {count(len(targets), 'account')} on this PC.", debug=dbg,
                          _apply=writer(section, {key: want}), _snapshot=snap(section, [key]), _merge=_both,
                          off={p for p, v in values.items() if v not in (None, want)},
                          _restore=restore(section)))
    return items


def _both(first, now):
    """Undo data for a row that is set again: the first original of everything known, plus what joined since (an account
    that signed in later, a shortcut that was in use then)."""
    return {**now, **first} if isinstance(first, dict) and isinstance(now, dict) else first


def _write_ini(game, engine, target, section, values):
    set_read_only(target.path, False)
    engine.backups.create(game.id, target.key, target.label, target.path)
    ini = IniFile(target.path)
    ini.set(section, values)
    ini.save()
    for i, copy in enumerate(game.optimizer_copies(target)):     # HP OMEN AI keeps its own copy and restores it
        try:
            set_read_only(copy, False)
            c = IniFile(copy)
            c.set(section, values)
            c.save()
        except OSError:
            pass


def _in_game_items(engine):
    """Settings VALORANT keeps in the Riot account (Video > Graphics Quality, FPS limit): read from the last signed-in
    account's RiotUserSettings.ini and shown with the exact place to change them - only the game can change them."""
    from .riotsettings import ingame_items, riot_settings_path
    targets = [t for t in engine.selected_targets("valorant") if not t.is_default and t.path.parent.parent.is_dir()]
    if not targets:
        return ingame_items(None)
    main = next((t for t in targets if t.last_signed_in), targets[0])
    native = engine.native_mode("valorant")
    return ingame_items(riot_settings_path(main.path), native.hz if native else None,
                        engine.target_name("valorant", main))


# ---- informational checks ------------------------------------------------------------------------------

def _info_items(engine, pc):
    items = []
    if pc.laptop and pc.on_battery:
        items.append(Item("battery", "Your PC", "Laptop is on battery", "On battery, Windows and the graphics card "
                          "limit performance a lot.", "Battery", "Plugged in", INFO, "More FPS", 3,
                          note="Plug the charger in while you play.", go=("Open Power", "power")))
    for g in pc.gpus:
        days = g.driver_age_days
        if days and days > 180:
            items.append(Item(f"driver_{g.vendor}", "Your PC", f"{g.name}: graphics driver is {days // 30} months old",
                              "New drivers often bring VALORANT performance fixes.", g.friendly_driver, "Latest",
                              INFO, "More FPS", 2, link=pcinfo.DRIVER_PAGES.get(g.vendor, "")))
    try:
        hvci = reg_get(HKLM, r"SYSTEM\CurrentControlSet\Control\DeviceGuard\Scenarios\HypervisorEnforcedCodeIntegrity",
                       "Enabled")
    except OSError:
        hvci = None
    if hvci == 1:
        items.append(Item("hvci", "Your PC", "Memory integrity is on", "This Windows security feature can cost a "
                          "few percent of FPS, mostly on older processors. It is not part of Riot's TPM + Secure "
                          "Boot rule, and TrueStretch never changes security settings - keeping it on is fine.",
                          "On", "On is fine", INFO, "Few % FPS", 1,
                          debug=["HKLM\\...\\HypervisorEnforcedCodeIntegrity → Enabled = 1"]))
    info = engine.info.get("valorant")
    if info and info.install_dir:
        free = pcinfo.disk_free_gb(str(info.install_dir))
        if free is not None and free < 15:
            items.append(Item("disk", "Your PC", f"Only {free:.0f} GB free on VALORANT's drive", "Updates need space "
                              "and a nearly full drive slows loading.", f"{free:.0f} GB", "15 GB or more", INFO,
                              "Faster loading", 1))
    if pc.ram_gb and pc.ram_gb < 8:
        items.append(Item("ram", "Your PC", f"{pc.ram_gb:.0f} GB memory", "VALORANT runs best with 8 GB or more. "
                          "Close browsers and launchers while playing.", f"{pc.ram_gb:.0f} GB", "8 GB+", INFO, "", 2))
    return items


# ---- the optimizer -------------------------------------------------------------------------------------

class Optimizer:
    def __init__(self, engine):
        self.engine = engine
        self.items = []
        self.scanned_at = None
        self.history = []                  # (time, text) of every change, for the diagnostics view

    # undo store ------------------------------------------------------------
    undo_broken = False                    # the undo file was unreadable: block Apply so originals aren't lost
    last_undo_failed = ()                  # titles of changes the last Undo couldn't put back (shown to the player)

    def _undo_data(self):
        try:
            data = json.loads(UNDO_FILE.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("not a JSON object")
            return data
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as exc:
            log.error("optimizer-undo.json unreadable (%s)", exc)
            try:
                UNDO_FILE.replace(UNDO_FILE.with_suffix(".broken.json"))
            except OSError:
                pass
            self.undo_broken = True
            return {}

    def _save_undo(self, data):
        atomic_write_text(UNDO_FILE, json.dumps(data, indent=1, default=str))

    def changed_ids(self):
        return set(self._undo_data())

    def applied_since(self):
        """When the oldest Optimize Max change that is still in place was made (local datetime), or None."""
        times = []
        for entry in self._undo_data().values():
            try:
                times.append(datetime.fromisoformat(entry["time"]))
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
        return min(times) if times else None

    # scanning --------------------------------------------------------------
    def steps(self, pc):
        """[(label, callable)] - every check, in the order the scan runs them (shown live in the UI)."""
        from . import optimizer_more as more
        e = self.engine
        d = e.display_for("valorant")
        vendor = d.vendor if d else ""
        return [
            ("Windows power mode", lambda: _power(pc, e)),
            ("Power plan: processor, cooling, graphics, USB, PCI Express, Wi-Fi", lambda: more.power_items(pc, e)),
            ("Game Mode", _game_mode),
            ("Xbox Game Bar recording", _game_dvr),
            ("GPU scheduling", lambda: _hags(pc)),
            ("Windowed game optimizations", _windowed_opt),
            ("Graphics card preference", lambda: _gpu_pref(e, pc)),
            ("Graphics chip VALORANT used", lambda: _render_gpu(e)),
            ("Screen refresh rate", lambda: _refresh(e)),
            ("Transparency effects", more.transparency_item),
            ("Page file", lambda: more.page_file_item(pc)),
            ("Pending Windows restart", more.pending_restart_item),
            ("Mouse acceleration", _pointer),
            ("Keyboard shortcut pop-ups (Sticky, Filter, Toggle Keys)", more.accessibility_hotkey_items),
            ("NVIDIA driver profile", lambda: _nvidia_items(pc)),
            ("VALORANT settings files", lambda: _valorant_items(e)),
            ("Startup apps", more.startup_items),
            ("Overlays", more.overlay_items),
            ("Programs using lots of memory", more.memory_hog_items),
            ("Memory speed and channels", more.memory_items),
            ("Drive VALORANT is installed on", lambda: more.storage_item(e)),
            ("Network connection", more.network_item),
            ("Windows Update uploads (Delivery Optimization)", more.delivery_item),
            ("Graphics drivers, battery, memory integrity", lambda: _info_items(e, pc)),
            ("Your last match (VALORANT's own statistics)", lambda: _match_perf(e)),
            ("Settings inside VALORANT", lambda: _in_game_items(e)),
            ("Graphics panel settings", lambda: more.panel_items(vendor) if vendor in ("amd", "intel") else []),
        ]

    def scan(self, progress=None):
        """Runs every check. progress(index, total, label) is called before each one."""
        pc = self.engine.pc if getattr(self.engine, "pc", None) else pcinfo.scan()
        steps = self.steps(pc)
        items = []
        for n, (label, fn) in enumerate(steps):
            if progress:
                progress(n, len(steps), label)
            try:
                result = fn()
            except Exception as exc:                 # one broken check must never hide the others
                log.exception("Optimizer check '%s' failed", label)
                result = Item(f"error_{n}", "Your PC", f"Check failed: {label}", "", "Error", "—", UNAVAILABLE,
                              note=str(exc), debug=[repr(exc)])
            if result is None:
                continue
            items.extend(result if isinstance(result, list) else [result])
        if progress:
            progress(len(steps), len(steps), "Done")
        self.items = items
        self.scanned_at = datetime.now()
        self._note_held()
        return items

    # what didn't stay ------------------------------------------------------
    def _note_held(self):
        """Remember which of TrueStretch's changes were really in place in a scan. Only those can be called "changed
        back" later: a change that never worked is something else."""
        undo = self._undo_data()
        fresh = [i for i in self.items if i.state == DONE and i.id in undo and not undo[i.id].get("held")]
        for item in fresh:
            undo[item.id]["held"] = True
            if item.id == "power":                   # Windows keeps one power mode plugged in and one on battery
                undo[item.id]["battery"] = self._on_battery()
            undo[item.id].pop("left", None)
        if fresh:
            try:
                self._save_undo(undo)
            except OSError as exc:                   # only the notice depends on it; a scan never fails over it
                log.warning("Couldn't note what is in place: %s", exc)

    @staticmethod
    def _on_battery():
        from . import playmode
        try:
            return bool(playmode.power().on_battery)
        except Exception:                            # can't tell: treated as plugged in, like a desktop PC
            return False

    def went_back(self):
        """The rows TrueStretch had set, that were in place, and that aren't any more: an update of Windows, a driver or
        a program put them back, or the player did. Nothing while a restart is still due or the player said to leave it."""
        waiting = {c["id"] for c in self.changes() if c["restart_pending"]}
        out = []
        for iid, entry in self._undo_data().items():
            item = self.get(iid)
            if (item is None or not entry.get("held") or not item.can_apply or iid in waiting
                    or item.target != entry.get("to") or entry.get("left") == item.current):
                continue
            if iid == "power" and entry.get("battery") != self._on_battery():
                continue                             # the charger went in or out: that is the other mode
            if item.off is not None and not set(item.off) & set(entry.get("data") or {}):
                continue                             # only an account that is new since then: nothing changed back
            out.append(item)
        return sorted(out, key=lambda i: -i.level)

    def leave(self, ids):
        """The player wants these the way they are now: not reported again unless they change once more."""
        undo = self._undo_data()
        for iid in ids:
            item = self.get(iid)
            if iid in undo and item is not None:
                undo[iid]["left"] = item.current
                self._record(f"{item.title}: left at {item.current}")
        self._save_undo(undo)

    def left_ids(self):
        return {iid for iid, entry in self._undo_data().items() if entry.get("left") is not None}

    @staticmethod
    def _set_again(entry, item):
        """A row that already has its original stored is set once more: keep the FIRST original, add what it doesn't
        cover (another power plan, a new account), and count the restart from now."""
        if item.id == "power":
            entry.pop("held", None)                  # noted anew by the next scan, with today's power source
        if item._merge and item._snapshot:
            entry["data"] = item._merge(entry.get("data"), item._snapshot())
            if isinstance(entry.get("fallback"), dict) and "value" in entry["fallback"]:
                entry["fallback"]["value"] = entry["data"]
        entry["again"] = datetime.now().isoformat(timespec="seconds")
        entry.pop("left", None)

    def score(self, after=()):
        """0-100: how much of what TrueStretch can optimize automatically already is (weighted by impact).
        `after`: ids counted as already done - the score the player gets by applying those rows."""
        auto = [i for i in self.items if i.state in (DONE, IMPROVE) and (i._apply or i._admin_cmds or
                                                                          i.state == DONE)
                and not i.group.startswith("Inside")]        # in-game / panel settings: shown, not ours to change
        total = sum(i.level for i in auto)
        after = set(after)
        done = sum(i.level for i in auto if i.state == DONE or (i.id in after and i.can_apply))
        return round(100 * done / total) if total else 100

    def get(self, iid):
        return next((i for i in self.items if i.id == iid), None)

    def _record(self, text):
        self.history.append((datetime.now(), text))
        log.info("Optimizer: %s", text)

    # applying --------------------------------------------------------------
    def apply(self, ids, hwnd=None):
        """Apply the chosen items. Returns [(item, ok, message)]. Each change is verified by scanning again."""
        chosen = [self.get(i) for i in ids]
        chosen = [i for i in chosen if i and i.can_apply]
        undo = self._undo_data()
        if self.undo_broken:
            # Never overwrite lost originals with already-optimized values: refuse until the file is sorted out.
            raise OSError("TrueStretch's undo list was damaged (kept as optimizer-undo.broken.json), so nothing was "
                          "changed. Press Check again; if it keeps happening, send the report from the Technical "
                          "report button.")
        results = []
        admin = [i for i in chosen if i._admin_cmds]
        for item in [i for i in chosen if not i._admin_cmds]:
            try:
                if item.id not in undo and item._snapshot:
                    undo[item.id] = self._entry(item, item._snapshot())
                    self._save_undo(undo)
                elif item.id in undo:
                    self._set_again(undo[item.id], item)
                    self._save_undo(undo)
                item._apply()
                if item.restart and item.id in undo:
                    undo[item.id]["restart"] = True
                    self._save_undo(undo)
                results.append((item, True, ""))
            except Exception as exc:
                log.exception("Applying %s failed", item.id)
                results.append((item, False, plain_error(exc)))
        fresh_admin = {}                    # admin items with no undo entry before this run: id -> value before
        still_running = set()               # admin items whose commands timed out (may still finish)
        if admin:
            for item in admin:
                if item.id not in undo:
                    fresh_admin[item.id] = item.current
                    undo[item.id] = self._entry(item, item._snapshot() if item._snapshot else None, admin=True)
            try:
                # One UAC prompt for every admin item, but one exit code PER COMMAND: before 3.3.1 only the last
                # command's code counted, so a failed change earlier in the batch was reported (and kept) as done.
                codes = run_elevated_each([c for i in admin for c in i._admin_cmds], hwnd, runner=run_elevated)
                pos = 0
                for item in admin:
                    own = codes[pos:pos + len(item._admin_cmds)]
                    pos += len(item._admin_cmds)
                    bad = [c for c in own if c is not None and c not in OK_CODES]
                    done = not bad
                    if done and item.id not in fresh_admin:
                        self._set_again(undo[item.id], item)
                    if done and (item.restart or 3010 in own):
                        undo[item.id]["restart"] = True
                    results.append((item, done, "" if done else code_words(bad[0])))
                self._save_undo(undo)
            except TimeoutError as exc:
                # The elevated commands may still finish: keep their undo entries (never drop a possible original).
                for item in admin:
                    still_running.add(item.id)
                    results.append((item, False, f"{exc} Press Check again in a minute to see whether it worked."))
                self._save_undo(undo)
            except (PermissionError, OSError) as exc:
                for item in admin:
                    results.append((item, False, plain_error(exc)))
        verified = self._verify(results)
        # An administrator change that failed (UAC declined later, a command's error) and left the value as it was
        # is not a change: before 2.9.0 its entry stayed in the undo file, so "Your changes" listed it, the restart
        # reminder named it and Undo ran its commands. Keep the entry only when the value did move (half done).
        phantom = [after.id for after, ok, _ in verified
                   if not ok and after.id in fresh_admin and after.id not in still_running
                   and after.current == fresh_admin[after.id]]
        if phantom:
            current = self._undo_data()
            for iid in phantom:
                current.pop(iid, None)
            self._save_undo(current)
        return verified

    @staticmethod
    def _entry(item, data, admin=False):
        """One undo-file entry: the item's own snapshot plus enough to show and undo it without a scan."""
        entry = {"time": datetime.now().isoformat(timespec="seconds"), "title": item.title, "data": data,
                 "group": item.group, "from": item.current, "to": item.target, "impact": item.impact}
        if admin:
            entry["admin"] = True
            if item._admin_undo:
                try:
                    entry["undo_cmds"] = list(item._admin_undo(data))
                except Exception:
                    log.exception("undo commands for %s", item.id)
        fb = fallback_backup(item, data)
        if fb:
            entry["fallback"] = fb
        return entry

    def changes(self):
        """Every change TrueStretch made that is still in place, newest first:
        [{id, title, group, time (datetime or None), from, to, impact, restart_pending}]."""
        try:
            booted = boot_time()
        except (OSError, AttributeError, ValueError, OverflowError):
            booted = None
        out = []
        for iid, entry in self._undo_data().items():
            when, last = _time(entry.get("time")), _time(entry.get("again"))
            last = last or when                      # set again later: the restart is due from then
            out.append({"id": iid, "title": entry.get("title", iid), "group": entry.get("group", ""), "time": when,
                        "from": entry.get("from", ""), "to": entry.get("to", ""), "impact": entry.get("impact", ""),
                        "restart_pending": bool(entry.get("restart") and last and booted and last > booted)})
        out.sort(key=lambda c: c["time"] or datetime.min, reverse=True)
        return out

    def restart_pending(self):
        """Titles of changes that only take effect after Windows restarts, when Windows hasn't restarted since."""
        return [c["title"] for c in self.changes() if c["restart_pending"]]

    def _verify(self, results):
        by_id = {i.id: i for i in self.scan()}
        out = []
        for item, ok, msg in results:
            after = by_id.get(item.id)
            if ok and after and after.state != DONE and not item.restart:
                ok, msg = False, f"Windows/driver still reports “{after.current}”."
            self._record(f"{'✔' if ok else '✖'} {item.title}: {item.current} → {item.target}"
                         + (f" ({msg})" if msg else "") + (" — restart needed" if ok and item.restart else ""))
            out.append((after or item, ok, msg))
        return out

    def undo(self, ids=None, hwnd=None):
        data = self._undo_data()
        # Newest first: the change that came first (e.g. the one that added a VALORANT ini section) goes back last,
        # after everything that was built on top of it.
        ids = list(reversed(data)) if ids is None else [i for i in reversed(data) if i in set(ids)]
        current = {i.id: i for i in (self.items or self.scan())}
        done = []
        failed = []
        admin_cmds = []                     # (item id, cmd line)
        for iid in ids:
            entry = data[iid]
            item = current.get(iid)
            title = entry.get("title", iid)
            try:
                if item is not None and item.blocked:
                    failed.append(f"{title} ({item.blocked})")
                    continue
                if entry.get("admin"):
                    if item and item._admin_undo:
                        admin_cmds.extend((iid, c) for c in item._admin_undo(entry.get("data")))
                        done.append(iid)
                    elif entry.get("undo_cmds"):            # the scan no longer lists it: commands kept at apply
                        admin_cmds.extend((iid, c) for c in entry["undo_cmds"])
                        done.append(iid)
                    else:
                        failed.append(title)
                    continue
                if item and item._restore:
                    item._restore(entry.get("data"))
                    done.append(iid)
                    self._record(f"↩ {title} put back")
                elif entry.get("fallback"):                 # e.g. VALORANT uninstalled, power plan switched
                    run_fallback(entry["fallback"])
                    done.append(iid)
                    self._record(f"↩ {title} put back (from the saved original)")
                elif iid.startswith("hotkey_") and isinstance(entry.get("data"), dict) and "live" in entry["data"]:
                    # Entries written before 3.5.0, when each shortcut was its own row (hotkey_sticky, ...).
                    from . import accesskeys
                    accesskeys.restore(accesskeys.feature(iid[len("hotkey_"):]), entry["data"])
                    done.append(iid)
                    self._record(f"↩ {title} put back")
                else:
                    failed.append(title)     # not on this PC right now (program uninstalled, game not found ...)
            except Exception as exc:
                log.exception("Undo %s failed", iid)
                self._record(f"✖ Undo {title} failed: {plain_error(exc)}")
                failed.append(title)
        self.last_undo_failed = tuple(failed)
        if admin_cmds:
            try:
                codes = run_elevated_each([c for _, c in admin_cmds], hwnd, runner=run_elevated)
                bad = {}                            # item id -> first failing code: only those stay in the file
                for (iid, _), code in zip(admin_cmds, codes):
                    if code is not None and code not in OK_CODES and iid not in bad:
                        bad[iid] = code
                for iid in bad:
                    title = data.get(iid, {}).get("title", iid)
                    self._record(f"✖ Undo {title} failed: {code_words(bad[iid])}")
                    self.last_undo_failed += (title,)
                done = [d for d in done if d not in bad]
                for iid in ids:
                    if iid in done and data.get(iid, {}).get("admin"):
                        self._record(f"↩ {data[iid].get('title', iid)} put back (restart to finish)")
            except (PermissionError, OSError) as exc:
                self._record(f"✖ Undoing the administrator changes failed: {plain_error(exc)}")
                self.last_undo_failed += tuple(data[d].get("title", d) for d in done if data.get(d, {}).get("admin"))
                done = [d for d in done if not data.get(d, {}).get("admin")]
        for iid in done:
            data.pop(iid, None)
        self._save_undo(data)
        self.scan()
        return done

    # diagnostics -----------------------------------------------------------
    def report(self):
        from . import APP_NAME, VERSION
        pc = getattr(self.engine, "pc", None)
        lines = [f"{APP_NAME} {VERSION} — Optimize Max report", f"Scanned: {self.scanned_at:%Y-%m-%d %H:%M:%S}"
                 if self.scanned_at else "Not scanned", ""]
        if pc:
            lines += [f"CPU: {pc.cpu} ({pc.cores} threads) · RAM: {pc.ram_gb} GB · {pc.windows}",
                      "GPUs: " + "; ".join(f"{g.name} (driver {g.friendly_driver})" for g in pc.gpus),
                      f"Laptop: {pc.laptop} · on battery: {pc.on_battery} · power plan: {pc.power_plan} · "
                      f"power mode: {pc.power_mode}", ""]
        changed = self.changed_ids()
        for group in GROUPS:
            group_items = [i for i in self.items if i.group == group]
            if not group_items:
                continue
            lines.append(f"== {group} ==")
            for i in group_items:
                flag = {DONE: "OK  ", IMPROVE: "FIX ", INFO: "INFO", UNAVAILABLE: "N/A ", IN_GAME: "GAME",
                        OPTIONAL: "OPT "}[i.state]
                lines.append(f"[{flag}] {i.title}: {i.current} → {i.target}" + ("  (changed by TrueStretch)"
                                                                               if i.id in changed else ""))
                for d in i.debug:
                    lines.append(f"         {d}")
                if i.note:
                    lines.append(f"         note: {i.note}")
            lines.append("")
        if self.history:
            lines.append("== Changes this session ==")
            lines += [f"{t:%H:%M:%S}  {text}" for t, text in self.history]
        from .support import _scrub
        return _scrub("\n".join(lines))          # no account ids in a report people paste into bug reports


def _time(text):
    try:
        return datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None


def is_game_running():
    return GAME_EXE.lower() in running_processes()


__all__ = ["Optimizer", "Item", "GROUPS", "DONE", "IMPROVE", "INFO", "UNAVAILABLE", "IN_GAME", "is_game_running"]
