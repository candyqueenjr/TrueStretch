"""Every text a player can meet, read out of the source - so a language can't quietly miss one.

    python tools/texts.py                the texts without a Spanish line (none = the language is complete)
    python tools/texts.py --all          every text, one JSON string per line
    python tools/texts.py --unused       Spanish lines whose English text is not (or no longer) found in the source

A text with values in it is a template: f"Close {name} first." is "Close {} first.". Where the source chooses between two
endings (f"{n} match{'es' if n != 1 else ''}"), both sentences are listed, so each can be translated properly."""
import ast
import itertools
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "truestretch"
LANG = ROOT / "assets" / "lang"
MAX_FORMS = 24

# Files that never talk to a player (Windows structures, logs, the updater's own guard process).
SILENT = {"paths.py", "inifile.py", "watchdog.py", "single.py", "nvdrs.py", "support.py", "language.py", "translate.py"}
LOGGERS = {"info", "warning", "error", "exception", "debug", "critical"}
# Calls whose text arguments are never shown.
QUIET_CALLS = {"setObjectName", "setProperty", "property", "setStyleSheet", "getattr", "hasattr", "strftime", "strptime", "compile",
               "sub", "match", "fullmatch", "search", "findall", "startswith", "endswith", "encode", "decode", "WinDLL", "Struct",
               "read_text", "write_text", "open", "OpenKey", "QueryValueEx", "CreateKeyEx", "SetValueEx", "DeleteValue"}


def _forms(node):
    """Every template a string expression can become, or None when it isn't text."""
    if isinstance(node, ast.Constant):
        return [node.value] if isinstance(node.value, str) else None
    if isinstance(node, ast.IfExp):
        a, b = _forms(node.body), _forms(node.orelse)
        return None if a is None or b is None else (a + b)[:MAX_FORMS]
    if isinstance(node, ast.BoolOp):
        return None
    if isinstance(node, ast.JoinedStr):
        parts = []
        for v in node.values:
            if isinstance(v, ast.Constant):
                parts.append([v.value])
            else:
                inner = _forms(v.value) if v.format_spec is None else None
                parts.append(inner if inner else ["{}"])
        return _product(parts)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _forms(node.left), _forms(node.right)
        if left is None and right is None:
            return None
        return _product([left or ["{}"], right or ["{}"]])
    return None


def _product(parts):
    size = 1
    for p in parts:
        size *= len(p)
    if size > MAX_FORMS:                       # too many combinations: the choices become values of their own
        parts = [p if len(p) == 1 else ["{}"] for p in parts]
    return ["".join(c) for c in itertools.product(*parts)]


def is_text(t):
    """Does this look like something written for a person?"""
    bare = t.replace("{}", " ").strip()
    if not re.search(r"[A-Za-z]{2,}", bare):
        return False
    if re.search(r"^[\w.-]+\.(exe|py|json|ini|dll|log|svg|ttf|png|jpg|css|js|zip|html|bat|cmd|lnk)$", bare):
        return False
    if re.match(r"^(https?://|HKEY|HKCU|HKLM|SOFTWARE|SYSTEM\\|Software\\|\\\\|/|--|#|<svg|<path|<rect|<circle|root\\)", bare):
        return False
    if re.search(r"[A-Za-z]\\[A-Za-z]", bare) and " " not in bare:
        return False
    if re.search(r"^\s*(SELECT |Get-|Set-|Remove-|powershell|pnputil|reg add|reg delete|sc |bcdedit|fsutil|netsh|powercfg)", bare):
        return False
    if re.search(r"\b(min-width|border-|font-family|background|padding|selection-|stroke)\b.*:", bare) or "%(" in bare or "%s" in bare:
        return False
    if " " in bare:
        return bool(re.search(r"[A-Za-z]{2,} |[ ][A-Za-z]{2,}", bare))
    if "{}" in t and re.search(r"(?:^|\s)[a-z]{3,}(?:$|\s|[.,:])", bare):     # "{} good"
        return True
    return bool(re.match(r"^[A-Z][a-z]+(-[a-z]+)?[.!?…:]?$", bare) or re.match(r"^[A-Z]{3,}…?$", bare))


def texts_of(path):
    """[(line, template)] of one source file, in reading order."""
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    skip, inside, out, plurals = set(), set(), [], []
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)) and n.body:
            first = n.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                skip.add(id(first.value))
        if isinstance(n, ast.Call):
            f = n.func
            name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
            owner = getattr(getattr(f, "value", None), "id", "")
            if (name in LOGGERS and owner in ("log", "logger")) or name in QUIET_CALLS:
                for a in [*n.args, *(k.value for k in n.keywords)]:
                    for s in ast.walk(a):
                        skip.add(id(s))
            if name == "count" and len(n.args) >= 2 and isinstance(n.args[1], ast.Constant) and isinstance(n.args[1].value, str):
                word = n.args[1].value
                many = n.args[2].value if len(n.args) > 2 and isinstance(n.args[2], ast.Constant) else word + "s"
                plurals += [(n.lineno, f"1 {word}"), (n.lineno, f"{{}} {many}")]
                skip.update(id(a) for a in n.args)
        if isinstance(n, ast.Dict):
            skip.update(id(k) for k in n.keys if isinstance(k, ast.Constant) and " " not in str(k.value))
        if isinstance(n, ast.Compare):
            for c in [n.left, *n.comparators]:
                for s in [c, *(getattr(c, "elts", []))]:
                    if isinstance(s, (ast.Constant, ast.JoinedStr)):
                        skip.add(id(s))
        if isinstance(n, ast.Subscript):
            skip.add(id(n.slice))
    for n in ast.walk(tree):
        if id(n) in skip or id(n) in inside or not isinstance(n, (ast.Constant, ast.JoinedStr, ast.BinOp, ast.IfExp)):
            continue
        forms = _forms(n)
        if forms is None:
            continue
        for s in ast.walk(n):                   # the pieces of a sentence aren't texts of their own ...
            if s is not n and isinstance(s, (ast.Constant, ast.JoinedStr, ast.BinOp, ast.IfExp)):
                inside.add(id(s))
        for v in ast.walk(n):                   # ... but a text handed to a call inside {} is
            if isinstance(v, ast.FormattedValue) and _forms(v.value) is None:
                inside.difference_update(id(s) for s in ast.walk(v.value))
        out += [(n.lineno, t) for t in forms]
    return sorted([(line, t) for line, t in out if is_text(t)] + plurals)


def ignored():
    path = LANG / "same.txt"
    return set(json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()) if path.is_file() else set()


def all_texts():
    """{template: "file.py:line"}: every text, once, without the ones that stay the same in every language."""
    out, same = {}, ignored()
    for path in sorted(PACKAGE.rglob("*.py")):
        if path.name in SILENT:
            continue
        for line, t in texts_of(path):
            key = t.strip()
            if key not in same:
                out.setdefault(key, f"{path.relative_to(PACKAGE).as_posix()}:{line}")
    return out


def catalogue(code="es"):
    path = LANG / f"{code}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def missing(code="es"):
    have = catalogue(code)
    return {t: where for t, where in all_texts().items() if t not in have}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if "--all" in sys.argv:
        for t, where in all_texts().items():
            print(where, json.dumps(t, ensure_ascii=False))
    elif "--unused" in sys.argv:
        known = all_texts()                     # single words ("great", "native") are listed too: they are values in sentences
        for t in catalogue():
            if t not in known and not re.search(r" \[\w+\]$", t):
                print(json.dumps(t, ensure_ascii=False))
    else:
        left = missing()
        for t, where in left.items():
            print(where, json.dumps(t, ensure_ascii=False))
        print(f"{len(left)} texts without Spanish")
        sys.exit(1 if left else 0)
