"""Test stretch: the desktop stretches for a few seconds and the player clicks the picture that looks like their screen.

Used by the Test stretch button and by the welcome tour, so black bars turn up here and not in the first match. The
desktop always goes back afterwards: whatever happens in the window, after the countdown, or when VALORANT starts."""

from dataclasses import dataclass

from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QDialog, QSizePolicy, QWidget

from .. import APP_NAME, hotkeys
from ..engine import StretchError
from ..paths import log
from ..system import plain_error
from .stretch_view import picture, source_rect
from .theme import display_font, palette
from .widgets import button, draw_figure, hbox, label, paint_focus, vbox

STILL_BARS = ("Restart your PC once: some graphics drivers only use the new scaling after a restart. If the bars are still "
              "there, look in your monitor's own menu (the buttons on the screen) for Picture size and pick Full or Wide.")


@dataclass
class Result:
    answer: str             # fills | bars | none (no answer, or stopped) | running (the game is open) | error
    text: str = ""          # for running / error
    mode: object = None     # the size the desktop had during the test
    back: bool = True       # the normal resolution is back


def draw_screen(painter, rect, factor, bars=False, ink=None):
    """A small monitor with a player on it. bars=False: the picture fills the screen and the player is `factor` times
    wider. bars=True: the same picture squeezed between two black bars, the player as slim as ever."""
    p = palette()
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing, False)
    stand = QRectF(rect.center().x() - rect.width() * 0.13, rect.bottom() - 3, rect.width() * 0.26, 3)
    neck = QRectF(rect.center().x() - rect.width() * 0.035, rect.bottom() - 10, rect.width() * 0.07, 8)
    screen = QRectF(rect.left(), rect.top(), rect.width(), rect.height() - 10)
    frame = QColor(p["border_strong"])
    painter.fillRect(stand, frame)
    painter.fillRect(neck, frame)
    painter.fillRect(screen, QColor("#000000"))
    inside = screen.adjusted(3, 3, -3, -3)
    if bars:
        w = inside.width() / max(1.05, factor)
        inside = QRectF(inside.center().x() - w / 2, inside.top(), w, inside.height())
    photo = picture()
    if photo.isNull():
        _draw_plain(painter, inside, 1.0 if bars else factor, ink)
    else:
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.drawPixmap(inside, photo, source_rect(photo, inside.width(), inside.height(), 1.0 if bars else factor, 0.6))
    painter.setPen(QPen(frame, 2))
    painter.setBrush(Qt.NoBrush)
    painter.drawRect(screen.adjusted(1, 1, -1, -1))
    painter.restore()


def _draw_plain(painter, inside, wide, ink):
    """Without the game picture (offline): a simple scene of our own."""
    p = palette()
    painter.setClipRect(inside)
    painter.fillRect(inside, QColor("#2b4257"))
    ground = QRectF(inside.left(), inside.bottom() - inside.height() * 0.2, inside.width(), inside.height() * 0.2)
    painter.fillRect(ground, QColor("#1c2d3d"))
    fig = inside.height() * 0.62
    # two crates left and right of the player, stretched with everything else
    box = inside.height() * 0.24
    for side in (-1, 1):
        x = inside.center().x() + side * inside.width() * 0.33 - box * wide / 2
        painter.fillRect(QRectF(x, ground.top() - box * 0.72, box * wide, box), QColor("#48647c"))
    draw_figure(painter, inside.center().x(), inside.bottom() - fig - inside.height() * 0.09, fig, wide,
                QColor(ink or p["accent"]))
    painter.setClipping(False)


class ScreenPicture(QWidget):
    """The drawing alone (welcome tour)."""

    def __init__(self, factor=1.0, bars=False, size=(356, 210), parent=None):
        super().__init__(parent)
        self.factor, self.bars = factor, bars
        self.setFixedSize(*size)

    def set_factor(self, factor):
        self.factor = factor
        self.update()

    def fit(self, width, height, shape):
        """As big as fits in width × height, in the shape of the player's own screen (width ÷ height)."""
        w = min(width, (height - 10) * shape)
        self.setFixedSize(round(w), round(w / shape) + 10)

    def paintEvent(self, _event):
        draw_screen(QPainter(self), QRectF(0, 0, self.width(), self.height()), self.factor, self.bars)


def shape_of(native):
    """Width ÷ height of the player's screen for the drawings: 16:9 when unknown, never a sliver."""
    return min(max(native.width / native.height, 1.25), 2.4) if native and native.height else 16 / 9


class AnswerTile(QAbstractButton):
    """One answer: a picture of the screen, a title and a line under it."""

    def __init__(self, title, text, factor, bars, on_click, parent=None, shape=16 / 9):
        super().__init__(parent)
        self.shape = shape
        self.title, self.line, self.factor, self.bars = title, text, factor, bars
        self.setText(title)
        self.setAccessibleName(f"{title}. {text}")
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMinimumSize(252, 226)
        self.clicked.connect(on_click)

    def sizeHint(self):
        return QSize(290, 226)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.click()
            return
        super().keyPressEvent(event)

    def paintEvent(self, _event):
        p = palette()
        painter = QPainter(self)
        hover = self.underMouse() or bool(self.property("kbfocus") and self.hasFocus())
        painter.setPen(QColor(p["text"] if hover else p["border_strong"]))
        painter.setBrush(QColor(p["surface3"] if hover else p["surface2"]))
        painter.drawRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1))
        w = min(self.width() - 36, 232, 131 * self.shape)
        draw_screen(painter, QRectF((self.width() - w) / 2, 18, w, w / self.shape + 10), self.factor, self.bars)
        painter.setPen(QColor(p["text"]))
        painter.setFont(display_font("H2"))
        painter.drawText(QRectF(8, self.height() - 58, self.width() - 16, 22), Qt.AlignCenter, self.title.upper())
        painter.setPen(QColor(p["muted"]))
        painter.setFont(self.font())
        painter.drawText(QRectF(8, self.height() - 34, self.width() - 16, 20), Qt.AlignCenter, self.line)
        paint_focus(self, painter)


class StretchTestDialog(QDialog):
    """Which picture looks like your screen? `answer` is "fills", "bars" or "none". Nothing is chosen by Enter or Esc
    without looking: Esc and the countdown only switch back."""

    def __init__(self, parent, mode, seconds, factor=1.33, still=None, shape=16 / 9):
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} — Test stretch")
        self.setWindowFlag(Qt.WindowStaysOnTopHint)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setModal(True)
        self.answer, self.remaining, self.still = "none", seconds, still
        self.fills = AnswerTile("Fills the screen", "Edge to edge, everything looks wider", factor, False,
                                lambda: self._pick("fills"), shape=shape)
        self.bars = AnswerTile("Black bars", "Black strips left and right", factor, True, lambda: self._pick("bars"),
                               shape=shape)
        self.countdown = label("", "Muted")
        stop = button("Switch back now", "undo", "Ghost", self.reject)
        stop.setAutoDefault(False)
        self.setLayout(vbox(
            vbox(label("Which one looks like your screen?", "H1"),
                 label(f"Your desktop is {mode.width} × {mode.height} for a moment. Look at the left and right edge of "
                       "your monitor.", "Muted", wrap=True), spacing=4),
            hbox(self.fills, self.bars, spacing=12),
            hbox(self.countdown, None, stop),
            spacing=16, margins=(24, 20, 24, 16)))
        self.setFocus()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(1000)
        self._say()

    def _pick(self, answer):
        self.answer = answer
        self.accept()

    def _tick(self):
        self.remaining -= 1
        # Switched back meanwhile (hotkey, tray, VALORANT started): there is nothing left to look at.
        if self.remaining <= 0 or (self.still is not None and not self.still()):
            self.reject()
            return
        self._say()

    def _say(self):
        self.countdown.setText(f"Switches back by itself in {self.remaining} s")


def run(engine, gid, parent=None):
    """Stretch, ask, switch back. The answer is remembered for this screen and size; after black bars the scaling is
    set again, so the next test (and the next match) can fill the screen."""
    if engine.running.get(gid):
        return Result("running", "Close VALORANT first — during a match TrueStretch switches by itself (or press "
                                 f"{hotkeys.label('toggle')}).")
    try:
        mode = engine.stretch_now(gid, "test").mode
    except StretchError as exc:
        return Result("error", plain_error(exc))
    answer = "none"
    try:
        native = engine.native_mode(gid)
        factor = (native.width / native.height) / (mode.width / mode.height) if native else 1.33
        dialog = StretchTestDialog(parent, mode, engine.settings.app["confirm_seconds"], min(max(factor, 1.1), 1.8),
                                   lambda: engine.is_stretched(gid), shape_of(native))
        dialog.exec()
        answer = dialog.answer
    finally:                                    # even if the window fails: never leave the desktop stretched
        engine.revert_display("test finished")
    if answer == "bars":
        try:
            engine.repair_scaling(gid)
        except Exception:                       # the answer still counts; the next Play sets the scaling again
            log.exception("Setting the scaling again failed")
    engine.remember_test(gid, answer)
    return Result(answer, mode=mode, back=not engine.is_stretched(gid))
