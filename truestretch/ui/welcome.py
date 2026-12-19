"""First-launch tour: explains stretched res, scans the PC step by step, explains what it found,
and lets the player pick a resolution."""

import functools

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QButtonGroup, QDialog, QLabel, QStackedWidget, QWidget

from .. import APP_NAME, display, health
from ..readcache import reads
from . import icons
from .theme import palette
from .responsive import ResponsiveGrid
from .widgets import ResolutionTile, button, clear_layout, game_pixmap, hbox, label, stretch_factor, vbox

GET_VALORANT = "https://playvalorant.com/download/"


def _page():
    w = QWidget()
    w.setObjectName("Transparent")
    layout = vbox(spacing=14)
    w.setLayout(layout)
    return w, layout




def _one_read(fn):
    """Runs a scan/fill step inside one display read cache: the welcome steps asked Windows for the display list
    twice or more per step (each a driver round trip, slow on some laptops)."""
    @functools.wraps(fn)
    def run(*args, **kwargs):
        with reads():
            return fn(*args, **kwargs)
    return run

OK, WARN, INFO = "ok", "warn", "info"
SCAN_STEPS = ("Looking for VALORANT", "Finding your accounts", "Checking your screens", "Checking your graphics card",
              "Checking monitor drivers", "Checking Windows gaming settings", "Checking anti-cheat requirements")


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
        game_row = (WARN, "Not found on this PC — the next step shows how to get it")
    if not devs or off == len(devs):
        drivers = (OK, "All off — VALORANT can't read the 16:9 shape (needed)")
    else:
        drivers = (INFO, f"{len(devs) - off} still on — Play stretched turns them off for you (one admin prompt)")
    # Anti-cheat: Vanguard only means something once the game is there; Riot's TPM 2.0 + Secure Boot rule always.
    if not info.installed:
        parts, status = ["Vanguard comes with VALORANT"], INFO
    elif not pc.vanguard_installed:
        parts, status = ["Vanguard is missing — start VALORANT once to reinstall it"], WARN
    elif not pc.vanguard_running:
        parts, status = ["Vanguard starts after your next PC restart"], INFO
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


class WelcomeDialog(QDialog):
    def __init__(self, engine, window):
        super().__init__(window)
        self.engine, self.window = engine, window
        self.gid = next(iter(engine.games))
        self.setWindowTitle(f"Welcome to {APP_NAME}")
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setModal(True)
        self.resize(760, 600)

        self.stack = QStackedWidget()
        self.dots = hbox(spacing=6)
        self.back = button("Back", None, "Ghost", self._back)
        self.next = button("Next", None, "Primary", self._next)
        self.next.setMinimumWidth(150)
        footer = hbox(self.dots, None, self.back, self.next, spacing=8)
        self.setLayout(vbox(self.stack, footer, spacing=18, margins=(32, 28, 32, 24)))

        self._build_intro()
        self._build_scan()
        self._build_results()
        self._build_pick()
        self._build_done()
        self._go(0)
        self._shown_installed = None
        engine.changed.connect(self._install_noticed)

    # ---- pages ------------------------------------------------------------

    def _build_intro(self):
        page, layout = _page()
        logo = QLabel()
        logo.setPixmap(self.window.logo_pixmap(72))
        layout.addWidget(logo)
        layout.addWidget(label(f"Welcome to {APP_NAME}", "PageTitle"))
        layout.addWidget(label("True stretched resolution makes VALORANT render at a 4:3 resolution like 1440 × 1080 "
                               "and stretches it across your whole screen. Characters look wider, and many players "
                               "find it easier to aim. Normally that takes four guides and a lot of fiddling.",
                               "Muted", wrap=True))
        steps = [("search", "We look at your PC", "Game, accounts, screens, graphics card and Windows settings."),
                 ("check", "We explain what we found", "In plain words, with a fix for anything that's not right."),
                 ("play", "You press Play", "Everything is switched for you, and switched back when you're done.")]
        for icon_name, title, text in steps:
            ic = QLabel()
            ic.setPixmap(icons.pixmap({"search": "pulse"}.get(icon_name, icon_name), palette()["accent"], 22))
            ic.setFixedWidth(28)
            row = hbox(ic, spacing=12)
            row.addLayout(vbox(label(title, "H3"), label(text, "Muted", wrap=True), spacing=2), 1)
            layout.addLayout(row)
        layout.addWidget(label("Nothing is changed until you press Play stretched, and every file is backed up first.",
                               "Faint", wrap=True))
        layout.addStretch(1)
        self.stack.addWidget(page)

    def _build_scan(self):
        page, layout = _page()
        layout.addWidget(label("Looking at your PC…", "H1"))
        layout.addWidget(label("This only reads information. Nothing is changed.", "Muted"))
        self.scan_rows = []
        for text in SCAN_STEPS:
            ic = QLabel()
            ic.setFixedSize(22, 22)
            title = label(text, "H3")
            detail = label("", "Faint", wrap=True)
            row = hbox(ic, spacing=12)
            row.addLayout(vbox(title, detail, spacing=1), 1)
            layout.addLayout(row)
            self.scan_rows.append((ic, title, detail))
        layout.addStretch(1)
        self.stack.addWidget(page)
        self.scan_timer = QTimer(self)
        self.scan_timer.timeout.connect(self._scan_step)

    def _build_results(self):
        page, layout = _page()
        layout.addWidget(label("Here's what we found", "H1"))
        self.results = vbox(spacing=12)
        layout.addLayout(self.results)
        layout.addStretch(1)
        self.stack.addWidget(page)

    def _build_pick(self):
        page, layout = _page()
        layout.addWidget(label("Pick your stretched resolution", "H1"))
        self.pick_intro = label("", "Muted", wrap=True)
        layout.addWidget(self.pick_intro)
        self.pick_grid = ResponsiveGrid(min_width=170, max_cols=4, spacing=10)
        self.tile_group = QButtonGroup(self)
        self.tiles = []
        layout.addWidget(self.pick_grid)
        self.pick_note = label("", "Muted", wrap=True)
        layout.addWidget(self.pick_note)
        layout.addStretch(1)
        self.stack.addWidget(page)

    def _build_done(self):
        page, layout = _page()
        ic = QLabel()
        ic.setPixmap(icons.pixmap("check-circle", palette()["success"], 56))
        layout.addWidget(ic)
        self.done_icon = ic
        self.done_title = label("You're all set", "PageTitle")
        layout.addWidget(self.done_title)
        self.done_text = label("", "Muted", wrap=True)
        layout.addWidget(self.done_text)
        self.done_tips = []
        for _ in range(4):                    # texts in _fill_done: they depend on whether the game is installed
            dot = QLabel("•")
            dot.setFixedWidth(12)
            row = hbox(dot, spacing=6)
            tip = label("", "Muted", wrap=True)
            row.addWidget(tip, 1)
            layout.addLayout(row)
            self.done_tips.append(tip)
        layout.addStretch(1)
        self.stack.addWidget(page)

    def _install_state(self):
        """(installed, still downloading, running now): what the results and the last page depend on."""
        info = self.engine.info[self.gid]
        return (bool(info.installed), bool(not info.installed and info.extra.get("downloading")),
                bool(self.engine.running.get(self.gid)))

    def _install_noticed(self):
        """VALORANT was installed (or removed, started, closed) while the tour is open: the page on screen changes by itself."""
        now, page = self._install_state(), self.stack.currentIndex()
        if not self.isVisible() or page not in (2, 4) or now == self._shown_installed:
            return
        self._fill_results() if page == 2 else self._fill_done()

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
        self.back.setVisible(index >= 3)
        self.next.setText({0: "Scan my PC", 1: "Scanning…", 3: "Use this", 4: "Start using TrueStretch"}
                          .get(index, "Next"))
        self.next.setEnabled(index != 1)
        if index == 1:
            self._start_scan()
        elif index == 2:
            self._fill_results()
        elif index == 3:
            self._fill_pick()
        elif index == 4:
            self._fill_done()

    def _next(self):
        if self.stack.currentIndex() == self.stack.count() - 1:
            self.accept()
        else:
            self._go(self.stack.currentIndex() + 1)

    def _back(self):
        self._go(self.stack.currentIndex() - 1)

    @_one_read
    def _start_scan(self):
        self.engine.refresh(quiet=True)
        self.scan_results = scan_summary(self.engine, self.gid, display.list_displays(), _security())
        p = palette()
        for ic, title, detail in self.scan_rows:
            ic.setPixmap(icons.pixmap("clock", p["faint"], 20))
            title.setStyleSheet(f"color:{p['faint']};")
            detail.setText("")
        self.scan_index = 0
        self.scan_timer.start(380)

    def _scan_step(self):
        p = palette()
        if self.scan_index >= len(self.scan_rows):
            self.scan_timer.stop()
            self.next.setEnabled(True)
            self.next.setText("See results")
            return
        ic, title, detail = self.scan_rows[self.scan_index]
        status, text = self.scan_results[self.scan_index]
        name, colour = {OK: ("check-circle", "success"), WARN: ("alert", "warning")}.get(status, ("info", "info"))
        ic.setPixmap(icons.pixmap(name, p[colour], 20))
        title.setStyleSheet("")
        detail.setText(text)
        self.scan_index += 1

    @_one_read
    def _fill_results(self):
        clear_layout(self.results)
        self._shown_installed = self._install_state()
        engine, gid = self.engine, self.gid
        downloading = self._shown_installed[1]
        p = palette()
        info, pc = engine.info[gid], engine.pc
        game = engine.games[gid]
        items = health.checks(engine, gid)
        counts = health.summary(items)

        row = hbox(spacing=14)
        gi = QLabel()
        gi.setPixmap(game_pixmap(game, info, 48))
        version = info.extra.get("version")
        row.addWidget(gi)
        row.addLayout(vbox(label(game.name + (f" {version}" if version else ""), "H2"),
                           label(str(info.install_dir) if info.installed else
                                 "Still downloading" if downloading else "Not installed", "Muted"), spacing=2), 1)
        self.results.addLayout(row)

        d = engine.display_for(gid)
        sentences = []
        displays = display.list_displays()
        if len(displays) > 1:
            sentences.append(f"You have {len(displays)} screens. VALORANT plays on your main one: {d.title}.")
        elif d:
            sentences.append(f"Your screen is {d.title}.")
        if pc.gpus:
            sentences.append(f"Your graphics card is the {pc.gpus[0].name}"
                             + (f", and there's also an {pc.gpus[1].name} built in." if len(pc.gpus) > 1 else "."))
        if pc.laptop:
            sentences.append("This is a laptop" + (", running on battery right now — plug it in to play."
                                                   if pc.on_battery else ", plugged in."))
        current = game.current_settings(info) if info.installed else None
        if current:
            sentences.append(f"VALORANT is currently on {current['mode']} + "
                             f"{'Fill' if current['fill'] else 'Letterbox'}"
                             + (" — ready." if current["ready"] else
                                ". Play stretched switches it to Windowed fullscreen + Fill."))
        for s in sentences:
            self.results.addWidget(label(s, "Muted", wrap=True))
        if not info.installed:
            self.results.addSpacing(6)
            warn = hbox(spacing=12)
            wi = QLabel()
            wi.setPixmap(icons.pixmap("download" if downloading else "alert",
                                      p["info" if downloading else "warning"], 22))
            warn.addWidget(wi, 0, Qt.AlignTop)
            title, text = ((f"{game.name} is still downloading",
                            "Nothing to do here: TrueStretch notices by itself when the Riot Client has finished.")
                           if downloading else
                           (f"{game.name} isn't installed on this PC",
                            "Install it with the Riot Client. TrueStretch notices it by itself, even with this "
                            "window closed."))
            warn.addLayout(vbox(label(title, "H3"), label(text, "Muted", wrap=True), spacing=2), 1)
            self.results.addLayout(warn)
            if not downloading:                 # no "Get VALORANT" while it's already on its way
                self.results.addLayout(hbox(
                    button(f"Get {game.name}", "external", "Primary",
                           lambda: QDesktopServices.openUrl(QUrl(GET_VALORANT))), None, spacing=8))

        problems = [i for i in items if i.status in (health.WARN, health.BAD)
                    and not (i.key == "installed" and not info.installed)]      # already explained just above
        if problems:
            self.results.addSpacing(6)
            self.results.addWidget(label(f"{len(problems)} thing{'s' if len(problems) > 1 else ''} to look at", "H3"))
            for item in problems[:4]:
                ic = QLabel()
                ic.setPixmap(icons.pixmap("x-circle" if item.status == health.BAD else "alert",
                                          p["danger"] if item.status == health.BAD else p["warning"], 18))
                ic.setFixedWidth(22)
                r = hbox(ic, spacing=10)
                r.addWidget(label(item.title, None, wrap=True), 1)
                if item.fix and item.fix_label:          # fix it right here, not "go to another page"
                    r.addWidget(button(item.fix_label, None, None,
                                       lambda _=False, it=item: (self.window.run_fix(it),
                                                                 QTimer.singleShot(600, self._fill_results))))
                self.results.addLayout(r)
            if len(problems) > 4:
                self.results.addWidget(label(f"…and {len(problems) - 4} more under Performance › My PC.", "Faint"))
        else:
            self.results.addWidget(label(f"Everything looks good — {counts[health.GOOD]} checks passed.", "H3"))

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
        self.pick_intro.setText((f"{classic.width} × {classic.height} (Classic 4:3) is what most pros use on a screen "
                                 "like yours. " if classic else "") + "You can change this any time.")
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
        if mode:
            self.pick_note.setText(f"✔  {w} × {h} is ready on your screen at up to {mode.hz} Hz.")
        else:
            fallback = self.engine.closest_mode(self.gid)
            self.pick_note.setText(f"✔  TrueStretch adds {w} × {h} to your graphics driver when you play"
                                   + (f" (or uses {fallback.width} × {fallback.height} if the driver can't)."
                                      if fallback else "."))

    def _fill_done(self):
        mode = self.engine.stretch_mode(self.gid)
        gs = self.engine.gs(self.gid)
        game = self.engine.games[self.gid]
        self._shown_installed = self._install_state()
        installed, downloading, running = self._shown_installed
        p = palette()
        tips = [
            f"{game.name} is open right now: close it first, then press Play stretched at the top." if running else
            "Press Play stretched at the top. TrueStretch sets everything up and starts VALORANT." if installed else
            f"The button at the top says Downloading… until {game.name} is ready, then it becomes Play stretched."
            if downloading else
            f"Press Get {game.name} at the top. Once it's installed, that button becomes Play stretched.",
            "When you close VALORANT, your normal resolution comes back by itself.",
            "Performance › My PC shows everything about your PC, with fixes. Settings lets you change anything.",
            "TrueStretch keeps running in the tray (next to the clock) so it can switch back after you play.",
        ]
        for tip, text in zip(self.done_tips, tips):
            tip.setText(text)
        if not installed:
            self.done_icon.setPixmap(icons.pixmap("download" if downloading else "alert",
                                                  p["info" if downloading else "warning"], 56))
            self.done_title.setText("Almost there")
            self.done_text.setText((f"{game.name} is still downloading in the Riot Client. " if downloading else
                                    f"Install {game.name} with the Riot Client. ")
                                   + "TrueStretch notices it by itself and gets ready. Your stretch size "
                                   f"({gs['width']} × {gs['height']}) is saved.")
            return
        self.done_icon.setPixmap(icons.pixmap("check-circle", p["success"], 56))
        self.done_title.setText("You're all set")
        self.done_text.setText(f"Close this{f', close {game.name},' if running else ''} and press Play stretched — TrueStretch does the rest "
                               f"({gs['width']} × {gs['height']}{'' if mode else ', added automatically'}).")
