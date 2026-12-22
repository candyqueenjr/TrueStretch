"""What other programs take from the graphics card (3.7.7): Windows' counter rows -> programs, one card on PCs with two,
the words, the match recorder with a fake clock, and the engine that starts and stops it. Hardware-free, plus one real
reading where Windows has the counter (read-only; nothing is changed)."""
import os
import sys
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace

os.environ["APPDATA"] = tempfile.mkdtemp(prefix="ts-gpuload-")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from truestretch import engine as eng, gpuload as gl, health, playmode as pm    # noqa: E402
from truestretch.display import Display                                          # noqa: E402
from truestretch.pcinfo import Gpu                                               # noqa: E402

fails = []


def check(c, t):
    print(("PASS " if c else "FAIL ") + t)
    c or fails.append(t)


CARD, CHIP = "0x00000000_0x0000aaaa", "0x00000000_0x0000bbbb"
D1, D2 = r"\\.\DISPLAY1", r"\\.\DISPLAY2"
GAME = "VALORANT-Win64-Shipping.exe"
NAMES = {10: GAME, 20: "chrome.exe", 21: "chrome.exe", 30: "Discord.exe", 40: "dwm.exe", 50: "obs64.exe",
         60: "mytool.exe", 70: "TrueStretch.exe", 80: "Riot Client.exe"}


def inst(pid, engine, luid=CARD, node=0):
    return f"pid_{pid}_luid_{luid.replace('0x0000a', '0x0000A')}_phys_0_eng_{node}_engtype_{engine}"


# ---- Windows' instance names --------------------------------------------------------------------------------------
rows = gl.parse([(inst(20, "3D"), 8.5), (inst(20, "VideoDecode", node=2), 3.0), (inst(20, "3D"), 0.0), ("_Total", 9.0),
                 (None, 1.0), (inst(20, "Compute_0", node=5), 1.0)])
check(rows == [(20, CARD, "0.0", "3D", 8.5), (20, CARD, "0.2", "VideoDecode", 3.0), (20, CARD, "0.5", "Compute_0", 1.0)],
      "counter names are read; idle and unknown rows are dropped")
check([gl._kind(e) for e in ("3D", "Compute_0", "VideoDecode", "Video Encode", "VideoProcessing", "Copy", "Security")]
      == ["share", "share", "video", "recording", "video", None, None], "which part of the card is which")

# ---- programs ------------------------------------------------------------------------------------------------------
R = [(10, CARD, "0.0", "3D", 70.0), (20, CARD, "0.0", "3D", 6.0), (21, CARD, "0.0", "3D", 5.0),
     (21, CARD, "0.2", "VideoDecode", 9.0), (30, CARD, "0.0", "3D", 2.0), (30, CARD, "0.5", "Compute_0", 1.5),
     (40, CARD, "0.0", "3D", 12.0), (50, CARD, "0.3", "VideoEncode", 7.0), (60, CHIP, "0.0", "3D", 30.0),
     (70, CARD, "0.0", "3D", 4.0), (80, CARD, "0.0", "3D", 4.0), (99, CARD, "0.0", "3D", 50.0)]
check(gl.game_card(R, NAMES, (GAME,)) == {CARD}, "the game's card is the one the game draws on")
check(gl.game_card(R[1:], NAMES, (GAME,)) is None and gl.game_card([(10, CARD, "0.0", "3D", 0.4)], NAMES, (GAME,)) is None,
      "the game isn't drawing: no card named")
apps = gl.programs(R, NAMES, {CARD}, {20: {D2}, 21: {D2}, 30: {D1, D2}, 10: {D1}})
by = {a.name: a for a in apps}
check([a.name for a in apps] == ["Google Chrome", "Discord", "OBS Studio"],
      "game, Windows, Riot Client, TrueStretch and unknown processes are never 'another program'; the other card isn't counted")
check(by["Google Chrome"].share == 11.0 and by["Google Chrome"].video == 9.0, "all processes of one program together")
check(by["Discord"].share == 2.0, "two parts of the card work side by side: the busiest counts, not the sum")
check(by["OBS Studio"].share == 0.0 and by["OBS Studio"].recording == 7.0, "a recorder is known by the video encoder")
check(by["Google Chrome"].screens == (D2,) and by["Discord"].screens == (D1, D2), "which screens its windows are on")
check("Mytool" in [a.name for a in gl.programs(R, NAMES)], "card unknown: every card counts, unknown programs by file name")
check(not gl.programs(R, NAMES, {CARD}, own_pid=30) or "Discord" not in
      [a.name for a in gl.programs(R, NAMES, {CARD}, own_pid=30)], "TrueStretch's own process is left out")
check([a.name for a in gl.worth_showing([gl.App("A", 0.6), gl.App("B", 1.0), gl.App("C", 0, 0, 3)])] == ["B", "C"],
      "under 1% isn't worth a line, recording always is")
luids = {CARD: "NVIDIA GeForce RTX 4060 Laptop GPU", CHIP: "Intel(R) Iris(R) Xe Graphics"}
check(gl.find_card("Intel Iris Xe Graphics", luids) == {CHIP} and gl.find_card("Other", luids) is None
      and gl.find_card("", luids) is None, "a card is found by its name, with or without (R)")

# ---- words ---------------------------------------------------------------------------------------------------------
load = gl.Load(gl.worth_showing(apps), 900, match=True)
check(load.total == 13.0 and load.heavy and gl.title(load)
      == "Other programs took 13% of your graphics card in your last match", "the title says how much")
T = {D1: "Example 24", D2: "Example 27"}
check(gl.app_line(apps[0], T) == "Google Chrome 11% · playing a video · on Example 27", "one line per program")
check(gl.app_line(apps[1], T) == "Discord 2%" and gl.app_line(apps[0], {D2: "Example 27"})
      == "Google Chrome 11% · playing a video", "on both screens, or one screen only: no place named")
check(gl.app_line(apps[2], T) == "OBS Studio under 1% · recording or streaming", "a recorder says so")
check("Pause the video" in gl.advice(load), "browser with a video: pause it")
for app, words in ((gl.App("Firefox", 15), "tabs"), (gl.App("Discord", 15), "Hardware Acceleration"),
                   (gl.App("Wallpaper Engine", 15), "pause"), (gl.App("Medal", 15, 0, 5), "recording"),
                   (gl.App("Mytool", 15), "Close Mytool")):
    check(words in gl.advice(gl.Load([app])), f"advice for {app.name}")
check(gl.advice(gl.Load([gl.App("Google Chrome", 4)])) == "" and gl.advice(gl.Load([gl.App("Windows Explorer", 20)])) == "",
      "small loads and Windows' own programs: no advice")
check(gl.title(gl.Load()) == "Nothing else is using your graphics card" and "last match" in gl.title(gl.Load(match=True))
      and "right now" in gl.title(gl.Load([gl.App("A", 3)])), "nothing found / right now")


# ---- the recorder --------------------------------------------------------------------------------------------------
class FakeCounter:
    readings = []

    def __init__(self):
        self.left, self.first = list(self.readings), True
        FakeCounter.closed = False

    def read(self):
        if self.first:
            self.first = False
            return []
        return self.left.pop(0) if self.left else []

    def close(self):
        FakeCounter.closed = True


class FakeStop:
    """Event whose wait() moves a fake clock and says 'over' after n waits."""
    def __init__(self, waits):
        self.waits, self.now = list(waits), 0.0

    def wait(self, _s):
        step, over = self.waits.pop(0)
        self.now += step
        return over


def record(readings, waits, **kw):
    FakeCounter.readings, got, stop = readings, [], FakeStop(waits)
    r = gl.Recorder(got.append, (GAME,), counter=FakeCounter, names=lambda: NAMES, windows=lambda: {20: {D2}},
                    clock=lambda: stop.now, **kw)
    r._run(stop)
    return got


on = [(10, CARD, "0.0", "3D", 80.0), (20, CARD, "0.0", "3D", 20.0)]
off = [(10, CARD, "0.0", "3D", 80.0)]
got = record([on, off, off, on], [(20, False), (20, False), (20, False), (20, True)])
check(len(got) == 1 and got[0].match and got[0].seconds == 80 and got[0].apps[0].share == 10.0, "average over the match")
check(got[0].apps[0].screens == (D2,) and FakeCounter.closed, "with the screen it was on; the counter is closed")
got = record([on, on, off], [(20, False), (20, False), (40, True)])
check(got[0].apps[0].share == 10.0, "readings count by their length")
check(record([on], [(30, True)]) == [], "a match under a minute says nothing")
got = record([on, on, on, off], [(20, False)] * 3 + [(0.5, True)])
check(got and got[0].seconds == 60, "a last reading of half a second is dropped")
check(record([on[1:]] * 4, [(20, False)] * 3 + [(20, True)]) == [], "the game isn't drawing (minimized): not counted")


def broken():
    raise OSError("no counter here")


r = gl.Recorder(lambda load: fails.append("called"), counter=broken)
r._run(FakeStop([(20, True)]))
check(True, "Windows without the counter: the match isn't disturbed")
FakeCounter.readings = [on] * 9
done = threading.Event()
r = gl.Recorder(lambda load: done.set(), (GAME,), sample_s=0.05, min_s=0.0, counter=FakeCounter, names=lambda: NAMES,
                windows=dict)
r.start()
first = r._thread
r.start()
check(r.active and r._thread is first, "started once, not twice")
threading.Event().wait(0.3)
r.stop()
check(not r.active and done.wait(3), "stop() ends the thread and hands the result over")
FakeCounter.readings = [on]
s = gl.snapshot("", (GAME,), counter=FakeCounter, names=lambda: NAMES, windows=dict, sleep=lambda _s: None)
check(not s.match and s.apps[0].name == "Google Chrome" and FakeCounter.closed, "right now: one second of measuring")

# ---- the engine ----------------------------------------------------------------------------------------------------
E = eng.Engine
events = []


class FakeRecorder:
    def __init__(self, done, exes):
        events.append(("new", exes))

    def start(self):
        events.append("start")

    def stop(self):
        events.append("stop")


real, eng.gpuload.Recorder = gl.Recorder, FakeRecorder
fake = SimpleNamespace(POWER_GAME="valorant", watchers={"valorant": SimpleNamespace(in_match=False)}, _gpu_recorder=None,
                       running={"valorant": True}, games={"valorant": SimpleNamespace(process_names=(GAME,))},
                       _match_load=SimpleNamespace(emit=None))
E._tick_gpu_load(fake)
check(events == [], "in the menu: nothing is measured")
fake.watchers["valorant"].in_match = True
E._tick_gpu_load(fake)
E._tick_gpu_load(fake)
check(events == [("new", (GAME,)), "start"], "map loaded: measuring starts once")
fake.running["valorant"] = False
E._tick_gpu_load(fake)
check(events[-1] == "stop" and fake._gpu_recorder is None, "game closed: measuring ends")
eng.gpuload.Recorder = real

# ---- which screen --------------------------------------------------------------------------------------------------
NV, INTEL = Gpu("NVIDIA GeForce RTX 4060", "nvidia", "1"), Gpu("Intel Iris Xe Graphics", "intel", "1")
one = Display(D1, NV.name, True, 1, "Example 24", "HDMI")
two = Display(D2, NV.name, False, 2, "Example 27", "DisplayPort")
S = pm.screens
check(S([one], [NV], D1, False, {D1: (60, 144)}) == [], "one screen, one card: nothing to choose")
n = S([one, two], [NV], D1, False, {D1: (75, 75), D2: (144, 144)})
check(n[1].smoother and not n[0].smoother and "144" in n[1].detail and "main display" in n[1].detail
      and n[0].headline == "75 Hz", "the game is on the slower screen: the smoother one is offered")
check(pm.screens_summary(n)[0] == "info" and "144 Hz" in pm.screens_summary(n)[1], "…and the summary says so")
n = S([one, two], [NV], D2, False, {D1: (75, 75), D2: (144, 144)})
check(not any(x.smoother for x in n) and "smoothest" in pm.screens_summary(n)[1], "already on the smoothest screen")
n = S([one, two], [NV], D1, False, {D1: (144, 144), D2: (155, 155)})
check(not n[1].smoother, "a few Hz more aren't worth moving")
n = S([one, two], [NV], D2, False, {D1: (75, 75), D2: (60, 144)})
check(n[1].level == "warn" and "60 Hz now, can do 144 Hz" in n[1].headline and "Optimize" in n[1].detail
      and "below its full speed" in pm.screens_summary(n)[1], "the game's screen runs below its full Hz")
check(S([one, two], [NV], D1, False, {D1: (59, 60), D2: (60, 60)})[0].level == "good", "59 of 60 Hz is the same thing")
check(S([one, two], [NV], D1, False, {D1: (None, 75), D2: (75, 75)})[0].headline == "", "stretched now: no Hz claimed")
panel = Display(D1, INTEL.name, True, 1, "Built-in screen", "Built-in screen", True)
n = S([panel, two], [NV, INTEL], D1, True, {D1: (144, 144), D2: (60, 60)})
check(not n[1].faster and not n[1].smoother, "a 60 Hz screen on the fast port isn't better than a 144 Hz laptop screen")
n = S([panel, two], [NV, INTEL], D1, True, {D1: (144, 144), D2: (144, 144)})
check(n[1].faster and n[1].headline.startswith("144 Hz  ·  Plugged"), "same Hz on the fast port: still offered")

# ---- a real reading ------------------------------------------------------------------------------------------------
try:
    real_load = gl.snapshot(seconds=0.3)
    check(real_load.seconds == 0.3 and all(0 <= a.share <= 100 for a in real_load.apps), "REAL: Windows' counter can be read")
except OSError as exc:
    print(f"INFO  no graphics card counter here ({exc})")
check(isinstance(gl.card_luids(), dict) and isinstance(gl.window_screens(), dict), "REAL: cards and windows can be listed")
check(health.gpuload is gl, "My PC reads the same numbers")

print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED")
sys.exit(1 if fails else 0)
