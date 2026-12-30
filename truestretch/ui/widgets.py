"""Reusable widgets: cards, toggles, segmented controls, tiles, badges, toasts."""

import html
import re

from PySide6.QtCore import (Property, QEasingCurve, QEvent, QFileInfo, QObject, QPoint, QPropertyAnimation, QRectF,
                            QSize, Qt, QTimer, Signal)
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QFileIconProvider, QFrame, QGraphicsOpacityEffect,
                               QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget)

from ..language import Done, tr
from . import icons
from .theme import DISPLAY_STYLES, button_font, display_font, palette


def label(text="", name=None, wrap=False, selectable=False):
    lbl = QLabel()
    lbl.setText(text)
    if name:
        lbl.setObjectName(name)
        if name in DISPLAY_STYLES:                      # condensed, uppercase, tracked-out headings
            lbl.setFont(display_font(name))
    lbl.setWordWrap(wrap)
    if selectable:
        lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return lbl


# A sentence ends at . ! ? followed by a space and a capital / digit / bracket — but not after "e.g." or "i.e.".
_SENTENCE_END = re.compile(r"(?<!e\.g\.)(?<!i\.e\.)(?<!\bvs\.)(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÑ0-9(\"'“¿¡])")
BRIEF_LIMIT = 120          # descriptions up to this many characters are shown whole


def split_brief(text, limit=BRIEF_LIMIT):
    """(first sentence, the rest) of a long description; ("whole text", "") when it is short or one sentence.

    The owner's rule (12-15): every text block shows one sentence first, details one click away."""
    text = (text or "").strip()
    if len(text) <= limit:
        return text, ""
    m = _SENTENCE_END.search(text)
    if not m or m.start() < 25 or len(text) - m.end() < 30:   # nothing worth hiding
        return text, ""
    return text[:m.start()], text[m.end():]


class BriefLabel(QLabel):
    """A description that shows its first sentence; the rest is behind "More" (and in the tooltip).

    `text()` returns the whole description, so callers and tests read it like a plain label."""

    def __init__(self, text="", name="Muted", limit=BRIEF_LIMIT, parent=None):
        super().__init__(parent)
        self.setObjectName(name)
        self.setWordWrap(True)
        self.setTextFormat(Qt.RichText)
        self.setTextInteractionFlags(Qt.LinksAccessibleByMouse | Qt.LinksAccessibleByKeyboard)
        self._limit, self._open, self._full, self._rest = limit, False, "", ""
        self.linkActivated.connect(self._toggle)
        self.setText(text)

    def setText(self, text):                                    # noqa: N802 (Qt name)
        self._full = tr(text or "")
        self._first, self._rest = split_brief(self._full, self._limit)
        self._open = False
        self._render()

    def text(self):
        return self._full

    def is_brief(self):
        """True while part of the text is folded away."""
        return bool(self._rest) and not self._open

    def _toggle(self, _link=""):
        self._open = not self._open
        self._render()

    def _render(self):
        def esc(s):
            return html.escape(s).replace("\n", "<br>")
        self.setAccessibleDescription(Done(self._full))
        if not self._rest:
            super().setText(Done(esc(self._full)))
            self.setToolTip("")
            return
        link = (f' <a href="more" style="color:{palette()["text"]}; text-decoration:none; font-weight:600">'
                f'{tr("Less" if self._open else "More")}</a>')
        if self._open:
            super().setText(Done(esc(self._full) + link))
            self.setToolTip("")
        else:
            super().setText(Done(esc(self._first) + link))
            self.setToolTip(Done(f"<p>{esc(self._rest)}</p>"))       # rich text: Qt wraps long tooltips


def hbox(*items, spacing=10, margins=(0, 0, 0, 0)):
    box = QHBoxLayout()
    box.setSpacing(spacing)
    box.setContentsMargins(*margins)
    for item in items:
        _add(box, item)
    return box


def vbox(*items, spacing=10, margins=(0, 0, 0, 0)):
    box = QVBoxLayout()
    box.setSpacing(spacing)
    box.setContentsMargins(*margins)
    for item in items:
        _add(box, item)
    return box


def _add(box, item):
    if item is None:
        box.addStretch(1)
    elif isinstance(item, int):
        box.addSpacing(item)
    elif isinstance(item, QWidget):
        box.addWidget(item)
    else:
        box.addLayout(item)


def clear_layout(layout):
    """Remove everything from a layout right away (hidden now, deleted later) so nothing overlaps."""
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.hide()
            widget.setParent(None)
            widget.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


def show_added(root):
    """Show widgets added to a visible page right away, exactly as Qt would (never one that was hidden on purpose). Qt
    does it from a queued call, and in some flows that call comes late or never."""
    for w in root.findChildren(QWidget):
        if (w.isHidden() and not w.testAttribute(Qt.WA_WState_ExplicitShowHide)
                and w.parentWidget() is not None and w.parentWidget().isVisible()):
            w.show()


def divider():
    line = QFrame()
    line.setObjectName("Divider")
    return line


def button(text, icon_name=None, kind=None, on_click=None, tooltip=None):
    btn = TacticalButton() if kind == "Primary" else QPushButton()
    btn.setText(text)
    if kind:
        btn.setObjectName(kind)
    if kind != "Link":
        btn.setFont(button_font())
    btn.setCursor(Qt.PointingHandCursor)
    if icon_name:
        p = palette()
        color = p["accent_text"] if kind == "Primary" else (p["danger"] if kind == "Danger" else p["muted"])
        gap = 0 if kind == "Primary" or not text else 5     # Primary draws its own gap
        btn.setIcon(icons.icon(icon_name, color, 16, gap=gap))
        btn.setIconSize(QSize(16 + gap, 16))
    if on_click:
        btn.clicked.connect(on_click)
    if tooltip:
        btn.setToolTip(tooltip)
    return btn


class TacticalButton(QPushButton):
    """The main call-to-action: a solid red block inside a thin outer frame, uppercase condensed label."""

    GAP = 4

    def __init__(self, text="", parent=None):
        super().__init__(parent)
        self.setText(text)
        self.setAttribute(Qt.WA_Hover)
        self.setMinimumHeight(44)

    def sizeHint(self):
        fm = self.fontMetrics()
        icon = self.iconSize().width() + 8 if not self.icon().isNull() else 0
        return QSize(fm.horizontalAdvance(self.text()) + icon + 44 + self.GAP * 2, 44)

    def minimumSizeHint(self):
        return self.sizeHint()

    def paintEvent(self, _event):
        p = palette()
        painter = QPainter(self)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        hover, down, enabled = self.underMouse(), self.isDown(), self.isEnabled()
        painter.setPen(QColor(p["text"] if hover and enabled else p["border_strong"]))
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(r)
        fill = QColor(p["accent_hover"] if hover else p["accent"])
        if down:
            fill = fill.darker(112)
        if not enabled:                                    # grey, not pale red: red means "you can press this"
            fill = QColor(p["surface3"])
        inner = r.adjusted(self.GAP, self.GAP, -self.GAP, -self.GAP)
        painter.fillRect(inner, fill)
        # small notch in the bottom-right corner - a tactical UI detail
        painter.fillRect(QRectF(inner.right() - 5, inner.bottom() - 5, 5, 5),
                         QColor(p["text"] if enabled else p["faint"]))
        painter.setFont(self.font())
        painter.setPen(QColor(p["accent_text"] if enabled else p["muted"]))
        if not self.icon().isNull():
            size = self.iconSize()
            total = size.width() + 8 + self.fontMetrics().horizontalAdvance(self.text())
            x = inner.center().x() - total / 2
            self.icon().paint(painter, int(x), int(inner.center().y() - size.height() / 2), size.width(),
                              size.height())
            painter.drawText(QRectF(x + size.width() + 8, inner.top(), total, inner.height()),
                             Qt.AlignLeft | Qt.AlignVCenter, self.text())
        else:
            painter.drawText(inner, Qt.AlignCenter, self.text())
        paint_focus(self, painter)


def paint_focus(widget, painter):
    """Keyboard-focus outline for custom-painted controls (only after Tab, not after a mouse click)."""
    if widget.property("kbfocus") and widget.hasFocus():
        painter.setRenderHint(QPainter.Antialiasing, False)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QColor(palette()["info"]))
        painter.drawRect(QRectF(0.5, 0.5, widget.width() - 1, widget.height() - 1))


class FocusRing(QObject):
    """App-wide event filter: marks a widget with kbfocus=true while it has focus from the keyboard, so the
    stylesheet and custom painters can draw a visible focus outline without one appearing after every click."""

    KEYBOARD = (Qt.TabFocusReason, Qt.BacktabFocusReason, Qt.ShortcutFocusReason)

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind in (QEvent.FocusIn, QEvent.FocusOut) and isinstance(obj, QWidget):
            on = kind == QEvent.FocusIn and event.reason() in self.KEYBOARD
            if bool(obj.property("kbfocus")) != on:
                obj.setProperty("kbfocus", on)
                obj.style().unpolish(obj)
                obj.style().polish(obj)
                obj.update()
        return False


class Card(QFrame):
    def __init__(self, padding=20, spacing=12, accent=False, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.accent = accent
        self.setProperty("accent", "true" if accent else "false")
        self.body = vbox(spacing=spacing, margins=(padding, padding, padding, padding))
        self.setLayout(self.body)

    def add(self, *items):
        for item in items:
            _add(self.body, item)
        return self

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.accent:                                    # corner brackets on highlighted cards
            painter = QPainter(self)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(palette()["accent"]))
            w, h, size, t = self.width(), self.height(), 14, 2
            for x, y, dx, dy in ((0, 0, 1, 1), (w, 0, -1, 1), (0, h, 1, -1), (w, h, -1, -1)):
                painter.drawRect(QRectF(x if dx > 0 else x - size, y if dy > 0 else y - t, size, t))
                painter.drawRect(QRectF(x if dx > 0 else x - t, y if dy > 0 else y - size, t, size))


class StatCard(Card):
    """Caption, big value, one line under it. All cards in a row share a height: the body stretch keeps the
    captions on one line when a neighbour's subtitle wraps."""

    def __init__(self, caption):
        super().__init__(padding=16, spacing=2)
        self.value = label("–", "Stat")
        self.sub = label("", "Faint", wrap=True)
        self.add(label(caption, "Caption"), self.value, self.sub)
        self.body.addStretch(1)

    def set(self, value, sub=""):
        self.value.setText(value)
        self.sub.setText(sub)


class Badge(QLabel):
    def __init__(self, text="", kind="info", parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.setAlignment(Qt.AlignCenter)
        self.set(text, kind)

    def set(self, text, kind):
        self.setText(text)
        self.setProperty("badge", kind)
        self.style().unpolish(self)
        self.style().polish(self)


class ToggleSwitch(QAbstractButton):
    def __init__(self, checked=False, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(40, 22)
        self._offset = 1.0 if checked else 0.0
        self._anim = QPropertyAnimation(self, b"offset", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.toggled.connect(self._animate)

    def _animate(self, on):
        self._anim.stop()
        self._anim.setStartValue(self._offset)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def setChecked(self, on):
        super().setChecked(on)
        if not self._anim_running():
            self._offset = 1.0 if on else 0.0
            self.update()

    def _anim_running(self):
        return hasattr(self, "_anim") and self._anim.state() == QPropertyAnimation.Running

    def get_offset(self):
        return self._offset

    def set_offset(self, value):
        self._offset = value
        self.update()

    offset = Property(float, get_offset, set_offset)

    def paintEvent(self, _event):
        p = palette()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        off, on = QColor(p["surface3"]), QColor(p["text"])
        painter.setRenderHint(QPainter.Antialiasing, False)
        t = self._offset
        track = QColor(int(off.red() + (on.red() - off.red()) * t), int(off.green() + (on.green() - off.green()) * t),
                       int(off.blue() + (on.blue() - off.blue()) * t))
        if not self.isEnabled():
            track.setAlpha(90)
        painter.setPen(Qt.NoPen)
        painter.setBrush(track)
        painter.drawRect(QRectF(0, 0, self.width(), self.height()))
        if t < 0.5:                           # off: outline the track so it reads as a switch, not a dim square
            edge = QColor(p["muted"])
            edge.setAlpha(160 if self.isEnabled() else 70)
            painter.setPen(QPen(edge, 1))
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1))
            painter.setPen(Qt.NoPen)
        knob = QColor(p["muted"] if self._offset < 0.5 else p["bg"])
        if not self.isEnabled():
            knob.setAlpha(150)
        painter.setBrush(knob)
        x = 3 + t * (self.width() - 22)       # 3 px of track on both sides of the knob
        painter.drawRect(QRectF(x, 3, 16, 16))
        paint_focus(self, painter)

    def sizeHint(self):
        return QSize(40, 22)


class Segmented(QFrame):
    changed = Signal(str)

    def __init__(self, options, value=None, parent=None):
        super().__init__(parent)
        self.setObjectName("Segmented")
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons = {}
        row = hbox(spacing=0, margins=(0, 0, 0, 0))
        for key, text in options:
            b = QPushButton()
            b.setText(text)
            b.setObjectName("Segment")
            b.setFont(button_font(9.5))
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            self.group.addButton(b)
            self.buttons[key] = b
            b.clicked.connect(lambda _=False, k=key: self.changed.emit(k))
            row.addWidget(b)
        self.setLayout(row)
        self.set_value(value or options[0][0])
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)

    def set_value(self, key):
        if key in self.buttons:
            self.buttons[key].setChecked(True)

    def set_text(self, key, text):
        if key in self.buttons and self.buttons[key].text() != tr(text):
            self.buttons[key].setText(text)

    def value(self):
        for key, b in self.buttons.items():
            if b.isChecked():
                return key
        return None


class SettingsGroup(Card):
    """A card of rows: title + description on the left, a control on the right."""

    def __init__(self, title=None, subtitle=None, parent=None):
        super().__init__(padding=0, spacing=0, parent=parent)
        self._rows = 0
        if title:
            head = vbox(label(title, "H2"), spacing=2, margins=(20, 16, 20, 12))
            if subtitle:
                head.addWidget(label(subtitle, "Muted", wrap=True))
            self.body.addLayout(head)
            self.body.addWidget(divider())

    def add_row(self, title, description, control=None, icon_name=None):
        if self._rows:
            self.body.addWidget(divider())
        self._rows += 1
        row = QWidget()
        row.setObjectName("Transparent")
        layout = hbox(spacing=14, margins=(20, 14, 20, 14))
        if icon_name:
            ic = QLabel()
            ic.setPixmap(icons.pixmap(icon_name, palette()["muted"], 18))
            ic.setFixedWidth(22)
            ic.setAlignment((Qt.AlignTop if description else Qt.AlignVCenter) | Qt.AlignHCenter)
            layout.addWidget(ic)
        text = vbox(label(title, "H3"), spacing=2)
        if isinstance(description, QWidget):
            text.addWidget(description)
        elif description:
            text.addWidget(BriefLabel(description))
        from .responsive import Reflow
        body = Reflow(breakpoint=620, spacing=12)       # control drops under the text on narrow windows
        body.add(text, 1)
        if isinstance(control, QWidget):
            control.setAccessibleName(title)                 # screen readers announce the row title
            if description and isinstance(description, str):
                control.setAccessibleDescription(description)
        if control is not None:
            body.add(control, 0, Qt.AlignVCenter | Qt.AlignLeft) if isinstance(control, QWidget) else body.add(control)
        layout.addWidget(body, 1)
        row.setLayout(layout)
        self.body.addWidget(row)
        return row


def stretch_factor(native, width, height):
    """How many times wider players look at width × height on this screen, or None when it can't be known."""
    if not native or not width or not height or not native.height:
        return None
    return (native.width / native.height) / (width / height)


def draw_figure(painter, cx, top, height, factor, color):
    """A plain standing figure (our own shapes), `factor` times wider than normal around the centre line `cx`."""
    u = height / 60.0                                      # designed on a 60 px tall grid, about 26 px wide
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    painter.translate(cx, top)
    painter.scale(u * factor, u)
    painter.setPen(Qt.NoPen)
    painter.setBrush(color)
    path = QPainterPath()
    path.setFillRule(Qt.WindingFill)
    path.addEllipse(QRectF(-5, 0, 10, 11))                 # head
    path.addRoundedRect(QRectF(-9, 13, 18, 22), 3, 3)      # torso
    path.addRoundedRect(QRectF(-13, 14, 5, 22), 2, 2)      # arms
    path.addRoundedRect(QRectF(8, 14, 5, 22), 2, 2)
    path.addRoundedRect(QRectF(-8, 33, 7, 27), 2, 2)       # legs
    path.addRoundedRect(QRectF(1, 33, 7, 27), 2, 2)
    painter.drawPath(path)
    painter.restore()


class ResolutionTile(QAbstractButton):
    """A clickable card showing one stretched resolution, how wide players look at it and whether the display
    offers it. `factor` (how many times wider than normal) draws the figure; None draws no figure."""

    HEIGHT = 122

    def __init__(self, title, subtitle, note="", parent=None):
        super().__init__(parent)
        self.title, self.subtitle, self.note = title, subtitle, note
        self.available = None
        self.factor = None
        self.tested = False                 # the player saw this size fill the screen (Test stretch)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.compact = False                # a small window: all five sizes in one row, without scrolling
        self.setMinimumSize(170, self.HEIGHT)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAccessibleName(f"{title}, {subtitle}")

    COMPACT = 100

    def set_compact(self, on):
        if on != self.compact:
            self.compact = on
            self.setMinimumSize(*((132, self.COMPACT) if on else (170, self.HEIGHT)))
            self.updateGeometry()
            self.update()

    def _state_text(self):
        if self.compact:                    # half the width: the short words
            return "Tested" if self.tested else "Ready" if self.available else "With Play"
        return "Tested, fills your screen" if self.tested else "Ready" if self.available else "Set up when you Play"

    def set_available(self, available):
        self.available = available
        self.update()

    def set_tested(self, tested):
        if tested != self.tested:
            self.tested = tested
            self.update()

    def set_factor(self, factor):
        if factor != self.factor:
            self.factor = factor
            self.update()

    def sizeHint(self):
        return QSize(140, self.COMPACT) if self.compact else QSize(180, self.HEIGHT)

    def paintEvent(self, _event):
        p = palette()
        painter = QPainter(self)
        rect = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        checked, hover = self.isChecked(), self.underMouse()
        # VALORANT-style selection: the chosen option becomes a solid off-white panel with dark text
        bg = QColor(p["text"]) if checked else QColor(p["surface2"] if not hover else p["surface3"])
        painter.setBrush(bg)
        painter.setPen(QColor(p["text"] if checked else (p["border_strong"] if hover else p["border"])))
        painter.drawRect(rect)
        if checked:
            painter.fillRect(QRectF(0, 0, self.width(), 4), QColor(p["accent"]))
        ink, sub = (QColor(p["bg"]), QColor(p["bg"])) if checked else (QColor(p["text"]), QColor(p["muted"]))
        if checked:
            sub.setAlpha(170)

        painter.setPen(ink)
        f = display_font("H2")
        f.setPointSizeF(15)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 0.8)
        painter.setFont(f)
        left, top = (11, 7) if self.compact else (14, 12)
        painter.drawText(QRectF(left, top, rect.width() - 2 * left, 24), Qt.AlignLeft | Qt.AlignVCenter, self.title)
        f = QFont(self.font())
        f.setPointSizeF(9.5)
        painter.setFont(f)
        painter.setPen(sub)
        for i, line in enumerate(self.subtitle.split(" · ")[:2]):       # "1.33× wider" / "Classic 4:3"
            painter.drawText(QRectF(left, top + 24 + i * (18 if self.compact else 19), rect.width() - 2 * left, 18),
                             Qt.AlignLeft | Qt.AlignVCenter, line)
        if self.factor:
            fig_h, cx, y = (46, self.width() - 26, 40) if self.compact else (62, self.width() - 38, 18)
            draw_figure(painter, cx, y, fig_h, min(self.factor, 2.0), QColor(p["accent"]) if checked else ink)

        if self.available is not None:
            if checked:
                color = QColor(("#086750" if p["dark"] else "#3ee0b9") if self.available else
                               ("#5b6470" if p["dark"] else "#b9b0a2"))
            else:
                color = QColor(p["success"] if self.available else p["faint"])
            painter.setPen(Qt.NoPen)
            painter.setBrush(color)
            low = 18 if self.compact else 23
            painter.drawRect(QRectF(left, self.height() - low, 6, 6))
            painter.setPen(color)
            painter.drawText(QRectF(left + 13, self.height() - low - 6, rect.width() - left - 26, 18),
                             Qt.AlignLeft | Qt.AlignVCenter, self._state_text())
        paint_focus(self, painter)


class CheckRow(QWidget):
    """Icon + title + detail line, used for the 'ready to play' checklist."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Transparent")
        self.icon = QLabel()
        self.icon.setFixedSize(22, 22)
        self.title = label("", "H3")
        self.detail = BriefLabel("", "Faint")
        self.setLayout(hbox(self.icon, vbox(self.title, self.detail, spacing=1), spacing=12))

    def set(self, title, ok, detail, auto=False):
        p = palette()
        name, color = ("check-circle", p["success"]) if ok is True else ("info", p["info"]) if auto else (
            ("x-circle", p["danger"]) if ok is False else ("alert", p["warning"]))
        self.icon.setPixmap(icons.pixmap(name, color, 20))
        self.title.setText(title)
        self.detail.setText(detail)


class Toast(QFrame):
    """Small notification that slides in at the bottom-right of its parent and fades away."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("Toast")
        self.icon = QLabel()
        self.text = label("", wrap=True)
        self.text.setMaximumWidth(360)
        self.setLayout(hbox(self.icon, self.text, spacing=10, margins=(14, 12, 16, 12)))
        self.effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.effect)
        self.fade = QPropertyAnimation(self.effect, b"opacity", self)
        self.fade.setDuration(220)
        self.fade.finished.connect(self._after_fade)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._hide)
        self.queue = []              # messages waiting their turn (one click can say three things at once)
        self._shown_at = 0.0
        self.hide()

    MIN_SHOW_S = 2.2                 # a message stays at least this long before the next one replaces it

    def show_message(self, level, text):
        import time
        now = time.monotonic()
        if self.isVisible() and self.timer.isActive() and now - self._shown_at < self.MIN_SHOW_S:
            if (level, text) not in self.queue:
                self.queue = (self.queue + [(level, text)])[-4:]
            QTimer.singleShot(int((self.MIN_SHOW_S - (now - self._shown_at)) * 1000) + 50, self._next)
            return
        self._show(level, text, now)

    def _next(self):
        import time
        if self.queue and (not self.timer.isActive() or time.monotonic() - self._shown_at >= self.MIN_SHOW_S):
            level, text = self.queue.pop(0)
            self._show(level, text, time.monotonic())

    def _show(self, level, text, now):
        self._shown_at = now
        p = palette()
        name, color = {"success": ("check-circle", p["success"]), "warning": ("alert", p["warning"]),
                       "error": ("x-circle", p["danger"])}.get(level, ("info", p["info"]))
        self.icon.setPixmap(icons.pixmap(name, color, 20))
        self.text.setText(text)
        start = self.effect.opacity() if self.isVisible() else 0.0
        self.adjustSize()
        self.reposition()
        self.show()
        self.raise_()
        self.fade.stop()
        self.fade.setStartValue(start)
        self.fade.setEndValue(1.0)
        self.fade.start()
        self.timer.start(4500 if level in ("warning", "error") else 3200)

    def reposition(self):
        parent = self.parentWidget()
        if parent:
            self.move(QPoint(parent.width() - self.width() - 24, parent.height() - self.height() - 52))

    def _hide(self):
        self.fade.stop()
        self.fade.setStartValue(self.effect.opacity())
        self.fade.setEndValue(0.0)
        self.fade.start()

    def _after_fade(self):
        if self.fade.endValue() == 0.0:
            self.hide()
            if self.queue:
                self._next()


def rounded(pixmap, radius):
    out = QPixmap(pixmap.size())
    out.setDevicePixelRatio(pixmap.devicePixelRatio())
    out.fill(Qt.transparent)
    painter = QPainter(out)
    painter.setRenderHint(QPainter.Antialiasing)
    path = QPainterPath()
    w, h = pixmap.width() / pixmap.devicePixelRatio(), pixmap.height() / pixmap.devicePixelRatio()
    path.addRoundedRect(QRectF(0, 0, w, h), radius, radius)
    painter.setClipPath(path)
    painter.drawPixmap(0, 0, pixmap)
    painter.end()
    return out


def game_has_icon(info):
    return info is not None and bool(info.icon or info.extra.get("exe_for_icon"))


def game_pixmap(game, info, size):
    """The game's own icon from its install (never bundled), or a neutral placeholder."""
    dpr = 2.0
    pm = None
    if info is not None and info.icon:
        ic = QIcon(str(info.icon))
        if not ic.isNull():
            pm = ic.pixmap(QSize(size, size), dpr)
    if (pm is None or pm.isNull()) and info is not None and info.extra.get("exe_for_icon"):
        pm = QFileIconProvider().icon(QFileInfo(str(info.extra["exe_for_icon"]))).pixmap(QSize(size, size), dpr)
    if pm is None or pm.isNull():
        p = palette()
        pm = QPixmap(int(size * dpr), int(size * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(QColor(p["surface3"]))
        painter = QPainter(pm)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.drawPixmap(int(size * 0.25), int(size * 0.25), icons.pixmap("gamepad", p["muted"], int(size * 0.5)))
        painter.end()
    return rounded(pm, size * 0.22)
