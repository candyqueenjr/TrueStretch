"""Main window: top bar (navigation + PLAY), pages, footer, tray icon, and the play / restore flows."""

import ctypes
import threading
import time
from ctypes import wintypes
from datetime import datetime

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QApplication, QButtonGroup, QDialog, QFileDialog, QFrame, QLabel, QMainWindow, QMenu,
                               QMessageBox, QPushButton, QStackedWidget, QSystemTrayIcon, QTabBar, QWidget)

from .. import APP_NAME, VERSION, display, hotkeys, language
from ..language import Done
from ..engine import MonitorDriversOn, StretchError
from ..paths import log, resource_path
from ..readcache import reads
from ..system import plain_error, set_dark_title_bar
from . import icons, live as live_text, theme, translate
from .game_page import GamePage
from .matches_page import MatchesPage
from .mypc_page import MyPcPage
from .optimize_page import OptimizePage
from .pages import AboutPage, BackupsPage, SettingsPage
from .welcome import WelcomeDialog
from . import stretch_test
from .widgets import Badge, FocusRing, TacticalButton, Toast, button, game_has_icon, game_pixmap, hbox, label, vbox

LOGO = resource_path("assets/logo.svg")


class _Background(QObject):
    """Carries a worker thread's result back to the UI thread."""
    done = Signal(object, object)       # result, exception


class _WindowRef:
    """What a background fix gets instead of the window: the native handle, read on the UI thread beforehand
    (UAC prompts are parented to it), and nothing else - widgets must not be touched from a worker thread."""

    def __init__(self, hwnd):
        self._hwnd = hwnd

    def winId(self):
        return self._hwnd
WM_HOTKEY = 0x0312
NAV_GAP = 5             # room between a tab's icon and its label


def render_logo(size, dpr=2.0):
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing)
    QSvgRenderer(str(LOGO)).render(painter, QRectF(0, 0, size * dpr, size * dpr))
    painter.end()
    pm.setDevicePixelRatio(dpr)
    return pm


def app_icon():
    ic = QIcon()
    for s in (16, 20, 24, 32, 48, 64, 128, 256):
        ic.addPixmap(render_logo(s, 1.0))
    return ic


class ConfirmResolutionDialog(QDialog):
    """'Keep this resolution?' with a countdown, so a blank screen fixes itself. (Test stretch: stretch_test.py)"""

    def __init__(self, parent, mode, seconds):
        super().__init__(parent)
        self.setWindowTitle(APP_NAME)
        self.setWindowFlag(Qt.WindowStaysOnTopHint)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setModal(True)
        self.setMinimumWidth(560)
        self.remaining = seconds
        p = theme.palette()
        ic = QLabel()
        ic.setPixmap(icons.pixmap("monitor", p["accent"], 30))
        self.countdown = label("", "Muted")
        title, text = "Keep this resolution?", f"Your desktop is now {mode}. If everything looks right, keep it."
        revert = button("Switch back", "undo", None, self.reject)
        keep = button("Keep it", "check", "Primary", self.accept)
        ic.setFixedWidth(30)
        head = hbox(spacing=16)                         # the text takes the room, not the gap beside the icon
        head.addWidget(ic, 0, Qt.AlignTop)
        head.addLayout(vbox(label(title, "H2"), label(text, "Muted", wrap=True), spacing=4), 1)
        revert.setDefault(True)                         # Enter without looking: switch back
        self.setLayout(vbox(
            head,
            self.countdown,
            hbox(None, revert, keep, spacing=8),
            spacing=18, margins=(24, 22, 24, 20)))
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(1000)
        self._tick(first=True)

    def _tick(self, first=False):
        if not first:
            self.remaining -= 1
        if self.remaining <= 0:
            self.reject()
            return
        self.countdown.setText(f"Switching back automatically in {self.remaining} s…")


class Backdrop(QWidget):
    """The window background: deep navy with a few thin diagonal lines and a faint oversized chevron - the kind of
    quiet geometric detail tactical game menus use behind their panels."""

    def paintEvent(self, _event):
        p = theme.palette()
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(p["bg"]))
        if not p["dark"]:
            return
        painter.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        line = QColor(p["text"])
        line.setAlpha(9)
        painter.setPen(QPen(line, 1))
        for i in range(5):
            x = w * 0.62 + i * 46
            painter.drawLine(int(x), h, int(x + h * 0.55), 0)
        chevron = QColor(p["accent"])
        chevron.setAlpha(10)
        painter.setPen(Qt.NoPen)
        painter.setBrush(chevron)
        cx, cy, s = w * 0.86, h * 0.62, min(w, h) * 0.32
        painter.drawPolygon(QPolygonF([QPointF(cx - s, cy - s), QPointF(cx, cy), QPointF(cx - s, cy + s),
                                       QPointF(cx - s * 0.72, cy + s), QPointF(cx + s * 0.28, cy),
                                       QPointF(cx - s * 0.72, cy - s)]))


class TabShell(QWidget):
    """One top-bar page holding several pages under a centred tab bar (Performance, Settings)."""

    def __init__(self, entries):
        super().__init__()
        self.setObjectName("Transparent")
        # A bare tab bar centred over a stack (QTabWidget's document mode ignored the centre alignment and left the
        # tabs hugging the window edge while the pages below are a centred column).
        self.tabs = QTabBar()
        self.tabs.setDocumentMode(True)
        self.tabs.setExpanding(False)
        self.tabs.setDrawBase(False)
        self.tabs.setFont(theme.button_font(11, spacing=2.0))
        self.tabs.setCursor(Qt.PointingHandCursor)
        self.stack = QStackedWidget()
        self.keys = []
        for key, name, page in entries:
            setattr(self, key, page)
            self.keys.append(key)
            self.tabs.addTab(name)
            self.stack.addWidget(page)
        self.tabs.currentChanged.connect(self._tab_changed)
        layout = vbox(hbox(None, self.tabs, None, spacing=0), self.stack, spacing=0, margins=(0, 10, 0, 0))
        self.setLayout(layout)
        self.on_change = None

    def _tab_changed(self, index):
        self.stack.setCurrentIndex(index)
        if self.on_change:
            self.on_change(self)
        else:
            self.refresh()

    def show_tab(self, name):
        self.tabs.setCurrentIndex(self.keys.index(name) if name in self.keys else 0)

    def select(self, name):
        """Switch to a page without refreshing it (the caller refreshes once)."""
        index = self.keys.index(name) if name in self.keys else 0
        self.tabs.blockSignals(True)
        self.tabs.setCurrentIndex(index)
        self.tabs.blockSignals(False)
        self.stack.setCurrentIndex(index)

    def current(self):
        return self.stack.currentWidget()

    def refresh(self):
        self.current().refresh()

    def settle(self):
        page = self.current()
        if hasattr(page, "settle"):
            page.settle()


def SettingsShell(engine, window):
    """SETTINGS: app settings, undo & backups and about in one place."""
    return TabShell([("general", "General", SettingsPage(engine, window)),
                     ("backups", "Backups", BackupsPage(engine, window)),
                     ("about", "About", AboutPage(engine, window))])


def PerformanceShell(engine, window, gid):
    """PERFORMANCE: everything about how your games run - Optimize Max, your matches, server ping and your PC."""
    from .servers_tab import ServersPage
    return TabShell([("optimize", "Optimize", OptimizePage(engine, window)),
                     ("matches", "Matches", MatchesPage(engine, window)),
                     ("servers", "Servers", ServersPage(engine, window, gid)),
                     ("mypc", "My PC", MyPcPage(engine, window, gid))])

    def settle(self):
        self.stack.currentWidget().settle()


class MainWindow(QMainWindow):
    NAV = [("game:valorant", "VALORANT", None), ("performance", "Performance", "chart"),
           ("settings", "Settings", "settings")]
    SUBPAGES = {"optimize": "performance", "matches": "performance", "servers": "performance", "mypc": "performance",
                "general": "settings", "backups": "settings", "about": "settings"}

    def __init__(self, engine):
        super().__init__()
        self.engine = engine
        self._quitting = False
        self.removal = None             # place.Removal once the player chose Remove TrueStretch: done after closing
        self._tray_hint_shown = False
        self._current = None
        self._busy = None               # caption of the background step running right now (see run_background)
        self.mini = None                # the small window for the second monitor (mini_window.py), while it's open
        self._again = {}                # gid -> until when "Play when I close it" counts
        self._tray_target = None        # where a click on the last Windows notification leads
        self._checking = False          # Check again is reading the PC
        self._hotkeys = None            # hotkeys.Hotkeys, made on first registration
        self.key_test = None            # "Something is wrong" wants to see the keys arrive: called instead of switching
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.setMinimumSize(900, 600)
        self._fit_to_screen(1240, 820)

        self._focus_ring = FocusRing(self)
        QApplication.instance().installEventFilter(self._focus_ring)
        central = Backdrop()
        central.setObjectName("Content")
        self.setCentralWidget(central)
        self.stack = QStackedWidget()
        self.topbar = self._build_topbar()
        self.footer = self._build_footer()
        from .update import QuietUpdater, UpdateBar, UpdateController
        self.update_bar = UpdateBar(self.open_update)
        self.updates = UpdateController(engine.settings, self)
        self.quiet_updates = QuietUpdater(self, engine)
        self.updates.available.connect(self._update_available)
        self.updates.result.connect(lambda level, text: engine.notify(level, text))
        self._update_holder = QWidget()
        self._update_holder.setObjectName("Transparent")
        self._update_holder.setLayout(vbox(self.update_bar, margins=(24, 14, 24, 0)))
        self._update_holder.hide()
        central.setLayout(vbox(self.topbar, self._update_holder, self.stack, self.footer, spacing=0))
        self.toast = Toast(central)

        self.pages = {}
        self.gid = next(iter(engine.games))
        with reads():                   # one display query serves every page built here, not 33
            self._build_pages()
            self.navigate(f"game:{self.gid}")

            self._build_tray()
            self._register_hotkey()
            engine.changed.connect(self.refresh_all)
            engine.message.connect(self.on_message)
            engine.game_state.connect(self._game_state)
            self.footer_timer = QTimer(self)
            self.footer_timer.timeout.connect(self._refresh_footer)
            self.footer_timer.start(3000)
            self.refresh_all()
        # A screen was plugged in, taken away or made the main one: a moment later Windows has settled, then VALORANT's
        # screen and its own size are looked up again.
        self.screens_timer = QTimer(self)
        self.screens_timer.setSingleShot(True)
        self.screens_timer.setInterval(1500)
        self.screens_timer.timeout.connect(self._screens_settled)
        for signal in ("screenAdded", "screenRemoved", "primaryScreenChanged"):
            getattr(QApplication.instance(), signal).connect(self._screens_moved)
        self.back_timer = QTimer(self)
        self.back_timer.timeout.connect(self._watch_back)
        self.back_timer.start(self.BACK_EVERY_MS)
        QTimer.singleShot(self.BACK_FIRST_MS, self, self._watch_back)

    # ---- layout -----------------------------------------------------------

    def logo_pixmap(self, size):
        return render_logo(size)

    def _build_topbar(self):
        bar = QFrame()
        bar.setObjectName("TopBar")
        bar.setFixedHeight(66)
        logo = QLabel()
        logo.setPixmap(render_logo(30))
        self.wordmark = label(APP_NAME, "Brand")
        brand = hbox(logo, self.wordmark, spacing=10)
        self.nav_group = QButtonGroup(self)
        self.nav_buttons = {}
        nav = hbox(spacing=2)
        for key, text, icon_name in self.NAV:
            nav.addWidget(self._nav(key, text, icon_name))
        self.play_btn = TacticalButton("Play stretched")
        self.play_says = ""             # what the button says, in English: the small window follows it
        self.play_btn.setFont(theme.button_font(12, spacing=2.4))
        self.play_btn.setMinimumWidth(230)
        self.play_btn.setCursor(Qt.PointingHandCursor)
        self.play_btn.clicked.connect(self._play_clicked)
        self.top_status = Badge("", "info")
        self.top_status.setFont(theme.button_font(9, spacing=1.6))
        layout = hbox(brand, 18, nav, None, self.play_btn, None, self.top_status, spacing=10,
                      margins=(18, 0, 18, 0))
        bar.setLayout(layout)
        return bar

    def _nav(self, key, text, icon_name):
        b = QPushButton()
        b.setText(text)
        b.setObjectName("TopNav")
        b.setFont(theme.button_font(12, spacing=2.0))
        b.setCheckable(True)
        b.setCursor(Qt.PointingHandCursor)
        b.setIconSize(QSize(16 + NAV_GAP, 16))
        b.setProperty("icon_name", icon_name)
        b.setProperty("full_text", text)
        b.clicked.connect(lambda: self.navigate(key))
        self.nav_group.addButton(b)
        self.nav_buttons[key] = b
        return b

    def _paint_nav_icons(self):
        p = theme.palette()
        for key, b in self.nav_buttons.items():
            name = b.property("icon_name")
            if name:
                b.setIcon(icons.icon(name, p["muted"], 16, active_color=p["text"], gap=NAV_GAP))
            elif key.startswith("game:"):
                gid = key.split(":", 1)[1]
                info = self.engine.info.get(gid)
                if game_has_icon(info):
                    b.setIcon(QIcon(icons.padded(game_pixmap(self.engine.games[gid], info, 16), NAV_GAP)))
                else:       # no game, no game icon: a line icon like the other tabs (it was a grey smudge)
                    b.setIcon(icons.icon("gamepad", p["muted"], 16, active_color=p["text"], gap=NAV_GAP))

    def _build_footer(self):
        bar = QFrame()
        bar.setObjectName("Footer")
        bar.setFixedHeight(32)
        self.footer_desktop = QLabel()
        self.footer_game = QLabel()
        self.footer_state = QLabel()
        self.footer_version = QLabel(f"V{VERSION}")
        bar.setLayout(hbox(self.footer_desktop, None, self.footer_state, self.footer_version,
                           spacing=26, margins=(20, 0, 20, 0)))
        return bar

    def _add_page(self, key, page):
        self.pages[key] = page
        self.stack.addWidget(page)
        if isinstance(page, TabShell):
            # its pages stay reachable by their own names: pages["optimize"], navigate("matches"), ...
            for sub in page.keys:
                self.pages[sub] = getattr(page, sub)
            page.on_change = self._refresh_page

    def navigate(self, key):
        aliases = {"home": f"game:{self.gid}"}
        target = aliases.get(key, key)
        target = self.SUBPAGES.get(target, target)
        page = self.pages.get(target)
        if not page:
            return
        self.nav_buttons[target].setChecked(True)
        self.stack.setCurrentWidget(page)
        self._current = target
        if key in self.SUBPAGES:
            page.select(key)
        self._refresh_page(page)
        if target.startswith("game:"):
            self.engine.settings.app["last_game"] = target.split(":", 1)[1]

    def open_hotkeys(self):
        """Settings › General, scrolled to Hotkeys - linked from the Stretch tab, where the keys are used."""
        self.navigate("general")
        page = self.pages.get("general")
        if page is not None and hasattr(page, "show_hotkeys"):
            page.show_hotkeys()

    def show_game(self, gid, tab=None):
        self.navigate(f"game:{gid}")
        if tab:
            self.pages[f"game:{gid}"].show_tab(tab)

    # ---- refresh / theme --------------------------------------------------

    def refresh_all(self):
        """Only the page on screen is redrawn; the others refresh when they're opened (keeps the app snappy)."""
        with reads():
            self._paint_nav_icons()
            page = self.pages.get(self._current)
            if page is not None and self.isVisible() and not self.isMinimized():   # hidden: refreshed when shown
                self._refresh_page(page)
            self._refresh_top()
            self._refresh_footer()
            self._refresh_tray()

    def _refresh_page(self, page):
        try:
            with reads():               # the display is asked once per refresh, however many widgets ask
                page.refresh()
                page.settle()
        except Exception:
            log.exception("Refreshing %s failed", type(page).__name__)

    # ---- background steps -------------------------------------------------

    def run_background(self, caption, work, done):
        """Runs work() in a worker thread so the window keeps drawing (administrator prompts, pnputil and driver
        calls take seconds; before 2.2.0 the window froze for up to a minute). The PLAY button shows `caption`
        meanwhile. done(result, error) runs on the UI thread afterwards; error is the exception work() raised."""
        if self._busy:
            self.engine.notify("info", f"Still busy: {self._busy.lower()}…")
            return False
        self._busy = caption
        self._refresh_top()
        bridge = _Background(self)

        def finish(result, error):
            self._busy = None
            bridge.deleteLater()
            try:
                done(result, error)
            finally:
                self.refresh_all()

        bridge.done.connect(finish, Qt.QueuedConnection)

        def run():
            try:
                bridge.done.emit(work(), None)
            except Exception as exc:    # every error reaches the UI thread; none dies silently in the worker
                bridge.done.emit(None, exc)

        threading.Thread(target=run, name="background-step", daemon=True).start()
        return True

    # ---- Check again --------------------------------------------------------

    CHECK_LIMIT_S = 20                  # a driver that doesn't answer never leaves the button on "Checking…"

    def check_again(self):
        """Look at the PC again in a worker thread (the window used to stand still meanwhile), then say what was found."""
        if self._checking:
            return
        self._checking = number = object()
        self._show_checking(True)
        bridge = _Background(self)

        def finish(found, error):
            if self._checking is not number:            # took too long, the button is free again
                return
            self._checking = False
            self._show_checking(False)
            if found is None:
                log.warning("Check again gave no answer: %s", error)
                self.engine.notify("warning", "Your PC didn't answer in time. Try Check again in a moment.")
            else:
                self.engine.apply_scan(found)

        def read():
            try:
                found, error = self.engine.scan_pc(), None
            except Exception as exc:
                found, error = None, exc
            try:
                bridge.done.emit(found, error)
            except RuntimeError:                        # the window was closed meanwhile
                pass

        bridge.done.connect(finish, Qt.QueuedConnection)
        threading.Thread(target=read, name="check-again", daemon=True).start()
        QTimer.singleShot(int(self.CHECK_LIMIT_S * 1000), lambda: finish(None, "timeout"))

    def find_game(self, gid, parent=None):
        """VALORANT is on this PC but wasn't found: the player shows the folder. True when that worked."""
        name = self.engine.games[gid].name
        folder = QFileDialog.getExistingDirectory(parent or self, f"Where is {name}? Choose its folder")
        if not folder:
            return False
        if self.engine.use_folder(gid, folder):
            return True
        QMessageBox.information(parent or self, APP_NAME,
                                f"{name} isn't in that folder. Choose the one with {name}.exe in it, for example "
                                f"D:\\Riot Games\\{name}\\live. If the game is still downloading, wait until it's done.")
        return False

    def _show_checking(self, on):
        for b in self.findChildren(QPushButton, "Ghost"):
            if b.property("check_again"):
                b.setText("Checking…" if on else "Check again")
                b.setEnabled(not on)

    def _screens_moved(self, _screen=None):
        if not self._quitting:
            self.screens_timer.start()

    def _screens_settled(self):
        try:
            self.engine.screens_changed()
        except OSError:                                 # the driver is still busy: the next look catches up
            log.warning("Reading the screens after a change failed", exc_info=True)

    # ---- the small window, and playing again after closing the game -------------

    def open_mini(self, quietly=False):
        """The small window for a second monitor. It comes back with every game until the player closes it."""
        if self.mini is None:
            from .mini_window import MiniWindow
            self.mini = MiniWindow(self.engine, self, self.gid)
        self.engine.settings.app["mini_window"] = True
        self.engine.settings.save()
        self.mini.open(quietly)

    def mini_closed(self):
        if self.mini is not None:
            self.mini.deleteLater()
            self.mini = None

    def stretch_action(self, action, gid=None):
        """A key or button on the live picture or the small window: more, less, toggle, again."""
        gid = gid or self.gid
        if action == "again":
            self.play_when_closed(gid)
        else:
            self._on_hotkey(action)

    AGAIN_S = 15 * 60                   # after that nobody expects VALORANT to start by itself any more
    AGAIN_WAIT_MS = 6000                # the game saves its files as it exits, and TrueStretch sets them up after 3 s

    def waits_to_play(self, gid):
        return time.monotonic() < self._again.get(gid, 0)

    def play_when_closed(self, gid):
        """This session can't stretch: start VALORANT again, stretched, as soon as the player has closed it. A second
        click takes it back. TrueStretch never closes the game itself."""
        if self.waits_to_play(gid):
            self._again.pop(gid)
        else:
            self._again[gid] = time.monotonic() + self.AGAIN_S
        self.engine.changed.emit()

    def _game_state(self, gid, running):
        if running:
            app = self.engine.settings.app
            if app.get("mini_window") and self.mini is None and len(QApplication.screens()) > 1:
                self.open_mini(quietly=True)
        elif self.waits_to_play(gid):
            self._again.pop(gid)
            QTimer.singleShot(self.AGAIN_WAIT_MS, lambda: self.play(gid) if not self.engine.running.get(gid) else None)
        else:
            self._again.pop(gid, None)

    def _say(self, text):
        self.play_says = text
        self.play_btn.setText(text)

    def _refresh_top(self):
        e, gid = self.engine, self.gid
        running = e.running.get(gid)
        live = e.session_status(gid)
        if self._busy:
            text, kind = self._busy.upper() + "…", "info"
            self._say("Working…")
            self.play_btn.setEnabled(False)
            self.play_btn.setToolTip(self._busy + "…")
        elif running:
            # the hotkey stays out of this badge: it's on the Stretch tab's card
            text, kind = live.badge.split(" (")[0].upper(), live.kind
            self._say("In game" if getattr(self, "_compact", False) else "VALORANT running")
            self.play_btn.setEnabled(False)
            self.play_btn.setToolTip(live_text.said_together(live))
        elif e.is_launching(gid):
            # Starting: say so on the button and don't let a second click launch the game twice.
            # After a while the Riot Client is asking for something: the button then brings it to the front.
            text, kind = "WAITING FOR VALORANT", "info"
            self._say(("Riot Client" if getattr(self, "_compact", False) else "Show Riot Client")
                                  if live.stuck else "Starting…")
            self.play_btn.setEnabled(live.stuck)
            self.play_btn.setToolTip(live_text.said_together(live))
        elif not e.info.get(gid) or not e.info[gid].installed:
            # The one useful thing to do is get the game: the big button does that instead of sitting there dead.
            downloading = bool(e.info.get(gid) and e.info[gid].extra.get("downloading"))
            text, kind = "", "info"
            self._say("Downloading…" if downloading else "Get VALORANT")
            self.play_btn.setEnabled(not downloading)
            self.play_btn.setToolTip("VALORANT is still downloading in the Riot Client — TrueStretch notices when "
                                     "it's ready." if downloading else
                                     "Opens the official VALORANT download page. TrueStretch notices the install by "
                                     "itself and this button becomes Play stretched.")
        else:
            text, kind = "", "success"
            self._say("Play" if getattr(self, "_compact", False) else "Play stretched")
            self.play_btn.setEnabled(True)
            self.play_btn.setToolTip("Sets everything up and starts VALORANT; the desktop stretches once a match "
                                     "has loaded")
        self.top_status.set(text, kind)
        self.top_status.setVisible(bool(text) and not getattr(self, "_compact", False))
        self.play_btn.updateGeometry()

    def _refresh_footer(self):
        p = theme.palette()
        current = display.current_mode()
        dot = lambda color: f'<span style="color:{color}">■</span>'
        self.footer_desktop.setText(f"{dot(p['info'])}&nbsp; DESKTOP {current}" if current else "")
        st = self.engine.state
        color = f"{dot(p['success'])}&nbsp; GAME COLOR ON &nbsp;&nbsp;&nbsp; " if self.engine.color_active() else ""
        if self.engine.play_mode_active():
            color += f"{dot(p['success'])}&nbsp; FULL POWER ON &nbsp;&nbsp;&nbsp; "
        self.footer_state.setText(color + (f"{dot(p['accent'])}&nbsp; STRETCHED" if st.stretched
                                           else f"{dot(p['faint'])}&nbsp; NATIVE"))
        self._refresh_top()

    def apply_theme(self):
        before = theme.palette()
        theme.set_theme(self.engine.settings.app["theme"])
        QApplication.instance().setStyleSheet(theme.stylesheet())
        set_dark_title_bar(int(self.winId()), theme.palette()["dark"])
        self.centralWidget().update()
        if theme.palette() is not before and self.pages:
            # Icons are drawn in the theme's colours when a page is built: rebuild the pages so a theme switch
            # takes full effect right away instead of after a restart. Later, so the click that asked for it
            # finishes first.
            QTimer.singleShot(0, self._rebuild_pages)
        self.refresh_all()
        if self.mini is not None:
            set_dark_title_bar(int(self.mini.winId()), theme.palette()["dark"])

    def apply_language(self, choice):
        """Settings and the tour: the whole window in another language, right away."""
        self.engine.settings.app["language"] = choice
        self.engine.save()
        before = language.code()
        if translate.use(choice) == before:
            return
        log.info("Language: %s", language.code())
        for b in self.nav_buttons.values():
            b.setText(b.property("full_text"))
            b.setToolTip(b.property("full_text"))
        if self.tray:
            self.tray.setContextMenu(self._tray_menu())
        if self.updates.release is not None and not self.update_bar.isHidden():
            self.update_bar.show_release(self.updates.release)
        if self.mini is not None:
            self.mini.shut()
            self.mini_closed()
            self.open_mini(quietly=True)
        QTimer.singleShot(0, self._rebuild_pages)       # later, so the click that asked for it finishes first
        self.refresh_all()

    def _say_language(self):
        """Windows isn't in English, so TrueStretch isn't either: said once, with the way back."""
        app = self.engine.settings.app
        if language.code() != "en" and app.get("language_seen") != language.code():
            app["language_seen"] = language.code()
            self.engine.save()
            self.engine.notify("info", "TrueStretch now speaks your language. Prefer English? Settings › General › Language.")

    def _build_pages(self):
        for gid in self.engine.games:
            self._add_page(f"game:{gid}", GamePage(self.engine, self, gid))
        self._add_page("performance", PerformanceShell(self.engine, self, self.gid))
        self._add_page("settings", SettingsShell(self.engine, self))

    def _rebuild_pages(self):
        if self.is_busy():              # Optimize is checking or changing something: its page stays until that is done
            QTimer.singleShot(300, self._rebuild_pages)
            return
        current = self._current
        tabs = {k: self.pages[k].tabs.currentIndex() for k in ("settings", "performance") if k in self.pages}
        self.stack.hide()               # without this the next page is shown while the old ones go, and Optimize scans for nothing
        for key in [k for k in self.pages if k not in self.SUBPAGES]:      # top pages own their sub-pages
            self.stack.removeWidget(self.pages[key])
            self.pages[key].deleteLater()
        self.pages = {}
        self._build_pages()
        self.navigate(current or f"game:{self.gid}")
        for k, i in tabs.items():
            self.pages[k].tabs.setCurrentIndex(i)
        self.stack.show()

    def showEvent(self, event):
        super().showEvent(event)
        set_dark_title_bar(int(self.winId()), theme.palette()["dark"])
        QTimer.singleShot(0, self.refresh_all)
        if getattr(self, "started_in_tray", False) and not getattr(self, "_notices_done", False):
            QTimer.singleShot(500, self.startup_notices)    # started with Windows: say it the first time it opens

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange and not self.isMinimized() and self.isVisible():
            QTimer.singleShot(0, self.refresh_all)

    def _fit_to_screen(self, w, h):
        """Open at the preferred size, but never bigger than the screen (a 1366x768 laptop or a 1080p screen at 150%
        scaling has less room than 1240x820), centred."""
        screen = QApplication.primaryScreen()
        if not screen:
            self.resize(w, h)
            return
        area = screen.availableGeometry()
        w, h = min(w, int(area.width() * 0.92)), min(h, int(area.height() * 0.9))
        self.resize(max(w, 900), max(h, 600))
        self.move(area.x() + (area.width() - self.width()) // 2, area.y() + (area.height() - self.height()) // 2)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.toast.reposition()
        w = event.size().width()
        self.wordmark.setVisible(w >= 1180)

        self._compact = w < 1040
        self.play_btn.setMinimumWidth(150 if self._compact else 230)
        self._refresh_top()
        # Narrow window: every tab keeps its label, just set tighter (the old rule left "VALORANT" in words and the
        # other four as bare icons - inconsistent, and a new player had to guess what the icons were).
        tight = w < 1000
        if tight != getattr(self, "_tight_nav", None):
            self._tight_nav = tight
            font = theme.button_font(10.5 if tight else 12, spacing=1.2 if tight else 2.0)
            for b in self.nav_buttons.values():
                b.setFont(font)
                b.setProperty("tight", "true" if tight else "false")
                b.style().unpolish(b)
                b.style().polish(b)
                b.updateGeometry()          # a button doesn't re-measure itself after a font change: labels clipped
        for b in self.nav_buttons.values():
            b.setText(b.property("full_text"))
            b.setToolTip(b.property("full_text"))

    # ---- settings that changed back ----------------------------------------

    BACK_FIRST_MS, BACK_EVERY_MS = 90 * 1000, 6 * 60 * 60 * 1000

    def _watch_back(self):
        """A quiet look, a while after the start and every few hours: are the Optimize Max settings still in place? Only
        for players who used it, and never while the game starts or runs."""
        page = self.pages["optimize"]
        if (self.engine.running.get(self.gid) or self.engine.is_launching(self.gid) or self.is_busy()
                or not page.opt.changed_ids()):
            return False
        page.scan()
        return True

    def tell_back(self, n):
        self.engine.notify("warning", f"{n} FPS setting{'s' if n != 1 else ''} changed back, maybe by an update. "
                                      f"Performance › Optimize sets {'them' if n != 1 else 'it'} again with one click.")
        self._tray_target = "optimize"          # after notify: every message forgets the last one's target

    def _tray_message_clicked(self):
        self.bring_to_front()
        target, self._tray_target = self._tray_target, None
        if target:
            self.navigate(target)

    # ---- messages ---------------------------------------------------------

    def on_message(self, level, text):
        looking = self.isVisible() and not self.isMinimized()
        self._tray_target = None
        if level == "routine":                   # every round: shown only to someone looking at the window
            if looking and self.isActiveWindow():
                self.toast.show_message("success", text)
            return
        game_in_front = any(self.engine.running.values()) and not self.isActiveWindow()
        if looking and not (game_in_front and level in ("warning", "error")):
            self.toast.show_message(level, text)
        elif self.tray and self.engine.settings.app["notifications"] and level != "info":
            # Warnings while the game is in front go to Windows (a toast inside a window behind the game is never
            # seen); everything else stays in the window.
            kind = {"error": QSystemTrayIcon.Critical, "warning": QSystemTrayIcon.Warning}.get(
                level, QSystemTrayIcon.Information)
            self.tray.showMessage(APP_NAME, text, kind, 4000)

    def _error(self, text):
        log.error(text)                      # a message box only (it used to show a toast with the same text too)
        self.engine.history.append((datetime.now(), "error", text))
        box = QMessageBox(self)
        box.setWindowTitle(APP_NAME)
        box.setIcon(QMessageBox.Warning)
        box.setText(text)
        box.exec()

    # ---- flows ------------------------------------------------------------

    def _play_clicked(self):
        """The big button: Play, or - while VALORANT is slow to start - the Riot Client's window to the front."""
        live = self.engine.session_status(self.gid)
        if live is None or not live.stuck or self.engine.running.get(self.gid):
            self.play(self.gid)
            return
        try:
            self.engine.show_launcher(self.gid)
        except StretchError as exc:
            self._error(plain_error(exc))

    def _launcher_ready(self, gid):
        """Is there a Riot Client to start the game with? Asked BEFORE Play changes anything: without one the player
        used to get the administrator prompt and changed files first, and only then an error."""
        if self.engine.info[gid].launcher:
            return True
        self.engine.refresh(quiet=True)             # it may just have been installed again
        if self.engine.info[gid].launcher:
            return True
        name = self.engine.games[gid].name
        if self._ask("The Riot Client is missing", f"{name} is on this PC, but the Riot Client that starts it isn't. "
                     f"Install it from Riot's {name} page. TrueStretch notices it by itself, then press Play "
                     "stretched again. Nothing was changed.", "Get the Riot Client", "Not now"):
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            from .game_page import GET_GAME
            QDesktopServices.openUrl(QUrl(GET_GAME.get(gid, "")))
        return False

    def play(self, gid, launch=True):
        game = self.engine.games[gid]
        info = self.engine.info.get(gid)
        if not (info and info.installed):            # e.g. from the tray: never an admin prompt for a missing game
            downloading = bool(info and info.extra.get("downloading"))
            if downloading:
                self.engine.notify("info", f"{game.name} is still downloading — press Play stretched when the Riot "
                                           "Client says it's ready.")
            else:
                from .game_page import GET_GAME
                from PySide6.QtCore import QUrl
                from PySide6.QtGui import QDesktopServices
                if GET_GAME.get(gid):
                    QDesktopServices.openUrl(QUrl(GET_GAME[gid]))
            return
        if self.engine.running.get(gid):
            current = game.current_settings(self.engine.info[gid]) if hasattr(game, "current_settings") else None
            if current and current.get("ready"):
                self.engine.notify("info", f"{game.name} is already running and set up — it stretches as soon as "
                                           "a match loads.")
            else:
                self._error(f"{game.name} is already running. Close it, then press Play stretched again.")
            return
        if launch and not self._launcher_ready(gid):
            return
        try:
            self.engine.prepare(gid)
        except MonitorDriversOn:
            # The first time: say in plain words what the Windows prompt is for BEFORE it appears (it says "Windows
            # Command Processor", which means nothing to a player). pnputil then runs in the background so the
            # window keeps drawing; Play continues once it's done.
            if not self.engine.settings.app.get("drivers_explained"):
                if not self._ask("Windows will ask for permission once",
                                 "VALORANT reads your monitor's real 16:9 shape and squeezes the stretch back. "
                                 "TrueStretch turns the monitor drivers off in Device Manager so it can't — your "
                                 "screens keep working. Windows shows its permission prompt (\"Windows Command "
                                 "Processor\"): press Yes.\n\nOn some laptops the brightness keys stop working "
                                 "while they're off. Undo everything (Settings) turns them back on.",
                                 "Continue", "Not now"):
                    return
                self.engine.settings.app["drivers_explained"] = True
                self.engine.settings.save()
            self.engine.notify("info", "Turning the monitor drivers off (Windows asks for permission once)…")
            hwnd = int(self.winId())

            def done(_result, error):
                if error is not None:
                    text = (str(error) if isinstance(error, StretchError)
                            else f"Couldn't change the monitor drivers: {error}")
                    if "declined" in text.lower():
                        # No dead end: say what it means and offer it again.
                        if self._ask("Permission wasn't given", "Without it VALORANT squeezes the stretch back to "
                                     "normal. Nothing was changed.", "Try again", "Cancel"):
                            self.play(gid, launch)
                        return
                    self._error(text)
                elif self.engine.monitor_drivers_on(gid):
                    self._error("Some monitor drivers are still on. Restart your PC, then press Play stretched.")
                else:
                    self.play(gid, launch)

            self.run_background("Turning monitor drivers off",
                                lambda: self.engine.set_monitor_drivers(False, hwnd), done)
            return
        except StretchError as exc:
            self._error(plain_error(exc))
            return
        if launch:
            try:
                self.engine.launch(gid)
            except StretchError as exc:
                self._error(plain_error(exc))

    def test_stretch(self, gid):
        """Stretch the desktop for a few seconds so the player can SEE whether the screen fills edge to edge. Black
        bars: the scaling is set again and the test offered once more; "Something is wrong" only comes after that."""
        for attempt in (1, 2):
            result = stretch_test.run(self.engine, gid, self if self.isVisible() else None)
            if result.answer in ("running", "error"):
                self._error(result.text)
                return
            if result.answer == "fills":
                self.engine.notify("success", "Your screen stretches correctly — you're ready to play.")
                return
            if result.answer != "bars":
                if result.back:
                    self.engine.notify("info", "Test ended — your normal resolution is back. Press Test stretch any "
                                               "time.")
                return
            if attempt == 1 and not self._ask("Fixed — look once more?", "TrueStretch has just set the scaling to full "
                                              "screen again, in your graphics driver and in Windows.", "Test again",
                                              "Not now"):
                return
        page = self.pages.get(f"game:{gid}")
        if page is not None:
            page.troubleshoot("bars", still=True)

    def restore(self, gid):
        game = self.engine.games[gid]
        if not self._ask(f"Put back {game.name}'s original settings?",
                         f"Your {game.name} settings files go back to how they were before TrueStretch, and your "
                         "desktop to its normal resolution.", "Restore normal"):
            return
        try:
            self.engine.restore(gid)
        except StretchError as exc:
            self._error(plain_error(exc))

    def is_busy(self):
        return bool(self._busy) or bool(self.pages["optimize"].busy)

    def undo_everything(self):
        """One list of everything TrueStretch changed, undone with one button (Settings, Backups)."""
        if self.is_busy():
            self.engine.notify("info", "TrueStretch is still working on something — try again in a moment.")
            return
        from .undo_dialog import UndoEverythingDialog
        UndoEverythingDialog(self.engine, self, self.pages["optimize"].opt).exec()

    def remove_app(self):
        """Remove TrueStretch: everything put back, then the program itself (Settings, Windows' Installed apps)."""
        if self.is_busy() or QApplication.activeModalWidget() is not None:
            self.engine.notify("info", "TrueStretch is still working on something. Try again in a moment.")
            return
        from .remove_dialog import RemoveDialog
        log.info("Remove TrueStretch opened")
        dialog = RemoveDialog(self.engine, self, self.pages["optimize"].opt)
        dialog.exec()
        if dialog.removal is not None:
            self.removal = dialog.removal
            self.quit()

    def hand_over(self, exe):
        """A newer TrueStretch.exe was opened while this one runs: it takes over, instead of nothing happening."""
        if any(self.engine.running.values()) or self.engine.state.stretched or self.is_busy() \
                or QApplication.activeModalWidget() is not None:
            self.engine.notify("info", "You opened a newer TrueStretch. Close VALORANT and any open window here, then open "
                                       "it again.")
            return
        log.info("A newer TrueStretch was opened: handing over to %s", exe)
        from .update import restart_confirmed
        self.engine.notify("info", "Starting the newer TrueStretch you opened…")
        restart_confirmed(self, exe)

    def after_undo_everything(self):
        page = self.pages["optimize"]
        page.last_run, page.results = None, {}
        if page._scanned:
            page._sync_selection()
            page.render()
        self.engine.changed.emit()

    def run_fix(self, item):
        """Runs a My PC fix after the click finishes (the page is rebuilt afterwards)."""
        QTimer.singleShot(0, lambda: self._run_fix(item))

    def _run_fix(self, item):
        if getattr(item, "background", None):
            ref = _WindowRef(int(self.winId()))

            def done(_result, error):
                if error is not None:
                    self._error(str(error) if isinstance(error, (StretchError, OSError, display.DisplayError))
                                else f"{item.fix_label} failed: {error}")

            self.run_background(item.background, lambda: item.fix(ref), done)
            return
        try:
            undo = item.fix(self)
        except (StretchError, OSError, display.DisplayError) as exc:
            self._error(plain_error(exc))
            return
        if callable(undo):
            app = self.engine.settings.app
            current = display.current_mode(self.engine.display_for(next(iter(self.engine.games))).device)
            if app["confirm_display_change"]:
                dialog = ConfirmResolutionDialog(self, current, app["confirm_seconds"])
                if dialog.exec() != QDialog.Accepted:
                    try:
                        undo()
                        self.engine.notify("info", "Switched back.")
                    except (OSError, display.DisplayError) as exc:
                        self._error(plain_error(exc))
        self.engine.changed.emit()

    def startup(self):
        """First launch: welcome tour. Every launch: offer to undo a stretch left over from a crash."""
        if not self.engine.settings.app.get("onboarded"):
            self.show_welcome()
            self.engine.settings.app["language_seen"] = language.code()       # the tour shows the choice
        self.check_recovery()
        self.startup_notices()

    def startup_notices(self):
        """Things worth saying once per start (hotkeys taken). A copy that started in the tray with Windows says
        them the first time its window opens - before 3.6.0 they were never said at all."""
        if getattr(self, "_notices_done", False):
            return
        self._notices_done = True
        self._say_language()
        state = hotkeys.current()
        if not state.ok:
            self.engine.notify("warning", state.summary() + " (Settings → Hotkeys)")
        elif state.fell_back and self.engine.settings.app.get("hotkeys_seen") != state.active:
            self.engine.notify("info", state.summary())      # once per change of keys, not at every start
        if state.ok and self.engine.settings.app.get("hotkeys_seen") != state.active:
            self.engine.settings.app["hotkeys_seen"] = state.active
            self.engine.save()

    # ---- updates ----------------------------------------------------------

    def _update_available(self, release):
        self.update_bar.show_release(release)
        self._update_holder.show()
        quiet = self.quiet_updates.offer(release)       # installs by itself once nobody is looking
        if self.tray and not quiet and (not self.isVisible() or self.isMinimized()):
            self.tray.showMessage(APP_NAME, f"Version {release.version} is available — open TrueStretch to update.",
                                  QSystemTrayIcon.Information, 5000)
        self.refresh_all()

    def open_update(self):
        release = self.updates.release
        if release is None:
            self.updates.check(manual=True)
            return
        if any(self.engine.running.values()):
            self._error("Close VALORANT first, then update — TrueStretch is switching your resolution while you play.")
            return
        from .update import UpdateDialog
        UpdateDialog(release, self).exec()

    def show_welcome(self):
        if not self.isVisible():
            self.bring_to_front()
        while WelcomeDialog(self.engine, self).exec() == WelcomeDialog.AGAIN:       # in the language just chosen
            pass
        self.engine.settings.app["onboarded"] = True
        self.engine.save()

    def check_recovery(self):
        if not self.engine.needs_recovery():
            # No stretch on record - but the screen or Windows' saved resolution may still be stretched (a driver,
            # another program, an older version). Nothing to ask: nobody wants a stretched desktop outside the game.
            if not any(self.engine.running.values()):
                self.engine.fix_leftover_stretch(self.gid, "at start")
            return
        mode = display.Mode.from_list(self.engine.state.data.get("mode"))
        if self._ask("Your desktop is still stretched", f"It's still at {mode} from last time — TrueStretch or the "
                     "game closed unexpectedly.", "Switch back now", "Keep it stretched"):
            self.engine.revert_display("recovered")

    def _ask(self, title, text, yes, no="Cancel"):
        """A question with real verbs on the buttons instead of Yes / No."""
        box = QMessageBox(self if self.isVisible() else None)
        box.setWindowTitle(APP_NAME)
        box.setIcon(QMessageBox.Question)
        box.setText(title)
        box.setInformativeText(text)
        ok = box.addButton(yes, QMessageBox.AcceptRole)
        box.addButton(no, QMessageBox.RejectRole)
        box.setDefaultButton(ok)
        box.exec()
        return box.clickedButton() is ok

    # ---- tray & closing ---------------------------------------------------

    def _build_tray(self):
        self.tray = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(app_icon(), self)
        self.tray.setToolTip(APP_NAME)
        self.tray.setContextMenu(self._tray_menu())
        self.tray.activated.connect(
            lambda reason: self.bring_to_front() if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick)
            else None)
        self.tray.messageClicked.connect(self._tray_message_clicked)
        self.tray.show()

    def _tray_menu(self):
        menu = self._menu = QMenu()
        self.tray_actions = {}
        for gid, game in self.engine.games.items():
            self.tray_actions[gid] = menu.addAction(f"Play {game.name} stretched", lambda g=gid: self.play(g))
        self.tray_setups = QMenu(menu)                  # "Ranked", "Fun": only there once the player has saved some
        self.tray_setups.aboutToShow.connect(self._fill_tray_setups)
        self.tray_setups_action = menu.addMenu(self.tray_setups)
        self.tray_setups_action.setText("Setups")
        self.tray_revert = menu.addAction("Back to normal resolution", lambda: self.engine.revert_display("tray"))
        menu.addSeparator()
        menu.addAction(f"Open {APP_NAME}", self.bring_to_front)
        menu.addAction("Small window", self.open_mini)
        menu.addAction("Quit", self.quit)
        return menu

    def _fill_tray_setups(self):
        self.tray_setups.clear()
        for c in self.engine.setup_choices(self.gid):
            action = self.tray_setups.addAction(Done(c.name), lambda n=c.name: self.engine.use_setup(self.gid, n))
            action.setCheckable(True)
            action.setChecked(c.chosen)

    def _refresh_tray(self):
        if not self.tray:
            return
        self.tray_setups_action.setVisible(bool(self.engine.gs(self.gid).get("setups")))
        for gid, action in self.tray_actions.items():
            info = self.engine.info.get(gid)
            action.setEnabled(not self.engine.running.get(gid) and bool(info and info.installed))
        self.tray_revert.setEnabled(self.engine.state.stretched)
        live = self.engine.session_status(self.gid)     # Windows cuts tray tooltips at 127 characters
        self.tray.setToolTip(f"{APP_NAME} — " + (live.title if live else "desktop stretched" if
                                                self.engine.state.stretched else "ready")[:100])

    # ---- global hotkey (works while the game has focus) --------------------

    def _register_hotkey(self):
        """Registers the hotkeys the player chose (Settings → Hotkeys); on Automatic, a set another program already
        holds is skipped by itself. Called again when the choice changes. Returns the hotkeys.State."""
        if self._hotkeys is None:
            user32 = ctypes.windll.user32
            self._hotkeys = hotkeys.Hotkeys(lambda h, i, m, k: bool(user32.RegisterHotKey(h, i, m, k)),
                                            lambda h, i: user32.UnregisterHotKey(h, i))
        state = self._hotkeys.apply(int(self.winId()), self.engine.settings.app.get("hotkeys", "auto"))
        self.hotkey_ok = state.ok
        if state.taken or state.missing:
            log.warning("Hotkeys: skipped %s (taken), using %s, missing %s", ",".join(state.taken) or "-",
                        state.active, ",".join(state.missing) or "-")
        return state

    def look_at_keys(self):
        """hotkeys.State with `free`: which of the key sets another program holds right now."""
        if self._hotkeys is None:
            self._register_hotkey()
        state = self._hotkeys.look(int(self.winId()))
        self.hotkey_ok = state.ok
        return state

    def report_problem(self):
        """The support file on the Desktop and the form it belongs to (Settings and "Something is wrong")."""
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from ..support import create_support_file
        from ..updater import REPO
        try:
            path = create_support_file(self.engine)
        except OSError as exc:
            self.engine.notify("error", f"Couldn't create the support file: {plain_error(exc)}")
        else:
            self.engine.notify("success", f"Support file saved: {path.name} (on your Desktop). Attach it to the form.")
        QDesktopServices.openUrl(QUrl(f"https://github.com/{REPO}/issues/new/choose"))

    def change_hotkeys(self, choice):
        """Settings → Hotkeys: register the new keys at once and say which ones work."""
        self.engine.settings.app["hotkeys"] = choice
        self.engine.save()
        state = self._register_hotkey()
        self.engine.notify("success" if state.ok else "warning",
                           ("Hotkeys: " + state.summary()) if state.ok else state.summary())
        self.engine.changed.emit()                  # every hint in the window names the new keys

    def nativeEvent(self, event_type, message):
        if bytes(event_type) == b"windows_generic_MSG":
            msg = wintypes.MSG.from_address(int(message))
            action = hotkeys.which(msg.wParam) if msg.message == WM_HOTKEY else None
            if action:
                QTimer.singleShot(0, lambda a=action: self._on_hotkey(a))
                return True, 0
        return super().nativeEvent(event_type, message)

    def _on_hotkey(self, action="toggle"):
        if self.key_test is not None:
            self.key_test(action)
            return
        gid = next(iter(self.engine.games))
        try:
            if action == "toggle":
                self.engine.toggle_stretch(gid)
            else:
                self.engine.step_stretch(gid, +1 if action == "more" else -1)
        except StretchError as exc:
            self.engine.notify("error", plain_error(exc))

    def bring_to_front(self):
        self.show()
        self.setWindowState((self.windowState() & ~Qt.WindowMinimized) | Qt.WindowActive)
        self.raise_()
        self.activateWindow()

    def quit(self):
        # Quitting while VALORANT runs stops the automatic stretching mid-session (menus stay stretched until the
        # game closes, and the next agent select can lock VALORANT to the wrong size): ask first.
        if any(self.engine.running.values()) and not self._ask(
                "VALORANT is still running", "If TrueStretch quits now, it can't switch the stretch on and off for "
                "the rest of this session. Your normal resolution comes back when VALORANT closes.",
                "Quit anyway", "Keep running"):
            return
        self._quitting = True
        self.close()

    def closeEvent(self, event):
        if not self._quitting and self.tray and self.engine.settings.app["close_to_tray"]:
            event.ignore()
            self.hide()
            if self.quiet_updates.release is not None or self.quiet_updates.pending_exe is not None:
                QTimer.singleShot(2000, self.quiet_updates.try_now)   # an update was waiting for the tray
            if not self._tray_hint_shown:
                self._tray_hint_shown = True
                self.tray.showMessage(APP_NAME, "Still running in the tray, so it can switch your resolution back "
                                      "after you play.", QSystemTrayIcon.Information, 3500)
            return
        if self.mini is not None:
            self.mini.shut()
        self.engine.settings.save()
        self.engine.shutdown()
        if self.tray:
            self.tray.hide()
        event.accept()
        QApplication.instance().quit()
