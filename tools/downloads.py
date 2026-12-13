"""The public download counter: how many times PEOPLE downloaded TrueStretch (no tracking, GitHub's own numbers).

  python tools/downloads.py                  print the count
  python tools/downloads.py badge.json       also write it as a shields.io endpoint badge

The GitHub Action .github/workflows/downloads.yml runs this every few hours and publishes badge.json on the `stats`
branch. The website (docs/assets/site.js) and the README badge both read that one file, so they always agree.

Why not just add up GitHub's download counts: every installed copy updates itself to each new version, and releases
come out almost daily, so the raw total counted the same PCs again every day. Since the release that added it, the
in-app updater (and tools/verify_release.py) download TrueStretch-update.exe, a byte-identical copy, so
TrueStretch.exe's count is only people clicking Download on the website, README or GitHub.

  count = BEFORE_SPLIT + TrueStretch.exe downloads of every release that has the update copy, except the first one
          (copies still running an older version update to it through TrueStretch.exe, so its count is mixed)

BEFORE_SPLIT is the honest floor for the time before: v3.5.0 reached 26 PCs that weren't ours (28 downloads minus
the release check and the maintainer's PC), so at least 26 different people had downloaded it by then.
"""
import json
import os
import sys
import urllib.request

REPO = "candyqueenjr/TrueStretch"
ASSET = "TrueStretch.exe"
UPDATE_ASSET = "TrueStretch-update.exe"
BEFORE_SPLIT = 26


def people_downloads(releases):
    """Count from the GitHub releases list (any order). Pure, covered by tests/test_downloads.py."""
    published = sorted((r for r in releases if not r.get("draft")), key=lambda r: r.get("published_at") or "")
    split = [r for r in published if any(a.get("name") == UPDATE_ASSET for a in r.get("assets", []))]
    return BEFORE_SPLIT + sum(a.get("download_count", 0) for r in split[1:] for a in r.get("assets", [])
                              if a.get("name") == ASSET)


def badge(count):
    return {"schemaVersion": 1, "label": "DOWNLOADS", "message": f"{count:,}", "color": "34495c",
            "labelColor": "0f1923", "style": "flat-square"}


def fetch_releases():
    releases, page = [], 1
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    while True:
        req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/releases?per_page=100&page={page}",
                                     headers={"User-Agent": "TrueStretch-download-counter",
                                              "Accept": "application/vnd.github+json",
                                              **({"Authorization": f"Bearer {token}"} if token else {})})
        with urllib.request.urlopen(req, timeout=30) as resp:
            batch = json.loads(resp.read().decode("utf-8"))
        releases += batch
        if len(batch) < 100:
            return releases
        page += 1


def main():
    count = people_downloads(fetch_releases())
    print(f"people downloads: {count}")
    if len(sys.argv) > 1:
        with open(sys.argv[1], "w", encoding="utf-8") as f:
            json.dump(badge(count), f)
    return 0


if __name__ == "__main__":
    sys.exit(main())
