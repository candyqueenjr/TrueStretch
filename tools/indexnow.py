"""Tell search engines that use IndexNow (Bing - which also feeds ChatGPT search and Copilot - Yandex, Seznam,
Naver) that truestretch.pro's pages changed, so they re-crawl them now instead of in days or weeks.

    python tools/indexnow.py            submit every URL in docs/sitemap.xml
    python tools/indexnow.py URL ...    submit only these

Run it after a website change is live (the release workflow and the daily job do). The key file
docs/4dbe6ce8c6e8a891038aba881d42c387.txt proves the site is ours; it is public by design (that's how IndexNow works). No account needed.
Google doesn't use IndexNow: it reads the sitemap (submitted in Search Console).
"""
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOST = "truestretch.pro"
KEY = "4dbe6ce8c6e8a891038aba881d42c387"


def sitemap_urls():
    return re.findall(r"<loc>([^<]+)</loc>", (ROOT / "docs" / "sitemap.xml").read_text(encoding="utf-8"))


def submit(urls):
    body = json.dumps({"host": HOST, "key": KEY, "keyLocation": f"https://{HOST}/{KEY}.txt",
                       "urlList": urls}).encode()
    req = urllib.request.Request("https://api.indexnow.org/indexnow", data=body, method="POST",
                                 headers={"Content-Type": "application/json; charset=utf-8",
                                          "User-Agent": "TrueStretch-site-tools"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status


def main(argv):
    if not (ROOT / "docs" / f"{KEY}.txt").is_file():
        print(f"docs/{KEY}.txt is missing")
        return 1
    urls = argv or sitemap_urls()
    try:
        status = submit(urls)
    except Exception as exc:    # an HTTP error: 403 = key file not live yet, 422 = URL not on this host
        print(f"IndexNow didn't accept the list: {exc}")
        return 1
    print(f"IndexNow: {len(urls)} URL(s) submitted (HTTP {status})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
