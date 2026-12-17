"""The update window, bar and background check (truestretch/ui/update.py), offscreen and without the internet:
GitHub, the download and the restart are stand-ins. Checks that a failed check never bothers the player unless they
asked, that a new version is offered once, that the dialog shows progress, puts a failed download in words and keeps
the current version, and that a new version that never starts is rolled back instead of TrueStretch disappearing.
Nothing on the PC is changed."""
import logging
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ["APPDATA"] = tempfile.mkdtemp(prefix="ts-updui-")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication, QWidget        # noqa: E402

app = QApplication([])
logging.getLogger().addHandler(logging.NullHandler())

from truestretch import VERSION, updater                   # noqa: E402
from truestretch.ui import update as U                     # noqa: E402

fails = []


def check(c, t):
    print(("PASS " if c else "FAIL ") + t)
    c or fails.append(t)


def pump(seconds=0.2):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


def wait_for(cond, seconds=3.0):
    end = time.time() + seconds
    while time.time() < end and not cond():
        pump(0.02)
    return cond()


def release(version="99.0.0", notes=None):
    return updater.Release(version, "v" + version, notes if notes is not None else (
        "## TrueStretch 99.0.0 — Big day\n\nBetter things.\n\n### Highlights\n- One\n\n### Verify your download\n"
        "```\nSHA-256  abc\n```\n\nAlready using TrueStretch? It updates itself."),
        "https://github.com/candyqueenjr/TrueStretch/releases/tag/v" + version,
        "https://github.com/candyqueenjr/TrueStretch/releases/download/v99/TrueStretch.exe", 1000, "0" * 64)


class FakeSettings:
    def __init__(self, **app):
        self.app = dict(app)
        self.saved = 0

    def save(self):
        self.saved += 1


class FakeEngine:
    def __init__(self):
        self.notes = []

    def notify(self, level, text, **_):
        self.notes.append((level, text))


class FakeWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.engine = FakeEngine()
        self.quits = 0

    def quit(self):
        self.quits += 1


opened = []
U.QDesktopServices.openUrl = staticmethod(lambda url: opened.append(url.toString()) or True)
saved = {name: getattr(updater, name) for name in ("latest_release", "install", "restart_into", "started_since",
                                                    "roll_back", "can_install", "HANDSHAKE_S")}
try:
    # ---- the background check -------------------------------------------------------------------------------
    st = FakeSettings(auto_update=True)
    ctl = U.UpdateController(st)
    got, said = [], []
    ctl.available.connect(got.append)
    ctl.result.connect(lambda level, text: said.append((level, text)))
    check(ctl.timer.isActive() and ctl.timer.interval() == U.CHECK_EVERY_MS, "it looks again every 6 hours")

    updater.latest_release = lambda: (_ for _ in ()).throw(updater.UpdateError("offline"))
    ctl.check(manual=False)
    check(wait_for(lambda: not ctl._busy), "a check runs in the background and finishes")
    check(not said and not got, "offline during an automatic check: nothing shown to the player")
    ctl.check(manual=True)
    wait_for(lambda: said)
    check(said and said[-1][0] == "warning" and "offline" in said[-1][1],
          f"offline when the player asked: said in words ({said[-1] if said else None})")

    said.clear()
    updater.latest_release = lambda: release(VERSION)
    ctl.check(manual=True)
    wait_for(lambda: said)
    check(said == [("success", f"You're up to date (version {VERSION}).")], f"same version: up to date ({said})")

    said.clear()
    updater.latest_release = lambda: release()
    ctl.check(manual=True)
    wait_for(lambda: got)
    pump(0.05)
    check(got and got[0].version == "99.0.0" and ctl.release is got[0], "a newer version is offered")
    check(("info", "TrueStretch 99.0.0 is available.") in said, "and named when the player asked")

    calls = []
    updater.latest_release = lambda: calls.append(1) or release()
    st.app["auto_update"] = False
    ctl.check(manual=False)
    pump(0.1)
    check(not calls, "automatic checks are off: no automatic check")
    ctl._busy = True
    ctl.check(manual=True)
    pump(0.1)
    check(not calls, "a check already running: no second one")
    ctl._busy = False
    ctl.start()
    check(True, "start() with automatic checks off schedules nothing (no crash)")
    st.app["auto_update"] = True
    singles = []
    _orig_single = U.QTimer.singleShot
    U.QTimer.singleShot = staticmethod(lambda ms, fn: singles.append(ms))
    try:
        ctl.start()
    finally:
        U.QTimer.singleShot = _orig_single
    check(singles == [4000], f"start() looks 4 s after the window opens ({singles})")

    # ---- the bar ---------------------------------------------------------------------------------------------
    hits = []
    bar = U.UpdateBar(lambda: hits.append(1))
    check(bar.isHidden(), "the bar starts hidden")
    bar.show_release(release())
    check(not bar.isHidden() and "99.0.0" in bar.text.text() and VERSION in bar.sub.text(),
          f"the bar names both versions ({bar.text.text()} / {bar.sub.text()[:30]}…)")
    bar.later.click()
    check(bar.isHidden(), "Later hides it")
    bar.btn.click()
    check(hits == [1], "Update now calls the update")

    # ---- the dialog ------------------------------------------------------------------------------------------
    win = FakeWindow()
    dlg = U.UpdateDialog(release(), win)
    text = dlg.findChild(U.QTextBrowser).toPlainText()
    check("Better things" in text and "SHA-256" not in text and "Already using" not in text,
          "the dialog shows the notes without the hash block")
    check(dlg.bar.isHidden() and dlg.go.isEnabled(), "progress bar hidden until the download starts")

    updater.can_install = lambda: False
    opened.clear()
    dlg._start()
    check(opened and opened[-1].endswith("v99.0.0") and dlg.result() == U.QDialog.Accepted,
          "running from source: Update opens the release page instead")

    updater.can_install = lambda: True
    dlg = U.UpdateDialog(release(), win)

    def failing_install(rel, progress=None):
        progress and progress(500, 1000)
        raise updater.UpdateError("The download didn't match its checksum.")
    updater.install = failing_install
    dlg._start()
    check(not dlg.go.isEnabled() and not dlg.bar.isHidden(), "while downloading: buttons off, progress shown")
    check(wait_for(lambda: dlg.go.text() == "Try again"), "a failed download offers Try again")
    check("checksum" in dlg.status.text() and "keeps working" in dlg.status.text() and dlg.cancel.isEnabled(),
          f"…and says the current version keeps working ({dlg.status.text()})")
    dlg._on_progress(2_500_000, 10_000_000)
    check(dlg.bar.value() == 25 and "2.5 of 10.0 MB" in dlg.status.text(), f"progress in MB ({dlg.status.text()})")
    dlg._on_progress(1, 0)
    check(dlg.bar.value() == 25, "an unknown size leaves the bar alone")

    # success: the new version starts and says so -> the window quits
    starts = []
    updater.install = lambda rel, progress=None: "C:/fake/TrueStretch.exe"
    updater.restart_into = lambda exe, minimized=False: starts.append((exe, minimized))
    updater.started_since = lambda t0: True
    dlg = U.UpdateDialog(release(), win)
    dlg._start()
    check(wait_for(lambda: win.quits == 1, 3), "after the download the new version starts and this one quits")
    check(starts == [("C:/fake/TrueStretch.exe", False)] and dlg.bar.value() == 100, f"started once ({starts})")

    # the new version never says it started -> rolled back, keeps running, says so
    win2 = FakeWindow()
    rolled = []
    updater.started_since = lambda t0: False
    updater.roll_back = lambda exe: rolled.append(exe) or True
    updater.HANDSHAKE_S = 0.3
    dlg = U.UpdateDialog(release(), win2)
    dlg._start()
    check(wait_for(lambda: rolled, 4), "no sign of life from the new version: the old one is put back")
    pump(0.1)
    check(win2.quits == 0 and "didn't start" in dlg.status.text() and dlg.cancel.text() == "Close",
          f"TrueStretch stays open and says so ({dlg.status.text()})")
    check(win2.engine.notes and win2.engine.notes[-1][0] == "warning" and "put back" in win2.engine.notes[-1][1],
          "one warning names the rollback")

    # Windows refuses to start the new file at all
    win3 = FakeWindow()
    updater.restart_into = lambda exe, minimized=False: (_ for _ in ()).throw(OSError("blocked"))
    updater.roll_back = lambda exe: False
    failed = []
    U.restart_confirmed(win3, "C:/fake/x.exe", on_failed=lambda: failed.append(1))
    check(failed == [1] and win3.quits == 0 and "keeps working" in win3.engine.notes[-1][1]
          and "put back" not in win3.engine.notes[-1][1], "start refused: nothing to roll back, still running")

    # a dialog without a main window (e.g. opened on its own) quits the app itself
    updater.restart_into = lambda exe, minimized=False: starts.append((exe, minimized))
    quits = []
    _orig_quit = QApplication.quit
    QApplication.quit = staticmethod(lambda: quits.append(1))
    try:
        lone = U.UpdateDialog(release(), None)
        lone._on_finished("C:/fake/lone.exe", None)
        check(starts[-1] == ("C:/fake/lone.exe", False), "no main window: the new version is started directly")
        lone._quit()
        check(quits == [1], "…and the app quits")
        lone2 = U.UpdateDialog(release(), win3)
        win3.quits = 0
        lone2._quit()
        check(win3.quits == 1, "with a main window, _quit closes through the window")
    finally:
        QApplication.quit = _orig_quit

    # the release page link
    opened.clear()
    U.open_release_page()
    check(opened == [updater.RELEASES_PAGE], "Release page opens GitHub's latest release")

    # empty notes still read sensibly
    dlg = U.UpdateDialog(release(notes=""), win)
    check("Fixes and improvements" in dlg.findChild(U.QTextBrowser).toPlainText(), "no notes: a plain sentence")

    # player_notes: the title comes from the first heading only
    title, body = U.player_notes("## TrueStretch 1.2.3 — Hello\nText\n### Verify your download\nSHA\n### After\nok")
    check(title == "Hello" and "SHA" not in body and "ok" in body, f"player_notes ({title!r})")
finally:
    for name, value in saved.items():
        setattr(updater, name, value)

print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED")
sys.exit(1 if fails else 0)
