"""Sound check (read-only): do VALORANT's own 3D sound and Windows' spatial sound both work on the same sound?

Riot, in its own patch notes (read 2026-12-29):
* 7.07: "We do not recommend combining the HRTF setting in game with other surround sound virtualization software at the
  same time since this will result in double processing."
  https://playvalorant.com/en-us/news/game-updates/valorant-patch-notes-7-07/
* 8.0: Speaker Configuration is Stereo by default, and Stereo isn't compatible with spatial sound; on Auto-Detect VALORANT
  uses Windows' spatial sound and switches HRTF off by itself. Both are only made for headphones.
  https://playvalorant.com/en-us/news/game-updates/valorant-patch-notes-8-0/

Windows' side comes from Windows itself (Windows.Media.Audio.SpatialAudioDeviceConfiguration, Windows 10 1803 and newer),
VALORANT's from the account's RiotUserSettings.ini (aim.py). Which Speaker Configuration is chosen isn't in a value we know,
so the texts say what it depends on. Windows lets only the maker of a format switch it (SetDefaultSpatialAudioFormatAsync),
so TrueStretch opens the right Windows page instead of changing it."""

import ctypes
import subprocess
import sys
from contextlib import contextmanager
from dataclasses import dataclass

from .paths import log
from .system import open_uri

NONE = "{00000000-0000-0000-0000-000000000000}"
FORMATS = {                                     # Windows.Media.Audio.SpatialAudioFormatSubtype
    "{b53d940c-b846-4831-9f76-d102b9b725a0}": "Windows Sonic",
    "{1459ac38-3875-49bf-bb59-0fe80f4d395d}": "Dolby Atmos",
    "{4c81e564-c8ef-4ad9-9f2c-9ef995533790}": "Dolby Atmos",
    "{a289735d-fa3e-4e35-9d7d-b6f896acb2e7}": "Dolby Atmos",
    "{4444acb0-8dc0-4c2c-a0d8-2c76db470f86}": "DTS Headphone:X",
    "{adafd3c6-ac4c-404a-836a-9615e9060564}": "DTS:X Ultra",
    "{10201b4a-3322-4967-bf40-2caa9bafca44}": "DTS:X",
}
IID_MEDIA_DEVICE = "aa2d9a40-909f-4bba-bf8b-0c0d296f14f0"          # IMediaDeviceStatics
IID_SPATIAL = "3ec37f7b-936d-4e04-9728-2827d9f758c4"               # ISpatialAudioDeviceConfigurationStatics
WINDOWS_11 = 22000


def format_name(guid):
    """'' for none, a name players know, or 'Spatial sound' for a format added by other software."""
    guid = (guid or "").strip().lower()
    return "" if guid in ("", NONE) else FORMATS.get(guid, "Spatial sound")


# ---- Windows' answer ------------------------------------------------------------------------------------------------

def _method(obj, index, *argtypes):
    """Method number `index` of a COM object (0-2 IUnknown, 3-5 IInspectable, then the interface's own, in order)."""
    table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    call = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)(table[index])

    def checked(*args):
        code = call(obj, *args)
        if code < 0:
            raise OSError(f"Windows answered 0x{code & 0xFFFFFFFF:08X}")
    return checked


class _WinRt:
    def __init__(self):
        dll = self.dll = ctypes.WinDLL("combase")
        p = ctypes.c_void_p
        for name, args, result in (("WindowsCreateString", [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.POINTER(p)], ctypes.c_long),
                                   ("WindowsGetStringRawBuffer", [p, p], ctypes.c_wchar_p), ("WindowsDeleteString", [p], ctypes.c_long),
                                   ("RoGetActivationFactory", [p, p, ctypes.POINTER(p)], ctypes.c_long),
                                   ("RoInitialize", [ctypes.c_uint32], ctypes.c_long), ("RoUninitialize", [], None)):
            function = getattr(dll, name)
            function.argtypes, function.restype = args, result

    @contextmanager
    def string(self, text):
        handle = ctypes.c_void_p()
        if self.dll.WindowsCreateString(text, len(text), ctypes.byref(handle)) < 0:
            raise OSError("no string")
        try:
            yield handle
        finally:
            self.dll.WindowsDeleteString(handle)

    @contextmanager
    def released(self, obj):
        try:
            yield obj
        finally:
            if obj:
                ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(ctypes.cast(obj, ctypes.POINTER(
                    ctypes.POINTER(ctypes.c_void_p))).contents[2])(obj)

    def factory(self, name, iid):
        import uuid
        guid = ctypes.create_string_buffer(uuid.UUID(iid).bytes_le, 16)
        out = ctypes.c_void_p()
        with self.string(name) as handle:
            code = self.dll.RoGetActivationFactory(handle, guid, ctypes.byref(out))
        if code < 0 or not out:
            raise OSError(f"{name}: 0x{code & 0xFFFFFFFF:08X}")
        return self.released(out)

    def text(self, handle):
        try:
            return self.dll.WindowsGetStringRawBuffer(handle, None) or ""
        finally:
            self.dll.WindowsDeleteString(handle)


def windows_format():
    """The spatial sound working on Windows' default output right now: '' = off, its name, or None when Windows can't
    say (older Windows, no speakers or headphones). Talks to Windows' sound service: call it from a worker thread."""
    p = ctypes.c_void_p
    try:
        rt = _WinRt()
        started = rt.dll.RoInitialize(1) >= 0           # < 0: this thread already lives in another apartment, fine too
        try:
            with rt.factory("Windows.Media.Devices.MediaDevice", IID_MEDIA_DEVICE) as media:
                device = p()
                _method(media, 10, ctypes.c_int, ctypes.POINTER(p))(0, ctypes.byref(device))
            name = rt.text(device)
            if not name:
                return None
            with rt.factory("Windows.Media.Audio.SpatialAudioDeviceConfiguration", IID_SPATIAL) as statics:
                found = p()
                with rt.string(name) as handle:
                    _method(statics, 6, p, ctypes.POINTER(p))(handle, ctypes.byref(found))
            with rt.released(found) as config:
                if not config:
                    return None
                active = p()
                _method(config, 9, ctypes.POINTER(p))(ctypes.byref(active))
                return format_name(rt.text(active))
        finally:
            if started:
                rt.dll.RoUninitialize()
    except (OSError, AttributeError, ValueError) as exc:
        log.info("Spatial sound: Windows didn't say (%s)", exc)
        return None


def open_settings():
    """The page with "Spatial sound" for the output in use (Windows 11), the classic Sound window on Windows 10."""
    if sys.getwindowsversion().build >= WINDOWS_11:
        open_uri("ms-settings:sound-defaultoutputproperties")
    else:
        subprocess.Popen(["control.exe", "mmsys.cpl"])


# ---- what it means --------------------------------------------------------------------------------------------------

@dataclass
class Verdict:
    key: str            # both | windows | game | none | unknown
    title: str
    detail: str
    fix: str = ""       # what to do, one sentence; "" = nothing to do

    @property
    def problem(self):
        return self.key == "both"


def verdict(windows, hrtf, account=""):
    """windows: windows_format(). hrtf: VALORANT's own setting for the account played last (True / False / None = never
    changed, or no account yet)."""
    whose = f" ({account})" if account else ""
    if windows is None:
        return Verdict("unknown", "Windows doesn't say what it does with your sound",
                       "Use only one kind of 3D sound: HRTF in VALORANT, or the one of your headset.")
    if windows and hrtf:
        return Verdict("both", "Two 3D sounds at once",
                       f"{windows} in Windows and HRTF in VALORANT{whose} are both on. Riot advises against it: the same "
                       "sound is processed twice.",
                       f"Switch {windows} off in Windows, or set VALORANT's Speaker Configuration to Auto-Detect: then the "
                       "game uses only the one from Windows.")
    if windows:
        return Verdict("windows", f"{windows} is on in Windows",
                       "VALORANT only works with it when Speaker Configuration is on Auto-Detect. The default, Stereo, isn't "
                       "made for it.",
                       "In VALORANT: Settings › Audio › Speaker Configuration › Auto-Detect. Or switch it off in Windows.")
    if hrtf:
        return Verdict("game", "Only VALORANT's own 3D sound is on",
                       f"HRTF is on{whose} and Windows adds nothing. That's what Riot recommends, with headphones.")
    return Verdict("none", "Windows adds no 3D sound" if hrtf is None else "No 3D sound at all",
                   "With headphones, HRTF helps to hear where steps come from. On speakers leave it off.",
                   "In VALORANT: Settings › Audio › Enable HRTF.")
