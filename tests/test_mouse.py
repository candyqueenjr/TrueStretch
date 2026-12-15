"""Mouse check (truestretch/mouse.py, ui/mouse_dialog.py, the Aim tab button): polling rate from report times
(invented timings - no mouse needed), snapping to the rates mice offer, the Raw Input Buffer advice per account
(invented settings files in a temporary folder) and the dialog drawn offscreen. Nothing is read from the PC and no
mouse input is registered; safe everywhere, also on a build server."""
import os
import random
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from truestretch import aim, mouse                           # noqa: E402

fails = []
sys.stdout.reconfigure(errors="replace")


def check(c, t):
    print(("PASS " if c else "FAIL ") + t)
    c or fails.append(t)


def steady(hz, seconds=2.0, start=0.0, jitter=0.0, rng=random.Random(7)):
    return [(start + i / hz + (rng.uniform(-jitter, jitter) / hz if jitter else 0)) for i in range(int(seconds * hz))]


def sampler_at(hz, **kw):
    s = mouse.Sampler()
    for t in steady(hz, **kw):
        s.add(t, 1, 2, -1)
    return s


# ---- the number ------------------------------------------------------------------------------------------------
for hz in mouse.RATES:
    r = sampler_at(hz).result()
    check(r.ready and r.nominal == hz and r.shown == hz, f"{hz} Hz of steady movement reads {hz} Hz ({r})")
r = sampler_at(1000, jitter=0.4).result()
check(r.nominal == 1000, f"uneven report times still read 1000 Hz ({r.hz})")
check(mouse.snap(1120) == 1000 and mouse.snap(950) == 1000 and mouse.snap(700) == 0 and mouse.snap(7100) == 8000,
      "within 15 % snaps to the standard rate, in between shows the measured number")
r = sampler_at(700).result()
check(r.nominal == 0 and r.shown == 700, "a rate between two standard ones is shown as measured")

s = mouse.Sampler()
for t in steady(1000, seconds=0.5):
    s.add(t, 1, 1, 0)
check(s.result().hz == 1000 and not s.result().ready, "half a second is shown live but isn't a result yet")

s = mouse.Sampler()
for t in steady(1000, seconds=1.2):
    s.add(t, 1, 1, 0)
for t in steady(1000, seconds=1.2, start=3.0):                    # a pause in the middle
    s.add(t, 1, 1, 0)
for t in steady(200, seconds=0.5, start=1.2):                     # slowing down before the pause
    s.add(t, 1, 1, 0)
check(s.result().nominal == 1000, "pauses and slow moments don't pull the rate down")

s = mouse.Sampler()
for t in steady(1000):
    s.add(t, 1, 0, 0)                                             # button / wheel reports: no movement
check(not s.result().hz, "reports without movement don't count")

s = sampler_at(1000)
for t in steady(125):
    s.add(t, 2, 1, 1)                                             # a second mouse moved a bit
r = s.result()
check(r.nominal == 1000 and r.devices == 2, "two mice: the busiest one is measured, both are counted")
s.reset()
check(s.result() == mouse.Result() and not mouse.Result().ready, "Check again starts from nothing")

# ---- advice ----------------------------------------------------------------------------------------------------
res = lambda hz, devices=1: mouse.Result(hz=hz, nominal=mouse.snap(hz), slots=20, devices=devices)  # noqa: E731
a = mouse.advice(res(8000), [None, False])
check(a[0].level == "warning" and "Raw Input Buffer" in a[0].title and "General → Mouse" in a[0].text,
      "8000 Hz with the buffer off: turn it on, with where")
a = mouse.advice(res(8000), [True, True])
check(a[0].level == "ok" and "is on" in a[0].title, "8000 Hz with the buffer on everywhere: fine")
check(mouse.advice(res(4000), [])[0].level == "warning", "4000 Hz with no account read yet: still advised")
a = mouse.advice(res(1000), [None])
check(a[0].level == "ok" and "1000 Hz" in a[0].title and "optional" in a[0].text, "1000 Hz: good, buffer optional")
a = mouse.advice(res(125), [None])
check(a[0].level == "info" and "slow side" in a[0].title and "125 Hz" in a[0].text,
      "125 Hz: a gentle hint about the mouse's own app, office mice named as normal")
check(mouse.advice(mouse.Result(hz=1000, slots=2), []) == [], "no advice before there is a result")
check(any("More than one mouse" in x.title for x in mouse.advice(res(1000, 2), [])), "two mice are mentioned")

# ---- accounts: the Raw Input Buffer setting -------------------------------------------------------------------
with tempfile.TemporaryDirectory() as tmp:
    paths = []
    for name, value in (("on", "True"), ("off", "False"), ("never", None)):
        p = Path(tmp) / name / "RiotUserSettings.ini"
        p.parent.mkdir()
        lines = ["[Settings]", "EAresFloatSettingName::MouseSensitivity=0.35"]
        if value:
            lines.append(f"EAresBoolSettingName::RawInputBufferEnabled={value}")
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
        paths.append(p)
    states = mouse.raw_input_buffer(paths)
    check(list(states.values()) == [True, False, None], f"the setting is read per account ({states})")
    aims = [aim.read(p, key=p.parent.name, name=p.parent.name.title()) for p in paths]
    check([x.raw_buffer for x in aims] == [True, False, None], "the Aim tab reads it with the other aim settings")
    tip = mouse.account_advice(8000, aims)
    check(tip and tip.level == "warning" and "Off and Never" in tip.text and "On" not in tip.text.split(":")[0],
          f"the Aim tab names the accounts that should turn it on ({tip and tip.text})")
    check(mouse.account_advice(1000, aims) is None and mouse.account_advice(0, aims) is None,
          "no Aim tab line below 4000 Hz or before a check")
    check(mouse.account_advice(8000, aims[:1]) is None, "no line when every account has it on")
    missing = aim.read(Path(tmp) / "nobody" / "RiotUserSettings.ini", name="Nobody")
    check(mouse.account_advice(8000, [missing]) is None, "an account with no settings copy yet isn't named")
    check(mouse.raw_input_buffer([Path(tmp) / "nope.ini"]) == {Path(tmp) / "nope.ini": None},
          "a missing file reads as never changed")

# ---- the dialog (offscreen) -----------------------------------------------------------------------------------
from PySide6.QtWidgets import QApplication, QWidget                 # noqa: E402

app = QApplication.instance() or QApplication([])
from truestretch.ui.mouse_dialog import MouseCheckDialog            # noqa: E402


class FakeEngine:
    def __init__(self):
        self.data, self.saves = {}, 0

    def gs(self, _gid):
        return self.data

    def save(self):
        self.saves += 1


registered = []
mouse.register = lambda hwnd: registered.append(hwnd) or True        # no real Raw Input in a test
mouse.unregister = lambda: registered.append("off") or True
eng = FakeEngine()
parent = QWidget()
d = MouseCheckDialog(parent, eng, "valorant", [None])
check(d.pad.text == "Move your mouse" and d.advice.count() == 0, "it starts by asking for movement")
d.show()
app.processEvents()
check(registered and registered[0] != "off" and d.listening, "it listens while the window is open")
d.set_demo(1000)
check(d.pad.text == "1000 Hz" and "polling rate" in d.pad.sub, "the measured rate is the big number")
check(d.advice.count() == 1 and eng.data.get("mouse_hz") == 1000 and eng.data.get("mouse_checked"),
      "one advice line, and the result is remembered")
saves = eng.saves
d.update_result()
check(eng.saves == saves and d.advice.count() == 1, "the same result isn't saved or redrawn again")
d.set_demo(8000)
check(d.pad.text == "8000 Hz" and eng.data["mouse_hz"] == 8000 and d.advice.count() == 1,
      "a new result replaces the old one")
d.restart()
check(d.pad.text == "Move your mouse" and d.advice.count() == 0, "Check again clears the result")
d.accept()
check(registered[-1] == "off" and not d.listening and not d.timer.isActive(), "closing stops listening")

if fails:
    print(f"\n{len(fails)} FAILED")
    sys.exit(1)
print("\nALL PASSED")
