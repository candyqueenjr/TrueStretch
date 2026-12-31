"""Before every release: are GitHub's texts and the website in step with the app?

  python tools/check_docs.py        prints OK (exit 0) or every problem found (exit 1)

Checks
- the version is the same in truestretch/__init__.py and tools/version_info.txt, and has release notes (with the
  "SHA-256  {SHA}" line the release workflow fills in, and from 3.6.1 on the "Checked today" full-QA summary that
  tools/qa.py writes) and a CHANGELOG entry;
- README.md, the website, PRIVACY.md and the current release notes don't send players to places or names that no
  longer exist (the app was reorganised in 3.0: VALORANT › Stretch / Game setup / Advanced, Performance › Optimize /
  Matches / Servers / My PC, Settings);
- every screenshot the README and the website show exists;
- the website's structured data (JSON-LD) is valid JSON and its FAQ has as many questions as the visible FAQ;
- docs/sitemap.xml's lastmod isn't older than the newest release.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Old places and names -> where they are now. Add to this list whenever something moves or is renamed.
STALE = {
    "VALORANT page › Servers": "Performance › Servers",
    "VALORANT page → Servers": "Performance › Servers",
    "VALORANT page › Power": "VALORANT › Game setup",
    "VALORANT page › Aim": "VALORANT › Game setup",
    "VALORANT page › Color": "VALORANT › Game setup",
    "Servers tab": "Performance › Servers",
    "Power tab": "VALORANT › Game setup",
    "*Power* tab": "VALORANT › Game setup",
    "*Matches* page": "Performance › Matches",
    "| **Diagnostics** |": "Technical report (a button in Optimize Max)",
    "Aim tab": "VALORANT › Game setup",
    "Color tab": "VALORANT › Game setup",
    "Accounts tab": "VALORANT › Game setup",
    "Launch & tweaks tab": "VALORANT › Advanced",
    "Diagnostics tab": "the Technical report button in Optimize Max",
    "Matches page": "Performance › Matches",
    "My PC page": "Performance › My PC",
    "the Home page": "the VALORANT page",
    "Display mode in game": "(removed in 3.0: Windowed fullscreen is always used)",
    "The only network request": "the two requests listed in PRIVACY.md",
    "only network request": "the two requests listed in PRIVACY.md",
}
DOCS = ["README.md", "PRIVACY.md", "docs/index.html"]


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def main():
    problems = []

    # ---- version everywhere ----------------------------------------------------------------------------------
    m = re.search(r'VERSION = "([^"]+)"', read("truestretch/__init__.py"))
    version = m.group(1) if m else None
    if not version:
        problems.append("truestretch/__init__.py: no VERSION")
    else:
        vi = read("tools/version_info.txt")
        nums = tuple(int(x) for x in version.split("."))
        if f"filevers=({nums[0]}, {nums[1]}, {nums[2]}, 0)" not in vi or f"'{version}'" not in vi:
            problems.append(f"tools/version_info.txt doesn't say {version} everywhere")
        notes = ROOT / "release-notes" / f"{version}.md"
        if not notes.is_file():
            problems.append(f"release-notes/{version}.md is missing")
        else:
            text = notes.read_text(encoding="utf-8")
            if "SHA-256  {SHA}" not in text:
                problems.append(f"release-notes/{version}.md: the 'SHA-256  {{SHA}}' line is missing")
            if not text.startswith(f"## TrueStretch {version}"):
                problems.append(f"release-notes/{version}.md must start with '## TrueStretch {version} — …'")
            # owner's rule since 12-12: every update says what the full QA (tools/qa.py) checked that day
            if tuple(int(n) for n in re.findall(r"\d+", version)[:3]) > (3, 6, 0) and "Checked today" not in text:
                problems.append(f"release-notes/{version}.md: the '### Checked today (full QA, …)' section is missing "
                                "- run tools/qa.py and paste tests/out/qa/<date>/QA.md")
            DOCS.append(f"release-notes/{version}.md")
        if f"## [{version}]" not in read("CHANGELOG.md"):
            problems.append(f"CHANGELOG.md has no '## [{version}]' entry")

    # ---- old places and names -----------------------------------------------------------------------------------
    for rel in DOCS:
        text = read(rel)
        for old, new in STALE.items():
            if old.lower() in text.lower():
                problems.append(f"{rel}: mentions '{old}' — now: {new}")

    # ---- screenshots exist ----------------------------------------------------------------------------------------
    for rel, base in (("README.md", ROOT), ("docs/index.html", ROOT / "docs")):
        for img in sorted(set(re.findall(r'(?:src|data-full)="((?:docs/)?assets/[^"]+\.(?:png|jpg|svg|webp))"',
                                         read(rel)))):
            if not (base / img).is_file():
                problems.append(f"{rel}: picture {img} doesn't exist")

    # ---- website structured data ------------------------------------------------------------------------------------
    html = read("docs/index.html")
    blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    faq_questions = None
    for raw in blocks:
        try:
            data = json.loads(raw)
        except ValueError as exc:
            problems.append(f"docs/index.html: JSON-LD isn't valid JSON ({exc})")
            continue
        for item in data if isinstance(data, list) else data.get("@graph", [data]):
            if isinstance(item, dict) and item.get("@type") == "FAQPage":
                faq_questions = len(item.get("mainEntity", []))
    visible = len(re.findall(r'<div class="qa"', html)) or len(re.findall(r"<details[ >]", html))
    if faq_questions is not None and visible and faq_questions != visible:
        problems.append(f"docs/index.html: the FAQ shows {visible} questions but its structured data has "
                        f"{faq_questions}")

    # ---- the version the website, its structured data and llms.txt state (search and AI engines read these) ---------
    if version:
        if f'"softwareVersion": "{version}"' not in html:
            problems.append(f"docs/index.html: structured data softwareVersion isn't {version}")
        if f"Version {version}" not in html:
            problems.append(f"docs/index.html: the 'What is TrueStretch?' block doesn't say Version {version}")
        llms = ROOT / "docs" / "llms.txt"
        if llms.is_file() and f"Latest version: {version}" not in llms.read_text(encoding="utf-8"):
            problems.append(f"docs/llms.txt: 'Latest version: {version}' missing")
    for page in sorted((ROOT / "docs").glob("*/index.html")):
        rel = page.relative_to(ROOT).as_posix()
        url = f"https://truestretch.pro/{page.parent.name}/"
        if url not in read("docs/sitemap.xml"):
            problems.append(f"docs/sitemap.xml doesn't list {url}")
        text = page.read_text(encoding="utf-8")
        for old, new in STALE.items():
            if old.lower() in text.lower():
                problems.append(f"{rel}: mentions '{old}' — now: {new}")
        for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', text, re.S):
            try:
                data = json.loads(block)
            except ValueError as exc:
                problems.append(f"{rel}: JSON-LD isn't valid JSON ({exc})")
                continue
            for item in data.get("@graph", [data]) if isinstance(data, dict) else data:
                if isinstance(item, dict) and item.get("@type") == "FAQPage":
                    faq = text.split('<h2 id="faq">', 1)[-1] if '<h2 id="faq">' in text else ""
                    names = {q.get("name", "") for q in item.get("mainEntity", [])}
                    for shown in re.findall(r"<h3[^>]*>(.*?)</h3>", faq, re.S):
                        if " ".join(shown.split()) not in names:
                            problems.append(f"{rel}: FAQ question '{shown.strip()}' isn't in its structured data")

    # ---- sitemap date ----------------------------------------------------------------------------------------------
    lastmod = re.search(r"<lastmod>(\d{4}-\d\d-\d\d)</lastmod>", read("docs/sitemap.xml"))
    newest = re.search(r"^## \[[^\]]+\] — (\d{4}-\d\d-\d\d)", read("CHANGELOG.md"), re.M)
    if lastmod and newest and lastmod.group(1) < newest.group(1):
        problems.append(f"docs/sitemap.xml: lastmod {lastmod.group(1)} is older than the newest release "
                        f"({newest.group(1)})")

    # ---- channels & contacts: tools/channels.json is the single source (tools/sync_channels.py) -------------
    sys.path.insert(0, str(ROOT / "tools"))
    import sync_channels
    problems += sync_channels.file_problems(sync_channels.load(), write=False)

    # ---- the website's privacy page is generated from PRIVACY.md (tools/make_privacy_page.py) --------------
    import make_site_pages
    import seo_check
    for path, text in make_site_pages.build().items():
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            problems.append(f"{path.relative_to(ROOT).as_posix()} is out of date - run python tools/make_site_pages.py")
    problems += [f"website (search/answer engines): {p}" for p in seo_check.problems()]
    import make_privacy_page
    page = make_privacy_page.PAGE.read_text(encoding="utf-8") if make_privacy_page.PAGE.exists() else ""
    if page != make_privacy_page.render():
        problems.append("docs/privacy/index.html is out of date with PRIVACY.md - run python tools/make_privacy_page.py")
    for slug in make_privacy_page.PAGES:
        path = make_privacy_page.page_path(slug)
        if slug != "privacy" and (not path.exists() or path.read_text(encoding="utf-8") != make_privacy_page.render(slug)):
            problems.append(f"docs/{slug}/index.html is out of date - run python tools/make_privacy_page.py")

    # ---- security.txt must not expire (RFC 9116) and the web manifest must point at real icons ---------------
    import datetime
    sec = ROOT / "docs" / ".well-known" / "security.txt"
    m = re.search(r"^Expires: (\d{4}-\d\d-\d\d)", sec.read_text(encoding="utf-8"), re.M) if sec.exists() else None
    if not m:
        problems.append("docs/.well-known/security.txt is missing or has no Expires line")
    elif datetime.date.fromisoformat(m.group(1)) - datetime.date.today() < datetime.timedelta(days=30):
        problems.append(f"docs/.well-known/security.txt expires {m.group(1)} - move Expires a year ahead")
    try:
        manifest = json.loads((ROOT / "docs" / "site.webmanifest").read_text(encoding="utf-8"))
        for icon in manifest.get("icons", []):
            if not (ROOT / "docs" / icon["src"].lstrip("/")).exists():
                problems.append(f"docs/site.webmanifest: icon {icon['src']} doesn't exist")
    except (OSError, ValueError) as e:
        problems.append(f"docs/site.webmanifest: {e}")

    if problems:
        print("\n".join("PROBLEM  " + p for p in problems))
        print(f"\n{len(problems)} problem(s) — fix them before releasing")
        return 1
    print(f"OK — GitHub texts and the website match TrueStretch {version}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
