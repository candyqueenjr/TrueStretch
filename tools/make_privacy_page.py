"""Build the legal pages from their Markdown sources, so the two never drift:
docs/privacy/index.html from PRIVACY.md and docs/terms/index.html from TERMS.md.

    python tools/make_privacy_page.py           write the pages
    python tools/make_privacy_page.py --check   exit 1 if a page is out of date (check_docs runs this)
"""
import html
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SOURCE = ROOT / "PRIVACY.md"
PAGE = ROOT / "docs" / "privacy" / "index.html"
SITE = "https://truestretch.pro/"
# slug: (source, <title>, og:title, label, h1)
PAGES = {
    "privacy": (SOURCE, "TrueStretch Privacy: No Account, No Telemetry, No Ads", "TrueStretch privacy", "Privacy", "Privacy"),
    "terms": (ROOT / "TERMS.md", "TrueStretch Terms of Service: Free, Open Source, As Is", "TrueStretch terms of service",
              "Terms", "Terms of Service"),
}


def inline(text):
    out = html.escape(text, quote=False)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    out = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", out)
    out = re.sub(r"(?<![*\w])\*([^*\s][^*]*)\*(?!\*)", r"<i>\1</i>", out)
    return re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", r'<a href="\2">\1</a>', out)


def body(md):
    lines, blocks, para, items, kind = md.splitlines(), [], [], [], None

    def flush():
        nonlocal para, items, kind
        if para:
            blocks.append("      <p>" + inline(" ".join(para)) + "</p>")
        if items:
            tag = "ol" if kind == "ol" else "ul"
            blocks.append(f"      <{tag}>\n" + "\n".join(f"        <li>{inline(i)}</li>" for i in items) + f"\n      </{tag}>")
        para, items, kind = [], [], None

    for line in lines[1:]:  # line 0 is the "# Privacy" title
        s = line.strip()
        m_ol, m_ul = re.match(r"\d+\.\s+(.*)", s), re.match(r"-\s+(.*)", s)
        if not s:
            flush()
        elif s.startswith("## "):
            flush()
            title = s[3:]
            blocks.append(f'      <h2 id="{re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")}">{inline(title)}</h2>')
        elif m_ol or m_ul:
            new = "ol" if m_ol else "ul"
            if para or (kind and kind != new):
                flush()
            kind = new
            items.append((m_ol or m_ul).group(1))
        elif items and line.startswith("  "):
            items[-1] += " " + s
        else:
            if items:
                flush()
            para.append(s)
    flush()
    return "\n".join(blocks)


def render(slug="privacy"):
    source, title, og_title, label, h1 = PAGES[slug]
    md = source.read_text(encoding="utf-8")
    intro = next(l for l in md.splitlines()[1:] if l.strip())
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{html.escape(intro)}">
<link rel="canonical" href="{SITE}{slug}/">
<meta property="og:title" content="{og_title}">
<meta property="og:description" content="{html.escape(intro)}">
<meta property="og:url" content="{SITE}{slug}/">
<meta property="og:type" content="article">
<meta property="og:image" content="{SITE}assets/banner.png">
<meta name="theme-color" content="#0f1923">
<link rel="icon" type="image/png" href="../assets/favicon.png">
<link rel="icon" type="image/svg+xml" href="../assets/logo.svg">
<link rel="apple-touch-icon" href="../assets/apple-touch-icon.png">
<link rel="manifest" href="../site.webmanifest">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Barlow:wght@400;500;600&family=Barlow+Condensed:wght@600;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="../assets/site.css">
</head>
<body>
<!-- generated from {source.name} by tools/make_privacy_page.py - edit {source.name}, not this file -->
<a class="skip" href="#main">Skip to content</a>
<header class="nav">
  <div class="wrap">
    <a class="brand" href="../"><img src="../assets/logo.png" alt="" width="30" height="30">TrueStretch</a>
    <nav class="nav-links" aria-label="Main">
      <a href="../#features">Features</a><a href="../#optimize">Optimize Max</a><a href="../#faq">FAQ</a><a href="../valorant-true-stretched/">Guide</a><a href="../valorant-black-bars-fix/">Black bars</a>
      <a href="https://github.com/candyqueenjr/TrueStretch">GitHub</a>
    </nav>
    <a class="btn btn-red btn-sm" href="https://github.com/candyqueenjr/TrueStretch/releases/latest/download/TrueStretch.exe"><span class="face">Download</span></a>
  </div>
</header>

<main id="main" class="guide">
  <div class="wrap">
    <article>
      <p class="label"><span class="sq"></span>// {label}</p>
      <h1>{h1}</h1>
      <p class="tldr">{inline(intro)}</p>
{body(md.replace(intro, "", 1))}
    </article>
  </div>
</main>

<footer class="foot">
  <div class="wrap">
    <p class="legal">TrueStretch is free and open source under the GNU GPL v3, made by <a href="https://github.com/candyqueenjr">candyqueenjr</a>. <a href="../">Home</a> · <a href="https://github.com/candyqueenjr/TrueStretch">Source code</a> · {legal_links(slug)}</p>
    <p class="legal">TrueStretch isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games, VALORANT, and all associated properties are trademarks or registered trademarks of Riot Games, Inc.</p>
  </div>
</footer>
</body>
</html>
"""


def legal_links(slug):
    return " · ".join(f'<a href="./" aria-current="page">{PAGES[s][3]}</a>' if s == slug else f'<a href="../{s}/">{PAGES[s][3]}</a>'
                      for s in PAGES)


def page_path(slug):
    return ROOT / "docs" / slug / "index.html"


def main(argv):
    bad = 0
    for slug, (source, *_rest) in PAGES.items():
        page, path = render(slug), page_path(slug)
        current = path.read_text(encoding="utf-8") if path.exists() else ""
        if "--check" in argv:
            if current != page:
                print(f"docs/{slug}/index.html is out of date with {source.name} - run python tools/make_privacy_page.py")
                bad = 1
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(page, encoding="utf-8", newline="\n")
        print(f"wrote docs/{slug}/index.html")
    if "--check" in argv and not bad:
        print("OK - legal pages match PRIVACY.md and TERMS.md")
    return bad


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
