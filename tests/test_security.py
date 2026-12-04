"""Riot's TPM + Secure Boot rule (2.11.0): read-only readiness, the My PC row, Riot's guide buttons, and the
Optimize Max power row agreeing with Play Mode. Hardware-free except one read-only probe of this PC."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from truestretch import health, security as sec          # noqa: E402

fails = []


def check(c, t):
    print(("PASS " if c else "FAIL ") + t)
    c or fails.append(t)


ON, OFF, UNK = sec.ON, sec.OFF, sec.UNKNOWN

# ---- readiness --------------------------------------------------------------------------------------------
r = sec.check(tpm=(ON, "2.0"), secure_boot=ON, windows11=True)
check(r.ready and not r.missing and not r.guides, "both on -> ready, no guide buttons")
check(r.title() == "TPM 2.0 and Secure Boot are on", f"ready title ({r.title()})")
check("Windows 11" in r.detail(), "Windows 11 ready text")
r10 = sec.check(tpm=(ON, "2.0"), secure_boot=ON, windows11=False)
check("11 December" in r10.detail() and "Ascendant" in r10.detail(), "Windows 10 ready text names the rule")

r = sec.check(tpm=(ON, "2.0"), secure_boot=OFF, windows11=True)
check(r.missing == ["Secure Boot"] and not r.ready, "secure boot off -> missing")
check(r.title() == "Secure Boot is off — VALORANT needs it", f"single missing title ({r.title()})")
check([u for _, u in r.guides] == [sec.SECURE_BOOT_GUIDE], "only the Secure Boot guide offered")
check("VAN 9001" in r.detail() and "never changes security" in r.detail(), "Windows 11 detail: error + promise")
check("Secure Boot is off" not in r.detail(), "detail doesn't repeat the title")

r = sec.check(tpm=(OFF, ""), secure_boot=OFF, windows11=False)
check(r.title() == "TPM 2.0 and Secure Boot are off — Riot's new rule needs them", f"both missing title ({r.title()})")
check([u for _, u in r.guides] == [sec.TPM_GUIDE, sec.SECURE_BOOT_GUIDE], "both guides, TPM first")
check("Ascendant" in r.detail() and "2027" in r.detail(), "Windows 10 detail")
check(r.detail()[0].isupper(), "detail starts with a capital")

r = sec.check(tpm=(OFF, "1.2"), secure_boot=ON, windows11=False)
check(r.missing == ["TPM 2.0"] and "TPM 1.2" in r.detail(), "TPM 1.2 counts as missing 2.0")

r = sec.check(tpm=(UNK, "0x80284001"), secure_boot=ON, windows11=True)
check(not r.ready and not r.missing and r.unknown == ["TPM 2.0"], "unreadable TPM -> unknown, not missing")
check(r.title().startswith("Couldn't read"), "unknown title")
check([u for _, u in r.guides] == [sec.TPM_GUIDE], "unknown still offers the guide")

check(sec.windows_11(22000) and sec.windows_11(26100) and not sec.windows_11(19045), "Windows 11 by build number")

# ---- My PC row ---------------------------------------------------------------------------------------------
row = health.security_row("VALORANT", sec.check(tpm=(ON, "2.0"), secure_boot=ON, windows11=True))
check(row.status == health.GOOD and row.fix is None, "ready row: good, no button")
row = health.security_row("VALORANT", sec.check(tpm=(OFF, ""), secure_boot=OFF, windows11=True))
check(row.status == health.WARN and row.fix_label == "Open Riot's guides", "missing row: warn + guides button")
opened = []
health.open_uri, real_open = opened.append, health.open_uri
try:
    row.fix(None)
finally:
    health.open_uri = real_open
check(opened == [sec.TPM_GUIDE, sec.SECURE_BOOT_GUIDE], "button opens Riot's guides")
row = health.security_row("VALORANT", sec.check(tpm=(ON, "2.0"), secure_boot=OFF, windows11=False))
check(row.fix_label == "How to turn on Secure Boot", "one missing -> named button")
row = health.security_row("VALORANT", sec.check(tpm=(UNK, ""), secure_boot=ON, windows11=False))
check(row.status == health.INFO, "unknown row is info, not a warning")


class Broken:
    @property
    def ready(self):
        raise OSError("boom")


row = health.security_row("VALORANT", Broken())
check(row.status == health.INFO and "couldn't check" in row.title, "a failing read never breaks the page")

# ---- this PC (read-only) -----------------------------------------------------------------------------------
state, version = sec.read_tpm()
check(state in (ON, OFF, UNK), f"real TPM read works ({state} {version})")
check(sec.read_secure_boot() in (ON, OFF, UNK), "real Secure Boot read works")

# ---- Optimize Max power row vs Play Mode -------------------------------------------------------------------
from truestretch import optimizer as opt          # noqa: E402


class PC:
    power_plan = "Balanced"


class Eng:
    def __init__(self, on):
        self.on = on

    def play_mode_on(self):
        return self.on


real_get = opt._overlay_get
BALANCED = "00000000-0000-0000-0000-000000000000"
try:
    opt._overlay_get = lambda: BALANCED
    item = opt._power(PC(), Eng(True))
    check(item.state == opt.DONE and "while VALORANT runs" in item.current, "Play Mode on -> power row done")
    check("Play Mode" in item.note and not item.can_apply, "Play Mode note, nothing to apply")
    item = opt._power(PC(), Eng(False))
    check(item.state == opt.IMPROVE and item.can_apply, "Play Mode off -> still to do")
    check("Play Mode" in item.note, "to-do row points to Play Mode")
    item = opt._power(PC(), None)
    check(item.state == opt.IMPROVE, "no engine -> unchanged behaviour")
    opt._overlay_get = lambda: opt.BEST_PERFORMANCE
    item = opt._power(PC(), Eng(True))
    check(item.state == opt.DONE and item.current == "Best performance", "already best -> plain done")
finally:
    opt._overlay_get = real_get

print(f"\n{'ALL PASSED' if not fails else f'{len(fails)} FAILED'}")
sys.exit(1 if fails else 0)
