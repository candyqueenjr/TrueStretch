"""What is happening between Play stretched and the end of the game, in plain words.

One description for every place that shows it (the card on the Stretch tab, the badges, the Play button, the tray):
waiting for the Riot Client, the first session, a session that can't stretch and why, in the menu, in a match.
Before 3.7.4 the card said "Ready to play" while VALORANT was running, and the reason a session didn't stretch was only
ever a message behind the game."""

from dataclasses import dataclass

from . import hotkeys

HINT_S = 45             # no game this long after Play: the Riot Client is asking for something or updating
CLIENT_SEEN_S = 30      # the Riot Client has this long to show up after Play
CLIENT_GONE_S = 20      # ... and may be away this long (it restarts itself when it updates)

WAIT, CLOSED, TIMEOUT = "wait", "closed", "timeout"


@dataclass
class Status:
    key: str            # what it is, for tests and the pages
    caption: str        # the small line above the title
    title: str
    detail: str
    badge: str
    kind: str = "info"  # badge colour: info | success | warning | accent
    stuck: bool = False     # the player has something to do in the Riot Client
    word: str = ""          # the same in one or two words, for the big label on the picture
    line: str = ""          # ... and in one short sentence, for the bar under it
    again: bool = False     # closing the game and pressing Play stretched solves it


class LaunchWatch:
    """One wait for the game after Play stretched: is the Riot Client still there, and for how long has it taken?"""

    def __init__(self):
        self.client_seen = False
        self.gone_since = None

    def check(self, client_running, waited, timeout, now):
        """WAIT, CLOSED (the player closed the Riot Client) or TIMEOUT. client_running None = can't tell."""
        if client_running:
            self.client_seen, self.gone_since = True, None
        elif client_running is False:
            if self.gone_since is None:
                self.gone_since = now
            if now - self.gone_since >= (CLIENT_GONE_S if self.client_seen else CLIENT_SEEN_S):
                return CLOSED
        return TIMEOUT if waited > timeout else WAIT


def waiting(name, waited):
    if waited < HINT_S:
        return Status("starting", "Starting", f"Starting {name}…",
                      "The Riot Client opens first. TrueStretch waits for the game.", "Starting…",
                      word=name, line="The Riot Client opens first. This picture changes by itself.")
    return Status("waiting", f"Waiting for {name}", "Look at the Riot Client",
                  f"Sign in there, or let it finish updating and press its Play button. However {name} starts, this "
                  "session is set up to stretch.", "Waiting for the Riot Client", "warning", stuck=True,
                  word="Riot Client", line="Sign in there, or let it finish updating and press its Play button.")


def playing(name, state, stretched=None, reason=None, signed_in=False, paused=False, auto=True):
    """The game is running. state: engine.match_state; stretched: the mode the desktop is stretched to, or None;
    reason: why this session doesn't stretch (Engine.session_reason), or None."""
    toggle = hotkeys.label("toggle")
    if stretched:
        return Status("stretched", "In match" if state == "in match" else "Stretched now", f"Stretched to {stretched}",
                      f"{hotkeys.label('more')} for more, {hotkeys.label('less')} for less, {toggle} for normal.",
                      "In match · stretched", "accent", word="Stretched")
    if reason:
        title, detail = {
            "first": ("First session: normal this time",
                      f"You're signed in. Close {name} and press Play stretched to play stretched right away."
                      if signed_in else
                      f"Sign in to {name}. It creates your settings then, and TrueStretch sets them up when you close "
                      "the game."),
            "not_prepared": ("This session isn't stretched",
                             f"{name} was started without Play stretched. Close it, then press Play stretched."),
            "undone": ("Stretching is off", f"You put {name} back to normal. Close it and press Play stretched to turn "
                                            "stretching on again."),
            "drivers_on": ("Black bars this session", "Windows turned the monitor drivers back on. Close "
                                                      f"{name} and press Play stretched: it turns them off again."),
            "not_ready": ("This session plays normally", f"{name} changed its own display settings. TrueStretch sets "
                                                         f"them back when you close {name}."),
            "locked": (f"{name} won't stretch this session", "The screen was stretched while it loaded, so it locked "
                                                             "to that size. Close it and press Play stretched."),
        }[reason]
        word, line = {
            "first": ("First session", f"You're signed in. Close {name}, the next start is stretched." if signed_in else
                      f"Sign in to {name}. Once you close it, TrueStretch sets up your account."),
            "not_prepared": ("Started outside", f"{name} was started without Play stretched."),
            "undone": ("Switched off", f"You put {name} back to normal."),
            "drivers_on": ("Black bars", "Windows turned the monitor drivers back on."),
            "not_ready": ("Settings changed", f"{name} changed its own display settings."),
            "locked": ("Size locked", f"The screen was stretched while {name} loaded."),
        }[reason]
        return Status(reason, "Not stretched", title, detail, "Not stretched", "warning", word=word, line=line,
                      again=reason != "first" or signed_in)
    if state == "in match":
        if auto and not paused:
            return Status("native", "In match", "Normal resolution", f"Press {toggle} to stretch now.",
                          f"In match · native ({toggle})", "warning", word="Normal")
        return Status("paused" if paused else "by_hand", "In match",
                      "Stretch paused for this match" if paused else "You stretch by hand",
                      f"Press {toggle} to stretch now.", f"In match · native ({toggle})", "warning",
                      word="Paused" if paused else "Normal")
    if state == "starting":
        return Status("loading", f"{name} is running", f"{name} is loading",
                      "Your desktop stays normal until a match has loaded.", "Loading", "success", word="Loading")
    if not auto:
        return Status("by_hand", "In the menu", "You stretch by hand", f"Press {toggle} once you're in a match.",
                      "Menu · native", "success", word="Normal", line="Automatic stretching is off: you switch by hand in a match.")
    return Status("menu", "In the menu", "Paused for the next match" if paused else "Set up: your next match stretches",
                  f"Press {toggle} to turn it back on." if paused else
                  "The desktop switches when the map has loaded, and back when you return to the menu.",
                  "Menu · native", "success", word="Paused" if paused else "Normal",
                  line="Your next match stays normal." if paused else "")
