"""Update UI: background check, the 'new version' bar, and the download-and-restart dialog."""

import os
import threading

from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QDialog, QProgressBar, QTextBrowser

from .. import APP_NAME, VERSION, language, updater
from ..paths import log
from .widgets import Card, button, hbox, label, vbox

CHECK_EVERY_MS = 6 * 60 * 60 * 1000
QUIET_RETRY_MS = 60 * 1000          # a quiet update that has to wait looks again every minute


def restart_confirmed(window, exe, minimized=False, on_failed=None):
    """Start the new version and quit only once it has said it started. If it never does (antivirus or Smart App
    Control blocked it), put the previous version back and keep running - TrueStretch never just disappears."""
    import time
    t0 = time.time()
    try:
        updater.restart_into(exe, minimized=minimized)
    except OSError as exc:
        log.warning("Couldn't start the new version: %s", exc)
        _update_failed(window, exe, on_failed)
        return
    deadline = time.monotonic() + updater.HANDSHAKE_S
    timer = QTimer(window)
    timer.setInterval(500)

    def check():
        if updater.started_since(t0):
            timer.stop()
            window.quit()
        elif time.monotonic() > deadline:
            timer.stop()
            _update_failed(window, exe, on_failed)

    timer.timeout.connect(check)
    timer.start()


def _update_failed(window, exe, on_failed):
    taken = not os.path.exists(exe)             # looked at before the old one is back in its place
    rolled = updater.roll_back(exe)
    engine = getattr(window, "engine", None)
    if engine is not None:
        engine.notify("warning", ("Your antivirus or Windows took the new version of TrueStretch away, so " if taken else
                                  "The new version of TrueStretch didn't start (Windows or your antivirus may have "
                                  "blocked it), so ") + ("this version was put back and " if rolled else "")
                                 + "TrueStretch keeps working as before.")
    if on_failed:
        on_failed()


class UpdateController(QObject):
    """Checks GitHub in a background thread; never blocks or bothers the player when offline."""
    available = Signal(object)          # updater.Release
    result = Signal(str, str)           # level, text - only for checks the player started

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.release = None
        self._busy = False
        self.timer = QTimer(self)
        self.timer.timeout.connect(lambda: self.check(manual=False))
        self.timer.start(CHECK_EVERY_MS)
        self._done.connect(self._finished)

    _done = Signal(object, object, bool)  # release or None, error or None, manual

    def start(self):
        if self.settings.app.get("auto_update", True):
            QTimer.singleShot(4000, lambda: self.check(manual=False))

    def check(self, manual=True):
        if self._busy or (not manual and not self.settings.app.get("auto_update", True)):
            return
        self._busy = True

        def work():
            try:
                self._done.emit(updater.latest_release(), None, manual)
            except Exception as exc:          # UpdateError, or anything unexpected - never crash for this
                self._done.emit(None, exc, manual)

        threading.Thread(target=work, name="update-check", daemon=True).start()

    def _finished(self, release, error, manual):
        self._busy = False
        if error is not None:
            log.info("Update check: %s", error)
            if manual:
                self.result.emit("warning", f"Couldn't check for updates: {error}")
            return
        log.info("Update check: latest %s, this is %s", release.version, VERSION)
        if release.newer:
            self.release = release
            self.available.emit(release)
            if manual:
                self.result.emit("info", f"TrueStretch {release.version} is available.")
        elif manual:
            self.result.emit("success", f"You're up to date (version {VERSION}).")


class UpdateBar(Card):
    """Slim bar at the top of the window: 'version X is available' + Update now / Later."""

    def __init__(self, on_update, parent=None):
        super().__init__(padding=12, spacing=0, accent=True, parent=parent)
        self.text = label("", "H3")
        self.sub = label("", "Muted", wrap=True)   # wraps on small windows instead of being cut off
        self.btn = button("Update now", "download", "Primary", on_update)
        self.later = button("Later", None, None, self.hide)
        row = hbox(spacing=10)
        row.addLayout(vbox(self.text, self.sub, spacing=2), 1)
        row.addWidget(self.later)
        row.addWidget(self.btn)
        self.add(row)
        self.hide()

    def show_release(self, release):
        self.btn.setText("Update now")          # again: the language may have changed since
        self.later.setText("Later")
        self.text.setText(f"TrueStretch {release.version} is available")
        self.sub.setText(f"You have {VERSION}. Takes a few seconds and keeps your settings — or leave it: it "
                         "installs by itself while TrueStretch is in the tray and VALORANT is closed.")
        self.show()


class QuietUpdater(QObject):
    """Installs a new version by itself while nobody is looking. Players leave TrueStretch in the tray for weeks and
    never saw the 'new version' bar (a 5-second tray balloon was all they got), so most of them stayed on old
    versions. It only runs when it can't get in the way: the window hidden in the tray or minimized, no dialog
    open, no game running or starting, the desktop not stretched, Game Color off, no background step. Otherwise it
    waits and looks again every minute. The download is checked (SHA-256) exactly like Update now; a failure is
    logged once and left to the Update now button."""
    _finished = Signal(object, object)          # exe or None, error or None (from the worker thread)
    restarted = Signal(object)                  # exe - after the new version was started (tests)

    def __init__(self, window, engine):
        super().__init__(window)
        self.window, self.engine = window, engine
        self.release = None
        self.pending_exe = None                 # installed, waiting for a safe moment to restart into it
        self.failed = set()                     # versions that failed quietly: only the Update now button retries
        self.busy = False
        self.can_install = updater.can_install
        self.restart = updater.restart_into
        self.timer = QTimer(self)
        self.timer.setInterval(QUIET_RETRY_MS)
        self.timer.timeout.connect(self.try_now)
        self._finished.connect(self._done)

    def enabled(self):
        app = self.engine.settings.app
        return bool(app.get("auto_update", True) and app.get("quiet_update", True))

    def offer(self, release):
        """A newer version was found. Returns True when it will be installed quietly (now or at the next safe
        moment)."""
        if not self.enabled() or release.version in self.failed or not self.can_install():
            return False
        if self.engine.settings.app.get("quiet_update_tried") == release.version:
            # Already installed quietly once and we're still not on it (a mislabelled download?): never loop on
            # every start - the bar and Update now stay.
            log.warning("Quiet update to %s was already tried; leaving it to Update now", release.version)
            return False
        self.release = release
        self.timer.start()
        QTimer.singleShot(0, self.try_now)
        return True

    def why_not(self):
        """None when this is a good moment, else the reason in words (for the log and the tests)."""
        if not self.enabled():
            return "turned off in Settings"
        if self.release is None and self.pending_exe is None:
            return "no update waiting"
        if self.busy:
            return "already downloading"
        w, e = self.window, self.engine
        if w.isVisible() and not w.isMinimized():
            return "the window is open"
        if getattr(w, "mini", None) is not None:
            return "the small window is open"
        if QApplication.activeModalWidget() is not None:
            return "a dialog is open"
        if any(e.running.values()):
            return "a game is running"
        if any(e.is_launching(gid) for gid in e.games):
            return "a game is starting"
        if e.state.stretched:
            return "the desktop is stretched"
        if e.color_active():
            return "Game Color is on"
        busy = w.is_busy() if hasattr(w, "is_busy") else getattr(w, "_busy", None)
        if busy:
            return "a background step is running"         # e.g. Optimize Max applying or undoing changes
        if getattr(e, "_reporting", False):
            return "a match report is being written"
        return None

    def try_now(self):
        why = self.why_not()
        if why:
            log.debug("Quiet update waits: %s", why)
            return False
        if self.pending_exe is not None:        # downloaded earlier; a game started before the restart
            self._restart(self.pending_exe)
            return True
        self.busy = True
        release = self.release

        def work():
            try:
                self._finished.emit(updater.install(release), None)
            except Exception as exc:          # UpdateError, or anything unexpected - never crash for this
                self._finished.emit(None, exc)

        log.info("Installing TrueStretch %s quietly (window in the tray, no game running)", release.version)
        threading.Thread(target=work, name="update-quiet", daemon=True).start()
        return True

    def _done(self, exe, error):
        self.busy = False
        if error is not None:
            log.warning("Quiet update to %s failed: %s", self.release.version if self.release else "?", error)
            if self.release:
                self.failed.add(self.release.version)
            self.release = None
            self.timer.stop()
            return
        # One quiet install per version, ever - noted only once it really installed (a download that failed
        # because the PC was offline used to block that version from quiet updates for good).
        if self.release is not None:
            self.engine.settings.app["quiet_update_tried"] = self.release.version
            self.engine.settings.save()
        self.pending_exe, self.release = exe, None
        if self.why_not():                      # something started while it downloaded: restart later
            self.timer.start()
            return
        self._restart(exe)

    def _restart(self, exe):
        self.timer.stop()
        self.pending_exe = None
        minimized = not self.window.isVisible() or self.window.isMinimized()
        if self.restart is not updater.restart_into:          # tests swap in a fake starter
            self.restart(exe, minimized=minimized)
            self.restarted.emit(exe)
            QTimer.singleShot(300, self.window.quit)
            return
        self.restarted.emit(exe)
        restart_confirmed(self.window, exe, minimized=minimized)


def own_language(notes):
    """Release notes carry a short part for each language the app speaks ("### En español"). A player gets the part in their
    language when there is one; in English that part is left out."""
    parts, name = {}, ""
    for line in (notes or "").replace("\r\n", "\n").split("\n"):
        if line.startswith("#"):
            name = {"en español": "es"}.get(line.strip("# ").lower(), "")
            if name:
                continue
        parts.setdefault(name, []).append(line)
    own = "\n".join(parts.get(language.code(), [])).strip()
    return own or "\n".join(parts.get("", []))


def player_notes(notes):
    """Release notes as a player needs them: (short title, body). The heading is shown by the dialog itself, and the
    'Verify your download' block (a hash to compare by hand - TrueStretch does that) and the line after it go."""
    title, body, skip = "", [], False
    for line in (notes or "").replace("\r\n", "\n").split("\n"):
        text = line.strip()
        if text.startswith("## ") and not title and not any(b.strip() for b in body):
            title = text[3:].partition("—")[2].strip()
            continue
        if text.startswith("#"):
            skip = text.lstrip("#").strip().lower() == "verify your download"
        if skip or text.startswith("Already using TrueStretch?"):
            continue
        body.append(line)
    return title, "\n".join(body).strip()


class UpdateDialog(QDialog):
    """What's new + download progress. On success the app restarts into the new version."""
    _progress = Signal(int, int)
    _finished = Signal(object, object)

    def __init__(self, release, parent=None):
        super().__init__(parent)
        self.release = release
        self.setWindowTitle(f"Update {APP_NAME}")
        self.setMinimumSize(520, 420)
        notes = QTextBrowser()
        notes.setOpenExternalLinks(True)
        title, body = player_notes(own_language(release.notes))
        notes.document().setIndentWidth(18)
        notes.setMarkdown(body or "Fixes and improvements.")
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.setTextVisible(False)
        self.bar.hide()
        self.status = label("The new version is checked (SHA-256) before it replaces this one.", "Muted", wrap=True)
        self.go = button("Update and restart", "download", "Primary", self._start)
        self.cancel = button("Not now", None, None, self.reject)
        page = button("Release page", "external", "Link",
                      lambda: QDesktopServices.openUrl(QUrl(release.url)))
        head = vbox(label(f"{APP_NAME} {release.version}", "H2"), spacing=3)
        if title:
            head.addWidget(label(title, "Muted", wrap=True))
        layout = vbox(head, notes, self.bar, self.status,
                      hbox(page, None, self.cancel, self.go), spacing=12, margins=(22, 20, 22, 18))
        self.setLayout(layout)
        self._progress.connect(self._on_progress)
        self._finished.connect(self._on_finished)

    def _start(self):
        if not updater.can_install():             # a developer's checkout: just show the release
            QDesktopServices.openUrl(QUrl(self.release.url))
            self.accept()
            return
        self.go.setEnabled(False)
        self.cancel.setEnabled(False)
        self.bar.show()
        self.status.setText("Downloading…")

        def work():
            try:
                exe = updater.install(self.release, lambda d, t: self._progress.emit(d, t))
                self._finished.emit(exe, None)
            except Exception as exc:
                self._finished.emit(None, exc)

        threading.Thread(target=work, name="update-install", daemon=True).start()

    def _on_progress(self, done, total):
        if total:
            self.bar.setValue(int(done * 100 / total))
            self.status.setText(f"Downloading… {done / 1e6:.1f} of {total / 1e6:.1f} MB")

    def _on_finished(self, exe, error):
        if error is not None:
            log.warning("Update failed: %s", error)
            self.status.setText(f"{error} Your current version keeps working.")
            self.go.setEnabled(True)
            self.cancel.setEnabled(True)
            self.go.setText("Try again")
            return
        self.bar.setValue(100)
        self.status.setText("Installed. Starting the new version…")
        win = self.parent()
        if win is not None and hasattr(win, "quit"):
            restart_confirmed(win, exe, on_failed=lambda: (
                self.status.setText("The new version didn't start, so this version keeps working."),
                self.cancel.setEnabled(True), self.cancel.setText("Close")))
        else:
            updater.restart_into(exe)
            QTimer.singleShot(300, self._quit)

    def _quit(self):
        self.accept()
        win = self.parent()
        if win is not None and hasattr(win, "quit"):
            win.quit()
        else:
            QApplication.instance().quit()


def open_release_page():
    QDesktopServices.openUrl(QUrl(updater.RELEASES_PAGE))


__all__ = ["UpdateController", "UpdateBar", "UpdateDialog", "QuietUpdater", "open_release_page", "Qt"]
