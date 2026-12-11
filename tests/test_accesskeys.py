"""Optimize Max: the keyboard-shortcut row (Sticky / Filter / Toggle Keys shortcuts, one row since 3.5.0) on the real
PC. Simulate a fresh Windows install (every shortcut on), scan, apply (only the shortcut bits may change), verify by
re-scan, undo through the JSON undo data, and check the live state and the registry keys are identical to before. The
real settings are put back at the end whatever happens. A feature the player uses (it is on) is never touched."""
import json
import os
import subprocess
import sys
import tempfile

os.environ["APPDATA"] = tempfile.mkdtemp(prefix="ts-keys-")
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
assert "valorant-win64-shipping.exe" not in subprocess.run(
    ["tasklist"], capture_output=True, text=True).stdout.lower(), "close VALORANT first"

from truestretch import accesskeys as ak                                     # noqa: E402
from truestretch.optimizer import DONE, IMPROVE, INFO                        # noqa: E402
from truestretch.optimizer_more import accessibility_hotkey_items            # noqa: E402

fails = []


def check(c, t):
    print(("PASS " if c else "FAIL ") + t)
    c or fails.append(t)


def row():
    rows = accessibility_hotkey_items()
    check(len(rows) == 1 and rows[0].id == "hotkeys", "scan lists one row for the three shortcuts")
    return rows[0]


check(all(ak.feature(f.id) is f for f in ak.FEATURES), "accesskeys.feature finds every feature by id")
originals = {f.id: ak.snapshot(f) for f in ak.FEATURES}
free = [f for f in ak.FEATURES if not originals[f.id]["live"]["dwFlags"] & ak.ON]
used = [f for f in ak.FEATURES if f not in free]
try:
    if not free:
        check(row().state == INFO and not row().can_apply, "every feature in use -> info, nothing to apply")
    else:
        for f in free:
            ak.set_hotkey(f, True)                                   # what a fresh Windows install has
        check(all(ak.hotkey_active(f) == (True, True) for f in free), "shortcuts on (live + registry) for the test")
        it = row()
        check(it.state == IMPROVE and it.can_apply and it.current == "On", f"scan says On -> can improve ({it.current})")
        check(all(f.title in it.note for f in used) if used else "stay available" in it.note,
              "the note names a feature in use, or says the features stay available")
        data = json.loads(json.dumps(it._snapshot()))             # the undo file round-trips through JSON
        check(set(data) == {f.id for f in free}, "the snapshot holds exactly the shortcuts that will change")
        it._apply()
        check(all(ak.hotkey_active(f) == (False, False) for f in free), "apply turned every shortcut off (live + registry)")
        check(all(ak.snapshot(f) == originals[f.id] for f in used), "a feature in use is untouched")
        check(row().state == DONE, "re-scan verifies Off")
        for f in free:
            now = ak.fields(ak.read(f))
            before = data[f.id]["live"]
            same_rest = {k: v for k, v in now.items() if k != "dwFlags"} == {k: v for k, v in before.items()
                                                                               if k != "dwFlags"}
            check(same_rest and (now["dwFlags"] | ak.HOTKEY) == before["dwFlags"], f"{f.title}: only the shortcut bit changed")
        it._restore(data)
        check(all(ak.snapshot(f) == data[f.id] for f in free), "undo -> live state and registry identical to before apply")
        check(row().state == IMPROVE, "after undo the scan says 'can improve' again")
finally:
    for f in ak.FEATURES:
        ak.restore(f, originals[f.id])
check(all(ak.snapshot(f) == originals[f.id] for f in ak.FEATURES), "real settings put back exactly")

print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED")
sys.exit(1 if fails else 0)
