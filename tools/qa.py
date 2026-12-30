"""Daily full QA: every file, every flow, every screen - and how many code lines the tests really run.

    python tools/qa.py              everything (VALORANT must be closed: tests and screenshots build an Engine)
    python tools/qa.py --no-shots   skip the screenshots of every screen

Steps (each one is listed in the summary, nothing is skipped silently):
  1. Inventory  - every .py file and folder in truestretch/, tools/, tests/ and main.py, with line counts.
  2. Syntax     - every file compiles.
  3. Lint       - pyflakes on every file (unused names, undefined names, broken imports).
  4. Imports    - every truestretch module imports on its own (catches import-time crashes).
  5. Tests      - every test of tests/run_all.py (all flows: welcome, Play, stretch, Optimize, undo, update,
                  settings...), each run under `coverage` when it's installed, counting every PASS/FAIL check.
                  Test files that aren't in run_all are listed (only test_guard.py is left out on purpose).
  6. Coverage   - which lines of truestretch/ the tests ran: total, every file, the least-covered files.
  7. Docs       - tools/check_docs.py, plus every local link and image in docs/*.html exists.
  8. Screens    - tests/shots3.py: every page, tab and dialog in dark and light at three window sizes. The person
                  or job running QA must LOOK at them (cut text, overlaps, empty cards, wrong colours).

Writes tests/out/qa/<date>/QA.md (the summary, ready to paste into a release note's "Checked today" section),
qa.json (numbers) and the screenshots. Exit code 0 only when every step passed.
"""
import ast
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
sys.path.insert(0, str(ROOT / "tests"))
import run_all                                                   # noqa: E402  (the one list of tests)

OUT = ROOT / "tests" / "out" / "qa" / date.today().isoformat()
LEFT_OUT_ON_PURPOSE = {"test_guard.py": "stretches the real screen and starts a real watchdog"}
ENV = {**os.environ, "PYTHONIOENCODING": "utf-8"}
# These change something real for a moment (screen, power mode, colour, Windows settings) or are timed against it: one
# after the other, before the rest. The others only read or use fakes, each with its own APPDATA: four at a time.
ALONE = {n for n in run_all.SOURCE if n not in run_all.CI and n != "test_ui.py"} | {
    "test_playmode.py", "test_gamecolor.py", "test_leftover.py", "test_powerplan.py", "test_readcache.py"}
SIDE_BY_SIDE = 4
PICTURES_SIDE_BY_SIDE = 6         # they only draw, nothing in them is timed


def code_files():
    files = sorted((ROOT / "truestretch").rglob("*.py")) + sorted((ROOT / "tools").glob("*.py")) + \
        sorted((ROOT / "tests").glob("*.py")) + [ROOT / "main.py"]
    return [f for f in files if "__pycache__" not in f.parts]


def rel(p):
    return Path(p).resolve().relative_to(ROOT).as_posix()


def step_inventory(files):
    lines = {rel(f): len(f.read_text("utf-8", "replace").splitlines()) for f in files}
    folders = sorted({rel(f.parent) for f in files})
    return {"files": len(files), "lines": sum(lines.values()), "folders": folders,
            "app_files": sum(1 for k in lines if k.startswith("truestretch/")),
            "app_lines": sum(v for k, v in lines.items() if k.startswith("truestretch/"))}


def step_syntax(files):
    bad = []
    for f in files:
        try:
            ast.parse(f.read_text("utf-8-sig"), str(f))   # utf-8-sig: Python itself accepts a BOM
        except (SyntaxError, UnicodeDecodeError) as exc:
            bad.append(f"{rel(f)}: {exc}")
    return {"ok": not bad, "problems": bad}


def step_lint():
    proc = subprocess.run([PY, "-m", "pyflakes", "truestretch", "main.py", "tools", "tests"], cwd=ROOT,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=ENV)
    problems = [line for line in (proc.stdout + proc.stderr).splitlines() if line.strip()]
    return {"ok": not problems, "problems": problems[:40]}


def step_imports():
    code = ("import importlib, pkgutil, sys, truestretch\n"
            "bad = []\n"
            "for m in pkgutil.walk_packages(truestretch.__path__, 'truestretch.'):\n"
            "    try:\n"
            "        importlib.import_module(m.name)\n"
            "    except Exception as exc:\n"
            "        bad.append(f'{m.name}: {type(exc).__name__}: {exc}')\n"
            "print('\\n'.join(bad) if bad else 'OK')\n")
    env = {**ENV, "APPDATA": tempfile.mkdtemp(prefix="ts-qa-imports-"), "QT_QPA_PLATFORM": "offscreen"}
    proc = subprocess.run([PY, "-c", code], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, timeout=300)
    out = proc.stdout.strip()
    problems = [] if out == "OK" and proc.returncode == 0 else (out or proc.stderr).splitlines()[-20:]
    return {"ok": not problems, "problems": problems}


def _have_coverage():
    return subprocess.run([PY, "-c", "import coverage"], capture_output=True).returncode == 0


def step_tests(with_coverage):
    names = list(run_all.SOURCE)
    on_disk = sorted(p.name for p in (ROOT / "tests").glob("test_*.py"))
    not_listed = [n for n in on_disk if n not in names and n not in LEFT_OUT_ON_PURPOSE]
    cov_dir = OUT / "coverage"
    cov_dir.mkdir(parents=True, exist_ok=True)

    def run_one(name):
        cmd = ([PY, "-m", "coverage", "run", "-p", f"--rcfile={cov_dir / 'rc'}", str(ROOT / "tests" / name)]
               if with_coverage else [PY, str(ROOT / "tests" / name)])
        start = time.time()
        proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              env={**ENV, "COVERAGE_FILE": str(cov_dir / ".coverage")}, timeout=1200)
        out = proc.stdout + proc.stderr
        passed = sum(1 for line in out.splitlines() if line.startswith("PASS"))
        failed = [line for line in out.splitlines() if line.startswith("FAIL")]
        ok = proc.returncode == 0 and any(m in out for m in run_all.PASS_MARKERS) and "FAILED" not in out
        # tracebacks in the output of a PASSING test are failures the test causes on purpose (logged, then handled)
        detail = failed[:6] if ok else (failed + [line for line in out.splitlines() if "Error" in line])[:6] \
            or out.splitlines()[-6:]
        print(f"  {'PASS' if ok else 'FAIL'}  {name}  ({passed} checks)", flush=True)
        return {"test": name, "ok": ok, "checks": passed, "failed": len(failed), "seconds": round(time.time() - start),
                "fails": detail}

    done = {n: run_one(n) for n in names if n in ALONE}
    rest = sorted((n for n in names if n not in ALONE), key=lambda n: n != "test_ui.py")       # the longest one first
    with ThreadPoolExecutor(SIDE_BY_SIDE) as pool:
        done.update(zip(rest, pool.map(run_one, rest)))
    results = [done[n] for n in names]
    return {"ok": all(r["ok"] for r in results) and not not_listed, "results": results,
            "checks": sum(r["checks"] for r in results), "failed_checks": sum(r["failed"] for r in results), "not_in_run_all": not_listed, "left_out": LEFT_OUT_ON_PURPOSE}


def step_coverage():
    cov_dir = OUT / "coverage"
    env = {**ENV, "COVERAGE_FILE": str(cov_dir / ".coverage")}
    subprocess.run([PY, "-m", "coverage", "combine", "-q", str(cov_dir)], cwd=ROOT, env=env, capture_output=True)
    js = cov_dir / "coverage.json"
    subprocess.run([PY, "-m", "coverage", "json", "-q", "-o", str(js), "--include=truestretch/*"], cwd=ROOT,
                   env=env, capture_output=True)
    if not js.is_file():
        return {"ok": False, "problems": ["coverage produced no data"]}
    data = json.loads(js.read_text("utf-8"))
    files = {Path(k).as_posix().split("truestretch/", 1)[-1]: v["summary"] for k, v in data["files"].items()}
    per_file = sorted(((name, round(s["percent_covered"]), s["num_statements"], s["missing_lines"])
                       for name, s in files.items()), key=lambda x: (x[1], -x[2]))   # least covered, biggest first
    total = data["totals"]
    # every app file must show up: a file the tests never even import has 0 %
    measured = set(files)
    for f in (ROOT / "truestretch").rglob("*.py"):
        name = f.relative_to(ROOT / "truestretch").as_posix()
        if "__pycache__" not in f.parts and name not in measured and f.stat().st_size:
            per_file.insert(0, (name, 0, None, None))
    return {"ok": True, "percent": round(total["percent_covered"], 1), "statements": total["num_statements"],
            "covered": total["covered_lines"], "files": per_file}


def step_docs():
    proc = subprocess.run([PY, str(ROOT / "tools" / "check_docs.py")], cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=ENV)
    problems = [line for line in proc.stdout.splitlines() if line.startswith("PROBLEM")]
    # The release note can't hold today's "Checked today" before this run has written it: that one problem is
    # waited for (check_docs still refuses the release until QA.md is pasted in), everything else fails the step.
    waiting = [p for p in problems if "'### Checked today" in p]
    problems = [p for p in problems if p not in waiting]
    if proc.returncode and not problems and not waiting:
        problems = (proc.stdout + proc.stderr).splitlines()[-5:]
    pages = sorted((ROOT / "docs").rglob("*.html"))
    links = 0
    for page in pages:
        for ref in re.findall(r'(?:href|src)="([^"#?]+)', page.read_text("utf-8")):
            if re.match(r"^(https?:|mailto:|data:|//)", ref):
                continue
            links += 1
            # root-relative links (the 404 page is served at any address, so it must use them) start at docs/
            target = (ROOT / "docs" / ref.lstrip("/")) if ref.startswith("/") else (page.parent / ref)
            if ref.endswith("/"):
                target = target / "index.html"
            if not target.exists():
                problems.append(f"{rel(page)}: broken local link {ref}")
    return {"ok": not problems, "problems": problems, "pages": len(pages), "local_links": links,
            "waiting": waiting}


def step_screens():
    shots = OUT / "screens"
    shots.mkdir(parents=True, exist_ok=True)
    for old in shots.glob("*.png"):
        old.unlink()                    # an earlier run of today: its pictures must not hide a page that failed now
    source = (ROOT / "tests" / "shots3.py").read_text("utf-8")
    pages = ast.literal_eval(re.search(r"^ALL_PAGES = (\(.*?\))$", source, re.S | re.M)[1]).split(",")
    thirds = [pages[::3], pages[1::3], pages[2::3]]

    spanish = shots / "es"                                   # Spanish words are longer: the smallest window shows what is cut
    spanish.mkdir(exist_ok=True)
    for old in spanish.glob("*"):
        old.unlink()

    def shoot(job):
        theme, part = job
        env = {**ENV, "SHOT_THEMES": theme, "SHOT_PREFIX": "1", "SHOT_PAGES": ",".join(part), "SHOT_OUT": str(shots)}
        if theme == "es":
            env.update(SHOT_LANG="es", SHOT_THEMES="dark", SHOT_SIZES="900x620", SHOT_OUT=str(spanish))
        proc = subprocess.run([PY, str(ROOT / "tests" / "shots3.py")], cwd=ROOT, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", env=env, timeout=2400)
        return [] if proc.returncode == 0 else (proc.stdout + proc.stderr).splitlines()[-8:]

    with ThreadPoolExecutor(PICTURES_SIDE_BY_SIDE) as pool:
        problems = sum(pool.map(shoot, [(t, p) for t in ("dark", "light", "es") for p in thirds]), [])
    pngs = sorted(shots.glob("*.png"))
    for page in pages:                                       # every page in both themes, or the step fails
        for theme in ("dark", "light"):
            if not any(p.name.startswith(f"{theme}-{page.replace(':', '-')}") for p in pngs):
                problems.append(f"no {theme} picture of {page}")
        if not any(p.name.startswith(f"dark-{page.replace(':', '-')}") for p in spanish.glob("*.png")):
            problems.append(f"no Spanish picture of {page}")
    pngs += sorted(spanish.glob("*.png"))
    return {"ok": not problems and bool(pngs), "count": len(pngs), "folder": str(shots), "problems": problems}


def summary(r):
    inv, t = r["inventory"], r["tests"]
    mark = (lambda s: "✅" if s.get("ok") else ("➖" if s.get("skipped") else "❌"))
    lines = [f"### Checked today (full QA, {date.today().isoformat()})", ""]
    lines.append(f"- {mark(r['syntax'])} **Every code file:** {inv['files']} files in {len(inv['folders'])} folders, "
                 f"{inv['lines']:,} lines — all compile" + ("" if r["syntax"]["ok"] else " (problems below)"))
    lines.append(f"- {mark(r['lint'])} **Lint (pyflakes) on every file:** "
                 + ("no problems" if r["lint"]["ok"] else f"{len(r['lint']['problems'])} problem(s)"))
    lines.append(f"- {mark(r['imports'])} **Every app module imports on its own:** "
                 + ("yes" if r["imports"]["ok"] else f"{len(r['imports']['problems'])} failed"))
    ok_tests = sum(1 for x in t["results"] if x["ok"])
    lines.append(f"- {mark(t)} **Every flow tested:** {ok_tests}/{len(t['results'])} test files, "
                 f"{t['checks']:,} checks passed, {t['failed_checks']} failed"
                 + (f"; not in the suite yet: {', '.join(t['not_in_run_all'])}" if t["not_in_run_all"] else ""))
    c = r.get("coverage")
    if c and c.get("ok"):
        low = [f"{n} {p} %" for n, p, *_ in c["files"][:5]]
        lines.append(f"- ✅ **Code lines the tests run:** {c['percent']} % of the app "
                     f"({c['covered']:,} of {c['statements']:,} statements). Least covered: {', '.join(low)}")
    else:
        lines.append("- ➖ **Code lines the tests run:** not measured (coverage isn't installed)")
    d = r["docs"]
    lines.append(f"- {mark(d)} **Website, README, docs:** check_docs + {d['local_links']} local links on "
                 f"{d['pages']} pages" + ("" if d["ok"] else f" — {len(d['problems'])} problem(s)"))
    s = r.get("screens", {"skipped": True})
    lines.append(f"- {mark(s)} **Every screen:** " + (f"{s['count']} screenshots (every page, tab and dialog; dark "
                 f"and light; 3 window sizes) — looked at one by one" if s.get("count") else "not taken today"))
    problems = [p for k in ("syntax", "lint", "imports", "docs") for p in r[k].get("problems", [])]
    problems += [f"{x['test']}: {f}" for x in t["results"] if not x["ok"] for f in x["fails"]]
    if problems:
        lines += ["", "Problems:"] + [f"- {p}" for p in problems[:30]]
    return "\n".join(lines)


def main():
    for stream in (sys.stdout, sys.stderr):      # a console that isn't UTF-8 ended a green run with an error
        stream.reconfigure(encoding="utf-8", errors="replace")
    if run_all.valorant_running():
        print("VALORANT is running - close it first (tests and screenshots change display and game settings).")
        return 2
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "coverage").mkdir(exist_ok=True)
    (OUT / "coverage" / "rc").write_text("[run]\nsource = truestretch\nbranch = False\n", encoding="utf-8")
    for old in (OUT / "coverage").glob(".coverage*"):
        old.unlink()
    files = code_files()
    r = {}
    print("1/8 inventory", flush=True)
    r["inventory"] = step_inventory(files)
    print("2/8 syntax", flush=True)
    r["syntax"] = step_syntax(files)
    print("3/8 lint", flush=True)
    r["lint"] = step_lint()
    print("4/8 imports", flush=True)
    r["imports"] = step_imports()
    cov = _have_coverage()
    print(f"5/8 tests{' under coverage' if cov else ''}", flush=True)
    r["tests"] = step_tests(cov)
    print("6/8 coverage", flush=True)
    r["coverage"] = step_coverage() if cov else {"ok": False, "skipped": True}
    print("7/8 docs", flush=True)
    r["docs"] = step_docs()
    if "--no-shots" not in sys.argv:
        print("8/8 screenshots of every screen", flush=True)
        r["screens"] = step_screens()
    text = summary(r)
    (OUT / "QA.md").write_text(text + "\n", encoding="utf-8")
    (OUT / "qa.json").write_text(json.dumps(r, indent=1, default=str), encoding="utf-8")
    print("\n" + text + f"\n\nSaved: {OUT / 'QA.md'}")
    steps = [r[k] for k in ("syntax", "lint", "imports", "tests", "docs")] + ([r["screens"]] if "screens" in r else [])
    return 0 if all(s["ok"] for s in steps) else 1


if __name__ == "__main__":
    sys.exit(main())
