"""Aim settings per account (truestretch/aim.py): reading RiotUserSettings.ini (invented example files in a temporary
folder - nothing from the PC), the crosshair document, turn distance and conversions, and what is reported when
accounts differ. Read-only code; safe everywhere, also on a build server."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from truestretch import aim                                  # noqa: E402

fails = []


def check(c, t):
    print(("PASS " if c else "FAIL ") + t)
    c or fails.append(t)


def close(a, b, tol=0.01):
    return a is not None and abs(a - b) <= tol


def profile(name, color=(0, 255, 255), dot=True, inner=True, outline=True, custom=None, hide=False):
    primary = {"color": dict(zip("rgba", (*color, 255))), "colorCustom": dict(zip("rgba", (*(custom or color), 255))),
               "bUseCustomColor": custom is not None, "bHasOutline": outline, "outlineThickness": 1,
               "outlineOpacity": 0.5, "centerDotSize": 2, "centerDotOpacity": 1, "bDisplayCenterDot": dot,
               "bHideCrosshair": hide,
               "innerLines": {"lineThickness": 2, "lineLength": 6, "lineLengthVertical": 4, "lineOffset": 3,
                              "opacity": 0.8, "bShowLines": inner},
               "outerLines": {"lineThickness": 2, "lineLength": 2, "lineLengthVertical": 2, "lineOffset": 10,
                              "opacity": 0.35, "bShowLines": False}}
    return {"primary": primary, "profileName": name}


def ini(folder, name, sens=None, ads=None, zoomed=None, hrtf=None, profiles=None, current=0, raw_crosshair=None):
    lines = ["[Settings]", "EAresIntSettingName::MaterialQuality=0"]
    if sens is not None:
        lines.append(f"EAresFloatSettingName::MouseSensitivity={sens}")
    if ads is not None:
        lines.append(f"EAresFloatSettingName::MouseSensitivityADS={ads}")
    if zoomed is not None:
        lines.append(f"EAresFloatSettingName::MouseSensitivityZoomed={zoomed}")
    if hrtf is not None:
        lines.append(f"EAresBoolSettingName::EnableHRTF={hrtf}")
    if profiles is not None:                       # the game writes the document as an escaped, quoted string
        doc = json.dumps({"currentProfile": current, "profiles": profiles}, separators=(",", ":"))
        lines.append("EAresStringSettingName::SavedCrosshairProfileData=" + json.dumps(doc))
    if raw_crosshair is not None:
        lines.append("EAresStringSettingName::SavedCrosshairProfileData=" + raw_crosshair)
    path = Path(folder) / name / "Windows" / "RiotUserSettings.ini"
    path.parent.mkdir(parents=True)
    path.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")
    return path


tmp = tempfile.mkdtemp(prefix="ts-aim-")

# ---- reading one account ------------------------------------------------------------------------------------------
p1 = ini(tmp, "one", sens="0.300000012", ads="1.00122035", zoomed="1.00122035", hrtf="True",
         profiles=[profile("First"), profile("Second \"quoted\"", color=(255, 0, 0), dot=False)], current=1)
a = aim.read(p1, key="one", name="Main", last_signed_in=True)
check(a.found and close(a.sens, 0.3, 1e-6) and close(a.ads, 1.0012, 1e-3) and close(a.zoomed, 1.0012, 1e-3),
      "sensitivity and both scoped multipliers are read")
check(a.hrtf is True and a.key == "one" and a.name == "Main" and a.last_signed_in, "3D sound and the labels are kept")
check(a.profiles == 2 and a.crosshair is not None and a.crosshair.name == 'Second "quoted"',
      "the crosshair in use is the one `currentProfile` points to, with its name (quotes survive)")
check(a.crosshair.color == (255, 0, 0) and a.crosshair.dot is False and a.crosshair.inner.show
      and a.crosshair.inner.length == 6 and a.crosshair.inner.length_vertical == 4 and a.crosshair.inner.offset == 3,
      "colour, centre dot and the inner lines come from that profile")
check(a.crosshair.outer.show is False and a.crosshair._lines(a.crosshair.outer) is None,
      "outer lines that are switched off don't count")
check(close(a.crosshair.extent(), 3 + 6 + 1), "the preview knows how far the crosshair reaches (offset + length + outline)")

custom = aim.read(ini(tmp, "custom", sens="0.5", profiles=[profile("C", color=(1, 2, 3), custom=(9, 8, 7))]))
check(custom.crosshair.color == (9, 8, 7), "a custom colour wins over the preset colour")
hidden = aim.read(ini(tmp, "hidden", sens="0.5", profiles=[profile("H", hide=True)]))
check(hidden.crosshair.hidden, "a hidden crosshair is reported as hidden")
out_of_range = aim.read(ini(tmp, "range", sens="0.5", profiles=[profile("Only")], current=7))
check(out_of_range.crosshair.name == "Only", "a profile number past the end falls back to the first profile")

bare = aim.read(ini(tmp, "bare"))
check(bare.found and bare.sens is None and bare.ads is None and bare.hrtf is None and bare.crosshair is None
      and bare.profiles == 0, "nothing changed in game: every value is None (game default), never a guessed number")
missing = aim.read(Path(tmp) / "nobody" / "Windows" / "RiotUserSettings.ini", name="Ghost")
check(not missing.found and missing.sens is None and missing.name == "Ghost", "no file: not found, no values, no error")
for label_, raw in (("cut-off document", '"{\\"currentProfile\\":0,\\"profiles\\":[{\\"primary\\":'),
                    ("not a document", "hello"), ("empty list", json.dumps(json.dumps({"profiles": []}))),
                    ("wrong shape", json.dumps(json.dumps([1, 2, 3])))):
    broken = aim.read(ini(tmp, "broken-" + label_.replace(" ", "-"), sens="0.4", raw_crosshair=raw))
    check(broken.crosshair is None and broken.profiles == 0 and close(broken.sens, 0.4),
          f"{label_}: no crosshair, the sensitivity is still read")
garbled = aim.read(ini(tmp, "garbled", sens="fast", ads="-1", zoomed="nan", hrtf="maybe"))
check(garbled.sens is None and garbled.ads is None and garbled.zoomed is None and garbled.hrtf is None,
      "garbled, negative and not-a-number values are treated as unknown")

# ---- numbers ---------------------------------------------------------------------------------------------------------
check(aim.fmt(0.300000012) == "0.3" and aim.fmt(1.00122, 2) == "1" and aim.fmt(0.910000026) == "0.91",
      "numbers are shown the way the game shows them")
check(aim.fmt(280, 0) == "280" and aim.fmt(1000, 0) == "1000" and aim.fmt(0, 2) == "0" and aim.fmt(10.0, 1) == "10",
      "whole numbers keep their zeros (280 is not 28)")
check(close(aim.turn_cm(0.3, 800), 360 / (0.07 * 0.3) / 800 * 2.54, 1e-9) and close(aim.turn_cm(0.3, 800), 54.43),
      "0.3 at 800 DPI is 54.4 cm for a full turn")
check(close(aim.turn_cm(1, 800), 16.33) and close(aim.turn_cm(0.5, 1600), 16.33),
      "half the sensitivity at double the DPI is the same turn")
check(aim.turn_cm(None, 800) is None and aim.turn_cm(0.3, 0) is None and aim.turn_cm(0, 800) is None,
      "no turn distance without a sensitivity or DPI")
check(close(aim.edpi(0.35, 800), 280) and aim.edpi(None, 800) is None, "eDPI = sensitivity × DPI")
check(close(aim.convert(0.35, "valorant", "cs2"), 0.35 * 0.07 / 0.022, 1e-9)
      and close(aim.convert(0.35, "valorant", "cs2"), 1.114, 1e-3), "VALORANT 0.35 = Counter-Strike 2 1.114")
check(close(aim.convert(1.0, "cs2", "valorant"), 0.314, 1e-3), "Counter-Strike 2 1.0 = VALORANT 0.314")
check(close(aim.convert(2.0, "cs2", "apex"), 2.0, 1e-9), "Counter-Strike 2 and Apex Legends use the same scale")
check(close(aim.convert(0.35, "valorant", "overwatch"), 3.712, 1e-3), "VALORANT 0.35 = Overwatch 2 3.712")
for key, _name, _yaw in aim.GAMES:
    there = aim.convert(0.42, "valorant", key)
    check(close(aim.convert(there, key, "valorant"), 0.42, 1e-9)
          and close(aim.turn_cm(there, 800, key), aim.turn_cm(0.42, 800), 1e-9),
          f"{key}: there and back gives the same number, and the same turn distance")
check(aim.convert(None, "valorant", "cs2") is None and aim.convert(0, "valorant", "cs2") is None
      and aim.convert(-1, "valorant", "cs2") is None, "nothing to convert without a positive sensitivity")
check(aim.clamp_dpi(50) == 100 and aim.clamp_dpi(99999) == 32000 and aim.clamp_dpi("x") == 800
      and aim.clamp_dpi(1600) == 1600, "DPI stays in a sane range")
check(aim.same(0.35, 0.349999994) and aim.same(1.00122, 1.00014) and not aim.same(0.35, 0.36)
      and aim.same(None, None) and not aim.same(None, 0.3), "rounding noise is not a difference; 0.35 vs 0.36 is")

# ---- comparing accounts ----------------------------------------------------------------------------------------------
cross = aim.read(p1).crosshair
A = lambda name, sens, **kw: aim.Aim(key=name, name=name, sens=sens, ads=kw.pop("ads", 1.0),         # noqa: E731
                                     zoomed=kw.pop("zoomed", 1.0), hrtf=kw.pop("hrtf", True),
                                     crosshair=kw.pop("crosshair", cross), **kw)
check(aim.findings([], 800) == [] and aim.findings([A("Solo", 0.3)], 800) == [], "nothing to compare with one account")
check(aim.findings([A("One", 0.3), aim.Aim(key="x", name="Fresh")], 800) == [],
      "an account that never changed its sensitivity isn't compared")

same = aim.findings([A("Main", 0.35, last_signed_in=True), A("Alt", 0.349999994), A("Third", 0.35)], 800)
check(len(same) == 1 and same[0].level == "ok" and "All 3 accounts aim the same" in same[0].title
      and "0.35" in same[0].text and "46.7 cm" in same[0].text, "all the same: one green line with the numbers")

diff = aim.findings([A("Alt", 0.5), A("Main", 0.35, last_signed_in=True), A("Third", 0.35)], 800)
check(len(diff) == 1 and diff[0].level == "warning" and diff[0].title == "Alt turns 1.43× faster than Main",
      "the account that signed in last is the reference, wherever it is in the list")
check("32.7 cm" in diff[0].text and "46.7 cm" in diff[0].text and "set Sensitivity: Aim to 0.35 there" in diff[0].text
      and "Settings → General → Mouse" in diff[0].text, "the warning says what to type and where")
check("Alt" not in diff[0].text and "Main" not in diff[0].text, "...and the account is named once, in the title (3.7.5)")
slow = aim.findings([A("Main", 0.5, last_signed_in=True), A("Alt", 0.25)], 800)
check(slow[0].title == "Alt turns 2× slower than Main", "a slower account is described as slower")
no_last = aim.findings([A("First", 0.3), A("Second", 0.6)], 800)
check(no_last[0].title == "Second turns 2× faster than First", "nobody signed in last: the first account is the reference")

scoped = aim.findings([A("Main", 0.35, last_signed_in=True), A("Alt", 0.35, zoomed=0.8)], 800)
check(len(scoped) == 1 and scoped[0].level == "warning" and "scoped differently" in scoped[0].title
      and "×0.8" in scoped[0].text and "×1" in scoped[0].text, "a different scoped multiplier is reported")
both = aim.findings([A("Main", 0.35, last_signed_in=True), A("Alt", 0.5, zoomed=0.8)], 800)
check(sum("scoped" in f.title for f in both) == 0 and len(both) == 1,
      "with a different base sensitivity the scoped multiplier isn't a second warning")

sound = aim.findings([A("Main", 0.35, last_signed_in=True), A("Alt", 0.35, hrtf=False), A("C", 0.35, hrtf=None)], 800)
check(len(sound) == 1 and sound[0].level == "warning" and sound[0].text.startswith("Alt plays without it,"),
      "3D sound on for one and off for another is a warning; an unknown one is left out")

other = aim.read(ini(tmp, "other", sens="0.35", profiles=[profile("Dot", inner=False)])).crosshair
looks = aim.findings([A("Main", 0.35, last_signed_in=True), A("Alt", 0.35, crosshair=other)], 800)
check([f.level for f in looks] == ["ok", "info"] and "different crosshairs" in looks[1].title,
      "different crosshairs are a note, not a warning - the aim is still the same")
renamed = aim.Crosshair(**{**cross.__dict__, "name": "Another name"})
check(len(aim.findings([A("Main", 0.35, last_signed_in=True), A("Alt", 0.35, crosshair=renamed)], 800)) == 1,
      "the same crosshair under another name is not a difference")
check(aim.reference([aim.Aim(key="x", name="Fresh", last_signed_in=True), A("Old", 0.3)]).name == "Old",
      "an account without a sensitivity is never the reference")

print()
print("ALL PASSED" if not fails else f"FAILED ({len(fails)}): " + "; ".join(fails))
sys.exit(1 if fails else 0)
