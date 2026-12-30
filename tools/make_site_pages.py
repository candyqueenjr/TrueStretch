"""Build the website pages that come from the app's own data, so they can never say something the app doesn't do:

  docs/valorant-error-codes/index.html   every VAN / VAL code from truestretch/doctor.py (the app's crash check)
  docs/best-valorant-settings/index.html every setting Optimize Max checks (riotsettings, optimizer_more, optimizer)
  docs/best-stretched-resolution-valorant/  every stretch level for every common screen (games/valorant.py)
  docs/nvidia-custom-resolution-valorant/  custom resolutions by hand in NVIDIA Control Panel, what goes wrong
  docs/stretched-resolution-laptop-valorant/  which chip the screen is on, sizes, power (games/valorant.py)
  docs/download/index.html               what Windows shows after the download, file check, virus scanners, removing
  docs/about/index.html                  who makes TrueStretch, how it's tested, sources, contact (E-E-A-T page)
  docs/llms-full.txt                     the full text of every page in docs/sitemap.xml, for AI answer engines

    python tools/make_site_pages.py           write them
    python tools/make_site_pages.py --check   exit 1 if any is out of date (check_docs runs this)

Edit the texts here (or the app's lists), never the generated files. When a page's content changes, set its
UPDATED date below: it is shown on the page and used in the structured data and the sitemap.
"""
import html
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import sync_channels  # noqa: E402
from truestretch import doctor, language, optimizer_more, riotsettings  # noqa: E402

SITE = "https://truestretch.pro/"
DOWNLOAD = "https://github.com/candyqueenjr/TrueStretch/releases/latest/download/TrueStretch.exe"
AUTHOR = {"@type": "Person", "name": "candyqueenjr", "url": "https://github.com/candyqueenjr"}
UPDATED = {"valorant-error-codes": "2026-12-12", "best-valorant-settings": "2026-12-18", "about": "2026-12-12",
           "best-stretched-resolution-valorant": "2026-12-27", "stretched-resolution-laptop-valorant": "2026-12-27",
           "nvidia-custom-resolution-valorant": "2026-12-20", "download": "2026-12-30",
           "resolucion-estirada-valorant": "2026-12-30"}
# First day each page was online: never changes when a page is refreshed.
PUBLISHED = {"valorant-error-codes": "2026-12-12", "best-valorant-settings": "2026-12-12", "about": "2026-12-12",
             "best-stretched-resolution-valorant": "2026-12-13", "nvidia-custom-resolution-valorant": "2026-12-20",
             "stretched-resolution-laptop-valorant": "2026-12-27", "download": "2026-12-28",
             "resolucion-estirada-valorant": "2026-12-30"}
GUIDES = [  # (path, link text) - the "More guides" block on every guide page and the footer of the home page
    ("valorant-true-stretched/", "True stretched in VALORANT"),
    ("valorant-black-bars-fix/", "Black bars fix"),
    ("best-stretched-resolution-valorant/", "Best stretched resolution"),
    ("nvidia-custom-resolution-valorant/", "NVIDIA custom resolution"),
    ("stretched-resolution-laptop-valorant/", "Stretched on a laptop"),
    ("best-valorant-settings/", "Best settings for FPS"),
    ("valorant-error-codes/", "VAN / VAL error codes"),
    ("download/", "Is the download safe?"),
    ("resolucion-estirada-valorant/", "En español"),
]
SPANISH, ENGLISH = "resolucion-estirada-valorant", "valorant-true-stretched"     # the same subject in two languages
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]
e = html.escape


def human_date(iso, lang="en"):
    y, m, d = (int(x) for x in iso.split("-"))
    return f"{d} {MONTHS[m - 1]} {y}" if lang == "en" else f"{d} de {language._MONTHS_LONG[MONTHS[m - 1]]} de {y}"


WORDS = {"en": {"skip": "Skip to content", "download": "Download", "updated": "Updated", "by": "by", "how": "how these guides are made"},
         "es": {"skip": "Ir al contenido", "download": "Descargar", "updated": "Actualizado el", "by": "por",
                "how": "cómo se hacen estas guías (en inglés)"}}


def ld(graph):
    return json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False, indent=2)


def faq_ld(faq):
    return {"@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": re.sub(r"<[^>]+>", "", a)}}
        for q, a in faq]}


def faq_html(faq):
    return "\n".join(f"      <h3>{e(q)}</h3>\n      <p>{a}</p>" for q, a in faq)


def breadcrumb(slug, name):
    return {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "TrueStretch", "item": SITE},
        {"@type": "ListItem", "position": 2, "name": name, "item": f"{SITE}{slug}/"}]}


def more_guides(slug):
    links = " · ".join(f'<a href="../{p}">{e(t)}</a>' for p, t in GUIDES if p != f"{slug}/")
    return f'      <p class="more">More guides: {links}</p>'


def shell(slug, *, title, description, og_title, graph, label, h1, tldr, body, og_type="article", lang="en"):
    data = sync_channels.load()
    updated = UPDATED[slug]
    say = WORDS[lang]
    pair = "" if slug != SPANISH else (f'<link rel="alternate" hreflang="en" href="{SITE}{ENGLISH}/">\n'
                                       f'<link rel="alternate" hreflang="es" href="{SITE}{SPANISH}/">\n')
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(description)}">
<link rel="canonical" href="{SITE}{slug}/">
{pair}<meta property="og:title" content="{e(og_title)}">
<meta property="og:description" content="{e(description)}">
<meta property="og:url" content="{SITE}{slug}/">
<meta property="og:type" content="{og_type}">
<meta property="og:site_name" content="TrueStretch">
<meta property="og:image" content="{SITE}assets/banner.png">
<meta property="og:image:alt" content="TrueStretch — true stretched resolution for VALORANT">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#0f1923">
<link rel="icon" type="image/png" href="../assets/favicon.png">
<link rel="icon" type="image/svg+xml" href="../assets/logo.svg">
<link rel="apple-touch-icon" href="../assets/apple-touch-icon.png">
<link rel="manifest" href="../site.webmanifest">
<script type="application/ld+json">
{ld(graph)}
</script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Barlow:wght@400;500;600&family=Barlow+Condensed:wght@600;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="../assets/site.css">
<script src="../assets/next.js" defer></script>
</head>
<body>
<!-- generated by tools/make_site_pages.py - edit that script (or the app's lists), not this file -->
<a class="skip" href="#main">{say["skip"]}</a>
<header class="nav">
  <div class="wrap">
    <a class="brand" href="../"><img src="../assets/logo.png" alt="" width="30" height="30">TrueStretch</a>
    <nav class="nav-links" aria-label="Main">
      <a href="../#features">Features</a><a href="../#optimize">Optimize Max</a><a href="../#faq">FAQ</a><a href="../valorant-true-stretched/">Guide</a><a href="../valorant-black-bars-fix/">Black bars</a>
      <a href="https://github.com/candyqueenjr/TrueStretch">GitHub</a>
    </nav>
    <a class="btn btn-red btn-sm" href="{DOWNLOAD}"><span class="face">{say["download"]}</span></a>
  </div>
</header>

<main id="main" class="guide">
  <div class="wrap">
    <article>
      <p class="label"><span class="sq"></span>// {e(label)}</p>
      <h1>{e(h1)}</h1>
      <p class="updated">{say["updated"]} <time datetime="{updated}">{human_date(updated, lang)}</time> · {say["by"]} <a href="https://github.com/candyqueenjr">candyqueenjr</a> · <a href="../about/">{say["how"]}</a></p>
      <p class="tldr">{tldr}</p>
{body}
{more_guides(slug)}
    </article>
  </div>
</main>

<footer class="foot">
  <div class="wrap">
    <p class="legal">TrueStretch is free and open source under the GNU GPL v3, made by <a href="https://github.com/candyqueenjr">candyqueenjr</a>. <a href="../">Home</a> · <a href="../about/">About</a> · <a href="https://github.com/candyqueenjr/TrueStretch">Source code</a> · <a href="../privacy/">Privacy</a>{sync_channels.START}{sync_channels.guide_footer_block(data)}{sync_channels.END}</p>
    <p class="legal">TrueStretch isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games, VALORANT, and all associated properties are trademarks or registered trademarks of Riot Games, Inc.</p>
  </div>
</footer>
</body>
</html>
"""


def article(slug, headline, description, about_game=True):
    a = {"@type": "TechArticle", "headline": headline, "description": description,
         "datePublished": PUBLISHED[slug], "dateModified": UPDATED[slug], "author": AUTHOR, "publisher": AUTHOR,
         "mainEntityOfPage": f"{SITE}{slug}/", "image": f"{SITE}assets/banner.png", "inLanguage": "en"}
    if about_game:
        a["about"] = [{"@type": "VideoGame", "name": "VALORANT"}]
    return a


def table(caption, head, rows, cls="res text stack"):
    th = "".join(f'<th scope="col">{e(h)}</th>' for h in head)
    out = [f'      <table class="{cls}">', f"        <caption>{e(caption)}</caption>",
           f"        <thead><tr>{th}</tr></thead>", "        <tbody>"]
    for r in rows:
        rid = f' id="{r[0]}"' if r[0] else ""
        cells = r[1:]
        out.append(f'          <tr{rid}><th scope="row">{cells[0]}</th>' + "".join(f"<td>{c}</td>" for c in cells[1:])
                   + "</tr>")
    out += ["        </tbody>", "      </table>"]
    return "\n".join(out)


# ---- VALORANT error codes ------------------------------------------------------------------------------------
def code_rows(kind):
    """One row per code; codes next to each other with the same meaning and fix share a row (VAL 8–21)."""
    nums = sorted(n for k, n in doctor.CODES if k == kind)
    rows, i = [], 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1 and \
                doctor.CODES[(kind, nums[j + 1])] == doctor.CODES[(kind, nums[i])]:
            j += 1
        meaning, fix = doctor.CODES[(kind, nums[i])]
        name = f"{kind} {nums[i]}" + (f"–{nums[j]}" if j > i else "")
        rows.append((f"{kind.lower()}-{nums[i]}".replace("--", "-minus-"), f"<b>{e(name)}</b>", e(meaning), e(fix)))
        i = j + 1
    return rows


def answer(code):
    a = doctor.explain(code)
    return f"{a.code} means: {a.meaning}. {a.fix}"


def error_codes_page():
    slug = "valorant-error-codes"
    n_codes = len(doctor.CODES) + len(doctor._NAMED)
    faq = [
        ("What does VAN 9003 mean in VALORANT?", e(answer("VAN 9003"))),
        ("What does VAN 9001 mean in VALORANT?", e(answer("VAN 9001"))),
        ("How do I fix VAL 5 in VALORANT?", e(answer("VAL 5"))),
        ("How do I fix VAL 29 in VALORANT?", e(answer("VAL 29"))),
        ("What does VAN 152 mean?", e(answer("VAN 152"))),
        ("What is the difference between VAN and VAL error codes?",
         "VAN codes come from Riot Vanguard, VALORANT's anti-cheat: they are about your PC's security features "
         "(TPM 2.0, Secure Boot), Vanguard not running, or a ban. VAL codes come from VALORANT and the Riot Client: "
         "mostly connection, login and server problems."),
        ("Can a stretched resolution or TrueStretch cause VAN errors?",
         "No. A stretched resolution is a Windows and graphics-driver setting. TrueStretch only changes the "
         "resolution, driver settings and VALORANT's own settings file; it never reads game memory and never touches "
         "Vanguard or Windows security settings."),
    ]
    named = [(f"van-{k.lower().replace(' ', '-')}", f"<b>VAN {e(k.title())}</b>", e(m), e(f))
             for k, (m, f) in doctor._NAMED.items()]
    desc = ("Every VALORANT error code explained in plain words — VAN 9003, VAN 9001, VAN 152, VAL 5, VAL 29 and "
            f"{n_codes - 5} more — with Riot's fix for each.")
    body = f"""
      <h2 id="common">The most common codes</h2>
      <ul>
        <li><a href="#van-9003"><b>VAN 9003</b></a> — Secure Boot is off. Turn it on in your PC's BIOS/UEFI settings.</li>
        <li><a href="#van-9001"><b>VAN 9001</b></a> — TPM 2.0 is off. Turn on fTPM / PTT in your BIOS/UEFI settings.</li>
        <li><a href="#val-5"><b>VAL 5</b></a> — your account was signed in somewhere else. Sign out everywhere, then sign in again.</li>
        <li><a href="#val-29"><b>VAL 29</b></a> — a firewall is blocking VALORANT. Allow VALORANT and the Riot Client through it.</li>
        <li><a href="#van-minus-81"><b>VAN -81</b></a> — Vanguard has trouble starting. Restart your PC; if it stays, reinstall Vanguard.</li>
      </ul>
      <p>Windows 11 needs both TPM 2.0 and Secure Boot for VALORANT. <a href="../">TrueStretch</a>'s
      <b>Performance › My PC</b> shows whether each is on, and its crash check explains any code you type in.</p>

      <h2 id="van">VAN error codes (Riot Vanguard)</h2>
      <p>VAN codes come from Riot Vanguard, VALORANT's anti-cheat. Riot has a page for each one:
      <a href="{doctor.VAN_GUIDE}" rel="nofollow">Riot's Vanguard error codes</a>.</p>
{table("VALORANT VAN error codes: what they mean and how to fix them", ["Code", "What it means", "What to do"], code_rows("VAN") + named)}

      <h2 id="val">VAL error codes (VALORANT and the Riot Client)</h2>
      <p>VAL codes (Riot's list also shows them as bare numbers) are mostly about connections, logins and Riot's
      servers. Riot's own list: <a href="{doctor.VAL_GUIDE}" rel="nofollow">error codes and solutions in VALORANT</a>.</p>
{table("VALORANT VAL error codes: what they mean and how to fix them", ["Code", "What it means", "What to do"], code_rows("VAL"))}

      <h2 id="not-listed">Your code isn't listed?</h2>
      <p>{e(doctor.explain("VAN 4242").fix)} For a VAL code: {e(doctor.explain("VAL 4242").fix)}</p>
      <p><b>Where these come from:</b> Riot's own support pages, read on 8 December 2026 and written here in plain
      words. The same list is built into TrueStretch (crash check), so the page and the app always agree.</p>

      <h2 id="faq">FAQ</h2>
{faq_html(faq)}"""
    tldr = ("<b>Short answer:</b> <b>VAN</b> codes come from Riot Vanguard (anti-cheat) — usually TPM 2.0 or Secure "
            "Boot is off (<a href=\"#van-9001\">VAN 9001</a>, <a href=\"#van-9003\">VAN 9003</a>), or Vanguard needs "
            "a restart. <b>VAL</b> codes come from VALORANT and the Riot Client — usually a connection or login "
            "problem that a full restart of the Riot Client fixes. Find your code below.")
    graph = [article(slug, "VALORANT Error Codes (VAN & VAL): Meanings and Fixes", desc),
             breadcrumb(slug, "VALORANT error codes"), faq_ld(faq)]
    return shell(slug, title="VALORANT Error Codes (VAN & VAL): Meanings and Fixes (2026)", description=desc,
                 og_title="VALORANT Error Codes: VAN & VAL Meanings and Fixes", graph=graph,
                 label="Guide · VALORANT", h1="VALORANT error codes: every VAN and VAL code and its fix", tldr=tldr,
                 body=body)


# ---- Best VALORANT settings ----------------------------------------------------------------------------------
# NVIDIA rows that live inside optimizer._nvidia_items() (not a module-level list): keep in step with it.
NVIDIA_BASE = [
    ("Power management mode", "Prefer maximum performance", "Keeps the graphics card at full clock speed in VALORANT "
     "instead of slowing down between frames - steadier FPS, fewer drops."),
    ("Texture filtering - Quality", "High performance", "Uses faster texture filtering. You won't see a difference "
     "in VALORANT; the graphics card does less work."),
    ("Vertical sync", "Off", "VSync waits for the screen before showing each frame, which adds input delay."),
]
# Windows rows from optimizer.py (_game_mode, _game_dvr, _hags, _gpu_pref, _refresh, _pointer): keep in step.
WINDOWS = [
    ("Game Mode", "On", "Windows gives the game priority over background work (updates, indexing) and avoids "
     "starting driver installs while you play."),
    ("Xbox Game Bar background recording", "Off", "Recording the last minutes in the background costs FPS and adds "
     "a little delay. Screenshots with Win+Alt+PrtScn keep working."),
    ("Hardware-accelerated GPU scheduling", "On", "Lets the graphics card schedule its own work, which lowers delay "
     "and helps NVIDIA Reflex."),
    ("Graphics preference for VALORANT (two graphics chips)", "High performance", "Makes Windows always run "
     "VALORANT on the powerful graphics chip."),
    ("Refresh rate", "Your screen's highest", "Higher refresh is smoother and shows enemies sooner."),
    ("Enhance pointer precision", "Off", "Mouse acceleration: keeps your desktop and menu aim consistent with "
     "VALORANT's raw input."),
]


def _clean(text):
    return e(text.replace(" - ", " — "))


def power_target(spec):
    _id, title, _sub, _set, target, names, why, *_ = spec
    if _id in optimizer_more.FORMAT:
        return title, optimizer_more.FORMAT[_id](target), why
    return title, (names[target] if names else f"{target}%"), why


def settings_page():
    slug = "best-valorant-settings"
    game_rows = [(f"set-{s[0]}", f"<b>{e(s[1])}</b>", f"<b>{e(s[4])}</b>", _clean(s[6])) for s in riotsettings.SPECS]
    game_rows.append(("set-fps-limit", "<b>Limit FPS Always</b>", "<b>Off, or at least your refresh rate</b>",
                      "Never cap below your screen's refresh rate — a lower cap throws away frames your screen could "
                      "show and adds input delay."))
    file_rows = [(None, f"<b>{e(t)}</b>", f"<b>{e(n.get(w, w))}</b>", _clean(why))
                 for _s, _k, t, w, n, why, *_ in optimizer_more.MORE_VALORANT]
    nv_rows = [(None, f"<b>{e(t)}</b>", f"<b>{e(v)}</b>", _clean(w)) for t, v, w in NVIDIA_BASE]
    nv_rows += [(None, f"<b>{e(s[1])}</b>", f"<b>{e(s[4][s[3]])}</b>", _clean(s[5]))
                for s in optimizer_more.nvidia_extra_specs()[0]]
    amd_rows = [(None, f"<b>{e(t)}</b>", f"<b>{e(v)}</b>", _clean(w)) for t, v, w, _lvl in optimizer_more.AMD_PANEL]
    intel_rows = [(None, f"<b>{e(t)}</b>", f"<b>{e(v)}</b>", _clean(w)) for t, v, w, _lvl in optimizer_more.INTEL_PANEL]
    power_rows = [(None, f"<b>{e(t)}</b>", f"<b>{e(v)}</b>", _clean(w))
                  for t, v, w in (power_target(s) for s in optimizer_more.POWER)]
    win_rows = [(None, f"<b>{e(t)}</b>", f"<b>{e(v)}</b>", _clean(w)) for t, v, w in WINDOWS]
    head = ["Setting", "Best value", "Why"]
    faq = [
        ("What are the best VALORANT settings for FPS?",
         "Multithreaded Rendering On, NVIDIA Reflex On + Boost (NVIDIA cards), every quality setting Low, Vignette, "
         "Bloom, Distortion, Cast Shadows and Improve Clarity Off, VSync Off and Limit FPS Off (or at least your "
         "refresh rate). Outside the game: processor minimum and maximum state 100% while plugged in and the "
         "graphics card on maximum performance."),
        ("Should I turn on Multithreaded Rendering in VALORANT?",
         "Yes. It lets VALORANT use all processor cores and gives more FPS on almost every PC."),
        ("Should I use NVIDIA Reflex On + Boost in VALORANT?",
         "Yes, on NVIDIA cards. Reflex is the biggest input-delay cut in VALORANT; Boost also keeps the graphics card "
         "clocked up. On AMD, use Radeon Anti-Lag; on Intel Arc, Low Latency."),
        ("Should I cap my FPS in VALORANT?",
         "Not below your screen's refresh rate. Leave Limit FPS Always off, or set it at or a little above your "
         "refresh rate. A lower cap throws away frames your screen could show and adds input delay."),
        ("Does VSync add input delay in VALORANT?",
         "Yes. VSync waits for the screen before every frame. Turn it off in VALORANT and in the graphics driver."),
        ("Does stretched resolution give more FPS in VALORANT?",
         "A little: a stretched resolution has fewer pixels (1440 × 1080 has 25% fewer than 1920 × 1080), so the "
         "graphics card does less work. VALORANT is usually limited by the processor, so the gain is often small."),
    ]
    desc = ("Best VALORANT settings for more FPS and less input delay in 2026: in-game, NVIDIA, AMD, Intel and the "
            "Windows power plan, each with the reason.")
    body = f"""
      <h2 id="in-game">In VALORANT: Settings › Video › Graphics Quality</h2>
      <p>These live in your Riot account, so only the game can change them. Set each one as shown.</p>
{table("Best VALORANT graphics settings for FPS and input delay", head, game_rows)}
      <p>Also in <b>Video › General</b>: Display Mode <b>Windowed fullscreen</b> if you play stretched (it's needed
      for <a href="../valorant-black-bars-fix/">Fill without black bars</a>), otherwise Fullscreen.</p>

      <h2 id="files">In VALORANT's settings file</h2>
      <p>Also from <code>GameUserSettings.ini</code> (one per Riot account). Change them in the game, or let
      Optimize Max set them for every account at once.</p>
{table("More VALORANT settings that cost FPS", head, file_rows)}

      <h2 id="nvidia">NVIDIA Control Panel: Manage 3D settings › Program settings › VALORANT</h2>
      <p>Change them for VALORANT's program profile only, so other games stay as they are.</p>
{table("Best NVIDIA settings for VALORANT", head, nv_rows)}

      <h2 id="amd">AMD Software: Adrenalin › Gaming › VALORANT</h2>
{table("Best AMD Radeon settings for VALORANT", head, amd_rows)}

      <h2 id="intel">Intel Graphics Software / Arc Control</h2>
{table("Best Intel graphics settings for VALORANT", head, intel_rows)}

      <h2 id="power">Windows power plan (plugged in)</h2>
      <p>VALORANT's FPS depends on the processor more than on anything else, so these matter most. They're in
      Control Panel › Power Options › Change plan settings › Change advanced power settings. Laptops: only the
      plugged-in values; battery life stays the same.</p>
{table("Best Windows power plan settings for VALORANT", head, power_rows)}

      <h2 id="windows">Windows settings</h2>
{table("Windows settings that affect VALORANT", head, win_rows)}

      <h2 id="one-click">Do all of it in one click: Optimize Max</h2>
      <p><a href="../#optimize">Optimize Max</a> in <a href="../">TrueStretch</a> (free, open source) scans everything
      on this page, lists each change on its own with its current value and why, changes nothing until you press
      Optimize, checks every change afterwards and puts back the exact original value with Undo. After your next
      match it shows your real FPS and game delay from VALORANT's own statistics — so you can see whether it
      helped.</p>
      <p><a class="btn btn-red" href="{DOWNLOAD}"><span class="face">Download TrueStretch — free</span></a></p>
      <p><b>Where this list comes from:</b> it is generated from the same list Optimize Max uses, so the page and the
      app always agree.</p>

      <h2 id="faq">FAQ</h2>
{faq_html(faq)}"""
    tldr = ("<b>Short answer:</b> in VALORANT turn <b>Multithreaded Rendering On</b>, <b>NVIDIA Reflex On + Boost</b>, "
            "every quality setting <b>Low</b>, <b>VSync Off</b> and never cap FPS below your refresh rate. In Windows "
            "set the processor's <b>minimum and maximum state to 100%</b> while plugged in, and the graphics card to "
            "<b>maximum performance</b>. Every setting and why is below.")
    graph = [article(slug, "Best VALORANT Settings for FPS and Low Input Delay", desc),
             breadcrumb(slug, "Best VALORANT settings"), faq_ld(faq)]
    return shell(slug, title="Best VALORANT Settings for FPS & Low Input Delay (2026)", description=desc,
                 og_title="Best VALORANT Settings for FPS & Low Input Delay (2026)", graph=graph,
                 label="Guide · VALORANT", h1="Best VALORANT settings for FPS and low input delay (2026)", tldr=tldr,
                 body=body)


# ---- Best stretched resolution (from the app's own stretch levels) --------------------------------------------
SCREENS = [  # (id, name, width, height) - the screens players ask about most
    ("1080p", "1920 × 1080 (1080p, most monitors)", 1920, 1080),
    ("1440p", "2560 × 1440 (1440p)", 2560, 1440),
    ("laptop-768", "1366 × 768 (older laptops)", 1366, 768),
    ("900p", "1600 × 900 (laptops)", 1600, 900),
    ("1200p", "1920 × 1200 (16:10 laptops)", 1920, 1200),
    ("4k", "3840 × 2160 (4K)", 3840, 2160),
    ("ultrawide", "2560 × 1080 (ultrawide 21:9)", 2560, 1080),
]


PICK = [("1080p", 1920, 1080), ("1440p", 2560, 1440), ("4K", 3840, 2160), ("1366 × 768", 1366, 768), ("1600 × 900", 1600, 900),
        ("1920 × 1200 laptop", 1920, 1200), ("2560 × 1600 laptop", 2560, 1600), ("Ultrawide 2560 × 1080", 2560, 1080),
        ("Ultrawide 3440 × 1440", 3440, 1440)]


def valorant_game():
    from truestretch.games import GAMES
    return next(g for g in GAMES if hasattr(g, "presets_for"))


def compare(levels, native, screens=()):
    """The drag picture from the app. `screens`: [(button text, w, h, levels)] adds a row to pick your own screen."""
    img = 'width="1400" height="900" src="../assets/app/scene-web.webp" decoding="async" draggable="false"'
    k = next(p for p in levels if p.note.startswith("Classic"))
    wide = lambda p, w: f"{w / p.width:.4f}"                                                     # noqa: E731
    row = ""
    if screens:
        row = '        <div class="cmp-scr" role="group" aria-label="Your screen">\n' + "\n".join(
            f'          <button type="button" aria-pressed="{str((w, h) == native).lower()}" data-n="{w} × {h}" data-l="'
            + ";".join(f"{p.width} × {p.height}|{wide(p, w)}|{p.note}" for p in ps) + f'">{e(name)}</button>'
            for name, w, h, ps in screens) + "\n        </div>\n"
    sizes = "\n".join(f'          <button type="button" aria-pressed="{str(p is k).lower()}" data-k="{wide(p, native[0])}">'
                      f"{p.width} × {p.height}<small>{e(p.aspect)}, {e(p.note)}</small></button>" for p in levels)
    return f"""      <div class="see">
{row}        <div class="cmp" role="slider" tabindex="0" aria-label="Compare the normal picture with the stretched one" aria-valuemin="0" aria-valuemax="100" aria-valuenow="42" aria-valuetext="1.33 times wider">
          <div class="cmp-p cmp-n"><img {img} alt="A VALORANT player on the normal screen"></div>
          <div class="cmp-p cmp-s"><img {img} alt="The same player stretched, 1.33 times wider"></div>
          <span class="cmp-t cmp-tn"><small>Normal</small><b class="cmp-own">{native[0]} × {native[1]}</b></span>
          <span class="cmp-t cmp-ts"><small>Stretched</small><b class="cmp-k">1.33× wider</b></span>
          <i class="cmp-l" aria-hidden="true"><svg viewBox="0 0 38 38"><path d="M6 19l7-6v4.500h12V13l7 6-7 6v-4.500H13V25z" fill="#fff"/></svg></i>
          <span class="cmp-d" aria-hidden="true">Drag to compare</span>
          <span class="cmp-c">VALORANT footage: Riot Games</span>
        </div>
        <div class="cmp-b" role="group" aria-label="Stretched resolution">
{sizes}
        </div>
      </div>
      <script src="../assets/compare.js" defer></script>"""


def stretch_page():
    slug = "best-stretched-resolution-valorant"
    v = valorant_game()
    levels = v.presets_for(1920, 1080)
    by_note = {p.note: p for p in levels}
    classic = by_note["Classic 4:3"]
    head = ["Your screen"] + [f"{p.note} ({p.aspect})" for p in levels]
    rows = []
    for sid, name, w, h in SCREENS:
        sizes = v.presets_for(w, h)
        rows.append((f"screen-{sid}", f"<b>{e(name)}</b>",
                     *[(f"<b>{p.width} × {p.height}</b>" if p.note.startswith("Classic") else f"{p.width} × {p.height}")
                       for p in sizes]))
    level_rows = [(None, f"<b>{e(p.note)}</b>", e(p.aspect), f"{p.width} × {p.height}",
                   f"{round((1 - p.width / 1920) * 100)}% fewer pixels", e(p.tip)) for p in levels]
    p1440 = {p.note: p for p in v.presets_for(2560, 1440)}["Classic 4:3"]
    p768 = {p.note: p for p in v.presets_for(1366, 768)}["Classic 4:3"]
    faq = [
        ("What is the best stretched resolution for VALORANT?",
         f"For most players {classic.width} × {classic.height} on a 1920 × 1080 screen: the classic 4:3 stretch, "
         f"players look {classic.aspect.replace('×', ' times')}. Keep your screen's own height so the picture stays "
         "sharp; on other screens take the same 4:3 level from the table on this page."),
        ("What is the best stretched resolution for a 1440p monitor?",
         f"{p1440.width} × {p1440.height}: the same 4:3 stretch as 1440 × 1080 on a 1080p screen, at your screen's "
         "full height, so it stays sharp. 1440 × 1080 also works on a 1440p screen but looks softer."),
        ("What stretched resolution should I use on a 1366 × 768 laptop?",
         f"{p768.width} × {p768.height} for the classic 4:3 stretch. Use the laptop screen's own height (768); "
         "custom resolutions on laptops are made in the panel of the chip the screen is connected to, usually Intel "
         "or AMD."),
        ("Is 1280 × 960 better than 1440 × 1080?",
         "Both are 4:3 and make players equally wide. On a 1080p screen 1280 × 960 is lower than the screen's own "
         "height, so the picture is scaled up and looks softer; 1440 × 1080 stays sharp. 1280 × 960 gives a little "
         "more FPS only when the graphics card is the limit."),
        ("Does a stretched resolution give more FPS in VALORANT?",
         "A little, when the graphics card is the limit: 1440 × 1080 has 25% fewer pixels than 1920 × 1080. When the "
         "processor limits the FPS, which is common in VALORANT, the difference is small."),
        ("Do I see less with a stretched resolution?",
         "Yes, a little at the sides: VALORANT keeps the picture's height and fills the wider screen, so players look "
         "wider and the edges of the view are cut. The stronger the stretch, the more is cut."),
    ]
    body = f"""
      <h2 id="table">What is the best stretched resolution for my screen?</h2>
      <p>Pick your screen, then a level. Every size keeps your screen's own height, so the picture stays sharp. The
      classic 4:3 level (bold) is the one to start with. Drag the line to see what it does.</p>
{compare(levels, (1920, 1080), [(name, w, h, v.presets_for(w, h)) for name, w, h in PICK])}
{table("Stretched resolutions for VALORANT by screen and level", head, rows, cls="res text")}
      <p>Not sure what your screen is? Windows › Settings › System › Display › Display resolution shows it (the one
      marked “Recommended”). On 16:10 and ultrawide screens a level means the same widening (players 1.33× wider),
      not the 4:3 shape: 1920 × 1080 on a 2560 × 1080 ultrawide stretches players exactly as much as 1440 × 1080
      does on a 1080p screen. The 4:3 shape itself is 1600 × 1200 on a 1920 × 1200 laptop (players 1.20× wider) and
      1440 × 1080 on a 2560 × 1080 ultrawide (1.78× wider).</p>

      <h2 id="levels">Which stretch level should I pick?</h2>
{table("The four stretch levels on a 1920 × 1080 screen", ["Level", "Players look", "Size", "vs 1920 × 1080", "Who it's for"], level_rows)}
      <p>Start with classic 4:3. If players still feel narrow after a few matches, go one level stronger; if the
      screen edges bother you, go one lighter. Lower sizes such as 1280 × 960 or 1024 × 768 make players just as wide
      as 4:3 but are below your screen's height, so they look softer.</p>

      <h2 id="how">How to use a stretched resolution in VALORANT, step by step</h2>
      <ol>
        <li>Find your screen's own resolution (Windows › Settings › System › Display).</li>
        <li>Pick a size from the table above — for example {classic.width} × {classic.height} on a 1080p screen.</li>
        <li>Create it as a custom resolution in your graphics panel and set GPU scaling to full screen
        (<a href="../valorant-true-stretched/#manual">NVIDIA, AMD and Intel steps</a>).</li>
        <li>In VALORANT › Settings › Video choose <b>Windowed fullscreen</b>, Aspect Ratio Method <b>Fill</b> and
        your screen's own resolution, then close the game.</li>
        <li>Start VALORANT at your normal resolution and switch Windows to the stretched size only after the map has
        loaded — otherwise you get <a href="../valorant-black-bars-fix/">black bars</a>.</li>
      </ol>

      <h2 id="one-click">The one-click way: TrueStretch</h2>
      <p><a href="../">TrueStretch</a> (free, open source) shows these four levels worked out for your own screen on
      its Stretch tab — pick one and press Play stretched. With two monitors each one keeps its own size. It makes the custom resolution, sets the scaling and the
      game settings, stretches only after the map has loaded and goes back to normal in menus. In a match,
      <b>Ctrl+Alt+↑</b> makes players wider and <b>Ctrl+Alt+↓</b> narrower, so you can try every level without
      leaving the game.</p>
      <p><a class="btn btn-red" href="{DOWNLOAD}"><span class="face">Download TrueStretch — free</span></a></p>
      <p><b>Where these sizes come from:</b> this page is generated from the same list TrueStretch uses for its size
      tiles (width = your screen's width ÷ the level, rounded to a multiple of 8, height = your screen's height), so
      the page and the app always agree.</p>

      <h2 id="faq">FAQ</h2>
{faq_html([(q, e(a)) for q, a in faq])}"""
    desc = ("The best stretched resolution for VALORANT on 1080p, 1440p, laptop and 4K screens: 1440 × 1080 and every "
            "other level, without black bars. Updated Dec 2026.")
    tldr = (f"<b>Short answer:</b> on a 1920 × 1080 screen the best stretched resolution for most players is "
            f"<b>{classic.width} × {classic.height}</b> (classic 4:3, players {classic.aspect}). On a 1440p screen it "
            f"is <b>{p1440.width} × {p1440.height}</b>. Always keep your screen's own height so the picture stays "
            "sharp — the table below has every screen and level.")
    graph = [article(slug, "Best Stretched Resolution for VALORANT", desc),
             breadcrumb(slug, "Best stretched resolution for VALORANT"), faq_ld(faq)]
    return shell(slug, title="Best Stretched Resolution for VALORANT (2026): Every Screen", description=desc,
                 og_title="Best Stretched Resolution for VALORANT (2026)", graph=graph, label="Guide · VALORANT",
                 h1="Best stretched resolution for VALORANT (2026)", tldr=tldr, body=body)


# ---- NVIDIA custom resolution --------------------------------------------------------------------------------
NVIDIA_HELP = ("https://www.nvidia.com/content/Control-Panel-Help/vLatest/en-us/mergedProjects/Display/"
               "Manage_Custom_Resolutions_Page.htm")


def nvidia_page():
    slug = "nvidia-custom-resolution-valorant"
    v = valorant_game()
    sizes = {name: {p.note: p for p in v.presets_for(w, h)}["Classic 4:3"]
             for name, w, h in (("1080p", 1920, 1080), ("1440p", 2560, 1440))}
    p1080, p1440 = sizes["1080p"], sizes["1440p"]
    size = f"{p1080.width} × {p1080.height}"
    problems = [
        ("test-fails", "<b>The test fails or the screen goes black</b>",
         "Your monitor refuses the new signal. Wait: the old picture comes back by itself.",
         "Try again with a lower refresh rate (60 Hz first), then with another entry under Timing › Standard."),
        ("not-listed", "<b>It was saved but isn't in the list</b>", "Windows hasn't read the new size yet, or its box isn't ticked.",
         "Tick the size in the Customize window, press OK, then restart the PC once."),
        ("no-entry", "<b>There is no Display section, or your screen is missing</b>",
         "Your screen isn't connected to the NVIDIA card. Common on laptops: the built-in screen often runs on the "
         "Intel or AMD chip.", "Make the size in that chip's panel, or use an external monitor on the NVIDIA port."),
        ("greyed", "<b>Customize is greyed out</b>",
         "Players report this with very fast 4K and 1440p monitors that compress the signal (DSC), and while DSR / "
         "DLDSR is on. We found no NVIDIA page that confirms it.",
         "Turn DSR factors off in Manage 3D settings, or lower the refresh rate, and look again."),
        ("bars-sides", "<b>Black bars left and right</b>", "The driver keeps the picture's shape.",
         "Step 3 above: Full-screen scaling on the GPU."),
        ("bars-top", "<b>Black bars top and bottom in a match</b>",
         "VALORANT was started, or went into agent select, while Windows was already stretched.",
         'Start at your normal resolution and switch after the map has loaded: '
         '<a href="../valorant-black-bars-fix/">black bars fix</a>.'),
        ("not-in-game", "<b>The size isn't in VALORANT's own menu</b>",
         "It doesn't have to be. The game stays on your normal resolution; only Windows is switched.",
         "Leave VALORANT on Windowed fullscreen + Fill and change the size in Windows."),
        ("gone", "<b>It's gone after a driver update</b>", "A clean driver install removes custom resolutions.",
         "Make it again."),
    ]
    versus = [
        (None, "<b>Make the custom resolution</b>", "Customize window, once per size", "Added for you when you press Play"),
        (None, "<b>Full-screen scaling</b>", "Set it yourself", "Set for you"),
        (None, "<b>VALORANT's settings file</b>", "Edit it for every account", "Written for every account, with a backup"),
        (None, "<b>Switch after the map has loaded</b>", "By hand, every match", "By itself, and back in menus"),
        (None, "<b>The monitor refuses the size</b>", "Try other timings", "Tries a second signal, then the closest size that works"),
        (None, "<b>AMD and Intel</b>", "No, another panel", "Yes"),
        (None, "<b>Price</b>", "Free with the driver", "Free and open source"),
    ]
    faq = [
        ("How do I add a custom resolution for VALORANT in NVIDIA Control Panel?",
         f"NVIDIA Control Panel › Display › Change resolution › Customize, tick Enable resolutions not exposed by the "
         f"display, press Create Custom Resolution, type {size} with your refresh rate, press Test and keep it. Then set "
         "scaling to Full-screen on the GPU."),
        ("Why does my NVIDIA custom resolution test fail?",
         "The monitor doesn't accept the signal the driver made for that size. Use a lower refresh rate or another timing "
         "standard. If the monitor refuses them all, use a 4:3 size it already offers, such as 1280 × 960 or 1024 × 768."),
        ("Why is the custom resolution not showing up in VALORANT?",
         "For true stretched it isn't needed there. VALORANT stays on your normal resolution in Windowed fullscreen with "
         "Fill, and Windows is switched to the custom size after the map has loaded."),
        ("What refresh rate should I use for a custom resolution?",
         "Your monitor's highest, the one you normally use. Go lower only when the test fails."),
        ("Can a custom resolution damage my monitor?",
         "The driver tests a size before saving it, and a monitor that can't show it normally goes black or says out of "
         "range until the old picture returns. NVIDIA still calls the page one for advanced users: change only width, height "
         "and refresh rate, and leave the timing numbers alone."),
        ("Do I need NVIDIA Control Panel for stretched resolution?",
         "No. TrueStretch adds the size to the NVIDIA, AMD or Intel driver itself when you press Play stretched."),
    ]
    body = f"""
      <h2 id="how">How to add a custom resolution in NVIDIA Control Panel</h2>
      <ol>
        <li>Right-click the desktop and open <b>NVIDIA Control Panel</b>, then <b>Display › Change resolution</b>. Pick the
        screen you play on.</li>
        <li>Press <b>Customize…</b>, tick <b>Enable resolutions not exposed by the display</b> and press <b>Create Custom
        Resolution</b>. Type <b>{size}</b> on a 1080p screen or <b>{p1440.width} × {p1440.height}</b> on a 1440p screen, with
        your own refresh rate. Press <b>Test</b> and keep it.
        (<a href="../best-stretched-resolution-valorant/">Sizes for other screens</a>.)</li>
        <li>Open <b>Display › Adjust desktop size and position</b>: Scaling mode <b>Full-screen</b>, Perform scaling on
        <b>GPU</b>, and tick <b>Override the scaling mode set by games and programs</b>. Apply.</li>
        <li>In VALORANT › Settings › Video choose <b>Windowed fullscreen</b> and Aspect Ratio Method <b>Fill</b> at your
        screen's normal resolution. Close the game.</li>
        <li>Start VALORANT at your normal resolution. When the map has loaded, switch Windows to {size} (Settings › System ›
        Display). Switch back before the next agent select.</li>
      </ol>

      <h2 id="problems">Why is my NVIDIA custom resolution not working?</h2>
{table("NVIDIA custom resolution problems in VALORANT and what to do", ["What you see", "Why", "What to do"], problems)}

      <h2 id="versus">NVIDIA Control Panel or TrueStretch?</h2>
      <p>Both give the same picture: the NVIDIA driver does the stretching either way. The difference is who does the
      steps.</p>
{table("True stretched in VALORANT by hand and with TrueStretch", ["Step", "NVIDIA Control Panel", "TrueStretch"], versus)}
      <p>Making a size once and switching by hand works fine if you play now and then. <a href="../">TrueStretch</a> is for
      not having to think about it.</p>
      <p><a class="btn btn-red" href="{DOWNLOAD}"><span class="face">Download TrueStretch — free</span></a></p>

      <h2 id="sources">Where this comes from</h2>
      <p>The Customize window is described in <a href="{NVIDIA_HELP}" rel="nofollow">NVIDIA's own Control Panel help</a> (read on
      20 December 2026). The refused signals and the missing sizes are what TrueStretch runs into when it adds sizes to
      real NVIDIA drivers: one of our test monitors, a 75 Hz HDMI screen, refused every new signal and took the same
      sizes on the signal it already had.</p>

      <h2 id="faq">FAQ</h2>
{faq_html([(q, e(a)) for q, a in faq])}"""
    desc = ("Add a 1440 × 1080 custom resolution in NVIDIA Control Panel for VALORANT, and fix it when the test fails, the "
            "size is missing or you get black bars.")
    tldr = ("<b>Short answer:</b> NVIDIA Control Panel › Display › Change resolution › <b>Customize</b> › <b>Create Custom "
            f"Resolution</b>, type <b>{size}</b>, press Test, then set scaling to <b>Full-screen</b> on the <b>GPU</b>. If "
            "the test fails, your monitor refuses the signal: try a lower refresh rate. If your screen isn't listed, it "
            "runs on your PC's other graphics chip.")
    graph = [article(slug, "NVIDIA Custom Resolution for VALORANT: How To and Fixes", desc),
             breadcrumb(slug, "NVIDIA custom resolution for VALORANT"), faq_ld(faq)]
    return shell(slug, title="NVIDIA Custom Resolution for VALORANT: Not Working? (2026)", description=desc,
                 og_title="NVIDIA Custom Resolution for VALORANT: How To and Fixes", graph=graph, label="Guide · VALORANT",
                 h1="NVIDIA custom resolution for VALORANT: how to add it, and fixes when it doesn't work", tldr=tldr,
                 body=body)


# ---- About ---------------------------------------------------------------------------------------------------
LAPTOPS = [("1920 × 1080 (16:9)", 1920, 1080), ("1920 × 1200 (16:10)", 1920, 1200), ("2560 × 1600 (16:10)", 2560, 1600),
           ("2560 × 1440 (16:9)", 2560, 1440), ("1366 × 768 (16:9)", 1366, 768)]


def laptop_page():
    slug = "stretched-resolution-laptop-valorant"
    v = valorant_game()
    rows = [(None, f"<b>{e(name)}</b>", *[f"{p.width} × {p.height}<br>{e(p.aspect)}" for p in v.presets_for(w, h)]) for name, w, h in LAPTOPS]
    full, tall = {p.note: p for p in v.presets_for(1920, 1080)}["Classic 4:3"], v.presets_for(1920, 1200)[0]
    faq = [
        ("Can you play stretched resolution on a laptop in VALORANT?",
         "Yes. The steps are the same as on a desktop PC, but you make them in the panel of the graphics chip your screen is connected to. On "
         "many gaming laptops the built-in screen runs on the Intel or AMD chip, even though VALORANT runs on the NVIDIA card."),
        ("Why is there no Display section in NVIDIA Control Panel on my laptop?",
         "Because no screen is connected to the NVIDIA card. The built-in screen runs on the Intel or AMD chip, so custom resolutions and "
         "scaling for it are set in Intel's or AMD's own panel. An external monitor on a port wired to the NVIDIA card brings the section back."),
        ("What is the best stretched resolution for a 1920 × 1200 laptop?",
         f"{tall.width} × {tall.height} is the true 4:3 size and makes players {tall.aspect.replace('×', ' times')}. For the same widening as "
         "1440 × 1080 on a normal monitor (1.33 times), take 1440 × 1200. Both keep the screen's own height, so the picture stays sharp."),
        ("Why do I get black bars only on my laptop screen?",
         "The scaling is set in the wrong panel. If the screen runs on the Intel chip, NVIDIA's scaling setting has no effect on it: set "
         "Scale to Stretch in Intel's panel, or Scaling Mode to Full Panel in AMD's."),
        ("Does stretched give more FPS on a laptop?",
         "A little when the graphics chip is the limit, because there are fewer pixels to draw. VALORANT is usually limited by the "
         "processor, so staying plugged in with Windows' power mode on Best performance matters more."),
    ]
    chips = [(None, "<b>Intel</b>", "Intel Graphics Command Center or Intel Graphics Software", "Display › Custom resolution, then Scale: <b>Stretch</b>"),
             (None, "<b>AMD</b>", "AMD Software: Adrenalin", "Settings › Display › Custom Resolutions, then GPU Scaling <b>On</b>, Scaling Mode <b>Full Panel</b>"),
             (None, "<b>NVIDIA</b>", "NVIDIA Control Panel", 'Display › Change resolution › Customize, then Scaling <b>Full-screen</b> on the <b>GPU</b> '
              '(<a href="../nvidia-custom-resolution-valorant/">every step</a>)')]
    body = f"""
      <h2 id="see">What does it look like on a laptop screen?</h2>
      <p>Pick your screen, then a size. Many newer laptops are 16:10, so their sizes are different from a desktop monitor's.</p>
{compare(v.presets_for(1920, 1200), (1920, 1200), [(n, w, h, v.presets_for(w, h)) for n, w, h in LAPTOPS])}

      <h2 id="chip">Which graphics chip is my laptop screen connected to?</h2>
      <p>This is the step desktop guides leave out. A gaming laptop often has two graphics chips: VALORANT runs on the fast one, but
      the built-in screen can be wired to the other. Custom resolutions and scaling belong to the chip the <b>screen</b> is on.</p>
      <ol>
        <li>Open Windows <b>Settings › System › Display › Advanced display</b>.</li>
        <li>Choose the screen you play on at the top.</li>
        <li>Read the line that says which graphics chip the display is connected to.</li>
      </ol>
{table("Where to make the resolution, by chip", ["Chip", "Program", "What to set"], chips)}

      <h2 id="sizes">Which stretched resolution fits my laptop?</h2>
{table("Stretched resolutions for laptop screens", ["Laptop screen"] + ["Light", "Classic", "Strong", "Extreme"], rows, cls="res text")}
      <p>Every size keeps the screen's own height, so the picture stays sharp. On a 16:10 laptop the true 4:3 size is the lightest one:
      {tall.width} × {tall.height} on 1920 × 1200. For the widening you know from {full.width} × {full.height} on a normal monitor take the classic
      column.</p>

      <h2 id="how">How to play stretched on a laptop, step by step</h2>
      <ol>
        <li>Plug the charger in. On battery Windows and the graphics card slow down.</li>
        <li>Find the chip your screen is on (above) and create the size in that chip's program.</li>
        <li>Set the scaling to full screen in the <b>same</b> program.</li>
        <li>In VALORANT choose <b>Windowed fullscreen</b>, Aspect Ratio Method <b>Fill</b> and your laptop's own resolution, then close the game.</li>
        <li>Start VALORANT at the normal resolution and switch Windows to the stretched size once the map has loaded. Too early means
        <a href="../valorant-black-bars-fix/">black bars</a>.</li>
      </ol>

      <h2 id="monitor">Laptop with a second monitor</h2>
      <p>The monitor is a screen of its own: it can be on another chip, and it needs its own size. A size made for a 1080p monitor is too low
      for a 1920 × 1200 laptop screen and looks soft there. Some HDMI and USB-C ports are wired straight to the fast card and some run
      through the built-in chip; Advanced display shows it for every screen.</p>

      <h2 id="one-click">The one-click way: TrueStretch</h2>
      <p><a href="../">TrueStretch</a> (free, open source, a third-party app) finds the chip by itself, makes the size there, sets the scaling and switches after
      the map has loaded. Each screen keeps its own size, so the right one is used when you dock or unplug. <b>Laptop Play Mode</b> raises
      Windows' power mode only while VALORANT runs and warns you when the charger comes out.</p>
      <p><a class="btn btn-red" href="{DOWNLOAD}"><span class="face">Download TrueStretch — free</span></a></p>
      <p><b>Where this comes from:</b> the sizes are generated from the list the app itself uses. The chip and port facts are what Windows and the
      three drivers show; laptops differ, so trust Advanced display over any list of models.</p>

      <h2 id="faq">FAQ</h2>
{faq_html([(q, e(a)) for q, a in faq])}"""
    desc = ("Stretched resolution on a laptop in VALORANT: find the graphics chip your screen is on, the right size for 16:9 and 16:10 "
            "screens, no black bars.")
    tldr = ("<b>Short answer:</b> yes, it works on a laptop. Make the custom resolution in the program of the chip your <b>screen</b> is connected to, "
            f"often Intel or AMD and not NVIDIA, and set full-screen scaling there too. Use <b>{full.width} × {full.height}</b> on a 1920 × 1080 laptop and "
            f"<b>{tall.width} × {tall.height}</b> (4:3) or <b>1440 × 1200</b> (wider) on a 1920 × 1200 one.")
    graph = [article(slug, "Stretched Resolution on a Laptop in VALORANT", desc), breadcrumb(slug, "Stretched resolution on a laptop"), faq_ld(faq)]
    return shell(slug, title="VALORANT Stretched Resolution on a Laptop (2026)", description=desc,
                 og_title="Stretched Resolution on a Laptop in VALORANT (2026)", graph=graph, label="Guide · VALORANT",
                 h1="Stretched resolution on a laptop in VALORANT (2026)", tldr=tldr, body=body)


# ---- The download page -----------------------------------------------------------------------------------------
SCANNED = ("30 December 2026", "3.8.6", 7, 66, "Microsoft (Wacatac.B!ml), Bkav, CrowdStrike, Elastic, SentinelOne, Symantec and Tamiza")     # read on VirusTotal


def next_steps():
    """What a player meets between Download and the first start, drawn. assets/next.js shows the same block on every page."""
    return """      <div id="next">
        <ol class="nx">
          <li><div class="nx-p" role="img" aria-label="A browser message about TrueStretch.exe with the button Keep marked"><span class="nx-n">1</span>
            <div class="nx-br"><strong>TrueStretch.exe</strong><span>This file isn't commonly downloaded.</span><i class="on">Keep</i> <i>Delete</i></div></div>
            <h3>Your browser may ask</h3>It says so about any program few people have downloaded yet. Choose <b>Keep</b>.</li>
          <li><div class="nx-p" role="img" aria-label="The blue Windows message with More info and Run anyway marked"><span class="nx-n">2</span>
            <div class="nx-ss"><strong>Windows protected your PC</strong>An unrecognized app was prevented from starting.<br><u>More info</u><br>Publisher: Unknown publisher
            <em><i class="on">Run anyway</i> <i>Don't run</i></em></div></div>
            <h3>Windows doesn't know it yet</h3>We have no certificate yet, so the publisher is "unknown". Click <b>More info</b>, then <b>Run anyway</b>.</li>
          <li><div class="nx-p"><span class="nx-n">3</span><img src="../assets/screens/app.webp" width="640" height="400" alt="TrueStretch open on the Stretch tab"></div>
            <h3>It opens</h3>There is nothing to install. A short tour tests the stretch on your own screen.</li>
        </ol>
        <p class="nx-stop"><b>A message that names a virus or a threat is something else.</b> Don't run the file then, and don't turn your antivirus off. Check the file first.</p>
      </div>"""


def download_page():
    slug = "download"
    day, version, hits, scanners, names = SCANNED
    faq = [
        ("Is TrueStretch a virus?",
         f"We say no, and you can check it: all the code is public and GitHub builds every release from it. Some scanners do flag the "
         f"file. On {day}, {hits} of {scanners} scanners on VirusTotal flagged version {version}, Microsoft among them. If you aren't sure, don't run it."),
        ("Why does my antivirus flag TrueStretch?",
         "We think it is because the program is new, has no certificate yet, is packed into one file and changes display settings. That looks "
         "unusual to scanners that guess from a file's shape. We can't see inside them, so this is our best explanation and not a proof."),
        ("Windows deleted TrueStretch.exe. What now?",
         "Leave your antivirus on. Tell us the name it shows on GitHub, with your version. If you want to use TrueStretch anyway, there is a "
         "way without the .exe: it runs the public source code with the official, signed Python."),
        ("Do I have to install TrueStretch?",
         "No. It is one file that runs from wherever you keep it. If you like, it adds itself to the Start menu and to Windows' Installed apps."),
        ("How do I uninstall TrueStretch?",
         "In TrueStretch: Settings, Remove TrueStretch. It puts your PC back first, moves its settings to the Recycle Bin, then opens the "
         "folder that is left so you can press Delete. If it is in your Start menu, Windows' Installed apps has Uninstall too."),
    ]
    scan = [(None, f"<b>{version}</b>, {day}", f"{hits} of {scanners}", names + "."),
            (None, "<b>3.8.4</b>, 28 December 2026", "5 of 70", "Bkav, Elastic, Rising, SentinelOne and Symantec. Microsoft: nothing."),
            (None, "<b>3.8.3</b>, 27 December 2026", "5 of 70", "The same five. Microsoft: nothing."),
            (None, "<b>3.8.1</b>, 26 December 2026", "9 scanners", "Microsoft was one of them (Yomal).")]
    body = f"""
      <p><a class="btn btn-red btn-lg" href="{DOWNLOAD}"><span class="face">Download for Windows</span></a></p>

      <h2 id="what-you-see">What you see after the download</h2>
{next_steps()}

      <h2 id="check">Is my file the real one?</h2>
      <p>Drop the file here. Your browser compares it with the list GitHub keeps of every file we published. The file stays on your PC.</p>
      <label class="chk" id="chk"><input type="file" accept=".exe" aria-describedby="chk-t"><strong>Drop TrueStretch.exe here</strong><span id="chk-t" aria-live="polite">or click to
      choose it from your Downloads</span></label>
      <p id="chk-now" hidden>Newest version: <b id="chk-v"></b>, SHA-256 <code id="chk-sha"></code>. <a id="chk-vt" href="https://www.virustotal.com/" rel="nofollow">See what
      70 virus scanners say about it</a>.</p>
      <p>This shows that nobody changed the file on its way to you. It doesn't replace a virus scanner.</p>

      <h2 id="scanners">What do virus scanners say?</h2>
      <p>Some flag it. These are the numbers from VirusTotal, which runs a file through about 70 scanners. We believe the hits are false alarms, and we
      show them so you can decide yourself.</p>
{table("TrueStretch on VirusTotal", ["Version and day", "Flagged by", "Which"], scan, cls="res text")}
      <p>The code is on <a href="https://github.com/candyqueenjr/TrueStretch">GitHub</a>, and every release is built there from that code. If your scanner
      complains, <a href="https://github.com/candyqueenjr/TrueStretch/issues/new/choose">tell us the name it shows</a>.</p>

      <h2 id="smart-app-control">Smart App Control blocks it</h2>
      <p>Smart App Control on Windows 11 stops programs without a certificate and has no "run anyway". Leave it on. TrueStretch also runs without the .exe:
      the <a href="../#faq">questions on our front page</a> have the one line to paste.</p>

      <h2 id="remove">How to remove TrueStretch</h2>
      <ol>
        <li>Open <b>Settings</b> in TrueStretch and press <b>Remove</b>, or use <b>Uninstall</b> in Windows' Installed apps.</li>
        <li>Look at the list of what goes back: VALORANT's files, Optimize Max, monitor drivers, your resolution. Press <b>Remove TrueStretch</b>.</li>
        <li>A window opens with the folder that is left. Press <b>Delete</b>. Windows doesn't let a running program delete itself, so that key is yours.</li>
      </ol>
      <p>If something couldn't be put back, TrueStretch stays, because it keeps your old values.</p>

      <h2 id="faq">FAQ</h2>
{faq_html([(q, e(a)) for q, a in faq])}
"""
    desc = ("Download TrueStretch for VALORANT and see what Windows shows next. Check that your file is the real one, read what virus scanners say, "
            "remove it.")
    tldr = ("<b>Short answer:</b> download one file and open it. Your browser and Windows may warn you, because the program is new and has no "
            "certificate yet. If a message <b>names a virus</b>, stop and check the file on this page first.")
    graph = [article(slug, "Download TrueStretch: what Windows shows, and how to check the file", desc, about_game=False),
             breadcrumb(slug, "Download"), faq_ld(faq)]
    return shell(slug, title="Download TrueStretch: Is It Safe? Check Your File", description=desc,
                 og_title="Download TrueStretch and check your file", graph=graph, label="Download",
                 h1="Download TrueStretch, and check that it's real", tldr=tldr, body=body)


def spanish_page():
    """The app speaks Spanish since 3.9.0: one complete guide for players who search in Spanish."""
    slug = SPANISH
    game = valorant_game()
    level = {"Light": "Ligero", "Classic 4:3": "Clásico 4:3", "Strong": "Fuerte", "Extreme": "Extremo", "Light 4:3": "Ligero 4:3",
             "Classic": "Clásico"}
    screens = [("1080p", 1920, 1080), ("1440p", 2560, 1440), ("Portátil 1920 × 1200", 1920, 1200), ("4K", 3840, 2160)]
    look = compare(game.presets_for(1920, 1080), (1920, 1080), [(n, w, h, game.presets_for(w, h)) for n, w, h in screens])
    for english, own in {"Your screen": "Tu pantalla", "Compare the normal picture with the stretched one": "Compara la imagen normal con la estirada",
                         "1.33 times wider": "1.33 veces más ancho", "A VALORANT player on the normal screen": "Un jugador de VALORANT en la pantalla normal",
                         "The same player stretched, 1.33 veces más ancho": "El mismo jugador estirado, 1.33 veces más ancho",
                         "<small>Stretched</small>": "<small>Estirado</small>", "Drag to compare": "Arrastra para comparar",
                         "VALORANT footage": "Imágenes de VALORANT", "Stretched resolution": "Resolución estirada", "× wider": "× más ancho",
                         '<div class="see">': '<div class="see" data-wide="más ancho" data-times="veces más ancho">'}.items():
        assert english in look, english
        look = look.replace(english, own)
    for english, own in sorted(level.items(), key=lambda x: -len(x[0])):
        look = re.sub(rf"(\||, ){re.escape(english)}(?=[;\"<])", rf"\1{own}", look)
    rows = [("", f"<b>{e(n)}</b>", *(f"{p.width} × {p.height}<br>{p.aspect.split()[0]}" for p in game.presets_for(w, h)))
            for n, w, h in screens]
    faq = [
        ("¿Cuál es la mejor resolución estirada para VALORANT?",
         "En una pantalla de 1920 × 1080 empieza con 1440 × 1080: es 4:3 y los jugadores se ven 1.33 veces más anchos. Si quieres algo más "
         "suave, 1568 × 1080; si quieres más, 1280 × 1080. Todas mantienen la altura de tu pantalla, así que la imagen sigue nítida."),
        ("¿Por qué me salen barras negras?",
         "O el controlador gráfico no estira la imagen (pon el escalado en Pantalla completa, hecho por la GPU), o VALORANT lee la forma real "
         "16:9 de tu monitor, o la pantalla ha cambiado antes de que cargue el mapa. TrueStretch se ocupa de las tres cosas."),
        ("¿Te pueden banear por jugar estirado?",
         "Nadie puede prometer nada en nombre de Riot. TrueStretch es una aplicación de terceros y Riot no admite oficialmente el estirado de "
         "verdad. Cambia la resolución de Windows, el escalado del controlador, los controladores de monitor y el archivo de ajustes del juego; "
         "nunca lee la memoria del juego ni toca Vanguard. Algunos jugadores han contado sanciones: tú decides."),
        ("¿El estirado da más FPS?",
         "Un poco, si te frena la tarjeta gráfica, porque hay menos píxeles que dibujar. En VALORANT suele frenar el procesador, así que "
         "importan más los ajustes de energía y los programas en segundo plano."),
        ("¿TrueStretch está en español?",
         "Sí, desde la versión 3.9.0. Usa el idioma de tu Windows, y se cambia en la visita guiada o en Ajustes › General › Idioma."),
    ]
    body = f"""      <h2 id="ver">¿Cómo se ve el estirado?</h2>
      <p>Elige tu pantalla y un tamaño, y arrastra la línea.</p>
{look}

      <h2 id="que">¿Qué es la resolución estirada?</h2>
      <p>El juego se dibuja más estrecho, por ejemplo a 1440 × 1080, y la tarjeta gráfica lo estira hasta llenar tu pantalla 16:9. Por eso los
      jugadores se ven más anchos. No cambia el tamaño real del enemigo dentro del juego: cambia cómo lo ves tú, y también se mueve más deprisa
      de lado en tu pantalla.</p>

      <h2 id="tamanos">¿Qué resolución estirada va con mi pantalla?</h2>
{table("Resoluciones estiradas para cada pantalla, y cuánto más anchos se ven los jugadores", ["Tu pantalla", "Primer nivel", "Segundo", "Tercero", "Cuarto"], rows, "res text")}

      <h2 id="como">Cómo jugar estirado en VALORANT, paso a paso</h2>
      <ol>
        <li>Crea el tamaño en el panel de tu gráfica. En NVIDIA: <b>Panel de control de NVIDIA › Pantalla › Cambiar resolución › Personalizar</b>.</li>
        <li>Pon el escalado en <b>Pantalla completa</b>, hecho por la <b>GPU</b>. En AMD: Escalado de GPU activado y Panel completo. En Intel: Estirar.</li>
        <li>En VALORANT elige <b>ventana a pantalla completa</b> y la opción de <b>rellenar</b> en la relación de aspecto. Cierra el juego.</li>
        <li>Desactiva el monitor en el <b>Administrador de dispositivos › Monitores</b>, para que VALORANT no lea la forma 16:9. La pantalla sigue
        funcionando.</li>
        <li>Abre VALORANT con tu resolución normal y cambia Windows al tamaño estirado cuando el mapa haya cargado. Si lo haces antes salen
        <a href="../valorant-black-bars-fix/" hreflang="en">barras negras</a>.</li>
        <li>Al terminar, vuelve a tu resolución normal.</li>
      </ol>

      <h2 id="un-clic">Con un clic: TrueStretch</h2>
      <p><a href="../" hreflang="en">TrueStretch</a> es gratis y de código abierto (Windows 10 y 11; NVIDIA, AMD e Intel) y hace todos esos pasos cuando
      pulsas <b>Jugar estirado</b>: los menús se quedan normales, la partida se estira al cargar el mapa y tu resolución normal vuelve al cerrar el
      juego. Antes de la primera partida lo pruebas en tu propia pantalla. Windows pide permiso de administrador una vez.</p>
      <p><a class="btn btn-red" href="{DOWNLOAD}"><span class="face">Descargar TrueStretch gratis</span></a></p>
      <p>Algunos antivirus marcan el archivo: el {human_date_es(SCANNED[0])}, {SCANNED[2]} de {SCANNED[3]} en VirusTotal con la versión {SCANNED[1]}, Microsoft
      entre ellos. Creemos que son falsas alarmas; <a href="../download/" hreflang="en">aquí puedes comprobar tu archivo</a> (en inglés). Si no
      te fías, no lo abras.</p>
      <p><b>De dónde sale esto:</b> los tamaños vienen de la misma lista que usa la aplicación. Los nombres de los menús son los del panel de cada
      fabricante y pueden cambiar un poco según la versión.</p>

      <h2 id="faq">Preguntas frecuentes</h2>
{faq_html(faq)}"""
    description = ("Resolución estirada en VALORANT sin barras negras: qué tamaño va con tu pantalla, cómo ponerla paso a paso en NVIDIA, AMD e "
                   "Intel, y con un clic.")
    own = article(slug, "Resolución estirada en VALORANT", description)
    own["inLanguage"] = "es"
    return shell(slug, title="Resolución estirada en VALORANT: guía completa (2026)", description=description,
                 og_title="Resolución estirada en VALORANT: guía completa (2026)", lang="es",
                 graph=[own, breadcrumb(slug, "Resolución estirada en VALORANT"), faq_ld(faq)], label="Guía · VALORANT",
                 h1="Resolución estirada en VALORANT (2026)",
                 tldr="<b>Respuesta corta:</b> crea una resolución de <b>1440 × 1080</b> (en una pantalla 1920 × 1080) en el panel de tu gráfica, pon el "
                      "escalado a pantalla completa, y cambia a ese tamaño solo cuando el mapa haya cargado. Los jugadores se ven 1.33 veces más anchos y "
                      "sin barras negras.", body=body)


def human_date_es(text):
    day, month, year = text.split()
    return f"{day} de {language._MONTHS_LONG[month]} de {year}"


def about_page():
    slug = "about"
    data = sync_channels.load()
    em = data["email"]
    desc = ("Who makes TrueStretch, how it is built and tested, where the guides' facts come from, and how to get in "
            "touch.")
    org = {"@type": "Organization", "@id": f"{SITE}#org", "name": "TrueStretch", "url": SITE,
           "logo": f"{SITE}assets/icon-512.png", "email": em["main"], "sameAs": sync_channels.same_as(data),
           "founder": AUTHOR}
    page = {"@type": "AboutPage", "name": "About TrueStretch", "url": f"{SITE}{slug}/", "description": desc,
            "dateModified": UPDATED[slug], "mainEntity": {"@id": f"{SITE}#org"}, "inLanguage": "en"}
    channels = " · ".join(f'<a href="{c["url"]}" rel="me">{e(c["name"])}</a>'
                          for c in sync_channels.live(data))
    body = f"""
      <h2 id="what">What TrueStretch is</h2>
      <p>A free, open-source (GNU GPL v3) Windows 10/11 app for VALORANT players: true stretched resolution in one
      click without black bars on NVIDIA, AMD and Intel, plus Optimize Max for FPS and input delay, match history
      from VALORANT's own statistics, ping to every server, Game Color and a crash and error-code check. One file,
      no account, no ads, no telemetry.</p>

      <h2 id="who">Who makes it</h2>
      <p>TrueStretch is made by <a href="https://github.com/candyqueenjr">candyqueenjr</a>, an independent developer
      who plays VALORANT. It is not made by or affiliated with Riot Games. All of the code is public on
      <a href="https://github.com/candyqueenjr/TrueStretch">GitHub</a> — anyone can read exactly what it does.</p>

      <h2 id="testing">How it's built and tested</h2>
      <ul>
        <li>Every change runs the automated test suite on GitHub before it can be released.</li>
        <li>Every day a full QA run goes through every flow of the app; each update's notes say what was checked
        that day.</li>
        <li>Every release is built by GitHub from the public code and published with its SHA-256 checksum, and the
        app checks that checksum before it updates itself.</li>
        <li>It never reads or changes game memory, never touches Vanguard or Windows security settings, and every
        change it makes can be undone.</li>
      </ul>

      <h2 id="sources">Where the guides' facts come from</h2>
      <ul>
        <li><b>The app's own code.</b> The <a href="../best-valorant-settings/">settings guide</a> and the
        <a href="../valorant-error-codes/">error-code list</a> are generated from the same lists the app uses, so
        they always agree with it.</li>
        <li><b>Riot's support pages</b> for error codes and Vanguard's requirements, linked on each page with the
        date they were read.</li>
        <li><b>The graphics drivers' own control panels</b> (NVIDIA, AMD, Intel) for every menu path.</li>
        <li>Each guide shows when it was last updated and is checked again when VALORANT or a driver changes.</li>
      </ul>

      <h2 id="contact">Contact</h2>
      <ul>
        <li>Feedback: <a href="mailto:{em['feedback']}">{em['feedback']}</a></li>
        <li>Bug reports: <a href="mailto:{em['bugs']}">{em['bugs']}</a> or
        <a href="https://github.com/candyqueenjr/TrueStretch/issues">GitHub issues</a></li>
        <li>Business and press: <a href="mailto:{em['business']}">{em['business']}</a></li>
        <li>Security: <a href="https://github.com/candyqueenjr/TrueStretch/security/advisories/new">report privately
        on GitHub</a></li>
        <li>Follow: {channels}</li>
      </ul>"""
    tldr = ("TrueStretch is a free, open-source VALORANT tool made by an independent developer, "
            "<a href=\"https://github.com/candyqueenjr\">candyqueenjr</a>. The code is public, every release is "
            "built from it by GitHub, and the guides on this site are generated from the app's own data or Riot's "
            "support pages.")
    return shell(slug, title="About TrueStretch: Who Makes It and How It's Tested", description=desc,
                 og_title="About TrueStretch", graph=[page, org, breadcrumb(slug, "About")], label="About",
                 h1="About TrueStretch", tldr=tldr, body=body, og_type="website")


# ---- llms-full.txt -------------------------------------------------------------------------------------------
class _Text(HTMLParser):
    """Readable markdown-ish text of a page's <main> (headings, paragraphs, list items, table rows)."""
    BLOCK = {"p", "li", "h1", "h2", "h3", "tr", "caption", "summary", "dt", "dd"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.buf, self.depth, self.skip, self.tag, self.cells = [], [], 0, 0, None, []

    def handle_starttag(self, tag, attrs):
        if tag == "main":
            self.depth += 1
        if tag in ("script", "style", "svg", "nav"):
            self.skip += 1
        if self.depth and tag in self.BLOCK:
            self.flush()
            self.tag = tag
        if tag in ("td", "th") and self.depth:
            self.buf.append(" | ")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "svg", "nav"):
            self.skip = max(0, self.skip - 1)
        if self.depth and tag in self.BLOCK:
            self.flush()
        if tag == "main":
            self.depth -= 1

    def handle_data(self, data):
        if self.depth and not self.skip:
            self.buf.append(data)

    def flush(self):
        text = " ".join("".join(self.buf).split()).strip(" |")
        if text:
            prefix = {"h1": "# ", "h2": "## ", "h3": "### ", "li": "- ", "tr": "| "}.get(self.tag, "")
            self.out.append(prefix + text)
        self.buf, self.tag = [], None


def page_text(path):
    p = _Text()
    p.feed(path.read_text(encoding="utf-8"))
    p.flush()
    return "\n".join(p.out)


def sitemap_urls():
    return re.findall(r"<loc>([^<]+)</loc>", (ROOT / "docs" / "sitemap.xml").read_text(encoding="utf-8"))


def url_file(url):
    rel = url[len(SITE):]
    return ROOT / "docs" / (rel + "index.html" if rel.endswith("/") or not rel else rel)


def llms_full(pages):
    parts = ["# TrueStretch — full text of truestretch.pro",
             "> Every page of https://truestretch.pro/ as plain text, for AI answer engines and LLM tools. Short "
             "summary and links: https://truestretch.pro/llms.txt. Generated by tools/make_site_pages.py.", ""]
    for url in sitemap_urls():
        rel = url[len(SITE):]
        key = rel.rstrip("/")
        text = page_text_from_html(pages[key]) if key in pages else page_text(url_file(url))
        parts += [f"---\nSource: {url}\n", text, ""]
    return "\n".join(parts).rstrip() + "\n"


def page_text_from_html(text):
    p = _Text()
    p.feed(text)
    p.flush()
    return "\n".join(p.out)


def build():
    pages = {"valorant-error-codes": error_codes_page(), "best-valorant-settings": settings_page(),
             "best-stretched-resolution-valorant": stretch_page(), "about": about_page(),
             "download": download_page(), SPANISH: spanish_page(),
             "nvidia-custom-resolution-valorant": nvidia_page(), "stretched-resolution-laptop-valorant": laptop_page()}
    files = {ROOT / "docs" / slug / "index.html": text for slug, text in pages.items()}
    files[ROOT / "docs" / "llms-full.txt"] = llms_full(pages)
    return files


def main(argv):
    stale = []
    for path, text in build().items():
        current = path.read_text(encoding="utf-8") if path.exists() else ""
        if current == text:
            continue
        rel = path.relative_to(ROOT).as_posix()
        if "--check" in argv:
            stale.append(rel)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="\n")
            print(f"wrote {rel}")
    if stale:
        for rel in stale:
            print(f"{rel} is out of date - run python tools/make_site_pages.py")
        return 1
    if "--check" in argv:
        print("OK - generated pages are up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
