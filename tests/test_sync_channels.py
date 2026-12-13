"""tools/sync_channels.py keeps every channel in step: a channel going live shows up in the README, the website
footer, the guide pages, llms.txt and the structured data; every other live channel's profile is flagged until it
is updated; bios that are too long for a platform are refused; and the real repo files match channels.json.
Runs on copies in a temp folder - the real files and the private state file are never touched."""
import contextlib
import io
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))
import sync_channels as sc   # noqa: E402

fails = []


def check(c, t):
    print(("PASS " if c else "FAIL ") + t)
    c or fails.append(t)


def run(*argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            code = sc.main(list(argv))
        except SystemExit as exc:
            code = exc.code
    return code, buf.getvalue()


# the real repo files are in step with channels.json
code, out = run("--check")
check(code == 0, f"the repo's README/site/llms.txt match tools/channels.json ({out.strip()})")

tmp = Path(tempfile.mkdtemp(prefix="ts-channels-"))
for rel in dict.fromkeys(target for target, _, _ in sc.TARGETS):
    (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(REPO / rel, tmp / rel)
(tmp / "tools").mkdir(exist_ok=True)
data = json.loads((REPO / "tools" / "channels.json").read_text(encoding="utf-8"))
sc.ROOT, sc.SOURCE, sc.STATE = tmp, tmp / "tools" / "channels.json", tmp / "state.json"
sc.github_sync = lambda d, apply: True   # never call GitHub from a test


def save(d):
    sc.SOURCE.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def channel(d, cid):
    return next(c for c in d["channels"] if c["id"] == cid)


# start from "only GitHub is live", whatever is live in the real repo today, so the story below always holds
for c in data["channels"]:
    if c["id"] != "github":
        c.update(status="planned", url="")
save(data)
run()
sc.STATE.unlink(missing_ok=True)
check(run("--check")[0] == 0, "a fresh copy starts in step")

# a channel goes live
yt = channel(data, "youtube")
yt.update(status="live", url="https://www.youtube.com/@truestretchapp")
save(data)
check(run("--check")[0] == 1, "--check fails as soon as a new channel is live but not shown yet")
code, out = run()
check(code == 0, "sync runs")
readme = (tmp / "README.md").read_text(encoding="utf-8")
check("[YouTube](https://www.youtube.com/@truestretchapp)" in readme, "README lists the new channel")
site = (tmp / "docs/index.html").read_text(encoding="utf-8")
footer = site.split('class="socials"', 1)[1]
hero = site.split('class="hero-social"', 1)[1].split("</div>", 1)[0]
for where, html in (("footer", footer), ("hero", hero)):
    check('href="https://www.youtube.com/@truestretchapp" rel="me"' in html and 'aria-label="TrueStretch on YouTube"' in html
          and "<svg" in html, f"website {where} shows the YouTube icon, named for screen readers")
check("img.shields.io/badge/YOUTUBE-FF0000" in readme and "logo=youtube" in readme, "README shows a YouTube badge")
guide = (tmp / "docs/valorant-true-stretched/index.html").read_text(encoding="utf-8")
check('class="soc-i" href="https://www.youtube.com/@truestretchapp"' in guide, "guide footers show the icon too")
ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', site, re.S).group(1))
same = [n.get("sameAs") for n in ld["@graph"] if n.get("sameAs")][0]
check("https://www.youtube.com/@truestretchapp" in same and data["github"] in same,
      f"structured data sameAs links GitHub and YouTube and is still valid JSON ({same})")
for g in ("docs/valorant-true-stretched/index.html", "docs/valorant-black-bars-fix/index.html"):
    check("@truestretchapp" in (tmp / g).read_text(encoding="utf-8"), f"{g} footer links it")
check("youtube.com/@truestretchapp" in (tmp / "docs/llms.txt").read_text(encoding="utf-8"), "llms.txt lists it")
check("OUT OF DATE  YouTube" in out, "the new channel's own profile is flagged until it's set up")
check(run("--check")[0] == 0, "after the sync --check passes")
code, out = run()
check("updated" not in out, "a second sync changes nothing (stable output)")

# marking it done; then another channel goes live -> YouTube must link to it, so it's stale again
run("--done", "youtube")
check("OUT OF DATE" not in run()[1], "--done clears the flag")
tt = channel(data, "tiktok")
tt.update(status="live", url="https://www.tiktok.com/@truestretchapp")
save(data)
code, out = run()
check("OUT OF DATE  YouTube" in out and "OUT OF DATE  TikTok" in out,
      "a new channel makes every other live channel out of date (they must link to each other)")
check("https://www.tiktok.com/@truestretchapp" in sc.profile(yt, data)["links"],
      "YouTube's profile links include the new TikTok channel")
check(sc.profile(tt, data)["links"] == [data["website"]], "TikTok (1 link allowed) links the website")
run("--done", "youtube", "tiktok")

# a changed address reaches the files and makes the profiles stale
data["email"]["business"] = "truestretchapp+deals@gmail.com"
save(data)
code, out = run()
check("truestretchapp+deals@gmail.com" in (tmp / "README.md").read_text(encoding="utf-8"),
      "a changed contact address reaches the README")
check("OUT OF DATE  YouTube" in out, "and every profile showing it is flagged")

# limits
tiktok_bio = channel(data, "tiktok")["bio"]          # TikTok has its own bio text since 12-13
saved_bio = data["bio"][tiktok_bio]
data["bio"][tiktok_bio] = "x" * 81
save(data)
code, out = run("--check")
check(code not in (0, None) and "allows 80" in str(code) + out, "a bio too long for TikTok is refused")
data["bio"][tiktok_bio] = saved_bio
channel(data, "x").update(status="live", url="")
save(data)
code, _ = run("--check")
check(code not in (0, None), "a live channel without an https:// url is refused")

# --bios prints every channel with its character count
channel(data, "x").update(status="planned")
save(data)
code, out = run("--bios")
check(code == 0 and "===== Instagram" in out and "/150 characters" in out, "--bios shows every channel's text")

shutil.rmtree(tmp, ignore_errors=True)
print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED")
sys.exit(1 if fails else 0)
