"""Short descriptions (3.7.6, owner's rule "one sentence first, details behind a tooltip or More"): split_brief,
BriefLabel (More / Less, tooltip, text() keeps the whole description) and the rows that use it. Offscreen Qt, no
Engine, nothing read from or changed on the PC; safe everywhere, also on a build server."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel            # noqa: E402

app = QApplication([])

from truestretch.ui import theme                              # noqa: E402
from truestretch.ui.widgets import (BRIEF_LIMIT, BriefLabel, CheckRow, SettingsGroup,   # noqa: E402
                                    split_brief)

fails = []


def check(c, t):
    print(("PASS " if c else "FAIL ") + t)
    c or fails.append(t)


LONG = ("Safest: OMEN Gaming Hub › OMEN AI › turn optimization off for VALORANT. OMEN AI keeps its own copy of "
        "VALORANT's settings and puts it back over the real file; TrueStretch updates OMEN's copy too.")

# ---- split_brief ---------------------------------------------------------------------------------------------
check(split_brief("Short and sweet.") == ("Short and sweet.", ""), "a short text is shown whole")
check(split_brief("") == ("", "") and split_brief(None) == ("", ""), "empty text stays empty")
first, rest = split_brief(LONG)
check(first == "Safest: OMEN Gaming Hub › OMEN AI › turn optimization off for VALORANT.", "first sentence kept")
check(rest.startswith("OMEN AI keeps") and rest.endswith("copy too."), "the rest is folded")
one = "x" * (BRIEF_LIMIT + 40)
check(split_brief(one) == (one, ""), "one long sentence without an end is not cut")
eg = ("Pick a size, e.g. Classic 4:3, and it is used in every match from now on without asking you again. "
      "Change it any time on this page and the next match uses the new one.")
check(split_brief(eg)[0].endswith("asking you again."), "e.g. does not end the sentence")
dec = ("A 1.33× wider picture makes heads easier to hit in every duel you take this season on every map. "
       "Wider sizes make them wider still.")
check(split_brief(dec)[0].startswith("A 1.33× wider") and split_brief(dec)[0].endswith("map."),
      "a decimal number does not end the sentence")
tail = "This is a fairly long first sentence that goes on and on for quite a while to pass the limit here. Ok then."
check(split_brief(tail)[1] == "", "a tiny remainder is not worth a More link")
path = ("To match, set Sensitivity: Aim to 0.35 there (VALORANT → Settings → General → Mouse). A full turn then takes "
        "46.7 cm of mouse movement, not 32.7 cm.")
check(split_brief(path)[0].endswith("Mouse)."), "Aim finding: the fix stays, the distance folds")

# ---- BriefLabel ---------------------------------------------------------------------------------------------
for name in ("dark", "light"):
    theme.set_theme(name)
    lbl = BriefLabel(LONG)
    shown = QLabel.text(lbl)
    check(lbl.text() == LONG, f"{name}: text() returns the whole description")
    check(lbl.is_brief() and "More</a>" in shown and "OMEN AI keeps" not in shown, f"{name}: folded with More")
    check("OMEN AI keeps" in lbl.toolTip(), f"{name}: the rest is in the tooltip")
    check(lbl.accessibleDescription() == LONG, f"{name}: screen readers get the whole text")
    lbl.linkActivated.emit("more")
    shown = QLabel.text(lbl)
    check(not lbl.is_brief() and "OMEN AI keeps" in shown and "Less</a>" in shown, f"{name}: More unfolds it")
    check(lbl.toolTip() == "", f"{name}: no tooltip repeating an open text")
    lbl.linkActivated.emit("more")
    check(lbl.is_brief(), f"{name}: Less folds it again")
    lbl.setText("Plain & short <b>text</b>.")
    check(not lbl.is_brief() and "&lt;b&gt;" in QLabel.text(lbl) and lbl.toolTip() == "",
          f"{name}: a short text is escaped, no link, no tooltip")
    lbl.setText(LONG)
    check(lbl.is_brief(), f"{name}: setText folds a long text again")

# ---- rows that use it -----------------------------------------------------------------------------------------
group = SettingsGroup("Options")
row = group.add_row("Stretch automatically", LONG)
briefs = row.findChildren(BriefLabel)
check(len(briefs) == 1 and briefs[0].is_brief(), "SettingsGroup rows fold long descriptions")
row = group.add_row("Short", "One line.")
check(row.findChildren(BriefLabel)[0].text() == "One line.", "short row descriptions stay as they are")
cr = CheckRow()
cr.set("3D sound isn't the same everywhere", False, path)
check(isinstance(cr.detail, BriefLabel) and cr.detail.is_brief() and cr.detail.text() == path,
      "check rows (Aim findings, game checks) fold long details")

# ---- the rewritten texts --------------------------------------------------------------------------------------
from truestretch.ui.game_page import GamePage                  # noqa: E402
auto = GamePage._auto_text()
check(len(auto) <= BRIEF_LIMIT and "agent select" in auto, "Stretch automatically: one short line")

print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED")
sys.exit(1 if fails else 0)
