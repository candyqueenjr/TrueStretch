"""Optimize Max page: the first card says what your settings are worth now and after, with one line per group and one
button (optimize_board.py). A line opens its settings (what each is now, what it should be, why). Settings that an
update changed back stand on top. Under it: your own FPS before and after (fps_chart.py), what the last Optimize did,
and - folded - every setting with filters and the technical report. "Your changes" lists everything TrueStretch changed
(Undo per change, two-step Undo all). Scanning, applying and undoing run in the background."""

import threading
from datetime import datetime

from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (QCheckBox, QDialog, QFrame, QLabel, QMessageBox, QPlainTextEdit, QProgressBar,
                               QScrollArea, QWidget)

from .. import history, optimizer as opt
from ..paths import log
from ..system import count, plain_error, restart_windows
from . import icons
from .base_page import Page
from .fps_chart import FpsChart
from .optimize_board import Elided, GroupLine, ScorePanel, groups
from .responsive import Reflow
from .theme import palette
from .widgets import Badge, BriefLabel, Card, Segmented, button, clear_layout, divider, hbox, label, vbox

STATE_BADGE = {
    opt.DONE: ("Optimized", "success"), opt.IMPROVE: ("To do", "warning"), opt.OPTIONAL: ("Optional", "info"),
    opt.INFO: ("Info", "info"), opt.UNAVAILABLE: ("Not available", "info"), opt.IN_GAME: ("Set in game", "warning"),
}
LEVEL = {3: "High", 2: "Medium", 1: "Low"}
FILTERS = [("todo", "To do"), ("in_game", "Set in game"), ("optional", "Optional"), ("done", "Already optimal"),
           ("all", "Everything")]


def changes(n):
    return count(n, "change")


class _Bridge(QObject):
    progress = Signal(int, int, str)
    scanned = Signal(object)
    matches = Signal(object)
    applied = Signal(object)
    undone = Signal(object)


VALUE_MIN, VALUE_ONE_LINE = 110, 180     # NOW / TARGET column: at least this wide, wider up to one line of text
TITLE_ONE_LINE = 250        # row titles up to this width never wrap (a longer one shares the row with its badges)


class ItemRow(QFrame):
    """One setting. `badge`: its state as a tag (not needed where the place already says it)."""

    def __init__(self, page, item, changed, result=None, badge=True):
        super().__init__()
        self.setObjectName("Transparent")
        self.item = item
        p = palette()
        self.check = QCheckBox()
        self.check.setChecked(item.can_apply and item.id in page.selected)
        self.check.setEnabled(item.can_apply)
        self.check.setVisible(item.can_apply)
        self.check.setToolTip("Include this change when you press Optimize")
        self.check.setAccessibleName(f"Include: {item.title}")
        self.check.toggled.connect(lambda on, iid=item.id: page.select(iid, on))

        badge_text, kind = STATE_BADGE[item.state]
        self.title = label(item.title, "H3", wrap=True)     # a long title wraps instead of being cut
        self.title.ensurePolished()                         # ...but Qt wraps short ones too unless told their width
        wide = self.title.fontMetrics().horizontalAdvance(item.title) + 6
        self.title.setMinimumWidth(min(wide, TITLE_ONE_LINE))      # a long one wraps there, not after every word
        top = hbox(self.title, spacing=8)
        if badge and page.filter != item.state and not (page.filter == "todo" and item.state == opt.IMPROVE):
            top.addWidget(Badge(badge_text.upper(), kind))       # the chosen filter already says it otherwise
        if badge and item.id in changed:
            top.addWidget(Badge("CHANGED BY TRUESTRETCH", "info"))
        text = vbox(top, spacing=4)
        if item.impact and item.state not in (opt.UNAVAILABLE, opt.DONE):
            impact = Elided(name="Faint")                  # gives way first: never pushes the badge into the title
            impact.set(f"{item.impact} · {LEVEL[item.level].lower()} impact")
            top.addWidget(impact, 1)
        else:
            top.addStretch(1)
        if item.why:
            text.addWidget(BriefLabel(item.why))
        extra = [x for x in (item.note, item.blocked) if x]
        if extra:
            text.addWidget(label("  ·  ".join(extra), "Faint", wrap=True))
        if result is not None:
            ok, msg = result
            r = label(("Done and checked" if ok else f"Didn't work — {msg}") +
                      (" · restart your PC to finish" if ok and item.restart else ""), "H3")
            r.setStyleSheet(f"color:{p['success'] if ok else p['danger']};")
            r.setWordWrap(True)
            text.addWidget(r)
        # (The per-row "Technical details" toggle is gone since 3.5.0: every value it showed is in the Technical
        # report, and 75 rows each with a hidden block made the list heavier than it needed to be.)
        text.addStretch(1)
        values = hbox(spacing=18)
        for caption, value, color in (("NOW", item.current, p["text"]),
                                      ("TARGET", item.target, p["success"] if item.state == opt.DONE else p["text"])):
            col = vbox(label(caption, "Caption"), spacing=1)
            v = label(value, "H3")
            v.setWordWrap(True)
            # Short values ("Off now, on at sign-in", "2 of 3 on") stay on one line; only long ones wrap.
            v.ensurePolished()
            v.setMinimumWidth(max(VALUE_MIN, min(VALUE_ONE_LINE, v.fontMetrics().horizontalAdvance(value or "") + 6)))
            v.setMaximumWidth(210)
            v.setStyleSheet(f"color:{color};")
            col.addWidget(v)
            col.addStretch(1)          # NOW and TARGET stay on one line when one value wraps
            values.addLayout(col)
        actions = hbox(spacing=6)
        if badge and item.id in changed:
            actions.addWidget(button("Undo", "undo", None, lambda: page.undo([item.id])))
        if item.link:
            actions.addWidget(button("Get driver", "external", None,
                                     lambda: QDesktopServices.openUrl(QUrl(item.link))))
        if item.go:
            actions.addWidget(button(item.go[0], None, None, lambda: page.go(item.go[1])))
        actions.addStretch(1)
        side = vbox(values, actions, spacing=10)
        side.addStretch(1)

        body = Reflow(breakpoint=700, spacing=18)
        body.add(text, 1)
        body.add(side)
        row = hbox(spacing=14, margins=(20, 16, 20, 16))
        holder = QWidget()
        holder.setObjectName("Transparent")
        holder.setFixedWidth(18)
        holder.setLayout(vbox(self.check, None))
        row.addWidget(holder)
        row.addWidget(body, 1)
        self.setLayout(row)


class OptimizePage(Page):
    def __init__(self, engine, window):
        super().__init__(engine, window)
        self.opt = opt.Optimizer(engine)
        self.results = {}
        self.rows = []
        self.busy = False
        self._scanned = self._was_running = False
        self.filter = "todo"
        self.records = []                  # the match history, for the before / after picture
        self.open = set()                  # keys of the group lines that are open
        self.show_all = False              # the folded list with every setting
        self.selected = set()              # item ids ticked for Optimize - kept across filters and re-renders
        self.unticked = set()              # ids the player unticked on purpose (not re-ticked by the next scan)
        self.bridge = _Bridge()
        self.bridge.progress.connect(self._on_progress)
        self.bridge.scanned.connect(self._on_scanned)
        self.bridge.matches.connect(self._on_matches)
        self.bridge.applied.connect(self._on_applied)
        self.bridge.undone.connect(self._on_undone)

        engine.history_changed.connect(self._load_matches)
        self.add_header("Optimize Max", eyebrow="// Performance")

        hero = self.hero = Card(padding=22, spacing=14, accent=True)
        self.score = ScorePanel()
        self.btn_apply = button("Optimize", None, "Primary", self.apply_selected)
        self.btn_changes = button("Your changes", "undo", "Ghost", self.show_changes,
                                  "Everything TrueStretch changed on this PC. Undo one change or all of them")
        self.btn_leave = button("Leave them", None, "Ghost", self.leave_back,
                                "Keep these settings the way they are now. TrueStretch won't mention them again")
        self.undo_hint = label("Every change can be undone", "Faint")
        self.undo_hint.setAlignment(Qt.AlignCenter)
        left = QWidget()
        left.setObjectName("Transparent")
        left.setFixedWidth(230)
        left.setLayout(vbox(self.score, 6, self.btn_apply, self.btn_leave, self.btn_changes, self.undo_hint, None, spacing=8))
        self.headline = label("Checking your PC", "H1", wrap=True)
        self.headline_sub = label("", "Muted", wrap=True)
        self.btn_scan = button("Check again", "refresh", "Ghost", self.scan, "Read every setting again")
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress_text = label("", "Caption")
        head = hbox(spacing=12)
        head.addLayout(vbox(self.headline, self.headline_sub, spacing=2), 1)
        head.addWidget(self.btn_scan, 0, Qt.AlignTop)
        self.lines = {}
        self.board = vbox(spacing=0)
        right = vbox(head, self.progress, self.progress_text, 4, self.board, None, spacing=6)
        top = Reflow(breakpoint=700, spacing=34)
        top.add(left)
        top.add(right, 1)
        self.restart_note = label("", "H3", wrap=True)
        self.btn_restart = button("Restart now", "refresh", None, self.restart_pc,
                                  "Restarts Windows now so the changes above take effect")
        self.restart_row = QWidget()
        self.restart_row.setObjectName("Transparent")
        restart_layout = hbox(spacing=12)
        restart_layout.addWidget(self.restart_note, 1)
        restart_layout.addWidget(self.btn_restart, 0, Qt.AlignVCenter)
        self.restart_row.setLayout(restart_layout)
        self.restart_row.hide()
        hero.add(top, self.restart_row)
        self.content.addWidget(hero)

        self.result_box = vbox(spacing=0)
        self.result_holder = QWidget()
        self.result_holder.setObjectName("Transparent")
        self.result_holder.setLayout(self.result_box)
        self.result_holder.hide()
        self.content.addWidget(self.result_holder)

        self.proof = Card(padding=20, spacing=10)
        self.chart = FpsChart()
        self.proof_text = label("", "Muted", wrap=True)
        proof_foot = hbox(spacing=12)
        proof_foot.addWidget(self.proof_text, 1)
        proof_foot.addWidget(button("Your matches", "chart", "Ghost", lambda: self.go("matches")))
        self.proof.add(self.chart, proof_foot)
        self.proof.hide()
        self.content.addWidget(self.proof)
        self.last_run = None               # what the last Optimize did, for the result card (until dismissed)
        self.result_card = None
        self.changes_dialog = None

        self.filter_seg = Segmented(FILTERS, "todo")
        self.filter_seg.changed.connect(self._set_filter)
        report_btn = button("Technical report", "copy", "Ghost", self.show_report,
                            "Every value TrueStretch read and every change it made — for bug reports")
        bar = Reflow(breakpoint=640, spacing=10)
        bar.add(self.filter_seg)
        bar.add(None)
        bar.add(report_btn)
        self.bar = bar
        self.list = vbox(spacing=18)
        self.content.addLayout(vbox(bar, self.list, spacing=16))
        self.finish()
        self._set_busy(False)

    def select(self, item_id, on):
        self.select_many([item_id], on)

    def select_many(self, ids, on):
        for iid in ids:
            (self.selected.add if on else self.selected.discard)(iid)
            (self.unticked.discard if on else self.unticked.add)(iid)
        for row in self.rows:              # a setting can stand in its group and in the list below
            if row.item.id in ids and row.check.isChecked() != on:
                row.check.blockSignals(True)
                row.check.setChecked(on)
                row.check.blockSignals(False)
        self.update_count()

    def _sync_selection(self):
        """After a scan: everything that can be fixed is ticked, except what the player unticked or wants left alone, and
        changes that only finish after a PC restart (a new player shouldn't get a restart they didn't choose). What
        changed back was chosen before, restart included."""
        applicable = {i.id for i in self.opt.items if i.can_apply}
        todo = {i.id for i in self.opt.items if i.can_apply and i.state == opt.IMPROVE and not i.restart}
        todo = (todo | {i.id for i in self.opt.went_back()}) - self.opt.left_ids()
        self.selected = (self.selected & applicable) | (todo - self.unticked)

    def go(self, place):
        """The other part of TrueStretch a row is about."""
        if place == "restart":
            self.restart_pc()
        elif place == "power":
            self.window.show_game("valorant", "power")
        else:
            self.window.navigate(place)

    def leave_back(self):
        ids = [i.id for i in self.opt.went_back()]
        self.opt.leave(ids)
        self.selected -= set(ids)
        self.render()

    def show_report(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("TrueStretch — Technical report")
        dialog.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        dialog.resize(860, 620)
        report = QPlainTextEdit(self.opt.report())
        report.setReadOnly(True)
        report.setStyleSheet('font-family:"Cascadia Mono","Consolas"; font-size:9pt;')
        dialog.setLayout(vbox(
            label("Every value TrueStretch read, where it read it, and every change made this session. Your Riot "
                  "account ID is hidden.", "Muted", wrap=True),
            report,
            hbox(button("Copy", "copy", None, self.copy_report),
                 button("Save to Desktop", "download", None, self.save_report), None,
                 button("Close", None, None, dialog.accept), spacing=8),
            spacing=12, margins=(20, 18, 20, 16)))
        dialog.exec()

    # ---- scanning (background) ----------------------------------------------
    def showEvent(self, event):
        super().showEvent(event)
        if not self._scanned and not self.busy:
            self.scan()

    def scan(self):
        if self.busy:
            return
        self._set_busy(True, "Starting scan")

        def work():
            try:
                self.opt.scan(lambda i, n, text: self.bridge.progress.emit(i, n, text))
            except Exception:
                log.exception("Optimize scan failed")
            self._read_matches()
            self.bridge.scanned.emit(None)

        threading.Thread(target=work, name="optimize-scan", daemon=True).start()

    def _read_matches(self):
        """In a worker thread: the match history, for the before / after picture."""
        try:
            records, _ = history.refresh_for(self.engine)
        except Exception:
            log.exception("Reading the matches for Optimize failed")
            records = history.load()
        self.bridge.matches.emit(records)

    def _load_matches(self):
        if self._scanned:
            threading.Thread(target=self._read_matches, name="optimize-matches", daemon=True).start()

    def _on_matches(self, records):
        self.records = records
        if self._scanned and not self.busy:
            self._render_proof()

    def _on_progress(self, i, n, text):
        self.progress.setRange(0, n)
        self.progress.setValue(i)
        self.progress_text.setText(f"CHECKING {i + 1}/{n} · {text.upper()}" if i < n else "DONE")

    def _on_scanned(self, _):
        self._scanned = True
        self._sync_selection()
        self._set_busy(False)
        self.render()
        self._tell_back()

    def _tell_back(self):
        """Say it once when something changed back - not at every check, and not to someone looking at it already."""
        back = self.opt.went_back()
        told = self.engine.settings.app.get("told_back", [])
        now = sorted(f"{i.id}={i.current}" for i in back)
        if now != told:
            self.engine.settings.app["told_back"] = now
            self.engine.settings.save()
            if set(now) - set(told) and not self.isVisible():
                self.window.tell_back(len(back))

    def _set_busy(self, busy, text=""):
        self.busy = busy
        self.progress.setVisible(busy)
        self.progress_text.setVisible(busy)
        if busy:
            self.progress.setRange(0, 0)
            self.progress_text.setText(text.upper())
        for b in (self.btn_scan, self.btn_changes, self.btn_apply, self.btn_leave):
            b.setEnabled(not busy)
        for line in self.lines.values():
            line.setEnabled(not busy)
        if busy:
            self.headline.setText("Checking your PC" if text.startswith("Starting") else text)
            self.headline_sub.setText("")
        if not busy:
            self.update_count()
            self._update_changes_button()

    # ---- rendering ------------------------------------------------------------
    def _toggle_line(self, key):
        if key == "right":
            self.show_all = not self.show_all
            if self.show_all:
                self.filter = "all"
                self.filter_seg.set_value("all")
        else:
            self.open ^= {key}
        self.render()

    def _set_filter(self, key):
        self.filter = key
        self.render()

    def _matches(self, item):
        if self.filter == "all":
            return True
        if self.filter == "todo":
            return item.state == opt.IMPROVE          # what Optimize can do; the game's own settings have their tab
        return item.state == self.filter

    def render(self):
        items = self.opt.items
        changed = self.opt.changed_ids()
        clear_layout(self.list)
        self.rows = []
        p = palette()
        counts = {k: sum(1 for i in items if i.state == k) for k in ("improve", "optional", "done", "in_game")}
        counts["todo"], counts["all"] = counts["improve"], len(items)          # = the rows each tab shows
        for key, text in FILTERS:
            self.filter_seg.set_text(key, f"{text}  {counts[key]}" if items else text)
        self._render_board(changed)
        self._render_scan_info()
        self._render_proof()
        clear_layout(self.result_box)
        self.result_card = None
        if self.last_run:
            self.result_card = ResultCard(self, self.last_run)
            self.result_box.addWidget(self.result_card)
        self.result_holder.setVisible(bool(self.last_run))
        self.bar.setVisible(self.show_all)
        if not self.show_all:
            self._finish_render()
            return
        order = {opt.IMPROVE: 0, opt.OPTIONAL: 1, opt.INFO: 2, opt.IN_GAME: 3, opt.DONE: 4, opt.UNAVAILABLE: 5}
        shown_any = False
        for group in opt.GROUPS:
            group_items = [i for i in items if i.group == group and self._matches(i)]
            if not group_items:
                continue
            shown_any = True
            group_items.sort(key=lambda i: (order[i.state], -i.level))
            card = Card(padding=0, spacing=0)
            todo = sum(1 for i in group_items if i.state == opt.IMPROVE)
            all_good = all(i.state in (opt.DONE, opt.UNAVAILABLE) for i in group_items)
            head = hbox(label(group, "H2"), None,
                        label(f"{todo} to do" if todo else ("All good" if all_good else ""), "Caption"),
                        margins=(20, 16, 20, 14))
            card.body.addLayout(head)
            group_note = next((i.group_note for i in group_items if i.group_note), "")
            if group_note:                       # said once here, so the rows don't repeat it
                card.body.addWidget(_note(group_note))
            for item in group_items:
                card.body.addWidget(divider())
                row = ItemRow(self, item, changed, self.results.get(item.id))
                self.rows.append(row)
                card.body.addWidget(row)
            self.list.addWidget(card)
        if not shown_any and items:
            empty = Card(padding=24)
            if self.filter == "todo":
                empty.add(hbox(_icon("check-circle", p["success"], 24),
                               vbox(label("Nothing left to do", "H2"),
                                    label("Every setting TrueStretch can check is already at its best for VALORANT. "
                                          "Optional changes are under Optional.", "Muted", wrap=True), spacing=3),
                               None, spacing=14))
            else:
                empty.add(label("Nothing here right now.", "Muted"))
            self.list.addWidget(empty)
        self._finish_render()

    def _finish_render(self):
        self.update_count()
        self._update_changes_button()
        self.settle_now()

    def _render_board(self, changed):
        """The headline and one line per group."""
        clear_layout(self.board)
        self.lines = {}
        items = self.opt.items
        back = self.opt.went_back()
        rest = [i for i in items if i not in back]
        todo = [i for i in rest if i.state == opt.IMPROVE]
        in_game = [i for i in items if i.state == opt.IN_GAME]
        n, running = len(back), bool(self.engine.running.get("valorant"))
        if back:
            head = f"{n} setting{'s' if n != 1 else ''} changed back"
            sub = "An update of Windows, a driver or a program can do that. One click sets " + \
                  ("them again." if n != 1 else "it again.")
        elif todo:
            n = len(todo)
            head = f"{n} setting{'s hold' if n != 1 else ' holds'} VALORANT back"
            sub = "Untick what you want to keep. Nothing changes until you press Optimize."
        else:
            head = "Your PC is ready for VALORANT" if items else "Not checked yet"
            sub = ("The rest is inside the game." if in_game else "Every setting is at its best.") if items else ""
        if running and any(i.blocked for i in items):
            sub = "VALORANT is running. Its own files can be changed once it's closed."
        self.headline.setText(head)
        self.headline_sub.setText(sub)
        self.headline_sub.setVisible(bool(sub))
        self.btn_leave.setVisible(bool(back))
        entries = [("back", "Changed back", back, "back", 0)] if back else []
        entries += [(g, g, mine, "fix", right) for g, mine, right in groups(rest)]
        if in_game:
            entries.append(("game", "In the game", in_game, "game", 0))
        if items:
            right = sum(1 for i in items if i.state == opt.DONE)
            entries.append(("right", f"{right} already right", [], "right", right))
        for key, title, mine, kind, right in entries:
            is_open = self.show_all if key == "right" else key in self.open
            line = GroupLine(key, title, mine, kind, right, is_open)
            line.toggled.connect(self._toggle_line)
            line.ticked.connect(self.select_many)
            self.board.addWidget(divider())
            self.board.addWidget(line)
            self.lines[key] = line
            if is_open and mine:
                note = next((i.group_note for i in mine if i.group_note), "")
                if note:
                    line.rows.addWidget(_note(note))
                for item in mine:
                    row = ItemRow(self, item, changed, self.results.get(item.id), badge=False)
                    self.rows.append(row)
                    line.rows.addWidget(row)

    def _render_proof(self):
        """The player's own FPS before and after, once there is something Optimize Max did."""
        ba = history.before_after(self.records) if self.records else None
        self.proof.setVisible(bool(ba and (ba["on"] or self.opt.changed_ids())))
        if ba:
            kind, text = history.verdict(ba)
            self.chart.set_comparison(ba)
            self.proof_text.setText(text)

    def _update_changes_button(self):
        n = len(self.opt.changed_ids())
        self.btn_changes.setText(f"Your changes ({n})" if n else "Your changes")
        self.btn_changes.setEnabled(bool(n) and not self.busy)
        self.btn_changes.setVisible(bool(n))
        self.undo_hint.setVisible(not n)
        self.btn_changes.updateGeometry()

    def show_changes(self):
        if not self.opt.changed_ids():
            return
        self.changes_dialog = ChangesDialog(self)
        self.changes_dialog.exec()
        self.changes_dialog = None

    def _show_result(self):
        if self.result_card is not None:
            self.ensureWidgetVisible(self.result_card, 0, 40)

    def show_item(self, iid):
        """Scroll to one row, whatever is folded."""
        self.show_all = True
        self.filter = "all"
        self.filter_seg.set_value("all")
        self.render()
        row = next((r for r in reversed(self.rows) if r.item.id == iid), None)
        if row is not None:
            QTimer.singleShot(50, lambda: self.ensureWidgetVisible(row, 0, 80))
        return row

    def dismiss_result(self):
        self.last_run = None
        self.render()

    def _render_scan_info(self):
        self._was_running = bool(self.engine.running.get("valorant"))
        when = self.opt.scanned_at.strftime("%H:%M") if self.opt.scanned_at else "—"
        self.btn_scan.setToolTip(f"Read every setting again. Last time: {when}, {count(len(self.opt.items), 'setting')}")
        running = self.engine.running.get("valorant")
        pending = self.opt.restart_pending()
        self.restart_row.setVisible(bool(pending))
        if pending:
            self.restart_note.setText("Restart your PC to finish: " + ", ".join(pending[:4])
                                      + (f" and {len(pending) - 4} more" if len(pending) > 4 else ""))
            self.restart_note.setStyleSheet(f"color:{palette()['warning']};")
            self.btn_restart.setEnabled(not running)          # never restart under a running game
            self.btn_restart.setToolTip("Close VALORANT first" if running else
                                        "Restarts Windows now so the changes above take effect")

    def restart_pc(self):
        """Restart Windows after asking. Programs with unsaved work can still stop it (no /f)."""
        if self.engine.running.get("valorant"):
            return
        box = QMessageBox(self)
        box.setWindowTitle("Restart your PC?")
        box.setIcon(QMessageBox.Question)
        box.setText("Restart your PC now to finish the changes?")
        box.setInformativeText("Save your work first — Windows closes every program. TrueStretch starts again "
                               "with Windows if you turned that on.")
        ok = box.addButton("Restart now", QMessageBox.AcceptRole)
        box.addButton("Later", QMessageBox.RejectRole)
        box.setDefaultButton(ok)
        box.exec()
        if box.clickedButton() is not ok:
            return
        try:
            restart_windows()
        except OSError as exc:
            from ..system import plain_error
            self.window.toast.show_message("error", f"Windows didn't restart: {plain_error(exc)}")

    def _applicable_selected(self):
        return [i.id for i in self.opt.items if i.can_apply and i.id in self.selected]

    def update_count(self):
        chosen = self._applicable_selected()
        n = len(chosen)
        if self.opt.items:
            self.score.set(self.opt.score(), self.opt.score(after=chosen))
        else:
            self.score.set(None)
        for line in self.lines.values():
            line.show_ticks(self.selected)
        back = {i.id for i in self.opt.went_back()} if n else set()
        again = bool(n) and set(chosen) <= back
        self.btn_apply.setText(("Set again" if again else "Optimize") + (f" ({n})" if n else ""))
        self.btn_apply.setEnabled(bool(n) and not self.busy)
        self.btn_apply.setVisible(bool(n) or any(i.can_apply and i.state == opt.IMPROVE for i in self.opt.items))
        self.btn_apply.updateGeometry()

    # ---- actions (background) --------------------------------------------------
    def apply_selected(self):
        self.apply(self._applicable_selected())

    def apply(self, ids):
        if not ids or self.busy:
            return
        self._score_before = self.opt.score()
        self._set_busy(True, f"Applying {changes(len(ids))} and checking each one")
        hwnd = int(self.window.winId())

        def work():
            try:
                results = self.opt.apply(ids, hwnd)
            except Exception as exc:
                log.exception("Optimize apply failed")
                results = exc
            self.bridge.applied.emit(results)

        threading.Thread(target=work, name="optimize-apply", daemon=True).start()

    def _on_applied(self, results):
        self._set_busy(False)
        if isinstance(results, Exception):
            self.engine.notify("error", f"Couldn't apply: {plain_error(results)}")
            results = []
        self.results = {item.id: (ok, msg) for item, ok, msg in results}
        self._sync_selection()
        good = sum(1 for _, ok, _ in results if ok)
        bad = len(results) - good
        restart = any(ok and item.restart for item, ok, _ in results)
        self.last_run = summarize(results) if results else None
        if self.last_run:                  # on a small window the card is below the fold: bring it into view
            self.last_run["score"] = (getattr(self, "_score_before", None), self.opt.score())
            QTimer.singleShot(0, self._show_result)
        if results:
            self.engine.notify("success" if not bad else "warning",
                               f"{changes(good)} applied and verified" + (f", {bad} didn't work" if bad else "")
                               + (". Restart your PC to finish." if restart else "."))
        self.render()

    def undo(self, ids):
        if self.busy:
            return
        self._set_busy(True, "Putting the original values back")
        hwnd = int(self.window.winId())

        def work():
            try:
                done = self.opt.undo(ids, hwnd)
            except Exception:
                log.exception("Optimize undo failed")
                done = None
            self.bridge.undone.emit(done)

        threading.Thread(target=work, name="optimize-undo", daemon=True).start()

    def _on_undone(self, done):
        self._set_busy(False)
        self.results = {}
        self.last_run = None
        failed = list(self.opt.last_undo_failed)
        if done is None:
            self.engine.notify("error", "Undo didn't work — nothing was changed. Details are in the Technical report.")
        elif failed:
            self.engine.notify("warning", f"{changes(len(done))} put back. Couldn't put back right now: "
                                          + ", ".join(failed[:3]) + (" …" if len(failed) > 3 else "") + ".")
        else:
            self.engine.notify("success", f"{changes(len(done))} put back to how they were.")
        self._sync_selection()
        self.render()

    def copy_report(self):
        QGuiApplication.clipboard().setText(self.opt.report())
        self.engine.notify("success", "Report copied — paste it into a bug report.")

    def save_report(self):
        from ..support import _desktop
        path = _desktop() / f"TrueStretch-optimize-report-{datetime.now():%Y%m%d-%H%M%S}.txt"
        path.write_text(self.opt.report(), encoding="utf-8")
        self.engine.notify("success", f"Saved {path.name} on your Desktop.")

    def refresh(self):
        """Keeps "VALORANT is running" current; the board only follows when that changed."""
        if self._scanned and not self.busy:
            running = bool(self.engine.running.get("valorant"))
            if running != self._was_running:
                self.render()
            self._render_scan_info()


def summarize(results):
    """What the result card shows: [(item, ok, msg)] -> {done: [item], failed: [(item, msg)], restart: [title],
    impacts: [(impact, count)] most common first, by_impact: [(impact, [titles])] in the same order, time}."""
    done = [item for item, ok, _ in results if ok]
    failed = [(item, msg) for item, ok, msg in results if not ok]
    groups = {}
    for item in done:
        groups.setdefault(item.impact or "Other", []).append(item.title)
    order = sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0] == "Other", kv[0]))
    return {"done": done, "failed": failed, "restart": [i.title for i in done if i.restart],
            "impacts": [(impact, len(titles)) for impact, titles in order], "by_impact": order,
            "time": datetime.now()}


class ResultCard(QFrame):
    """Shown at the top of the list after Optimize: the rows that were fixed leave the To do view, so without this
    the only feedback was a toast that disappears after a few seconds."""

    def __init__(self, page, run):
        super().__init__()
        self.setObjectName("Card")
        p = palette()
        done, failed = run["done"], run["failed"]
        total = len(done) + len(failed)
        ok_all = not failed
        if done and ok_all:
            title = f"{len(done)} change{'s' if len(done) != 1 else ''} done and checked"
        elif done:
            title = f"{len(done)} of {total} changes worked"
        else:
            title = "Nothing could be changed"
        head = hbox(_icon("check-circle" if done else "alert", p["success"] if ok_all else p["warning"], 22),
                    label(title, "H2"), spacing=12)
        before, after = run.get("score") or (None, None)
        if done and before is not None and after is not None and after > before:
            gain = Badge(f"SCORE {before} → {after}", "success")
            gain.setToolTip("Your optimization score before and after these changes.")
            head.addWidget(gain, 0, Qt.AlignVCenter)
        head.addStretch(1)
        head.addWidget(button("Dismiss", None, "Subtle", page.dismiss_result))
        body = vbox(head, spacing=8, margins=(20, 16, 20, 16))
        if done:
            body.addWidget(label("TrueStretch read every setting back after changing it. What each change does for "
                                 "you:", "Muted", wrap=True))
            # One line per effect: the badge says what it improves, the text names the changes that do it (until
            # 3.5.0 the badges only carried a count and the names were one long list).
            for impact, titles in run.get("by_impact", []):
                names = ", ".join(titles[:5]) + (f" and {len(titles) - 5} more" if len(titles) > 5 else "")
                tag = Badge(impact.upper(), "success")
                tag.setMinimumWidth(140)
                line = hbox(tag, label(names, "Muted", wrap=True), spacing=10)
                line.setAlignment(tag, Qt.AlignTop)
                line.setStretch(1, 1)
                body.addLayout(line)
        for item, msg in failed[:5]:
            r = label(f"✖  {item.title} — {msg or 'Windows did not accept the change'}", "Muted", wrap=True)
            r.setStyleSheet(f"color:{p['danger']};")
            body.addWidget(r)
        if run["restart"]:                 # the score card keeps the reminder until Windows has restarted
            body.addWidget(label("Some changes finish after a restart — see the reminder above.", "Muted",
                                 wrap=True))
        if done:
            body.addWidget(label("Changed your mind? Undo any of them in Your changes.", "Faint", wrap=True))
        self.setLayout(body)


class ChangesDialog(QDialog):
    """Every change TrueStretch made that is still in place: what, when, from → to, Undo per change, and Undo all
    behind a second click (it used to be one click on the main card, with no way back)."""

    def __init__(self, page):
        super().__init__(page)
        self.page = page
        self.setWindowTitle("TrueStretch — Your changes")
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.resize(720, 560)
        self.changes = page.opt.changes()
        self.back = {i.id: i.current for i in page.opt.went_back()}
        n = len(self.changes)
        rows = vbox(spacing=0)
        self.undo_buttons = {}
        for c in self.changes:
            rows.addWidget(divider())
            rows.addWidget(self._row(c))
        rows.addStretch(1)
        holder = QWidget()
        holder.setObjectName("Transparent")
        holder.setLayout(rows)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(holder)
        self.btn_all = button(f"Undo all {n}", "undo", "Ghost", self._undo_all_clicked)
        self.confirm_text = label("", "Faint", wrap=True)
        self.setLayout(vbox(
            label(f"{n} change{'s' if n != 1 else ''} by TrueStretch", "H2"),
            label("Everything Optimize Max changed on this PC, newest first. Undo puts the exact value from before "
                  "back — even if a later scan no longer shows the setting.", "Muted", wrap=True),
            scroll, self.confirm_text,
            hbox(self.btn_all, None, button("Close", None, None, self.reject), spacing=8),
            spacing=12, margins=(22, 20, 22, 18)))

    def _row(self, c):
        w = QFrame()
        w.setObjectName("Transparent")
        text = vbox(spacing=2)
        top = hbox(label(c["title"], "H3"), spacing=8)
        if c["restart_pending"]:
            top.addWidget(Badge("RESTART TO FINISH", "warning"))
        if c["id"] in self.back:
            top.addWidget(Badge("CHANGED BACK", "warning"))
        top.addStretch(1)
        text.addLayout(top)
        bits = []
        if c["from"] or c["to"]:
            bits.append(f"{c['from'] or '?'} → {c['to'] or '?'}")
        if c["group"]:
            bits.append(c["group"])
        if c["time"]:
            bits.append("changed " + _when(c["time"]))
        if bits:
            text.addWidget(label("  ·  ".join(bits), "Faint", wrap=True))
        undo = button("Undo", "undo", None, lambda _checked=False, iid=c["id"]: self._undo([iid]))
        undo.setAccessibleName(f"Undo: {c['title']}")
        self.undo_buttons[c["id"]] = undo
        lay = hbox(text, undo, spacing=12, margins=(4, 10, 4, 10))
        lay.setStretch(0, 1)
        w.setLayout(lay)
        return w

    def _undo_all_clicked(self):
        if not self.btn_all.property("armed"):
            self.btn_all.setProperty("armed", True)
            self.btn_all.setText(f"Yes, undo all {len(self.changes)}")
            self.confirm_text.setText("Every setting above goes back to how it was before TrueStretch. Click again "
                                      "to confirm.")
            return
        self._undo(None)

    def _undo(self, ids):
        self.accept()
        self.page.undo(ids)


def _when(t):
    today = datetime.now().date()
    if t.date() == today:
        return f"today {t:%H:%M}"
    return f"{t:%d %b %Y}".lstrip("0")


def _icon(name, color, size):
    ic = QLabel()
    ic.setPixmap(icons.pixmap(name, color, size))
    ic.setAlignment(Qt.AlignTop)
    return ic


def _note(text):
    w = QFrame()
    w.setObjectName("Transparent")
    ic = QLabel()
    ic.setPixmap(icons.pixmap("info", palette()["info"], 16))
    lay = hbox(ic, label(text, "Muted", wrap=True), spacing=10, margins=(20, 0, 20, 14))
    lay.setStretch(1, 1)
    w.setLayout(lay)
    return w
