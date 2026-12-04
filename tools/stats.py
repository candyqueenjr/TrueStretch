"""How many people really use TrueStretch - worked out from GitHub's own numbers, with NO tracking in the app.

  python tools/stats.py                      print the summary
  python tools/stats.py --save stats.jsonl   also append today's snapshot (GitHub keeps traffic for 14 days only;
                                             saving daily builds a history that never expires)

How the estimate works
- Every running copy of TrueStretch downloads each new version once (it updates itself), so a version's downloads
  minus our own are roughly the number of copies that were running while it was the newest version (plus brand-new
  downloads). Our own downloads per version are the release check (tools/verify_release.py) and the maintainer's PC
  updating itself: OWN_PER_VERSION, measured on versions nobody else downloaded (1.7.0, 1.8.0, 1.10.1 = exactly 2).
- "Active copies" = the median over the last few versions that have been out for at least SETTLE_DAYS (a version
  released yesterday hasn't reached everyone yet).
- Visitors, sources and pages come from GitHub's traffic API (repo owner only, needs `gh` signed in).
Needs the GitHub CLI (`gh`) signed in as the repository owner. Nothing about players is collected anywhere.
"""
import json
import statistics
import subprocess
import sys
from datetime import datetime, timezone

REPO = "candyqueenjr/TrueStretch"
OWN_PER_VERSION = 2          # release check + the maintainer's own PC, per version
SETTLE_DAYS = 3
RECENT = 4                   # versions in the "active copies" median


def gh(path):
    out = subprocess.run(["gh", "api", path], capture_output=True, text=True, encoding="utf-8")
    if out.returncode != 0:
        raise SystemExit(f"gh api {path} failed: {out.stderr.strip()}")
    return json.loads(out.stdout)


def collect(now=None):
    now = now or datetime.now(timezone.utc)
    releases = gh(f"repos/{REPO}/releases?per_page=100")
    versions = []
    for r in releases:
        exe = sum(a["download_count"] for a in r.get("assets", []) if a["name"].lower().endswith(".exe"))
        published = datetime.fromisoformat(r["published_at"].replace("Z", "+00:00")) if r.get("published_at") else now
        versions.append({"tag": r["tag_name"], "published": published.isoformat(timespec="seconds"),
                         "age_days": round((now - published).total_seconds() / 86400, 1), "exe": exe,
                         "outside": max(0, exe - OWN_PER_VERSION), "prerelease": r.get("prerelease", False)})
    settled = [v for v in versions if v["age_days"] >= SETTLE_DAYS and not v["prerelease"]][:RECENT]
    active = round(statistics.median(v["outside"] for v in settled)) if settled else None
    repo = gh(f"repos/{REPO}")
    views = gh(f"repos/{REPO}/traffic/views")
    referrers = gh(f"repos/{REPO}/traffic/popular/referrers")
    paths = gh(f"repos/{REPO}/traffic/popular/paths")
    return {
        "date": now.date().isoformat(),
        "stars": repo.get("stargazers_count", 0), "forks": repo.get("forks_count", 0),
        "watchers": repo.get("subscribers_count", 0), "open_issues": repo.get("open_issues_count", 0),
        "downloads_total": sum(v["exe"] for v in versions),
        "downloads_outside": sum(v["outside"] for v in versions),
        "active_copies_estimate": active,
        "newest": versions[0] if versions else None,
        "versions": versions,
        "visitors_14d": views.get("uniques", 0), "views_14d": views.get("count", 0),
        "views_daily": [{"day": d["timestamp"][:10], "views": d["count"], "visitors": d["uniques"]}
                        for d in views.get("views", [])],
        "sources": [{"source": r["referrer"], "views": r["count"], "visitors": r["uniques"]} for r in referrers],
        "pages": [{"path": p["path"], "views": p["count"], "visitors": p["uniques"]} for p in paths[:8]],
    }


def summary(s):
    lines = [
        f"TrueStretch numbers on {s['date']}",
        f"  Active copies (estimate): {s['active_copies_estimate'] if s['active_copies_estimate'] is not None else '?'}"
        f"  - PCs that updated to each recent version, minus our own {OWN_PER_VERSION} per version",
        f"  Downloads by other people: {s['downloads_outside']}  (all downloads incl. ours and auto-updates: "
        f"{s['downloads_total']})",
        f"  GitHub page visitors, last 14 days: {s['visitors_14d']} people ({s['views_14d']} views)",
        f"  Stars {s['stars']} · forks {s['forks']} · watchers {s['watchers']} · open issues {s['open_issues']}",
    ]
    if s["newest"]:
        n = s["newest"]
        lines.append(f"  Newest {n['tag']}: {n['outside']} copies updated so far ({n['age_days']} days old)")
    if s["sources"]:
        lines.append("  Where visitors came from: " + ", ".join(f"{r['source']} {r['visitors']}" for r in s["sources"]))
    return "\n".join(lines)


def main(argv):
    s = collect()
    print(summary(s))
    if "--save" in argv:
        path = argv[argv.index("--save") + 1]
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(s) + "\n")
        print(f"  saved to {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
