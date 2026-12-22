"""Power section of the VALORANT page: Laptop Play Mode (truestretch/playmode.py) - full power only while VALORANT
runs, battery warnings - and Your screens: which one is the right one for the game, and what other programs take from
the graphics card (truestretch/gpuload.py). A desktop PC sees Your screens only."""

import threading

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QWidget

from .. import display, gpuload, playmode, riotsettings
from ..paths import log
from . import icons
from .base_page import quiet
from .theme import palette
from .widgets import Badge, BriefLabel, Card, SettingsGroup, ToggleSwitch, button, clear_layout, divider, hbox, label, vbox

LEVEL_ICON = {"good": ("check-circle", "success"), "info": ("info", "info"), "warn": ("alert", "warning")}


class ScreenRow(QWidget):
    """One screen: icon, 'name — what it is wired to', a sentence, and Play here when it is the faster one."""

    def __init__(self, note, on_pick):
        super().__init__()
        self.setObjectName("Transparent")
        self.note = note
        p = palette()
        name, color = LEVEL_ICON[note.level]
        ic = QLabel()
        ic.setPixmap(icons.pixmap(name, p[color], 20))
        ic.setFixedSize(22, 22)
        self.title = label(note.title + ("  ·  VALORANT plays here" if note.plays else ""), "H3")
        self.headline = label(note.headline, "Muted", wrap=True)
        self.detail = BriefLabel(note.detail, "Faint")
        if note.level == "good" and not (note.faster or note.smoother):
            # 3.7.2: a screen that is wired right said "The fastest way: every frame goes..." on every row; the
            # headline already says it - the explanation moved into the tooltip.
            self.detail.setVisible(False)
            self.setToolTip(note.detail)
        row = hbox(ic, vbox(self.title, self.headline, self.detail, spacing=2), spacing=12)
        row.setStretch(1, 1)
        row.setAlignment(ic, Qt.AlignTop)
        self.pick = None
        if note.faster or note.smoother:
            self.pick = button("Play on this screen", "monitor", None, lambda: on_pick(note),
                               "VALORANT opens on this screen from the next Play")
            row.addWidget(self.pick)
        self.setLayout(row)


class LoadRow(QWidget):
    """What other programs take from the graphics card: in the last match, or right now."""

    def __init__(self, on_check):
        super().__init__()
        self.setObjectName("Transparent")
        self.icon = QLabel()
        self.icon.setFixedSize(22, 22)
        self.title = label("", "H3", wrap=True)
        self.apps = label("", "Muted", wrap=True)
        self.advice = label("", "Faint", wrap=True)
        self.check = button("Check now", "refresh", "Ghost", on_check, "Measures for a second what other programs "
                            "take from your graphics card right now")
        row = hbox(self.icon, vbox(self.title, self.apps, self.advice, spacing=2), self.check, spacing=12)
        row.setStretch(1, 1)
        row.setAlignment(self.icon, Qt.AlignTop)
        self.setLayout(row)
        self.setToolTip("The same numbers as the GPU column in Windows' Task Manager. TrueStretch measures them during "
                        "every match; they stay on this PC and are forgotten when you close TrueStretch.")

    def show_load(self, load, titles=None, busy=False, failed=False):
        p = palette()
        self.check.setEnabled(not busy)
        if busy or failed or load is None:
            name, color = "info", "info"
            self.title.setText("Checking other programs…" if busy else "Other programs on your graphics card")
            self.apps.setText("Windows doesn't count graphics card use per program on this PC." if failed else
                              "" if busy else "See what a video, a stream or a chat app takes from VALORANT.")
            self.advice.setText("")
        else:
            name, color = ("alert", "warning") if load.heavy else ("check-circle", "success")
            self.title.setText(gpuload.title(load))
            self.apps.setText("\n".join(gpuload.app_line(a, titles) for a in load.apps[:4]))
            self.advice.setText(gpuload.advice(load))
        self.icon.setPixmap(icons.pixmap(name, p[color], 20))
        self.apps.setVisible(bool(self.apps.text()))
        self.advice.setVisible(bool(self.advice.text()))


class PowerTab(QWidget):
    _measured = Signal(object)              # gpuload.Load, or None when Windows doesn't count it (worker thread)

    def __init__(self, engine, gid, window):
        super().__init__()
        self.setObjectName("Transparent")
        self.engine, self.gid, self.window = engine, gid, window
        self._demo_load = None
        self._demo = None                   # (Power, [ScreenNote], power mode GUID, battery limit) for pictures
        self._screens_key = None
        self.power = playmode.Power()
        self.notes = []
        layout = vbox(spacing=16, margins=(0, 0, 0, 0))
        self.setLayout(layout)

        self.state = Badge("", "info")
        self.intro = intro = label("", "Muted", wrap=True)
        self.source_icon = QLabel()
        self.source_icon.setFixedSize(22, 22)
        self.source = label("", "H2")
        self.mode_line = label("", "Muted", wrap=True)
        head = hbox(label("Play Mode", "H1"), self.state, None, spacing=12)
        self.mode_card = Card().add(head, intro, divider(), hbox(self.source_icon, self.source, None, spacing=10),
                                    self.mode_line)
        layout.addWidget(self.mode_card)

        self.group = group = SettingsGroup("Settings")
        self.toggle = ToggleSwitch()
        self.toggle.toggled.connect(self.engine.set_play_mode)
        full = group.add_row("Full power while VALORANT runs", "Best performance in game, your own mode after.",
                             self.toggle, "power")
        full.setToolTip("Windows' power mode goes to Best performance when VALORANT starts and back to your own "
                        "mode when it closes. Only while plugged in: battery settings are never changed.")
        self.warn_toggle = ToggleSwitch()
        self.warn_toggle.toggled.connect(self._set_warnings)
        self.warn_row = group.add_row("Battery warnings", "Before your FPS drops, not after.", self.warn_toggle,
                                      "bell")
        self.warn_row.setToolTip("Tells you when VALORANT starts on battery, the charger comes out mid-game or the "
                                 "battery runs low.")
        self.limit_value = label("", "H3")
        self.limit_row = group.add_row("VALORANT's own battery limit", "VALORANT can cap its FPS while on battery. "
                                       f"Change it in the game: {playmode.WHERE_BATTERY_LIMIT}.", self.limit_value,
                                       "gamepad")
        layout.addWidget(group)

        self.screens_card = Card()
        self.screens_summary = label("", "Muted", wrap=True)
        self.screens_box = vbox(spacing=14)
        self.load_row = LoadRow(self.check_load)
        self.screens_title = label("Your screens", "H2")
        self.screens_line = divider()
        self.screens_card.add(self.screens_title, self.screens_summary, divider(), self.screens_box,
                              self.screens_line, self.load_row)
        self._load_busy = self._load_failed = False
        self._measured.connect(self._load_ready)
        self.rows = []
        layout.addWidget(self.screens_card)

    # ---- data -------------------------------------------------------------------------------------------------

    def set_demo(self, power, notes=(), mode=None, limit=None, load=None):
        """Example laptop for screenshots and tests (nothing is read from the PC)."""
        self._demo = (power, list(notes), mode, limit)
        self._demo_load = load
        self.refresh()

    def _set_warnings(self, on):
        self.engine.settings.app["battery_warnings"] = bool(on)
        self.engine.settings.save()

    def _pick_screen(self, note):
        d = next((d for d in display.list_displays() if d.device == note.device), None)
        self.engine.choose_screen(self.gid, "primary" if d and d.primary else note.device)
        self.window.toast.show_message("success", f"VALORANT plays on {note.title} from the next Play.")

    def check_load(self):
        """Measure what other programs take right now, in a worker thread (about a second)."""
        if self._load_busy or self._demo:
            return
        self._load_busy = True
        self._draw_load()
        d = self.engine.display_for(self.gid)
        gpus = getattr(self.engine.pc, "gpus", [])
        fast = playmode.fast_vendors(gpus)
        card = next((g.name for g in gpus if g.vendor in fast), d.gpu if d else "")
        exes = self.engine.games[self.gid].process_names

        def work():
            try:
                load = gpuload.snapshot(card, exes)
            except Exception as exc:
                log.info("Graphics card use of other programs not measured: %s", exc)
                load = None
            try:
                self._measured.emit(load)
            except RuntimeError:
                pass                            # the window was closed meanwhile

        threading.Thread(target=work, name="gpu-now", daemon=True).start()

    def _load_ready(self, load):
        self._load_busy, self._load_failed = False, load is None
        if load is not None:
            self.engine.gpu_load = load
        self._draw_load()

    def _draw_load(self):
        load = self._shown_load()
        self.load_row.show_load(load, {n.device: n.title for n in self.notes}, self._load_busy,
                                self._load_failed and load is None)

    def _rates(self, displays):
        """{device: (Hz now, most Hz at its own resolution)}; Hz now is None while TrueStretch has it stretched."""
        out = {}
        for d in displays:
            now = display.current_mode(d.device)
            size = d.native or (now.size if now else None)
            rates = display.refresh_rates(display.available_modes(d.device), *size) if size else []
            if rates:
                own = now and now.size == tuple(size)
                out[d.device] = (now.hz if own else None, rates[0])
        return out

    def _battery_limit(self):
        targets = [t for t in self.engine.targets(self.gid) if not t.is_default]
        target = next((t for t in targets if t.last_signed_in), None) or (targets[0] if targets else None)
        if not target:
            return None
        return playmode.battery_limit(riotsettings.riot_settings_path(target.path))

    def _load(self):
        if self._demo:
            return self._demo
        e = self.engine
        d = e.display_for(self.gid)
        displays = display.list_displays()
        notes = playmode.screens(displays, getattr(e.pc, "gpus", []), d.device if d else None,
                                 laptop=bool(e.pc.laptop), rates=self._rates(displays))
        try:
            mode = None if playmode.fast_plan() else playmode.overlay_get()
        except OSError:
            mode = ""                       # no power mode slider on this Windows
        return playmode.power(), notes, mode, self._battery_limit()

    # ---- drawing ----------------------------------------------------------------------------------------------

    def refresh(self):
        e, p = self.engine, palette()
        power, notes, mode, limit = self._load()
        self.power, self.notes = power, notes
        enabled = e.play_mode_on()
        running = bool(e.running.get(self.gid))
        with quiet(self.toggle, self.warn_toggle):
            self.toggle.setChecked(enabled)
            self.warn_toggle.setChecked(bool(e.settings.app.get("battery_warnings", True)))

        pc = "laptop" if power.laptop else "PC"
        self.intro.setText(f"Full power for VALORANT while it runs, your {pc} back to normal after.")
        self.intro.setToolTip(("Laptops save" if power.laptop else "Windows saves") + " power by holding back the "
                              "processor and the graphics card. Play Mode gives VALORANT full power while it runs "
                              f"and hands your {pc} back the way it was when you close the game.\n\nFair play: "
                              "Play Mode moves the same power mode slider you find in Windows Settings → System → "
                              "Power. Nothing reads or changes the game, its files or Vanguard.")
        self.source.setText(playmode.battery_text(power))
        warn = power.laptop and power.on_battery
        self.source_icon.setPixmap(icons.pixmap("alert" if warn else "power", p["warning" if warn else "success"],
                                                20))
        raised = e.playmode.active and not self._demo
        previous = playmode.mode_name(e.playmode.previous) if raised else playmode.mode_name(mode)
        tip = ""
        if mode == "":
            line, badge = "This version of Windows has no power mode slider, so there is nothing to raise.", (
                "Not needed here", "info")
        elif raised and running:
            line, badge = (f"Windows is on Best performance for VALORANT. It goes back to {previous} when you "
                           "close the game."), ("On now", "success")
        elif raised:
            line, badge = (f"Waiting for your charger: the plugged-in power mode goes back to {previous} as soon "
                           "as you plug in."), ("Finishing", "info")
        elif e.playmode.failed and enabled:
            line, badge = f"Windows didn't accept the change ({e.playmode.failed}).", ("Not available", "warning")
        elif mode is None:
            line, badge = ("Your power plan (High or Ultimate performance) already runs at full speed all the "
                           "time."), ("Already full power", "success")
        elif warn:
            line, badge = ("On battery nothing is raised — TrueStretch leaves battery settings alone. Plug in "
                           "your charger and VALORANT gets full power."), ("Plug in to play", "warning")
        elif mode.lower() == playmode.BEST:
            line, badge = "Windows is already on Best performance all the time.", ("Already full power", "success")
            tip = ("Nothing to raise. Prefer a quiet laptop outside the game? Pick Balanced in Windows Settings → "
                   "System → Power and Play Mode does the switching for you.")
        elif enabled:
            line, badge = (f"Windows power mode now: {previous}. When VALORANT starts it goes to Best "
                           f"performance, and back to {previous} when you close the game."), (
                "Ready — turns on in game", "info")
        else:
            line, badge = (f"Windows power mode: {previous}. VALORANT runs in this mode too — turn Play Mode on "
                           "to give it full power."), ("Off", "info")
        self.mode_line.setText(line)
        self.mode_line.setToolTip(tip)
        self.state.set(*badge)

        self.mode_card.setVisible(power.laptop)         # full power and battery: laptop things
        self.group.setVisible(power.laptop)
        self.warn_row.setVisible(power.laptop)
        self.limit_row.setVisible(power.laptop and limit is True)     # 3.4.0: only when it actually caps FPS
        self.limit_value.setText("On — FPS capped on battery" if limit is True else "Off" if limit is False
                                 else riotsettings.GAME_DEFAULT)

        self.screens_card.setVisible(self.has_screens())
        # One screen on one graphics card has nothing to choose, but My PC can still send the player here after a
        # match in which other programs took a lot.
        self.screens_title.setText("Your screens" if notes else "Your graphics card")
        for w in (self.screens_summary, self.screens_line):
            w.setVisible(bool(notes))
        key = [(n.device, n.level, n.plays, n.faster, n.smoother, n.headline) for n in notes]
        if key != self._screens_key:
            self._screens_key = key
            clear_layout(self.screens_box)
            self.rows = [ScreenRow(n, self._pick_screen) for n in notes]
            for row in self.rows:
                self.screens_box.addWidget(row)
        self.screens_summary.setText(playmode.screens_summary(notes)[1])
        self._draw_load()

    def _shown_load(self):
        return self._demo_load if self._demo else self.engine.gpu_load

    def has_screens(self):
        """Your screens has something to say on this PC."""
        load = self._shown_load()
        return bool(self.notes) or bool(load and load.match and load.heavy)

    def showEvent(self, event):                                 # noqa: N802 (Qt name)
        super().showEvent(event)
        if (self.notes and self.engine.gpu_load is None and not self._load_failed
                and not self.engine.running.get(self.gid)):
            self.check_load()                   # the first look answers by itself; later ones: Check now

    def needs_attention(self):
        """The tab gets a warning icon: on battery, or the game's screen takes the detour."""
        return (self.power.laptop and self.power.on_battery) or any(n.plays and n.level == "warn"
                                                                    for n in self.notes)
