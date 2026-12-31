"""The app in another language: every text has a translation, values and names survive, and the real window switches live. No network, no
VALORANT."""
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="ts-language-")
os.environ["TRUESTRETCH_SCENE"] = str(ROOT / "docs/assets/app/scene-1.jpg")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "tools")]
import example_game                                                      # noqa: E402
GAME = example_game.make()
from PySide6.QtWidgets import QApplication, QComboBox, QLabel, QMessageBox, QPushButton   # noqa: E402
app = QApplication([])
example_game.use(GAME)
import texts                                                             # noqa: E402
from truestretch import language                                         # noqa: E402
from truestretch.engine import Engine                                    # noqa: E402
from truestretch.games import GAMES                                      # noqa: E402
from truestretch.language import Done, tr                                # noqa: E402
from truestretch.settings import Settings                                # noqa: E402
from truestretch.ui import theme, translate                              # noqa: E402
from truestretch.ui.main_window import MainWindow                        # noqa: E402
from truestretch.ui.update import own_language, player_notes             # noqa: E402
from truestretch.ui.widgets import BriefLabel, Segmented, label          # noqa: E402
fails = []


def check(ok, what):
    print(("PASS " if ok else "FAIL ") + what)
    if not ok:
        fails.append(what)


def pump(seconds=0.2):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


# ---- the file: nothing missing, nothing broken ----
left = texts.missing("es")
check(not left, "every text in the source has Spanish" + "".join(f"\n        {w}: {t[:90]}" for t, w in list(left.items())[:12]))
book = texts.catalogue("es")
check(len(book) > 2000, f"the Spanish file is there ({len(book)} texts)")
numbers = [e for e, s in book.items() if len(re.findall(r"\{\d*\}", e)) != len(re.findall(r"\{\d*\}", s))]
check(not numbers, f"every value comes back in the translation {numbers[:3]}")
order = [e for e, s in book.items() if (n := re.findall(r"\{(\d+)\}", s)) and sorted(map(int, n)) != list(range(len(n)))]
check(not order, f"numbered values are complete {order[:3]}")
check(not [e for e, s in book.items() if not s.strip() or s != s.strip()], "no empty line and no stray space")
stops = re.compile(r"\b(the|your|you|with|and|from|this|that|when)\b")
english = [s for e, s in book.items() if stops.search(re.sub(r"“[^”]*”|\([^)]*\)", "", s)) and "Prefer English?" not in s]
check(not english, f"no English left in the Spanish {english[:3]}")
known = set(texts.all_texts())
marks = [k for k in book if re.search(r" \[\w+\]$", k)]
check({"Light [theme]", "Delete [key]"} <= set(marks), "one English word can have two translations")

# ---- English: nothing changes ----
plain = QLabel.setText
check(language.code() == "en" and tr("Play stretched") == "Play stretched", "English stays exactly as written")
check(translate.use("en") == "en" and QLabel.setText is plain, "for a player in English no Qt call is wrapped")
real = language.windows_language
language.windows_language = lambda: "es"
check(language.resolve("auto") == "es" and language.resolve("en") == "en", "automatic follows Windows, a choice wins")
language.windows_language = lambda: "en"
check(language.resolve("auto") == "en" and language.resolve("xx") == "en", "a language we don't have means English")
language.windows_language = real
check(real() in language.LANGUAGES, "Windows' language is read")
place = language.resource_path
language.resource_path = lambda _p: Path(tempfile.gettempdir()) / "ts-no-such-folder"
check(language.use("es") == "en" and tr("Cancel") == "Cancel", "a missing language file leaves the app in English")
language.resource_path = place

# ---- the lookup ----
check(translate.use("es") == "es", "Spanish opens")
for text, want in {
        "Play stretched": "Jugar estirado",
        "PLAY STRETCHED": "JUGAR ESTIRADO",
        "Turning monitor drivers off…": "Desactivando los controladores de monitor…",
        "Close VALORANT first.": "Cierra VALORANT primero.",
        "3 accounts": "3 cuentas", "1 account": "1 cuenta",
        "VALORANT starts": "VALORANT starts",
        "12 Nov 2026, 18:30": "12 nov 2026, 18:30", "December 2026": "diciembre de 2026",
        "1.33× wider · Classic 4:3": "1.33× más ancho · Clásico 4:3",
        "Found in C:\\The Games\\VALORANT.": "Encontrado en C:\\The Games\\VALORANT.",
        "Starting VALORANT… The Riot Client opens first. TrueStretch waits for the game.":
            "Iniciando VALORANT… Primero se abre Riot Client. TrueStretch espera al juego.",
        "<p>Close VALORANT first.</p>": "<p>Cierra VALORANT primero.</p>",
        "144 Hz": "144 Hz", "": "", "  Cancel ": "  Cancelar ",
        "Something nobody ever wrote for you.": "Something nobody ever wrote for you."}.items():
    check(tr(text) == want, f"{text[:50]!r} -> {tr(text)[:60]!r}")
check(tr("Light") == "Ligero" and tr("Light", "theme") == "Claro", "Light: the stretch and the theme are different words")
check(tr(Done("Settings")) == "Settings", "a name the player gave stays as it is")
check(tr(None) is None and tr(5) == 5, "anything that isn't a text passes through")
check(tr(tr("Cancel")) == "Cancelar", "asked twice, it stays")
t0 = time.perf_counter()
for i in range(400):
    tr(f"Switching back automatically in {i} s…")
check(time.perf_counter() - t0 < 2, f"400 new texts take {time.perf_counter() - t0:.2f} s")

# ---- widgets ----
lbl, btn, box = label("Cancel"), QPushButton(), QComboBox()
btn.setText("Next")
btn.setToolTip("Close VALORANT first.")
box.addItem("High", "high")
check((lbl.text(), btn.text(), btn.toolTip()) == ("Cancelar", "Siguiente", "Cierra VALORANT primero."), "labels, buttons and tooltips")
check(box.itemText(0) == "Alto" and box.currentData() == "high", "a list shows Spanish and keeps its own value")
brief = BriefLabel("Lets Windows put USB ports to sleep. That can make a mouse or keyboard hitch for a moment when it wakes.", limit=60)
check(brief.is_brief() and "Permite que Windows" in brief.text() and "Más" in QLabel.text(brief), "a long text folds in Spanish too")
seg = Segmented([("a", "Off"), ("b", "On")])
seg.set_text("a", "Off")
check(seg.buttons["a"].text() == "Desactivado", "segments")
box2 = QMessageBox()
yes = box2.addButton("Continue", QMessageBox.AcceptRole)
check(yes.text() == "Continuar", "a question's own buttons")
check(app.translate("QPlatformTheme", "&Yes") == "&Sí", "Qt's own Yes")

# ---- release notes ----
notes = "## TrueStretch 9.9.9 — Big\n\nEnglish part.\n\n### En español\nParte en español.\n\n### Fixes\n- x\n"
check(player_notes(own_language(notes))[1] == "Parte en español.", "an update explains itself in Spanish")
check("English" in own_language("## A\nEnglish only"), "notes without a Spanish part are shown as they are")
language.use("en")
title, body = player_notes(own_language(notes))
check("español" not in body and "English part." in body and "### Fixes" in body and title == "Big", "in English the Spanish part is left out")

# ---- the real window switches while it is open ----
settings = Settings({g.id: g.default_settings() for g in GAMES})
settings.app.update(onboarded=True, auto_update=False)
theme.load_fonts()
theme.set_theme("dark")
app.setStyleSheet(theme.stylesheet())
engine = Engine(settings)
engine.timer.stop()
win = MainWindow(engine)
win.show()
pump()
said = []
engine.message.connect(lambda _level, text: said.append(text))
win._say_language()
check(not said, "in English nothing is said about the language")
first = engine.targets("valorant")[0]
engine.gs("valorant").setdefault("nicknames", {})[first.key] = "Light"           # an account called like one of our words
win.navigate("general")
kept = win.pages["optimize"]
win._busy = "Turning monitor drivers off"
win.pages["general"].language_seg.buttons["es"].click()
pump(0.5)
check(win.pages["optimize"] is kept, "while something is being changed, no page is taken away from under it")
win._busy = None
win._refresh_top()
pump(0.8)
check(win.pages["optimize"] is not kept, "afterwards the pages are built again")
check(settings.app["language"] == "es" and language.code() == "es", "Settings › Language switches and is kept")
check(win.nav_buttons["settings"].text() == "Ajustes" and win.nav_buttons["performance"].text() == "Rendimiento", "the navigation follows at once")
check(win.pages["general"].language_seg.value() == "es" and win.isVisible(), "the page is there again, with the choice marked")
win.navigate("game:valorant")
pump()
page = win.pages["game:valorant"]
check(win.play_btn.text() in ("Jugar estirado", "Jugar") and win.play_says in ("Play stretched", "Play"), "PLAY is Spanish, the program still knows it by its name")
check(page.tabs.tabText(0) == "Estirado", "the tabs follow")
check(page.auto_hint is not None, "the hint under automatic stretching is still found")
page.show_tab("accounts")
pump()
names = [r.title.text() for r in page.aim.rows]
check(names[0] == "Light" and names[1].startswith("Cuenta "), f"an account keeps the player's name, the others are numbered ({names})")
row = page.aim.rows[1]
row.edit_name()
row.name_edit.editingFinished.emit()
pump()
check(row.aim.key not in engine.gs("valorant")["nicknames"], "a translated standard name isn't saved as the player's own")
engine.save_setup("valorant", "Fun")
page.show_tab("resolution")
pump()
check(page.setups.tiles[0].choice.name == "Fun" and "Divertida" not in page.setups.tiles[0].accessibleName(), "a setup keeps the player's name")
engine.delete_setup("valorant", "Fun")
check(all(c.title.isascii() or "×" in c.title for c in engine.checks("valorant")), "the engine itself stays English (log, support file)")
win._say_language()
win._say_language()
check(len(said) == 1 and "English" in said[0], "Windows in Spanish: said once, with the way back")
from truestretch.ui.mini_window import MiniWindow                         # noqa: E402
mini = MiniWindow(engine, win, "valorant")
mini._fill()
check(mini.main.text() == "Jugar estirado", "the small window follows")
from truestretch.ui.welcome import WelcomeDialog                          # noqa: E402
scans = []
from truestretch.ui.optimize_page import OptimizePage                    # noqa: E402
OptimizePage.scan = lambda self: scans.append(self)
tour = WelcomeDialog(engine, win)
check(tour.language_seg.value() == "es", "the tour shows the language")
tour.language_seg.buttons["en"].click()
pump(0.5)
check(tour.result() == WelcomeDialog.AGAIN and language.code() == "en", "the tour opens again in the language just chosen")
check(win.nav_buttons["settings"].text() == "Settings", "and the window is English again")
check(not scans and win.stack.isVisible(), "building the pages again doesn't start a scan of the PC")
check(json.loads((ROOT / "assets/lang/es.json").read_text(encoding="utf-8")) == book, "nothing wrote into the language file")
for _ in range(600):                                                     # a scan that is reading the driver finishes first
    if not win.is_busy():
        break
    pump(0.05)
win._quitting = True
win.close()

print("\n" + ("ALL PASSED" if not fails else f"{len(fails)} FAILED: " + "; ".join(fails)))
sys.exit(1 if fails else 0)
