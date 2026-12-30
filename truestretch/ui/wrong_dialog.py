"""Something is wrong: eight pictures instead of a list to read. The player clicks the one that looks like their screen;
repair.py looks why and puts right what it can, and the picture on the answer changes when it did."""

import threading

from PySide6.QtCore import QEasingCurve, QObject, QPointF, QRectF, QSize, Qt, QTimer, QUrl, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QGuiApplication, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractButton, QDialog, QLabel, QLineEdit, QScrollArea, QSizePolicy, QStackedWidget, QWidget)

from .. import APP_NAME, aim, doctor, hotkeys, repair, sound
from ..engine import StretchError
from ..guides import open_display_settings
from ..paths import log
from ..riotsettings import riot_settings_path
from ..system import plain_error
from . import icons
from .responsive import ResponsiveGrid
from .stretch_test import _draw_plain, shape_of
from .stretch_view import picture, source_rect
from .theme import display_font, palette
from .widgets import button, clear_layout, hbox, label, paint_focus, show_added, vbox

# (key, title, line under it)
PROBLEMS = [
    ("bars", "Black bars at the sides", "Left and right"),
    ("letterbox", "Bars above and below", "Only in a match"),
    ("slim", "Not stretched", "Players look as slim as ever"),
    ("blurry", "Blurry", "Edges aren't sharp"),
    ("stuck", "Desktop stretched", "Windows itself looks wide"),
    ("keys", "Hotkeys do nothing", "Find keys that are free"),
    ("sound", "Steps sound wrong", "Can't tell where they come from"),
    ("code", "An error code", "VAN or VAL and a number"),
]
TITLES = {key: title for key, title, _ in PROBLEMS}
WIDE = 1.33                                     # how wide players are in the repaired pictures
REFIT_MS = 1200                                 # VALORANT needs a moment at the normal size before it takes the new one


# ---- the pictures ---------------------------------------------------------------------------------------------------

def draw_problem(painter, rect, key, done=0.0):
    """One problem inside `rect`; done 0 → 1 turns it into the repaired state."""
    painter.save()
    {"keys": _draw_keys, "sound": _draw_sound}.get(key, _draw_monitor)(painter, rect, key, done)
    painter.restore()


def _mix(a, b, t):
    return a + (b - a) * t


def _draw_monitor(painter, rect, key, done):
    p, frame = palette(), QColor(palette()["border_strong"])
    painter.fillRect(QRectF(rect.center().x() - rect.width() * 0.13, rect.bottom() - 3, rect.width() * 0.26, 3), frame)
    painter.fillRect(QRectF(rect.center().x() - rect.width() * 0.035, rect.bottom() - 10, rect.width() * 0.07, 8), frame)
    screen = QRectF(rect.left(), rect.top(), rect.width(), rect.height() - 10)
    painter.fillRect(screen, QColor("#000000"))
    inside = screen.adjusted(3, 3, -3, -3)
    painter.save()
    painter.setClipRect(inside)
    if key == "stuck":
        _draw_desktop(painter, inside, _mix(1.55, 1.0, done))
    elif key == "code":
        _draw_code(painter, inside)
    else:
        part, factor = QRectF(inside), WIDE
        if key == "bars":                       # the slim picture between two bars → the whole screen
            part.setWidth(inside.width() * _mix(1 / WIDE, 1.0, done))
            factor = _mix(1.0, WIDE, done)
        elif key == "letterbox":
            part.setHeight(inside.height() * _mix(1 / WIDE, 1.0, done))
        elif key == "slim":
            factor = _mix(1.0, WIDE, done)
        part.moveCenter(inside.center())
        _draw_game(painter, part, factor, _mix(6.0, 1.0, done) if key == "blurry" else 1.0)
        if key == "slim" and done < 0.5:
            _tag(painter, inside, "Normal")
    painter.restore()
    painter.setPen(QPen(frame, 2))
    painter.setBrush(Qt.NoBrush)
    painter.drawRect(screen.adjusted(1, 1, -1, -1))
    if key == "bars" and done < 0.5:            # what to look at, in the one warning colour
        _brackets(painter, inside, p["accent"], sides=True)
    elif key == "letterbox" and done < 0.5:
        _brackets(painter, inside, p["accent"], sides=False)


def _draw_game(painter, part, factor, blur):
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    if blur > 1.05:                             # drawn small and enlarged again: what a wrong size does to the game
        small = QPixmap(max(8, round(part.width() / blur)), max(6, round(part.height() / blur)))
        small.fill(QColor("#000000"))
        inner = QPainter(small)
        inner.setRenderHint(QPainter.SmoothPixmapTransform)
        _draw_game(inner, QRectF(small.rect()), factor, 1.0)
        inner.end()
        painter.drawPixmap(part, small, QRectF(small.rect()))
        return
    photo = picture()
    if photo.isNull():
        _draw_plain(painter, part, factor, None)
    else:
        painter.drawPixmap(part, photo, source_rect(photo, part.width(), part.height(), factor, 0.6))


def _brackets(painter, inside, color, sides):
    """Two arrows into the black strips."""
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(color))
    strip = (inside.width() if sides else inside.height()) * (1 - 1 / WIDE) / 2
    size = min(strip * 0.34, inside.height() * 0.1)
    for sign in (-1, 1):
        c = inside.center()
        if sides:
            x = c.x() + sign * (inside.width() - strip) / 2
            tip, a, b = (x, c.y()), (x + sign * size * 1.5, c.y() - size), (x + sign * size * 1.5, c.y() + size)
        else:
            y = c.y() + sign * (inside.height() - strip) / 2
            tip, a, b = (c.x(), y), (c.x() - size, y + sign * size * 1.5), (c.x() + size, y + sign * size * 1.5)
        path = QPainterPath(QPointF(*tip))
        path.lineTo(*a)
        path.lineTo(*b)
        path.closeSubpath()
        painter.drawPath(path)


def _tag(painter, inside, text):
    font = display_font("H2")
    font.setPixelSize(max(11, round(inside.height() * 0.13)))
    painter.setFont(font)
    text = text.upper()
    w, h = painter.fontMetrics().horizontalAdvance(text) + 14, painter.fontMetrics().height() + 2
    box = QRectF(inside.left() + 6, inside.top() + 6, w, h)
    painter.fillRect(box, QColor("#0f1923"))
    painter.setPen(QColor("#ece8e1"))
    painter.drawText(box, Qt.AlignCenter, text)


def _draw_desktop(painter, inside, wide):
    """A Windows desktop of our own: round things show a stretch best."""
    painter.setRenderHint(QPainter.Antialiasing)
    painter.fillRect(inside, QColor("#23496b"))
    unit, center = inside.height() / 10, inside.center()
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor("#3c7fb0"))
    painter.drawEllipse(QPointF(center.x(), center.y() - unit * 0.6), unit * 3 * wide, unit * 3)
    painter.setBrush(QColor("#6fb3dd"))
    painter.drawEllipse(QPointF(center.x(), center.y() - unit * 0.6), unit * 1.7 * wide, unit * 1.7)
    for i, color in enumerate(("#f3c552", "#ece8e1", "#3ee0b9")):
        painter.fillRect(QRectF(inside.left() + unit * 0.6, inside.top() + unit * (0.7 + i * 2.3), unit * 1.3 * wide, unit * 1.3),
                         QColor(color))
    bar = QRectF(inside.left(), inside.bottom() - unit * 1.3, inside.width(), unit * 1.3)
    painter.fillRect(bar, QColor("#101c28"))
    step = unit * 1.25 * wide
    for i in range(5):
        painter.fillRect(QRectF(center.x() + (i - 2.5) * step, bar.top() + unit * 0.3, unit * 0.75 * wide, unit * 0.75),
                         QColor("#7cc4ff" if i == 0 else "#97a3ad"))


def _draw_code(painter, inside):
    painter.fillRect(inside, QColor("#0a1219"))
    box = QRectF(0, 0, inside.width() * 0.62, inside.height() * 0.56)
    box.moveCenter(inside.center())
    painter.fillRect(box, QColor("#ece8e1"))
    painter.fillRect(QRectF(box.left(), box.top(), box.width(), box.height() * 0.09), QColor("#ff4655"))
    font = display_font("H1")
    font.setPixelSize(max(12, round(box.height() * 0.36)))
    painter.setFont(font)
    painter.setPen(QColor("#0f1923"))
    painter.drawText(box.adjusted(0, box.height() * 0.09, 0, 0), Qt.AlignCenter, "VAN 9003")


def _key(painter, box, text, back, ink, edge):
    painter.setPen(QPen(QColor(edge), 1.4))
    painter.setBrush(QColor(back))
    painter.drawRoundedRect(box, 3, 3)
    font = QFont(display_font("H2"))
    font.setPixelSize(max(10, round(box.height() * 0.42)))
    painter.setFont(font)
    painter.setPen(QColor(ink))
    painter.drawText(box, Qt.AlignCenter, text)


def _draw_keys(painter, rect, _key_name, done):
    p = palette()
    painter.setRenderHint(QPainter.Antialiasing)
    h = min(rect.height() * 0.36, rect.width() * 0.2)
    gap, widths = h * 0.28, (h * 1.5, h * 1.5, h)
    x = rect.center().x() - (sum(widths) + gap * 2) / 2
    y = rect.center().y() - h * 0.72
    good = done > 0.5
    for text, w in zip(("Ctrl", "Alt", "S"), widths):
        last = text == "S"
        _key(painter, QRectF(x, y, w, h), text, p["success"] if good and last else p["surface3"],
             p["bg"] if good and last else p["text"], p["accent"] if last and not good else p["border_strong"])
        x += w + gap
    painter.setPen(QPen(QColor(p["success"] if good else p["accent"]), 2.4))
    cx, cy, r = rect.center().x(), y + h * 1.85, h * 0.27
    if good:
        painter.drawPolyline([QPointF(cx - r, cy), QPointF(cx - r * 0.2, cy + r * 0.8), QPointF(cx + r * 1.2, cy - r * 0.9)])
    else:
        painter.drawLine(QPointF(cx - r, cy - r), QPointF(cx + r, cy + r))
        painter.drawLine(QPointF(cx - r, cy + r), QPointF(cx + r, cy - r))


def _draw_sound(painter, rect, _key_name, done):
    """A head from above with headphones. One clear source once it's repaired, two mixed ones before."""
    p = palette()
    painter.setRenderHint(QPainter.Antialiasing)
    c, r = QPointF(rect.center().x(), rect.center().y() + rect.height() * 0.06), rect.height() * 0.17
    painter.setPen(QPen(QColor(p["muted"]), 2.2))
    painter.setBrush(QColor(p["surface3"]))
    painter.drawEllipse(c, r, r * 1.12)
    nose = QPainterPath(QPointF(c.x() - r * 0.25, c.y() - r * 1.08))
    nose.lineTo(c.x(), c.y() - r * 1.42)
    nose.lineTo(c.x() + r * 0.25, c.y() - r * 1.08)
    painter.drawPath(nose)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(p["text"]))
    for side in (-1, 1):
        painter.drawRoundedRect(QRectF(c.x() + side * r * 1.12 - r * 0.2, c.y() - r * 0.5, r * 0.4, r), 3, 3)
    painter.setBrush(Qt.NoBrush)
    sources = [(1, p["success"] if done > 0.5 else p["accent"])] + ([] if done > 0.5 else [(-1, p["warning"])])
    for side, color in sources:
        for i in range(3):
            pen = QPen(QColor(color), 2.6)
            pen.setCapStyle(Qt.RoundCap)
            painter.setPen(pen)
            radius = r * (2.0 + i * 0.62)
            box = QRectF(c.x() - radius, c.y() - radius, radius * 2, radius * 2)
            painter.drawArc(box, round((35 if side > 0 else 145) * 16) - 18 * 16, 36 * 16)


class Picture(QWidget):
    """The big picture on an answer. `repair()` plays the change once."""

    def __init__(self, key, shape=16 / 9, width=340, parent=None):
        super().__init__(parent)
        self.key, self.done = key, 0.0
        self.setFixedSize(width, round(width / min(shape, 2.0)) + 10)
        self.setAccessibleName(TITLES[key])
        self.move_ = QVariantAnimation(self)
        self.move_.setDuration(900)
        self.move_.setEasingCurve(QEasingCurve.InOutCubic)
        self.move_.valueChanged.connect(self._set)

    def _set(self, value):
        self.done = float(value)
        self.update()

    def repair(self, wait=350):
        if self.done >= 1 or self.move_.state() == QVariantAnimation.Running:
            return
        self.move_.setStartValue(0.0)
        self.move_.setEndValue(1.0)
        QTimer.singleShot(wait, self.move_.start)

    def paintEvent(self, _event):
        draw_problem(QPainter(self), QRectF(self.rect()), self.key, self.done)


class ProblemTile(QAbstractButton):
    TALL, LOW = 198, 164                        # low: both rows stay in view on a small laptop screen

    def __init__(self, key, title, line, shape, on_click, parent=None):
        super().__init__(parent)
        self.key, self.title, self.line, self.shape = key, title, line, min(shape, 2.0)
        self.setText(title)
        self.setAccessibleName(f"{title}. {line}")
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(self.TALL)
        self.clicked.connect(lambda: on_click(key))

    def sizeHint(self):
        return QSize(216, self.height())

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
        h = self.height() - 80
        w = min(self.width() - 28, (h - 10) * self.shape)
        draw_problem(painter, QRectF((self.width() - w) / 2, 14, w, w / self.shape + 10), self.key)
        painter.setPen(QColor(p["text"]))
        painter.setFont(display_font("H2"))
        painter.drawText(QRectF(4, h + 24, self.width() - 8, 22), Qt.AlignCenter, self.title.upper())
        painter.setPen(QColor(p["muted"]))
        painter.setFont(self.font())
        painter.drawText(QRectF(4, h + 47, self.width() - 8, 20), Qt.AlignCenter, self.line)
        paint_focus(self, painter)


class KeyLamp(QWidget):
    """One hotkey that lights up when it really arrives."""

    def __init__(self, keys, does, parent=None):
        super().__init__(parent)
        self.keys, self.does, self.lit = keys, does, False
        self.setFixedHeight(62)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def light(self):
        self.lit = True
        self.setAccessibleName(f"{self.keys}: works")
        self.update()

    def paintEvent(self, _event):
        p = palette()
        painter = QPainter(self)
        painter.setPen(QPen(QColor(p["success"] if self.lit else p["border_strong"]), 1.4))
        painter.setBrush(QColor(p["surface2"]))
        painter.drawRect(QRectF(0.7, 0.7, self.width() - 1.4, self.height() - 1.4))
        painter.setFont(display_font("H2"))
        painter.setPen(QColor(p["success"] if self.lit else p["text"]))
        painter.drawText(QRectF(4, 9, self.width() - 8, 22), Qt.AlignCenter, self.keys)
        painter.setFont(self.font())
        painter.setPen(QColor(p["success"] if self.lit else p["muted"]))
        painter.drawText(QRectF(4, 33, self.width() - 8, 20), Qt.AlignCenter, "Works" if self.lit else self.does)


class _Heard(QObject):
    done = Signal(object)


# ---- the window -----------------------------------------------------------------------------------------------------

class WrongDialog(QDialog):
    SOUND_AGAIN_MS = 2000

    def __init__(self, window, gid, problem=None, still=False):
        super().__init__(window)
        self.window_, self.engine, self.gid = window, window.engine, gid
        self.after = None                       # what to do once this window is closed (Test stretch, Play ...)
        self.key, self.answer, self.lamps, self.verdict = None, None, {}, None
        self.setWindowTitle(f"{APP_NAME}: something is wrong")
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setMinimumSize(720, 480)
        screen = (window.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        self.resize(min(980, screen.width() - 40), min(596, screen.height() - 60))
        self.shape = shape_of(self.engine.native_mode(gid))
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_choice())
        self.page = QWidget()
        self.page.setObjectName("Transparent")
        self.page.setLayout(vbox(spacing=0))
        self.scroll = self._scrolling(self.page)
        self.stack.addWidget(self.scroll)
        self.btn_back = button("Other picture", "undo", "Ghost", self.back)
        self.btn_report = button("Still wrong?", "lifebuoy", "Ghost", self._report,
                                 "Saves a support file on your Desktop and opens the form on GitHub to attach it to")
        self.btn_close = button("Close", None, None, self.accept)
        self.btn_action = button("", None, "Primary", self._act)
        for b in (self.btn_back, self.btn_report, self.btn_close, self.btn_action):
            b.setAutoDefault(False)
        self.setLayout(vbox(self.stack, hbox(self.btn_back, self.btn_report, None, self.btn_close, self.btn_action, spacing=10),
                            spacing=14, margins=(24, 20, 24, 18)))
        self.listen = QTimer(self)              # the sound page looks again while the player is in Windows' settings
        self.listen.setInterval(self.SOUND_AGAIN_MS)
        self.listen.timeout.connect(self._hear)
        self._heard = _Heard(self)
        self._heard.done.connect(self._show_sound, Qt.QueuedConnection)
        self._hearing = False
        self.finished.connect(lambda _=0: self._leave())
        self.back()
        if problem:
            self.choose(problem, still)

    @staticmethod
    def _scrolling(widget):
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setWidget(widget)
        return area

    def _build_choice(self):
        body = QWidget()
        body.setObjectName("Transparent")
        self.grid = ResponsiveGrid(min_width=210, max_cols=4, spacing=10)
        self.tiles = {key: self.grid.add(ProblemTile(key, title, line, self.shape, self.choose))
                      for key, title, line in PROBLEMS}
        body.setLayout(vbox(vbox(label("What does it look like?", "H1"),
                                 label("Click the picture. TrueStretch looks why and repairs what it can.", "Muted", wrap=True),
                                 spacing=4),
                            self.grid, label("Black bars only while a map loads are normal.", "Faint", wrap=True), None,
                            spacing=14))
        return self._scrolling(body)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        for tile in self.tiles.values():
            tile.setFixedHeight(ProblemTile.LOW if self.height() < 584 else ProblemTile.TALL)

    # ---- pages

    def _leave(self):
        self.listen.stop()
        self.window_.key_test = None
        self.lamps = {}

    def back(self):
        self._leave()
        self.key = None
        self.stack.setCurrentIndex(0)
        for b in (self.btn_back, self.btn_report, self.btn_action):
            b.hide()

    def choose(self, key, still=False):
        self._leave()
        self.key = key
        log.info("Something is wrong: %s", key)
        self.btn_back.show()
        self.btn_report.show()
        self.scroll.verticalScrollBar().setValue(0)
        if key == "keys":
            self._show_keys()
        elif key == "sound":
            self._show(repair.Answer("Listening…", [repair.Step(repair.NOTE, "Asking Windows and reading VALORANT's settings.")]))
            self._hear()
            self.listen.start()
        elif key == "code":
            self._show_code()
        else:
            try:
                answer = repair.bars(self.engine, self.gid, still) if key == "bars" else getattr(repair, key)(self.engine, self.gid)
            except Exception as exc:            # a driver that throws must not take the help away
                log.exception("Repair %s failed", key)
                answer = repair.Answer("That didn't work", [repair.Step(repair.TODO, plain_error(exc)),
                                                            repair.Step(repair.TODO, "Restart your PC once, then try again.")])
            self._show(answer)
            if answer.refit:
                self._refit()
            self.engine.changed.emit()

    def _fill(self, *items):
        """Picture on the left, `items` on the right."""
        layout = self.page.layout()
        clear_layout(layout)
        busy = self.key in ("keys", "code")     # these have controls of their own: the picture steps back
        wide = min(self.width() * (0.36 if busy else 0.56), (self.height() - 130) * min(self.shape, 2.0))
        self.picture = Picture(self.key, self.shape, round(wide))
        right = vbox(*items, None, spacing=14)
        layout.addLayout(hbox(vbox(self.picture, None), right, spacing=26, margins=(0, 4, 0, 0)))
        layout.itemAt(0).layout().setStretch(1, 1)
        show_added(self.page)
        self.stack.setCurrentIndex(1)

    @staticmethod
    def _step(step):
        p = palette()
        name, color = {repair.FIXED: ("check-circle", p["success"]), repair.FINE: ("check", p["muted"]),
                       repair.TODO: ("alert", p["warning"]), repair.NOTE: ("info", p["info"])}[step.state]
        mark = QLabel()
        mark.setPixmap(icons.pixmap(name, color, 20))
        mark.setFixedWidth(22)
        text = label(step.text, None if step.state in (repair.FIXED, repair.TODO) else "Muted", wrap=True)
        row = hbox(spacing=12)
        row.addWidget(mark, 0, Qt.AlignTop)
        row.addWidget(text, 1)
        return row

    def _show(self, answer):
        self.answer = answer
        self._fill(vbox(label(TITLES[self.key], "Caption"), label(answer.title, "H1", wrap=True), spacing=4),
                   vbox(*[self._step(s) for s in answer.steps], spacing=12))
        if answer.fixed and not answer.waits:
            self.picture.repair(REFIT_MS if answer.refit else 350)
        self._offer(answer.action)

    def _offer(self, action):
        self.btn_action.setText(repair.ACTIONS.get(action, "").upper())
        self.btn_action.setVisible(bool(action))

    # ---- the button

    def _act(self):
        action, e, w, gid = self.answer.action, self.engine, self.window_, self.gid
        if action in ("test", "play", "again", "drivers"):          # these open windows of their own or start the game
            self.after = {"test": lambda: w.test_stretch(gid), "play": lambda: w.play(gid),
                          "again": lambda: None if w.waits_to_play(gid) else w.play_when_closed(gid),
                          "drivers": lambda: w.play(gid, launch=False)}[action]
            self.accept()
            return
        try:
            if action == "normal":
                w.stretch_action("toggle", gid)
                self._show(repair.Answer("It's back to normal", [repair.Step(
                    repair.FIXED, f"Normal for this match. {hotkeys.label('toggle')} stretches it again.")]))
            elif action == "native":
                self._show(repair.use_native(e, gid))
            elif action == "lighter":
                e.step_stretch(gid, -1)
                gs = e.gs(gid)
                self._show(repair.Answer("A little sharper", [repair.Step(
                    repair.FIXED, f"Your stretch is {gs['width']} × {gs['height']} now. Change it any time on the Stretch tab.")]))
            elif action == "display":
                open_display_settings()
            elif action == "sound":
                sound.open_settings()
        except (StretchError, OSError) as exc:
            self._show(repair.Answer("That didn't work", [repair.Step(repair.TODO, plain_error(exc))]))

    def _refit(self):
        """Normal for a moment, then stretched again: what players did by pressing the hotkey twice."""
        e, gid = self.engine, self.gid
        try:
            if e.is_stretched(gid):
                e.toggle_stretch(gid)
        except StretchError as exc:
            log.warning("Refit: %s", exc)

        def again():
            if not e.running.get(gid) or e.match_state(gid) != "in match" or e.is_stretched(gid):
                return
            try:
                e.paused = False
                e.stretch_now(gid, "repair")
            except StretchError as exc:
                e.notify("error", plain_error(exc))
        QTimer.singleShot(REFIT_MS, e, again)   # also when this window is closed meanwhile

    def _report(self):
        self.window_.report_problem()

    # ---- hotkeys

    def _show_keys(self):
        state = self.window_.look_at_keys()
        steps, before = [], state.active
        if state.missing and state.choice != "auto" and not all((state.free or {}).get(k) for k in hotkeys.AUTO_ORDER):
            self.window_.change_hotkeys("auto")
            state = self.window_.look_at_keys()
            steps.append(repair.Step(repair.FIXED, f"Another program holds {hotkeys.set_name(before)}. Yours are "
                                                   f"{hotkeys.set_name(state.active)} now."))
        elif state.missing:
            steps.append(repair.Step(repair.TODO, "Another program holds these keys, often a recording or overlay program. Pick "
                                                  "keys that are free, or close that program."))
        elif state.fell_back:
            steps.append(repair.Step(repair.NOTE, f"Another program holds {' and '.join(hotkeys.set_name(k) for k in state.taken)}, "
                                                  f"so TrueStretch uses {hotkeys.set_name(state.active)}."))
        self.answer = repair.Answer("Press them now" if state.ok else "Your keys are taken", steps)
        self.lamps = {action: KeyLamp(state.label(action), does) for action, does in
                      (("toggle", "Stretched / normal"), ("more", "Wider"), ("less", "Less wide"))}
        sets = vbox(spacing=8)
        for key, name, _mods in hotkeys.SETS:
            held = (state.free or {}).get(key, ())
            mine = key == state.active
            word, color = ("Yours", "success") if mine and not held else ("Taken", "warning") if held else ("Free", "text")
            row = hbox(label(f"{name}  +  S  ↑  ↓", "H3"), None, spacing=12)
            text = label(word, "Muted")
            text.setStyleSheet(f"color:{palette()[color]};")
            row.addWidget(text)
            if not held and not mine:
                use = button("Use these", None, None, lambda k=key: self._use_keys(k))
                use.setAutoDefault(False)
                row.addWidget(use)
            sets.addLayout(row)
        self._fill(vbox(label(TITLES["keys"], "Caption"), label(self.answer.title, "H1", wrap=True), spacing=4),
                   hbox(*self.lamps.values(), spacing=8),
                   label("Each one turns green when it arrives here. Your screen stays as it is.", "Muted", wrap=True),
                   vbox(*[self._step(s) for s in steps], spacing=12), sets)
        self.window_.key_test = self._pressed
        self._offer("")

    def _use_keys(self, key):
        self.window_.change_hotkeys(key)
        self.choose("keys")

    def _pressed(self, action):
        lamp = self.lamps.get(action)
        if lamp is not None:
            lamp.light()
            self.picture.repair(0)

    # ---- sound

    def _hear(self):
        if self._hearing:
            return
        self._hearing = True

        def work():
            try:
                found = sound.windows_format()
            except Exception:                   # never let a sound driver end the help
                log.exception("Sound check failed")
                found = None
            try:
                self._heard.done.emit(found)
            except RuntimeError:                # the window is gone meanwhile
                pass
        threading.Thread(target=work, name="sound-check", daemon=True).start()

    def _show_sound(self, windows):
        self._hearing = False
        if self.key != "sound":
            return
        target = self.engine._session_target(self.gid)
        hrtf = aim.read(riot_settings_path(target.path)).hrtf if target else None
        v = sound.verdict(windows, hrtf, self.engine.target_name(self.gid, target) if target else "")
        if v == self.verdict and self.answer is not None and self.answer.title == v.title:
            return                              # nothing new: don't rebuild under the player's eyes
        was = self.verdict.problem if self.verdict else False
        self.verdict = v
        good = v.key in ("game", "none")
        steps = [repair.Step(repair.TODO if v.problem else repair.FINE if good else repair.NOTE, v.detail)]
        if v.fix:
            steps.append(repair.Step(repair.TODO if v.problem else repair.NOTE, v.fix))
        self._show(repair.Answer(v.title, steps, "sound" if windows or v.key == "unknown" else ""))
        if good:
            self.picture.repair(350 if was else 0)

    # ---- error code

    def _show_code(self):
        self.answer = repair.Answer("Type the code")
        field = QLineEdit()
        field.setPlaceholderText("For example VAN 9003 or 29")
        field.setFixedWidth(280)
        meaning, fix = label("", "H3", wrap=True), label("", None, wrap=True)
        guide = button("Riot's guide", "external", "Link", lambda: QDesktopServices.openUrl(QUrl(guide.url)))
        guide.url = ""
        guide.hide()

        def typed(text):
            found = doctor.explain(text) if text.strip() else None
            meaning.setText(f"{found.code}: {found.meaning}" if found else "")
            fix.setText(found.fix if found else "")
            guide.url = found.url if found else ""
            guide.setVisible(bool(found))
        field.textChanged.connect(typed)
        self.code_field, self.code_meaning, self.code_fix = field, meaning, fix
        self._fill(vbox(label(TITLES["code"], "Caption"), label("Type the code", "H1"), spacing=4), hbox(field, None),
                   vbox(meaning, fix, hbox(guide, None), spacing=8))
        self._offer("")
        field.setFocus()


def open_for(window, gid, problem=None, still=False):
    """Shows the window and then does what its button asked for."""
    dialog = WrongDialog(window, gid, problem, still)
    dialog.exec()
    after = dialog.after
    dialog.deleteLater()
    if after is not None:
        after()
