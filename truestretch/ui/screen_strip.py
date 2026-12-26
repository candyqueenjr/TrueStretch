"""Which screen VALORANT is played on: one tile per monitor above the picture on the Stretch tab, each drawn in its own shape
and with its own size. A click plays on that monitor. With one monitor there is nothing to choose and nothing is shown."""

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QSizePolicy, QWidget

from .theme import button_font, palette
from .widgets import hbox, paint_focus


class ScreenTile(QAbstractButton):
    HEIGHT = 50

    def __init__(self, choice, parent=None):
        super().__init__(parent)
        self.choice = choice
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMinimumWidth(170)
        self.show_choice(choice)

    def show_choice(self, choice):
        self.choice = choice
        self.setChecked(choice.chosen)
        self.setEnabled(choice.connected)
        self.setAccessibleName(f"Play on {choice.title}. {self.line()}")
        self.setToolTip("" if not choice.connected else
                        "VALORANT is played on this screen. The size you pick below belongs to it" if choice.chosen else
                        "Play VALORANT on this screen, with its own size")
        self.update()

    def line(self):
        c = self.choice
        return "Not connected" if not c.connected else f"{c.size[0]} × {c.size[1]}, {c.factor:.2f}× wider"

    def nextCheckState(self):
        """A click asks for the screen; the tile is checked when the engine has really taken it."""

    def sizeHint(self):
        return QSize(260, self.HEIGHT)

    def paintEvent(self, _event):
        p, painter, c = palette(), QPainter(self), self.choice
        on, hover = self.isChecked(), self.underMouse() and self.isEnabled()
        painter.setPen(QColor(p["text"] if on else p["border_strong"] if hover else p["border"]))
        painter.setBrush(QColor(p["text"] if on else p["surface3"] if hover else p["surface2"]))
        painter.drawRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1))
        ink = QColor(p["bg"] if on else p["text"] if c.connected else p["faint"])
        soft = QColor(p["bg"] if on else p["muted"] if c.connected else p["faint"])
        if on:
            painter.fillRect(QRectF(0, 0, 4, self.height()), QColor(p["accent"]))
            soft.setAlpha(170)
        # the monitor in its own shape, and inside it the part of the width the stretched size really has
        tall = 20.0
        wide = min(48.0, tall * c.native[0] / c.native[1])
        box = QRectF(16 + (48 - wide) / 2, (self.height() - tall) / 2 - 2, wide, tall)
        if c.connected and c.factor > 1.004:
            inner = box.adjusted(2, 2, -2, -2)
            slim = inner.width() / c.factor
            painter.fillRect(QRectF(inner.center().x() - slim / 2, inner.top(), slim, inner.height()),
                             QColor(p["accent"] if on else p["border_strong"]))
        painter.setPen(QPen(ink, 1.6))
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(box)
        painter.fillRect(QRectF(box.center().x() - 7, box.bottom() + 3, 14, 2), ink)
        room = self.width() - 76 - 12
        name = button_font(10.5, QFont.DemiBold, 0.8)
        painter.setFont(name)
        painter.setPen(ink)
        painter.drawText(QRectF(76, 7, room, 19), Qt.AlignLeft | Qt.AlignVCenter,
                         QFontMetricsF(name).elidedText(c.title.upper(), Qt.ElideRight, room))
        font = QFont(self.font())
        font.setPointSizeF(9)
        painter.setFont(font)
        painter.setPen(soft)
        painter.drawText(QRectF(76, 25, room, 17), Qt.AlignLeft | Qt.AlignVCenter,
                         QFontMetricsF(font).elidedText(self.line(), Qt.ElideRight, room))
        paint_focus(self, painter)


class ScreenStrip(QWidget):
    picked = Signal(str)                    # the device of the screen that was clicked (Engine.choose_screen)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Transparent")
        self.tiles = []
        self.row = hbox(spacing=8, margins=(0, 0, 0, 10))
        self.setLayout(self.row)
        self.hide()

    def show_choices(self, choices):
        """Update the tiles in place; only another number of screens builds them again."""
        if len(choices) != len(self.tiles):
            for tile in self.tiles:
                self.row.removeWidget(tile)
                tile.hide()
                tile.deleteLater()
            self.tiles = [ScreenTile(c) for c in choices]
            for tile in self.tiles:
                tile.clicked.connect(lambda _=False, t=tile: None if t.choice.chosen else self.picked.emit(t.choice.device))
                self.row.addWidget(tile, 1)
                tile.show()
        else:
            for tile, choice in zip(self.tiles, choices):
                tile.show_choice(choice)
        self.setVisible(len(choices) > 1)
