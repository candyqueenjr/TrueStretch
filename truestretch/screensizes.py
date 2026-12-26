"""A stretch size of its own for every monitor: 1440 × 1080 on the desk monitor, 1600 × 1200 on the laptop screen.

The size in use stays where it always was (`width`, `height`, `refresh` and `stretch_test` in the game's settings). The
list `screen_sizes` keeps those four for every monitor VALORANT was played on; the entry marked `now` is the monitor they
belong to at the moment. Only plain settings are touched here: nothing is read from or changed on the PC."""

from .display import _monitor_parts, is_stretch_like

KEEP = 8                    # monitors remembered; the one not used for the longest time goes first
FIELDS = ("width", "height", "refresh", "stretch_test")


def _full(path):
    """True when Windows named the monitor itself, not only its connector (see display.locate)."""
    return bool(_monitor_parts(path)[0])


def fits(entry, d, native):
    """How surely this entry is the connected screen `d`: 3 the same path, 2 the same connector, 1 the same model on
    another connector, 0 another monitor.

    With the monitor drivers off Windows knows only the connector. Then the graphics card and the screen's own size must
    agree too, so a 1440p monitor on the port of a 1080p one is not taken for it."""
    model, instance, port = _monitor_parts(d.monitor)
    was_model, was_instance, was_port = _monitor_parts(entry.get("monitor"))
    if not instance or not was_instance:
        return 0
    if model and was_model:
        return 3 if instance == was_instance and model == was_model else 1 if model == was_model else 0
    same_size = not native or not entry.get("native") or tuple(entry["native"]) == tuple(native)
    return 2 if port and port == was_port and same_size and entry.get("gpu", d.gpu) == d.gpu else 0


def _entries(gs):
    """The saved list itself, without anything damaged."""
    saved = gs.get("screen_sizes")
    good = [e for e in saved if isinstance(e, dict) and e.get("monitor") and e.get("width") and e.get("height")
            ] if isinstance(saved, list) else []
    if not isinstance(saved, list) or len(good) != len(saved):
        saved = gs["screen_sizes"] = good
    return saved


def find(gs, d, native):
    """The entry of this screen, or None when VALORANT was never set up on it."""
    best = max(_entries(gs), key=lambda e: fits(e, d, native), default=None)
    return best if best is not None and fits(best, d, native) else None


def carried(size, was_native, native, presets):
    """The size on a screen that has none yet: players as wide as on the last screen, at this screen's own height."""
    size, native = tuple(size), tuple(native)
    if was_native and tuple(was_native) == native:
        return size
    fallback = presets[1] if len(presets) > 1 else presets[0]
    if not was_native or not is_stretch_like(size, was_native):
        return fallback.width, fallback.height
    factor = (was_native[0] / was_native[1]) / (size[0] / size[1])
    near = min(presets, key=lambda p: abs(native[0] / p.width - factor))
    if abs(native[0] / near.width - factor) < 0.04:
        return near.width, near.height
    return round(native[0] / factor / 8) * 8, native[1]


def _keep(gs, entry):
    for key in FIELDS:
        entry[key] = gs.get(key)


def _describe(entry, d, native):
    """Write down what is known about the screen now. True when something changed."""
    new = {"name": d.title, "gpu": d.gpu, "native": list(native),
           "monitor": entry["monitor"] if _full(entry["monitor"]) and not _full(d.monitor) else d.monitor}
    changed = any(entry.get(k) != v for k, v in new.items())
    entry.update(new)
    return changed


def size_for(gs, d, native, presets):
    """The size VALORANT gets on this screen: its own, or what it would start with."""
    entry = find(gs, d, native)
    now = next((e for e in gs["screen_sizes"] if e.get("now")), None)
    if entry is None:
        return carried((int(gs["width"]), int(gs["height"])), now and now.get("native"), native, presets)
    source = gs if entry is now else entry
    return int(source["width"]), int(source["height"])


def follow(gs, d, native, presets):
    """VALORANT is played on screen `d` now: put that screen's size in place and keep the old screen's.
    Returns "moved" when the size in use belongs to another screen now, "saved" when only the notes changed, else ""."""
    if d is None or not native or not _monitor_parts(d.monitor)[1]:
        return ""                                       # Windows says nothing about the screen: leave the size alone
    entries, entry = _entries(gs), find(gs, d, native)
    now = next((e for e in entries if e.get("now")), None)
    if entry is not None and entry is now:
        return "saved" if _describe(entry, d, native) else ""
    if now is not None:
        _keep(gs, now)
        now.pop("now")
    if entry is None:
        entry = {"monitor": d.monitor}
        if now is None:                                 # the first start with this version: the size stays as it is
            _keep(gs, entry)
        else:
            w, h = carried((int(gs["width"]), int(gs["height"])), now.get("native"), native, presets)
            entry.update(width=w, height=h, refresh="max", stretch_test={})
    else:
        entries.remove(entry)
    _describe(entry, d, native)
    entry["now"] = True
    entries.append(entry)                               # the newest is last
    del entries[:-KEEP]
    for key in FIELDS:
        gs[key] = entry.get(key)
    gs["refresh"], gs["stretch_test"] = gs["refresh"] or "max", gs["stretch_test"] or {}
    return "moved" if now is not None else "saved"


def forget_tests(gs):
    """The scaling was put back: no screen is "tested" any more."""
    gs.pop("stretch_test", None)
    for entry in _entries(gs) if gs.get("screen_sizes") else []:
        entry["stretch_test"] = {}
