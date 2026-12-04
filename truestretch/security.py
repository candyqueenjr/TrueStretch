"""Riot's TPM + Secure Boot rule, read-only.

VALORANT 13.11 (2026-12-01): TPM and Secure Boot are already required on Windows 11; from 11 December 2026 players
in Ascendant and above on Windows 10 need them too, and more ranks follow during 2027. TrueStretch only READS both
(no admin, no change) and points to Riot's own guides - it never changes security or firmware settings."""

import ctypes
import sys
import winreg
from dataclasses import dataclass, field

TPM_GUIDE = "https://support.riotgames.com/en-us/riot/client/enable-tpm-20"
SECURE_BOOT_GUIDE = "https://support.riotgames.com/en-us/riot/client/secure-boot-guide"
RULE_DATE = "11 December"

TBS_SUCCESS = 0
TBS_E_TPM_NOT_FOUND = 0x8028400F
ON, OFF, UNKNOWN = "on", "off", "unknown"


class _TpmDeviceInfo(ctypes.Structure):
    _fields_ = [("structVersion", ctypes.c_uint32), ("tpmVersion", ctypes.c_uint32),
                ("tpmInterfaceType", ctypes.c_uint32), ("tpmImpRevision", ctypes.c_uint32)]


def read_tpm():
    """(state, version text). Tbsi_GetDeviceInfo works without admin rights."""
    try:
        info = _TpmDeviceInfo()
        fn = ctypes.windll.tbs.Tbsi_GetDeviceInfo
        fn.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
        fn.restype = ctypes.c_uint32
        result = fn(ctypes.sizeof(info), ctypes.byref(info))
    except (OSError, AttributeError):
        return UNKNOWN, ""
    if result == TBS_E_TPM_NOT_FOUND:
        return OFF, ""
    if result != TBS_SUCCESS:
        return UNKNOWN, f"0x{result:08X}"
    if info.tpmVersion == 2:
        return ON, "2.0"
    if info.tpmVersion == 1:
        return OFF, "1.2"                    # Riot needs 2.0
    return UNKNOWN, str(info.tpmVersion)


def read_secure_boot():
    """ON / OFF / UNKNOWN from the registry value Windows keeps for Settings (readable without admin). A PC that
    started in old BIOS (Legacy/CSM) mode has no value at all: that counts as off - Secure Boot needs UEFI."""
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\SecureBoot\State") as k:
            value, _ = winreg.QueryValueEx(k, "UEFISecureBootEnabled")
    except FileNotFoundError:
        return OFF
    except OSError:
        return UNKNOWN
    return ON if value == 1 else OFF


def windows_11(build=None):
    build = sys.getwindowsversion().build if build is None else build
    return build >= 22000


@dataclass
class Readiness:
    windows11: bool
    tpm: str
    tpm_version: str
    secure_boot: str
    missing: list = field(default_factory=list)     # ["TPM 2.0", "Secure Boot"]
    unknown: list = field(default_factory=list)

    @property
    def ready(self):
        return not self.missing and not self.unknown

    @property
    def guides(self):
        """[(button label, url)] for what is missing (or couldn't be read)."""
        need = self.missing + self.unknown
        out = []
        if "TPM 2.0" in need:
            out.append(("How to turn on TPM", TPM_GUIDE))
        if "Secure Boot" in need:
            out.append(("How to turn on Secure Boot", SECURE_BOOT_GUIDE))
        return out

    def title(self):
        if self.ready:
            return "TPM 2.0 and Secure Boot are on"
        if self.missing:
            what = " and ".join(self.missing)
            need = "VALORANT needs" if self.windows11 else "Riot's new rule needs"
            return f"{what} {'is' if len(self.missing) == 1 else 'are'} off — {need} {'it' if len(self.missing) == 1 else 'them'}"
        return "Couldn't read " + " / ".join(self.unknown)

    def detail(self):
        if self.ready:
            if self.windows11:
                return "Riot's anti-cheat needs both on Windows 11 — you're set."
            return (f"Riot needs both on Windows 10 from {RULE_DATE} for Ascendant and above, and for more ranks "
                    "during 2027 — you're already set.")
        facts = []
        if self.tpm == OFF and self.tpm_version:
            facts.append(f"This PC's security chip is TPM {self.tpm_version}; Riot needs 2.0.")
        if self.unknown:
            facts.append(f"Windows didn't say whether {' or '.join(self.unknown)} is on.")
        if self.windows11:
            rule = ("On Windows 11 VALORANT doesn't start without TPM 2.0 and Secure Boot (it shows a VAN 9001 or "
                    "VAN 9003 error).")
        else:
            rule = (f"From {RULE_DATE} Riot needs TPM 2.0 and Secure Boot for Ascendant and above on Windows 10, "
                    "and for more ranks during 2027.")
        return " ".join(facts + [rule, "You switch them on once in your PC's BIOS/UEFI setup — Riot's guide shows "
                                       "the steps. TrueStretch only checks; it never changes security settings."])


def check(tpm=None, secure_boot=None, windows11=None):
    """Readiness for Riot's rule. Readers are injectable for tests."""
    tpm_state, tpm_version = tpm if tpm is not None else read_tpm()
    sb = secure_boot if secure_boot is not None else read_secure_boot()
    w11 = windows_11() if windows11 is None else windows11
    r = Readiness(w11, tpm_state, tpm_version, sb)
    for name, state in (("TPM 2.0", tpm_state), ("Secure Boot", sb)):
        if state == OFF:
            r.missing.append(name)
        elif state == UNKNOWN:
            r.unknown.append(name)
    return r
