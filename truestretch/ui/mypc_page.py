"""My PC: hardware, screens and a plain-language health check with one-click fixes."""

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QGridLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QWidget

from .. import APP_NAME, VERSION, display, displayconfig, doctor, health
from ..language import tr
from ..paths import DATA_DIR, LOG_DIR, log
from ..system import open_path
from . import icons
from .base_page import Page, check_again_button
from .theme import palette
from .widgets import Badge, BriefLabel, Card, button, clear_layout, divider, hbox, label, vbox

SCALING_WORDS = {1: "none", 2: "centred (black bars)", 3: "stretched to full screen",
                 4: "keeps the aspect ratio (black bars)", 5: "custom", 128: "driver default"}
STATUS_ICON = {health.GOOD: ("check-circle", "success"), health.WARN: ("alert", "warning"),
               health.BAD: ("x-circle", "danger"), health.INFO: ("info", "info")}


class HardwareCard(Card):
    def __init__(self, icon_name, caption):
        super().__init__(padding=16, spacing=4)
        self.icon_name = icon_name
        self.icon = QLabel()
        self.value = label("", "H3", wrap=True)
        self.sub = label("", "Faint", wrap=True)
        self.add(hbox(self.icon, label(caption.upper(), "Caption"), None, spacing=8), 4, self.value, self.sub)
        self.body.addStretch(1)

    def set(self, value, sub=""):
        self.icon.setPixmap(icons.pixmap(self.icon_name, palette()["accent"], 18))
        self.value.setText(value)
        self.sub.setText(sub)
        self.sub.setVisible(bool(sub))


class HealthRow(QWidget):
    def __init__(self, item, on_fix):
        super().__init__()
        self.setObjectName("Transparent")
        p = palette()
        name, color = STATUS_ICON[item.status]
        ic = QLabel()
        ic.setPixmap(icons.pixmap(name, p[color], 20))
        ic.setFixedWidth(24)
        ic.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
        text = vbox(label(item.title, "H3", wrap=True), BriefLabel(item.detail), spacing=3)
        row = hbox(ic, spacing=14, margins=(20, 14, 20, 14))
        row.addLayout(text, 1)
        if item.fix:
            kind = "Primary" if item.status == health.BAD else None
            row.addWidget(button(item.fix_label, None, kind, lambda: on_fix(item)), 0, Qt.AlignVCenter)
        self.setLayout(row)


class MyPcPage(Page):
    def __init__(self, engine, window, game_id):
        super().__init__(engine, window)
        self.gid = game_id
        self.add_header("My PC", "What needs your attention first, then what's fine.",
                        hbox(check_again_button(window),
                             button("Copy report", "copy", "Ghost", self._copy), spacing=8), eyebrow="// This PC")

        self.summary = Card(padding=20)
        self.summary_icon = QLabel()
        self.summary_title = label("", "H2")
        self.summary_detail = label("", "Muted", wrap=True)
        self.summary_badges = hbox(spacing=6)
        text = vbox(self.summary_title, self.summary_detail, self.summary_badges, spacing=6)
        row = hbox(self.summary_icon, spacing=16)
        row.addLayout(text, 1)
        self.summary.add(row)
        self.content.addWidget(self.summary)

        # What needs the player comes right after the verdict; it used to be three screens down, under the
        # hardware and every passed check.
        self._show_passed = False
        self.health_box = vbox(spacing=18)
        self.content.addLayout(self.health_box)

        from .responsive import ResponsiveGrid
        grid = ResponsiveGrid(min_width=230, max_cols=4, spacing=12)
        self.hw = {
            "cpu": HardwareCard("sliders", "Processor"),
            "gpu": HardwareCard("monitor", "Graphics"),
            "ram": HardwareCard("archive", "Memory"),
            "os": HardwareCard("shield", "System"),
        }
        for card in self.hw.values():
            grid.add(card)
        self.content.addWidget(grid)

        self.screens = Card(padding=0, spacing=0)
        self.content.addWidget(self.screens)
        self._build_doctor()
        # 3.7.2: technical details + activity were two always-open cards (11 file paths and an often empty 200 px
        # list) at the bottom of the page. They are for support, and Copy report already carries both: one folded
        # "For support" card now, opened with Show.
        support = Card()
        self.support_toggle = button("Show", None, "Ghost", self._toggle_support)
        support.add(hbox(label("For support", "H2"), None, self.support_toggle, spacing=8),
                    label("File paths, versions and what TrueStretch did lately. Copy report includes all of it.",
                          "Muted", wrap=True))
        self.support_box = QWidget()
        self.support_box.setObjectName("Transparent")
        self.tech = Card(padding=0)
        self.tech.setObjectName("Transparent")     # a plain block inside the support card
        self.activity = QListWidget()
        self.activity.setMinimumHeight(200)
        self.support_box.setLayout(vbox(
            self.tech, divider(),
            hbox(label("Activity", "H3"), None,
                 button("Open log folder", "folder", "Ghost", lambda: open_path(LOG_DIR))),
            self.activity, spacing=10))
        self.support_box.setVisible(False)
        support.add(self.support_box)
        self.content.addWidget(support)
        self.finish()
        self.refresh()

    # ---- crashes & error codes (read-only) ----------------------------------

    def _build_doctor(self):
        """VALORANT crashes & error codes: how the last game sessions ended, crash reports, and Riot's meaning for an
        error code the player types. Reads VALORANT's own files only."""
        card = Card(spacing=10)
        card.add(label("VALORANT crashes & error codes", "H2"),
                 label("Did VALORANT close properly lately, and what does an error code mean? TrueStretch only reads "
                       "the game's own logs and crash reports.", "Muted", wrap=True))
        self.doc_icon = QLabel()
        self.doc_icon.setFixedWidth(24)
        self.doc_icon.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
        self.doc_title = label("", "H3", wrap=True)
        self.doc_detail = label("", "Muted", wrap=True)
        self.doc_folder = button("Open crash folder", "folder", "Ghost", self._open_crashes)
        status = hbox(self.doc_icon, spacing=14)
        status.addLayout(vbox(self.doc_title, self.doc_detail, spacing=3), 1)
        status.addWidget(self.doc_folder, 0, Qt.AlignVCenter)
        card.add(status, divider())
        self.code_input = QLineEdit()
        self.code_input.setPlaceholderText("Error code, e.g. VAN 9003 or 29")
        self.code_input.setMaximumWidth(280)
        self.code_input.returnPressed.connect(self._explain)
        self.code_input.textChanged.connect(lambda t: None if t.strip() else self._show_answer(None))
        card.add(hbox(label("Got an error code?", "H3"), None, self.code_input,
                      button("Explain", "info", None, self._explain), spacing=8))
        self.code_title = label("", "H3", wrap=True)
        self.code_fix = label("", "Muted", wrap=True)
        self.code_link = button("Riot's guide", "external", "Link", self._open_guide)
        self.code_box = QWidget()
        self.code_box.setObjectName("Transparent")
        self.code_box.setLayout(vbox(self.code_title, self.code_fix, hbox(self.code_link, None), spacing=4))
        self.code_box.hide()
        card.add(self.code_box)
        self._answer = None
        self.content.addWidget(card)

    def _explain(self):
        answer = doctor.explain(self.code_input.text())
        if answer is None:
            self.code_title.setText("Type the code VALORANT showed, for example VAN 9003, VAL 29 or just 29.")
            self.code_fix.setText("")
            self.code_link.hide()
            self.code_box.show()
            self._answer = None
            return
        self._show_answer(answer)

    def _show_answer(self, answer):
        self._answer = answer
        if answer is None:
            self.code_box.hide()
            return
        self.code_title.setText(f"{answer.code}: {answer.meaning}")
        self.code_fix.setText(answer.fix)
        self.code_link.show()
        self.code_box.show()

    def _open_guide(self):
        if self._answer:
            QDesktopServices.openUrl(QUrl(self._answer.url))

    def _crash_dir(self):
        from ..games.valorant import LOG_DIR
        return LOG_DIR, LOG_DIR.parent / "Crashes"

    def _open_crashes(self):
        open_path(self._crash_dir()[1])

    def _refresh_doctor(self, p):
        log_dir, _ = self._crash_dir()
        rep = doctor.report(log_dir, running=bool(self.engine.running.get(self.gid)))
        bad = rep.unexpected
        when = (lambda d: d.strftime("%d %b, %H:%M") if d else "unknown time")
        if not rep.sessions and not rep.crashes:
            icon, color = "info", "info"
            title = "No VALORANT sessions to look at yet"
            detail = "Once you've played, this shows whether VALORANT closed properly."
        elif bad or rep.crashes:
            icon, color = "alert", "warning"
            parts = []
            if bad:
                times = "once" if len(bad) == 1 else ("twice" if len(bad) == 2 else f"{len(bad)} times")
                span = f"{len(rep.sessions)} sessions" if len(rep.sessions) > 1 else "session"
                parts.append(f"closed unexpectedly {times} in your last {span} (latest {when(bad[0].ended)})")
            if rep.crashes:
                c = rep.crashes[0]
                parts.append(f"left {len(rep.crashes)} crash report{'s' if len(rep.crashes) > 1 else ''} "
                             f"(latest {when(c.when)}: {c.cause.lower()})")
            title = "VALORANT " + " and ".join(parts)
            advice = rep.crashes[0].advice if rep.crashes else ("Update your graphics driver, undo any overclock and "
                                                                  "close overlay programs.")
            detail = (advice + " A closed window, Task Manager or a power cut also counts as unexpected."
                      if bad else advice)
        else:
            icon, color = "check-circle", "success"
            n = len(rep.sessions)
            title = f"Your last {n} VALORANT session{'s' if n > 1 else ''} closed normally"
            detail = "No crash reports."
        self.doc_icon.setPixmap(icons.pixmap(icon, p[color], 20))
        self.doc_title.setText(title)
        self.doc_detail.setText(detail)
        self.doc_folder.setVisible(bool(rep.crashes))

    # ---- refresh ----------------------------------------------------------

    def refresh(self):
        engine, pc = self.engine, self.engine.pc
        p = palette()
        items = health.checks(engine, self.gid, self._optimizer())
        counts = health.summary(items)

        # summary
        clear_layout(self.summary_badges)
        level, title = health.verdict(items)
        icon, color = STATUS_ICON[level]
        self.summary_icon.setPixmap(icons.pixmap(icon, p[color], 40))
        self.summary_title.setText(title)
        when = pc.scanned_at.strftime("%H:%M") if pc.scanned_at else "just now"
        self.summary_detail.setText(f"Game, screens, graphics and Windows checked at {when}.")
        self.summary_detail.setToolTip("FPS settings are on the Optimize page.")
        for status, text, kind in ((health.GOOD, "good", "success"), (health.WARN, "to look at", "warning"),
                                   (health.BAD, "to fix", "danger"), (health.INFO, "tips", "info")):
            if counts[status]:
                self.summary_badges.addWidget(Badge(f"{counts[status]} {text}", kind))
        self.summary_badges.addStretch(1)

        # hardware
        self.hw["cpu"].set(pc.cpu.replace("(R)", "").replace("(TM)", "") or "Unknown",
                           f"{pc.cores} threads" if pc.cores else "")
        if pc.gpus:
            main = pc.gpus[0]
            sub = f"Driver {main.friendly_driver}" + (f" · {main.vram_gb:g} GB" if main.vram_gb else "")
            if len(pc.gpus) > 1:
                sub += f"\nAlso: {', '.join(g.name for g in pc.gpus[1:])}"
            self.hw["gpu"].set(main.name, sub)
        else:
            self.hw["gpu"].set("Unknown")
        self.hw["ram"].set(f"{round(pc.ram_gb)} GB" if pc.ram_gb else "Unknown",
                           "Laptop" + (f" · battery {pc.battery_percent}%" if pc.battery_percent is not None else "")
                           if pc.laptop else "Desktop PC")
        self.hw["os"].set(pc.windows, f"Power: {pc.power_mode or pc.power_plan or 'default'}")

        # screens - read, then shown row by row; if a display read fails halfway (a screen reconnecting, a driver
        # reset) the card says so instead of being left empty, and the rest of the page still refreshes.
        clear_layout(self.screens.body)
        self.screens.body.addLayout(vbox(label("Your screens", "H2"),
                                         label("What each screen is, what it can do and which graphics card "
                                               "drives it.", "Muted"), spacing=2, margins=(20, 16, 20, 12)))
        try:
            self._add_screen_rows(p)
        except Exception:
            log.exception("Reading the screens failed")
            clear_layout(self.screens.body)
            self.screens.body.addLayout(vbox(label("Your screens", "H2"), margins=(20, 16, 20, 12)))
            self.screens.body.addWidget(divider())
            self.screens.body.addLayout(hbox(label("Couldn't read your screens just now — press Check again.",
                                                   "Muted", wrap=True), margins=(20, 14, 20, 14)))

        try:
            self._refresh_doctor(p)
        except Exception:
            log.exception("Reading VALORANT's sessions failed")
            self.doc_title.setText("Couldn't read VALORANT's logs just now")
            self.doc_detail.setText("Press Check again.")

        # health
        clear_layout(self.health_box)
        todo = [i for i in items if i.status in (health.BAD, health.WARN)]
        tips = [i for i in items if i.status == health.INFO]
        passed = [i for i in items if i.status == health.GOOD]
        todo.sort(key=lambda i: i.status != health.BAD)
        if todo:
            self._add_health_card("Needs your attention", todo)
        if tips:
            self._add_health_card("Good to know", tips)
        card = Card(padding=0, spacing=0)
        ic = QLabel()
        ic.setPixmap(icons.pixmap("check-circle", p["success"], 20))
        self.passed_toggle = button("Hide" if self._show_passed else "Show", None, "Subtle", self._toggle_passed)
        n = len(passed)
        card.body.addLayout(hbox(ic, label(f"{n} check{'s' if n != 1 else ''} passed", "H3"), None,
                                 self.passed_toggle, spacing=14, margins=(20, 14, 20, 14)))
        if self._show_passed:
            for item in passed:
                card.body.addWidget(divider())
                card.body.addWidget(HealthRow(item, self.window.run_fix))
        self.health_box.addWidget(card)

        # technical details + activity
        clear_layout(self.tech.body)
        self.tech.add(label("Technical details", "H3"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(24)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(1, 1)
        for row_i, (key, value) in enumerate(self._facts()):
            grid.addWidget(label(key, "Muted"), row_i, 0, Qt.AlignTop)
            grid.addWidget(label(value, "Mono", selectable=True), row_i, 1)
        self.tech.body.addLayout(grid)

        self.activity.clear()
        colors = {"success": p["success"], "warning": p["warning"], "error": p["danger"], "info": p["muted"]}
        for when, level, text in reversed(engine.history[-200:]):
            item = QListWidgetItem(f"{when:%H:%M:%S}   {tr(text)}")
            item.setForeground(QColor(colors.get(level, p["muted"])))
            self.activity.addItem(item)

    def _optimizer(self):
        page = getattr(self.window, "pages", {}).get("optimize")
        return page.opt if page is not None and not page.busy else None

    def _add_health_card(self, title, items):
        card = Card(padding=0, spacing=0)
        card.body.addLayout(vbox(label(title, "H2"), margins=(20, 16, 20, 12)))
        for item in items:
            card.body.addWidget(divider())
            card.body.addWidget(HealthRow(item, self.window.run_fix))
        self.health_box.addWidget(card)

    def _toggle_support(self):
        show = not self.support_box.isVisible()
        self.support_box.setVisible(show)
        self.support_toggle.setText("Hide" if show else "Show")
        self.settle()

    def _toggle_passed(self):
        self._show_passed = not self._show_passed
        self.refresh()
        self.settle()

    def _add_screen_rows(self, p):
        """One row per screen, added to the screens card as it's read."""
        engine = self.engine
        used = engine.display_for(self.gid)
        mons = {m.device: m for m in displayconfig.monitors()}
        drivers = {m.device: dev for m, dev in engine.monitor_devices()}
        sizes = {c.device: c.size for c in engine.screen_choices(self.gid) if c.connected}
        for d in display.list_displays():
            modes = display.available_modes(d.device)
            cur = display.current_mode(d.device)
            native = d.native or (cur.size if cur else None)
            size = sizes.get("primary" if d.primary else d.device)
            rates = display.refresh_rates(modes, *native) if native else []
            mon = mons.get(d.device)
            ic = QLabel()
            ic.setPixmap(icons.pixmap("monitor", p["muted"], 26))
            badges = hbox(spacing=6)
            if d.primary:
                badges.addWidget(Badge("Main display", "info"))
            if used and used.device == d.device:
                badges.addWidget(Badge("Used for VALORANT", "accent"))
            badges.addStretch(1)
            scaling = SCALING_WORDS.get(mon.scaling, mon.scaling_name.lower()) if mon else None
            driver = drivers.get(d.device)
            facts = [f"{native[0]} × {native[1]}" + (f" up to {rates[0]} Hz" if rates else "") if native else None,
                     f"now {cur}" if cur else None,
                     f"VALORANT at {size[0]} × {size[1]}" if size else None,
                     f"Windows scaling: {scaling}" if scaling else None,
                     ("monitor driver off (good for stretched res)" if driver.disabled else
                      "monitor driver on (Play turns it off)") if driver else None,
                     f"{mon.connection}" if mon and not mon.built_in else None,
                     f"on the {d.gpu}" if d.gpu else None]
            text = vbox(hbox(label(d.title, "H3"), label(f"Display {d.number}", "Faint"), None, spacing=8),
                        label("  ·  ".join(f for f in facts if f), "Muted", wrap=True), badges, spacing=4)
            row = hbox(ic, spacing=16, margins=(20, 14, 20, 14))
            row.addLayout(text, 1)
            holder = QWidget()
            holder.setObjectName("Transparent")
            holder.setLayout(row)
            self.screens.body.addWidget(divider())
            self.screens.body.addWidget(holder)

    def _facts(self):
        engine = self.engine
        info = engine.info[self.gid]
        last = info.extra.get("last_signed_in")
        return [
            ("App", f"{APP_NAME} {VERSION}"),
            ("Game folder", str(info.install_dir) if info.install_dir else "not found"),
            ("Found via", info.found_via or "—"),
            ("Game program", str(info.game_exe) if info.game_exe else "not found"),
            ("Riot Client", str(info.launcher) if info.launcher else "not found"),
            ("Settings folder", str(info.config_root) if info.config_root else "not found"),
            ("Game version", info.extra.get("version") or "—"),
            ("Region", info.region or "—"),
            ("Last signed in", f"account {last[:8]}" if last else "—"),
            ("TrueStretch data", str(DATA_DIR)),
            ("Stretched now", f"yes, since {engine.state.data.get('since')}" if engine.state.stretched else "no"),
        ]

    def _copy(self):
        pc = self.engine.pc
        lines = [f"{APP_NAME} PC report", "", f"Windows: {pc.windows}", f"CPU: {pc.cpu} ({pc.cores} threads)",
                 f"Memory: {pc.ram_gb:g} GB", f"Laptop: {'yes' if pc.laptop else 'no'}",
                 f"Power: {pc.power_mode or pc.power_plan}", f"Game Mode: {'on' if pc.game_mode else 'off'}"]
        lines += [f"GPU: {g.name}, driver {g.friendly_driver} ({g.driver_date})" for g in pc.gpus]
        for d in display.list_displays():
            lines.append(f"{d.label}: {display.current_mode(d.device)}")
        lines += [""] + [f"{k}: {v}" for k, v in self._facts()]
        lines += ["", "[Checks]"] + [f"{i.status.upper():5} {i.title}" for i in health.checks(self.engine, self.gid)]
        lines += ["", "[Recent activity]"] + [f"{w:%H:%M:%S} {lvl}: {t}" for w, lvl, t in self.engine.history[-30:]]
        QGuiApplication.clipboard().setText("\n".join(lines))
        self.engine.notify("success", "PC report copied to the clipboard.")
