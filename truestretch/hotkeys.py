"""TrueStretch's three global hotkeys: switch stretched/native by hand, more stretch, less stretch.

Before 2.9.0 they were always Ctrl+Alt+S / Ctrl+Alt+Up / Ctrl+Alt+Down. When another program (recording and overlay
apps like to take Ctrl+Alt+S) already held one of them, Windows refused it, TrueStretch only wrote a log line, and
five places in the window still promised keys that did nothing. Now:

- `Hotkeys.apply` registers the player's choice. On "Automatic" (the default) it falls back by itself to the next
  key set when one key of a set is taken - a set is used only when all three of its keys are free, so the keys
  always come as a matching trio.
- Fallbacks never take Ctrl+Shift by themselves: Ctrl+Shift+Up/Down select text in every editor and chat box, and
  a global hotkey would steal those keys from every other program. Players can still pick it.
- `label()` is what every text in the window shows, so hints always name the keys that actually work.

Hardware-free: the register/unregister functions are passed in (tests use fakes; the window passes user32).
"""

MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x4000
VK_UP, VK_DOWN = 0x26, 0x28
BASE_ID = 0x5453                       # WM_HOTKEY ids BASE_ID + 0..2

# (setting value, how it is written, modifier flags)
SETS = [
    ("ctrl+alt", "Ctrl+Alt", MOD_CONTROL | MOD_ALT),
    ("ctrl+alt+shift", "Ctrl+Alt+Shift", MOD_CONTROL | MOD_ALT | MOD_SHIFT),
    ("ctrl+shift", "Ctrl+Shift", MOD_CONTROL | MOD_SHIFT),
]
AUTO_ORDER = ["ctrl+alt", "ctrl+alt+shift"]          # never Ctrl+Shift without the player asking for it
CHOICES = [("auto", "Automatic")] + [(key, name) for key, name, _ in SETS]

# (action, virtual key, how the key is written)
KEYS = [("toggle", ord("S"), "S"), ("more", VK_UP, "↑"), ("less", VK_DOWN, "↓")]

_BY_KEY = {key: (name, mods) for key, name, mods in SETS}


class State:
    """What is registered right now."""

    def __init__(self, choice="auto", active="ctrl+alt", missing=(), taken=(), free=None):
        self.choice = choice           # what the player picked ("auto" or a set)
        self.active = active           # the set in use (also when some of its keys are missing)
        self.missing = tuple(missing)  # actions of `active` that another program holds
        self.taken = tuple(taken)      # sets tried first and skipped because a key was taken
        self.free = free               # {set: actions another program holds} once asked (Hotkeys.look), else None

    @property
    def ok(self):
        return not self.missing

    @property
    def fell_back(self):
        return bool(self.taken) and self.ok

    def label(self, action):
        name = _BY_KEY.get(self.active, _BY_KEY["ctrl+alt"])[0]
        return f"{name}+" + next(k for a, _, k in KEYS if a == action)

    def summary(self):
        """One plain sentence for Settings and the start-up note."""
        keys = (f"{self.label('toggle')} switches stretched / native by hand, {self.label('more')} and "
                f"{self.label('less')} give more or less stretch.")
        if self.missing:
            gone = ", ".join(self.label(a) for a in self.missing)
            free = [_BY_KEY[key][0] for key, held in (self.free or {}).items() if not held and key != self.active]
            pick = f"Free right now: {' and '.join(free)}." if free else "Pick other keys here."
            return (f"Another program already uses {gone}, so {'it' if len(self.missing) == 1 else 'they'} "
                    f"won't work. {pick} Stretching in matches works without hotkeys.")
        if self.fell_back:
            names = " and ".join(_BY_KEY[t][0] for t in self.taken)
            return f"{names} {'is' if len(self.taken) == 1 else 'are'} already used by another program, so " \
                   f"TrueStretch picked these: {keys}"
        return keys


_current = State()


def current():
    return _current


def label(action):
    """The keys for 'toggle' / 'more' / 'less' as the window should name them, e.g. 'Ctrl+Alt+S'."""
    return _current.label(action)


def set_name(key):
    """'ctrl+alt+shift' -> 'Ctrl+Alt+Shift'."""
    return _BY_KEY.get(key, _BY_KEY["ctrl+alt"])[0]


def order(choice):
    return AUTO_ORDER if choice not in _BY_KEY else [choice]


class Hotkeys:
    def __init__(self, register, unregister):
        self._register = register          # register(hwnd, id, mods, vk) -> bool
        self._unregister = unregister      # unregister(hwnd, id)
        self._held = []                    # (hwnd, id) registered by us

    def release(self):
        for hwnd, hid in self._held:
            try:
                self._unregister(hwnd, hid)
            except Exception:
                pass
        self._held = []

    def _try(self, hwnd, mods):
        got, missing = [], []
        for i, (action, vk, _) in enumerate(KEYS):
            if self._register(hwnd, BASE_ID + i, mods | MOD_NOREPEAT, vk):
                got.append((hwnd, BASE_ID + i))
            else:
                missing.append(action)
        return got, missing

    def apply(self, hwnd, choice="auto"):
        """Register the first set in `order(choice)` whose three keys are all free. If none is, keep the first
        set with as many of its keys as possible and report the rest. Returns (and remembers) the State."""
        global _current
        self.release()
        candidates = order(choice)
        taken = []
        best = None
        for key in candidates:
            got, missing = self._try(hwnd, _BY_KEY[key][1])
            if not missing:
                self._held = got
                _current = State(choice, key, (), taken)
                return _current
            if best is None:
                best = (key, missing)
            for h, hid in got:                     # half a set is confusing: give it back and try the next
                self._unregister(h, hid)
            taken.append(key)
        key, _ = best
        free = self._look(hwnd)
        got, missing = self._try(hwnd, _BY_KEY[key][1])
        self._held = got
        _current = State(choice, key, missing, (), free)
        return _current

    def _look(self, hwnd):
        """{set: actions of it another program holds}, asked by taking each key for a moment (nothing of ours is held)."""
        found = {}
        for key, _name, mods in SETS:
            got, missing = self._try(hwnd, mods)
            for h, hid in got:
                self._unregister(h, hid)
            found[key] = tuple(missing)
        return found

    def look(self, hwnd):
        """The same while our own keys are in use: they are given back for a moment and taken again."""
        self.release()
        free = self._look(hwnd)
        state = self.apply(hwnd, _current.choice)
        state.free = free
        return state


def which(wparam):
    """WM_HOTKEY wParam -> 'toggle' / 'more' / 'less', or None for someone else's id."""
    i = wparam - BASE_ID
    return KEYS[i][0] if 0 <= i < len(KEYS) else None
