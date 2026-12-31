from contextlib import contextmanager

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import QComboBox, QScrollArea, QWidget

from .widgets import button, hbox, label, show_added, vbox


@contextmanager
def quiet(*widgets):
    """Update controls from settings without firing their change handlers."""
    blockers = [QSignalBlocker(w) for w in widgets]
    try:
        yield
    finally:
        for b in blockers:
            b.unblock()


def fill_combo(combo: QComboBox, items, current):
    """items: [(text, data)]. Keeps the selection on `current` if present."""
    with quiet(combo):
        combo.clear()
        for text, data in items:
            combo.addItem(text, data)
        index = combo.findData(current)
        combo.setCurrentIndex(index if index >= 0 else 0)


def check_again_button(window, tooltip=None):
    """Every "Check again" does the same: MainWindow.check_again, in the background."""
    b = button("Check again", "refresh", "Ghost", lambda: window.check_again(), tooltip)
    b.setProperty("check_again", True)
    return b


MAX_WIDTH = 1240


class Page(QScrollArea):
    """A scrolling page whose content sits in a centred column (max 1240 px) with margins that shrink on small
    windows - so it never squashes on a laptop and never stretches into long lines on a wide monitor."""

    def __init__(self, engine, window):
        super().__init__()
        self.engine, self.window = engine, window
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer = QWidget()
        outer.setObjectName("Transparent")
        column = QWidget()
        column.setObjectName("Transparent")
        column.setMaximumWidth(MAX_WIDTH)
        self.content = vbox(spacing=18, margins=(40, 30, 40, 36))
        column.setLayout(self.content)
        row = hbox(spacing=0)
        row.addStretch(1)
        row.addWidget(column, 100)
        row.addStretch(1)
        outer.setLayout(row)
        self.setWidget(outer)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        w = event.size().width()
        side = 40 if w >= 1100 else 26 if w >= 820 else 16
        m = self.content.contentsMargins()
        if m.left() != side:
            self.content.setContentsMargins(side, 30 if w >= 820 else 20, side, 36)

    def add_header(self, title, subtitle=None, right=None, eyebrow=None):
        text = vbox(spacing=4)
        if eyebrow:
            text.addWidget(label(eyebrow, "Eyebrow"))
        text.addWidget(label(title, "PageTitle"))
        if subtitle:
            text.addWidget(label(subtitle, "Muted", wrap=True))
        row = hbox(spacing=12)
        row.addLayout(text, 1)
        if right is not None:
            row.addLayout(right) if not isinstance(right, QWidget) else row.addWidget(right, 0, Qt.AlignTop)
        self.content.addLayout(row)
        self.content.addSpacing(4)

    def finish(self):
        self.content.addStretch(1)

    def refresh(self):
        pass

    def settle(self):
        """Run after refresh(). Widgets added to a visible card get shown by Qt later, from a queued call - and in
        some flows (a refresh right after the page is first shown) that call never arrives, which left My PC with
        an empty "Your screens" card and health cards stretched to fill the gap until the window was resized. Show
        them now, exactly as Qt would (never a widget that was hidden on purpose), then ask for a layout pass."""
        show_added(self.widget())
        self.widget().updateGeometry()

    def settle_now(self):
        """settle() and give the page its new height before anything is painted: a long list that was just rebuilt was
        squeezed into the old height for a moment (Optimize, after a click on a filter)."""
        self.settle()
        body, lay = self.widget(), self.widget().layout()
        inner = [w.layout() for w in body.findChildren(QWidget) if w.layout() is not None]
        for nested in reversed(inner):              # from the inside out: an outer height is made of the inner ones
            nested.invalidate()
            nested.activate()
        lay.invalidate()
        lay.activate()
        width = self.viewport().width()
        tall = lay.heightForWidth(width) if lay.hasHeightForWidth() else lay.sizeHint().height()
        if self.isVisible() and width > 0:
            body.resize(width, max(tall, self.viewport().height()))
            for nested in (lay, *inner):            # and from the outside in: everyone takes the place it has got now
                nested.activate()
