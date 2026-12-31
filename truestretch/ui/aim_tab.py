"""Your accounts, on VALORANT › Game setup: every account by name, whether it gets stretched, and its sensitivity, scoped
multiplier, crosshair and 3D sound side by side with what differs. Below it the same aim in other games. How an account aims
is only read (truestretch/aim.py)."""

from dataclasses import astuple, dataclass
from datetime import datetime

from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QDoubleValidator, QGuiApplication, QPainter
from PySide6.QtWidgets import QComboBox, QLineEdit, QSpinBox, QWidget

from .. import aim, mouse, riotsettings
from ..language import Done
from .base_page import quiet
from .responsive import Reflow
from .theme import palette
from .widgets import Badge, Card, CheckRow, ToggleSwitch, button, clear_layout, divider, hbox, label, vbox

TILE = 76
LEVELS = {"ok": True, "warning": None, "info": None}


class CrosshairPreview(QWidget):
    """The account's crosshair as the game draws it while standing still, enlarged, on a dark tile (the same in
    both themes: a crosshair is made to be seen against the game, not against a white page)."""

    def __init__(self, crosshair=None, size=TILE):
        super().__init__()
        self.crosshair = crosshair
        self.zoom = None                # set by the list so every account is drawn at the same enlargement
        self.setFixedSize(size, size)
        self.setAccessibleName("Crosshair preview")

    def sizeHint(self):
        return QSize(self.width(), self.height())

    def scale(self):
        c = self.crosshair
        reach = max(c.extent(), 1.0) if c else 1.0
        return max(1.0, min(4.0, (self.width() / 2 - 7) / reach))

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#1f2c38"))
        painter.drawRect(self.rect())
        c = self.crosshair
        if c is None or c.hidden:
            painter.setPen(QColor("#7d8b97"))
            painter.drawText(self.rect(), Qt.AlignCenter, "Hidden" if c else "?")
            return
        painter.translate(self.width() / 2, self.height() / 2)
        k = self.zoom or self.scale()
        for rect, opacity in self.rects(c, k):
            if c.outline and c.outline_opacity > 0.01:
                o = c.outline_thickness * k
                painter.setBrush(QColor(0, 0, 0, int(255 * min(1.0, c.outline_opacity) * min(1.0, opacity))))
                painter.drawRect(rect.adjusted(-o, -o, o, o))
        for rect, opacity in self.rects(c, k):
            painter.setBrush(QColor(*c.color, int(255 * max(0.0, min(1.0, opacity)))))
            painter.drawRect(rect)

    @staticmethod
    def rects(c, k):
        """(rectangle around the centre, opacity) for the dot and every visible arm, already scaled."""
        out = []
        for lines in (c.outer, c.inner):
            if not c._lines(lines):
                continue
            t, off = lines.thickness * k, lines.offset * k
            if lines.length > 0:
                w = lines.length * k
                out += [(QRectF(off, -t / 2, w, t), lines.opacity), (QRectF(-off - w, -t / 2, w, t), lines.opacity)]
            if lines.length_vertical > 0:
                h = lines.length_vertical * k
                out += [(QRectF(-t / 2, off, t, h), lines.opacity), (QRectF(-t / 2, -off - h, t, h), lines.opacity)]
        if c.dot and c.dot_size > 0:
            d = c.dot_size * k
            out.append((QRectF(-d / 2, -d / 2, d, d), c.dot_opacity))
        return out


def _tip(widget, text):
    widget.setToolTip(text)
    return widget


def _stat(caption, value, sub="", width=150):
    box = QWidget()
    box.setObjectName("Transparent")
    box.setMinimumWidth(width)
    big = label(value, "H2")
    box.setLayout(vbox(label(caption, "Caption"), big, label(sub, "Faint"), spacing=1))
    box.value = big
    return box


@dataclass
class Account:
    """What the list says about an account besides how it aims."""
    key: str
    named: bool = True          # the player gave it a name
    used: bool = True           # it gets stretched
    state: str = "ready"        # its settings file: "ready", "bars" (not set up) or "fresh" (deleted, written with Play)
    mine: bool = True           # someone else's account isn't compared
    played: datetime = None
    locked: bool = False


STATES = {"ready": "Ready", "bars": "With Play", "fresh": "New file with Play"}


def when_words(when, now=None):
    """ "Played today, 15:41", "Played yesterday, 21:07", "Played 12 Dec"; "" when it isn't known. """
    if when is None or when.year < 2020:
        return ""
    now = now or datetime.now()
    days = (now.date() - when.date()).days
    if days in (0, 1):
        return f"Played {'today' if days == 0 else 'yesterday'}, {when:%H:%M}"
    return "Played " + (when.strftime("%d %b") if days < 300 else when.strftime("%d %b %Y"))


class AccountRow(QWidget):
    """One account: crosshair, name, when it played, sensitivity with the turn distance, scoped multiplier, 3D sound and
    the switch that stretches it."""

    def __init__(self, a, dpi, ref=None, rename=None, account=None, say_state=False):
        super().__init__()
        self.setObjectName("Transparent")
        self.aim, self.account = a, account or Account(a.key)
        acc = self.account
        odd = palette()["warning"]      # a value that differs from the account you played last stands out
        self.preview = CrosshairPreview(a.crosshair)
        ch = a.crosshair
        if not a.found:
            ch_line = "Shows up after this account plays on this PC"
        elif ch is None:
            ch_line = "VALORANT's standard crosshair"
        else:
            ch_line = f"Crosshair: {ch.name}" if ch.name else "Crosshair"
            if a.profiles > 1:
                ch_line += f"  ·  {a.profiles} saved"
        self.preview.setToolTip(ch_line)
        self.title = label(Done(a.name) if acc.named else a.name, "H3")          # the player's own name for it
        self._rename = rename
        self.name_edit = QLineEdit(a.name if acc.named else "")
        self.name_edit.setPlaceholderText("Its name")
        self.name_edit.setMaxLength(40)
        self.name_edit.setAccessibleName("Account name")
        self.name_edit.hide()
        self.name_edit.editingFinished.connect(self._name_done)          # Enter, or a click somewhere else
        self.btn_name = button("" if acc.named else "Name it", "edit", "Ghost", self.edit_name,
                               "Give this account your own name")
        self.btn_name.setAccessibleName(f"Rename {a.name}")
        if acc.named:
            self.btn_name.setFixedWidth(32)
        self.btn_name.setVisible(rename is not None)
        head = hbox(self.title, self.name_edit, self.btn_name, spacing=8)
        head.addStretch(1)
        played = "Signed in last" if a.last_signed_in else ""
        self.crosshair_line = label("  ·  ".join(x for x in (when_words(acc.played) or ch_line, played,
                                                            "File locked" if acc.locked else "") if x), "Faint", wrap=True)
        self.btn_mine = button("It's mine", "user", "Subtle", None, "Compare this account with yours again")
        self.btn_mine.setVisible(not acc.mine)
        cm = aim.turn_cm(a.sens, dpi)
        self.sens = _stat("Sensitivity", aim.fmt(a.sens) if a.sens else "Game default",
                          f"{aim.fmt(cm, 1)} cm full turn" if cm else "not changed in game", 128)
        scoped = " / ".join(dict.fromkeys(f"×{aim.fmt(v, 2)}" for v in (a.ads, a.zoomed) if v)) or "Game default"
        self.scoped = _stat("Scoped", scoped, "ADS / scoped" if a.ads and a.zoomed and
                            not aim.same(a.ads, a.zoomed) else "multiplier", 104)
        self.sound = _stat("3D sound", {True: "On", False: "Off"}.get(a.hrtf, "Game default"), "HRTF", 98)
        self.differs = []
        if ref is not None and ref is not a and a.sens and ref.sens and acc.mine:
            if not aim.same(a.sens, ref.sens):
                self.differs.append(self.sens)
            elif not aim.same(a.zoomed, ref.zoomed):
                self.differs.append(self.scoped)
            if a.hrtf is not None and ref.hrtf is not None and a.hrtf != ref.hrtf:
                self.differs.append(self.sound)
        for box in self.differs:
            box.value.setStyleSheet(f"color:{odd};")
        self.used = ToggleSwitch(acc.used)
        self.used.setAccessibleName(f"Stretch {a.name}")
        self.used.setToolTip("Stretched when you play with this account" if acc.used else
                             "This account stays normal, with VALORANT's own settings")
        # said only where an account differs from the others; the same word on every row says nothing
        self.state = label(STATES.get(acc.state, "") if acc.used and say_state else "" if acc.used else "Stays normal", "Faint")
        stretch = QWidget()
        stretch.setObjectName("Transparent")
        stretch.setMinimumWidth(96)
        stretch.setLayout(vbox(label("Stretched", "Caption"), self.used, self.state, spacing=3))
        text = vbox(None, head, self.crosshair_line, hbox(self.btn_mine, None), None, spacing=3)
        self.setLayout(hbox(self.preview, text, self.sens, self.scoped, self.sound, stretch, spacing=16,
                            margins=(0, 12, 0, 12)))
        self.layout().setStretch(1, 1)
        self.layout().setAlignment(self.preview, Qt.AlignVCenter)
        if not acc.mine:
            for box in (self.sens, self.scoped, self.sound):
                box.setEnabled(False)
                box.value.setStyleSheet(f"color:{palette()['faint']};")

    def editing(self):
        return not self.name_edit.isHidden()

    def edit_name(self):
        self.title.hide()
        self.btn_name.hide()
        self.name_edit.show()
        self.name_edit.setFocus()
        self.name_edit.selectAll()

    def _name_done(self):
        if self.name_edit.isHidden():                   # Enter also takes the focus away: only the first one counts
            return
        self.name_edit.hide()
        self.title.show()
        self.btn_name.show()
        name = " ".join(self.name_edit.text().split())
        if self._rename and name != (self.aim.name if self.account.named else ""):
            self._rename(self.aim.key, name)


class AimTab(QWidget):
    def __init__(self, engine, gid, window):
        super().__init__()
        self.setObjectName("Transparent")
        self.engine, self.gid, self.window = engine, gid, window
        self.aims, self.rows, self._key, self._demo, self._touched = [], [], None, False, False
        self.accounts, self.new_ones = {}, None         # {key: Account}; are accounts that sign in later stretched?
        layout = vbox(spacing=16, margins=(0, 0, 0, 0))
        self.setLayout(layout)

        self.state = Badge("", "info")
        intro = label("Which accounts get stretched, and whether they all aim the same.", "Muted", wrap=True)
        intro.setToolTip("Your muscle memory only works when every account aims the same. TrueStretch reads the aim "
                         "settings VALORANT keeps for each account (read-only) and compares them. They are changed in "
                         "the game, and what you see is from the last time each account played on this PC.\n\nFair "
                         "play: nothing changes the game, its files or Vanguard.")
        self.findings = vbox(spacing=10)
        self.mouse_rate = label("", "Muted")
        self.btn_mouse = button("Check my mouse", "pulse", None, self.check_mouse,
                                "Measure how often your mouse reports to the PC (polling rate) and get the matching "
                                "VALORANT setting.")
        self.dpi = QSpinBox()
        self.dpi.setRange(aim.MIN_DPI, aim.MAX_DPI)
        self.dpi.setSingleStep(50)
        self.dpi.setFixedWidth(104)
        self.dpi.setAccessibleName("Mouse DPI")
        self.dpi.setToolTip("Printed on the mouse's box or shown in its software. 800 is the most common.")
        self.dpi.valueChanged.connect(self._dpi_changed)
        self.dpi_box = QWidget()
        self.dpi_box.setObjectName("Transparent")
        self.dpi_box.setLayout(hbox(label("Mouse DPI", "Muted"), self.dpi, spacing=8))
        self.list = vbox(spacing=0)
        # accounts that sign in later: one quiet line under the list
        self.new_toggle = ToggleSwitch()
        self.new_toggle.setAccessibleName("Stretch new accounts")
        self.new_toggle.toggled.connect(lambda on: self._use("_default", on))
        self.new_row = QWidget()
        self.new_row.setObjectName("Transparent")
        self.new_row.setLayout(vbox(divider(), hbox(vbox(label("New accounts", "H3"), label("Stretched from their first game on this PC.", "Faint"),
                                         spacing=1), None, self.new_toggle, spacing=12, margins=(0, 12, 56, 2)), spacing=0))
        head = Reflow(breakpoint=700, spacing=10)
        head.add(hbox(label("Your accounts", "H1"), self.state, None, spacing=12), 1)
        head.add(hbox(self.dpi_box, self.mouse_rate, self.btn_mouse, spacing=12))
        self.accounts_card = Card().add(head, intro, self.findings, self.list, self.new_row)
        layout.addWidget(self.accounts_card)

        self.source = QComboBox()
        for key, name, _ in aim.GAMES:
            self.source.addItem(name, key)
        self.source.setAccessibleName("Game the sensitivity comes from")
        self.source.currentIndexChanged.connect(lambda _i: self._convert(touched=True))
        self.value = QLineEdit()
        self.value.setFixedWidth(96)
        self.value.setValidator(QDoubleValidator(0.001, 1000.0, 4, self.value))
        self.value.setAccessibleName("Sensitivity to convert")
        self.value.textEdited.connect(lambda _t: self._convert(touched=True))
        self.results = vbox(spacing=0)
        self.turn_line = label("", "Faint", wrap=True)
        # Folded (3.7.5): most players open this tab for their accounts, not for another game's number.
        self.convert_toggle = button("Show", None, "Subtle", self._toggle_converter)
        self.converter = QWidget()
        self.converter.setObjectName("Transparent")
        self.converter.setLayout(vbox(hbox(self.source, self.value, None, spacing=10), self.results, self.turn_line,
                                      spacing=10))
        self.converter.setVisible(False)
        layout.addWidget(Card().add(
            hbox(label("Same aim in other games", "H2"), None, self.convert_toggle, spacing=8),
            _tip(label("Your sensitivity for Counter-Strike 2, Apex Legends and Overwatch 2.", "Muted", wrap=True),
                 "Type a sensitivity from any of these games to get the same turn in the others. It starts with the "
                 "account that signed in last."),
            self.converter))

    # ---- data -------------------------------------------------------------------------------------------------

    def set_demo(self, aims, accounts=None):
        """Example accounts for screenshots and tests (nothing is read from the PC)."""
        self._demo, self.aims, self._key = True, list(aims), None
        self.accounts = {a.key: (accounts or {}).get(a.key) or Account(a.key) for a in self.aims}
        self.new_ones = True if aims else None
        self.refresh()

    def _load(self):
        aims, gs = [], self.engine.gs(self.gid)
        off, others, names = set(gs.get("excluded", [])), set(gs.get("not_mine", [])), gs.get("nicknames", {})
        self.accounts, self.new_ones = {}, None
        for t in self.engine.targets(self.gid):
            if t.is_default:
                self.new_ones = t.key not in off
                continue
            state = "fresh" if not t.path.exists() else "ready" if t.stretched else "bars"
            self.accounts[t.key] = Account(t.key, bool(names.get(t.key)), t.key not in off, state, t.key not in others,
                                           t.last_used, t.read_only)
            aims.append(aim.read(riotsettings.riot_settings_path(t.path), key=t.key,
                                 name=self.engine.target_name(self.gid, t), last_signed_in=t.last_signed_in))
        return aims

    def rename(self, key, name):
        """Saved in the settings and used everywhere the account is shown; empty brings VALORANT's ID back."""
        default = next((self.engine.usual_name(self.gid, t) for t in self.engine.targets(self.gid) if t.key == key), "")
        # After the event that ended the editing: saving refreshes the tab and replaces the row it came from.
        QTimer.singleShot(0, lambda: self.engine.rename_account(self.gid, key, name, default))

    def _use(self, key, on):
        """The switch of an account (or of the ones that sign in later). After the click: saving fills the list again."""
        if not self._demo:
            QTimer.singleShot(0, lambda: self.engine.set_account_used(self.gid, key, on))

    def set_mine(self, key, mine):
        if self._demo:
            self.accounts[key].mine = mine
            self._key = None
            self.refresh()
        else:
            QTimer.singleShot(0, lambda: self.engine.set_account_mine(self.gid, key, mine))

    def compared(self):
        """The player's own accounts: someone else's is meant to be different."""
        return [a for a in self.aims if a.key not in self.accounts or self.accounts[a.key].mine]

    def mouse_hz(self):
        try:
            return int(self.engine.gs(self.gid).get("mouse_hz") or 0)
        except (TypeError, ValueError):
            return 0

    def check_mouse(self):
        from .mouse_dialog import MouseCheckDialog
        dialog = MouseCheckDialog(self.window, self.engine, self.gid,
                                  [a.raw_buffer for a in self.aims if a.found])
        self.mouse_dialog = dialog
        dialog.finished.connect(lambda _code: self.refresh())
        dialog.open()
        return dialog

    def current_dpi(self):
        return aim.clamp_dpi(self.engine.gs(self.gid).get("mouse_dpi", aim.DEFAULT_DPI))

    def _dpi_changed(self, value):
        self.engine.gs(self.gid)["mouse_dpi"] = aim.clamp_dpi(value)
        self.engine.save()                      # → refresh through the engine's changed signal
        self.refresh()

    # ---- drawing ----------------------------------------------------------------------------------------------

    def refresh(self):
        if any(r.editing() for r in self.rows):         # never pull the list away from under a name being typed
            return
        if not self._demo:
            self.aims = self._load()
        dpi = self.current_dpi()
        with quiet(self.dpi):
            if not self.dpi.hasFocus() or self.dpi.value() != dpi:
                self.dpi.setValue(dpi)
        hz = self.mouse_hz()
        self.mouse_rate.setText(f"Mouse: {hz} Hz" if hz else "")
        self.mouse_rate.setVisible(bool(hz))
        self.btn_mouse.setText("Check again" if hz else "Check my mouse")
        with quiet(self.new_toggle):
            self.new_toggle.setChecked(bool(self.new_ones))
        self.new_row.setVisible(self.new_ones is not None and bool(self.aims))
        self.dpi_box.setVisible(bool(self.aims))
        key = (dpi, hz, datetime.now().date(), tuple(astuple(self.accounts[a.key]) for a in self.aims if a.key in self.accounts), tuple((a.key, a.raw_buffer, a.name, a.sens, a.ads, a.zoomed, a.hrtf, a.found, a.last_signed_in, a.profiles,
                           a.crosshair.shape() if a.crosshair else None, a.crosshair.name if a.crosshair else "")
                          for a in self.aims))
        if key == self._key:
            return
        self._key = key
        self._fill_findings(dpi)
        self._fill_accounts(dpi)
        if not self._touched:
            ref = aim.reference(self.compared())
            with quiet(self.source, self.value):
                self.source.setCurrentIndex(0)
                self.value.setText(aim.fmt(ref.sens) if ref else "")
        self._convert()

    def _fill_findings(self, dpi):
        clear_layout(self.findings)
        mine = self.compared()
        known = [a for a in mine if a.sens]
        found = aim.findings(mine, dpi)
        warnings = [f for f in found if f.level == "warning"]
        if not self.aims:
            self.state.set("No accounts yet", "info")
            self.findings.addWidget(label("Nothing to compare yet. Sign in to VALORANT once on this PC — your "
                                          "accounts appear here by themselves.", "Muted", wrap=True))
        elif not known:
            self.state.set("Nothing changed in game", "info")
            self.findings.addWidget(label("No account has changed its sensitivity in the game yet, so VALORANT's "
                                          "own default applies everywhere.", "Muted", wrap=True))
        elif len(known) == 1:
            self.state.set("One account", "info")
            a = known[0]
            cm = aim.turn_cm(a.sens, dpi)
            self.findings.addWidget(label(f"{a.name} plays at sensitivity {aim.fmt(a.sens)} — a full turn is "
                                          f"{aim.fmt(cm, 1)} cm of mouse movement at {dpi} DPI. When a second "
                                          "account plays on this PC, TrueStretch compares them here.", "Muted",
                                          wrap=True))
        elif warnings:
            self.state.set(f"{len(warnings)} difference{'s' if len(warnings) != 1 else ''}", "warning")
        else:
            self.state.set("All aim the same", "success")
        tip = mouse.account_advice(self.mouse_hz(), mine)
        if tip:
            found = found + [tip]
        offered = set()
        for f in found:
            row = CheckRow()
            row.set(f.title, LEVELS[f.level], f.text, auto=f.level == "info")
            key = getattr(f, "key", "")                 # the mouse advice is about no account
            if key in self.accounts and key not in offered:         # a brother's account is meant to be different
                offered.add(key)
                row.layout().setStretch(1, 1)
                row.layout().addWidget(button("Not my account", "user", "Ghost", lambda _=False, k=key: self.set_mine(k, False),
                                              "Someone else plays with it: don't compare it with yours any more"))
            self.findings.addWidget(row)

    def _fill_accounts(self, dpi):
        clear_layout(self.list)
        self.rows = []
        ref = aim.reference(self.compared())
        states = {a.state for a in self.accounts.values() if a.used}
        for a in self.aims:
            self.list.addWidget(divider())
            row = AccountRow(a, dpi, ref, self.rename, self.accounts.get(a.key), len(states) > 1)
            row.used.toggled.connect(lambda on, k=a.key: self._use(k, on))
            row.btn_mine.clicked.connect(lambda _=False, k=a.key: self.set_mine(k, True))
            self.rows.append(row)
            self.list.addWidget(row)
        drawn = [r.preview for r in self.rows if r.preview.crosshair and not r.preview.crosshair.hidden]
        zoom = min((p.scale() for p in drawn), default=None)
        for preview in drawn:
            preview.zoom = zoom

    # ---- converter --------------------------------------------------------------------------------------------

    def _toggle_converter(self):
        show = self.converter.isHidden()
        self.converter.setVisible(show)
        self.convert_toggle.setText("Hide" if show else "Show")
        page = self.window.pages.get(f"game:{self.gid}") if hasattr(self.window, "pages") else None
        if page is not None:
            page.settle()

    def typed(self):
        try:
            value = float(self.value.text().replace(",", "."))
        except ValueError:
            return None
        return value if value > 0 else None

    def conversions(self):
        """[(game key, game name, text)] for every game except the one typed in."""
        source, value = self.source.currentData(), self.typed()
        out = []
        for key, name, _ in aim.GAMES:
            if key != source:
                converted = aim.convert(value, source, key)
                out.append((key, name, aim.fmt(converted, 3) if converted else "–"))
        return out

    def _convert(self, touched=False):
        self._touched = self._touched or touched
        clear_layout(self.results)
        self.copy_buttons = {}
        for key, name, text in self.conversions():
            copy = button("Copy", "copy", "Ghost", lambda _checked=False, t=text, n=name: self._copy(t, n),
                          f"Copy the {name} sensitivity")
            copy.setEnabled(text != "–")
            self.copy_buttons[key] = copy
            value = label(text, "H2", selectable=True)
            value.setMinimumWidth(90)
            row = QWidget()
            row.setObjectName("Transparent")
            row.setLayout(hbox(label(name, "H3"), None, value, copy, spacing=12, margins=(0, 8, 0, 8)))
            self.results.addWidget(divider())
            self.results.addWidget(row)
        value, dpi, source = self.typed(), self.current_dpi(), self.source.currentData()
        cm = aim.turn_cm(value, dpi, source) if value else None
        extra = f" (eDPI {aim.fmt(aim.edpi(value, dpi), 0)})" if cm and source == "valorant" else ""
        self.turn_line.setText(f"At {dpi} DPI that is {aim.fmt(cm, 1)} cm of mouse movement for a full turn{extra}."
                               if cm else "Type a sensitivity above to see the others.")
        page = self.window.pages.get(f"game:{self.gid}") if hasattr(self.window, "pages") else None
        if page is not None and self.isVisible():
            page.settle()

    def _copy(self, text, name):
        QGuiApplication.clipboard().setText(text)
        self.window.toast.show_message("success", f"{name} sensitivity {text} copied.")
