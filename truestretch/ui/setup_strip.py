"""The player's setups on the Stretch tab ("Ranked", "Fun"): one tile each above the picture, one click puts size, colours and
laptop power back. Nothing is shown until the first one is saved; the button for that sits on the picture."""

from PySide6.QtCore import QPoint, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QDialog, QLineEdit, QMenu, QSizePolicy, QToolButton, QWidget

from .. import APP_NAME, setups
from ..gamecolor import LEVELS
from ..language import Done, tr
from ..system import set_dark_title_bar
from . import icons
from .theme import button_font, palette
from .widgets import button, draw_figure, hbox, label, paint_focus, vbox

COLOR_WORDS = {key: words.lower() for key, words, _ in LEVELS}


def size_words(choice):
    """ "1440 × 1080, 1.33× wider" """
    return f"{choice.size[0]} × {choice.size[1]}, " + (f"{choice.factor:.2f}× wider" if choice.factor > 1.004 else "no stretch")


def color_words(choice):
    return f"Vivid colours, {COLOR_WORDS.get(choice.color, choice.color)}" if choice.color else "Normal colours"


class SetupTile(QAbstractButton):
    """A figure as wide as this setup makes players, its name and what it sets."""
    HEIGHT = 50
    chosen_action = Signal(str)             # "keep", "rename" or "delete" from the tile's own menu

    def __init__(self, choice, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMinimumWidth(118)
        self.setMaximumWidth(330)
        self.more = QToolButton(self)
        self.more.setCursor(Qt.PointingHandCursor)
        self.more.setIconSize(QSize(15, 15))
        self.more.setStyleSheet("QToolButton { background:transparent; border:none; padding:0; }"
                                "QToolButton:focus { border:1px solid palette(mid); }")
        self.more.setToolTip("Save what is set now here, rename or delete")
        self.more.clicked.connect(self.open_menu)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(lambda _pos: self.open_menu())
        self.show_choice(choice)

    def show_choice(self, choice):
        self.choice = choice
        self.setChecked(choice.chosen)
        p = palette()
        self.more.setIcon(icons.icon("sliders", p["bg"] if choice.chosen else p["muted"], 15))
        words = f"{size_words(choice)}. {color_words(choice)}."
        self.setAccessibleName(Done(f"{choice.name}. {tr(words)}"))
        self.more.setAccessibleName(Done(f"{choice.name}: {tr('change this setup')}"))
        self.setToolTip(words + (" Set right now." if choice.chosen else " Click to use it."))
        self.update()

    def menu(self):
        menu = QMenu(self)
        keep = menu.addAction("Save what is set now here", lambda: self.chosen_action.emit("keep"))
        keep.setEnabled(not self.choice.chosen)
        menu.addAction("Rename", lambda: self.chosen_action.emit("rename"))
        menu.addAction("Delete", lambda: self.chosen_action.emit("delete"))
        return menu

    def open_menu(self):
        self._menu = self.menu()
        self._menu.popup(self.mapToGlobal(QPoint(self.width() - self._menu.sizeHint().width(), self.height() + 2)))

    def nextCheckState(self):
        """A click asks for the setup; the tile is checked when the settings really match."""

    def sizeHint(self):
        return QSize(230, self.HEIGHT)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.more.setGeometry(self.width() - 32, 9, 26, 32)

    def paintEvent(self, _event):
        p, painter, c = palette(), QPainter(self), self.choice
        on, hover = self.isChecked(), self.underMouse()
        painter.setPen(QColor(p["text"] if on else p["border_strong"] if hover else p["border"]))
        painter.setBrush(QColor(p["text"] if on else p["surface3"] if hover else p["surface2"]))
        painter.drawRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1))
        ink, soft = QColor(p["bg"] if on else p["text"]), QColor(p["bg"] if on else p["muted"])
        if on:
            painter.fillRect(QRectF(0, 0, 4, self.height()), QColor(p["accent"]))
            soft.setAlpha(170)
        draw_figure(painter, 32, 8, 34, min(c.factor, 2.0), QColor(p["accent"]) if on else ink)
        painter.setRenderHint(QPainter.Antialiasing)
        left, room = 58, self.width() - 58 - 34
        name = button_font(10.5, QFont.DemiBold, 0.8)
        painter.setFont(name)
        painter.setPen(ink)
        painter.drawText(QRectF(left, 7, room, 19), Qt.AlignLeft | Qt.AlignVCenter,
                         QFontMetricsF(name).elidedText(Done(c.name.upper()), Qt.ElideRight, room))
        font = QFont(self.font())
        font.setPointSizeF(9)
        painter.setFont(font)
        painter.setPen(soft)
        if c.color:                                         # colours on: three small swatches in front of the size
            painter.setPen(Qt.NoPen)
            for i, swatch in enumerate(("#ff4655", "#ffc83d", "#3ee0b9")):
                painter.setBrush(QColor(swatch))
                painter.drawRect(QRectF(left + i * 7, 30, 6, 7))
            painter.setPen(soft)
            left, room = left + 27, room - 27
        painter.drawText(QRectF(left, 25, room, 17), Qt.AlignLeft | Qt.AlignVCenter,
                         QFontMetricsF(font).elidedText(f"{c.size[0]} × {c.size[1]}", Qt.ElideRight, room))
        paint_focus(self, painter)


class AddTile(QAbstractButton):
    """A dashed tile at the end of the row: save what is set now as one more setup."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMinimumWidth(118)
        self.setMaximumWidth(230)
        self.setAccessibleName("Save as a setup")
        self.setToolTip("Save what is set now under a name: size, colours and, on a laptop, Play Mode")

    def sizeHint(self):
        return QSize(170, SetupTile.HEIGHT)

    def paintEvent(self, _event):
        p, painter = palette(), QPainter(self)
        ink = QColor(p["text"] if self.underMouse() else p["muted"])
        painter.setPen(QPen(QColor(p["border_strong"]), 1, Qt.DashLine))
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1))
        font = button_font(10, QFont.DemiBold, 0.8)
        painter.setFont(font)
        painter.setPen(ink)
        painter.drawText(QRectF(10, 0, self.width() - 20, self.height()), Qt.AlignCenter,
                         QFontMetricsF(font).elidedText("+ Save this too", Qt.ElideRight, self.width() - 20))
        paint_focus(self, painter)


class SetupStrip(QWidget):
    picked = Signal(str)                    # a setup was clicked
    asked = Signal(str, str)                # ("add", "") or ("keep" / "rename" / "delete", name)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Transparent")
        self.tiles = []
        self.add = AddTile()
        self.add.clicked.connect(lambda: self.asked.emit("add", ""))
        self.row = hbox(self.add, spacing=8, margins=(0, 0, 0, 10))
        self.row.setAlignment(Qt.AlignLeft)
        self.setLayout(self.row)
        self.hide()

    def show_choices(self, choices):
        """Update the tiles in place; only another number of setups builds them again."""
        if len(choices) != len(self.tiles):
            for tile in self.tiles:
                self.row.removeWidget(tile)
                tile.hide()
                tile.deleteLater()
            self.tiles = [SetupTile(c) for c in choices]
            for i, tile in enumerate(self.tiles):
                tile.clicked.connect(lambda _=False, t=tile: None if t.choice.chosen else self.picked.emit(t.choice.name))
                tile.chosen_action.connect(lambda what, t=tile: self.asked.emit(what, t.choice.name))
                self.row.insertWidget(i, tile, 1)
                tile.show()
        else:
            for tile, choice in zip(self.tiles, choices):
                tile.show_choice(choice)
        self.add.setVisible(len(choices) < setups.MOST and not any(c.chosen for c in choices))
        wide = 330 if len(choices) < 3 else 16777215        # one or two don't grow over the whole window
        for tile in self.tiles:
            tile.setMaximumWidth(wide)
        self.setVisible(bool(choices))


class _Figure(QWidget):
    """What is being saved, drawn: a normal player and next to it one as wide as this size makes them."""

    def __init__(self, factor):
        super().__init__()
        self.factor = factor
        self.setFixedSize(150, 104)

    def paintEvent(self, _event):
        p, painter = palette(), QPainter(self)
        painter.fillRect(self.rect(), QColor(p["surface2"]))
        draw_figure(painter, 40, 18, 68, 1.0, QColor(p["muted"]))
        draw_figure(painter, 104, 18, 68, min(self.factor, 2.0), QColor(p["accent"]))


class SetupDialog(QDialog):
    """A name for a setup: a new one (with what it keeps), or another name for one that is there."""

    def __init__(self, choice, taken, parent=None, old=""):
        super().__init__(parent)
        self.taken, self.old = {n.casefold() for n in taken}, old
        self.setWindowTitle(f"{APP_NAME} — " + ("Rename a setup" if old else "Save as a setup"))
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setMinimumWidth(460)
        rows = [vbox(label("Rename this setup" if old else "Save this as a setup", "H1"),
                     label("One click on the Stretch tab brings it back.", "Muted", wrap=True), spacing=4)]
        if not old:
            power = [] if choice.play_mode is None else [
                "Full power while you play" if choice.play_mode else "Laptop power stays as it is"]
            self.lines = [size_words(choice), color_words(choice), *power]
            rows.append(hbox(_Figure(choice.factor), vbox(None, label(self.lines[0], "H3"),
                                                          *[label(t, "Muted") for t in self.lines[1:]], None, spacing=5),
                             None, spacing=16))
        self.note = label("", "Muted", wrap=True)
        self.btn_save = button("Save", None, "Primary", self.accept)
        self.btn_save.setDefault(True)
        self.edit = QLineEdit(old)
        self.edit.setMaxLength(setups.NAME)
        self.edit.setAccessibleName("Name of the setup")
        self.edit.setPlaceholderText("Its name")
        self.edit.textChanged.connect(self._typed)
        rows.append(self.edit)
        self.ideas = []
        if not old:
            free = [str(tr(i)) for i in setups.IDEAS]
            free = [i for i in free if i.casefold() not in self.taken]
            for idea in free:
                b = button(Done(idea), None, None, lambda _=False, t=idea: self._idea(t))
                b.setAutoDefault(False)
                self.ideas.append(b)
            if free:
                self.edit.setText(free[0])
                rows.append(hbox(*self.ideas, None, spacing=8))
        cancel = button("Cancel", None, "Ghost", self.reject)
        cancel.setAutoDefault(False)
        rows += [self.note, hbox(None, cancel, self.btn_save, spacing=8)]
        self.setLayout(vbox(*rows, spacing=16, margins=(24, 22, 24, 20)))
        self.edit.selectAll()
        self.edit.setFocus()
        self._typed()

    def _idea(self, text):
        self.edit.setText(text)
        self.edit.setFocus()

    def name(self):
        return setups.clean(self.edit.text())

    def _typed(self, _text=""):
        name = self.name()
        there = name.casefold() in self.taken and name.casefold() != self.old.casefold()
        self.note.setText("" if not there else "Another setup already has this name." if self.old else
                          "There is a setup with this name. Saving replaces it.")
        self.note.setVisible(there)
        self.btn_save.setText("Replace it" if there and not self.old else "Save")
        self.btn_save.setEnabled(bool(name) and not (there and self.old))

    def showEvent(self, event):
        super().showEvent(event)
        set_dark_title_bar(int(self.winId()), palette()["dark"])
