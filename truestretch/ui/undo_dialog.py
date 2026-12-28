"""Undo everything: the list of what TrueStretch changed on this PC, one button, and the result per line."""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QCheckBox, QDialog, QFrame, QLabel, QScrollArea, QWidget

from .. import APP_NAME, undoall
from . import icons
from .theme import palette
from .widgets import Badge, button, divider, hbox, label, vbox


class UndoEverythingDialog(QDialog):
    TITLE = "Undo everything"

    def __init__(self, engine, window, opt):
        super().__init__(window)
        self.engine, self.window, self.opt = engine, window, opt
        self.setWindowTitle(f"{APP_NAME} — {self.TITLE}")
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.resize(680, 560)
        self.working = False
        self.results = []
        self.steps = undoall.plan(engine, opt)

        self.title = label("Undo everything TrueStretch changed", "H1", wrap=True)
        self.intro = label("", "Muted", wrap=True)
        rows = vbox(spacing=0)
        self.rows = {}
        for step in self.steps:
            rows.addWidget(divider())
            rows.addWidget(self._row(step))
        if not self.steps:
            ic = QLabel()
            ic.setPixmap(icons.pixmap("check-circle", palette()["success"], 24))
            ic.setFixedWidth(26)
            rows.addLayout(hbox(ic, label("Nothing to undo — TrueStretch has no changes in place on this PC.", "H3",
                                          wrap=True), spacing=12, margins=(0, 18, 0, 18)))
        rows.addStretch(1)
        holder = QWidget()
        holder.setObjectName("Transparent")
        holder.setLayout(rows)
        self.scroll = scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(holder)
        self.note = label(undoall.STAYS, "Faint", wrap=True)
        self.btn_go = button("Undo", "undo", "Primary", self._go)
        self.btn_close = button("Close", None, None, self.reject)
        self.btn_go.setVisible(bool(self.steps))
        self.setLayout(vbox(vbox(self.title, self.intro, spacing=4), scroll, self.note,
                            hbox(None, self.btn_close, self.btn_go, spacing=8),
                            spacing=12, margins=(24, 20, 24, 18)))
        blocked = undoall.why_not(engine)
        if not self.steps:
            self.intro.setText("Handy to start fresh.")
        else:
            self.intro.setText(blocked or "Handy to start fresh. Untick anything you want to keep. You can press Play "
                                          "stretched again any time.")
        self._count()

    def _row(self, step):
        w = QFrame()
        w.setObjectName("Transparent")
        box = QCheckBox()
        box.setChecked(True)
        box.setAccessibleName(f"Undo: {step.title}")
        box.toggled.connect(lambda _on: self._count())
        icon = QLabel()
        icon.setFixedWidth(22)
        icon.hide()
        head = hbox(label(step.title, "H3"), spacing=8)
        if step.admin:
            head.addWidget(Badge("ASKS FOR PERMISSION", "info"))
        head.addStretch(1)
        detail = label(step.detail, "Muted", wrap=True)
        row = hbox(box, icon, spacing=12, margins=(4, 12, 4, 12))
        row.addLayout(vbox(head, detail, spacing=2), 1)
        w.setLayout(row)
        self.rows[step.key] = (box, icon, detail)
        return w

    def chosen(self):
        return [s for s in self.steps if self.rows[s.key][0].isChecked()]

    def _count(self):
        if self.results or self.working:
            return
        n, total = len(self.chosen()), len(self.steps)
        self.btn_go.setText("Undo everything" if n == total else f"Undo {n} of {total}")
        self.btn_go.setEnabled(bool(n) and not undoall.why_not(self.engine))
        self.btn_go.updateGeometry()

    # ---- running ----------------------------------------------------------

    def _go(self):
        blocked = undoall.why_not(self.engine) or (
            "TrueStretch is still working on something — try again in a moment." if self.window.is_busy() else None)
        if blocked:
            self.intro.setText(blocked)
            return
        steps = self.chosen()
        if not steps:
            return
        self.working = True
        self.btn_go.setEnabled(False)
        self.btn_close.setEnabled(False)
        for box, _, _ in self.rows.values():
            box.setEnabled(False)
        # The screen, colours and settings belong to this thread; the rest can take seconds (permission prompts).
        self.results = [undoall.run_step(s) for s in steps if s.key in undoall.UI_STEPS]
        slow = [s for s in steps if s.key not in undoall.UI_STEPS]
        self.intro.setText("Putting everything back…" + (
            " Windows may ask for permission." if any(s.admin for s in slow) else ""))
        if not slow:
            self._done([], None)
            return
        hwnd = int(self.winId())
        if not self.window.run_background("Undoing TrueStretch's changes",
                                          lambda: [undoall.run_step(s, hwnd) for s in slow], self._done):
            self._done([], OSError("TrueStretch was busy with something else."))

    def _done(self, more, error):
        self.results += more or []
        self.working = False
        p = palette()
        for r in self.results:
            box, icon, detail = self.rows[r.step.key]
            box.hide()
            icon.setPixmap(icons.pixmap("check-circle" if r.ok else "alert", p["success" if r.ok else "warning"], 20))
            icon.show()
            detail.setText("Done: " + r.step.detail if r.ok else r.message)
        good = [r for r in self.results if r.ok]
        bad = [r for r in self.results if not r.ok]
        undoall.finish(self.engine, list(self.engine.games), [r.step.key for r in good])
        if error is not None or not self.results:
            self.title.setText("Something went wrong")
            self.intro.setText(f"{error or 'Nothing was changed.'} What wasn't undone is still saved — you can try "
                               "again.")
        elif bad:
            self.title.setText(f"{len(good)} of {len(self.results)} undone")
            self.intro.setText("The rest is still saved, so you can try again.")
        else:
            self.title.setText("All undone and checked" if len(good) == len(self.steps) else
                               f"{len(good)} undone and checked")
            self.intro.setText("Everything on the list is back to how it was. Press Play stretched any time to "
                               "set it up again." if len(good) == len(self.steps) else
                               "What you unticked stays as it is.")
        self.btn_go.hide()
        self.btn_close.setEnabled(True)
        self.btn_close.setFocus()
        self.window.after_undo_everything()

    def reject(self):
        if not self.working:            # closing halfway would hide the result
            super().reject()

    def closeEvent(self, event):
        if self.working:
            event.ignore()
        else:
            super().closeEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self._count)
