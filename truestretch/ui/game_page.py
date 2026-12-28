"""The per-game page: what you'll play at (stretch size) first, everything else in tabs below."""

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QComboBox, QDialog, QHeaderView, QLabel,
                               QMessageBox, QScrollArea, QSpinBox, QTabWidget, QTreeWidget, QTreeWidgetItem, QWidget)

from .. import APP_NAME, display, hotkeys
from ..engine import StretchError
from ..guides import open_display_settings
from ..system import open_path
from . import icons
from . import live as live_text
from .base_page import Page, check_again_button, fill_combo, quiet
from .theme import palette
from .responsive import Reflow, ResponsiveGrid
from .aim_tab import AimTab
from .color_tab import ColorTab
from .power_tab import PowerTab
from .screen_strip import ScreenStrip
from .share import ShareDialog, Stretch
from .stretch_view import StretchView
from .widgets import (Badge, BriefLabel, Card, CheckRow, ResolutionTile, Segmented, SettingsGroup, ToggleSwitch, button,
                      divider, game_pixmap, hbox, label, stretch_factor, vbox)

def account_state(target, ticked=True):
    """The account list's "In VALORANT" column in plain words (the raw "1920 × 1080 · stretched" read like a
    contradiction: Fill at the native size is what makes the stretch work)."""
    if not target.path.exists():
        return "Fresh file on next Play"
    if target.stretched:
        return "Ready — fills the screen"
    return "Black bars — Play fixes it" if ticked else "Black bars (not ticked)"


# What players actually run into, with the fix in plain words. Shown in the Troubleshooting window, which opens
# from the Stretch tab and by itself after a Test stretch that didn't fill the screen. {toggle}/{more}/{less} are
# replaced by the hotkeys that work on this PC (hotkeys.label).
PROBLEMS = [
    ("Black bars at the left and right",
     "The graphics driver is keeping the 16:9 shape. TrueStretch sets Full-screen scaling by itself when you press "
     "Play or Test stretch — press Test stretch again. If the bars stay, restart the PC once (some drivers only "
     "pick up the scaling change after a restart), then look in your monitor's own menu for Picture size: Full or "
     "Wide.", "test"),
    ("Black bars at the top and bottom in a match",
     "VALORANT is letterboxing: the desktop switched too early. Press {toggle} twice (native, then stretched "
     "again) once the round has started.", None),
    ("Picture fills the screen but players look normal",
     "The stretch was applied before the match loaded, so VALORANT squeezed it back. Press {toggle} twice in the "
     "round, or leave “Stretch automatically in matches” on so it switches at the right moment.", None),
    ("I want more (or less) stretch",
     "In a match press {more} for more and {less} for less — it switches instantly and remembers your "
     "choice.", None),
    ("Black bars only on the loading screen",
     "Normal — the stretch starts when the map has loaded.", None),
    ("Picture looks blurry",
     "Keep the same height as your screen (1080 on a 1080p screen) — every stretch size here does.", None),
    ("My screen went black after switching",
     "Wait — it switches back by itself after the countdown. You can also press Restore normal.", None),
    ("VALORANT shows an error code (VAN or VAL)",
     "Type it into Performance › My PC › Got an error code? — you get Riot's meaning in plain words and what to try. "
     "The same card shows whether VALORANT closed properly lately.", None),
    ("The hotkeys don't do anything",
     "Another program (often a recording or overlay app) may hold them. TrueStretch already skips keys that are "
     "taken when it starts; to pick others, open Settings → Hotkeys. Automatic stretching in matches keeps working "
     "without the hotkeys.", None),
]


class TroubleshootDialog(QDialog):
    def __init__(self, parent, on_test=None, intro=None):
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} — Troubleshooting")
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setMinimumSize(640, 560)
        body = QWidget()
        body.setObjectName("Transparent")
        rows = vbox(spacing=0)
        for title, text, action in PROBLEMS:
            row = hbox(spacing=14, margins=(0, 12, 0, 12))
            text = text.format(toggle=hotkeys.label("toggle"), more=hotkeys.label("more"),
                               less=hotkeys.label("less"))
            row.addLayout(vbox(label(title, "H3"), label(text, "Muted", wrap=True), spacing=3), 1)
            if action == "test" and on_test:
                row.addWidget(button("Test stretch", "monitor", None, lambda: (self.accept(), on_test())), 0,
                              Qt.AlignVCenter)
            rows.addWidget(divider())
            rows.addLayout(row)
        body.setLayout(rows)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)
        head = vbox(label("Troubleshooting", "H1"), spacing=4)
        if intro:
            head.addWidget(label(intro, "Muted", wrap=True))
        self.setLayout(vbox(head, scroll, hbox(None, button("Close", None, None, self.accept)),
                            spacing=12, margins=(24, 20, 24, 18)))


# What Play stretched does for a check that isn't done yet (Check.auto).
PLAY_DOES = {"monitors": "turns the monitor drivers off", "configs": "sets up the settings files"}
GET_GAME = {"valorant": "https://playvalorant.com/download/"}


def tab_page():
    w = QWidget()
    w.setObjectName("Transparent")
    layout = vbox(spacing=16, margins=(0, 16, 0, 0))
    w.setLayout(layout)
    return w, layout


class FitTabs(QTabWidget):
    """A QTabWidget as tall as its OPEN tab. Qt's own sizes itself to the tallest tab, so the short Stretch and
    Advanced tabs ended in a long empty scroll (Game setup holds three sections)."""

    def _fit(self, hint):
        w = self.currentWidget()
        if w is None:
            return hint
        bar = self.tabBar().sizeHint().height() if self.tabBar().isVisible() else 0
        return QSize(hint.width(), bar + w.sizeHint().height() + 4)

    def sizeHint(self):
        return self._fit(super().sizeHint())

    def heightForWidth(self, width):
        # Wrapped labels make the page lay out height-for-width, and Qt's version takes the tallest tab too.
        w = self.currentWidget()
        if w is None:
            return super().heightForWidth(width)
        bar = self.tabBar().sizeHint().height() if self.tabBar().isVisible() else 0
        h = w.heightForWidth(width) if w.hasHeightForWidth() else -1
        return bar + (h if h >= 0 else w.sizeHint().height()) + 4

    def minimumSizeHint(self):
        hint = super().minimumSizeHint()
        w = self.currentWidget()
        if w is None:
            return hint
        bar = self.tabBar().sizeHint().height() if self.tabBar().isVisible() else 0
        return QSize(hint.width(), min(hint.height(), bar + w.minimumSizeHint().height() + 4))


class GamePage(Page):
    def __init__(self, engine, window, game_id):
        super().__init__(engine, window)
        self.gid = game_id
        self.game = engine.games[game_id]
        self._checks_open = False
        self._tree_key = None
        self._build_header()
        self.tabs = FitTabs()
        from .theme import button_font
        self.tabs.tabBar().setFont(button_font(10.5, spacing=1.6))
        self.tabs.setDocumentMode(True)
        self.content.addWidget(self.tabs)
        self._build_resolution_tab()
        # Three tabs instead of eight: what you play at (Stretch), how the game looks and feels (Game setup), and
        # the rest (Advanced). Server ping lives on the Performance page with your matches.
        self._sections = {}
        self._groups = {}
        for key, title in (("setup", "Game setup"), ("advanced", "Advanced")):
            page, layout = tab_page()
            layout.setSpacing(28)
            self._groups[key] = layout
            self.tabs.addTab(page, title)
        self._build_color_tab()
        self._build_aim_tab()
        self._build_power_tab()
        self._build_accounts_tab()
        self._build_display_tab()
        self._build_launch_tab()
        for layout in self._groups.values():
            layout.addStretch(1)
        self.finish()
        self.refresh()
        self.tabs.currentChanged.connect(self._tab_switched)
        self._fit_tab(self.tabs.currentIndex())

    def _fit_tab(self, _index):
        """Re-measure after a tab switch: FitTabs is as tall as the open tab (see there)."""
        w = self.tabs
        while w is not None and w is not self.viewport():  # each parent caches its size; refresh the chain
            w.updateGeometry()
            if w.layout() is not None:
                w.layout().invalidate()
            w = w.parentWidget()

    def _tab_switched(self, index):
        """Each tab fills itself only while it's on screen, so opening one must refresh it (Accounts, Display and
        Launch used to show what they had at the last engine change until something else happened)."""
        self._fit_tab(index)
        self.verticalScrollBar().setValue(0)         # the tabs share one scroll: each opens at its top
        refresh = getattr(self.window, "_refresh_page", None)
        if refresh and self.isVisible():
            refresh(self)

    @property
    def gs(self):
        return self.engine.gs(self.gid)

    def _set(self, key, value):
        self.gs[key] = value
        self.engine.save()

    # ---- header & status ---------------------------------------------------

    def _build_header(self):
        """One compact row: icon, name + live status, version/path, Check again. The stretch sizes start right below."""
        self.icon = QLabel()
        self.icon.setFixedSize(44, 44)
        self.title = label(self.game.name, "PageTitle")
        self.subtitle = label("", "Faint")
        self.subtitle.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.subtitle.setWordWrap(True)
        self.status = Badge("", "info")
        rescan = check_again_button(self.window, "Look for VALORANT, your accounts and your screens again")
        self.btn_mini = button("Small window", "monitor", "Ghost", lambda: self.window.open_mini(),
                               "For your second monitor: stretched or not, less, wider, back to normal. It opens by "
                               "itself with every game until you close it.")
        text = vbox(hbox(self.title, self.status, None, spacing=14), self.subtitle, spacing=0)
        row = hbox(self.icon, spacing=14)
        row.addLayout(text, 1)
        row.addWidget(self.btn_mini, 0, Qt.AlignVCenter)
        row.addWidget(rescan, 0, Qt.AlignVCenter)
        self.content.addLayout(row)

    def _build_action_card(self):
        """What will happen on Play, and what needs fixing. It lives on the Stretch tab: above the tabs it took half
        of a small window away from every other tab, where it says nothing useful."""
        card = Card(padding=18, spacing=10, accent=True)
        self.summary_caption = label("Ready to play", "Caption")
        self.summary_title = label("", "H2")
        self.summary_title.setWordWrap(True)
        self.summary_detail = label("", "Muted")
        self.summary_detail.setWordWrap(True)
        self.btn_restore = button("Restore normal", "undo", "Ghost", lambda: self.window.restore(self.gid),
                                  "Put back your original game settings and normal desktop resolution")
        self.btn_apply = button("Test stretch", "monitor", None, lambda: self.window.test_stretch(self.gid),
                                "Stretch the desktop for 15 seconds so you can see whether your screen fills")
        self.btn_find = button("It's on this PC", "folder", None, lambda: self.window.find_game(self.gid),
                               f"Show TrueStretch where {self.game.name} is, for example D:\\Riot Games\\{self.game.name}")
        self.btn_find.hide()
        top = Reflow(breakpoint=720, spacing=10)
        top.add(vbox(self.summary_caption, self.summary_title, self.summary_detail, spacing=3), 1)
        top.add(hbox(self.btn_find, self.btn_restore, self.btn_apply, spacing=8))

        # Checks: one line when everything is fine ("All 6 checks passed · Show"), the full list when something
        # needs attention - no wall of green ticks pushing the stretch sizes off the screen.
        self.checks_icon = QLabel()
        self.checks_line = label("", "Muted")
        self.checks_toggle = button("Show", None, "Subtle", self._toggle_checks)
        # The one fix the page can't do by itself: when the game isn't on this PC, offer the download right here.
        self.btn_get = button(f"Get {self.game.name}", "external", "Primary",
                              lambda: QDesktopServices.openUrl(QUrl(GET_GAME.get(self.gid, ""))),
                              f"Opens the official {self.game.name} download page. TrueStretch notices the install "
                              "by itself.")
        self.btn_get.hide()
        self.checks_bar = QWidget()
        self.checks_bar.setObjectName("Transparent")
        self.checks_bar.setLayout(hbox(self.checks_icon, self.checks_line, self.checks_toggle, self.btn_get,
                                       spacing=8))
        self.checks_line.setWordWrap(True)
        self.checks_bar.layout().setStretch(1, 1)
        self.checks_grid = ResponsiveGrid(min_width=290, max_cols=3, spacing=14)
        self.check_rows = []
        self.checks_line_top = divider()
        card.add(top, self.checks_line_top, self.checks_bar, self.checks_grid)
        return card

    def _toggle_checks(self):
        self._checks_open = not self._checks_open
        self.refresh()

    # ---- tab: stretch -----------------------------------------------------

    TAB_KEYS = ["resolution", "setup", "advanced"]          # the three tabs, in order
    SECTION_TAB = {"resolution": 0, "stretch": 0, "setup": 1, "color": 1, "aim": 1, "power": 1, "screens": 1,
                   "advanced": 2, "accounts": 2, "display": 2, "launch": 2}

    def show_tab(self, name):
        """Open the tab that holds `name` (an old tab name like "aim" still works and scrolls to that section).
        "servers" lives on the Performance page now."""
        if name == "servers" and hasattr(self.window, "navigate"):
            self.window.navigate("servers")
            return
        self.tabs.setCurrentIndex(self.SECTION_TAB.get(name, 0))
        section = getattr(self, "_sections", {}).get(name)
        if section is None:
            self.verticalScrollBar().setValue(0)
        else:
            from PySide6.QtCore import QTimer
            QTimer.singleShot(0, lambda: self.ensureWidgetVisible(section, 0, 40))

    def current_tab(self):
        i = self.tabs.currentIndex()
        return self.TAB_KEYS[i] if 0 <= i < len(self.TAB_KEYS) else "resolution"

    def troubleshoot(self, intro=None):
        TroubleshootDialog(self, lambda: self.window.test_stretch(self.gid), intro).exec()

    def share_dialog(self):
        """The window with the player's own stretch as a picture, or None when nothing would stretch."""
        native, w, h = self.engine.native_mode(self.gid), int(self.gs["width"]), int(self.gs["height"])
        factor = stretch_factor(native, w, h)
        if not factor or factor <= 1.004 or not self.view.has_picture():
            return None
        return ShareDialog(Stretch(native.size, (w, h), factor, self.view.stretch_text()), self.window)

    def share(self):
        dialog = self.share_dialog()
        if dialog is not None:
            dialog.exec()

    @staticmethod
    def _auto_text():
        return ("Stretched once the map has loaded, normal in menus and agent select. "
                f"{hotkeys.label('toggle')} switches by hand any time.")

    @staticmethod
    def _size_text():
        return (f"Narrower means wider player models. In a match: {hotkeys.label('more')} more, "
                f"{hotkeys.label('less')} less.")

    def _build_resolution_tab(self):
        page, layout = tab_page()
        self.stretch_layout = layout
        self.action_card = self._build_action_card()
        self.view = StretchView(share=True)                    # the picture and the sizes are one block: pick a size, see it
        self.view.ready.connect(self._picture_ready)
        self.view.acted.connect(lambda action: self.window.stretch_action(action, self.gid))
        self.view.shared.connect(self.share)
        card = Card()
        block = QWidget()
        block.setObjectName("Transparent")
        self.strip = ScreenStrip()                   # two screens: which one you play on, each with its own size
        self.strip.picked.connect(lambda device: self.engine.choose_screen(self.gid, device))
        block.setLayout(vbox(self.strip, self.view, card, spacing=0))
        layout.addWidget(block)
        layout.addWidget(self.action_card)
        self.size_hint = label("", "Muted", wrap=True)          # names the live hotkeys: set in refresh
        self.size_hint.setToolTip("Your desktop switches to this size once the map has loaded, and back to "
                                  "normal in menus, agent select and loading screens.")
        keys_link = button("Change hotkeys", "keyboard", "Ghost",
                           lambda: self.window.open_hotkeys() if hasattr(self.window, "open_hotkeys") else None,
                           "Pick other keys in Settings › Hotkeys (if another program already uses these)")
        self.size_title = label("Stretched resolution", "H2")
        head = Reflow(breakpoint=640, spacing=8)
        head.add(vbox(self.size_title, self.size_hint, spacing=6), 1)
        head.add(hbox(keys_link, button("Black bars or no stretch?", "info", "Ghost", lambda: self.troubleshoot()),
                      spacing=4))
        self.tile_grid = ResponsiveGrid(min_width=180, max_cols=5, spacing=10)
        self.tile_group = QButtonGroup(self)
        self.tiles = []
        self._tiles_for = None
        self.custom_tile = ResolutionTile("Custom", "Any size you like")
        self.custom_tile.clicked.connect(self._pick_custom)
        self._build_tiles((1920, 1080))
        card.add(self.tile_grid)

        self.custom_w = self._spin(640, 7680)
        self.custom_h = self._spin(480, 4320)
        self.custom_row = QWidget()
        self.custom_row.setObjectName("Transparent")
        self.custom_row.setLayout(hbox(label("Width", "Muted"), self.custom_w, label("×", "Muted"),
                                       label("Height", "Muted"), self.custom_h, None, spacing=8))
        card.add(self.custom_row)

        self.avail = CheckRow()
        card.add(self.avail, head)
        self.size_card, self.size_head = card, head
        self._picture_ready()

        opts = SettingsGroup("Options")
        self.refresh_combo = QComboBox()
        self.refresh_combo.setMinimumWidth(210)
        self.refresh_combo.currentIndexChanged.connect(
            lambda _: self._set("refresh", self.refresh_combo.currentData()))
        opts.add_row("Refresh rate", "Highest available is best for aim. Only rates your display offers are listed.",
                     self.refresh_combo, "monitor")
        # (No "display mode" choice any more: only Windowed fullscreen follows the desktop when it switches mid-match,
        # so Fullscreen or Windowed simply broke the stretch. Play stretched always sets Windowed fullscreen.)
        self.mode_seg = Segmented([(k, v[0]) for k, v in self.game.window_modes.items()])
        self.mode_seg.hide()
        self.auto_toggle = ToggleSwitch()
        self.auto_toggle.toggled.connect(lambda on: self._set("auto_match", on))
        auto_row = opts.add_row("Stretch automatically in matches", self._auto_text(), self.auto_toggle, "wand")
        self.auto_hint = next((w for w in auto_row.findChildren(QLabel) if w.text() == self._auto_text()), None)
        layout.addWidget(opts)
        layout.addStretch(1)
        self.tabs.addTab(page, "Stretch")

    def _picture_ready(self):
        """With the picture there the sizes need no heading; without it (offline) the tab looks as it always did."""
        shown = self.view.has_picture() or self.view.live is not None       # a session is shown offline too
        self.view.setVisible(shown)
        self.size_title.setVisible(not shown)
        if (self.size_card.body.indexOf(self.size_head) != 0) == shown:
            return
        body = self.size_card.body
        body.removeWidget(self.size_head)
        body.insertWidget(body.count() if shown else 0, self.size_head)

    def _fit_picture(self):
        """The picture takes what's left of the window above the sizes: they stay on screen without scrolling."""
        above = self.strip.sizeHint().height() if self.strip.isVisibleTo(self) else 0
        compact = self.viewport().width() < 1000                     # five sizes in one row instead of three and two
        for tile in [t for t, _ in self.tiles] + [self.custom_tile]:
            tile.set_compact(compact)
        self.tile_grid.set_min_width(132 if compact else 180)
        if self.stretch_layout.indexOf(self.action_card) == 0:       # something needs the player: that comes first
            above += self.action_card.sizeHint().height() + self.stretch_layout.spacing()
        least = 236 if self.view.live else 174 if above else 190     # the live picture has its bar inside
        height = max(least, min(400, self.viewport().height() - 400 - above))
        if height != self.view.height():
            self.view.setFixedHeight(height)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_picture()

    def showEvent(self, event):
        super().showEvent(event)
        self.view.want_picture(allowed=self.engine.settings.app.get("auto_update", True))

    def _build_tiles(self, native_size):
        """The stretch sizes for THIS screen: they keep its own height (sharp picture) - 1440 × 1080 on a 1080p
        screen, 1920 × 1440 on a 1440p one. They used to be the 1080p sizes on every screen."""
        if native_size == self._tiles_for:
            return
        self._tiles_for = native_size
        for tile, _ in self.tiles:
            self.tile_group.removeButton(tile)
        self.tile_group.removeButton(self.custom_tile)
        if self.custom_tile in self.tile_grid.items:     # kept (clear() deletes its widgets): re-added last below
            self.tile_grid.items.remove(self.custom_tile)
            self.tile_grid.grid.removeWidget(self.custom_tile)
        self.tile_grid.clear()
        self.tiles = []
        presets = (self.game.presets_for(*native_size) if hasattr(self.game, "presets_for") else self.game.presets)
        for preset in presets:
            tile = ResolutionTile(f"{preset.width} × {preset.height}", f"{preset.aspect} · {preset.note}")
            if getattr(preset, "tip", ""):
                tile.setToolTip(preset.tip)
            tile.clicked.connect(lambda _=False, p=preset: self._pick_size(p.width, p.height))
            self.tile_group.addButton(tile)
            self.tiles.append((tile, preset))
            self.tile_grid.add(tile)
        self.tile_group.addButton(self.custom_tile)
        self.tile_grid.add(self.custom_tile)

    def _spin(self, lo, hi):
        spin = QSpinBox()
        spin.setRange(lo, hi)
        spin.setObjectName("NoArrows")          # not setButtonSymbols(NoButtons): Qt 6.12 then leaves no room for the number
        spin.setFixedWidth(90)
        spin.setAlignment(Qt.AlignCenter)
        spin.editingFinished.connect(self._custom_changed)
        return spin

    def _pick_size(self, w, h):
        self.gs["width"], self.gs["height"] = w, h
        self.gs["refresh"] = "max"
        self.engine.save()

    def _pick_custom(self):
        self.custom_row.setVisible(True)
        self.custom_w.setFocus()

    def _custom_changed(self):
        w, h = self.custom_w.value(), self.custom_h.value()
        if (w, h) != (int(self.gs["width"]), int(self.gs["height"])):
            self._pick_size(w, h)

    # ---- tab: accounts ----------------------------------------------------

    def _add_section(self, group, key, page):
        page.layout().setContentsMargins(0, 0, 0, 0)
        # the old tabs ended in a stretch; inside a group that would push the next section away
        lay = page.layout()
        last = lay.itemAt(lay.count() - 1) if lay.count() else None
        if last is not None and last.spacerItem() is not None:
            lay.takeAt(lay.count() - 1)
        self._groups[group].addWidget(page)
        self._sections[key] = page

    def _build_color_tab(self):
        """Game Color: vivid colours only while VALORANT is in front (ui/color_tab.py)."""
        page, layout = tab_page()
        self.color = ColorTab(self.engine, self.gid, self.window)
        layout.addWidget(self.color)
        layout.addStretch(1)
        self._add_section("setup", "color", page)

    def _build_aim_tab(self):
        """Aim: sensitivity, scoped multiplier, crosshair and 3D sound of every account, side by side
        (ui/aim_tab.py)."""
        page, layout = tab_page()
        self.aim = AimTab(self.engine, self.gid, self.window)
        layout.addWidget(self.aim)
        layout.addStretch(1)
        self._add_section("setup", "aim", page)

    def _build_power_tab(self):
        """Laptop Play Mode (full power only while VALORANT runs, battery warnings) and Your screens
        (ui/power_tab.py)."""
        page, layout = tab_page()
        self.power = PowerTab(self.engine, self.gid, self.window)
        layout.addWidget(self.power)
        layout.addStretch(1)
        self._add_section("setup", "power", page)
        self._sections["screens"] = self.power.screens_card

    def _build_accounts_tab(self):
        page, layout = tab_page()
        card = Card()
        card.add(label("Your VALORANT accounts", "H2"),
                 BriefLabel("Ticked accounts get stretched; give them names so you know which is which. Every "
                            "account that has signed in on this PC has its own settings file, plus one for new "
                            "accounts."))
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Name", "Last played", "In VALORANT", "Locked"])
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(False)
        self.tree.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tree.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)
        self.tree.setMinimumHeight(220)
        header = self.tree.header()
        header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for col, width in ((1, 250), (2, 200), (3, 80)):
            header.setSectionResizeMode(col, QHeaderView.Fixed)
            header.resizeSection(col, width)
        self.tree.itemChanged.connect(self._tree_changed)
        self.tree.itemSelectionChanged.connect(lambda: self.btn_rename.setEnabled(self._renamable() is not None))
        card.add(self.tree)
        self.btn_rename = button("Rename", "edit", None, self._rename, "Give the selected account a name")
        self.btn_rename.setEnabled(False)
        actions = Reflow(breakpoint=760, spacing=8)
        actions.add(hbox(self.btn_rename,
                         button("Select all", None, "Ghost", lambda: self._select_all(True)),
                         button("Select none", None, "Ghost", lambda: self._select_all(False)), spacing=8))
        actions.add(None)
        actions.add(hbox(button("Open settings folder", "folder", "Ghost",
                                lambda: open_path(self.engine.info[self.gid].config_root or ".")),
                         button("Reset settings files", "trash", "Danger", self._reset_files,
                                "Delete the ticked files (backed up first) so VALORANT starts clean — fixes a "
                                "greyed-out Fill option"), spacing=8))
        card.add(actions)
        layout.addWidget(card)
        layout.addStretch(1)
        self._add_section("advanced", "accounts", page)

    def _renamable(self):
        items = self.tree.selectedItems()
        return items[0] if items and items[0].data(0, Qt.UserRole) else None

    def _rename(self):
        item = self._renamable()
        if item is not None:
            self.tree.editItem(item, 0)

    def _tree_changed(self, item, column):
        key = item.data(0, Qt.UserRole)
        if column != 0 or not key:
            return
        excluded = set(self.gs.get("excluded", []))
        if item.checkState(0) == Qt.Checked:
            excluded.discard(key)
        else:
            excluded.add(key)
        self.gs["excluded"] = sorted(excluded)
        nickname = item.text(0).strip()
        default_label = item.data(0, Qt.UserRole + 1)
        nicknames = self.gs.setdefault("nicknames", {})
        if nickname and nickname != default_label:
            nicknames[key] = nickname
        else:
            nicknames.pop(key, None)
            if not nickname:
                with quiet(self.tree):
                    item.setText(0, default_label)
        self._tree_key = None
        self.engine.save()

    def _select_all(self, on):
        keys = [t.key for t in self.engine.targets(self.gid)]
        self.gs["excluded"] = [] if on else keys
        self.engine.save()

    def _fill_tree(self, targets):
        """Rebuild the account list only when something in it changed, and never while a name is being edited
        (the list used to be rebuilt on every refresh, which cancelled a rename halfway and lost the selection)."""
        gs = self.gs
        excluded = set(gs.get("excluded", []))
        names = [self.engine.target_name(self.gid, t) for t in targets]
        key = tuple((t.key, n, t.current, t.read_only, t.last_signed_in, t.last_used, t.key in excluded)
                    for t, n in zip(targets, names))
        if key == self._tree_key or self.tree.state() == QAbstractItemView.EditingState:
            return
        self._tree_key = key
        selected = self._renamable()
        selected_key = selected.data(0, Qt.UserRole) if selected is not None else None
        p = palette()
        with quiet(self.tree):
            self.tree.clear()
            for t, name in zip(targets, names):
                when = t.last_used.strftime("%d %b %Y, %H:%M") + ("  ·  last signed in" if t.last_signed_in else "")
                item = QTreeWidgetItem([name, when, account_state(t, t.key not in excluded), "Yes" if t.read_only else ""])
                item.setToolTip(2, f"Settings file: {t.current}")
                item.setData(0, Qt.UserRole, t.key)
                item.setData(0, Qt.UserRole + 1, t.label)
                item.setFlags(item.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsEditable)
                item.setCheckState(0, Qt.Unchecked if t.key in excluded else Qt.Checked)
                item.setIcon(0, icons.icon("user" if not t.is_default else "sparkle", p["muted"], 16))
                item.setToolTip(0, "Double-click or press Rename to give this account a name")
                self.tree.addTopLevelItem(item)
                if t.key == selected_key:
                    item.setSelected(True)
            if not targets:
                item = QTreeWidgetItem(["No settings files yet — press Play stretched; they're set up after your "
                                        "first session", "", "", ""])
                item.setFlags(Qt.NoItemFlags)
                self.tree.addTopLevelItem(item)
        self.tree.setColumnHidden(3, not any(t.read_only for t in targets))
        self.btn_rename.setEnabled(self._renamable() is not None)

    # ---- tab: display -----------------------------------------------------

    def _build_display_tab(self):
        page, layout = tab_page()
        group = SettingsGroup("Display")            # which monitor: the tiles above the picture on the Stretch tab
        self.normal_combo = QComboBox()
        self.normal_combo.setMinimumWidth(300)
        self.normal_combo.currentIndexChanged.connect(
            lambda _: self._set("normal", self.normal_combo.currentData()))
        group.add_row("Normal resolution", "What your desktop goes back to after playing.", self.normal_combo, "undo")
        # 3.7.2: no "Right now" row (the bar at the bottom of the window shows the desktop size all the time) and the
        # two "Switching back" toggles live in this card instead of a card of their own.
        self.desktop_now = label("", "Muted")      # kept for the tooltip below + tests; not a row any more
        self.revert_exit = ToggleSwitch()
        self.revert_exit.toggled.connect(lambda on: self._set("revert_on_exit", on))
        group.add_row("Switch back when VALORANT closes", "Your normal resolution returns as the game exits.",
                      self.revert_exit, "gamepad")
        self.revert_app = ToggleSwitch()
        self.revert_app.toggled.connect(lambda on: self._set("revert_on_app_exit", on))
        group.add_row("Switch back when TrueStretch quits", "Never leaves your desktop stretched by accident.",
                      self.revert_app, "power")
        layout.addWidget(group)

        scaling = SettingsGroup("Graphics driver")
        self.auto_scaling_toggle = ToggleSwitch()
        self.auto_scaling_toggle.toggled.connect(lambda on: self._set("auto_scaling", on))
        row = scaling.add_row("Fill the screen automatically", "No black bars: set on your driver when you press Play.",
                              self.auto_scaling_toggle, "wand")
        row.setToolTip("When you press Play, TrueStretch tells your NVIDIA, AMD or Intel driver to stretch the picture "
                       "to the full screen and puts your own setting back afterwards. Leave this on unless you set "
                       "scaling yourself.")
        self.gpu_line = label("", "Muted", wrap=True)
        scaling.add_row("Your graphics", self.gpu_line, None, "monitor")
        scaling.add_row("Windows scaling and screens", "Arrange screens or change text size in Windows.",
                        button("Windows display settings", "external", None, open_display_settings), "monitor")
        layout.addWidget(scaling)
        layout.addStretch(1)
        self._add_section("advanced", "display", page)

    # ---- tab: launch & tweaks ---------------------------------------------

    def _build_launch_tab(self):
        page, layout = tab_page()
        launch = SettingsGroup("Launching")
        self.patch_combo = QComboBox()
        self.patch_combo.setMinimumWidth(200)
        self.patch_combo.currentIndexChanged.connect(lambda _: self._set("patchline", self.patch_combo.currentData()))
        launch.add_row("Game version", "Which VALORANT the Riot Client starts (Live unless you test on the PBE).",
                       self.patch_combo, "gamepad")
        # 3.4.0: no "Give up waiting after" combo - 10 minutes (sleep doesn't count) is right for everyone; a value
        # saved earlier still applies.
        # 3.7.2: the Windows tweaks are rows of this card (was a second card with its own intro paragraph)
        self.tweak_group = launch
        self.tweak_toggles = {}
        for tweak in self.game.tweaks(self.engine.info[self.gid]):
            toggle = ToggleSwitch()
            toggle.toggled.connect(lambda on, t=tweak.id: self._set_tweak(t, on))
            self.tweak_toggles[tweak.id] = toggle
            row = launch.add_row(tweak.title, tweak.description, toggle, "wand")
            row.setToolTip("Optional Windows setting for VALORANT only. Turn it off any time.")
        layout.addWidget(launch)
        layout.addStretch(1)
        self._add_section("advanced", "launch", page)

    def _set_tweak(self, tweak_id, on):
        for tweak in self.game.tweaks(self.engine.info[self.gid]):
            if tweak.id == tweak_id:
                try:
                    tweak.set_on(on)
                    self.engine.notify("success", f"{tweak.title}: {'on' if on else 'off'}.")
                except OSError as exc:
                    self.engine.notify("error", f"Couldn't change “{tweak.title}”: {exc}")
        self.refresh()

    def _reset_files(self):
        box = QMessageBox(self)
        box.setWindowTitle(APP_NAME)
        box.setIcon(QMessageBox.Question)
        box.setText("Reset the ticked VALORANT settings files?")
        box.setInformativeText("They're backed up first. Your video settings go back to defaults (crosshair, "
                               "sensitivity and keybinds are saved by Riot online and aren't affected). Press Play "
                               "stretched afterwards and TrueStretch writes fresh files.")
        reset = box.addButton("Reset files", QMessageBox.DestructiveRole)
        box.addButton("Cancel", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is not reset:
            return
        try:
            self.engine.reset_configs(self.gid)
        except StretchError as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))

    # ---- refresh ----------------------------------------------------------

    def refresh(self):
        engine, gs, info = self.engine, self.gs, self.engine.info[self.gid]
        p = palette()
        self.icon.setPixmap(game_pixmap(self.game, info, 40))
        where = str(info.install_dir) if info.installed else ""      # the card below says it once, plainly
        version = info.extra.get("version") if info.installed else None     # no "version 13.10 · not found"
        self.subtitle.setText("  ·  ".join(x for x in (self.game.publisher, f"version {version}" if version else "",
                                                      where) if x))
        if self.auto_hint is not None:
            self.auto_hint.setText(self._auto_text())
        live = engine.session_status(self.gid)          # the game is starting or running
        # the hotkeys can change in Settings; during a session the bar on the picture names them
        self.size_hint.setText("Narrower means wider player models." if live else self._size_text())
        if live:
            self.status.set(live.badge, live.kind)
        elif engine.is_stretched(self.gid):
            self.status.set("Stretched", "accent")
        else:
            self.status.set("Not running", "info")
        # said once: during a session the picture on the Stretch tab says it, on the other tabs this badge does
        self.status.setVisible((info.installed or engine.is_stretched(self.gid))
                               and not (live and self.current_tab() == "resolution"))

        d = engine.display_for(self.gid)
        modes = display.available_modes(d.device if d else None)
        w, h = int(gs["width"]), int(gs["height"])
        mode = engine.stretch_mode(self.gid, modes)
        fallback = None if mode else engine.closest_mode(self.gid, modes)
        targets = engine.targets(self.gid)
        selected = engine.selected_targets(self.gid)
        if mode:
            target_text = str(mode)
        elif fallback and engine.size_needs_restart(self.gid):     # saved by the driver, listed after a restart
            target_text = f"{w} × {h} after a restart (now {fallback.width} × {fallback.height})"
        else:
            target_text = f"{w} × {h}" + (f" (or {fallback.width} × {fallback.height})" if fallback else "")
        tested = engine.test_result(self.gid) == "fills"
        self.summary_title.setText(f"{target_text}  on  {d.title if d else 'your screen'}")
        self.summary_detail.setText(
            ("Stretches when the map loads, normal in menus." if gs.get("auto_match", True) else
             f"Stretch by hand with {hotkeys.label('toggle')} in a match.")
            + (f"  {len(selected)} of {len(targets)} accounts." if targets and len(selected) != len(targets) else "")
            + ("  Tested: it fills your screen." if tested else ""))
        for b in (self.btn_apply, self.btn_restore):
            b.setEnabled(info.installed)
            # Nothing to test or restore without the game, or while it runs: no dead buttons.
            b.setVisible((info.installed or engine.is_stretched(self.gid)) and not live)

        self.btn_find.setVisible(not info.installed and not info.extra.get("downloading") and not live)
        checks = engine.checks(self.gid)
        if not info.installed:
            # The card says it in one sentence; the list only shows what else there is (no "not found" ×3).
            # The Riot Client comes with VALORANT, so on a new PC it isn't a second problem.
            checks = [c for c in checks if c.key not in ("installed", "launcher")]
            self.summary_caption.setText(f"Install {self.game.name} to play")
            self.summary_title.setText(f"{self.game.name} isn't on this PC yet")
            self.summary_detail.setText(
                f"Your stretch size ({target_text}) is saved. Once {self.game.name} is installed, TrueStretch "
                "notices by itself within seconds.")
        bad = [c for c in checks if c.needs_player]
        auto = [c for c in checks if c.ok is not True and c.auto]     # Play stretched does these by itself
        if info.installed:
            self.summary_caption.setText("Ready to play" if not bad else
                                         f"{len(bad)} thing{'s' if len(bad) > 1 else ''} to fix before {'your next game' if live else 'you play'}")
        if not bad and auto:
            self.checks_icon.setPixmap(icons.pixmap("check-circle", p["success"], 18))
            self.checks_line.setText(("Nothing to fix" if info.installed else "Nothing else to fix")
                                     + " — Play stretched "
                                     + " and ".join(PLAY_DOES.get(c.key, c.headline) for c in auto) + " by itself")
        elif not info.installed and not bad:
            self.checks_icon.setPixmap(icons.pixmap("check-circle", p["success"], 18))
            self.checks_line.setText(f"Everything else is ready ({len(checks)} checks passed)")
        elif bad:
            blocking = any(c.ok is False for c in bad)
            self.checks_icon.setPixmap(icons.pixmap("x-circle" if blocking else "alert",
                                                    p["danger" if blocking else "warning"], 18))
            self.checks_line.setText(("Also: " if not info.installed else "") + ("Play works once these are fixed" if blocking
                                                                                  else "Worth a look before you play"))
        else:
            self.checks_icon.setPixmap(icons.pixmap("check-circle", p["success"], 18))
            self.checks_line.setText(f"All {len(checks)} checks passed")
        # While the game is starting or running the picture is the status and there is nothing to prepare: the card only
        # stays, under the sizes, when something is left to fix before the next game.
        self.action_card.setVisible(not live or bool(bad))
        self.view.set_live(live_text.describe(engine, self.gid), self.window.waits_to_play(self.gid))
        self._picture_ready()
        # What needs the player comes first; when all is well or a session runs, the picture and sizes do.
        first = not live and (bool(bad) or not info.installed)
        if (self.stretch_layout.indexOf(self.action_card) == 0) != first:
            self.stretch_layout.removeWidget(self.action_card)
            self.stretch_layout.insertWidget(0 if first else 1, self.action_card)
        alert = bool(bad)                                   # the card is on the Stretch tab: flag it from the others
        self.tabs.setTabIcon(0, icons.icon("alert", p["warning"], 16, gap=4) if alert else QIcon())
        self.tabs.setTabToolTip(0, "Something here needs you before you can play" if alert else "")
        # One problem fits on the line above, with what to do about it; more of them get a list.
        if len(bad) == 1 and not self._checks_open:
            self.checks_line.setText(("Also: " if not info.installed else "") + bad[0].headline
                                     + (f" — {bad[0].detail}" if bad[0].detail else ""))
        show_grid = len(bad) > 1 or (self._checks_open and not live)
        self.checks_toggle.setText("Show less" if self._checks_open else "Show all" if bad else "Show")
        self.checks_toggle.setVisible(info.installed)                  # never a "Show" next to Get VALORANT
        self.btn_get.setVisible(False)          # the big top button is "Get VALORANT" now: one button, not two
        self.checks_grid.setVisible(show_grid)
        if show_grid:
            shown = checks if self._checks_open else bad     # what needs the player; "Show" lists everything
            if len(self.check_rows) != len(shown):
                self.checks_grid.clear()
                self.check_rows = [self.checks_grid.add(CheckRow()) for _ in shown]
            for row, c in zip(self.check_rows, sorted(shown, key=lambda c: (not c.needs_player, c.ok is True))):
                row.set(c.headline, c.ok, c.detail, c.auto)

        self.strip.show_choices([] if live else engine.screen_choices(self.gid))     # nothing to change mid-session

        # stretch tab
        sizes = set(display.sizes(modes))
        native = engine.native_mode(self.gid, modes)
        self._build_tiles(native.size if native else (1920, 1080))
        self._fit_picture()

        def works(pw, ph):    # listed, or accepted by the driver as a custom size
            return (pw, ph) in sizes or bool(native and display.mode_accepted(
                display.Mode(pw, ph, native.hz), d.device if d else None))
        words = next((p.aspect for _, p in self.tiles if (p.width, p.height) == (w, h)), "")
        self.view.set_stretch(stretch_factor(native, w, h), f"{native.width} × {native.height}" if native else "", words)
        self.view.tested = tested
        matched = False
        for tile, preset in self.tiles:
            tile.set_available(works(preset.width, preset.height))
            tile.set_factor(stretch_factor(native, preset.width, preset.height))
            with quiet(tile):
                is_it = (preset.width, preset.height) == (w, h)
                tile.setChecked(is_it)
                tile.set_tested(is_it and tested)
                matched = matched or is_it
        self.custom_tile.set_available(works(w, h) if not matched else None)
        self.custom_tile.set_tested(tested and not matched)
        self.custom_tile.set_factor(stretch_factor(native, w, h) if not matched else None)
        if not matched:
            factor = stretch_factor(native, w, h) or 1.0
            self.custom_tile.subtitle = f"{w} × {h} · " + (live_text.wide(factor) if factor > 1.004 else "No stretch")
            with quiet(self.custom_tile):
                self.custom_tile.setChecked(True)
        else:
            self.custom_tile.subtitle = "Any size you like"
        self.custom_tile.update()
        self.custom_row.setVisible(not matched or self.custom_row.isVisible() and self.custom_tile.isChecked())
        with quiet(self.custom_w, self.custom_h):
            self.custom_w.setValue(w)
            self.custom_h.setValue(h)
        works = bool(mode) and not (native and w >= native.width)
        self.avail.setVisible(not works)
        if native and w >= native.width:
            self.avail.set(f"{w} × {h} isn't narrower than your screen", False, "Nothing would stretch.")
        elif mode:
            factor = stretch_factor(native, w, h) or 1
            self.avail.set(f"{w} × {h} works on {d.title if d else 'your screen'}", True,
                           f"{mode.hz} Hz · players {factor:.2f}× wider")
        else:
            self.avail.set(f"{w} × {h} is created when you press Play", True,
                           "TrueStretch adds it to your graphics driver by itself"
                           + (f" — or uses {fallback.width} × {fallback.height} if the driver can't "
                              f"(players {native.width / native.height / (fallback.width / fallback.height):.2f}× "
                              "wider)." if fallback and native else "."))
        rates = display.refresh_rates(modes, w, h)
        fill_combo(self.refresh_combo,
                   [(f"Highest available ({rates[0]} Hz)" if rates else "Highest available", "max")]
                   + [(f"{r} Hz", r) for r in rates], gs.get("refresh", "max"))
        with quiet(self.mode_seg, self.auto_toggle):
            self.mode_seg.set_value(gs["window_mode"])
            self.auto_toggle.setChecked(bool(gs.get("auto_match", True)))

        tab = self.current_tab()
        if tab == "setup":
            self.color.refresh()
            self.aim.refresh()
            # Play Mode and battery warnings are laptop things: a desktop PC sees Your screens only, and nothing at
            # all with one screen on one graphics card
            self.power.refresh()
            laptop = bool(getattr(engine, "power", None) and engine.power.laptop)
            self._sections["power"].setVisible(laptop or self.power.has_screens())
        elif tab == "advanced":
            self._fill_tree(targets)
            self._refresh_display_tab(d, modes)
            self._refresh_launch_tab(info)

    def _refresh_display_tab(self, d, modes):
        gs, engine = self.gs, self.engine
        normal_items = [("What I was using before (recommended)", "previous")]
        normal_items += [(f"{sw} × {sh}", f"{sw}x{sh}") for sw, sh in display.sizes(modes)]
        fill_combo(self.normal_combo, normal_items, gs.get("normal", "previous"))
        current = display.current_mode(d.device if d else None)
        self.desktop_now.setText(str(current) if current else "Unknown")
        self.normal_combo.setToolTip(f"Your desktop right now: {self.desktop_now.text()}")
        with quiet(self.revert_exit, self.revert_app, self.auto_scaling_toggle):
            self.revert_exit.setChecked(bool(gs.get("revert_on_exit")))
            self.revert_app.setChecked(bool(gs.get("revert_on_app_exit")))
            self.auto_scaling_toggle.setChecked(bool(gs.get("auto_scaling", True)))
        mon = engine.monitor(self.gid)
        line = f"{d.title} runs on {d.gpu}" if d else "Unknown"
        if mon:
            line += "  ·  " + ("stretching now" if mon.stretches else "stretch is set when you play")
            self.gpu_line.setToolTip(f"Display {d.number if d else '?'} · Windows scaling: {mon.scaling_name}")
        self.gpu_line.setText(line)

    def _refresh_launch_tab(self, info):
        gs = self.gs
        fill_combo(self.patch_combo, [(v, k) for k, v in self.game.patchlines.items()], gs.get("patchline", "live"))
        for tweak in self.game.tweaks(info):
            toggle = self.tweak_toggles.get(tweak.id)
            if toggle:
                with quiet(toggle):
                    toggle.setEnabled(tweak.unavailable_reason is None)
                    toggle.setToolTip(tweak.unavailable_reason or "")
                    try:
                        toggle.setChecked(bool(tweak.unavailable_reason is None and tweak.is_on()))
                    except OSError:
                        toggle.setChecked(False)
