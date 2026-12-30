"""Remove TrueStretch: puts the PC back (the same list as Undo everything), then shows the one key that is left to press."""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QCheckBox, QWidget

from .. import APP_NAME, place, undoall
from ..language import tr
from ..paths import log
from ..system import plain_error, set_startup
from . import icons
from .theme import palette
from .undo_dialog import UndoEverythingDialog


WITH_SETTINGS = "Move my settings, backups and match history to the Recycle Bin too"
NEEDS_SETTINGS = "Your settings and backups stay: without them the rest can't be undone later"


class LastStep(QWidget):
    """What the player sees next, drawn: Explorer with the marked item, and the Delete key."""

    def __init__(self, name, folder, parent=None):
        super().__init__(parent)
        self.name, self.folder = name, folder
        self.setFixedHeight(190)
        self.setMinimumWidth(420)
        self.setAccessibleName(f"A folder window with {name} marked, and the Delete key")

    def paintEvent(self, _event):
        p, c = QPainter(self), palette()
        p.setRenderHint(QPainter.Antialiasing)
        key_w, gap = 132, 54
        win = QRectF(1, 8, min(470, self.width() - key_w - gap - 2), 172)
        p.setPen(QPen(QColor(c["border_strong"]), 1))
        p.setBrush(QColor(c["surface2"]))
        p.drawRect(win)
        p.setBrush(QColor(c["surface3"]))
        p.drawRect(QRectF(win.x(), win.y(), win.width(), 30))
        small, bold = QFont(self.font()), QFont(self.font())
        small.setPixelSize(12)
        bold.setPixelSize(15)
        bold.setWeight(QFont.DemiBold)
        p.setFont(small)
        p.setPen(QColor(c["muted"]))
        p.drawText(QRectF(win.x() + 12, win.y(), win.width() - 80, 30), Qt.AlignVCenter, "Explorer")
        p.setBrush(Qt.NoBrush)
        x, y = win.right() - 76, win.y() + 15                               # minimize, maximize, close
        p.drawLine(int(x), int(y), int(x + 9), int(y))
        p.drawRect(QRectF(x + 27, y - 4.5, 9, 9))
        p.drawLine(int(x + 54), int(y - 4), int(x + 62), int(y + 4))
        p.drawLine(int(x + 54), int(y + 4), int(x + 62), int(y - 4))
        row = QRectF(win.x() + 12, win.y() + 72, win.width() - 24, 40)      # the marked item, between two faint ones
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(c["surface3"]))
        for y in (46, 126):
            p.drawRect(QRectF(row.x() + 10, win.y() + y, 16, 14))
            p.drawRect(QRectF(row.x() + 40, win.y() + y + 3, 130 if y < 100 else 90, 8))
        mark = QColor(c["info"])
        mark.setAlpha(60)
        p.setBrush(mark)
        p.setPen(QPen(QColor(c["info"]), 1))
        p.drawRect(row)
        p.drawPixmap(int(row.x() + 10), int(row.y() + 10), icons.pixmap("folder" if self.folder else "stretch", c["text"], 20))
        p.setFont(bold)
        p.setPen(QColor(c["text"]))
        p.drawText(row.adjusted(40, 0, -8, 0), Qt.AlignVCenter, self.name)
        x = win.right() + gap / 2                                           # the way from the window to the key
        p.setPen(QPen(QColor(c["muted"]), 2))
        p.drawLine(int(x - 10), int(row.center().y()), int(x + 10), int(row.center().y()))
        p.drawLine(int(x + 4), int(row.center().y() - 6), int(x + 10), int(row.center().y()))
        p.drawLine(int(x + 4), int(row.center().y() + 6), int(x + 10), int(row.center().y()))
        key = QRectF(win.right() + gap, row.center().y() - 32, key_w, 58)
        p.setPen(QPen(QColor(c["border_strong"]), 1))
        p.setBrush(QColor(c["surface3"]))
        p.drawRect(key.translated(0, 6))
        p.setBrush(QColor(c["text"]))
        p.drawRect(key)
        p.setPen(QColor(c["bg"]))
        bold.setPixelSize(18)
        p.setFont(bold)
        p.drawText(key, Qt.AlignCenter, tr("Delete", "key"))
        p.end()


class RemoveDialog(UndoEverythingDialog):
    TITLE = f"Remove {APP_NAME}"

    def __init__(self, engine, window, opt):
        super().__init__(engine, window, opt)
        self.removal = None                 # place.Removal after the last click; None: TrueStretch stays
        self.finished_undo = False
        self.title.setText(f"Remove {APP_NAME}")
        self.box = QCheckBox(tr(WITH_SETTINGS))
        self.box.setChecked(True)
        self.note.setText(undoall.STAYS_IN_DRIVER)
        self.layout().insertWidget(self.layout().indexOf(self.note), self.box)
        self.btn_close.setText("Cancel")
        self.btn_go.setText(f"Remove {APP_NAME}")
        self.btn_go.setIcon(icons.icon("trash", palette()["accent_text"], 16))
        self.btn_go.show()
        if "startup" in self.rows:          # a program that is gone can't start with Windows
            self.rows["startup"][0].setEnabled(False)
        blocked = undoall.why_not(engine)
        self.intro.setText(blocked or ("First everything goes back to how it was. Untick what you want to keep." if self.steps
                                       else "Nothing on this PC has to be put back."))
        self.scroll.setVisible(bool(self.steps))
        self.resize(680, min(620, 262 + 62 * len(self.steps)))
        self._count()

    def _count(self):
        if self.results or self.working or not hasattr(self, "box"):
            return
        everything = len(self.chosen()) == len(self.steps)
        if everything != self.box.isEnabled():
            self.box.setEnabled(everything)
            self.box.setChecked(everything)
            self.box.setText(WITH_SETTINGS if everything else NEEDS_SETTINGS)
        self.btn_go.setEnabled(not undoall.why_not(self.engine))

    def _go(self):
        if self.finished_undo:
            self._leave()
        elif self.chosen():
            super()._go()
        elif undoall.why_not(self.engine) is None and not self.window.is_busy():
            self._ready()                   # nothing to put back

    def _done(self, more, error):
        super()._done(more, error)
        if error is None and self.results and all(r.ok for r in self.results):
            self._ready()
            return
        # Something couldn't be put back: TrueStretch stays, it holds the only copy of the old values.
        self.title.setText("Not everything could be put back")
        self.intro.setText(f"{APP_NAME} stays on your PC, because it keeps your old values. Open Remove again to try once more.")
        self.box.hide()
        self.btn_close.setText("Close")

    def _ready(self):
        self.finished_undo = True
        plan = place.plan(keep_settings=not self.box.isChecked())
        self.scroll.hide()
        self.box.hide()
        two = not plan.one_folder
        name = APP_NAME if plan.one_folder else plan.program.name
        self.title.setText("One key left" if self.results else "One key to press")
        self.intro.setText(("Your PC is back to how it was. " if self.results else "")
                           + ("Two windows open next, with one thing marked in each. Press Delete in both." if two else
                              f"A window opens with the {APP_NAME} folder marked. Press Delete."))
        self.last = LastStep(name, plan.one_folder)
        self.layout().insertWidget(self.layout().indexOf(self.note), self.last)
        self.note.setText("Windows doesn't let a running program delete itself, so the last key is yours."
                          + ("" if plan.data is None else " Your settings, backups and match history go to the Recycle Bin."))
        self.layout().insertStretch(self.layout().indexOf(self.note) + 1, 1)
        self.btn_close.setText("Keep TrueStretch")
        self.btn_go.setText("Close and show me")
        self.btn_go.setIcon(icons.icon("folder", palette()["accent_text"], 16))
        self.btn_go.setEnabled(True)
        self.btn_go.show()
        self.btn_go.setFocus()
        self.adjustSize()
        self.resize(680, self.height())

    def _leave(self):
        """The last click: nothing in Windows points to TrueStretch any more; the rest happens after it has closed."""
        try:
            place.remove()
            set_startup(False)
        except OSError as exc:
            log.warning("Removing the Windows entries failed: %s", exc)
            self.intro.setText(f"Windows didn't let go of the Start menu entry: {plain_error(exc)}")
            return
        self.removal = place.plan(keep_settings=not self.box.isChecked())
        self.accept()


