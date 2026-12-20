"""Mouse check (VALORANT › Game setup › Aim): the player moves the mouse for two seconds and sees how often it
reports to the PC, with what that means for VALORANT's Raw Input Buffer setting (truestretch/mouse.py)."""

import time
from ctypes import wintypes
from datetime import date

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QDialog, QWidget

from .. import APP_NAME, mouse
from .theme import display_font, palette
from .widgets import CheckRow, button, clear_layout, hbox, label, vbox

LEVELS = {"ok": True, "warning": None, "info": None}


class Pad(QWidget):
    """Where the player moves the mouse: a dashed circle to follow and the live number in the middle."""

    def __init__(self):
        super().__init__()
        self.setObjectName("Transparent")
        self.setMinimumHeight(200)
        self.text, self.sub = "", ""
        self.setAccessibleName("Mouse check area")

    def set(self, text, sub):
        self.text, self.sub = text, sub
        self.setAccessibleDescription(f"{text} {sub}".strip())
        self.update()

    def paintEvent(self, _event):
        p = palette()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor(p["surface2"]))
        painter.setPen(QColor(p["border"]))
        painter.drawRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1))
        r = min(self.width(), self.height()) / 2 - 18
        pen = QPen(QColor(p["border_strong"]), 1.5, Qt.DashLine)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(QRectF(self.width() / 2 - r, self.height() / 2 - r, 2 * r, 2 * r))
        f = display_font("H1")
        f.setPointSizeF(30)
        painter.setFont(f)
        painter.setPen(QColor(p["text"]))
        painter.drawText(QRectF(0, self.height() / 2 - 34, self.width(), 44), Qt.AlignCenter, self.text)
        f = self.font()
        f.setPointSizeF(9.5)
        painter.setFont(f)
        wide = painter.fontMetrics().horizontalAdvance(self.sub) + 16       # the circle stops where the caption is
        if self.sub:
            painter.fillRect(QRectF((self.width() - wide) / 2, self.height() / 2 + 12, wide, 22), QColor(p["surface2"]))
        painter.setPen(QColor(p["muted"]))
        painter.drawText(QRectF(0, self.height() / 2 + 12, self.width(), 22), Qt.AlignCenter, self.sub)


class MouseCheckDialog(QDialog):
    def __init__(self, window, engine=None, gid="valorant", buffer_states=()):
        super().__init__(window)
        self.window, self.engine, self.gid = window, engine, gid
        self.buffer_states = list(buffer_states)
        self.setWindowTitle(f"{APP_NAME} — Mouse check")
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.resize(520, 470)
        self.sampler = mouse.Sampler()
        self.result = mouse.Result()
        self.saved = False
        self.listening = False
        self._t0 = time.perf_counter()

        intro = label("Move your mouse in quick circles over the box for two seconds.", "Muted", wrap=True)
        intro.setToolTip("TrueStretch counts how many times a second your mouse reports a movement (its polling "
                         "rate). It only listens while this window is open and changes nothing.")
        self.pad = Pad()
        self.advice = vbox(spacing=10)
        self.btn_again = button("Check again", "refresh", "Ghost", self.restart)
        self.btn_done = button("Done", None, None, self.accept)
        self.setLayout(vbox(label("Mouse check", "H1"), intro, self.pad, self.advice, None,
                            hbox(self.btn_again, None, self.btn_done, spacing=8),
                            spacing=12, margins=(24, 20, 24, 18)))
        self.timer = QTimer(self)
        self.timer.setInterval(150)
        self.timer.timeout.connect(self.update_result)
        self._show_waiting()

    # ---- listening --------------------------------------------------------------------------------------------

    def showEvent(self, event):
        super().showEvent(event)
        if not self.listening:
            self.listening = mouse.register(int(self.winId()))
            if not self.listening and not self.sampler.times:
                self.pad.set("–", "Windows didn't let TrueStretch listen to the mouse. Close and try again.")
            self.timer.start()

    def done(self, code):
        self.stop()
        super().done(code)

    def stop(self):
        self.timer.stop()
        if self.listening:
            mouse.unregister()
            self.listening = False

    def nativeEvent(self, event_type, message):
        if self.listening and event_type == b"windows_generic_MSG":
            try:
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == mouse.WM_INPUT:
                    report = mouse.read_input(msg.lParam)
                    if report:
                        self.feed(time.perf_counter() - self._t0, *report)
            except (ValueError, OSError):
                pass
        return False, 0

    def feed(self, t, device, dx, dy):
        self.sampler.add(t, device, dx, dy)

    def restart(self):
        self.sampler.reset()
        self.result = mouse.Result()
        self._t0 = time.perf_counter()
        self._show_waiting()

    # ---- showing ----------------------------------------------------------------------------------------------

    def _show_waiting(self):
        self.pad.set("Move your mouse", "in quick circles inside the box")
        self._advice = None
        clear_layout(self.advice)

    def update_result(self):
        result = self.sampler.result()
        if not result.hz:
            return
        self.result = result
        if not result.ready:
            self.pad.set(f"{result.hz} Hz", "keep moving…")
            return
        self.pad.set(f"{result.shown} Hz", "your mouse's polling rate (reports a second)")
        found = mouse.advice(result, self.buffer_states)
        if found != self._advice:
            self._advice = found
            clear_layout(self.advice)
            for a in found:
                row = CheckRow()
                row.set(a.title, LEVELS[a.level], a.text, auto=a.level == "info")
                self.advice.addWidget(row)
        self._save(result)

    def _save(self, result):
        if self.engine is None:
            return
        gs = self.engine.gs(self.gid)
        if gs.get("mouse_hz") != result.shown or not self.saved:
            gs["mouse_hz"] = result.shown
            gs["mouse_checked"] = date.today().isoformat()
            self.saved = True
            self.engine.save()

    def set_demo(self, hz, devices=1):
        """Example reports for screenshots and tests: two seconds of steady movement at `hz`."""
        self.restart()
        for dev in range(devices):
            n = int(2 * hz) if dev == 0 else 40
            for i in range(n):
                self.feed(i / (hz if dev == 0 else 20), dev + 1, 3, 1)
        self.update_result()
