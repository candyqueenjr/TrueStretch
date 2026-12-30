"""First-launch tour: what true stretched is, a look at this PC with fixes, the stretch level, and a test on the player's
own screen - so black bars turn up here and not in the first match."""

import functools
import threading

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QButtonGroup, QCheckBox, QDialog, QLabel, QStackedWidget, QWidget

from .. import APP_NAME, display, health, language, place
from ..language import tr
from ..paths import log
from ..readcache import reads
from . import icons, live, stretch_test
from .theme import palette
from .responsive import ResponsiveGrid
from .stretch_view import StretchView
from .widgets import ResolutionTile, Segmented, button, clear_layout, hbox, label, show_added, stretch_factor, vbox

GET_VALORANT = "https://playvalorant.com/download/"
INTRO, SCAN, PICK, TEST, DONE = range(5)            # the pages, in order
SCAN_TIMEOUT_S = 20                                 # a driver that doesn't answer never keeps the player waiting longer
SCAN_ROW_MS = 110


def _page():
    w = QWidget()
    w.setObjectName("Transparent")
    layout = vbox(spacing=14)
    w.setLayout(layout)
    return w, layout


def _one_read(fn):
    """Runs a fill step inside one display read cache: the tour asked Windows for the display list twice or more per
    step (each a driver round trip, slow on some laptops)."""
    @functools.wraps(fn)
    def run(*args, **kwargs):
        with reads():
            return fn(*args, **kwargs)
    return run


# "Is it bannable?" is the first thing players ask: answered before anything is changed, without a promise.
SAFETY = [("monitor", "What it changes", "Screen size, graphics driver scaling, monitor drivers and VALORANT's own settings "
           "file (backed up first)."),
          ("shield", "What it never touches", "Game memory and Vanguard. All the code is public on GitHub."),
          ("info", "What Riot says", "This is a third-party app, and Riot doesn't officially support true stretched. Some players "
           "report penalties: your choice.")]

OK, WARN, INFO = "ok", "warn", "info"
SCAN_STEPS = ("VALORANT", "Accounts", "Screens", "Graphics card", "Monitor drivers", "Windows", "Anti-cheat")
FIX_ROW = {"installed": 0, "launcher": 0, "configs": 1, "vanguard": 6, "security": 6}    # health row -> scan row


def _security():
    try:
        from .. import security
        return security.check()
    except Exception:                         # an unreadable chip never stops the tour
        return None


def scan_summary(engine, gid, displays, readiness=None):
    """[(status, text)] for the scan steps, in SCAN_STEPS order. OK = good, WARN = needs the player, INFO = normal
    and handled automatically (no warning icon for things Play stretched does by itself)."""
    info, pc = engine.info[gid], engine.pc
    targets = engine.targets(gid)
    accounts = sum(1 for t in targets if not t.is_default)
    gpu = pc.gpus[0] if pc.gpus else None
    devs = [dev for _, dev in engine.monitor_devices() if dev]
    off = sum(1 for dev in devs if dev.disabled)
    if info.installed:
        game_row = (OK, f"Found in {info.install_dir}")
    elif info.extra.get("downloading"):
        game_row = (INFO, "Still downloading in the Riot Client — TrueStretch notices when it's ready")
    else:
        game_row = (WARN, "Not on this PC yet — TrueStretch notices by itself once it's installed")
    if not devs or off == len(devs):
        drivers = (OK, "Off — VALORANT can't squeeze the picture back")
    else:
        drivers = (INFO, f"{len(devs) - off} still on — Play stretched turns them off for you (one admin prompt)")
    # Anti-cheat: Vanguard only means something once the game is there; Riot's TPM 2.0 + Secure Boot rule always.
    if not info.installed:
        parts, status = ["Vanguard comes with VALORANT"], INFO
    elif not pc.vanguard_installed:
        parts, status = ["Vanguard is missing — start VALORANT once to reinstall it"], WARN
    elif not pc.vanguard_running:
        parts, status = ["Restart your PC: VALORANT needs Vanguard running"], WARN
    else:
        parts, status = ["Vanguard is running"], OK
    if readiness is not None:
        if readiness.missing:
            parts.append(readiness.title())
            if readiness.windows11:
                status = WARN
        elif readiness.unknown:
            parts.append(readiness.title())
        else:
            parts.append("TPM 2.0 and Secure Boot on")
    return [
        game_row,
        (OK, f"{accounts} account{'s' if accounts != 1 else ''} on this PC") if targets
        else (INFO, "None yet — set up by itself after your first session"),
        (OK, ", ".join(d.title for d in displays)) if displays else (WARN, "No screen found"),
        (OK, f"{gpu.name} · driver {gpu.friendly_driver}") if gpu else (INFO, "Not identified — stretching still works"),
        drivers,
        (OK, f"{pc.windows} · Game Mode {'on' if pc.game_mode else 'off'} · "
             f"power: {pc.power_mode or pc.power_plan or 'default'}"),
        (status, " · ".join(parts)),
    ]


def scan_findings(rows, items, gpu_vendor=""):
    """What needs the player, from the same checks as My PC: ({scan row: Health with a fix}, [other Health rows]). A
    finding that belongs to a scan row turns that row into a warning; the others get a line of their own."""
    fixes, others = {}, []
    for item in items:
        if item.status not in (health.WARN, health.BAD) or item.key == "test":     # the tour asks that itself
            continue
        row = 3 if gpu_vendor and item.key == f"driver_{gpu_vendor}" else FIX_ROW.get(item.key)
        if row is None:
            others.append(item)
            continue
        if row not in fixes or not fixes[row].fix:
            fixes[row] = item
        if rows[row][0] == OK:
            rows[row] = (WARN, item.title)
    return fixes, others


class WelcomeDialog(QDialog):
    AGAIN = 2                               # exec() says: another language was chosen, open the tour again
    _found = Signal(object, object)         # (scan number, what the worker read) -> the UI thread

    def __init__(self, engine, window):
        super().__init__(window)
        self.engine, self.window = engine, window
        self.gid = next(iter(engine.games))
        self.setWindowTitle(f"Welcome to {APP_NAME}")
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setModal(True)
        # A small screen (a laptop at 150 %) has less room than the tour likes: the pictures give way, never the buttons.
        area = (self.screen() or window.screen()).availableGeometry()
        self.lack = max(0, min(120, 600 - (area.height() - 48)))
        self.resize(820, 600 - self.lack)
        self._scan_id, self._scanned, self._shown_installed = 0, False, None
        self.test = None                    # stretch_test.Result of the test in this tour
        self.bars_seen = 0

        self.stack = QStackedWidget()
        self.dots = hbox(spacing=6)
        self.back = button("Back", None, "Ghost", self._back)
        self.skip = button("Skip", None, "Ghost", self._skip, "You can do this any time: VALORANT › Stretch › Test stretch")
        self.next = button("Next", None, "Primary", self._next)
        self.next.setMinimumWidth(150)
        self.next.setDefault(True)
        footer = hbox(self.dots, None, self.back, self.skip, self.next, spacing=8)
        self.setLayout(vbox(self.stack, footer, spacing=18, margins=(32, 28, 32, 24)))

        self._found.connect(self._scan_ready, Qt.QueuedConnection)
        self.scan_timer = QTimer(self)
        self.scan_timer.timeout.connect(self._scan_step)
        for build in (self._build_intro, self._build_scan, self._build_pick, self._build_test, self._build_done):
            build()
        self._go(INTRO)
        self.view.want_picture(allowed=engine.settings.app.get("auto_update", True))     # there before that page opens
        engine.changed.connect(self._install_noticed)

    # ---- pages ------------------------------------------------------------

    def _factor(self):
        """How many times wider players look at the chosen size on this screen."""
        gs = self.engine.gs(self.gid)
        return stretch_factor(self.engine.native_mode(self.gid), int(gs["width"]), int(gs["height"])) or 1.33

    def _shape(self):
        """The shape of the screen VALORANT is played on: every small screen in the tour is drawn like it."""
        return stretch_test.shape_of(self.engine.native_mode(self.gid))

    def _build_intro(self):
        page, layout = _page()
        logo = QLabel()
        logo.setPixmap(self.window.logo_pixmap(48))
        self.language_seg = Segmented(list(language.LANGUAGES.items()), language.code())
        self.language_seg.changed.connect(self._language)
        layout.addLayout(hbox(logo, label(f"Welcome to {APP_NAME}", "PageTitle"), None, self.language_seg, spacing=16))
        layout.addWidget(label("VALORANT at 4:3, stretched over your whole screen. Players look wider, and many find them "
                               "easier to hit.", "Muted", wrap=True))
        layout.addSpacing(6)
        normal, wide = stretch_test.ScreenPicture(1.0), stretch_test.ScreenPicture(1.33)
        for small in (normal, wide):
            small.fit(362, 214 - self.lack, self._shape())
        layout.addLayout(hbox(
            vbox(normal, label("Normal", "Caption"), spacing=8), 28,
            vbox(wide, label("True stretched", "Caption"), spacing=8), None, spacing=0))
        layout.addSpacing(10)
        facts = hbox(spacing=24)
        for icon_name, title, text in SAFETY:
            ic = QLabel()
            ic.setPixmap(icons.pixmap(icon_name, palette()["accent"], 18))
            body = label(text, "Muted", wrap=True)
            body.setAlignment(Qt.AlignTop | Qt.AlignLeft)
            facts.addLayout(vbox(hbox(ic, label(title, "H3"), None, spacing=8), body, None, spacing=4), 1)
        layout.addLayout(facts)
        layout.addSpacing(4)
        layout.addWidget(label("Next: a look at your PC, your stretch level, and a test on your own screen. Nothing changes "
                               "until you say so.", "Faint", wrap=True))
        layout.addStretch(1)
        self.stack.addWidget(page)

    def _build_scan(self):
        page, layout = _page()
        layout.setSpacing(6)
        self.scan_title = label("", "H1")
        self.scan_sub = label("", "Muted", wrap=True)
        layout.addWidget(self.scan_title)
        layout.addWidget(self.scan_sub)
        layout.addSpacing(8)
        self.scan_rows = []
        for text in SCAN_STEPS:
            ic = QLabel()
            ic.setFixedSize(22, 22)
            title = label(tr(text, "tour"), "H3")
            title.setFixedWidth(124)
            detail = label("", "Muted", wrap=True)
            fix = hbox(spacing=0)
            row = hbox(ic, title, spacing=12)
            row.addWidget(detail, 1)
            row.addLayout(fix)
            holder = QWidget()                      # one height for every row, with or without a button
            holder.setObjectName("Transparent")
            holder.setMinimumHeight(38)
            holder.setLayout(row)
            layout.addWidget(holder)
            self.scan_rows.append((ic, title, detail, fix))
        self.others = vbox(spacing=6)
        layout.addLayout(self.others)
        layout.addStretch(1)
        self.stack.addWidget(page)

    def _build_pick(self):
        page, layout = _page()
        layout.addWidget(label("Pick your stretch level", "H1"))
        self.pick_intro = label("", "Muted", wrap=True)
        layout.addWidget(self.pick_intro)
        self.view = StretchView()                   # the same picture as on the Stretch tab: pick a size, see it
        self.view.setFixedHeight(250 - self.lack)
        self.view.setVisible(self.view.has_picture())
        self.view.ready.connect(self._picture_here)
        layout.addWidget(self.view)
        self.pick_grid = ResponsiveGrid(min_width=170, max_cols=4, spacing=10)
        self.tile_group = QButtonGroup(self)
        self.tiles = []
        layout.addWidget(self.pick_grid)
        self.pick_note = label("", "Muted", wrap=True)
        layout.addWidget(self.pick_note)
        layout.addStretch(1)
        self.stack.addWidget(page)

    def _picture_here(self):
        """The game picture has arrived: the tour's small screens show it too."""
        self.view.setVisible(True)
        self.done_view.pixmap = self.view.pixmap
        self.done_view.update()
        for small in self.findChildren(stretch_test.ScreenPicture):
            small.update()

    def _build_test(self):
        page, layout = _page()
        self.test_title = label("", "H1")
        self.test_text = label("", "Muted", wrap=True)
        layout.addWidget(self.test_title)
        layout.addWidget(self.test_text)
        layout.addStretch(1)
        self.test_good, self.test_bad = stretch_test.ScreenPicture(1.33), stretch_test.ScreenPicture(1.33, bars=True)
        self.good_cap, self.bad_cap = label("This is right", "Caption"), label("Black bars: we fix that", "Caption")
        self.bad_holder = QWidget()
        self.bad_holder.setObjectName("Transparent")
        self.bad_holder.setLayout(vbox(self.test_bad, self.bad_cap, spacing=8))
        layout.addLayout(hbox(vbox(self.test_good, self.good_cap, None, spacing=8), self.bad_holder, spacing=28))
        layout.addSpacing(6)
        self.test_note = label("", "Muted", wrap=True)
        layout.addWidget(self.test_note)
        layout.addStretch(3)
        self.stack.addWidget(page)

    def _build_done(self):
        page, layout = _page()
        self.done_icon = QLabel()
        self.done_title = label("", "PageTitle")
        layout.addLayout(hbox(self.done_icon, self.done_title, None, spacing=14))
        self.done_text = label("", "Muted", wrap=True)
        layout.addWidget(self.done_text)
        self.done_view = StretchView(bar=False)     # what to expect, as a picture: the next match at the chosen size
        self.done_view.setFixedHeight(250 - self.lack)
        layout.addWidget(self.done_view)
        layout.addSpacing(6)
        self.done_tips = []
        for icon_name in ("play", "undo", "tray"):  # texts in _fill_done: they depend on whether the game is installed
            ic = QLabel()
            ic.setPixmap(icons.pixmap(icon_name, palette()["accent"], 20))
            ic.setFixedWidth(26)
            row = hbox(ic, spacing=10)
            tip = label("", None, wrap=True)
            row.addWidget(tip, 1)
            layout.addLayout(row)
            self.done_tips.append(tip)
        self.menu_box = QCheckBox(tr("Put TrueStretch in the Start menu"))
        self.menu_box.setToolTip("Find it by typing its name. It's also listed under Windows' Installed apps, where you can "
                                 "remove it.")
        self.menu_box.setChecked(True)
        self.menu_box.setVisible(place.available() and not place.listed())
        layout.addSpacing(6)
        layout.addWidget(self.menu_box)
        layout.addStretch(1)
        self.stack.addWidget(page)

    def _language(self, choice):
        if choice != language.code():
            self.window.apply_language(choice)
            self.done(self.AGAIN)

    def _install_state(self):
        """(installed, still downloading, running now): what the scan and the last pages depend on."""
        info = self.engine.info[self.gid]
        return (bool(info.installed), bool(not info.installed and info.extra.get("downloading")),
                bool(self.engine.running.get(self.gid)))

    def _install_noticed(self):
        """VALORANT was installed (or removed, started, closed) while the tour is open: the page on screen changes by itself."""
        now, page = self._install_state(), self.stack.currentIndex()
        if not self.isVisible() or now == self._shown_installed:
            return
        if page == SCAN and self._scanned:
            self._fill_scan()
        elif page == TEST:
            self._fill_test()
        elif page == DONE:
            self._fill_done()

    # ---- behaviour --------------------------------------------------------

    def _go(self, index):
        self.stack.setCurrentIndex(index)
        clear_layout(self.dots)
        p = palette()
        for i in range(self.stack.count()):
            dot = QLabel()
            dot.setFixedSize(22 if i == index else 8, 8)
            dot.setStyleSheet(f"background:{p['accent'] if i == index else p['surface3']}; border-radius:0;")
            self.dots.addWidget(dot)
        self.back.setVisible(index >= PICK)
        self.skip.hide()
        self.next.setEnabled(True)
        self.next.setText({INTRO: "Check my PC", PICK: "Use this", DONE: f"Start using {APP_NAME}"}.get(index, "Next"))
        {SCAN: self._start_scan, PICK: self._fill_pick, TEST: self._fill_test, DONE: self._fill_done}.get(
            index, lambda: None)()

    def _next(self):
        page = self.stack.currentIndex()
        if page == DONE:
            if not self.menu_box.isHidden() and self.menu_box.isChecked():
                try:
                    place.add()
                except OSError as exc:              # a missing shortcut is no reason to stop anybody from playing
                    log.warning("Not added to the Start menu: %s", exc)
                self.engine.changed.emit()
            self.accept()
        elif page == TEST and self._can_test() and not self._passed():
            self._run_test()
        else:
            self._go(page + 1)

    def _skip(self):
        self._go(self.stack.currentIndex() + 1)

    def _back(self):
        self._go(self.stack.currentIndex() - 1)

    # ---- the look at this PC ----------------------------------------------

    def _start_scan(self):
        """Read the PC in a worker thread: a graphics driver that takes seconds to answer no longer freezes the window."""
        self._scan_id += 1
        self._scanned = False
        clear_layout(self.others)
        self.scan_title.setText("Looking at your PC…")
        self.scan_sub.setText("This only reads information. Nothing is changed.")
        self.next.setText("Looking…")
        self.next.setEnabled(False)
        p = palette()
        for ic, title, detail, fix in self.scan_rows:
            clear_layout(fix)
            ic.setPixmap(icons.pixmap("clock", p["faint"], 20))
            title.setStyleSheet(f"color:{p['faint']};")
            detail.setText("")
        number, engine = self._scan_id, self.engine

        def read():
            found = None
            try:
                found = engine.scan_pc()
            except Exception:
                log.exception("The welcome scan failed")
            try:
                self._found.emit(number, found)
            except RuntimeError:                    # the tour was closed meanwhile
                pass

        threading.Thread(target=read, name="welcome-scan", daemon=True).start()
        QTimer.singleShot(SCAN_TIMEOUT_S * 1000, lambda: self._scan_ready(number, None))

    def _scan_ready(self, number, found):
        """The worker is back - or it failed or took too long (None): then what TrueStretch read at its start is used."""
        if number != self._scan_id or self._scanned or self.scan_timer.isActive():
            return
        if found is not None:
            self.engine.apply_scan(found, quiet=True)
        else:
            log.warning("The welcome scan gave no answer: showing what was read at the start")
        self._read_rows()
        self.scan_index = 0
        self.scan_timer.start(SCAN_ROW_MS)

    @_one_read
    def _read_rows(self):
        engine, gid = self.engine, self.gid
        self.scan_results = scan_summary(engine, gid, display.list_displays(), _security())
        gpu = engine.pc.gpus[0].vendor if engine.pc.gpus else ""
        self.fixes, self.other_items = scan_findings(self.scan_results, health.checks(engine, gid), gpu)

    def _show_row(self, index):
        p = palette()
        ic, title, detail, _fix = self.scan_rows[index]
        status, text = self.scan_results[index]
        name, colour = {OK: ("check-circle", "success"), WARN: ("alert", "warning")}.get(status, ("info", "info"))
        ic.setPixmap(icons.pixmap(name, p[colour], 20))
        title.setStyleSheet("")
        detail.setText(text)

    def _scan_step(self):
        if self.scan_index < len(self.scan_rows):
            self._show_row(self.scan_index)
            self.scan_index += 1
            return
        self.scan_timer.stop()
        self._scanned = True
        self._finish_scan()

    def _fill_scan(self):
        """The same page again after a fix or an install, without the animation."""
        self._read_rows()
        for i in range(len(self.scan_rows)):
            self._show_row(i)
        self._finish_scan()

    def _fix_button(self, item):
        def go():
            self.window.run_fix(item)
            QTimer.singleShot(600, lambda: self.stack.currentIndex() == SCAN and self._scanned and self._fill_scan())
        return button(item.fix_label, None, None, go, item.detail)

    def _find_game(self):
        if self.window.find_game(self.gid, self) and self.stack.currentIndex() == SCAN:
            self._fill_scan()

    def _finish_scan(self):
        self._shown_installed = self._install_state()
        installed, downloading, _running = self._shown_installed
        p = palette()
        for index, (_ic, _title, _detail, fix) in enumerate(self.scan_rows):
            clear_layout(fix)
            item = self.fixes.get(index)
            if index == 0 and not installed:
                if not downloading:                 # no "Get VALORANT" while it's already on its way
                    fix.addWidget(button("It's on this PC", "folder", "Ghost", self._find_game,
                                         "Show TrueStretch the folder VALORANT is in"))
                    fix.addSpacing(6)
                    fix.addWidget(button("Get VALORANT", "external", None,
                                         lambda: QDesktopServices.openUrl(QUrl(GET_VALORANT))))
            elif item is not None and item.fix and item.fix_label:      # fix it right here, not "go to another page"
                fix.addWidget(self._fix_button(item))
        clear_layout(self.others)
        shown = self.other_items[:3]
        for item in shown:
            ic = QLabel()
            bad = item.status == health.BAD
            ic.setPixmap(icons.pixmap("x-circle" if bad else "alert", p["danger" if bad else "warning"], 20))
            ic.setFixedWidth(22)
            text = label(item.title, None, wrap=True)
            text.setToolTip(item.detail)
            row = hbox(ic, spacing=12)
            row.addWidget(text, 1)
            if item.fix and item.fix_label:
                row.addWidget(self._fix_button(item))
            self.others.addLayout(row)
        warnings = sum(1 for status, _ in self.scan_results if status == WARN) + len(self.other_items)
        more = len(self.other_items) - len(shown)
        if warnings:
            self.scan_title.setText(f"{warnings} thing{'s' if warnings != 1 else ''} to look at")
            self.scan_sub.setText("Fix it here, or later under Performance › My PC"
                                  + (f" ({more} more there)." if more > 0 else "."))
        else:
            self.scan_title.setText("Your PC is ready")
            self.scan_sub.setText("Everything stretched resolution needs is in place."
                                  if installed else "VALORANT is still on its way: the rest is in place.")
        self.next.setEnabled(True)
        self.next.setText("Next")
        show_added(self.stack.widget(SCAN))

    # ---- the stretch level ------------------------------------------------

    @_one_read
    def _fill_pick(self):
        gs = self.engine.gs(self.gid)
        d = self.engine.display_for(self.gid)
        modes = display.available_modes(d.device if d else None)
        sizes = set(display.sizes(modes))
        native = self.engine.native_mode(self.gid, modes)
        # Sizes for THIS screen (they keep its height): 1440 × 1080 on 1080p, 1920 × 1440 on 1440p, ...
        game = self.engine.games[self.gid]
        nw, nh = native.size if native else (1920, 1080)
        presets = game.presets_for(nw, nh) if hasattr(game, "presets_for") else game.presets
        self.pick_grid.clear()
        self.tiles = []
        for preset in presets:
            tile = ResolutionTile(f"{preset.width} × {preset.height}", f"{preset.aspect} · {preset.note}")
            tile.clicked.connect(lambda _=False, p=preset: self._pick(p.width, p.height))
            if getattr(preset, "tip", ""):
                tile.setToolTip(preset.tip)
            self.tile_group.addButton(tile)
            self.tiles.append((tile, preset))
            self.pick_grid.add(tile)
        classic = presets[1] if len(presets) > 1 else None
        several = len(display.list_displays()) > 1
        self.pick_intro.setText((f"Not sure? Start with {classic.width} × {classic.height}. " if classic else "")
                                + (f"This is for {d.title}: every screen keeps its own size." if several and d else
                                   "You can change it any time."))
        for tile, preset in self.tiles:          # same rule as the VALORANT page: listed, or accepted by the driver
            tile.set_available((preset.width, preset.height) in sizes or bool(native and display.mode_accepted(
                display.Mode(preset.width, preset.height, native.hz), d.device if d else None)))
            tile.set_factor(stretch_factor(native, preset.width, preset.height))
            tile.setChecked((preset.width, preset.height) == (int(gs["width"]), int(gs["height"])))
        self._update_pick_note()

    def _pick(self, w, h):
        gs = self.engine.gs(self.gid)
        gs["width"], gs["height"], gs["refresh"] = w, h, "max"
        self.engine.save()
        self._update_pick_note()

    def _update_pick_note(self):
        gs = self.engine.gs(self.gid)
        mode = self.engine.stretch_mode(self.gid)
        w, h = gs["width"], gs["height"]
        native = self.engine.native_mode(self.gid)
        words = next((p.aspect for _, p in self.tiles if (p.width, p.height) == (int(w), int(h))), "")
        self.view.set_stretch(stretch_factor(native, int(w), int(h)),
                              f"{native.width} × {native.height}" if native else "", words)
        if mode:
            self.pick_note.setText(f"✔  {w} × {h} is ready on your screen at up to {mode.hz} Hz.")
        else:
            fallback = self.engine.closest_mode(self.gid)
            self.pick_note.setText(f"✔  TrueStretch adds {w} × {h} to your graphics driver when you play"
                                   + (f" (or uses {fallback.width} × {fallback.height} if the driver can't)."
                                      if fallback else "."))

    # ---- the test ---------------------------------------------------------

    def _can_test(self):
        """Not while VALORANT is open (it would lock itself to the stretched size), and only on a screen with a size."""
        return not self._install_state()[2] and self.engine.resolved_mode(self.gid)[0] is not None

    def _size(self):
        """The size the desktop really switches to: the chosen one, or the closest this driver has."""
        mode, gs = self.engine.resolved_mode(self.gid)[0], self.engine.gs(self.gid)
        return f"{mode.width} × {mode.height}" if mode else f"{gs['width']} × {gs['height']}"

    def _passed(self):
        return self.engine.test_result(self.gid) == "fills"

    def _fill_test(self):
        self._shown_installed = self._install_state()
        size = self._size()
        factor = min(max(self._factor(), 1.1), 1.8)
        self.test_good.set_factor(factor)
        self.test_bad.set_factor(factor)
        seconds = self.engine.settings.app["confirm_seconds"]
        answer = self.test.answer if self.test else ""
        passed, can = self._passed(), self._can_test()
        self.bad_holder.setVisible(not passed)
        room = (756, 352 - self.lack) if passed else (364, 250 - self.lack)       # it works: show it big
        for small in (self.test_good, self.test_bad):
            small.fit(*room, self._shape())
        self.good_cap.setText("Your screen" if passed else "This is right")
        self.bad_cap.setText("What you saw" if answer == "bars" else "Black bars: we fix that")
        self.skip.setVisible(can and not passed)
        note = ""
        if passed:
            title, text = "Your screen stretches", f"{size} fills it edge to edge. That is how your matches will look."
        elif not can:
            title = "Test it on your screen"
            text = ("VALORANT is open right now. Close it to try the stretch, or go on and test it later."
                    if self._shown_installed[2] else
                    "Your screen doesn't offer a narrower size yet. Update the graphics driver, then press Test stretch.")
        elif answer == "bars" and self.bars_seen > 1:
            title, text = "Still black bars", stretch_test.STILL_BARS
        elif answer == "bars":
            title = "Fixed — look once more"
            text = "TrueStretch has just set the scaling to full screen, in your graphics driver and in Windows."
        elif answer in ("error", "running"):
            title, text = "The test didn't start", self.test.text
        else:
            title = "Test it on your screen"
            text = (f"Your desktop switches to {size} for up to {seconds} seconds. Then click the picture that looks like "
                    "your screen.")
            note = ("No answer that time, so your normal resolution is back. Try again or skip it." if answer == "none"
                    else "If the size is new, TrueStretch adds it to your graphics driver. The screen can go black for a "
                         "second.")
        if self.test and not self.test.back:
            note = "Windows hasn't switched back yet. TrueStretch keeps trying every few seconds."
        self.test_title.setText(title)
        self.test_text.setText(text)
        self.test_note.setText(note)
        self.next.setText("Next" if passed or not can else "Test again" if self.test else "Test my screen")
        self.next.setEnabled(True)

    def _run_test(self):
        self.next.setText("Switching…")
        self.next.setEnabled(False)
        self.skip.hide()
        QTimer.singleShot(60, self._do_test)            # let the button say so first: a new size takes a moment

    def _do_test(self):
        self.test = stretch_test.run(self.engine, self.gid, self)
        if self.test.answer == "bars":
            self.bars_seen += 1
        if self.stack.currentIndex() == TEST:
            self._fill_test()

    def _fill_done(self):
        game = self.engine.games[self.gid]
        self._shown_installed = self._install_state()
        installed, downloading, running = self._shown_installed
        p = palette()
        size, answer = self._size(), self.engine.test_result(self.gid)
        tips = [
            f"{game.name} is open right now: close it first, then press Play stretched at the top." if running else
            "Press Play stretched at the top. TrueStretch sets everything up and starts VALORANT." if installed else
            f"The button at the top says Downloading… until {game.name} is ready, then it becomes Play stretched."
            if downloading else
            f"Press Get {game.name} at the top. Once it's installed, that button becomes Play stretched.",
            "Menus stay normal, matches stretch, and your normal resolution comes back when you close VALORANT.",
            "TrueStretch keeps running next to the clock, so it can switch back after you play.",
        ]
        for tip, text in zip(self.done_tips, tips):
            tip.setText(text)
        bars = answer == "bars"
        tested = f"{size} fills your screen." if answer == "fills" else f"Your stretch size is {size}."
        if bars:
            icon, colour, title = "alert", "warning", "One thing left"
            text = ("Your screen still showed black bars. Restart your PC once, then press Test stretch on the "
                    "VALORANT page.")
        elif not installed:
            icon, colour = ("download", "info") if downloading else ("alert", "warning")
            title = "Almost there"
            text = ((f"{game.name} is still downloading in the Riot Client. " if downloading else
                     f"Install {game.name} with the Riot Client. ") + "TrueStretch notices it by itself. " + tested)
        else:
            icon, colour, title = "check-circle", "success", "You're all set"
            text = tested if answer else tested + " You can test it any time with Test stretch."
        self.done_icon.setPixmap(icons.pixmap(icon, p[colour], 34))
        mode = self.engine.resolved_mode(self.gid)[0]
        self.done_view.set_live(live.Live("ready", live.NORMAL, "Your matches" if installed else "Once VALORANT is here",
                                          live.said(self.engine, self.gid, mode) if mode else "Stretched",
                                          factor=live.factor_of(self.engine, self.gid, mode)))
        self.done_title.setText(title)
        self.done_text.setText(text)
