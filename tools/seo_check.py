"""Search / answer-engine checks for https://truestretch.pro/ (check_docs runs this; it can also run on its own).

    python tools/seo_check.py      prints OK (exit 0) or every problem (exit 1)

For every page in docs/ (except 404.html):
- it is in docs/sitemap.xml and linked from docs/llms.txt, and its sitemap lastmod isn't older than its dateModified;
- one <title> (25-70 characters), a meta description (70-165), html lang, a canonical URL equal to its sitemap URL,
  og:title / og:description / og:image and og:url equal to the canonical;
- exactly one <h1>, every <img> has an alt attribute;
- its JSON-LD parses, and every FAQPage question is also shown on the page (Google requires visible FAQ text);
- every link to another page of the site (relative or https://truestretch.pro/...) points to a file that exists, and
  every #anchor exists on the page it points to.
"""
import json
import re
import sys
from html import unescape
from pathlib import Path
from urllib.parse import urljoin, urlsplit

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
SITE = "https://truestretch.pro/"


def url_of(path):
    rel = path.relative_to(DOCS).as_posix()
    return SITE + (rel[:-len("index.html")] if rel.endswith("index.html") else rel)


def file_of(url):
    rel = url[len(SITE):]
    if rel == "" or rel.endswith("/"):
        return DOCS / rel / "index.html"
    return DOCS / rel


def meta(html, attr, name):
    m = re.search(rf'<meta {attr}="{re.escape(name)}" content="([^"]*)"', html)
    return unescape(m.group(1)) if m else None


def text_of(html):
    body = re.sub(r"(?s)<(script|style)[^>]*>.*?</\1>", " ", html)
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", body)).split())


def problems():
    out = []
    sitemap = (DOCS / "sitemap.xml").read_text(encoding="utf-8")
    entries = dict(re.findall(r"<loc>([^<]+)</loc>\s*<lastmod>([^<]+)</lastmod>", sitemap))
    for url in entries:
        if not file_of(url).is_file():
            out.append(f"sitemap.xml: {url} has no file in docs/")
    llms = (DOCS / "llms.txt").read_text(encoding="utf-8")
    pages = sorted(p for p in DOCS.rglob("*.html") if p.name != "404.html")
    ids = {}
    for p in pages:
        ids[p] = set(re.findall(r'\sid="([^"]+)"', p.read_text(encoding="utf-8")))
    for p in pages:
        rel = p.relative_to(DOCS).as_posix()
        h = p.read_text(encoding="utf-8")
        url = url_of(p)
        where = f"docs/{rel}"
        if url not in entries:
            out.append(f"{where}: not in sitemap.xml")
        if f"]({url})" not in llms:
            out.append(f"{where}: not linked from llms.txt")
        if not re.search(r'<html lang="[a-z]{2}', h):
            out.append(f"{where}: <html> has no lang")
        titles = re.findall(r"(?s)<title>(.*?)</title>", h)
        if len(titles) != 1 or not 25 <= len(unescape(titles[0])) <= 70:
            out.append(f"{where}: needs one <title> of 25-70 characters (has {[len(unescape(t)) for t in titles]})")
        desc = meta(h, "name", "description")
        if not desc or not 70 <= len(desc) <= 165:
            out.append(f"{where}: meta description must be 70-165 characters (is {len(desc or '')})")
        canon = re.search(r'<link rel="canonical" href="([^"]+)"', h)
        if not canon or canon.group(1) != url:
            out.append(f"{where}: canonical must be {url}")
        for prop in ("og:title", "og:description", "og:image"):
            if not meta(h, "property", prop):
                out.append(f"{where}: no {prop}")
        if meta(h, "property", "og:url") != url:
            out.append(f"{where}: og:url must be {url}")
        if len(re.findall(r"<h1[\s>]", h)) != 1:
            out.append(f"{where}: needs exactly one <h1>")
        for img in re.findall(r"<img\b[^>]*>", h):
            if " alt=" not in img:
                out.append(f"{where}: image without alt: {img[:80]}")
        visible = text_of(h)
        modified = []
        for block in re.findall(r'(?s)<script type="application/ld\+json">(.*?)</script>', h):
            try:
                data = json.loads(block)
            except ValueError as exc:
                out.append(f"{where}: JSON-LD doesn't parse ({exc})")
                continue
            for item in data.get("@graph", [data]) if isinstance(data, dict) else data:
                if item.get("dateModified"):
                    modified.append(item["dateModified"])
                if item.get("@type") == "FAQPage":
                    for q in item.get("mainEntity", []):
                        if " ".join(q["name"].split()) not in visible:
                            out.append(f"{where}: FAQ question in JSON-LD isn't on the page: {q['name']!r}")
        if url in entries and modified and max(modified) > entries[url]:
            out.append(f"{where}: sitemap lastmod {entries[url]} is older than dateModified {max(modified)}")
        for href in re.findall(r'href="([^"]+)"', h):
            if href.startswith(("mailto:", "javascript:")):
                continue
            full = urljoin(url, href)
            if not full.startswith(SITE):
                continue
            parts = urlsplit(full)
            target = file_of(f"{parts.scheme}://{parts.netloc}{parts.path}")
            if not target.exists():
                out.append(f"{where}: broken link {href}")
            elif parts.fragment and target.suffix == ".html" and parts.fragment not in ids.get(target, set()) \
                    and parts.fragment != "top":
                out.append(f"{where}: link {href} - no id=\"{parts.fragment}\" on that page")
    return out


def main():
    found = problems()
    for p in found:
        print("PROBLEM", p)
    if not found:
        print("OK - every page passes the search and answer-engine checks")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
