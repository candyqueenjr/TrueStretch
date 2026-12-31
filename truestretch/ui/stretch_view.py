"""See your stretch: one game picture, normal on the left and at the chosen size on the right, with a line to drag.

Both halves are centred on the player, like the middle of the screen in the game. The right half is that same picture
made wider by exactly the factor the chosen size gives on this screen.

While VALORANT starts or runs the same picture is the live status (`set_live`, ui/live.py): one whole picture, as wide as
the game is right now, a big label, and a bar with the keys or what to do."""

import threading

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPixmap, QPolygonF
from PySide6.QtWidgets import QPushButton, QSizePolicy, QWidget

from .. import hotkeys, scene
from . import icons
from . import live as live_text
from .theme import DISPLAY, button_font, palette
from .widgets import button, draw_figure, hbox, label, paint_focus

INK, PAPER, RED, AMBER = "#0f1923", "#ece8e1", "#ff4655", "#f3c552"      # over a picture the colours are the same in both themes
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


class LiveBar(QWidget):
    """The bar under the live picture: the hotkeys (a click does the same), or one sentence and one button."""

    HEIGHT = 58
    acted = Signal(str)                          # more | less | toggle | again

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground)
        self.setObjectName("LiveBar")
        self.setStyleSheet(f"""
            #LiveBar {{ background:{INK}; }}
            #LiveBar QLabel {{ color:{PAPER}; font-weight:600; }}
            #LiveBar QPushButton#Key {{ color:{PAPER}; border:1px solid #5d7183; padding:4px 9px;
                font-family:"{DISPLAY}"; font-weight:600; }}
            #LiveBar QPushButton#Key:hover {{ border-color:{PAPER}; background:#223444; }}""")
        self.line = label("", None, wrap=True)
        self.hints = {}
        row = hbox(spacing=8, margins=(18, 0, 14, 0))
        for action in ("more", "less", "toggle"):
            key = QPushButton()
            key.setObjectName("Key")
            key.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            key.setCursor(Qt.PointingHandCursor)
            key.clicked.connect(lambda _=False, a=action: self.acted.emit(a))
            text = label("")
            hint = QWidget()                     # hidden as a whole: no gap is left where a key isn't shown
            hint.setLayout(hbox(key, text, spacing=8, margins=(0, 0, 18, 0)))
            self.hints[action] = hint, key, text
            row.addWidget(hint)
        row.addWidget(self.line, 1)
        row.addStretch(0)
        self.again = button("Play when I close it", None, "Primary", lambda: self.acted.emit("again"),
                            "Press this, then close VALORANT yourself. TrueStretch sets everything up and starts it again.")
        self.cancel = button("Cancel", None, "Key", lambda: self.acted.emit("again"), "Don't start VALORANT again")
        row.addWidget(self.again)
        row.addWidget(self.cancel)
        self.setLayout(row)
        self.hide()

    def show_live(self, live, waiting=False):
        """`waiting`: the player has pressed "Play when I close it" and the game is still open."""
        self.line.setText("Close VALORANT whenever you like. It starts again by itself, stretched." if waiting
                          else live.line)
        self.line.setVisible(bool(self.line.text()) or not live.keys)
        self.layout().setStretch(self.layout().count() - 3, 0 if self.line.isVisibleTo(self) else 1)
        texts, missing = dict(live.keys), hotkeys.current().missing
        for action, (hint, key, text) in self.hints.items():
            what = texts.get(action, "")
            taken = action in missing            # another program holds these keys: a plain button, never a dead key
            key.setText(what[:1].upper() + what[1:] if taken else hotkeys.label(action))
            key.setAccessibleName(what if taken else f"{hotkeys.label(action)}: {what}")
            key.setToolTip("Another program uses the keys for this. Pick others in Settings, or click here" if taken else
                           "Press these keys in the game, or click here")
            text.setText("" if taken else what)
            hint.setVisible(action in texts)
        self.again.setVisible(live.again and not waiting)
        self.cancel.setVisible(waiting)
        self.show()


class StretchView(QWidget):
    ready = Signal()                 # the picture is there (now, or once it has been downloaded)
    acted = Signal(str)              # a key or the button of the live bar was clicked (see LiveBar)
    shared = Signal()                # the Share button on the picture (only with share=True)
    kept = Signal()                  # Save as a setup, next to it; only until the first setup exists (`can_keep`)
    _got = Signal(object)

    def __init__(self, parent=None, bar=True, share=False):
        super().__init__(parent)
        self.live = None              # live.Live while the game starts or runs
        self.tested = False           # the player has seen this size fill the screen (Test stretch)
        self.chosen = 1.0             # the factor of the chosen size (what `target` is without a game)
        self.bar = LiveBar(self) if bar else None
        if self.bar is not None:
            self.bar.acted.connect(self.acted)
        self.share_btn = self.keep_btn = None
        self.can_keep = False
        if share:
            self.share_btn = self._on_picture("Share", "external", self.shared,
                                              "Your stretch as a picture, normal next to stretched: copy it into a chat or save it")
            self.keep_btn = self._on_picture("Save as a setup", "star", self.kept,
                                             "Keep this size, your colours and laptop power under a name like Ranked or Fun. "
                                             "One click brings it back")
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

    def _on_picture(self, text, icon, signal, tip):
        b = QPushButton(self)
        b.setText(text)
        b.setObjectName("OnPicture")
        b.setFont(button_font(10))
        b.setIcon(icons.icon(icon, PAPER, 15, gap=5))
        b.setIconSize(QSize(20, 15))
        b.setCursor(Qt.PointingHandCursor)
        b.setToolTip(tip)
        b.setStyleSheet(f"""
            #OnPicture {{ background:{INK}; color:{PAPER}; border:1px solid #5d7183; padding:6px 12px; }}
            #OnPicture:hover, #OnPicture:focus {{ background:#223444; border-color:{PAPER}; }}""")
        b.clicked.connect(lambda _=False: signal.emit())
        b.hide()
        return b

    # ---- the picture --------------------------------------------------------

    def _use(self, data):
        if data and not picture(data).isNull():
            self.pixmap = picture()
            self._place_share()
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
        self.chosen = max(1.0, min(float(factor or 1.0), 3.0))
        self.normal, self.words = normal, words
        if self.live is None:
            self._aim(self.chosen)
        self._place_share()
        self.setAccessibleDescription(self.live.tip if self.live else self.stretch_text())
        self.update()

    def set_live(self, live, waiting=False):
        """The game starts or runs: show the moment instead of the comparison. None: back to comparing."""
        self.live = live
        if self.bar is not None:
            if live is None:
                self.bar.hide()
            else:
                self.bar.show_live(live, waiting)
        self.setCursor(Qt.ArrowCursor if live else Qt.SplitHCursor)
        self.setFocusPolicy(Qt.NoFocus if live else Qt.TabFocus)
        self.setAccessibleName("What your game looks like right now" if live else "Your stretch next to normal")
        self.setAccessibleDescription(live.tip if live else self.stretch_text())
        self.setToolTip(f"<p>{live.tip}</p>" if live else "Drag the line to compare")
        self._aim(live.factor if live else self.chosen)
        self._place_share()
        self.update()

    def _aim(self, factor):
        """Glide to this factor (at once when nobody is looking)."""
        if abs(factor - self.target) > 0.001:
            self.target = factor
            self.anim.stop()
            if self.isVisible() and self.has_picture():
                self.anim.setStartValue(self.factor)
                self.anim.setEndValue(factor)
                self.anim.start()
            else:
                self.factor = factor

    def stretch_text(self):
        return "No stretch" if self.chosen <= 1.004 else self.words or f"{self.chosen:.2f}× wider"

    def _glide(self, value):
        self.factor = float(value)
        self.update()

    def set_split(self, x):
        self.split = max(0.0, min(1.0, x))
        self.moved = True
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.live is None:
            self.set_split(event.position().x() / max(1, self.width()))

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton and self.live is None:
            self.set_split(event.position().x() / max(1, self.width()))

    def mouseDoubleClickEvent(self, _event):
        self.set_split(SPLIT)

    def keyPressEvent(self, event):
        step = {Qt.Key_Left: -0.04, Qt.Key_Right: 0.04}.get(event.key())
        if step is None or self.live is not None:
            super().keyPressEvent(event)
        else:
            self.set_split(self.split + step)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.bar is not None:
            self.bar.setGeometry(0, self.height() - LiveBar.HEIGHT, self.width(), LiveBar.HEIGHT)
        self._place_share()

    def _place_share(self):
        """Bottom right, above the credit: Save as a setup, Share. Not during a session, and not when nothing is stretched."""
        if self.share_btn is None:
            return
        size = self.share_btn.sizeHint()
        self.share_btn.setGeometry(self.width() - size.width() - 14, self.height() - size.height() - 30, size.width(), size.height())
        shown = self.has_picture() and self.live is None and self.chosen > 1.004
        self.share_btn.setVisible(shown)
        keep = self.keep_btn.sizeHint()
        self.keep_btn.setGeometry(self.share_btn.x() - keep.width() - 8, self.share_btn.y(), keep.width(), size.height())
        self.keep_btn.setVisible(shown and self.can_keep)

    # ---- painting -----------------------------------------------------------

    def source(self, width, height, factor):
        """The part of the picture that fills a `width` × `height` panel, stretched `factor` times."""
        return source_rect(self.pixmap, width, height, factor, 0.52, self.width())

    def paintEvent(self, _event):
        painter = QPainter(self)
        w, h = self.width(), self.height()
        if self.live is not None:
            self._paint_live(painter, w, h)
            return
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
        self._tag(painter, QRectF(x, 0, w - x, h), "Tested on this screen" if self.tested else
                  "Your stretch", self.stretch_text(), RED, "#ffffff", True, small)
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

    def _paint_live(self, painter, w, h):
        """One whole picture as wide as the game is now, the big label, and corners in red while it's stretched."""
        live, tall = self.live, h - (LiveBar.HEIGHT if self.bar is not None else 0)
        if self.has_picture():
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            painter.drawPixmap(QRectF(0, 0, w, tall), self.pixmap, self.source(w, tall, self.factor))
            self._credit(painter, w, tall)
        else:                                       # offline: a plain figure, exactly as wide as the game's players
            painter.fillRect(QRectF(0, 0, w, tall), QColor("#2b4257"))
            painter.fillRect(QRectF(0, tall * 0.8, w, tall * 0.2), QColor("#1c2d3d"))
            draw_figure(painter, w / 2, tall * 0.27, tall * 0.64, self.factor, QColor(PAPER))
        painter.setRenderHint(QPainter.Antialiasing)
        hot = live.tone == live_text.STRETCHED
        self._tag(painter, QRectF(0, 0, w, tall), live.caption, live.word, RED if hot else INK,
                  "#ffffff" if hot else PAPER, False, tall < 200 or w < 520, AMBER if live.tone == live_text.WARNING else None)
        if hot:
            painter.setRenderHint(QPainter.Antialiasing, False)
            for x, y, dx, dy in ((0, 0, 1, 1), (w, 0, -1, 1), (0, tall, 1, -1), (w, tall, -1, -1)):
                painter.fillRect(QRectF(x, y, 26 * dx, 4 * dy).normalized(), QColor(RED))
                painter.fillRect(QRectF(x, y, 4 * dx, 26 * dy).normalized(), QColor(RED))

    def _tag(self, painter, area, caption, text, back, ink, right, small, mark=None):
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
        if mark:                                     # something isn't as it should be: a coloured edge and caption
            painter.setBrush(QColor(mark))
            painter.drawRect(QRectF(box.left(), box.top(), 4, box.height()))
        side = Qt.AlignRight if right else Qt.AlignLeft
        inner = box.adjusted(pad, 6, -pad, -6)
        painter.setPen(QColor(mark or ink))
        painter.setFont(cap)
        painter.drawText(QRectF(inner.x(), inner.y(), inner.width(), fc.height()), side | Qt.AlignVCenter, caption)
        painter.setPen(QColor(ink))
        painter.setFont(big)
        painter.drawText(QRectF(inner.x(), inner.y() + fc.height(), inner.width(), fb.height()),
                         side | Qt.AlignVCenter, text)

    def _credit(self, painter, w, h):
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

    def _note(self, painter, w, h):
        self._credit(painter, w, h)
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
