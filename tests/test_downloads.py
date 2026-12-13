"""The public download counter (tools/downloads.py): people only, self-updates and our own checks never counted."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import downloads as d

fails = []
def check(c, t):
    print(("PASS " if c else "FAIL ") + t); c or fails.append(t)

def rel(tag, day, exe, update=None, draft=False):
    assets = [{"name": "TrueStretch.exe", "download_count": exe}, {"name": "TrueStretch.exe.sha256", "download_count": 50}]
    if update is not None:
        assets.append({"name": "TrueStretch-update.exe", "download_count": update})
    return {"tag_name": tag, "published_at": f"2026-12-{day:02d}T12:00:00Z", "draft": draft, "assets": assets}

old = [rel("v3.5.0", 11, 28), rel("v3.6.0", 12, 25)]
check(d.people_downloads(old) == d.BEFORE_SPLIT, "before the split: only the honest floor")
first = rel("v3.7.0", 14, 30, update=3)
check(d.people_downloads(old + [first]) == d.BEFORE_SPLIT, "first release with the update copy is skipped (mixed)")
later = [rel("v3.8.0", 15, 7, update=40), rel("v3.9.0", 16, 5, update=42)]
check(d.people_downloads(later + old + [first]) == d.BEFORE_SPLIT + 12, "later releases add only TrueStretch.exe")
check(d.people_downloads(old + [first] + later + [rel("v4.0.0", 17, 99, update=1, draft=True)]) == d.BEFORE_SPLIT + 12,
      "drafts are ignored")
b = d.badge(1234)
check(b["schemaVersion"] == 1 and b["message"] == "1,234" and b["label"] == "DOWNLOADS", "shields endpoint badge")
site = (Path(__file__).resolve().parents[1] / "docs" / "assets" / "site.js").read_text(encoding="utf-8")
check("stats/badge.json" in site and "download_count" not in site, "website reads the same count, not the raw total")
readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
check("stats%2Fbadge.json" in readme and "downloads/candyqueenjr" not in readme, "README badge reads the same count")

print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
