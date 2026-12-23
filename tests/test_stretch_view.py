"""The picture on the Stretch tab: what it draws, dragging, and getting the file (no network, no VALORANT needed)."""
import hashlib
import io
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PICTURE = ROOT / "docs/assets/app/scene-1.jpg"
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="ts-view-")
os.environ["TRUESTRETCH_SCENE"] = ""
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(ROOT))
from PySide6.QtCore import QPoint, Qt                                    # noqa: E402
from PySide6.QtTest import QTest                                         # noqa: E402
from PySide6.QtWidgets import QApplication                               # noqa: E402
app = QApplication([])
from truestretch import scene                                            # noqa: E402
from truestretch.ui.stretch_view import SPLIT, StretchView               # noqa: E402

fails = []


def check(ok, what):
    print(("PASS " if ok else "FAIL ") + what)
    if not ok:
        fails.append(what)


# ---- the file ----
data = PICTURE.read_bytes()
check(hashlib.sha256(data).hexdigest() == scene.SHA256, "the website's picture is the one the program expects")
check(len(data) < 600_000, f"the picture is a small download ({len(data) // 1024} KB)")
check((PICTURE.parent / "NOTICE.txt").exists(), "the picture has its own notice next to it")
check(scene.load() is None, "no picture on this PC yet: None, no error")
del os.environ["TRUESTRETCH_SCENE"]
real, answer = scene.urllib.request.urlopen, [b""]


asked = []


def fake(req, timeout=0):
    asked.append(req.full_url.split("/")[2])
    if answer[0] is None or (answer[0] == "site down" and "github" not in asked[-1]):
        raise OSError("offline")
    return io.BytesIO(data if answer[0] == "site down" else answer[0])


scene.urllib.request.urlopen = fake
answer[0] = None
check(scene.fetch() is None and not scene.cached().exists(), "offline: nothing shown, nothing written")
check(asked == ["truestretch.pro", "raw.githubusercontent.com"], "both addresses are tried, the website first")
answer[0] = "site down"
check(scene.fetch() == data, "website not found (some VPNs): the same picture comes from GitHub")
scene.cached().unlink()
answer[0] = data[:-1] + b"x"
check(scene.fetch() is None and not scene.cached().exists(), "a different file is never kept")
answer[0] = data
check(scene.fetch() == data and scene.load() == data, "downloaded once, then read from this PC")
scene.cached().write_bytes(b"broken")
check(scene.load() is None, "a damaged file is ignored")

# ---- the view ----
view = StretchView()
got = []
view.ready.connect(lambda: got.append(1))
view.resize(1000, 300)
view.show()
view.grab()
check(not view.has_picture(), "no picture: the view stays empty and doesn't crash")
answer[0] = b"nothing"
view.want_picture(allowed=False)
check(not view._asked, "updates switched off: no download")
answer[0] = data
view.want_picture()
for _ in range(200):
    app.processEvents()
    if got:
        break
    QTest.qWait(10)
check(view.has_picture() and got == [1], "the picture appears by itself after the download")
scene.urllib.request.urlopen = real

for factor, words in ((1.3333, "1.33× wider"), (1.0, "No stretch"), (0.8, "No stretch"), (None, "No stretch")):
    view.set_stretch(factor, "1920 × 1080")
    check(view.stretch_text() == words, f"{factor}: {words}")
view.set_stretch(16 / 9, "1920 × 1080")
QTest.qWait(350)
check(abs(view.factor - 16 / 9) < 0.001, "the picture glides to the new size and ends exactly on it")

pw, ph = view.pixmap.width(), view.pixmap.height()
for w, h in ((820, 190), (1160, 400), (640, 190), (1160, 190)):
    view.setFixedSize(w, h)
    for split in (0.0, 0.3, 0.42, 1.0):
        for factor in (1.0, 1.23, 1.7778, 3.0):
            for panel in (split * w, w - split * w):
                if panel < 1:
                    continue
                s = view.source(panel, h, factor)
                inside = s.left() >= -0.5 and s.right() <= pw + 0.5 and s.top() >= 0 and s.bottom() <= ph + 0.5
                shape = (panel / s.width()) / (h / s.height())          # how much wider than tall it's drawn
                centre = abs(s.center().x() - scene.CENTER[0] * pw) < 0.5
                if not (inside and centre and abs(shape - factor) < 0.001):
                    check(False, f"{w}x{h} split {split} ×{factor}: inside {inside}, centred {centre}, ×{shape:.3f}")
check(not [f for f in fails if "split" in f], "every size: fills the panel, player centred, widened by the exact factor")

view.setFixedSize(1000, 300)
QTest.mouseClick(view, Qt.LeftButton, pos=QPoint(700, 150))
check(abs(view.split - 0.7) < 0.01 and view.moved, "a click moves the line there")
QTest.keyClick(view, Qt.Key_Left)
check(abs(view.split - 0.66) < 0.01, "the arrow keys move it too")
for x in (-0.5, 1.5):
    view.set_split(x)
    view.grab()
check(view.split == 1.0, "the line stops at the edge")
QTest.mouseDClick(view, Qt.LeftButton, pos=QPoint(100, 100))
check(view.split == SPLIT, "a double click puts it back")
view.close()

# ---- the same picture in the tour's small screens and the test window ----
from PySide6.QtGui import QImage                                # noqa: E402
from truestretch.ui import stretch_test, stretch_view                    # noqa: E402
check(not stretch_view.picture().isNull(), "one shared copy of the picture for every window")
shots = {}
for name, bars in (("full", False), ("bars", True)):
    small = stretch_test.ScreenPicture(1.33, bars=bars)
    shots[name] = small.grab().toImage().convertToFormat(QImage.Format_RGB32)
edge = {n: s.pixelColor(12, s.height() // 3).lightness() for n, s in shots.items()}
check(edge["bars"] == 0 and edge["full"] > 20, f"black bars are really black, a full screen isn't ({edge})")
kept, stretch_view._kept = stretch_view._kept, None
os.environ["TRUESTRETCH_SCENE"] = ""
full_disk = StretchView()
full_disk._use(data)
check(full_disk.has_picture(), "downloaded but not saved (full disk): shown all the same")
stretch_view._kept = None
small = stretch_test.ScreenPicture(1.33)
plain = small.grab().toImage()
check(stretch_view.picture().isNull() and plain.pixelColor(plain.width() // 2, plain.height() // 2).lightness() > 0,
      "offline: the small screens draw their own simple scene")
stretch_view._kept = kept

print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED")
sys.exit(1 if fails else 0)
