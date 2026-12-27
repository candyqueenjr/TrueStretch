"""Show your friends (the stretch as a picture), and readable text colours in both themes. No network, no VALORANT."""
import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="ts-share-")
os.environ["TRUESTRETCH_SCENE"] = str(ROOT / "docs/assets/app/scene-1.jpg")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(ROOT))
from PySide6.QtCore import Qt                                            # noqa: E402
from PySide6.QtGui import QGuiApplication, QImage, QPixmap               # noqa: E402
from PySide6.QtTest import QTest                                         # noqa: E402
from PySide6.QtWidgets import QApplication                               # noqa: E402
app = QApplication([])
from truestretch.ui import share, theme                                  # noqa: E402
from truestretch.ui.stretch_view import StretchView, picture, source_rect  # noqa: E402
theme.load_fonts()
app.setStyleSheet(theme.stylesheet())
fails = []


def check(ok, what):
    print(("PASS " if ok else "FAIL ") + what)
    if not ok:
        fails.append(what)


# ---- the picture ----
classic = share.Stretch((1920, 1080), (1440, 1080), 4 / 3, "1.33× wider")
for shape, size in share.SIZES.items():
    image = share.draw(shape, classic)
    check((image.width(), image.height()) == size, f"{shape}: {size[0]} × {size[1]}, whatever Windows' scaling is")
    check(not image.textKeys(), f"{shape}: no hidden text inside the file")
wide = share.draw("wide", classic)
check(wide.pixelColor(960, 400).name() == "#ff4655", "wide: the red line stands between normal and stretched")
photo = picture()
for shape, (w, h) in {"wide": (956, 850), "tall": (1080, 532)}.items():
    for factor in (1.0, 1.23, 16 / 9, 2.4, 3.0):
        s = source_rect(photo, w, h, factor, 0.52)
        good = s.left() >= -0.5 and s.right() <= photo.width() + 0.5 and s.top() >= 0 and s.bottom() <= photo.height() + 0.5
        shown = (w / s.width()) / (h / s.height())
        check(good and abs(shown - factor) < 0.001, f"{shape} ×{factor:.2f}: fills its half, wider by exactly that")
other = share.draw("wide", share.Stretch((3440, 1440), (1080, 1440), 3.0))
check(other != wide and share.Stretch((3440, 1440), (1080, 1440), 3.0).wider() == "3.00× wider", "an own size: its own numbers")
check(share.draw("wide", classic, QPixmap()) is None or not photo.isNull(), "no game picture: nothing is drawn")

# ---- the button on the picture ----
view = StretchView(share=True)
asked = []
view.shared.connect(lambda: asked.append(1))
view.resize(860, 174)
view.set_stretch(4 / 3, "1920 × 1080", "1.33× wider")
view.show()
btn = view.share_btn
check(btn.isVisible() and view.rect().contains(btn.geometry()), "Share stands inside the picture, also in the smallest one")
QTest.mouseClick(btn, Qt.LeftButton)
check(asked == [1] and not view.moved, "a click opens it and doesn't move the line")
view.set_stretch(1.0, "1920 × 1080")
check(not btn.isVisible(), "nothing stretched: nothing to share")
view.set_stretch(1.5, "1920 × 1080")
from truestretch.ui import live as live_text                             # noqa: E402
view.set_live(live_text.Live("menu", live_text.NORMAL, "In the menu", "Normal"))
check(not btn.isVisible(), "hidden while VALORANT starts or runs")
view.set_live(None)
check(btn.isVisible(), "back after the game")
check(StretchView().share_btn is None, "the tour and the small window have no Share button")
view.close()

# ---- the window ----
d = share.ShareDialog(classic)
d.show()
first = d.image
d.shape.buttons["tall"].click()
check(d.image.height() == 1350 and d.image != first, "Tall draws the tall picture")
d.shape.buttons["wide"].click()
QTest.keyClick(d, Qt.Key_Return)
got = QGuiApplication.clipboard().image()
check(got.size() == d.image.size() and "Ctrl+V" in d.note.text(), "Enter copies the picture, and it says what to do next")


class Busy:
    calls = 0

    def setImage(self, _):
        Busy.calls += 1

    def image(self):
        return QImage()


real, share.QGuiApplication = share.QGuiApplication, type("G", (), {"clipboard": staticmethod(Busy)})
d.copy()
QTest.qWait(300)
check(Busy.calls == 2 and "Another program" in d.note.text(), "clipboard in use: tried twice, then said plainly")
share.QGuiApplication = real

folder = Path(tempfile.mkdtemp(prefix="ts-share-out-"))
d._ask_where = lambda: ""
d.save()
check(d.saved is None and not d.btn_show.isVisible(), "Save cancelled: nothing happens")
for name, kind in (("mine", b"\x89PNG"), ("small.jpg", b"\xff\xd8")):
    d._ask_where = lambda n=name: str(folder / n)
    d.save()
    data = d.saved.read_bytes()
    check(data.startswith(kind) and QImage(str(d.saved)).width() == 1920, f"saved as {d.saved.name}, opens as a picture")
    check(len(data) < 10_000_000, f"{d.saved.name}: small enough for a chat ({len(data) // 1024} KB)")
    check(not re.search(rb"(?i)users|appdata", data), f"{d.saved.name}: no path or user name inside")
check(d.btn_show.isVisible() and "Saved as" in d.note.text(), "it says where it is and can show it")
before = d.saved
(folder / "taken.png").mkdir()
d._ask_where = lambda: str(folder / "taken.png")         # a folder with that name: Windows refuses
d.save()
check("Not saved" in d.note.text() and "[" not in d.note.text() and d.saved == before, f"a refused save in plain words ({d.note.text()})")
check(classic.file_name() == "VALORANT stretched 1440x1080", "the suggested file name says the size only")
d.close()


# ---- text you can read (WCAG AA: 4.5 to 1) ----
def light(h):
    v = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    v = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in v]
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]


def contrast(a, b):
    a, b = sorted((light(a), light(b)), reverse=True)
    return (a + 0.05) / (b + 0.05)


for name, p in (("dark", theme.DARK), ("light", theme.LIGHT)):
    low = [f"{ink} on {back} {contrast(p[ink], p[back]):.2f}"
           for ink in ("text", "muted", "faint", "success", "warning", "danger", "info")
           for back in ("bg", "sidebar", "surface", "surface2") if contrast(p[ink], p[back]) < 4.5]
    check(not low, f"{name} theme: every text colour is readable on every background {low}")
    check(contrast("#086750" if p["dark"] else "#3ee0b9", p["text"]) >= 4.5, f"{name} theme: Ready on the chosen size too")
css = (ROOT / "docs/assets/site.css").read_text(encoding="utf-8")
var = {k: v for k, v in re.findall(r"--([a-z0-9]+): (#[0-9A-Fa-f]{6});", css.split("}")[0])}
low = [f"{i} on {b} {contrast(var[i], var[b]):.2f}" for i in ("cream", "muted", "faint") for b in ("navy", "dark", "panel", "panel2")
       if contrast(var[i], var[b]) < 4.5]
check(not low, f"website: every text colour is readable {low}")
cream = dict(re.findall(r"--(muted|faint): (#[0-9A-Fa-f]{6});", next(m for m in re.findall(r"\.cream \{[^}]*\}", css) if "--faint" in m)))
check(all(contrast(c, var["cream"]) >= 4.5 for c in cream.values()) and len(cream) == 2, "website: also on the light sections")

print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED")
sys.exit(1 if fails else 0)
