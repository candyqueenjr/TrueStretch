"""The first card of Optimize Max: what your settings are worth now and after, and one line per group.

`ScorePanel`: now → after as two big numbers over one bar. `GroupLine`: a tick for the whole group, one cell per
setting (green = right, amber = holds VALORANT back), what it is about, and a click that opens its settings."""

from PySide6.QtCore import QEasingCurve, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QCheckBox, QFrame, QLabel, QSizePolicy, QWidget

from .. import optimizer as opt
from . import icons
from .theme import display_font, palette
from .widgets import hbox, label, paint_focus, vbox


def tone(score):
    """The colour of a score."""
    p = palette()
    return p["success"] if score >= 90 else p["warning"] if score >= 70 else p["danger"]


class ScorePanel(QWidget):
    """88 → 100: the score, and what it becomes with the ticked settings. Glides while settings are ticked."""

    def __init__(self):
        super().__init__()
        self.now, self.after, self._shown = None, None, 0.0
        self.setFixedSize(230, 104)
        self.setToolTip("100 = every setting TrueStretch can check is at its best value for VALORANT. Big wins (input "
                        "delay, FPS) count more than small ones.")
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(260)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self._glide)

    def _glide(self, value):
        self._shown = float(value)
        self.update()

    def set(self, now, after=None):
        """`now` None: not checked yet. `after`: the score with the ticked settings, None or equal: nothing to gain."""
        self.now, self.after = now, after if after is not None and now is not None and after > now else None
        self.setAccessibleName(self.words())
        end = float(self.after or self.now or 0)
        self.anim.stop()
        if self.isVisible() and self._shown and end != self._shown:
            self.anim.setStartValue(self._shown)
            self.anim.setEndValue(end)
            self.anim.start()
        else:
            self._glide(end)

    def words(self):
        if self.now is None:
            return "Score: not checked yet"
        return f"Score {self.now} of 100" + (f", {self.after} after Optimize" if self.after else "")

    def paintEvent(self, _event):
        p = palette()
        painter = QPainter(self)
        painter.setPen(QColor(p["faint"]))
        painter.setFont(display_font("Caption"))
        painter.drawText(QRectF(0, 0, self.width(), 16), Qt.AlignLeft | Qt.AlignVCenter,
                         "Your score · after Optimize" if self.after else "Your score")
        big = display_font("Stat")
        big.setPointSizeF(42)
        painter.setFont(big)
        color = QColor(p["faint"] if self.now is None else p["warning"] if self.after and self.now >= 70
                       else tone(self.now))
        painter.setPen(color)
        text, row = "–" if self.now is None else str(self.now), QRectF(0, 18, self.width(), 62)
        painter.drawText(row, Qt.AlignLeft | Qt.AlignVCenter, text)
        x = QFontMetricsF(big).horizontalAdvance(text)
        if self.after:
            painter.setPen(QPen(QColor(p["muted"]), 2))
            y = row.center().y() + 1
            painter.drawLine(int(x + 12), int(y), int(x + 36), int(y))
            painter.drawLine(int(x + 29), int(y - 7), int(x + 36), int(y))
            painter.drawLine(int(x + 29), int(y + 7), int(x + 36), int(y))
            painter.setPen(QColor(p["success"]))
            painter.drawText(row.adjusted(x + 48, 0, 0, 0), Qt.AlignLeft | Qt.AlignVCenter, str(round(self._shown)))
        elif self.now is not None:
            painter.setPen(QColor(p["muted"]))
            painter.setFont(display_font("H2"))
            painter.drawText(QRectF(x + 8, 40, 80, 32), Qt.AlignLeft | Qt.AlignVCenter, "of 100")
        bar = QRectF(0, 90, self.width(), 6)
        painter.fillRect(bar, QColor(p["surface3"]))
        if self.after:
            painter.fillRect(QRectF(0, 90, bar.width() * self._shown / 100, 6), QColor(p["success"]))
        painter.fillRect(QRectF(0, 90, bar.width() * (self.now or 0) / 100, 6), color)


class Cells(QWidget):
    """One cell per setting: green is right, amber holds VALORANT back, amber outline is one that stays unticked."""

    def __init__(self):
        super().__init__()
        self.right = self.ticked = self.left = 0
        self.setFixedSize(132, 14)

    def set(self, right, ticked, left):
        self.right, self.ticked, self.left = right, ticked, left
        self.update()

    def paintEvent(self, _event):
        n = self.right + self.ticked + self.left
        if not n:
            return
        p = palette()
        painter = QPainter(self)
        gap = 3 if n <= 16 else 1
        wide = min(20.0, (self.width() - gap * (n - 1)) / n)
        for i in range(n):
            cell = QRectF(round(i * (wide + gap)), 0, max(2, round(wide)), self.height())
            if i < self.right:
                painter.fillRect(cell, QColor(p["success"]))
            elif i < self.right + self.ticked:
                painter.fillRect(cell, QColor(p["warning"]))
            else:
                painter.setPen(QColor(p["warning"]))
                painter.drawRect(cell.adjusted(0, 0, -1, -1))


class Elided(QLabel):
    """One line of text that ends in … when there's no room; the whole text is in the tooltip."""

    def __init__(self, text="", name="Muted"):
        super().__init__()
        self.setObjectName(name)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.whole = text

    def set(self, text):
        self.whole = text
        self.setAccessibleName(text)
        self._fit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def _fit(self):
        text = self.fontMetrics().elidedText(self.whole, Qt.ElideRight, max(0, self.width() - 2))
        if text != self.text():
            self.setText(text)
        self.setToolTip(f"<p>{self.whole}</p>" if text != self.whole else "")

    def minimumSizeHint(self):
        return QSize(40, super().minimumSizeHint().height())


def short(item):
    """A setting's name without what the line already says."""
    return item.title.removeprefix("Starts with Windows: ").split(" (")[0]


def summary(items):
    """What a line is about: one setting with now → after, several by name."""
    if len(items) == 1:
        return f"{short(items[0])}: {items[0].current} → {items[0].target}"
    return ", ".join(short(i) for i in items)


class GroupLine(QFrame):
    """One group of settings. `kind`: fix (can be ticked), back (settings that changed back), game (only VALORANT can
    change them), right (everything that needs nothing: opens the whole list)."""

    toggled = Signal(str)                    # the line was clicked: open or close it
    ticked = Signal(object, bool)            # ids, on

    def __init__(self, key, title, items, kind="fix", right=0, open_=False):
        super().__init__()
        self.setObjectName("Transparent")
        self.key, self.kind, self.items, self.right, self.open = key, kind, items, right, open_
        p = palette()
        self.can = [i for i in items if i.can_apply]
        self.check = QCheckBox()
        self.check.setAccessibleName(f"Include: {title}")
        self.check.setToolTip("Include this group when you press Optimize")
        self.check.clicked.connect(self._clicked)
        icon = QLabel()
        icon.setFixedWidth(18)
        name = {"game": "gamepad", "right": "check", "back": "undo"}.get(kind)
        if name:
            icon.setPixmap(icons.pixmap(name, p["success"] if kind == "right" else p["warning"] if kind == "back"
                                        else p["muted"], 18))
        self.title = label(title, "H3")
        self.title.setFixedWidth(150)
        self.cells = Cells()
        self.about = Elided()
        self.count = label("", "Faint")
        self.count.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.arrow = QLabel()
        self.arrow.setPixmap(icons.pixmap("chevron-up" if open_ else "chevron-down", p["muted"], 16))
        self.head = _Head(self)
        self.head.setAccessibleName(f"{title}: show the settings")
        first = self.check if kind in ("fix", "back") and self.can else icon
        first.setFixedWidth(18)
        lay = hbox(first, self.title, spacing=12, margins=(4, 0, 6, 0))
        if kind == "fix":
            lay.addWidget(self.cells)
        lay.addWidget(self.about, 1)
        lay.addWidget(self.count)
        lay.addWidget(self.arrow)
        self.head.setLayout(lay)
        self.rows = vbox(spacing=0, margins=(0, 0, 0, 8))
        self.setLayout(vbox(self.head, self.rows, spacing=0))
        blocked = [i for i in items if i.blocked]
        if kind == "right":
            self.about.set("Nothing to do here")
            self.count.setText("Show every setting" if not open_ else "Hide")
        elif kind == "game":
            self.about.set(f"Only the game can change these: {summary(items)}")
        elif blocked and len(blocked) == len(items):
            self.about.set(blocked[0].blocked)
        else:
            self.about.set(summary(items))
        self.show_ticks(set())

    NARROW = 640

    def resizeEvent(self, event):
        """A small window: the cells already say how many are right, the room goes to the names."""
        super().resizeEvent(event)
        narrow = event.size().width() < self.NARROW
        self.count.setVisible(not (narrow and self.kind == "fix"))
        self.title.setFixedWidth(120 if narrow else 150)
        self.cells.setFixedWidth(96 if narrow else 132)

    def show_ticks(self, selected):
        on = sum(1 for i in self.can if i.id in selected)
        self.check.setTristate(0 < on < len(self.can))
        self.check.setCheckState(Qt.Unchecked if not on else Qt.Checked if on == len(self.can) else Qt.PartiallyChecked)
        self.cells.set(self.right, on, len(self.items) - on)
        if self.kind == "fix":
            total = self.right + len(self.items)
            self.count.setText(f"{self.right} of {total} right")
        elif self.kind in ("back", "game"):
            self.count.setText(f"{len(self.items)} setting{'s' if len(self.items) != 1 else ''}")

    def _clicked(self):
        """A click on a half-ticked group ticks all of it."""
        on = self.check.checkState() != Qt.Unchecked
        self.ticked.emit([i.id for i in self.can], on)


class _Head(QWidget):
    """The clickable line: mouse, Enter or Space."""

    def __init__(self, line):
        super().__init__(line)
        self.line = line
        self.setFixedHeight(42)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.line.toggled.emit(self.line.key)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.line.toggled.emit(self.line.key)
        else:
            super().keyPressEvent(event)

    def paintEvent(self, _event):
        painter = QPainter(self)
        if self.underMouse():
            wash = QColor(palette()["text"])
            wash.setAlpha(12)
            painter.fillRect(self.rect(), wash)
        paint_focus(self, painter)


def groups(items):
    """[(group, settings that need something, number that are right)], the ones that matter most first."""
    out = []
    for group in opt.GROUPS:
        mine = [i for i in items if i.group == group]
        todo = sorted((i for i in mine if i.state == opt.IMPROVE), key=lambda i: -i.level)
        if todo:
            out.append((group, todo, sum(1 for i in mine if i.state == opt.DONE)))
    return sorted(out, key=lambda g: -sum(i.level for i in g[1]))
