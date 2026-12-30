"""The app in the player's language.

The source stays English. A language is one file, assets/lang/<code>.json: {English text: the same text in that language}. A text
with values in it is a template on both sides ("Close {} first." -> "Cierra {} primero."); {1}, {2} ... change the order.

`tr` is asked where a text reaches the screen (ui/translate.py), so the engine, the log, the support file and the reports stay
English for everyone. A text nobody translated stays English; nothing here can raise."""

import html
import json
import re
from functools import lru_cache

from .paths import log, resource_path

LANGUAGES = {"en": "English", "es": "Español"}
_WINDOWS = {0x0A: "es"}                 # Windows' primary language number -> ours

_code = "en"
_book = None                            # the open Book, or None while English
unknown = None                          # tests: a set that collects the texts without a translation


class Done(str):
    """A text that is already in the player's language: asked again, it stays as it is."""


def windows_language():
    """The language Windows itself is shown in, when TrueStretch has it; else English."""
    try:
        import ctypes
        return _WINDOWS.get(ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF, "en")
    except (AttributeError, OSError):
        return "en"


def resolve(choice):
    """'auto', or a language code from the settings -> the language to show."""
    return choice if choice in LANGUAGES else windows_language()


def code():
    return _code


def use(choice):
    """Switch to a language ('auto', 'en', 'es'). A file that can't be read leaves the app in English. Returns the code."""
    global _code, _book
    want, book = resolve(choice), None
    if want != "en":
        try:
            folder = resource_path("assets/lang")
            book = Book(json.loads((folder / f"{want}.json").read_text(encoding="utf-8")))
        except (OSError, ValueError, AttributeError) as exc:
            log.warning("Language %s couldn't be opened, staying in English: %s", want, exc)
            want = "en"
    _code, _book = want, book
    return want


def tr(text, where=""):
    """The text in the player's language. `where` when one English word needs two: "Light" is a stretch and a theme ("Light [theme]")."""
    if _book is None or not text or not isinstance(text, str) or isinstance(text, Done):
        return text
    if where and f"{text} [{where}]" in _book.exact:
        return Done(_book.exact[f"{text} [{where}]"])
    return Done(_book.get(str(text))[0])


_VALUE = re.compile(r"\{(\d*)\}")
_LETTERS = re.compile(r"[A-Za-z]{2}")
_LINES = (re.compile(r"(\n+)"), re.compile(r"(\s+·\s+|\s{2,})"))      # lines and dotted parts: a name in between stays a name
_SENTENCES = re.compile(r"(?:(?<=[.!?…])|(?<=…\.))(\s+)")
_INSIDE = (re.compile(r"( — )"), re.compile(r"(: )"), re.compile(r"(, | \+ | / | → )"))
_HTML = re.compile(r"<p>(.*)</p>", re.S)
_ENGLISH = re.compile(r"\b(the|your|you|is|are|with|and|of|for|not|from|this|that|when|it|to|in|on|off)\b", re.I)
_UNITS = {"min", "ms", "cm", "s", "h", "am", "pm", "x"}
_MONTHS = dict(zip("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(),
                   "ene feb mar abr may jun jul ago sep oct nov dic".split()))
_MONTHS_LONG = dict(zip("January February March April May June July August September October November December".split(),
                        "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()))
_SHORT_DATE = re.compile(rf"\b(\d{{1,2}}) ({'|'.join(_MONTHS)})\b")
_LONG_DATE = re.compile(rf"^({'|'.join(_MONTHS_LONG)}) (\d{{4}})$")


def is_name(text):
    """Something nobody translates: a monitor, a program, a key, a folder, "144 Hz" - no word of a sentence in it."""
    if re.match(r"[A-Za-z]:\\", text):
        return True
    words = re.findall(r"[^\s()·,|]+", text)
    return len(words) <= 8 and all(not w[0].islower() or w in _UNITS or not w.isalpha() for w in words)


class Book:
    """One language: exact texts, and sentences with values in them."""

    def __init__(self, texts):
        self.exact, self.fold, self.templates, self.made = {}, {}, [], set()
        for english, own in list(texts.items()):            # a part that is shown behind a dot is also met without it
            if english.startswith("·") and own.startswith("·"):
                texts = {**texts, english.lstrip("· "): own.lstrip("· ")}
        for english, own in texts.items():
            if _VALUE.search(english):
                pattern = "(.*?)".join(re.escape(p) for p in _VALUE.split(english)[::2])
                fixed = sum(c.isalpha() for c in _VALUE.sub("", english))
                self.templates.append((fixed, len(english), re.compile(pattern, re.S), re.compile(pattern, re.S | re.I), own))
            else:
                self.exact[english] = own
                self.fold.setdefault(english.casefold(), own)
        for english, own in list(self.exact.items()):       # "Power mode (plugged in)" is shown as "Power mode" in lists
            short, _, rest = english.partition(" (")
            if rest.endswith(")") and short not in self.exact:
                self.exact[short] = own.partition(" (")[0]
                self.fold.setdefault(short.casefold(), self.exact[short])
        self.templates.sort(key=lambda t: (-t[0], -t[1]))   # the most exact sentence first
        self.get = lru_cache(maxsize=8192)(self._get)

    def _get(self, text):
        """(translation, whether all of it is known)."""
        if text in self.made:                               # ours already, handed on by a widget
            return text, True
        out, known = self._look(text, 0)
        if not known and unknown is not None and (out == text or _ENGLISH.search(out)):
            unknown.add(text)
        self.made.add(out)
        return out, known

    def _look(self, text, depth):
        core = text.strip()
        if not _LETTERS.search(core):
            return text, True
        if core.startswith("// "):                          # the small line above a page title
            out, known = self._look(core[3:], depth)
            return "// " + out, known
        if core != text:
            out, known = self._look(core, depth)
            start = text.index(core)
            return text[:start] + out + text[start + len(core):], known
        found = self._word(text)
        if found is not None:
            return found, True
        if depth > 5:
            return text, is_name(text)
        page = _HTML.fullmatch(text)
        if page:
            out, known = self._look(html.unescape(page[1].replace("<br>", "\n")), depth + 1)
            return "<p>" + html.escape(out).replace("\n", "<br>") + "</p>", known
        whole = self._template(text, depth)
        if whole and whole[1]:
            return whole
        split = self._split(text, depth)
        if split and split[1]:
            return split[:2]
        if text[-1] in ".…:!" and len(text) > 3:            # a title with a full stop behind it
            out, known = self._look(text[:-1], depth + 1)
            if known and out != text[:-1]:
                return out + text[-1], True
        if whole:                                           # the sentence is known, a value in it isn't
            return whole
        return split[:2] if split and split[2] else (text, is_name(text))

    def _word(self, text):
        """An exact text, also when the app shows it in capitals or in small letters."""
        own = self.exact.get(text)
        if own is not None:
            return own
        if text.isupper() or text.islower():
            own = self.fold.get(text.casefold())
            if own is not None:
                return own.upper() if text.isupper() else own[:1].lower() + own[1:]
        own = self.exact.get(text[:1].lower() + text[1:])
        if own is not None:
            return own[:1].upper() + own[1:]
        if text[-1] in "….:!" and len(text) > 3:            # "Turning monitor drivers off" + "…"
            own = self._word(text[:-1])
            if own is not None:
                return own + text[-1]
        m = _LONG_DATE.match(text)
        if m:
            return f"{_MONTHS_LONG[m[1]]} de {m[2]}"
        if _SHORT_DATE.search(text):
            own = _SHORT_DATE.sub(lambda d: f"{d[1]} {_MONTHS[d[2]]}", text)
            return own if not _LETTERS.search(re.sub("|".join(_MONTHS.values()), "", own)) else None
        return None

    def _template(self, text, depth):
        """(translation, all values known) of the closest sentence with values, or None."""
        capitals, first = text.isupper(), None
        for fixed, _, exact, loose, own in self.templates:
            if fixed < 2:
                break
            m = (loose if capitals else exact).fullmatch(text)
            if not m:
                continue
            found = [self._look(v, depth + 1) if v else (v, True) for v in m.groups()]
            values, turn = [v for v, _ in found], iter(range(len(found)))
            out = _VALUE.sub(lambda s: values[int(s[1])] if s[1] else values[next(turn)], own)
            out = out.upper() if capitals else out
            if all(known for _, known in found):
                return out, True
            first = first or (out, False)
        return first

    def _sentences(self, parts, at, depth, tried):
        if at >= len(parts):
            return ""
        if at not in tried:
            tried[at] = None
            for end in range(len(parts), at, -2):
                if end - at == len(parts):
                    continue
                piece, known = self._look("".join(parts[at:end]), depth + 1)
                rest = self._sentences(parts, end + 1, depth, tried) if known else None
                if rest is not None:
                    tried[at] = piece + "".join(parts[end:end + 1]) + rest
                    break
        return tried[at]

    def _split(self, text, depth):
        """Several texts in one: (translation, all known, anything known), or None."""
        for rule in _LINES:
            parts = rule.split(text)
            if len(parts) > 1:
                found = [self._look(p, depth + 1) if i % 2 == 0 else (p, True) for i, p in enumerate(parts)]
                return ("".join(p for p, _ in found), all(k for _, k in found),
                        any(p != parts[i] for i, (p, _) in enumerate(found)))
        parts = _SENTENCES.split(text)
        if 1 < len(parts) < 40:                             # the longest run of sentences that is one text of ours, and on
            out = self._sentences(parts, 0, depth, {})
            return (out, True, True) if out is not None else None       # never half a paragraph in each language
        for rule in _INSIDE:
            parts = rule.split(text)
            if len(parts) > 1:
                found = [self._look(p, depth + 1) if i % 2 == 0 else (p, True) for i, p in enumerate(parts)]
                if all(k for _, k in found):
                    return "".join(p for p, _ in found), True, True
        return None
