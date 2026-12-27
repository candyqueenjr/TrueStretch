"""Show your friends: the player's own stretch as a picture to paste into a chat or to save.

The same game picture as on the Stretch tab, normal next to stretched, with the player's own size on it. Nothing else goes
into the file: no name, no account, no monitor, no path. The picture never leaves the PC by itself."""

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QRectF, QStandardPaths, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QGuiApplication, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QDialog, QFileDialog, QSizePolicy, QWidget

from .. import APP_NAME
from ..paths import log, resource_path
from ..system import plain_error, reveal_file
from .stretch_view import INK, PAPER, RED, picture, source_rect
from .theme import BODY, DISPLAY, palette
from .widgets import Segmented, button, hbox, label, vbox

SIZES = {"wide": (1920, 1080), "tall": (1080, 1350)}
SITE = "truestretch.pro"
CREDIT = "VALORANT footage: Riot Games. TrueStretch isn't endorsed by Riot Games."


@dataclass
class Stretch:
    native: tuple                # the screen's own size
    size: tuple                  # the size the game gets
    factor: float                # how many times wider players look
    words: str = ""              # as the size's tile says it ("1.33× wider")

    def wider(self):
        return self.words or f"{self.factor:.2f}× wider"

    def file_name(self):
        return f"VALORANT stretched {self.size[0]}x{self.size[1]}"


def _font(family, px, weight, spacing=0.0):
    f = QFont(family)
    f.setPixelSize(round(px))                     # pixels, not points: the same picture on every PC and at every scaling
    f.setWeight(weight)
    f.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
    return f


def _text(painter, x, y, text, font, ink, width=None):
    """Text with its top left corner at x, y; made smaller until it fits `width`. Returns its height."""
    fm = QFontMetricsF(font)
    while width and fm.horizontalAdvance(text) > width and font.pixelSize() > 12:
        font.setPixelSize(font.pixelSize() - 1)
        fm = QFontMetricsF(font)
    painter.setFont(font)
    painter.setPen(QColor(ink))
    painter.drawText(QRectF(x, y, fm.horizontalAdvance(text) + 20, fm.height()), Qt.AlignLeft | Qt.AlignVCenter, text)
    return fm.height()


def _tag(painter, area, caption, text, back, ink):
    cap, big = _font(DISPLAY, 25, QFont.DemiBold, 3), _font(DISPLAY, 58, QFont.Bold, 1)
    wide = max(QFontMetricsF(cap).horizontalAdvance(caption), QFontMetricsF(big).horizontalAdvance(text)) + 52
    box = QRectF(area.left() + 32, area.top() + 32, wide, 118)
    painter.fillRect(box, QColor(back))
    _text(painter, box.left() + 26, box.top() + 12, caption, cap, ink)
    _text(painter, box.left() + 26, box.top() + 38, text, big, ink)


def draw(shape, stretch, photo=None):
    """The finished picture as a QImage, or None while the game picture isn't on this PC."""
    photo = photo or picture()
    if photo.isNull():
        return None
    w, h = SIZES[shape]
    image = QImage(w, h, QImage.Format_RGB32)
    image.fill(QColor(INK))
    p = QPainter(image)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
    line = 8
    if shape == "wide":
        tall, half = 850, (w - line) / 2
        normal, wider = QRectF(0, 0, half, tall), QRectF(half + line, 0, half, tall)
        p.fillRect(QRectF(half, 0, line, tall), QColor(RED))
    else:
        tall, half = 1072, (1072 - line) / 2
        normal, wider = QRectF(0, 0, w, half), QRectF(0, half + line, w, half)
        p.fillRect(QRectF(0, half, w, line), QColor(RED))
    for area, factor in ((normal, 1.0), (wider, stretch.factor)):
        p.drawPixmap(area, photo, source_rect(photo, area.width(), area.height(), factor, 0.52))
    _tag(p, normal, "NORMAL", f"{stretch.native[0]} × {stretch.native[1]}", INK, PAPER)
    _tag(p, wider, "MY STRETCH", f"{stretch.size[0]} × {stretch.size[1]}", RED, "#ffffff")

    logo = QPixmap(str(resource_path("assets/app.png")))
    headline = f"PLAYERS LOOK {stretch.wider().upper()}"
    big = _font(DISPLAY, 104 if shape == "wide" else 92, QFont.Bold, 1)
    if shape == "wide":
        _text(p, 48, tall + 30, headline, big, PAPER, 1180)
        _text(p, 50, h - 56, CREDIT, _font(BODY, 25, QFont.Normal), "#97a3ad", 1180)
        site = _font(DISPLAY, 64, QFont.Bold, 1)
        x = w - 48 - QFontMetricsF(site).horizontalAdvance(SITE)
        _text(p, x, tall + 78, SITE, site, PAPER)
        p.drawPixmap(QRectF(x - 100, tall + 76, 80, 80), logo, QRectF(logo.rect()))
    else:
        _text(p, 40, tall + 16, headline, big, PAPER, w - 80)
        p.drawPixmap(QRectF(40, tall + 138, 64, 64), logo, QRectF(logo.rect()))
        _text(p, 122, tall + 137, SITE, _font(DISPLAY, 54, QFont.Bold, 1), PAPER)
        _text(p, 40, h - 54, CREDIT, _font(BODY, 25, QFont.Normal), "#97a3ad", w - 80)
    p.end()
    return image


class Preview(QWidget):
    """The picture as large as the window allows, never distorted."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.image = None
        self.setMinimumSize(320, 240)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def show_image(self, image):
        self.image = image
        self.update()

    def paintEvent(self, _event):
        if self.image is None:
            return
        painter, r = QPainter(self), self.devicePixelRatioF()
        size = self.image.size().scaled(self.size(), Qt.KeepAspectRatio)
        small = self.image.scaled(size * r, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)     # sharp text in the small view
        box = QRectF((self.width() - size.width()) / 2, (self.height() - size.height()) / 2, size.width(), size.height())
        painter.drawImage(box, small)
        painter.setPen(QColor(palette()["border_strong"]))
        painter.drawRect(box.adjusted(0, 0, -1, -1))


class ShareDialog(QDialog):
    def __init__(self, stretch, parent=None):
        super().__init__(parent)
        self.stretch = stretch
        self.saved = None
        self.setWindowTitle(f"{APP_NAME} — Show your friends")
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setMinimumSize(560, 500)
        self.preview = Preview()
        self.shape = Segmented([("wide", "Wide, for a chat"), ("tall", "Tall, for a phone")], "wide")
        self.shape.changed.connect(lambda _: self._draw())
        self.note = label("Only your stretch is on it: no name, no account.", "Muted", wrap=True)
        self.btn_copy = button("Copy picture", "copy", "Primary", self.copy)
        self.btn_copy.setDefault(True)
        self.btn_save = button("Save as a file", "download", None, self.save)
        self.btn_show = button("Show the file", "folder", "Ghost", lambda: self.saved and reveal_file(self.saved))
        self.btn_show.hide()
        head = hbox(label("Show your friends", "H1"), None, self.shape, spacing=12)
        foot = hbox(self.btn_copy, self.btn_save, self.btn_show, None, button("Close", None, "Ghost", self.reject), spacing=10)
        root = vbox(head, spacing=14, margins=(24, 20, 24, 18))
        root.addWidget(self.preview, 1)
        root.addWidget(self.note)
        root.addLayout(foot)
        self.setLayout(root)
        self.resize(820, 640)
        screen = (parent or self).screen()
        if screen:                                   # small or strongly scaled screens
            room = screen.availableGeometry()
            self.resize(min(820, room.width() - 40), min(640, room.height() - 60))
        self._draw()

    def _draw(self):
        self.image = draw(self.shape.value(), self.stretch)
        self.preview.show_image(self.image)
        self.preview.setAccessibleName(f"Your picture: normal {self.stretch.native[0]} × {self.stretch.native[1]} next to "
                                       f"{self.stretch.size[0]} × {self.stretch.size[1]}, {self.stretch.wider()}")

    def _say(self, text, name="success"):
        self.note.setText(text)
        self.note.setStyleSheet(f"color:{palette()[name]}; font-weight:600;")

    # ---- copy --------------------------------------------------------------

    def copy(self, _checked=False, again=True):
        """On the clipboard as an image. Windows lets only one program at a time use the clipboard: try twice, then say so."""
        board = QGuiApplication.clipboard()
        board.setImage(self.image)
        if board.image().size() == self.image.size():        # read back: it's really there
            self._say("Copied. Paste it into Discord or any chat with Ctrl+V.")
        elif again:
            QTimer.singleShot(200, lambda: self.copy(again=False))
        else:
            log.info("Share picture: another program holds the clipboard")
            self._say("Another program is using the clipboard. Press Copy picture again, or save it as a file.", "warning")

    # ---- save --------------------------------------------------------------

    def _ask_where(self):
        folder = Path(QStandardPaths.writableLocation(QStandardPaths.PicturesLocation) or Path.home())
        name, _kind = QFileDialog.getSaveFileName(self, "Save your picture", str(folder / f"{self.stretch.file_name()}.png"),
                                                  "Picture (*.png);;Smaller picture (*.jpg)")
        return name

    def save(self):
        name = self._ask_where()
        if not name:
            return
        path = Path(name)
        if path.suffix.lower() not in (".png", ".jpg", ".jpeg"):
            path = path.with_name(path.name + ".png")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "wb"):                   # Qt only says "failed": Windows' own reason reads better
                pass
            if not self.image.save(str(path), quality=92 if path.suffix.lower() != ".png" else -1):
                raise OSError("The picture couldn't be written. Is the drive full?")
        except OSError as exc:
            log.info("Share picture: not saved (%s)", exc)
            self._say(f"Not saved. {plain_error(exc)}", "warning")
            return
        self.saved = path
        self.btn_show.show()
        self._say(f"Saved as {path.name}.")
