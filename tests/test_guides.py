"""Hardware-free test of truestretch/guides.py: which control panel each "Open" button starts, and that every
driver step fills in the stretch size. Nothing is started: Popen, Store-app and URI openers are fakes."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from truestretch import guides  # noqa: E402

fails = []


def check(c, t):
    print(("PASS " if c else "FAIL ") + t)
    if not c:
        fails.append(t)


calls = []
guides.subprocess = type("S", (), {"Popen": staticmethod(lambda args: calls.append(("popen", args)))})
guides.open_installed_store_app = lambda family, app: calls.append(("store", family, app))
guides.open_uri = lambda uri: calls.append(("uri", uri))


class FakePath:
    def __init__(self, exists, name):
        self.exists, self.name = exists, name

    def is_file(self):
        return self.exists

    def __str__(self):
        return self.name


# NVIDIA: the classic exe when it's there, else the Store app
guides.NVIDIA_CP_EXE = FakePath(True, "nvcplui.exe")
calls.clear(); guides.open_nvidia()
check(calls == [("popen", ["nvcplui.exe"])], "NVIDIA: starts the installed Control Panel exe")
guides.NVIDIA_CP_EXE = FakePath(False, "nvcplui.exe")
calls.clear(); guides.open_nvidia()
check(calls and calls[0][0] == "store" and "NVIDIAControlPanel" in calls[0][1], "NVIDIA: falls back to the Store app")

# AMD: the exe, or a plain error the UI can show
guides.AMD_EXE = FakePath(True, "RadeonSoftware.exe")
calls.clear(); guides.open_amd()
check(calls == [("popen", ["RadeonSoftware.exe"])], "AMD: starts AMD Software")
guides.AMD_EXE = FakePath(False, "RadeonSoftware.exe")
try:
    guides.open_amd()
    check(False, "AMD missing: raises")
except FileNotFoundError as e:
    check("isn't installed" in str(e), f"AMD missing: a plain sentence, not a path ({e})")

# Intel, OMEN, Windows display settings
calls.clear(); guides.open_intel(); guides.open_omen(); guides.open_display_settings()
check(calls[0][1] == "AppUp.IntelGraphicsExperience", "Intel: Graphics Command Center from the Store")
check("OMENCommandCenter" in calls[1][1], "OMEN Gaming Hub from the Store")
check(calls[2] == ("uri", "ms-settings:display"), "Windows display settings opens the Display page")

# Every guide: a title, an opener, and steps that take the size
for vendor, g in guides.GUIDES.items():
    check(g["title"] and callable(g["open"]) and g["steps"], f"{vendor}: title, Open button and steps")
    text = " ".join(body.format(w=1440, h=1080) for _, body in g["steps"])
    check("1440" in text and "1080" in text and "{" not in text, f"{vendor}: the steps name the stretch size")
    check(any("black bars" in b or "Full" in b or "Stretch" in b for _, b in g["steps"]),
          f"{vendor}: one step makes the picture fill the screen")

print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED")
sys.exit(1 if fails else 0)
