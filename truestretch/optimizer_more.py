"""More Optimize Max checks: Windows power-plan internals, startup apps, overlays and background programs, memory,
storage, network, extra NVIDIA driver settings, more VALORANT file settings, and graphics-panel settings for AMD/Intel.
Every item is a real, readable setting; anything TrueStretch can't change safely is shown as information instead."""

import csv
import io
import json
import os
import re
import subprocess
import winreg
from pathlib import Path

from . import accesskeys, pagefile, pcinfo, powerplan
from .optimizer import (DONE, GAME_EXE, HKCU, HKLM, IMPROVE, IN_GAME, INFO, NO_WINDOW, OPTIONAL, UNAVAILABLE, Item,
                        _both, _dbg, _reg, _reg_dword, _reg_restore, _reg_snapshot, reg_spec)
from .paths import log
from .system import running_processes

# ---- Windows power plan internals (the active plan, "plugged in" values only) ------------------------------

# Power-setting GUIDs the graphics drivers register (seen in `powercfg /q` on an Intel + NVIDIA laptop and in AMD
# laptop dumps; the names below are the ones Windows shows for them).
INTEL_GFX_SUB, INTEL_GFX_SETTING = "44f3beca-a7c0-460e-9df2-bb8b99e0cba6", "3619c3f2-afb2-4afc-b0e9-e7fef372de36"
AMD_GFX_SUB, AMD_GFX_SETTING = "e276e160-7cb0-43c6-b20b-73f5dce39954", "a1662ab2-9d34-4e53-ba8b-2639b9e20857"

POWER = [  # id, title, subgroup, setting, target, names, why, impact, level, laptop_note
    ("cpu_min", "Processor minimum state (plugged in)", "SUB_PROCESSOR", "PROCTHROTTLEMIN", 100, None,
     "How slow Windows lets the processor run between frames. At 100% the CPU never clocks down while you play, "
     "which removes frame-time spikes in VALORANT (it's very CPU-heavy).", "Steadier FPS", 3, True),
    ("cpu_max", "Processor maximum state (plugged in)", "SUB_PROCESSOR", "PROCTHROTTLEMAX", 100, None,
     "How fast Windows lets the processor run at most. Anything under 100% caps the clock speed (99% even switches "
     "turbo off on many PCs), and VALORANT's FPS depends on the processor more than on anything else.", "More FPS", 3,
     True),
    ("cpu_boost", "Processor boost mode (plugged in)", "SUB_PROCESSOR", "PERFBOOSTMODE", 2,
     {0: "Disabled", 1: "Enabled", 2: "Aggressive", 3: "Efficient enabled", 4: "Efficient aggressive",
      5: "Aggressive at guaranteed", 6: "Efficient aggressive at guaranteed"},
     "Lets the processor jump to its turbo clock straight away instead of easing into it.", "More FPS", 2, True),
    ("core_parking", "Core parking: minimum active cores (plugged in)", "SUB_PROCESSOR", "CPMINCORES", 100, None,
     "Windows 'parks' (sleeps) processor cores to save power; waking them adds tiny delays. 100% keeps all cores "
     "awake while plugged in.", "Steadier FPS", 2, False),
    # Windows' own description (PowerReadDescription): Active = "Increase fan speed before slowing the processor",
    # Passive = "Slow the processor before increasing fan speed".
    ("cooling", "Cooling policy (plugged in)", "SUB_PROCESSOR", "SYSCOOLPOL", 1,
     {0: "Slows the processor first", 1: "Fans first"},
     "What Windows does when the PC gets warm. On 'slows the processor first' VALORANT loses FPS as soon as the PC "
     "heats up; 'fans first' keeps the speed and lets the fans work harder.", "Steadier FPS", 2, False),
    # Microsoft "SchedulingPolicy" (heterogeneous power scheduling): which cores long-running threads get. Only on
    # processors that mix fast and efficient cores; Automatic is the Windows default.
    ("hybrid_sched", "Games on the fast processor cores (plugged in)", "SUB_PROCESSOR", "SCHEDPOLICY", 5,
     {0: "All cores", 1: "Fast cores only", 2: "Prefers fast cores", 3: "Efficient cores only",
      4: "Prefers efficient cores", 5: "Automatic"},
     "On a processor with fast cores and power-saving cores, this setting decides which ones long-running work "
     "like a game gets; on 'efficient cores' VALORANT is kept off the fast ones.", "More FPS", 3, False),
    # Only when VALORANT is installed on a hard drive (see power_items).
    ("disk_idle", "Hard drive stays awake (plugged in)", "SUB_DISK", "DISKIDLE", 0, None,
     "With VALORANT on a hard drive, Windows stops the drive after a while without use; the game then freezes for "
     "a few seconds when it next loads something while the drive spins up again.", "Fewer freezes", 2, False),
    ("usb_suspend", "USB selective suspend (plugged in)", "2a737441-1930-4402-8d77-b2bebba308a3",
     "48e6b7a6-50f5-4782-a5d4-53bb8f07e226", 0, {0: "Disabled", 1: "Enabled"},
     "Lets Windows put USB ports to sleep. That can make a mouse or keyboard hitch for a moment when it wakes.",
     "Consistent input", 2, False),
    ("pcie_aspm", "PCI Express link power saving (plugged in)", "SUB_PCIEXPRESS", "ASPM", 0,
     {0: "Off", 1: "Moderate", 2: "Maximum"},
     "Puts the link to your graphics card into low-power states between frames; waking it adds latency.",
     "Lower input delay", 2, False),
    ("wifi_power", "Wi-Fi adapter power saving (plugged in)", "19cbb8fa-5279-450e-9fac-8a3d5fedd0c1",
     "12bbebe6-58d6-4636-95bb-3217ef867c1a", 0,
     {0: "Maximum performance", 1: "Low power saving", 2: "Medium power saving", 3: "Maximum power saving"},
     "Wi-Fi power saving sleeps the adapter between packets, which causes ping spikes.", "Stable ping", 2, False),
    # The graphics drivers add their own power settings to every plan (Intel: "Intel(R) Graphics Settings ›
    # Intel(R) Graphics Power Plan"; AMD: "Switchable Dynamic Graphics › Global Settings"). They only exist on PCs
    # with that graphics chip, so a missing one is skipped, not shown as unavailable.
    ("intel_gfx", "Intel graphics power plan (plugged in)", INTEL_GFX_SUB, INTEL_GFX_SETTING, 2,
     {0: "Maximum battery life", 1: "Balanced", 2: "Maximum performance"},
     "Lets the Intel graphics chip run at full speed while plugged in. On a laptop with two graphics chips the Intel "
     "one still puts every frame on the screen, so it matters there too.", "More FPS", 2, True),
    ("amd_gfx", "AMD switchable graphics (plugged in)", AMD_GFX_SUB, AMD_GFX_SETTING, 2,
     {0: "Force power-saving graphics", 1: "Optimize power savings", 2: "Optimize performance",
      3: "Maximize performance"},
     "Which graphics chip a laptop with AMD switchable graphics uses, and how hard. 'Optimize performance' (or "
     "'Maximize') puts VALORANT on the fast chip at full speed while plugged in.", "More FPS", 2, True),
]
# Vendor settings that simply aren't there on other PCs (no row at all, instead of "Not in this power plan").
SKIP_WHEN_ABSENT = {"wifi_power", "intel_gfx", "amd_gfx", "cooling", "hybrid_sched", "disk_idle"}
# values other than the target that are just as good (shown as Optimized, never changed)
ALSO_FINE = {"amd_gfx": {3}, "hybrid_sched": {0, 1, 2}}


def _minutes(seconds):
    if not seconds:
        return "Never stops"
    return f"Stops after {seconds // 60} min" if seconds >= 60 else f"Stops after {seconds} s"


FORMAT = {"disk_idle": _minutes}     # rows whose value is neither a percentage nor a named index


def intel_screen():
    """Is any screen wired to the Intel graphics chip? (Unknown counts as yes.)"""
    try:
        from .display import list_displays
        screens = list_displays()
    except Exception:                               # a display read must never hide the row
        return True
    return not screens or any(d.vendor == "intel" for d in screens)


def on_hard_drive(engine):
    """True when VALORANT is installed on a spinning hard drive (False when it isn't, or can't be told)."""
    info = install_drive(engine)
    return bool(info and info["hdd"])


def _applies(iid, pc, engine):
    """Rows that only make sense on some PCs: no row at all elsewhere."""
    if iid == "hybrid_sched":
        return pcinfo.hybrid_cpu()
    if iid == "disk_idle":
        return on_hard_drive(engine)
    if iid == "intel_gfx":           # a desktop whose Intel chip drives no screen: nothing goes through it
        return bool(getattr(pc, "laptop", False)) or intel_screen()
    return True


def _power_value(sub, setting):
    """The "plugged in" index of a setting in the active plan (None when the plan doesn't have it)."""
    return powerplan.read_ac(sub, setting)


def _power_set(sub, setting, value):
    powerplan.write_ac(sub, setting, value)


def _power_snapshot(value):
    """The value AND the plan it belongs to: Undo must write into the plan that was changed, not whichever plan is
    active at undo time (switching Balanced -> High performance and then pressing Undo used to change the wrong
    plan and leave the tweak in Balanced for good)."""
    scheme = powerplan.active_scheme()
    return {"scheme": str(scheme) if scheme else None, "value": value}


def _power_merge(first, now):
    """Set again on another power plan: that plan's own value joins the undo data (until 3.8.2 it was lost)."""
    if not isinstance(first, dict) or not isinstance(now, dict):
        return first
    others = first.get("others", [])
    if now["scheme"] in [first.get("scheme")] + [o.get("scheme") for o in others]:
        return first
    return {**first, "others": others + [now]}


def _power_restore(sub, setting, data):
    if isinstance(data, dict):                       # since 3.0: {"scheme", "value"}, since 3.8.2 also "others"
        for other in data.get("others", []):
            try:
                powerplan.write_ac(sub, setting, int(other["value"]), scheme=other.get("scheme") or None)
            except OSError as exc:                   # that plan was deleted meanwhile: the first one still goes back
                log.warning("Power plan %s not put back: %s", other.get("scheme"), exc)
        powerplan.write_ac(sub, setting, int(data["value"]), scheme=data.get("scheme") or None)
    else:                                            # undo entries saved by older versions: just the value
        powerplan.write_ac(sub, setting, int(data))


def power_items(pc, engine=None):
    items = []
    for iid, title, sub, setting, want, names, why, impact, level, laptop_note in POWER:
        if not _applies(iid, pc, engine):
            continue
        value = _power_value(sub, setting)
        if value is None:
            if iid in SKIP_WHEN_ABSENT:
                continue                     # no Wi-Fi adapter / no Intel or AMD graphics on this PC
            items.append(Item(iid, "Windows power", title, why, "Not in this power plan", "—", UNAVAILABLE, impact,
                              level, debug=[f"powrprof PowerReadACValueIndex {sub} {setting} → not in the active plan"]))
            continue
        if iid in FORMAT:
            shown, target = FORMAT[iid](value), FORMAT[iid](want)
        else:
            shown = (names or {}).get(value, f"{value}%" if names is None else str(value))
            target = (names or {}).get(want, f"{want}%" if names is None else str(want))
        note = "Only the 'plugged in' value changes; battery life is untouched."
        if laptop_note and pc.laptop:
            note += " Laptops run a little warmer while gaming."
        fine = value == want or value in ALSO_FINE.get(iid, ())
        items.append(Item(iid, "Windows power", title, why, shown, target, DONE if fine else IMPROVE,
                          impact, level, note=note,
                          debug=[f"powrprof PowerReadACValueIndex {sub} {setting}: AC index = {value:#x}"],
                          _apply=lambda s=sub, st=setting, w=want: _power_set(s, st, w),
                          _snapshot=lambda v=value: _power_snapshot(v), _merge=_power_merge,
                          fallback={"kind": "power", "sub": sub, "setting": setting},
                          _restore=lambda d, s=sub, st=setting: _power_restore(s, st, d)))
    return items


# ---- Windows extras ----------------------------------------------------------------------------------------

def transparency_item():
    key, name = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "EnableTransparency"
    raw = _reg(HKCU, key, name)
    on = raw is None or raw != 0
    return Item("transparency", "Windows", "Transparency effects", "See-through taskbar and windows cost a little "
                "graphics work in the background. Purely cosmetic.", "On" if on else "Off", "Off",
                OPTIONAL if on else DONE, "Less background work", 1, debug=[_dbg(HKCU, key, name, raw)],
                _apply=lambda: _reg_dword(HKCU, key, name, 0), _snapshot=lambda: _reg_snapshot(HKCU, key, name),
                _restore=lambda d: _reg_restore(HKCU, key, d), fallback=reg_spec(HKCU, key, name))


def page_file_item(pc=None, entries=..., live_mb=...):
    """The Windows page file. Only "switched off" is something to fix; a custom size is the player's choice."""
    entries = pagefile.read() if entries is ... else entries
    live_mb = pagefile.live_mb() if live_mb is ... else live_mb
    state = pagefile.status(entries)
    if state is None:                                # missing or not understood: say nothing rather than guess
        return None
    ram = getattr(pc, "ram_gb", 0) or 0
    title = "Page file (extra room when memory is full)"
    why = ("When memory fills up, Windows moves what isn't in use to the page file. Without one, VALORANT or "
           "Windows can freeze or close the moment memory runs out. It adds no FPS when switched off.")
    debug = [f"HKLM\\{pagefile.KEY} → {pagefile.VALUE} = {entries!r}",
             f"page file in use now: {live_mb if live_mb is not None else '?'} MB (commit limit − physical memory)"]
    level = 2 if ram and ram <= 16 else 1
    if state == pagefile.OFF:
        now = "Off" if not live_mb else "Off from the next restart"
        return Item("page_file", "Windows", title, why, now, "Managed by Windows", IMPROVE, "Fewer crashes", level,
                    note="Needs administrator permission and a restart.", admin=True, restart=True, debug=debug,
                    _admin_cmds=pagefile.apply_cmds(), _snapshot=lambda: entries,
                    _admin_undo=lambda d: pagefile.undo_cmds(d))
    if state == pagefile.CUSTOM:
        now = f"Custom size (up to {pagefile.custom_max_mb(entries) / 1024:.0f} GB)"
    else:
        now = "Managed by Windows"
    if live_mb == 0:                                 # configured, but Windows hasn't restarted since
        now += " — from the next restart"
    return Item("page_file", "Windows", title, why, now, "On", DONE, "Fewer crashes", level, debug=debug,
                _snapshot=lambda: entries, _admin_undo=lambda d: pagefile.undo_cmds(d))


# ---- Windows accessibility keyboard shortcuts (the prompts that pop over the game) ---------------------------------

HOTKEYS_TITLE = "Keyboard shortcut pop-ups (Sticky, Filter, Toggle Keys)"
HOTKEYS_WHY = ("A Windows prompt can pop up over the game and take the focus away from VALORANT mid-round. It comes "
               "from pressing Shift five times or holding the right Shift key 8 seconds or Num Lock 5 seconds - all "
               "easy to do while walking.")
HOTKEYS_NOTE = "Sticky, Filter and Toggle Keys themselves stay available in Windows Settings > Accessibility > Keyboard."


def _hotkeys_restore(data):
    """Puts every shortcut in the snapshot back ({feature id: accesskeys snapshot})."""
    for fid, snap in (data or {}).items():
        accesskeys.restore(accesskeys.feature(fid), snap)


def accessibility_hotkey_items():
    """One row for the three accessibility shortcuts (until 3.5.0 they were three rows saying the same thing). Only the
    shortcuts are turned off; the features stay available in Settings. A feature the player actually uses (it is on)
    is left alone, shortcut included, and the row says so."""
    live, stored, in_use, errors, debug = {}, {}, [], [], []
    for f in accesskeys.FEATURES:
        try:
            flags = accesskeys.read(f).dwFlags
            reg = accesskeys.registry_flags(f)
        except OSError as exc:
            errors.append(f"{f.title}: {exc}")
            debug.append(repr(exc))
            continue
        debug += [f"{f.title}: SystemParametersInfo dwFlags = {flags:#x} (shortcut "
                  f"{'on' if flags & accesskeys.HOTKEY else 'off'}, feature {'on' if flags & accesskeys.ON else 'off'})",
                  _dbg(HKCU, f.reg_key, "Flags", reg)]
        if flags & accesskeys.ON:
            in_use.append(f)
            continue
        live[f.id] = bool(flags & accesskeys.HOTKEY)
        stored[f.id] = reg is not None and bool(reg & accesskeys.HOTKEY)   # loaded again at the next sign-in
    if errors and not live and not in_use:
        return [Item("hotkeys", "Windows", HOTKEYS_TITLE, "", "Couldn't read", "—", UNAVAILABLE,
                     note=f"Windows didn't answer ({errors[0]}).", debug=debug)]
    note = HOTKEYS_NOTE
    if in_use:
        names = " and ".join(f.title for f in in_use)
        note = (f"You use {names}, so TrueStretch leaves {'it' if len(in_use) == 1 else 'them'} and "
                f"{'its' if len(in_use) == 1 else 'their'} shortcut alone. " + note)
    if not live:                                 # every feature is in use: nothing to turn off
        return [Item("hotkeys", "Windows", HOTKEYS_TITLE, HOTKEYS_WHY, "In use", "Off", INFO, "No pop-ups", 2,
                     note=note, debug=debug)]
    todo = [f for f in accesskeys.FEATURES if f.id in live and (live[f.id] or stored[f.id])]
    on_now = [f for f in todo if live[f.id]]
    if not todo:
        current = "Off"
    elif len(on_now) == len(live):
        current = "On"
    elif on_now:
        current = f"{len(on_now)} of {len(live)} on"
    else:
        current = "Off now, on at sign-in"
    return [Item("hotkeys", "Windows", HOTKEYS_TITLE, HOTKEYS_WHY, current, "Off", IMPROVE if todo else DONE,
                 "No pop-ups", 2, note=note, debug=debug, fallback={"kind": "hotkeys"},
                 _apply=lambda fs=tuple(todo): [accesskeys.set_hotkey(f, False) for f in fs],
                 _snapshot=lambda fs=tuple(todo): {f.id: accesskeys.snapshot(f) for f in fs},
                 _restore=_hotkeys_restore, _merge=_both)]


def pending_restart_item():
    keys = [r"SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired",
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending"]
    pending = []
    for k in keys:
        try:
            winreg.CloseKey(winreg.OpenKey(HKLM, k))
            pending.append(k)
        except OSError:
            pass
    if not pending:
        return None
    return Item("pending_restart", "Windows", "Windows is waiting for a restart", "Updates are installed but not "
                "finished. Until you restart, Windows keeps working on them in the background.", "Restart pending",
                "Restarted", INFO, "Less background work", 2, note="Restart your PC before you play.", go=("Restart now", "restart"),
                debug=[f"HKLM\\{k} exists" for k in pending])


# ---- Startup apps --------------------------------------------------------------------------------------------

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED_RUN = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
APPROVED_FOLDER = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\StartupFolder"
HEAVY = {  # programs that are commonly safe to not start with Windows, and use CPU/RAM in the background
    "discord": "Discord", "spotify": "Spotify", "steam": "Steam", "epicgameslauncher": "Epic Games Launcher",
    "onedrive": "OneDrive", "teams": "Microsoft Teams", "msteams": "Microsoft Teams", "skype": "Skype",
    "opera": "Opera", "operagx": "Opera GX", "chrome": "Google Chrome", "msedge": "Microsoft Edge",
    "overwolf": "Overwolf", "medal": "Medal", "outplayed": "Outplayed", "ccleaner": "CCleaner", "battle.net": "Battle.net",
    "eadesktop": "EA app", "ubisoftconnect": "Ubisoft Connect", "goggalaxy": "GOG Galaxy", "dropbox": "Dropbox",
    "googledrive": "Google Drive", "zoom": "Zoom", "telegram": "Telegram", "whatsapp": "WhatsApp", "slack": "Slack",
    "adobe": "Adobe updater", "itunes": "iTunes helper", "wallpaper": "Wallpaper Engine", "lghub": "Logitech G HUB",
}
KEEP = ("riot", "vanguard", "vgtray", "securityhealth", "defender", "nvidia", "nvcontainer", "realtek", "audio",
        "synaptics", "elan", "touchpad", "intel", "amd", "radeon", "igfx", "onedrivesetup", "truestretch", "omen",
        "hp", "dell", "lenovo", "asus", "msi", "acer", "ctfmon", "bluetooth", "wacom")


def _approved(key, name):
    try:
        with winreg.OpenKey(HKCU, key) as k:
            data, _ = winreg.QueryValueEx(k, name)
        return bytes(data)
    except OSError:
        return None


def _set_approved(key, name, data):
    with winreg.CreateKeyEx(HKCU, key, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, name, 0, winreg.REG_BINARY, data)


def _restore_approved(key, name, data):
    if data is None:
        try:
            with winreg.OpenKey(HKCU, key, 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, name)
        except OSError:
            pass
    else:
        _set_approved(key, name, bytes.fromhex(data))


def startup_items():
    entries = []
    try:
        with winreg.OpenKey(HKCU, RUN) as k:
            i = 0
            while True:
                try:
                    name, cmd, _ = winreg.EnumValue(k, i)
                except OSError:
                    break
                entries.append((name, str(cmd), APPROVED_RUN, f"HKCU\\{RUN} → {name}"))
                i += 1
    except OSError:
        pass
    folder = Path(os.environ.get("APPDATA", "")) / r"Microsoft\Windows\Start Menu\Programs\Startup"
    for f in folder.glob("*.lnk") if folder.is_dir() else []:
        entries.append((f.name, str(f), APPROVED_FOLDER, str(f)))
    items = []
    for name, cmd, approved_key, where in entries:
        low = (name + " " + cmd).lower()
        if any(k in low for k in KEEP):
            continue
        data = _approved(approved_key, name)
        enabled = data is None or data[0] in (2, 6)
        friendly = next((v for k, v in HEAVY.items() if k in low), None)
        title = f"Starts with Windows: {friendly or name}"
        if not enabled:
            state = DONE
        else:
            state = IMPROVE if friendly else OPTIONAL
        items.append(Item(f"startup_{name}", "Startup apps", title,
                          "Opens every time Windows starts and keeps running in the background, using processor time "
                          "and memory while you play. Disabling only stops the automatic start — you can still open "
                          "it yourself, and Undo turns it back on.", "Starts with Windows" if enabled else "Disabled",
                          "Disabled", state, "Less background work", 2 if friendly else 1,
                          debug=[where, f"StartupApproved: {data.hex() if data else 'not set (enabled)'}"],
                          _apply=lambda k=approved_key, n=name: _set_approved(k, n, bytes([3]) + bytes(11)),
                          _snapshot=lambda d=data: d.hex() if d else None,
                          fallback=reg_spec(HKCU, approved_key, name),
                          _restore=lambda d, k=approved_key, n=name: _restore_approved(k, n, d)))
    return items


# ---- Overlays and heavy background programs (information: closing someone's apps is their decision) --------

OVERLAYS = [  # process (lower case), name, what to do
    ("discord.exe", "Discord", "Discord's in-game overlay hooks into VALORANT. Turn it off: Discord → User Settings → "
     "Game Overlay → Enable in-game overlay → Off. Also set Advanced → Hardware Acceleration off if FPS drops."),
    ("nvidia overlay.exe", "NVIDIA overlay", "NVIDIA App's overlay and Instant Replay record in the background. Turn "
     "off Instant Replay (Alt+Z → Instant Replay) unless you use it."),
    ("nvsphelper64.exe", "NVIDIA Instant Replay", "Instant Replay keeps recording the last minutes of gameplay. Turn "
     "it off with Alt+Z unless you use it."),
    ("gamebar.exe", "Xbox Game Bar", "Game Bar is open. Its background recording is checked separately above."),
    ("rtss.exe", "RivaTuner Statistics Server", "RTSS overlays and frame limiters add latency in VALORANT. Close it "
     "or remove VALORANT from its profiles."),
    ("msiafterburner.exe", "MSI Afterburner", "Afterburner's on-screen display uses RTSS. Fine for monitoring; close "
     "it if you don't need the overlay."),
    ("overwolf.exe", "Overwolf", "Overwolf apps run overlays and recording inside games. Close it while playing."),
    ("medal.exe", "Medal", "Medal records clips in the background, which costs FPS. Pause it or close it."),
    ("obs64.exe", "OBS Studio", "OBS is open. If you're not streaming or recording, close it."),
    ("wallpaper64.exe", "Wallpaper Engine", "Animated wallpapers keep using the graphics card. Set it to pause when "
     "a game is running (Wallpaper Engine → Settings → Performance)."),
]


def overlay_items():
    procs = running_processes()
    out = []
    for exe, name, todo in OVERLAYS:
        if exe in procs:
            out.append(Item(f"overlay_{exe}", "Background & overlays", f"{name} is running", todo, "Running",
                            "Off while playing", INFO, "More FPS", 2, debug=[f"process {exe} is running"]))
    return out


def memory_hog_items(limit_mb=700):
    try:
        raw = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True,
                             creationflags=NO_WINDOW, timeout=15).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    usage = {}
    for row in csv.reader(io.StringIO(raw)):
        if len(row) < 5:
            continue
        name = row[0].lower()
        try:
            kb = int(re.sub(r"[^0-9]", "", row[4]) or 0)
        except ValueError:
            continue
        usage[name] = usage.get(name, 0) + kb
    skip = {"valorant-win64-shipping.exe", "memory compression", "system", "dwm.exe", "explorer.exe",
            "msmpeng.exe", "truestretch.exe", "riotclientservices.exe", "vgc.exe", "svchost.exe", "csrss.exe"}
    out = []
    for name, kb in sorted(usage.items(), key=lambda x: -x[1]):
        mb = kb // 1024
        if mb < limit_mb or name in skip:
            continue
        nice = name.removesuffix(".exe")
        out.append(Item(f"hog_{name}", "Background & overlays", f"{nice} is using {mb / 1024:.1f} GB of memory",
                        "Programs open in the background compete with VALORANT for memory and processor time. Close "
                        "the ones you don't need while you play.", f"{mb:,} MB", "Closed while playing", INFO,
                        "Smoother FPS", 1, debug=[f"tasklist: {name} total working set {kb:,} KB"]))
        if len(out) >= 6:
            break
    return out


# ---- Hardware facts that matter (memory speed / channels, drive type, connection) -----------------------------

def _ps_json(script):
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", script + " | ConvertTo-Json -Compress"],
                             capture_output=True, text=True, creationflags=NO_WINDOW, timeout=25).stdout.strip()
        data = json.loads(out) if out else []
        return data if isinstance(data, list) else [data]
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []


def memory_items():
    sticks = _ps_json("Get-CimInstance Win32_PhysicalMemory | Select-Object Capacity,Speed,ConfiguredClockSpeed,"
                      "DeviceLocator,PartNumber")
    if not sticks:
        return []
    items = []
    rated = max((s.get("Speed") or 0) for s in sticks)
    running = min((s.get("ConfiguredClockSpeed") or 0) for s in sticks) or rated
    dbg = [f"{s.get('DeviceLocator')}: {int(s.get('Capacity') or 0) // 2**30} GB, rated {s.get('Speed')} MT/s, "
           f"running {s.get('ConfiguredClockSpeed')} MT/s, {str(s.get('PartNumber') or '').strip()}" for s in sticks]
    if rated and running and running < rated - 100:
        items.append(Item("ram_speed", "Your PC", f"Memory runs at {running} instead of {rated} MT/s",
                          "Your memory is rated faster than it's running. VALORANT gains a lot of FPS from fast "
                          "memory. Turn on XMP (Intel) or EXPO/DOCP (AMD) in your BIOS.", f"{running} MT/s",
                          f"{rated} MT/s", INFO, "More FPS", 3, debug=dbg,
                          note="This is a BIOS setting — TrueStretch can't change it from Windows."))
    else:
        items.append(Item("ram_speed", "Your PC", "Memory speed", "Memory runs at its rated speed.",
                          f"{running} MT/s", f"{rated} MT/s", DONE, "More FPS", 3, debug=dbg))
    if len(sticks) == 1:
        items.append(Item("ram_channels", "Your PC", "Only one memory stick (single channel)",
                          "With one stick the processor can use only half its memory bandwidth. A second identical "
                          "stick (dual channel) often gives VALORANT 15–30% more FPS.", "1 stick", "2 matching sticks",
                          INFO, "More FPS", 3, debug=dbg, note="A hardware upgrade — nothing to change in Windows."))
    return items


_DRIVES = {}                 # drive letter -> what Windows says about the disk (it doesn't change while we run)


def install_drive(engine):
    """{"letter", "name", "media", "bus", "hdd"} for the disk VALORANT is installed on, or None."""
    info = engine.info.get("valorant") if engine is not None and getattr(engine, "info", None) else None
    if not info or not info.install_dir:
        return None
    drive = str(info.install_dir)[:1].upper()
    if not drive.isalpha():
        return None
    if drive not in _DRIVES:
        data = _ps_json(f"Get-Partition -DriveLetter {drive} | Get-Disk | ForEach-Object {{ Get-PhysicalDisk "
                        f"-DeviceNumber $_.Number }} | Select-Object FriendlyName,MediaType,BusType")
        if not data:
            return None                              # not cached: try again at the next scan
        d = data[0]
        media = str(d.get("MediaType"))
        _DRIVES[drive] = {"letter": drive, "name": d.get("FriendlyName", "?"), "media": media,
                          "bus": str(d.get("BusType")), "hdd": media in ("3", "HDD")}
    return _DRIVES[drive]


def storage_item(engine):
    disk = install_drive(engine)
    if not disk:
        return None
    d = {"FriendlyName": disk["name"]}
    drive, media, bus, hdd = disk["letter"], disk["media"], disk["bus"], disk["hdd"]
    return Item("storage", "Your PC", f"VALORANT is on {'a hard drive' if hdd else 'a solid-state drive'}",
                "Loading maps and agents is much faster from an SSD. A hard drive can also cause stutter." if hdd else
                "Fast drive — maps and agents load quickly.", d.get("FriendlyName", "?"), "SSD",
                INFO if hdd else DONE, "Faster loading", 2 if hdd else 1,
                debug=[f"drive {drive}: MediaType={media} BusType={bus}"])


def network_item():
    data = _ps_json("Get-NetAdapter | Where-Object Status -eq 'Up' | Select-Object Name,InterfaceDescription,"
                    "MediaType,PhysicalMediaType,LinkSpeed")
    if not data:
        return None
    wifi = [a for a in data if "802.11" in str(a.get("PhysicalMediaType")) or "wi" in str(a.get("Name")).lower()]
    wired = [a for a in data if a not in wifi and "802.3" in str(a.get("PhysicalMediaType"))]
    dbg = [f"{a.get('Name')}: {a.get('InterfaceDescription')} ({a.get('PhysicalMediaType')}, {a.get('LinkSpeed')})"
           for a in data]
    if wired:
        return Item("network", "Network", "Connected with a cable", "A wired connection gives the most stable ping.",
                    "Ethernet", "Ethernet", DONE, "Stable ping", 3, debug=dbg)
    if wifi:
        return Item("network", "Network", "You're playing on Wi-Fi", "Wi-Fi adds jitter and packet loss compared to "
                    "a cable. If you can, plug in an Ethernet cable — it's the biggest ping improvement there is.",
                    "Wi-Fi", "Ethernet cable", INFO, "Stable ping", 3, debug=dbg, go=("Your ping", "servers"))
    return None


# ---- Delivery Optimization: Windows Update sharing downloads with PCs on the internet ---------------------------

DO_KEY = r"HKU\S-1-5-20\Software\Microsoft\Windows\CurrentVersion\DeliveryOptimization\Settings"
DO_MODES = {0: "Off (Microsoft only)", 1: "PCs on my local network", 2: "PCs in my organisation",
            3: "PCs on the internet", 99: "Off (simple mode)", 100: "Off (bypass)"}
DO_PROVIDERS = {5: "a policy", 7: "your organisation (MDM)", 8: "Windows Settings", 9: "an administrator",
                99: "Windows' default"}


def delivery_config():
    """Windows' effective Delivery Optimization setting: {"mode": int, "provider": int, "upload_pct": int} or None."""
    data = _ps_json("Get-DOConfig | Select-Object @{n='mode';e={[int]$_.DownloadMode}},"
                    "@{n='provider';e={[int]$_.DownloadModeProvider}},@{n='upload_pct';e={[int]$_.MaxUploadRatePct}}")
    return data[0] if data and isinstance(data[0], dict) and "mode" in data[0] else None


def delivery_item(cfg=...):
    """Microsoft's Delivery Optimization reference: download mode 3 = also upload Windows/Store updates to PCs on the
    internet. Uploading in the background competes with VALORANT for your upload bandwidth (ping spikes on slower
    connections). Mode 1 (local network) keeps faster updates between your own PCs and uploads nothing outside."""
    cfg = delivery_config() if cfg is ... else cfg
    if not cfg:
        return None
    try:
        mode, provider = int(cfg.get("mode")), int(cfg.get("provider", 99))
    except (TypeError, ValueError):
        return None
    pct = cfg.get("upload_pct")
    title = "Windows Update uploads to other PCs"
    why = ("Windows can share the updates it downloaded with other PCs. Set to 'PCs on the internet', it uploads "
           "to strangers in the background, which competes with VALORANT for your upload speed and can cause ping "
           "spikes. 'PCs on my local network' still shares between your own PCs and uploads nothing outside.")
    now = DO_MODES.get(mode, f"Mode {mode}")
    debug = [f"Get-DOConfig: DownloadMode={mode}, DownloadModeProvider={provider} "
             f"({DO_PROVIDERS.get(provider, '?')}), MaxUploadRatePct={pct}", f"{DO_KEY} → DownloadMode"]
    if mode != 3:
        return Item("delivery_opt", "Network", title, why, now, "Local network only", DONE, "Stable ping", 2,
                    debug=debug)
    if provider not in (8, 99):
        return Item("delivery_opt", "Network", title, why, now, "Local network only", INFO, "Stable ping", 2,
                    note=f"Set by {DO_PROVIDERS.get(provider, 'your organisation')} - TrueStretch leaves it alone.",
                    debug=debug)
    set_cmd = f'reg add "{DO_KEY}" /v DownloadMode /t REG_DWORD /d 1 /f'
    return Item("delivery_opt", "Network", title, why, now, "PCs on my local network", IMPROVE, "Stable ping", 2,
                note=(f"Uploads may use up to {pct}% of your upload speed now. " if pct else "")
                + "Needs administrator permission; Windows uses it fully after a restart.",
                admin=True, restart=True, debug=debug, _admin_cmds=[set_cmd], _snapshot=lambda: provider,
                _admin_undo=delivery_undo_cmds)


def delivery_undo_cmds(provider):
    """Back to 'PCs on the internet': the value the player had set (Settings), or no value at all (Windows' default)."""
    if provider == 8:
        return [f'reg add "{DO_KEY}" /v DownloadMode /t REG_DWORD /d 3 /f']
    return [f'reg delete "{DO_KEY}" /v DownloadMode /f']


# ---- More NVIDIA settings (VALORANT's profile only) ------------------------------------------------------------

def nvidia_extra_specs():
    from . import nvdrs
    return [
        ("nv_latency", "Low Latency Mode", 0x007BA09E, 1, {1: "On", 0: "Off (game decides)"},
         "Keeps the graphics card's queue of waiting frames to one. In VALORANT, NVIDIA Reflex (in game) takes over "
         "when it's on; this covers you when it isn't.", "Lower input delay", 2),
        ("nv_refresh", "Preferred refresh rate", 0x0064B541, 1, {1: "Highest available", 0: "Application-controlled"},
         "Makes sure VALORANT always runs at your screen's highest refresh rate.", "Smoother picture", 2),
        ("nv_fps_cap", "Max Frame Rate (driver cap)", 0x10835002, 0, {0: "Off"},
         "A driver frame cap below your refresh rate limits FPS and adds delay. VALORANT's own limiter is better.",
         "More FPS", 2),
    ], nvdrs


# ---- VALORANT files: more settings -------------------------------------------------------------------------------

MORE_VALORANT = [  # section key, title, target value, label map, why, impact, level
    ("/Script/ShooterGame.ShooterGameUserSettings", "bUseHDRDisplayOutput", "HDR output", "False",
     {"True": "On", "False": "Off"}, "HDR adds tone-mapping work and can wash out the picture on most monitors.",
     "More FPS", 1),
    ("/Script/ShooterGame.ShooterGameUserSettings", "bUseDynamicResolution", "Dynamic resolution", "False",
     {"True": "On", "False": "Off"}, "Lowers the resolution on the fly when FPS drops — blurry exactly when it "
     "matters.", "Sharp picture", 2),
    ("ScalabilityGroups", "sg.GlobalIlluminationQuality", "Global illumination quality", "0",
     {"0": "Low", "1": "Medium", "2": "High", "3": "Epic"}, "Indirect lighting quality. Set to Low for maximum FPS.",
     "More FPS", 1),
    ("ScalabilityGroups", "sg.ReflectionQuality", "Reflection quality", "0",
     {"0": "Low", "1": "Medium", "2": "High", "3": "Epic"}, "Reflections on surfaces. Set to Low for maximum FPS.",
     "More FPS", 1),
]


# ---- Graphics panel settings for AMD / Intel (no public API to change them safely) ---------------------------------

AMD_PANEL = [
    ("Radeon Anti-Lag", "On", "Lowers input delay — AMD's answer to NVIDIA Reflex.", 3),
    ("Radeon Chill", "Off", "Lowers FPS on purpose to save power.", 2),
    ("Radeon Boost", "Off", "Drops resolution while you move the mouse — blurry flicks.", 2),
    ("Enhanced Sync", "Off", "Can cause stutter in VALORANT.", 1),
    ("Wait for Vertical Refresh", "Always off", "Same as VSync: adds input delay.", 2),
    ("Texture Filtering Quality", "Performance", "Less filtering work, no visible difference in VALORANT.", 1),
    ("Tessellation Mode", "Override, Off", "VALORANT doesn't need tessellation.", 1),
]
INTEL_PANEL = [
    ("Low Latency", "On", "Cuts input delay on Intel Arc graphics.", 3),
    ("Vertical Sync", "Application choice / Off", "VSync adds input delay.", 2),
    ("Power plan for graphics", "Maximum performance", "Keeps the graphics chip at full speed while plugged in.", 2),
]


PANEL_NOTE = ("These settings can only be changed inside that program. Set each one as shown - TrueStretch can't do "
              "it for you safely.")


def panel_items(vendor):
    rows = AMD_PANEL if vendor == "amd" else INTEL_PANEL if vendor == "intel" else []
    if vendor == "intel" and _power_value(INTEL_GFX_SUB, INTEL_GFX_SETTING) is not None:
        rows = [r for r in rows if r[0] != "Power plan for graphics"]      # the "Windows power" row does it
    where = ("AMD Software: Adrenalin → Gaming → Games → VALORANT" if vendor == "amd"
             else "Intel Graphics Software → Gaming → VALORANT")
    group = "Inside AMD Software" if vendor == "amd" else "Inside Intel Graphics"
    return [Item(f"{vendor}_panel_{i}", group, name, why, "Set in panel", want, IN_GAME, "", level, note=where,
                 group_note=PANEL_NOTE)
            for i, (name, want, why, level) in enumerate(rows)]


__all__ = ["power_items", "transparency_item", "accessibility_hotkey_items", "pending_restart_item", "page_file_item",
           "startup_items", "overlay_items", "POWER", "SKIP_WHEN_ABSENT", "ALSO_FINE",
           "memory_hog_items", "memory_items", "storage_item", "network_item", "nvidia_extra_specs", "MORE_VALORANT",
           "panel_items", "GAME_EXE", "UNAVAILABLE", "IN_GAME", "INFO", "OPTIONAL"]
