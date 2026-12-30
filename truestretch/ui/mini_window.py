"""The small window for the second monitor: stretched or not, less / wider, back to normal.

A plain window like any other: it never lies over the game and has nothing to do with it. It opens on a screen VALORANT
isn't on, stays where the player puts it, and comes back by itself with the next game until the player closes it."""

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QSizePolicy, QWidget

from .. import APP_NAME, display, hotkeys
from ..readcache import reads
from ..system import set_dark_title_bar
from . import live as live_text
from .stretch_view import StretchView
from .theme import palette
from .widgets import button, hbox, label, vbox

SIZE = (400, 372)
MARGIN = 24


def game_screen(engine, gid, screens):
    """The QScreen VALORANT is played on: found by its corner on the desktop, else the main one (first)."""
    d = engine.display_for(gid)
    pos = display.desktop_position(d.device) if d else None
    return next((s for s in screens if pos and (s.geometry().x(), s.geometry().y()) == tuple(pos)), screens[0])


def place(saved, screens, game, size=SIZE):
    """Where the window opens: where the player left it while that spot is still on a screen, else the bottom right corner
    of a screen the game isn't on (of the game's own screen when there is no other)."""
    w, h = size
    if isinstance(saved, (list, tuple)) and len(saved) == 4 and all(isinstance(v, int) for v in saved):
        spot = QRect(*saved)
        for s in screens:
            seen = s.availableGeometry().intersected(spot)
            if seen.width() >= min(200, spot.width()) and seen.height() >= min(120, spot.height()):
                return spot
    area = next((s for s in screens if s is not game), game).availableGeometry()
    w, h = min(w, area.width()), min(h, area.height())
    return QRect(area.right() - w - MARGIN, area.bottom() - h - MARGIN, w, h)


class MiniWindow(QWidget):
    def __init__(self, engine, window, gid):
        super().__init__(None, Qt.Window)
        self.engine, self.window_, self.gid = engine, window, gid
        self.setWindowTitle(f"{APP_NAME} — small window")
        self.setWindowIcon(window.windowIcon())
        self.setObjectName("Content")
        self.setAttribute(Qt.WA_StyledBackground)
        self.setMinimumSize(340, 320)
        self.closing = False                    # closed by the program, not by the player
        self.view = StretchView(bar=False)
        self.view.setMinimumHeight(120)
        self.view.setMaximumHeight(16777215)
        self.view.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.view.ready.connect(self.refresh)
        self.line = label("", "Muted", wrap=True)
        self.line.setMinimumHeight(38)
        self.line.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.less = button("Less", None, None, lambda: self._do("less"))
        self.more = button("Wider", None, None, lambda: self._do("more"))
        self.size_text = label("", "H2")
        self.size_text.setAlignment(Qt.AlignCenter)
        self.main = button("", None, "Primary", self._main_clicked)      # red: start or stretch
        self.calm = button("", None, None, self._main_clicked)           # the rest: back to normal, skip, cancel
        self.calm.setMinimumHeight(44)
        self.open_app = button("Open TrueStretch", None, "Ghost", window.bring_to_front)
        levels = hbox(self.less, spacing=8)
        levels.addWidget(self.size_text, 1)
        levels.addWidget(self.more)
        bottom = hbox(spacing=8)
        bottom.addWidget(self.main, 1)
        bottom.addWidget(self.calm, 1)
        bottom.addWidget(self.open_app)
        self.setLayout(vbox(self.view, vbox(self.line, levels, bottom, spacing=10, margins=(16, 8, 16, 14)), spacing=0))
        self.layout().setStretch(0, 1)
        engine.changed.connect(self.refresh)

    # ---- what it says -----------------------------------------------------

    def refresh(self):
        if not self.isVisible() or self.isMinimized():
            return
        with reads():
            self._fill()

    def _fill(self):
        engine, gid, gs = self.engine, self.gid, self.engine.gs(self.gid)
        live, playing = live_text.describe(engine, gid), bool(engine.running.get(gid))
        waiting = self.window_.waits_to_play(gid)
        native = engine.native_mode(gid)
        factor = live_text.stretch_factor(native, int(gs["width"]), int(gs["height"])) or 1.0
        self.window_._refresh_top()             # the main button follows the big one: never an old label
        play, says = self.window_.play_btn, self.window_.play_says
        ready = "Get" not in says and "ownloading" not in says
        if live is None:
            live = live_text.Live("ready", live_text.NORMAL, "Your next match" if ready else "Not installed yet",
                                  live_text.said(engine, gid, display.Mode(int(gs["width"]), int(gs["height"]), 0)) if ready
                                  else "VALORANT",
                                  f"Stretches{self._where()} when the map has loaded, normal in menus." if ready else
                                  "Your size is saved for when it's here.", factor=factor)
        self.view.set_live(live)
        self.size_text.setText(f"{gs['width']} × {gs['height']}")
        line = live.line
        if live.key == "stretched":
            line = "Back to normal by itself when the match ends."
        elif live.key in ("native", "paused", "by_hand") and not line:
            line = "This match runs at your normal resolution."
        elif live.key == "menu" and engine.paused:
            line = "Paused: your next match stays normal."
        self.line.setText("Close VALORANT whenever you like. It starts again by itself, stretched." if waiting else line)
        more, less = live_text.neighbours(engine, gid)
        for b, words, action in ((self.more, more, "more"), (self.less, less, "less")):
            b.setEnabled(bool(words))
            b.setToolTip(f"{words} ({hotkeys.label(action)} in the game)" if words else
                         "This is the " + ("strongest" if action == "more" else "lightest") + " stretch")
        # one main button: what a player wants at this moment
        text = {"Play": "Play stretched", "Riot Client": "Show Riot Client"}.get(says, says)
        self.action, red, on = "", True, play.isEnabled()
        if waiting:
            self.action, text, red, on = "again", "Cancel", False, True
        elif live.again:
            self.action, text, on = "again", "Play when I close it", True
        elif playing and live.key == "stretched":
            self.action, text, red, on = "toggle", "Back to normal", False, True
        elif playing and engine.match_state(gid) == "in match" and live.tone != live_text.STRETCHED:
            self.action, text, on = "toggle", "Stretch now", live.key in ("native", "paused", "by_hand")
        elif live.key == "menu":
            self.action, text, red, on = "toggle", "Stretch again" if engine.paused else "Skip next match", False, True
        elif playing:
            text, red, on = "In game", False, False
        for b in (self.main, self.calm):
            b.setText(text)
            b.setEnabled(on)
            b.setVisible((b is self.main) == red)

    def _where(self):
        """ " on Built-in screen" with two or more screens: each has its own size, so say whose this is."""
        choices = self.engine.screen_choices(self.gid)
        title = next((c.title for c in choices if c.chosen), "")
        return f" on {title}" if len(choices) > 1 and title else ""

    def _do(self, action):
        self.window_.stretch_action(action, self.gid)
        self.refresh()

    def _main_clicked(self):
        if self.action:
            self._do(self.action)
        else:
            self.window_.play_btn.click()

    # ---- opening, moving, closing -------------------------------------------

    def open(self, quietly=False):
        """quietly: with the game's start, without taking the keyboard from it."""
        if not self.isVisible():
            screens = QGuiApplication.screens()
            self.setGeometry(place(self.engine.settings.app.get("mini_place"), screens,
                                   game_screen(self.engine, self.gid, screens)))
        self.setAttribute(Qt.WA_ShowWithoutActivating, quietly)
        self.show()
        if self.isMinimized():
            self.showNormal()
        if not quietly:
            self.raise_()
            self.activateWindow()
        set_dark_title_bar(int(self.winId()), palette()["dark"])
        self.view.want_picture(allowed=self.engine.settings.app.get("auto_update", True))
        self.refresh()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def keep_place(self):
        r = self.geometry()
        self.engine.settings.app["mini_place"] = [r.x(), r.y(), r.width(), r.height()]

    def shut(self):
        """Closed with the program: it opens again with the next game."""
        self.closing = True
        self.close()

    def closeEvent(self, event):
        self.keep_place()
        if not self.closing:
            self.engine.settings.app["mini_window"] = False
        self.engine.settings.save()
        self.window_.mini_closed()
        super().closeEvent(event)
