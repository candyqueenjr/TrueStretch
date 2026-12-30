"""What the picture shows while VALORANT starts or runs: one description for the Stretch tab and the small window, so
both always say the same thing. Only reads the engine; the words come from session.py."""

from dataclasses import dataclass, field

from .widgets import stretch_factor

STRETCHED, NORMAL, WARNING = "stretched", "normal", "warning"


@dataclass
class Live:
    key: str                    # session.Status.key
    tone: str                   # stretched | normal | warning: the colour of the label
    caption: str
    word: str                   # the big word on the picture
    line: str = ""              # one sentence in the bar
    keys: list = field(default_factory=list)      # [(action, what it does)], see LiveBar
    factor: float = 1.0         # how wide players look right now
    again: bool = False         # offer "Play when I close it": this session can't stretch, the next one can
    tip: str = ""               # the whole explanation


def factor_of(engine, gid, mode):
    return stretch_factor(engine.native_mode(gid), mode.width, mode.height) or 1.0 if mode else 1.0


def wide(factor):
    return f"{factor:.2f}× wider"


def said_together(status):
    """The title and the explanation as one text ("Starting VALORANT… The Riot Client opens first.")."""
    return f"{status.title} {status.detail}" if status.title.endswith("…") else f"{status.title}. {status.detail}"


def neighbours(engine, gid):
    """(more, less): how wide the next level up and down is ("1.50× wider"), as their tiles say it; "" at the end."""
    native, w = engine.native_mode(gid), int(engine.gs(gid)["width"])
    presets = engine.games[gid].presets_for(*(native.size if native else (1920, 1080)))
    more = next((p.aspect for p in presets if p.width < w), "")
    less = next((p.aspect for p in reversed(presets) if p.width > w), "")
    return more, less


def said(engine, gid, mode):
    """How wide this size looks, in the words of its tile."""
    native = engine.native_mode(gid)
    presets = engine.games[gid].presets_for(*(native.size if native else (1920, 1080)))
    return next((p.aspect for p in presets if (p.width, p.height) == mode.size), wide(factor_of(engine, gid, mode)))


def describe(engine, gid):
    """Live, or None when the game is neither starting nor running."""
    status = engine.session_status(gid)
    if status is None:
        return None
    live = Live(status.key, WARNING if status.kind == "warning" else NORMAL, status.caption, status.word or status.title,
                status.line, tip=said_together(status))
    if status.key == "stretched":
        from ..display import Mode
        live.tone, live.caption = STRETCHED, "Stretched now"
        live.factor = factor_of(engine, gid, Mode.from_list(engine.state.data.get("mode")))
        live.word = said(engine, gid, Mode.from_list(engine.state.data.get("mode")))
        more, less = neighbours(engine, gid)
        live.keys = (([("more", "wider, " + more.split()[0])] if more else [])
                     + ([("less", "less, " + less.split()[0])] if less else []) + [("toggle", "normal")])
    elif status.key in ("native", "paused", "by_hand") and engine.match_state(gid) == "in match":
        live.keys, live.line = [("toggle", "stretch now")], ""
    elif status.key in ("menu", "loading") and not engine.paused and engine.gs(gid).get("auto_match", True):
        mode, _exact = engine.resolved_mode(gid)
        if mode:
            live.line = (f"Your next match stretches to {mode.width} × {mode.height}, "
                         f"{said(engine, gid, mode)}.")
    elif status.key == "menu" and engine.paused:
        live.keys = [("toggle", "turn it back on")]
    live.again = status.again
    return live
