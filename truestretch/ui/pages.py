"""Backups, Settings and About pages."""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QHeaderView, QLabel, QMessageBox, QTableWidget,
                               QTableWidgetItem)

from .. import APP_NAME, TAGLINE, VERSION, hotkeys, language, place
from ..language import Done, tr
from ..paths import BACKUP_DIR, DATA_DIR
from ..system import open_path, plain_error, reveal_file, set_startup, startup_enabled
from . import icons
from .base_page import Page, fill_combo, quiet
from .theme import palette
from .widgets import BriefLabel, Card, Segmented, SettingsGroup, ToggleSwitch, button, hbox, label, vbox


# ---------------------------------------------------------------------------
# Backups
# ---------------------------------------------------------------------------

class BackupsPage(Page):
    def __init__(self, engine, window):
        super().__init__(engine, window)
        self.add_header("Backups", "Every settings file is copied before TrueStretch changes it. The original "
                        "(from before TrueStretch ever touched it) is always kept.")
        undo = Card(padding=18)
        undo.add(hbox(vbox(label("Undo everything", "H2"),
                           label("Puts back everything TrueStretch changed on this PC — settings files, Optimize Max, "
                                 "monitor drivers and more. You see the list first and choose.", "Muted", wrap=True),
                           spacing=3),
                      button("Undo everything", "undo", None, lambda: self.window.undo_everything()), spacing=16))
        undo.body.itemAt(0).layout().setStretch(0, 1)
        self.content.addWidget(undo)
        card = Card()
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Settings file", "Kind", "Saved", "Game"])
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setMinimumHeight(280)
        h = self.table.horizontalHeader()
        h.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        h.setSectionResizeMode(0, QHeaderView.Stretch)
        for col, width in ((1, 110), (2, 170), (3, 120)):
            h.setSectionResizeMode(col, QHeaderView.Fixed)
            h.resizeSection(col, width)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        self.size_label = label("", "Faint")
        self.btn_restore = button("Restore this backup", "undo", "Primary", self._restore)
        self.btn_show = button("Show file", "folder", None, self._show)
        self.btn_delete = button("Delete", "trash", "Danger", self._delete)
        self.empty = label("No backups yet. The first time you press Play stretched, a copy of every settings file "
                           "is saved here before anything changes.", "Muted", wrap=True)
        self.empty.setAlignment(Qt.AlignCenter)
        card.add(self.table, self.empty,
                 hbox(self.size_label, None, self.btn_delete, self.btn_show, self.btn_restore, spacing=8))
        self.content.addWidget(card)
        self.content.addLayout(hbox(None, button("Open backups folder", "external", "Ghost",
                                                 lambda: open_path(BACKUP_DIR))))
        self.finish()
        self.backups = []
        self.refresh()

    def refresh(self):
        self.backups = self.engine.backups.list()
        self.table.setRowCount(len(self.backups))
        names = {gid: g.name for gid, g in self.engine.games.items()}
        for row, b in enumerate(self.backups):
            nick = self.engine.settings.data["games"].get(b.game_id, {}).get("nicknames", {}).get(b.target_key)
            cells = [Done(nick) if nick else self.engine.account_name(b.game_id, b.target_key, b.target_label), "Original" if b.kind == "original" else "Automatic",
                     b.created.strftime("%d %b %Y, %H:%M:%S"), names.get(b.game_id, b.game_id)]
            for col, text in enumerate(cells):
                item = QTableWidgetItem(tr(text))
                if col == 0:
                    item.setToolTip(str(b.target_path))
                self.table.setItem(row, col, item)
        self.table.setVisible(bool(self.backups))
        self.empty.setVisible(not self.backups)
        for b in (self.btn_restore, self.btn_show, self.btn_delete, self.size_label):
            b.setVisible(bool(self.backups))            # nothing to restore, show or delete: no dead buttons
        self.empty.setMinimumHeight(0 if self.backups else 160)
        size = self.engine.backups.size_bytes()
        self.size_label.setText(f"{len(self.backups)} backups · {size / 1024:.0f} KB")
        self._selection_changed()

    def _selected(self):
        rows = self.table.selectionModel().selectedRows()
        return self.backups[rows[0].row()] if rows else None

    def _selection_changed(self):
        b = self._selected()
        for btn in (self.btn_restore, self.btn_show):
            btn.setEnabled(b is not None)
        self.btn_delete.setEnabled(b is not None and b.kind != "original")

    def _restore(self):
        b = self._selected()
        if not b:
            return
        game = self.engine.games.get(b.game_id)
        if game and self.engine.running.get(b.game_id):
            QMessageBox.warning(self, APP_NAME, f"Close {game.name} first.")
            return
        if QMessageBox.question(self, APP_NAME, f"Put this backup back?\n\n{b.target_path}\n\n"
                                "The current file is backed up first.") != QMessageBox.Yes:
            return
        try:
            if b.target_path.exists():
                self.engine.backups.create(b.game_id, b.target_key, b.target_label, b.target_path)
            self.engine.backups.restore(b)
            self.engine.notify("success", "Backup restored.")
        except OSError as exc:
            self.engine.notify("error", f"Couldn't restore the backup: {exc}")
        self.engine.changed.emit()

    def _show(self):
        b = self._selected()
        if b:
            reveal_file(b.path)

    def _delete(self):
        b = self._selected()
        if b and QMessageBox.question(self, APP_NAME, "Delete this backup?") == QMessageBox.Yes:
            self.engine.backups.delete(b)
            self.refresh()


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

UPDATE_CHOICES = [("auto", "Automatic"), ("ask", "Ask me"), ("off", "Off")]
UPDATE_HINTS = {"auto": "Updates install by themselves while VALORANT is closed.",
                "ask": "You're told about a new version and choose when to install it.",
                "off": "TrueStretch doesn't look for new versions."}


def update_mode(app):
    """The two saved switches as one choice: auto / ask / off."""
    if not app.get("auto_update", True):
        return "off"
    return "auto" if app.get("quiet_update", True) else "ask"


class SettingsPage(Page):
    def __init__(self, engine, window):
        super().__init__(engine, window)

        look = SettingsGroup("Appearance")
        self.theme_seg = Segmented([("dark", "Dark"), ("light", tr("Light", "theme")), ("system", "Match Windows")])
        self.theme_seg.changed.connect(self._theme)
        look.add_row("Theme", None, self.theme_seg, "sparkle")
        self.language_seg = Segmented([("auto", "Match Windows")] + list(language.LANGUAGES.items()))
        self.language_seg.changed.connect(lambda choice: self.window.apply_language(choice))
        look.add_row("Language", None, self.language_seg, "globe")
        self.content.addWidget(look)

        behaviour = SettingsGroup("Behaviour")
        # 3.4.0: "Start minimized" is gone - starting with Windows always opens in the tray (--minimized in the Run
        # key), and opening TrueStretch yourself shows the window.
        self.t_startup = self._toggle(behaviour, "Start with Windows", "Starts quietly in the tray, ready when you "
                                      "want to play.", "power", self._startup)
        self.t_menu = self._toggle(behaviour, "In the Start menu", "Find it by typing its name, and remove it under Windows' "
                                   "Installed apps.", "search", self._start_menu)
        self.t_menu.row.setVisible(place.available())
        self.t_tray = self._toggle(behaviour, "Closing the window keeps TrueStretch in the tray",
                                   "So it can still switch your resolution back when the game closes.", "tray",
                                   lambda on: self._set("close_to_tray", on))
        self.t_notify = self._toggle(behaviour, "Notifications", "Show a notification when the resolution changes "
                                     "while the window is hidden.", "bell", lambda on: self._set("notifications", on))
        self.t_reports = self._toggle(behaviour, "Match report after every match",
                                      "Your average FPS and what held it back.", "chart",
                                      lambda on: self._set("match_reports", on))
        self.t_reports.row.setToolTip("A short note with your average FPS, slow frames and what held the "
                                                 "FPS back. Every match is also saved under Performance › Matches.")
        self.t_status = self._toggle(behaviour, "Riot server status",
                                     "Shows Riot's outages for your region in Performance › Servers.", "pulse",
                                     lambda on: self._set("riot_status", on))
        self.t_status.row.setToolTip("Asks Riot's public status feed; only your region code is sent. "
                                                "Off: no request to Riot at all.")
        self.content.addWidget(behaviour)

        keys = SettingsGroup("Hotkeys")
        self.hotkey_combo = QComboBox()
        self.hotkey_combo.setMinimumWidth(190)
        self.hotkey_combo.currentIndexChanged.connect(self._hotkeys_changed)
        hk_row = keys.add_row("Keys that work in game", "…", self.hotkey_combo, "keyboard")
        self.hotkey_hint = next((w for w in hk_row.findChildren(QLabel) if w.text() == "…"), None)
        self.content.addWidget(keys)
        self.hotkeys_group = keys

        safety = SettingsGroup("Safety")
        # 3.4.0: the "Switch back after" and "backups to keep" combos are gone; the saved values still apply.
        self.t_confirm = self._toggle(safety, "Ask before keeping a new resolution",
                                      "Like Windows does: if you can't see the screen, it switches back by itself.",
                                      "shield", lambda on: self._set("confirm_display_change", on))
        self.content.addWidget(safety)

        updates = SettingsGroup("Updates")
        # 3.4.0: one row instead of two toggles (check / install by itself).
        self.update_seg = Segmented(UPDATE_CHOICES)
        self.update_seg.changed.connect(self._update_mode)
        update_row = updates.add_row("Keep TrueStretch updated", "Updates install by themselves while VALORANT is "
                                     "closed.", self.update_seg, "download")
        update_row.setToolTip("Automatic: a new version installs quietly while TrueStretch is in the tray and "
                              "VALORANT is closed, then TrueStretch restarts in the tray. Ask me: you choose with "
                              "Update now. Off: GitHub isn't asked at all. Nothing about you or your PC is sent.")
        self.update_hint = next(iter(update_row.findChildren(BriefLabel)), None)
        updates.add_row(f"Version {VERSION}", "Updates are checked (SHA-256) before they replace this version.",
                        hbox(button("Check now", "refresh", None, lambda: self.window.open_update()),
                             button("Release notes", "external", None, self._release_notes), spacing=8), "sparkle")
        self.content.addWidget(updates)

        help_group = SettingsGroup("Help")
        help_group.add_row("Welcome tour", "Scan your PC again and walk through the setup from the start.",
                           button("Show again", "sparkle", None, lambda: self.window.show_welcome()), "book")
        help_group.add_row("Something is wrong?", "Click the picture that looks like your screen. TrueStretch looks why and "
                           "repairs what it can.", button("Show pictures", "lifebuoy", None, self._troubleshoot), "lifebuoy")
        report = help_group.add_row("Report a problem", "Attach the support file to the form on GitHub.",
                                    hbox(button("Support file", "lifebuoy", None, self._support_file,
                                                "Creates a zip of TrueStretch's logs on your Desktop"),
                                         button("Open form", "external", None, self._report), spacing=8),
                                    "external")
        report.setToolTip("The support file is a zip on your Desktop with TrueStretch's logs. No passwords or "
                          "account details.")
        help_group.add_row("Like TrueStretch?", "It's free and open source. A star on GitHub helps other players "
                           "find it.", button("Star on GitHub", "star", None, open_github), "star")
        self.content.addWidget(help_group)

        data = SettingsGroup("Data")
        data.add_row("TrueStretch folder", str(DATA_DIR),
                     button("Open", "folder", None, lambda: open_path(DATA_DIR)), "folder")
        data.add_row("Undo everything", "Put back everything TrueStretch changed on this PC: desktop, VALORANT files, "
                     "Optimize Max, monitor drivers. You see the list first.",
                     button("Undo everything", "undo", None, lambda: self.window.undo_everything()), "undo")
        data.add_row("Reset all settings", "Back to defaults. Backups and your game files aren't touched.",
                     button("Reset", "undo", "Danger", self._reset), "undo")
        data.add_row(f"Remove {APP_NAME}", "Puts your PC back first, then removes the program. You see the list before "
                     "anything happens.", button("Remove", "trash", "Danger", lambda: self.window.remove_app()), "trash")
        self.content.addWidget(data)
        self.finish()
        self.refresh()

    def _toggle(self, group, title, desc, icon_name, handler):
        t = ToggleSwitch()
        t.toggled.connect(handler)
        t.row = group.add_row(title, desc, t, icon_name)
        return t

    def _set(self, key, value):
        self.engine.settings.app[key] = value
        self.engine.save()

    def _theme(self, name):
        self._set("theme", name)
        self.window.apply_theme()

    def _startup(self, on):
        try:
            set_startup(on)
            self._set("start_with_windows", on)
        except OSError as exc:
            self.engine.notify("error", f"Couldn't change the startup setting: {exc}")
            self.refresh()

    def _start_menu(self, on):
        try:
            place.add() if on else place.remove()
        except OSError as exc:
            self.engine.notify("error", f"Couldn't change the Start menu: {plain_error(exc)}")
        self.refresh()

    def _troubleshoot(self):
        page = self.window.pages.get(f"game:{self.window.gid}")
        if page is not None:
            page.troubleshoot()

    def _release_notes(self):
        from .update import open_release_page
        open_release_page()

    def _report(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from ..updater import REPO
        QDesktopServices.openUrl(QUrl(f"https://github.com/{REPO}/issues/new/choose"))

    def _support_file(self):
        from ..support import create_support_file
        try:
            path = create_support_file(self.engine)
        except OSError as exc:
            self.engine.notify("error", f"Couldn't create the support file: {exc}")
            return
        self.engine.notify("success", f"Support file saved: {path.name} (on your Desktop).")
        reveal_file(path)

    def show_hotkeys(self):
        """Scroll so the Hotkeys group is in view (it sits below the fold on a 1280x800 window)."""
        QTimer.singleShot(0, lambda: self.ensureWidgetVisible(self.hotkeys_group, 0, 40))

    def _hotkeys_changed(self, _):
        choice = self.hotkey_combo.currentData()
        if choice and choice != self.engine.settings.app.get("hotkeys", "auto"):
            self.window.change_hotkeys(choice)

    def _hotkey_text(self):
        state = hotkeys.current()
        text = state.summary()
        if state.choice == "auto" and state.ok and not state.fell_back:
            text += " Automatic skips keys another program already uses."
        if state.active == "ctrl+shift":
            text += " Note: Ctrl+Shift+↑/↓ also select text in other programs while TrueStretch runs."
        return text, (None if state.ok else "warning")

    def _update_mode(self, mode):
        app = self.engine.settings.app
        app["auto_update"] = mode != "off"
        app["quiet_update"] = mode == "auto"
        self.engine.save()
        self.refresh()

    def _reset(self):
        box = QMessageBox(self)
        box.setWindowTitle(APP_NAME)
        box.setIcon(QMessageBox.Question)
        box.setText("Reset all TrueStretch settings to their defaults?")
        box.setInformativeText("Backups, your match history and your game files aren't touched.")
        reset = box.addButton("Reset settings", QMessageBox.DestructiveRole)
        box.addButton("Cancel", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is reset:
            self.engine.settings.reset()
            set_startup(False)
            self.window.apply_theme()
            self.engine.notify("success", "Settings reset.")
            self.engine.changed.emit()

    def refresh(self):
        app = self.engine.settings.app
        mode = update_mode(app)
        with quiet(self.update_seg):
            self.update_seg.set_value(mode)
        if self.update_hint is not None:
            self.update_hint.setText(UPDATE_HINTS[mode])
        with quiet(self.t_reports, self.t_status):
            self.t_reports.setChecked(bool(app.get("match_reports", True)))
            self.t_status.setChecked(bool(app.get("riot_status", True)))
        with quiet(self.theme_seg, self.language_seg, self.t_menu, self.t_startup, self.t_tray, self.t_notify, self.t_confirm):
            self.theme_seg.set_value(app["theme"])
            self.language_seg.set_value(app["language"])
            self.t_startup.setChecked(startup_enabled())
            self.t_menu.setChecked(place.listed())
            self.t_tray.setChecked(app["close_to_tray"])
            self.t_notify.setChecked(app["notifications"])
            self.t_confirm.setChecked(app["confirm_display_change"])
        active = hotkeys.current()
        fill_combo(self.hotkey_combo, [(f"{name} ({hotkeys.set_name(active.active)})" if key == "auto"
                                        and active.choice == "auto" else name, key)
                                       for key, name in hotkeys.CHOICES], app.get("hotkeys", "auto"))
        if self.hotkey_hint is not None:
            text, kind = self._hotkey_text()
            self.hotkey_hint.setText(text)
            self.hotkey_hint.setStyleSheet(f"color:{palette()['warning']};" if kind else "")


# ---------------------------------------------------------------------------
# About
# ---------------------------------------------------------------------------

RIOT_LEGAL = ("TrueStretch isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or "
              "anyone officially involved in producing or managing Riot Games properties. Riot Games, VALORANT, and "
              "all associated properties are trademarks or registered trademarks of Riot Games, Inc. Game icons are "
              "loaded from your own installation and are not distributed with TrueStretch.")

FAIR_PLAY = ("TrueStretch is a third-party app. It changes your Windows resolution, your graphics driver's scaling, the "
             "monitor drivers and the game's own settings file (backed up first). It never reads or changes game memory and "
             "never touches Vanguard. Riot doesn't officially support true stretched resolution, and some players have "
             "reported account penalties after using it. Nobody can promise anything for Riot: use it at your own risk.")


class AboutPage(Page):
    def __init__(self, engine, window):
        super().__init__(engine, window)
        logo = QLabel()
        logo.setPixmap(window.logo_pixmap(84))
        self.content.addLayout(hbox(logo, vbox(label(APP_NAME, "PageTitle"), label(f"Version {VERSION}", "Muted"),
                                               label(TAGLINE, "Muted"), spacing=2), None, spacing=20))
        how = Card()
        how.add(label("How it works", "H2"))
        for i, text in enumerate([
            "Before VALORANT starts: turns the monitor drivers off, adds the stretched resolution to your graphics "
            "driver and sets its scaling to full screen, and puts VALORANT on Windowed fullscreen + Fill.",
            "VALORANT starts at your screen's normal resolution, so menus and agent select look normal.",
            "As soon as a match (or the Range) has loaded, your desktop switches to the stretched resolution and "
            "the graphics card stretches it across the whole screen. When a match is found or you go back to the "
            "menu, it switches back first.",
            "Backs up every file before changing it, and a guard puts your normal resolution back even if "
            "TrueStretch crashes.",
        ], 1):
            num = label(f"{i}.", "H3")
            num.setFixedWidth(18)
            row = hbox(num, spacing=8)
            row.addWidget(label(text, "Muted", wrap=True), 1)
            how.add(row)
        self.content.addWidget(how)
        self.content.addWidget(Card().add(hbox(_icon_label("shield", "warning"), label("Fair play", "H2"), None),
                                          label(FAIR_PLAY, "Muted", wrap=True)))
        self.content.addWidget(Card().add(
            hbox(_icon_label("star", "accent"), label("Open source", "H2"), None),
            label(OPEN_SOURCE, "Muted", wrap=True),
            hbox(button("Star on GitHub", "star", None, open_github), None)))
        self.content.addWidget(Card().add(label("Legal", "H2"), label(RIOT_LEGAL, "Faint", wrap=True)))
        self.finish()


OPEN_SOURCE = ("TrueStretch is free and open source (GNU GPL v3): anyone can read exactly what it does, and every "
               "release is built from that code on GitHub. If it helps you, a star on GitHub helps other players "
               "find it.")


def open_github():
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    from ..updater import REPO
    QDesktopServices.openUrl(QUrl(f"https://github.com/{REPO}"))


def _icon_label(name, color_key):
    lbl = QLabel()
    lbl.setPixmap(icons.pixmap(name, palette()[color_key], 20))
    return lbl
