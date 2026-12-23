"""See your stretch: one game picture, normal on the left and at the chosen size on the right, with a line to drag.

Both halves are centred on the player, like the middle of the screen in the game. The right half is that same picture
made wider by exactly the factor the chosen size gives on this screen."""

import threading

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPixmap, QPolygonF
from PySide6.QtWidgets import QSizePolicy, QWidget

from .. import scene
from .theme import button_font, palette
from .widgets import paint_focus

INK, PAPER, RED = "#0f1923", "#ece8e1", "#ff4655"      # over a picture the colours are the same in both themes
SPLIT = 0.42                                           # where the line starts

_kept = None              # one copy for the tab, the tour and the test window (no QPixmap before the QApplication exists)


def picture(data=None):
    """The game picture when it's on this PC (or just downloaded: `data`), else an empty pixmap."""
    global _kept
    if _kept is None:
        data = data or scene.load()
        if not data:
            return QPixmap()
        _kept = QPixmap.fromImage(QImage.fromData(data))
    return _kept


def source_rect(pixmap, width, height, factor, share, reach=None):
    """The part of the picture that fills a `width` × `height` panel, stretched `factor` times, with the player in the
    middle and `share` of the height tall. `reach`: the widest panel (at factor 1) that has to be filled."""
    pw, ph = pixmap.width(), pixmap.height()
    cx, cy = scene.CENTER[0] * pw, scene.CENTER[1] * ph
    room = 2 * min(cx, pw - cx)                           # the picture must fill the panel to both sides
    tall = min(ph * 0.94, room * height / max(1, reach or width), ph * scene.FIGURE / share)
    wide = tall * width / max(1, height) / factor
    top = max(0.0, min(ph - tall, cy - tall * 0.53))
    return QRectF(cx - wide / 2, top, wide, tall)


class StretchView(QWidget):
    ready = Signal()                 # the picture is there (now, or once it has been downloaded)
    _got = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pixmap = QPixmap()
        self.split = SPLIT
        self.factor = 1.0             # what is drawn (glides to the target)
        self.target = 1.0
        self.normal = self.words = ""
        self.moved = False
        self._asked = False
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(300)
        self.setCursor(Qt.SplitHCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName("Your stretch next to normal")
        self.setToolTip("Drag the line to compare")
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(260)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self._glide)
        self._got.connect(self._use)
        self.pixmap = picture()

    # ---- the picture --------------------------------------------------------

    def _use(self, data):
        if data and not picture(data).isNull():
            self.pixmap = picture()
            self.ready.emit()
            self.update()

    def has_picture(self):
        return not self.pixmap.isNull()

    def want_picture(self, allowed=True):
        """Get the picture in the background, once per start of the program."""
        if self.has_picture() or self._asked or not allowed:
            return
        self._asked = True
        if not picture().isNull():                    # another window has fetched it meanwhile
            self._use(scene.load())
            return

        def work():
            data = scene.fetch()
            try:
                self._got.emit(data)
            except RuntimeError:              # the page was rebuilt (theme switch) or the program closed meanwhile
                pass
        threading.Thread(target=work, name="stretch-picture", daemon=True).start()

    # ---- what it shows ------------------------------------------------------

    def set_stretch(self, factor, normal="", words=""):
        """`factor`: how many times wider players look; `normal`: the screen's own size in words;
        `words`: how the chosen size's tile says it, so picture and tile never disagree by a rounded digit."""
        factor = max(1.0, min(float(factor or 1.0), 3.0))
        self.normal, self.words = normal, words
        if abs(factor - self.target) > 0.001:
            self.target = factor
            self.anim.stop()
            if self.isVisible() and self.has_picture():
                self.anim.setStartValue(self.factor)
                self.anim.setEndValue(factor)
                self.anim.start()
            else:
                self.factor = factor
        self.setAccessibleDescription(self.stretch_text())
        self.update()

    def stretch_text(self):
        return "No stretch" if self.target <= 1.004 else self.words or f"{self.target:.2f}× wider"

    def _glide(self, value):
        self.factor = float(value)
        self.update()

    def set_split(self, x):
        self.split = max(0.0, min(1.0, x))
        self.moved = True
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.set_split(event.position().x() / max(1, self.width()))

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            self.set_split(event.position().x() / max(1, self.width()))

    def mouseDoubleClickEvent(self, _event):
        self.set_split(SPLIT)

    def keyPressEvent(self, event):
        step = {Qt.Key_Left: -0.04, Qt.Key_Right: 0.04}.get(event.key())
        if step is None:
            super().keyPressEvent(event)
        else:
            self.set_split(self.split + step)

    # ---- painting -----------------------------------------------------------

    def source(self, width, height, factor):
        """The part of the picture that fills a `width` × `height` panel, stretched `factor` times."""
        return source_rect(self.pixmap, width, height, factor, 0.52, self.width())

    def paintEvent(self, _event):
        painter = QPainter(self)
        w, h = self.width(), self.height()
        if not self.has_picture():
            painter.fillRect(self.rect(), QColor(palette()["surface2"]))
            return
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        x = round(self.split * w)
        if x > 0:
            painter.drawPixmap(QRectF(0, 0, x, h), self.pixmap, self.source(x, h, 1.0))
        if x < w:
            painter.drawPixmap(QRectF(x, 0, w - x, h), self.pixmap, self.source(w - x, h, self.factor))
        painter.setRenderHint(QPainter.Antialiasing)
        small = h < 230
        self._tag(painter, QRectF(0, 0, x, h), "Normal", self.normal or "Your screen", INK, PAPER, False, small)
        self._tag(painter, QRectF(x, 0, w - x, h), "Your stretch", self.stretch_text(), RED, "#ffffff", True, small)
        self._note(painter, w, h)
        # the line and its handle
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(RED))
        painter.drawRect(QRectF(max(0, min(w - 3, x - 1.5)), 0, 3, h))
        s = 38
        box = QRectF(max(0, min(w - s, x - s / 2)), h * 0.62 - s / 2, s, s)
        painter.drawRect(box)
        painter.setBrush(QColor("#ffffff"))
        c = box.center()
        painter.drawRect(QRectF(c.x() - 7, c.y() - 1.5, 14, 3))
        for d in (-1, 1):
            painter.drawPolygon(QPolygonF([QPointF(c.x() + d * 13, c.y()), QPointF(c.x() + d * 6, c.y() - 6),
                                           QPointF(c.x() + d * 6, c.y() + 6)]))
        paint_focus(self, painter)

    def _tag(self, painter, area, caption, text, back, ink, right, small):
        """A solid label in the panel's outer top corner; left out when the panel is too narrow for it."""
        big, cap = button_font(17 if small else 23, QFont.Bold, 0.6), button_font(8.5, QFont.DemiBold, 1.4)
        fb, fc = QFontMetricsF(big), QFontMetricsF(cap)
        pad, gap = 12, 14 if small else 20
        wide = max(fb.horizontalAdvance(text.upper()), fc.horizontalAdvance(caption.upper())) + 2 * pad + 4
        tall = fc.height() + fb.height() + 12
        if area.width() < wide + 2 * gap:
            return
        box = QRectF(area.right() - gap - wide if right else area.left() + gap, gap, wide, tall)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(back))
        painter.drawRect(box)
        side = Qt.AlignRight if right else Qt.AlignLeft
        inner = box.adjusted(pad, 6, -pad, -6)
        painter.setPen(QColor(ink))
        painter.setFont(cap)
        painter.drawText(QRectF(inner.x(), inner.y(), inner.width(), fc.height()), side | Qt.AlignVCenter, caption)
        painter.setFont(big)
        painter.drawText(QRectF(inner.x(), inner.y() + fc.height(), inner.width(), fb.height()),
                         side | Qt.AlignVCenter, text)

    def _note(self, painter, w, h):
        font = QFont(self.font())
        font.setPointSizeF(8)
        painter.setFont(font)
        fm = QFontMetricsF(font)
        text = "VALORANT footage: Riot Games"
        wide = fm.horizontalAdvance(text) + 14
        box = QRectF(w - wide, h - fm.height() - 6, wide, fm.height() + 6)
        ink = QColor(INK)
        ink.setAlpha(190)
        painter.fillRect(box, ink)
        painter.setPen(QColor(PAPER))
        painter.drawText(box, Qt.AlignCenter, text)
        if not self.moved:
            font = button_font(9, QFont.DemiBold, 1.4)
            painter.setFont(font)
            fm = QFontMetricsF(font)
            text = "Drag to compare"
            box = QRectF(14, h - fm.height() - 24, fm.horizontalAdvance(text.upper()) + 24, fm.height() + 10)
            if box.right() < self.split * w - 24:
                painter.fillRect(box, QColor(INK))
                painter.setPen(QColor(PAPER))
                painter.drawText(box, Qt.AlignCenter, text)
