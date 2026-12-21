"""Power tab of the VALORANT page: Laptop Play Mode (truestretch/playmode.py) - full power only while VALORANT
runs, battery warnings, and which graphics chip each screen is wired to."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QWidget

from .. import display, playmode, riotsettings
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
        if note.level == "good":
            # 3.7.2: a screen that is wired right said "The fastest way: every frame goes..." on every row; the
            # headline already says it - the explanation moved into the tooltip.
            self.detail.setVisible(False)
            self.setToolTip(note.detail)
        row = hbox(ic, vbox(self.title, self.headline, self.detail, spacing=2), spacing=12)
        row.setStretch(1, 1)
        row.setAlignment(ic, Qt.AlignTop)
        self.pick = None
        if note.faster:
            self.pick = button("Play on this screen", "monitor", None, lambda: on_pick(note),
                               "VALORANT opens on this screen from the next Play")
            row.addWidget(self.pick)
        self.setLayout(row)


class PowerTab(QWidget):
    def __init__(self, engine, gid, window):
        super().__init__()
        self.setObjectName("Transparent")
        self.engine, self.gid, self.window = engine, gid, window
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
        layout.addWidget(Card().add(head, intro, divider(), hbox(self.source_icon, self.source, None, spacing=10),
                                    self.mode_line))

        group = SettingsGroup("Settings")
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
        self.screens_card.add(label("Your screens", "H2"), self.screens_summary, divider(), self.screens_box)
        self.rows = []
        layout.addWidget(self.screens_card)

    # ---- data -------------------------------------------------------------------------------------------------

    def set_demo(self, power, notes=(), mode=None, limit=None):
        """Example laptop for screenshots and tests (nothing is read from the PC)."""
        self._demo = (power, list(notes), mode, limit)
        self.refresh()

    def _set_warnings(self, on):
        self.engine.settings.app["battery_warnings"] = bool(on)
        self.engine.settings.save()

    def _pick_screen(self, note):
        self.engine.gs(self.gid)["display"] = note.device
        self.engine.save()
        self.window.toast.show_message("success", f"VALORANT plays on {note.title} from the next Play.")
        self.engine.changed.emit()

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
        notes = playmode.screens(display.list_displays(), getattr(e.pc, "gpus", []), d.device if d else None,
                                 laptop=bool(e.pc.laptop))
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

        self.warn_row.setVisible(power.laptop)
        self.limit_row.setVisible(power.laptop and limit is True)     # 3.4.0: only when it actually caps FPS
        self.limit_value.setText("On — FPS capped on battery" if limit is True else "Off" if limit is False
                                 else riotsettings.GAME_DEFAULT)

        self.screens_card.setVisible(bool(notes))
        key = [(n.device, n.level, n.plays, n.faster, n.headline) for n in notes]
        if key != self._screens_key:
            self._screens_key = key
            clear_layout(self.screens_box)
            self.rows = [ScreenRow(n, self._pick_screen) for n in notes]
            for row in self.rows:
                self.screens_box.addWidget(row)
        self.screens_summary.setText(playmode.screens_summary(notes)[1])

    def needs_attention(self):
        """The tab gets a warning icon: on battery, or the game's screen takes the detour."""
        return (self.power.laptop and self.power.on_battery) or any(n.plays and n.level == "warn"
                                                                    for n in self.notes)
