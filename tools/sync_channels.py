"""Keep every TrueStretch channel in step with every other one.

tools/channels.json is the single source: channels (live or planned), contact addresses, bios and the GitHub
About box. This tool writes that into every place that shows it:

  README.md            "Support" list: email addresses + every live channel
  docs/index.html      footer links + the JSON-LD "sameAs" list (search engines link the profiles together)
  docs/*/index.html    guide-page footers
  docs/llms.txt        "Channels and contact" section
  generated pages      About, guides and llms-full.txt (rebuilt by tools/make_site_pages.py)
  GitHub repo page     description, website and topics (with --github, needs gh)

Channel profiles (YouTube, TikTok, ...) can't all be written from here, so the tool keeps a fingerprint of the
profile each channel should show (bio + links to the website and to every other live channel). When anything
changes - a new channel goes live, a bio or an address changes - every affected channel is listed as OUT OF DATE
until it is updated and marked with --done.

  python tools/sync_channels.py              rewrite the files, list channel profiles to update
  python tools/sync_channels.py --github     ... and bring the GitHub repo page in line
  python tools/sync_channels.py --check      change nothing; exit 1 if a file is out of date (check_docs runs this)
  python tools/sync_channels.py --bios       print the exact bio + links for every channel
  python tools/sync_channels.py --done youtube tiktok    record that those profiles now match
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "tools" / "channels.json"
# Private bookkeeping of which channel profiles are up to date. Lives next to the social-video maker, outside the
# public repo; override with TRUESTRETCH_SOCIAL_STATE.
STATE = Path(os.environ.get("TRUESTRETCH_SOCIAL_STATE",
                            ROOT.parent / "TrueStretch" / "social" / "sync-state.json"))
START, END = "<!-- channels:start -->", "<!-- channels:end -->"
ICONS = json.loads((Path(__file__).with_name("social_icons.json")).read_text(encoding="utf-8"))["icons"]
# Hover colour on the website and badge colour on GitHub. Black logos (TikTok, X, Threads) hover to cream on our navy.
BRAND = {"youtube": "FF0000", "instagram": "E4405F", "facebook": "0866FF", "tiktok": "000000", "x": "000000",
         "threads": "000000"}


def markers(name):
    return f"<!-- {name}:start -->", f"<!-- {name}:end -->"


def load():
    data = json.loads(SOURCE.read_text(encoding="utf-8"))
    for ch in data["channels"]:
        if ch["status"] == "live" and not ch["url"].startswith("https://"):
            raise SystemExit(f"channels.json: {ch['id']} is live but has no https:// url")
    return data


def live(data, *, social_only=False):
    return [c for c in data["channels"] if c["status"] == "live" and not (social_only and c["id"] == "github")]


def fill(text, data):
    e = data["email"]
    return text.format(website=data["website"], github=data["github"], feedback=e["feedback"],
                       business=e["business"], bugs=e["bugs"], main=e["main"])


# ---- what each file shows -----------------------------------------------------------------------------------
def readme_block(data):
    e = data["email"]
    lines = [f"- Email: feedback [{e['feedback']}](mailto:{e['feedback']}) · "
             f"business [{e['business']}](mailto:{e['business']})"]
    social = live(data, social_only=True)
    if social:
        lines.append("- Follow TrueStretch: " + " · ".join(f"[{c['name']}]({c['url']})" for c in social))
    return "\n".join(lines)


def readme_social_block(data):
    """The row of platform badges under the Download link at the top of the README."""
    badges = []
    for c in live(data, social_only=True):
        if c["id"] in ICONS:
            badges.append(f"[![{c['name']}](https://img.shields.io/badge/{c['name'].upper()}-{BRAND[c['id']]}"
                          f"?style=for-the-badge&logo={c['id']}&logoColor=white)]({c['url']})")
    return "\n".join(badges)


def icon_link(c, cls="soc"):
    """A platform logo linking to its profile (Simple Icons, CC0); the name is read out by screen readers."""
    hover = BRAND[c["id"]] if BRAND[c["id"]] != "000000" else "ECE8E1"
    return (f'<a class="{cls}" href="{c["url"]}" rel="me" title="{c["name"]}" aria-label="TrueStretch on {c["name"]}" '
            f'style="--c:#{hover}"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
            f'<path d="{ICONS[c["id"]]}"/></svg></a>')


def social_icons(data, cls="soc"):
    return [icon_link(c, cls) if c["id"] in ICONS else f'<a href="{c["url"]}" rel="me">{c["name"]}</a>'
            for c in live(data, social_only=True)]


def site_footer_block(data):
    links = social_icons(data)
    links.append(f'<a class="soc-mail" href="mailto:{data["email"]["feedback"]}">Email us</a>')
    return "\n        ".join(links)


def hero_social_block(data):
    return "\n          ".join(['<span class="hero-social-t">Follow</span>'] + social_icons(data))


def guide_footer_block(data):
    return (" · Follow " + " ".join(social_icons(data, "soc-i"))
            + f' · <a href="mailto:{data["email"]["feedback"]}">Email</a>')


def llms_block(data):
    e = data["email"]
    lines = ["## Channels and contact"]
    lines += [f"- [{c['name']}]({c['url']})" for c in live(data)]
    lines += [f"- Feedback: {e['feedback']}", f"- Bug reports: {e['bugs']}", f"- Business: {e['business']}"]
    return "\n".join(lines)


def same_as(data):
    return [data["github"]] + [c["url"] for c in live(data, social_only=True)]


TARGETS = [  # (file, builder of the text between the <name>:start and <name>:end markers, marker name)
    ("README.md", readme_block, "channels"),
    ("README.md", readme_social_block, "social"),
    ("docs/index.html", site_footer_block, "channels"),
    ("docs/index.html", hero_social_block, "hero-social"),
    ("docs/valorant-true-stretched/index.html", guide_footer_block, "channels"),
    ("docs/valorant-black-bars-fix/index.html", guide_footer_block, "channels"),
    ("docs/best-valorant-settings/index.html", guide_footer_block, "channels"),
    ("docs/valorant-error-codes/index.html", guide_footer_block, "channels"),
    ("docs/about/index.html", guide_footer_block, "channels"),
    ("docs/llms.txt", llms_block, "channels"),
]


def render(rel, text, data):
    new = text
    for target, builder, name in TARGETS:
        if target != rel:
            continue
        start, end = markers(name)
        if start not in new or end not in new:
            raise SystemExit(f"{rel}: the {start} ... {end} markers are missing")
        head, rest = new.split(start, 1)
        _, tail = rest.split(end, 1)
        block = builder(data)
        inline = rel.endswith("index.html") and rel != "docs/index.html"
        if inline:
            new = f"{head}{start}{block}{end}{tail}"
        else:
            indent = re.search(r"([ \t]*)$", head).group(1)
            new = f"{head}{start}\n{indent}{block}\n{indent}{end}{tail}"
    if rel == "docs/index.html":
        urls = ",\n".join(f'        "{u}"' for u in same_as(data))
        new, n = re.subn(r'"sameAs": \[[^\]]*\]', '"sameAs": [\n' + urls.replace("\\", "\\\\") + "\n      ]",
                         new, count=1)
        if not n:
            raise SystemExit('docs/index.html: no "sameAs" list in the structured data')
    return new


def file_problems(data, write):
    problems = []
    for rel in dict.fromkeys(target for target, _, _ in TARGETS):
        path = ROOT / rel
        old = path.read_text(encoding="utf-8")
        new = render(rel, old, data)
        if new != old:
            if write:
                path.write_text(new, encoding="utf-8", newline="\n")
                print(f"updated  {rel}")
            else:
                problems.append(f"{rel}: channels/contact block is out of date - run python tools/sync_channels.py")
    return problems


# ---- channel profiles ---------------------------------------------------------------------------------------
def profile(ch, data):
    bio = fill(data["bio"][ch["bio"]], data)
    if len(bio) > ch["bio_limit"]:
        raise SystemExit(f"channels.json: the {ch['bio']} bio is {len(bio)} characters, {ch['name']} allows "
                         f"{ch['bio_limit']}")
    others = [c["url"] for c in live(data) if c["id"] != ch["id"]]
    links = ([data["website"]] + others)[:ch["max_links"]]
    return {"bio": bio, "links": links, "contact": data["email"]["business"]}


def fingerprint(p):
    return hashlib.sha256(json.dumps(p, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def read_state():
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write_state(state):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")


# ---- GitHub repo page ---------------------------------------------------------------------------------------
def github_sync(data, apply):
    repo = data["github"].removeprefix("https://github.com/")
    want = data["github_about"]
    try:
        cur = json.loads(subprocess.run(
            ["gh", "repo", "view", repo, "--json", "description,homepageUrl,repositoryTopics"],
            capture_output=True, text=True, check=True, encoding="utf-8").stdout)
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"GitHub   not checked ({exc})")
        return False
    have_topics = {t["name"] for t in cur.get("repositoryTopics") or []}
    args = []
    if cur["description"] != want["description"]:
        args += ["--description", want["description"]]
    if cur["homepageUrl"] != data["website"]:
        args += ["--homepage", data["website"]]
    for t in sorted(set(want["topics"]) - have_topics):
        args += ["--add-topic", t]
    for t in sorted(have_topics - set(want["topics"])):
        args += ["--remove-topic", t]
    if not args:
        print("GitHub   repo page is up to date")
        return True
    if not apply:
        print("GitHub   repo page differs - run with --github")
        return False
    subprocess.run(["gh", "repo", "edit", repo, *args], check=True)
    print("GitHub   repo page updated")
    return True


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):  # bios contain emoji; a Windows console defaults to cp1252
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--github", action="store_true")
    ap.add_argument("--bios", action="store_true")
    ap.add_argument("--done", nargs="+", metavar="CHANNEL")
    a = ap.parse_args(argv)
    data = load()
    ids = {c["id"]: c for c in data["channels"]}
    profiles = {c["id"]: profile(c, data) for c in data["channels"]}  # also checks every bio length

    if a.check:
        problems = file_problems(data, write=False)
        print("\n".join(problems) or "OK - channels and contacts match tools/channels.json")
        return 1 if problems else 0

    if a.done:
        state = read_state()
        for cid in a.done:
            if cid not in ids:
                raise SystemExit(f"unknown channel {cid!r} - one of: {', '.join(ids)}")
            state[cid] = fingerprint(profiles[cid])
            print(f"marked   {cid} up to date")
        write_state(state)
        return 0

    if a.bios:
        for c in data["channels"]:
            p = profiles[c["id"]]
            print(f"===== {c['name']} ({c['status']}{', ' + c['url'] if c['url'] else ''})")
            print(f"--- bio ({len(p['bio'])}/{c['bio_limit']} characters)\n{p['bio']}")
            print("--- links\n" + "\n".join(p["links"]) + f"\n--- contact email\n{p['contact']}\n")
        return 0

    file_problems(data, write=True)
    if ROOT == Path(__file__).resolve().parent.parent:  # not when a test points ROOT at a temporary copy
        import make_site_pages  # the generated pages (About, guides, llms-full.txt) show the channels too
        make_site_pages.main([])
    gh_ok = github_sync(data, apply=a.github)
    state = read_state()
    if gh_ok and a.github:
        state["github"] = fingerprint(profiles["github"])
        write_state(state)
    stale = [c for c in live(data, social_only=True) if state.get(c["id"]) != fingerprint(profiles[c["id"]])]
    for c in stale:
        print(f"OUT OF DATE  {c['name']} profile - update its bio/links (see --bios), then --done {c['id']}")
    planned = [c["name"] for c in data["channels"] if c["status"] != "live"]
    if planned:
        print("planned  " + ", ".join(planned))
    if not stale:
        print("OK - every live channel shows the current bio and links")
    return 0


if __name__ == "__main__":
    sys.exit(main())
