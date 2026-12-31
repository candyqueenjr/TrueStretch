# Changelog

All notable changes to TrueStretch. Versions follow [Semantic Versioning](https://semver.org/).

## [3.9.1] — 2026-12-31

Setups, and one list for the accounts. Patch: the owner's 12-16 rule ("every day, small numbers"); both live on tabs that exist.

### Added
- `setups.py`, `ui/setup_strip.py`, `Engine.use_setup`: size (with the screen it was saved on), Game Color and, on laptops, Play Mode under a name; six at most. The one in use is never stored: it is the one that matches the settings. On a screen of another shape `screensizes.carried` keeps players as wide. *Save as a setup* sits on the picture until the first one exists, then the tiles stand above it. Also in the tray menu.
- *Not my account*: `not_mine` leaves an account out of `aim.findings`; `Finding.key` says which account a finding is about.

### Changed
- The account table under *Advanced* is gone; `ui/aim_tab.py` is the one list of accounts, first on *Game setup*, with the switch that stretches each. *Advanced* keeps the settings folder and the reset.
- `Engine.usual_name`: an account without a name is "Account 2 · EU", numbered once and for good, everywhere instead of its code.
- Website, README, llms.txt: VirusTotal numbers for 3.9.0 (7 of 50, Microsoft among them).

### Fixed
- `IniFile.save` keeps the file's date. "Last played" and the order of the accounts came from it, so after *Play stretched* every account had been played "now".
- `support.create_support_file` copied settings.json and the logs as they are: account codes and the player's own names were in it, although the summary left them out.
- `AimTab.refresh` replaced the row a name was being typed in.
- `Page.settle_now` laid the page out from the outside in with old inner heights: under *Servers* the line below the list could overlap it for a moment (not cured by 3.8.5). Found by the release gate, which failed now and then.
- "Accounts tab" in two messages.

### Tests
- `test_setups` (new, CI). `test_support` looks for codes and names in every file of the zip. `shots3`: `setups`, `setups-changed`, `setups-two`, `live-setups`, `setup:` (four states), `accounts` with a nameless account and someone else's.

### Checked today (full QA, 2026-12-31)

- ✅ **Every code file:** 167 files in 6 folders, 41,288 lines — all compile
- ✅ **Lint (pyflakes) on every file:** no problems
- ✅ **Every app module imports on its own:** yes
- ✅ **Every flow tested:** 53/53 test files, 2,477 checks passed, 0 failed
- ✅ **Code lines the tests run:** 89.3 % of the app (15,477 of 17,329 statements). Least covered: ui/main_window.py 70 %, ui/pages.py 73 %, nvdrs.py 75 %, engine.py 78 %, updater.py 79 %
- ✅ **Website, README, docs:** check_docs + 385 local links on 14 pages (one generated page was out of date, built again)
- ✅ **Every screen:** 475 screenshots (every page, tab and dialog; dark and light; 3 window sizes; and all of them in Spanish) — compared with the last release: of the 40 new and the 184 changed ones, one of every kind looked at

## [3.9.0] — 2026-12-30

The app in Spanish. Minor: a second language is a new part of the app, seven days after 3.8.0.

### Added
- `language.py`: `tr` looks an English text up in `assets/lang/<code>.json`: exact texts, sentences with values in them, several sentences joined at runtime, lists, dates, capitals. `ui/translate.py` wraps the Qt calls that show text, only once another language than English is used. The engine, the log, the support file and the technical report stay English. A text without a translation stays English; a language file that can't be read leaves the app in English.
- `assets/lang/es.json`: about 2,300 texts. *Language* in Settings and on the tour's first page; automatic follows `GetUserDefaultUILanguage`. Said once to players whose Windows is in Spanish.
- `tools/texts.py` reads every text out of the source. `test_language` fails when one has no Spanish line.
- Website: `/resolucion-estirada-valorant/`, generated like the other guides; `compare.js` takes its words from the page.

### Changed
- Release notes may carry `### En español`; `own_language` shows that part in Spanish and leaves it out in English.
- `ping._text`: Riot's Spanish notices first when the app is in Spanish.
- `optimize_page`: a long setting title gets its full line before it wraps.
- Website, README, llms.txt: VirusTotal numbers for 3.8.6 (7 of 66, Microsoft among them).

### Fixed
- `MainWindow._rebuild_pages`: while the old pages were taken away, Optimize was shown for a moment and started a scan on a page about to be deleted. It also waits now while Optimize or a background step is working.
- `undoall`: "Launch & tweaks" hasn't existed since 3.0.
- The tooltip of Classic 4:3 claimed to know what most players use.
- "Starting VALORANT…. The Riot Client", "in your last 1 sessions".

### Tests
- `test_language` (new, CI). `shots3`: `SHOT_LANG=es` lists what came up without a translation. `qa.py`: every screen in Spanish at 900 × 620. `demo.py` uses the app's own sentences.

### Checked today (full QA, 2026-12-30)

- ✅ **Every code file:** 163 files in 6 folders, 40,310 lines — all compile
- ✅ **Lint (pyflakes) on every file:** no problems
- ✅ **Every app module imports on its own:** yes
- ✅ **Every flow tested:** 52/52 test files, 2,412 checks passed, 0 failed
- ✅ **Code lines the tests run:** 89.0 % of the app (15,057 of 16,909 statements). Least covered: ui/main_window.py 70 %, ui/pages.py 73 %, nvdrs.py 75 %, engine.py 77 %, updater.py 79 %
- ✅ **Website, README, docs:** check_docs + 385 local links on 14 pages
- ✅ **Every screen:** 435 screenshots (every page, tab and dialog; dark and light; 3 window sizes; and all of them in Spanish) — every Spanish screen looked at; of the 81 English ones that changed since the last release, one of every kind

## [3.8.6] — 2026-12-29

Something is wrong: pictures instead of a help page. Patch: the owner's 12-16 rule ("every day, small numbers"); it replaces the Troubleshooting window.

### Added
- `repair.py` and `ui/wrong_dialog.py`: eight drawn problems. One function per picture looks why and repairs (`bars`, `letterbox`, `slim`, `blurry`, `stuck`) and returns what it did plus at most one button. An administrator prompt only follows a click that says so, and the game is never closed.
- `sound.py`: Windows' active spatial sound (`Windows.Media.Audio.SpatialAudioDeviceConfiguration`, read-only) next to HRTF of the account played last. A warning only when both are on (Riot, patch notes 7.07 and 8.0). *My PC* has the same row.
- Hotkey page: a live test of the three keys (`MainWindow.key_test`) and which sets are free (`Hotkeys.look`).

### Changed
- Bars above and below in a match: normal and back once, by itself.
- `MainWindow.report_problem`: support file and form in one step.
- `Engine.repair_scaling` says whether Windows took it, so nothing is called repaired when it was refused.

### Fixed
- A size with another height than the screen (blurry) becomes the same stretch at the screen's height.
- *Settings › Hotkeys* names the free sets when a chosen one is taken.

### Removed
- The Troubleshooting list.

### Tests
- `test_wrong` (new, CI) with a fake engine (`demo.FakeEngine`). `shots3`: sixteen `troubleshoot:` pages. `qa.py`: six picture jobs side by side.

### Checked today (full QA, 2026-12-29)

- ✅ **Every code file:** 159 files in 6 folders, 39,347 lines — all compile
- ✅ **Lint (pyflakes) on every file:** no problems
- ✅ **Every app module imports on its own:** yes
- ✅ **Every flow tested:** 51/51 test files, 2,348 checks passed, 0 failed
- ✅ **Code lines the tests run:** 88.7 % of the app (14,708 of 16,586 statements). Least covered: ui/main_window.py 69 %, ui/pages.py 72 %, nvdrs.py 75 %, engine.py 77 %, updater.py 79 %
- ✅ **Website, README, docs:** check_docs + 343 local links on 13 pages
- ✅ **Every screen:** 346 screenshots (every page, tab and dialog; dark and light; 3 window sizes) — compared with the last release: all 32 new ones and every kind of change looked at

## [3.8.5] — 2026-12-28

Download without a scare, and leave without a trace. Patch: the owner's 12-16 rule ("every day, small numbers"); one switch, one row and one window in the app.

### Added
- `place.py` and `ui/remove_dialog.py`: **Remove TrueStretch** (Settings, or Uninstall under Windows' Installed apps, `--uninstall`). `undoall` runs first; if a step fails, TrueStretch stays, because it holds the old values. After the app has closed the settings go to the Recycle Bin, the .exe is put with its unpacked files and Explorer opens with that folder marked. No hidden self-deleting command: that is what scanners look for.
- *In the Start menu* (Settings, and a tick on the tour's last page): a shortcut and an Installed apps entry for this Windows user. The .exe isn't copied or moved for it.
- Website `/download/`: what the browser and Windows show after the download, drawn; a file check in the browser (SHA-256 against every release on GitHub, nothing uploaded); what VirusTotal said, with dates. `assets/next.js` shows the same pictures after a click on Download on every page.

### Changed
- `single.py`: a second start says which version it is. A newer copy takes over; before, the old window came to the front and nothing else happened.

### Fixed
- `updater.roll_back`: when a virus scanner had deleted the new .exe during an update, the previous version wasn't put back and the player had no TrueStretch.exe any more.
- *Start with Windows* pointed at a file that was gone after the .exe had been moved or renamed. `place.follow` puts it right at the next start.
- On a PC without VALORANT the missing Riot Client was listed as a second problem, although it comes with the game.
- Servers: the list and Riot's notices arrive after the page is shown, and the last servers could run into the line below (`ServersTab._settle`).
- `TrueStretch.failed.exe` stayed next to the program after an update that didn't start.

### Tests
- `example_game.py`: an invented install, accounts and log for `test_ui`, `test_omen`, `test_auto` and `test_optimizer`, which read the real game folder before and needed VALORANT on the PC.
- `test_place` (new, CI). `shots3`: `undoall`, `remove`, `remove:nothing`, `remove:last`, `remove:two`, `remove:partial`.

### Checked today (full QA, 2026-12-28)

- ✅ **Every code file:** 155 files in 6 folders, 37,708 lines — all compile
- ✅ **Lint (pyflakes) on every file:** no problems
- ✅ **Every app module imports on its own:** yes
- ✅ **Every flow tested:** 50/50 test files, 2,244 checks passed, 0 failed
- ✅ **Code lines the tests run:** 88.5 % of the app (13,938 of 15,752 statements). Least covered: ui/main_window.py 69 %, ui/pages.py 72 %, nvdrs.py 75 %, engine.py 77 %, updater.py 79 %
- ✅ **Website, README, docs:** check_docs + 341 local links on 13 pages
- ✅ **Every screen:** 314 screenshots (every page, tab and dialog; dark and light; 3 window sizes) — compared with the last release: every screen that really changed looked at (some only differ because an example game now stands in for the real one)

## [3.8.4] — 2026-12-27

Show your friends: the player's own stretch as a picture. Patch: the owner's 12-16 rule ("every day, small numbers"); a button and a small window on the Stretch tab.

### Added
- `ui/share.py`: `draw` makes a 1920 × 1080 or 1080 × 1350 picture (normal, stretched, both sizes, how much wider, Riot's credit) at the same pixels on every PC; `ShareDialog` copies it (read back from the clipboard, tried twice, then said plainly) or saves it as PNG / JPG. `StretchView(share=True)` has the button; hidden during a session, without the game picture and when nothing stretches.
- Website: `assets/compare.js` (out of `site.js`) runs the drag picture on the home page and in the guides; `make_site_pages.compare` builds it from `presets_for`, with a row of screens that starts with the visitor's own. New guide `/stretched-resolution-laptop-valorant/`. `/valorant-true-stretched/` has the picture and two new parts: how to check that it worked, why aim feels different.
- FAQ (website, README): "My antivirus says it's a virus".

### Changed
- Custom tile: size and how much wider. Small window: names the screen when there are two or more.
- Light theme colours, the green on the chosen size and the website's small text have at least 4.5 : 1 contrast.
- Website FAQ: ordered by what players ask, numbers and ids in order.

### Fixed
- `/valorant-true-stretched/` scrolled sideways on phones (long file path).
- "Most popular" / "most players use" for 4:3 had no source and is gone.
- `tools/qa.py` ended with an error code on a console that isn't UTF-8.

### Tests
- `test_share` (new, CI): the picture, the button, copy, save, and the contrast of every text colour in both themes and on the website. `test_ui`, `test_live` extended. `shots3`: `share`, `share:tall`, `share:saved`.

### Checked today (full QA, 2026-12-27)

- ✅ **Every code file:** 149 files in 6 folders, 36,587 lines — all compile
- ✅ **Lint (pyflakes) on every file:** no problems
- ✅ **Every app module imports on its own:** yes
- ✅ **Every flow tested:** 49/49 test files, 2,243 checks passed, 0 failed
- ✅ **Code lines the tests run:** 88.1 % of the app (13,522 of 15,349 statements). Least covered: ui/main_window.py 70 %, ui/pages.py 73 %, nvdrs.py 75 %, engine.py 77 %, updater.py 78 %
- ✅ **Website, README, docs:** check_docs + 292 local links on 12 pages
- ✅ **Every screen:** 302 screenshots (every page, tab and dialog; dark and light; 3 window sizes) — compared with the last release: every changed screen looked at, pure colour changes at one size

## [3.8.3] — 2026-12-26

Every screen, first start: a stretch size of its own for every monitor. Patch: the owner's 12-16 rule ("every day, small numbers"); it lives on the Stretch tab.

### Added
- `screensizes.py`: `width`, `height`, `refresh` and `stretch_test` are kept per monitor (`screen_sizes`, the last 8). `Engine.follow_size` puts the right one in place at a scan, when a screen is picked, before Play, before a stretch and after switching back; never while the desktop is stretched. With the monitor drivers off a monitor is recognised by connector, graphics card and its own resolution. A new screen starts at the same stretch at its own height.
- `ui/screen_strip.py`: the connected screens as tiles above the picture (two or more, or a chosen one that isn't connected). Hidden during a session.
- `MainWindow._screens_moved`: Qt's screen signals, 1.5 s later `Engine.screens_changed`.
- `Valorant.game_folder_in` / `_search_drives` and `MainWindow.find_game`: a folder of the player's own is found one level deep on every hard drive, or shown by hand (*It's on this PC* on the Stretch tab and in the tour). The Riot Client is looked for next to the game.

### Changed
- `Valorant.presets_for`: the level next to the 4:3 shape is exactly 4:3 and the only one named so (16:10 Light 1600 × 1200, 21:9 Extreme 1920 × 1440). 16:9 sizes are unchanged.
- `ResolutionTile.set_compact`: under 1000 px all five sizes stand in one row.
- Welcome tour and Test stretch draw screens in the shape of the player's own; the last tour page shows the next match; the tour fits small screens. "What most pros use" had no source and is gone.
- Advanced › Display has no Monitor row any more.

### Fixed
- The size of the first screen was used on a second one of another height.
- `AmdApi.add_custom_mode` tries the rate in use and slower ones after a refusal (fakes only).
- "Square picture" is only said where the size is square.

### Tests
- `test_screen_sizes` (new, CI). `test_gpu_drivers`, `test_screens`, `test_safety`, `test_ui` extended. `shots3`: `SHOT_SCREENS` invents monitors of any size; pages `:two`, `:unplugged`, `:missing`. `shots_site` uses two example screens.

### Checked today (full QA, 2026-12-26)

- ✅ **Every code file:** 147 files in 6 folders, 35,992 lines — all compile
- ✅ **Lint (pyflakes) on every file:** no problems
- ✅ **Every app module imports on its own:** yes
- ✅ **Every flow tested:** 48/48 test files, 2,194 checks passed, 0 failed
- ✅ **Code lines the tests run:** 87.9 % of the app (13,309 of 15,136 statements). Least covered: ui/main_window.py 70 %, ui/pages.py 73 %, nvdrs.py 75 %, engine.py 76 %, updater.py 78 %
- ✅ **Website, README, docs:** check_docs + 248 local links on 11 pages
- ✅ **Every screen:** 296 screenshots (every page, tab and dialog; dark and light; 3 window sizes) — compared with the last release, every changed one looked at


## [3.8.2] — 2026-12-25

Optimize Max: the answer on one card, settings that changed back, and your own FPS before and after. Patch: the owner's 12-16 rule ("every day, small numbers"); it lives on an existing page.

### Added
- `Optimizer.went_back` / `leave` / `left_ids`: undo entries remember that a change was really in place (`held`), so a scan can tell "changed back" from "never worked". Not reported: a restart that is still due, a new target, an account that is new since then, the power mode of the other power source, rows that are blocked right now.
- `MainWindow._watch_back`: a quiet scan 90 s after the start and every 6 hours, only when Optimize Max has changed something and never while VALORANT starts or runs. Said once per set of settings; a click on the Windows notification opens Optimize. Also on My PC and in *Your changes*.
- `history.before_after` / `verdict` and `ui/fps_chart.py`: matches before and with Optimize Max as one divided picture, on Optimize and on Matches. Under 3 % is called the same; at the player's own FPS limit no percentage is claimed.

### Changed
- `ui/optimize_board.py`: the first card is score now → after, one line per group (one cell per setting, tick for the group, click opens its settings) and one button. The full list with filters and the Technical report is folded under *Show every setting*.
- *To do* counts only what Optimize can do; the game's own settings stand on their own line.
- Rows can link to the part they talk about (`Item.go`): Power, Servers, Matches, Restart now.
- The result card stands right under the first card; the separate before / after sentence in *Your last match* is gone.

### Fixed
- Optimize and Matches each calculated before / after on their own (5 and 10 matches) and could show different percentages.
- Setting a row again on another Windows power plan, or after a new VALORANT account signed in, left that plan or account out of Undo (`Item._merge`).
- Setting a restart row again didn't remind of the restart.
- At 900 px a badge could run into a long row title.
- Map names: Summit, Gauntlet, the Team Deathmatch maps, Basic Training.

### Removed
- `matchperf.compare` (replaced by `history.before_after`).

### Tests
- `test_optimize_board` (new, CI). `test_ui`, `test_matchperf`, `test_history` updated. `tests/demo.py`: one set of example data for `shots3`, `shots_site` and tests.

### Checked today (full QA, 2026-12-25)

- ✅ **Every code file:** 144 files in 6 folders, 35,156 lines — all compile
- ✅ **Lint (pyflakes) on every file:** no problems
- ✅ **Every app module imports on its own:** yes
- ✅ **Every flow tested:** 47/47 test files, 2,115 checks passed, 0 failed
- ✅ **Code lines the tests run:** 87.8 % of the app (12,977 of 14,777 statements). Least covered: ui/main_window.py 70 %, ui/pages.py 73 %, nvdrs.py 75 %, engine.py 76 %, updater.py 78 %
- ✅ **Website, README, docs:** check_docs + 248 local links on 11 pages
- ✅ **Every screen:** 276 screenshots (every page, tab and dialog; dark and light; 3 window sizes) — compared with the last release, every changed one looked at

## [3.8.1] — 2026-12-24

Playing a match: the picture is the live status, plus the small window. Patch: the owner's 12-16 rule ("every day, small numbers"); 3.8.0 was yesterday.

### Added
- `ui/live.py` `describe`: one description of a running session (tone, word, line, keys, factor) for the Stretch tab and the small window; `session.Status` has `word`, `line` and `again`.
- `StretchView.set_live` / `LiveBar`: one whole picture at the factor the desktop really has, label, corners, hotkeys as clickable keys, or one sentence with *Play when I close it*. Offline it draws a plain figure.
- `ui/mini_window.py`: the small window. Opens on a screen the game isn't on, keeps its place (`mini_place`), comes back with the game while `mini_window` is on (two or more screens), `WA_ShowWithoutActivating` then. Never `WindowStaysOnTopHint`.
- `MainWindow.play_when_closed`: starts VALORANT again 6 s after the player closed it (files are saved and set up by then); a second click cancels, it expires after 15 minutes.
- Welcome tour: what it changes, what it never touches, what Riot says. Website FAQ, true stretched guide, README and llms.txt: the same facts with Riot's patch 9.09 note.

### Changed
- The action card is hidden during a session unless something is left to fix, then it stands under the sizes. The title badge is hidden on the Stretch tab during a session. About › Fair play names everything TrueStretch changes.
- *Check again* (VALORANT, My PC) = `MainWindow.check_again`: `scan_pc` in a worker thread with a 20 s limit; `Engine.scan_text` says what was found.
- The Test stretch answer shows on the picture and on the tile.

### Fixed
- `Engine.restore` and `undoall.finish` forget `stretch_test`.
- Neighbour levels are named from the presets, like the tiles (1.23×, not 1.22×).
- `QuietUpdater.why_not`: waits while the small window is open.

### Tests
- `test_live` (new, CI): every session state, the bar, taken hotkeys, offline, play again after closing, Check again, the small window's places and buttons. `test_ui` updated. `shots3`: more `live-*` states and `mini`.

### Checked today (full QA, 2026-12-24)

- ✅ **Every code file:** 140 files in 6 folders, 34,113 lines — all compile
- ✅ **Lint (pyflakes) on every file:** no problems
- ✅ **Every app module imports on its own:** yes
- ✅ **Every flow tested:** 46/46 test files, 2,036 checks passed, 0 failed
- ✅ **Code lines the tests run:** 87.2 % of the app (12,434 of 14,255 statements). Least covered: ui/main_window.py 71 %, ui/pages.py 73 %, nvdrs.py 75 %, engine.py 76 %, ui/matches_page.py 76 %
- ✅ **Website, README, docs:** check_docs + 248 local links on 11 pages
- ✅ **Every screen:** 246 screenshots (every page, tab and dialog; dark and light; 3 window sizes) — compared with the last release, every changed one looked at

## [3.8.0] — 2026-12-23

See your stretch: the owner-approved main screen. Minor number: a new part of the app on its first screen.

### Added
- `ui/stretch_view.py` `StretchView`: normal and stretched side by side on one game picture, both centred on the player, the
  right half widened by `stretch_factor` for this screen; mouse, arrow keys, double click; glides to a new size.
- `scene.py`: the picture is not part of the program. Downloaded once from truestretch.pro (then raw.githubusercontent.com),
  SHA-256 pinned, kept as `%APPDATA%\\TrueStretch\\stretch-picture.jpg`; never with updates switched off. PRIVACY.md updated.
- Welcome tour: the picture on the size step; the small screens of the tour and of Test stretch show it (own drawing offline).
- Website: the same compare picture on the first screen, with size buttons.

### Changed
- Stretch tab: picture and sizes are one block; the status card is on top only when something needs the player or a session
  runs. One problem is shown on one line with its fix.

### Fixed
- Custom size: `NoButtons` left the number 1 px of room in Qt 6.12, so both boxes looked empty.
- The three VALORANT tabs share one scroll position: a tab now opens at its top.
- The checks' "Hide" button unfolded the full list when a problem was shown.
- Website: a table pushed phones into sideways scrolling.

### Tests
- `test_stretch_view` (new): download, wrong and damaged files, fallback address, factors, every panel size, drag, keys, offline.
- `test_ui`: picture and tile name the same factor. `shots3`: `game:valorant:ready / :custom / :offline / :problems`.

### Checked today (full QA, 2026-12-23)

- ✅ **Every code file:** 137 files in 6 folders, 33,131 lines — all compile
- ✅ **Lint (pyflakes) on every file:** no problems
- ✅ **Every app module imports on its own:** yes
- ✅ **Every flow tested:** 45/45 test files, 1,958 checks passed, 0 failed
- ✅ **Code lines the tests run:** 87.5 % of the app (12,105 of 13,841 statements). Least covered: ui/main_window.py 68 %, ui/pages.py 73 %, nvdrs.py 75 %, engine.py 76 %, updater.py 78 %
- ✅ **Website, README, docs:** check_docs + 248 local links on 11 pages
- ✅ **Every screen:** 202 screenshots (every page, tab and dialog; dark and light; 3 window sizes) — looked at one by one

## [3.7.8] — 2026-12-23

Wednesday safety & code health, first slice of the weekly theme "From download to the first stretched match". Patch: the owner's 12-16 rule ("every day, small numbers").

### Added
- `ui/stretch_test.py`: Test stretch as a picture question. `StretchTestDialog` (two `AnswerTile`s, countdown, *Switch back now*), `ScreenPicture` / `draw_screen` (our own drawing), `run(engine, gid, parent)` → `Result(answer, text, mode, back)`. The desktop goes back in a `finally`; the window closes by itself when the engine switched back meanwhile (hotkey, tray, VALORANT starting). Enter and Esc are never an answer.
- `Engine.remember_test` / `test_result`: the answer is kept per monitor (found with `display.locate`, so renumbering doesn't matter) and size in `stretch_test`. Black bars add the check *Your last test showed black bars* (`_test_check`, a warning on the Stretch tab and My PC); a full screen adds "Tested: it fills your screen".
- Welcome tour: a test step with every outcome (fills, fixed and look again, still bars, no answer, driver error, VALORANT open).

### Changed
- Welcome tour: scan and results are one page (`scan_findings` puts each My PC finding on its own row with its fix button); the intro shows normal and stretched side by side; the last page says "One thing left" after black bars and has three tips instead of four.
- `Engine.refresh` = `scan_pc()` (reads only, can run in a worker) + `apply_scan()`. The tour scans in a thread and goes on with the start-up scan after 20 s without an answer. The running state is always asked on the UI thread, so a slow scan can't bring back old news.
- `MainWindow.test_stretch`: black bars → scaling set again → asked to look once more → Troubleshooting only after the second time.
- My PC / Welcome: Vanguard installed but not running is titled "Vanguard anti-cheat isn't running" and is a warning in the tour too (VALORANT won't start until a restart).

### Fixed
- `set_monitor_drivers` clears `_create_tried` / `_resolved`: a custom size the driver refused while the monitor drivers were on was never asked for again until TrueStretch restarted.
- "Vanguard isn't running" no longer shows while VALORANT runs (the PC was read before the game started). Found in today's screenshots.
- Buttons added to the tour's visible scan page could stay hidden until Qt's queued show (`widgets.show_added`, shared with `Page.settle`). Found by today's QA run.

### Tests
- `test_stretch` (new, CI): every answer, countdown, Enter / Esc, VALORANT starting, a failing window, the pictures, the remembered answer per screen and size, the retry after the driver change, scan findings.
- `test_ui`: the tour's test step in every state, Test stretch in the main window, a driver that doesn't answer. `test_flows` updated. `shots3`: `welcome:3-fills / -bars / -still`, `welcome:4-bars / -downloading`, `game:valorant:tested / :bars`, `confirm:change`.
- Real screen: 1920 × 1080 → 1440 × 1080 → 1920 × 1080 through the new test window.

### Checked today (full QA, 2026-12-23)

- ✅ **Every code file:** 134 files in 6 folders, 32,558 lines — all compile
- ✅ **Lint (pyflakes) on every file:** no problems
- ✅ **Every app module imports on its own:** yes
- ✅ **Every flow tested:** 44/44 test files, 1,925 checks passed, 0 failed
- ✅ **Code lines the tests run:** 87.3 % of the app (11,833 of 13,553 statements). Least covered: ui/main_window.py 68 %, ui/pages.py 73 %, nvdrs.py 75 %, engine.py 76 %, updater.py 78 %
- ✅ **Website, README, docs:** check_docs + 247 local links on 11 pages
- ✅ **Every screen:** 178 screenshots (every page, tab and dialog; dark and light; 3 window sizes) — looked at one by one

## [3.7.7] — 2026-12-22

Tuesday feature (roadmap C10, second-monitor check). Patch: the owner's 12-16 rule ("every day, small numbers"); it lives inside the existing *Your screens* card.

### Added
- `truestretch/gpuload.py`: what other programs take from the graphics card, from Windows' `\GPU Engine(*)\Utilization Percentage` counters (pdh.dll, no administrator rights). `Recorder` takes one reading every 20 s in its own thread while a match runs (Windows averages in between, ~1 ms per reading), `snapshot` measures one second for *Check now*. Only the card the game draws on counts; processes of one program are added up, its busiest engine is its share; video and recording are told apart; `window_screens` says which screen a program's window is on. In memory only.
- *Game setup › Your screens*: a row with the result of the last match (or right now), up to four programs and one sentence of advice from 10 %. My PC shows it under *Needs your attention* from 10 % too, with *Show me*.
- `playmode.screens(..., rates=)`: Hz now / possible per screen, `smoother` (another screen has at least 20 Hz more) with *Play on this screen*, and the game's screen running below its full Hz.

### Changed
- *Your screens* is shown on desktop PCs with two or more screens (it was part of the laptop section); the Play Mode cards stay laptop-only.
- A screen on the fast port is no longer recommended when it would cost Hz (60 Hz monitor over a 144 Hz laptop screen).
- My PC's "… supports N Hz" tip opens *Your screens* instead of Windows' display settings.

### Fixed
- **Play on this screen** stored the new screen's name but kept the monitor chosen before (since 3.7.5), so the next refresh went back to the old one. It uses `Engine.choose_screen` now.

### Tests
- `test_gpuload` and `test_settings` (new, CI); `test_ui` extended. `tests/shots3.py`: example screens keep their names in public pictures.
- `tools/qa.py` runs the tests that change nothing side by side and takes the screenshots in four processes; every page must have a picture in both themes.

### Checked today (full QA, 2026-12-22)

- ✅ **Every code file:** 132 files in 6 folders, 31,876 lines — all compile
- ✅ **Lint (pyflakes) on every file:** no problems
- ✅ **Every app module imports on its own:** yes
- ✅ **Every flow tested:** 43/43 test files, 1,874 checks passed, 0 failed
- ✅ **Code lines the tests run:** 86.7 % of the app (11,498 of 13,261 statements). Least covered: ui/main_window.py 66 %, ui/pages.py 73 %, engine.py 74 %, nvdrs.py 75 %, updater.py 78 %
- ✅ **Website, README, docs:** check_docs + 246 local links on 11 pages
- ✅ **Every screen:** 154 screenshots (every page, tab and dialog; dark and light; 3 window sizes) — looked at one by one

## [3.7.6] — 2026-12-21

Monday design (owner's rule "one sentence first, details behind a tooltip or More"; roadmap A15). Patch: the owner's 12-16 rule ("every day, small numbers").

### Added
- `widgets.split_brief` + `BriefLabel`: a description longer than `BRIEF_LIMIT` (120) with more than one sentence shows its first sentence and a *More* / *Less* link; the rest is also the tooltip, `text()` and the accessible description stay the whole text. Sentence ends skip "e.g." / "i.e." / decimals.
- Used by `SettingsGroup.add_row`, `CheckRow` (Aim findings, game checks), My PC findings, Optimize rows (`item.why`), Play mode › Your screens rows and the Matches "What changed your FPS" lines.

### Changed
- Texts that lead with the answer: HP OMEN tip (the setting first), monitor drivers still on ("Nothing to do" first, driver names last), Optimize keyboard shortcut pop-ups (`HOTKEYS_WHY`), laptop built-in screen (`playmode`), Your VALORANT accounts intro (what the ticks do first).
- Shorter: Optimize and Matches page intros, *Stretch automatically in matches* (one line).
- `tools/qa.py`: the docs step no longer fails on the release note's missing "Checked today" alone (A15); check_docs still refuses the release until it is pasted in.
- Code comments use invented monitor names instead of this PC's (A15).

### Tests
- `test_brief` (new, CI): sentence splitting, More / Less, tooltip, escaping, both themes, the rows that use it, the shortened texts.

### Checked today (full QA, 2026-12-21)

- ✅ **Every code file:** 129 files in 6 folders, 30,722 lines — all compile
- ✅ **Lint (pyflakes) on every file:** no problems
- ✅ **Every app module imports on its own:** yes
- ✅ **Every flow tested:** 41/41 test files, 1,771 checks passed, 0 failed
- ✅ **Code lines the tests run:** 85.8 % of the app (11,001 of 12,824 statements). Least covered: ui/main_window.py 66 %, ui/pages.py 73 %, system.py 73 %, engine.py 74 %, settings.py 74 %
- ✅ **Website, README, docs:** check_docs + 246 local links on 11 pages
- ✅ **Every screen:** 148 screenshots (every page, tab and dialog; dark and light; 3 window sizes) — looked at one by one

## [3.7.5] — 2026-12-20

Sunday polish, sync & search (roadmap A14, Audit 2 "Aim", B accounts). Patch: the owner's 12-16 rule ("every day, small numbers").

### Added
- **The chosen screen is the monitor, not `DISPLAYn`.** `display.Display.monitor` (monitor device path; `#?#UID<n>` while Windows gives none), `display.locate(device, monitor)`: same monitor and connector, then the connector while the monitor is unnamed (drivers off / `Default_Monitor`), then the only monitor of the same model, else the name if nothing is known about it. New setting `display_monitor`; `Engine.choose_screen` / `follow_screen` (older choices learn their monitor at the next refresh), `chosen_screen_missing` uses it.
- `session.json` records the stretched `monitor`; `Engine.revert_display`, `_keep_level` and the watchdog resolve it with `display.current_name`, so a renumbering during a match restores the right screen.
- **Account names on the Aim tab:** a pencil per `AccountRow` (inline field, Enter saves), `Engine.rename_account`.
- Website guide `/nvidia-custom-resolution-valorant/` (`make_site_pages.nvidia_page`): how-to, eight problems with fixes, by hand vs TrueStretch, FAQ.

### Changed
- Aim findings lead with what to set and name the account once; the converter is folded (*Show / Hide*).
- Stretch card: the checks line is hidden while a session is starting or running and nothing needs the player.
- Optimize rows: titles up to 250 px stay on one line (Qt wrapped short ones next to the impact text). Mouse check: the circle no longer runs through the caption.
- Optimize: the page gets its new height before it is painted (`Page.settle_now`); after a filter click the rows were squeezed into the old height for a moment.
- Generated guides keep their first `datePublished` (`PUBLISHED`) when they are refreshed.
- PRIVACY.md: the settings and `session.json` hold Windows' ID of the chosen / stretched monitor.

### Tests
- `test_screens` (new, CI): swapped, re-docked, unplugged, replaced, moved and identical monitors, drivers off, older settings, reverting after a renumbering.
- `test_valorant_files` (new, CI): every way VALORANT and the Riot Client are found, downloads in progress, the log, settings files (apply, lock, OMEN copy, restore, reset), Windows tweaks, launch, and paths.py (atomic writes, logging).
- `test_watchdog`, `test_aim`, `test_ui` extended.

### Checked today (full QA, 2026-12-20)

- ✅ **Every code file:** 128 files in 6 folders, 30,558 lines — all compile
- ✅ **Lint (pyflakes) on every file:** no problems
- ✅ **Every app module imports on its own:** yes
- ✅ **Every flow tested:** 40/40 test files, 1,745 checks passed, 0 failed
- ✅ **Code lines the tests run:** 85.7 % of the app (10,953 of 12,776 statements). Least covered: ui/main_window.py 66 %, ui/pages.py 73 %, system.py 73 %, engine.py 74 %, settings.py 74 %
- ✅ **Website, README, docs:** check_docs + 246 local links on 11 pages
- ✅ **Every screen:** 148 screenshots (every page, tab and dialog; dark and light; 3 window sizes) — looked at one by one

## [3.7.4] — 2026-12-19

Saturday new-player flows: from Play stretched to the first match. Patch: the owner's 12-16 rule ("every day, small numbers").

### Added
- **`truestretch/session.py`: one description of what is happening** between Play and the end of the game, used by the card on the *Stretch* tab, the badges, the Play button and the tray tooltip. States: starting, waiting for the Riot Client (after 45 s), first session (and "you're signed in, close VALORANT and press Play stretched"), started without Play stretched, stretching turned off, monitor drivers back on, VALORANT changed its settings, locked resolution, loading, menu, paused, by hand, stretched. The card used to say "Ready to play" while the game was running, and the reason a session didn't stretch was only a message behind the game.
- **`session.LaunchWatch` + `Engine._watch_launch`:** the wait after Play looks at the Riot Client's own process (`Game.launcher_names`). Gone for 20 s (30 s if it never appeared) ends the wait at once; *Starting…* used to block the button for 10 minutes. Still open after 10 minutes is no warning any more ("didn't start in time"): the game may be updating, and the session is set up whenever it starts.
- **Show Riot Client:** after 45 s the Play button asks the Riot Client again (`Engine.show_launcher`), without preparing anything a second time.

### Changed
- **Play checks for the Riot Client first** (`MainWindow._launcher_ready`): when it is missing, the player is offered the download before the administrator prompt and before any file changes. It used to fail after both.
- **Welcome tour while VALORANT is downloading:** "still downloading" instead of "isn't installed on this PC" + *Get VALORANT*; the last step names the button the player really sees, and says to close VALORANT first when it is open. It also follows VALORANT being started or closed.

### Fixed
- **A session TrueStretch never set up no longer switches the desktop.** Started from the Riot Client before Play stretched was ever used, VALORANT's match still flipped the desktop, right after the message "this session isn't stretched". Players who set every file up by hand keep the automatic switch (`Engine._works_unprepared`) and no longer get that message.
- TrueStretch opened while VALORANT is already running never looked at that session at all (`Engine._check_open_game`).

- **NVIDIA: a size the monitor refuses is added on its current signal** (`nvidia.add_custom_resolution`). On a 75 Hz HDMI screen `NvAPI_DISP_TryCustomDisplay` refused every CVT reduced-blanking timing (error -1), so the player got the closest built-in size. The second try keeps the signal the monitor already gets (`NV_TIMING_OVERRIDE_CURRENT`) and lets the card scale; it needs a second after the undone try (`SETTLE_S`). Found by `test_auto` on the real screen.
- **Screen names swapped by Windows** (`Engine._same_screen`): after adding a size, `DISPLAY1` and `DISPLAY2` can trade names. The screen is now found again by its place on the desktop before it is put back, and the player's chosen screen follows.

### Tests
- `test_leftover`: swapped screen names, and the NVIDIA second try (accepted, refused, both refused) with a fake driver.
- `test_session` (new, CI): the launch watch, every text, the engine's waiting / first session / outside start with fakes, plus stretch levels, hotkey and pause, closest size, the size to go back to, locked resolution, retry and recovery.
- `test_ui`: the card, button and tray in each state, the small window's short label, a missing Riot Client changes nothing, the tour during a download and with VALORANT open. `test_flows` updated.
- `shots3`: `game:valorant:live-waiting / -first / -menu / -match` (also `-starting`, `-outside`) and `welcome:2-downloading`.

### Checked today (full QA, 2026-12-19)

- ✅ **Every code file:** 126 files in 6 folders, 29,838 lines — all compile
- ✅ **Lint (pyflakes) on every file:** no problems
- ✅ **Every app module imports on its own:** yes
- ✅ **Every flow tested:** 38/38 test files, 1,655 checks passed, 0 failed
- ✅ **Code lines the tests run:** 84.8 % of the app (10,724 of 12,645 statements). Least covered: ui/main_window.py 66 %, games/valorant.py 69 %, paths.py 70 %, engine.py 73 %, ui/pages.py 73 %
- ✅ **Website, README, docs:** check_docs + 214 local links on 10 pages
- ✅ **Every screen:** 148 screenshots (every page, tab and dialog; dark and light; 3 window sizes) — looked at one by one

## [3.7.3] — 2026-12-18

Friday Optimize Max & performance (roadmap A8). Patch: the owner's 12-16 rule ("every day, small numbers").

### Added
- **Three power-plan rows (`optimizer_more.POWER`), "plugged in" value only, snapshot with scheme / apply / restore / `{"kind": "power"}` fallback like the others:**
  - `cooling` — *Cooling policy* (`SUB_PROCESSOR` / `SYSCOOLPOL` 94d3a615…, 0 Passive "slow the processor before increasing fan speed", 1 Active "increase fan speed before slowing the processor" — Windows' own description). Target Active.
  - `hybrid_sched` — *Games on the fast processor cores* (`SCHEDPOLICY` 93b8b6dc…, Microsoft "SchedulingPolicy" for heterogeneous processors: 0 All, 1 Performant, 2 Prefer performant, 3 Efficient, 4 Prefer efficient, 5 Automatic). Target Automatic; 0–2 count as fine (`ALSO_FINE`). Only on processors with more than one efficiency class (`pcinfo.hybrid_cpu`, GetSystemCpuSetInformation).
  - `disk_idle` — *Hard drive stays awake* (`SUB_DISK` / `DISKIDLE`, seconds, 0 = never). Only when VALORANT's drive is a hard drive (`optimizer_more.install_drive`, one cached Get-PhysicalDisk lookup per drive letter, shared with the *Your PC* storage row). Values shown through `FORMAT` ("Stops after 20 min" / "Never stops").
- **Score preview.** `Optimizer.score(after=ids)`; the score card shows "→ N after Optimize" for the ticked rows (`OptimizePage.score_after`, updated in `update_count`), nothing when no row is ticked or the score wouldn't move.
- **Score change on the result card.** `last_run["score"] = (before, after)`; `ResultCard` shows a "SCORE 74 → 89" badge when it went up.

### Changed
- `optimizer_more._applies`: rows that make no sense on this PC are not listed (fast cores without a hybrid processor, hard-drive sleep on an SSD, **the Intel graphics power plan on a desktop with no screen on the Intel chip** — `intel_screen()`; unknown counts as yes, laptops always keep the row).
- `power_items(pc, engine=None)`; the scan step is called "Power plan: processor, cooling, graphics, USB, PCI Express, Wi-Fi".
- Website: `/best-valorant-settings/` regenerated with the three rows (`make_site_pages.power_target` uses `FORMAT`), updated 2026-12-18.

### Tests
- `test_optimizer_undo` +41: the three rows with a fake plan (absent → no row, to do / optimized values, apply and undo writes, fallback, also-fine values), drive lookup cached and shared, unknown drive / no install / network path, `intel_screen` cases, powercfg aliases, `efficiency_classes` on invented CPU-set buffers, `score(after=…)`.
- `test_ui` +6: score preview for ticked rows, the SCORE badge on the result card.
- `tests/shots3.py`: `fit()` forces a size Windows clamped to the screen height (roadmap A12: 1280 × 1700 came out 1061 px tall); `optimize:everything` shows every row.
- Real PC: Cooling policy and Turn off hard disk after written and put back through powrprof (1 → 0 → 1, 1200 → 0 → 1200) without administrator rights.

### Checked today (full QA, 2026-12-18)

- ✅ **Every code file:** 124 files in 6 folders, 29,078 lines — all compile
- ✅ **Lint (pyflakes) on every file:** no problems
- ✅ **Every app module imports on its own:** yes
- ✅ **Every flow tested:** 37/37 test files, 1,565 checks passed, 0 failed
- ✅ **Code lines the tests run:** 83.7 % of the app (10,440 of 12,470 statements). Least covered: engine.py 63 %, ui/main_window.py 65 %, games/valorant.py 69 %, nvidia.py 70 %, paths.py 70 %
- ✅ **Website, README, docs:** check_docs + 214 local links on 10 pages
- ✅ **Every screen:** 122 screenshots (every page, tab and dialog; dark and light; 3 window sizes) — looked at one by one

## [3.7.2] — 2026-12-17

Thursday simplify (Audit 2 "UI cuts": Advanced, My PC, Power, Aim). Patch: the owner's 12-16 rule ("every day, small numbers").

### Changed
- **VALORANT › Advanced: 7 cards → 4.** `game_page._build_display_tab`: the *Switching back* toggles are rows of the *Display* card ("Switch back when VALORANT closes / when TrueStretch quits"); the *Right now* row is gone (the status bar shows the desktop mode; `normal_combo` tooltip "Your desktop right now: …"); *Windows display settings* is a row of *Graphics driver*; "Set full-screen scaling automatically" → *Fill the screen automatically* with a one-line description and the long text as the row tooltip. `_build_launch_tab`: the Windows tweaks are rows of the *Launching* card (`tweak_group` = that card; the intro paragraph became the rows' tooltip). Fullscreen-optimizations tweak description shortened to one line.
- **Performance › My PC: one folded *For support* card** (`support_box`, *Show / Hide*) instead of the always-open *Technical details* grid (11 paths) and the 200 px *Activity* list; *Copy report* still carries both. Header subtitle and summary line shortened to one sentence each (FPS hint in the tooltip).
- **Power › Your screens:** rows of a well-wired screen hide the repeated "The fastest way: …" line (now the row tooltip); warn/info rows keep their advice. Play Mode's "already Best performance" text is one sentence, the Balanced tip in the tooltip.
- **Aim:** the read-only footnote under the converter moved into the intro tooltip; the converter intro is one sentence ("It starts with the account that signed in last." in its tooltip).

### Tests
- `test_update_ui` (new, CI, 35 checks): background check (offline quiet unless asked, up to date, newer offered once, auto-check off, busy), the bar, the dialog (notes without the hash block, source checkout opens the page, failed download → Try again, progress in MB, success restarts, new version silent → rolled back and still running, start refused), `player_notes`. ui/update.py 55 % → out of the bottom five.
- `test_ui` +16: Advanced Display tab has 2 cards with the toggles inside and no Right now row, Windows display settings inside Graphics driver, every visible sentence ≤ 90 characters, Launching + tweaks one card; My PC support card folded / Show / Hide; screen rows hide only the good-row detail; Play Mode one-sentence text with tooltip; no Aim footnote.
### Checked today (full QA, 2026-12-17)

- ✅ **Every code file:** 124 files in 6 folders, 28,742 lines — all compile
- ✅ **Lint (pyflakes) on every file:** no problems
- ✅ **Every app module imports on its own:** yes
- ✅ **Every flow tested:** 37/37 test files, 1,518 checks passed, 0 failed
- ✅ **Code lines the tests run:** 83.7 % of the app (10,369 of 12,394 statements). Least covered: engine.py 63 %, ui/main_window.py 65 %, games/valorant.py 69 %, nvidia.py 70 %, paths.py 70 %
- ✅ **Website, README, docs:** check_docs + 214 local links on 10 pages
- ✅ **Every screen:** 122 screenshots (every page, tab and dialog; dark and light; 3 window sizes) — looked at one by one

## [3.7.1] — 2026-12-16

Wednesday safety & code health (Audit 2 F10 part 1) plus small-window polish. Patch: the owner's 12-16 rule ("every day, small numbers").

### Safety
- **Updates come only from GitHub.** `updater.trusted(url)`: an update address must be GitHub over HTTPS (`api.github.com`, `github.com`, `codeload.github.com`) or a test server on this PC (`127.0.0.1` / `localhost` / `::1`, used by the compiled-exe release gate). `TRUESTRETCH_UPDATE_URL` / `TRUESTRETCH_SOURCE_ZIP_URL` set to anything else are ignored with a log line, so another program can't point TrueStretch at its own .exe plus a matching checksum. A release whose download or checksum file points outside GitHub is refused ("points to a download outside GitHub"); the checksum file is never read from anywhere else. GitHub's own download redirects (release-assets / codeload) are untouched. Authenticode checking waits for SignPath signing.

### Changed
- **VALORANT › Matches fits a small window.** Below ~860 px of table width the *Limited by* and *Stretch* columns step aside (eight columns used to need a sideways scrollbar at 900 px); every row's tooltip says both ("Limited by graphics card · stretched to 1440 x 1080"), at any size.
- **Performance › Optimize: short NOW / TARGET values stay on one line.** The value column is as wide as a short value needs (up to 180 px) instead of a fixed 110 px, so "Off now, on at sign-in" and "2 of 3 on" no longer wrap into two lines.

### Tests
- `test_watchdog` (new, CI): the guard process with fakes - nothing to undo, broken/missing session file, the player chose to stay stretched, a newer TrueStretch took over, waiting while VALORANT runs, restore of the stored mode + scaling, Windows' saved mode as the fallback (never the stretched one), colour/scaling errors, starting outside TrueStretch's job with fallbacks. watchdog.py 40 % → 92 %.
- `test_gpu_drivers` (new, CI): AMD (ADL) and Intel (IGCL) against fake driver libraries that fill the structures like the real ones - screens, duplicates and inactive outputs skipped, custom resolutions listed/added/refused/already there, Full panel / Stretched scaling, the Intel 1.0 fallback, missing library or function. amd.py 33 % → 100 %, intel.py 49 % → 99 %.
- `test_updater` +20: trusted addresses, untrusted environment overrides ignored, a release pointing outside GitHub refused.
- `test_ui` +6: Matches columns at 900 / 1280 px and their tooltips, the Optimize value width.
### Checked today (full QA, 2026-12-16)

- ✅ **Every code file:** 123 files in 6 folders, 28,411 lines — all compile
- ✅ **Lint (pyflakes) on every file:** no problems
- ✅ **Every app module imports on its own:** yes
- ✅ **Every flow tested:** 36/36 test files, 1,467 checks passed, 0 failed
- ✅ **Code lines the tests run:** 82.4 % of the app (10,197 of 12,375 statements). Least covered: ui/update.py 55 %, engine.py 63 %, ui/main_window.py 65 %, games/valorant.py 69 %, nvidia.py 70 %
- ✅ **Website, README, docs:** check_docs + 214 local links on 10 pages
- ✅ **Every screen:** 122 screenshots (every page, tab and dialog; dark and light; 3 window sizes) — looked at one by one

## [3.7.0] — 2026-12-15

Tuesday feature: a mouse check on the Aim tab (roadmap C7).

### Added
- **Mouse check (`truestretch/mouse.py`, `ui/mouse_dialog.py`).** *VALORANT › Game setup › Aim › Check my mouse* opens a window that registers for Windows Raw Input (mouse, usage page 1/2) only while it is open, counts WM_INPUT reports with movement per quarter-second slot for the busiest mouse, and snaps the median of the busy slots to 125 … 8000 Hz when within 15 %. Live number while measuring, a result after one second of steady movement, *Check again*. The rate is saved as `mouse_hz` / `mouse_checked` in the VALORANT settings.
- **Raw Input Buffer advice.** `aim.read` also reads `EAresBoolSettingName::RawInputBufferEnabled` per account. From 4000 Hz, the dialog and the Aim findings name the accounts that have it off, with *Settings › General › Mouse › Raw Input Buffer* (Riot patch notes 3.07: major gain at 8000 Hz, minor gain with identical input delay on standard mice). 1000 Hz: good, buffer optional. Below 500 Hz: a hint about the mouse's own app. More than one mouse moving is mentioned.
- PRIVACY.md / website privacy: what the mouse check reads and keeps.

### Tests
- `test_mouse` (new, CI): rates 125–8000 Hz from invented timings, uneven timings, pauses, reports without movement, two mice, snapping, every advice case, the setting read per account, the Aim line, the dialog offscreen (listening only while open, result saved once).
- `test_ui`: Check my mouse opens the check, the Aim card shows the rate afterwards, an 8000 Hz mouse names the accounts without Raw Input Buffer, 1000 Hz adds nothing.
- `shots3`: `mouse` and `mouse:8000` dialogs (example reports, no Raw Input registered).

### Checked today (full QA, 2026-12-15)

- ✅ **Every code file:** 121 files in 6 folders, 27,727 lines — all compile
- ✅ **Lint (pyflakes) on every file:** no problems
- ✅ **Every app module imports on its own:** yes
- ✅ **Every flow tested:** 34/34 test files, 1,379 checks passed, 0 failed
- ✅ **Code lines the tests run:** 81.0 % of the app (9,992 of 12,333 statements). Least covered: amd.py 33 %, watchdog.py 40 %, intel.py 49 %, ui/update.py 55 %, engine.py 63 %
- ✅ **Website, README, docs:** check_docs + 214 local links on 10 pages
- ✅ **Every screen:** 122 screenshots (every page, tab and dialog; dark and light; 3 window sizes) — looked at one by one
- Real Windows check: the mouse check received this PC's own mouse reports through Raw Input (window open → listening, closed → stopped).

## [3.6.2] — 2026-12-14

Monday design pass: every page, tab and dialog screenshotted in dark and light at 1280 × 800 and 900 × 620; six rough spots fixed.

### Changed
- **Off switches have an outline (`ToggleSwitch.paintEvent`).** The off track (`surface3`) was barely different from the card behind it on navy; it now gets a 1 px `muted` edge (dimmer when disabled). On switches stay a solid block.
- **`SettingsGroup.add_row` takes a widget as the description.** *VALORANT › Advanced › Your graphics* shows the live GPU line under the title instead of a right-hand column that wrapped into three lines.
- **Welcome tour › Pick your stretched resolution:** the size tiles use `preset.tip` as their tooltip, like the Stretch tab (roadmap A9).
- **Welcome tour › You're all set:** the text no longer starts with "All set." under the "You're all set" heading.
- **Optimize Max › Keyboard shortcut pop-ups:** the "Now" value "Off until the next sign-in" → "Off now, on at sign-in" (what Windows does when the saved flags still have the shortcut on).

### Fixed
- *Performance › Matches* with no matches: the empty-table sentence was elided in the first column ("No finished matche…"); the row now spans every column (`setFirstColumnSpanned`).

### Tests
- `test_guides` (new, CI): which control panel each Open button starts (installed exe vs Store app, AMD missing in plain words), Windows display settings, every driver guide fills in the stretch size (guides.py was one of the least-covered files).
- `test_ui`: off switch outline vs on block, empty matches row spans the table, Your graphics sits under its title, welcome tiles have tooltips, no "all set" twice.

### Checked today (full QA, 2026-12-14)

- ✅ **Every code file:** 118 files in 6 folders, 27,127 lines — all compile
- ✅ **Lint (pyflakes) on every file:** no problems
- ✅ **Every app module imports on its own:** yes
- ✅ **Every flow tested:** 33/33 test files, 1,335 checks passed, 0 failed
- ✅ **Code lines the tests run:** 80.9 % of the app (9,746 of 12,046 statements). Least covered: amd.py 33 %, watchdog.py 40 %, intel.py 49 %, ui/update.py 55 %, engine.py 63 %
- ✅ **Website, README, docs:** check_docs + 214 local links on 10 pages
- ✅ **Every screen:** 118 screenshots (every page, tab and dialog; dark and light; 3 window sizes) — looked at one by one
- Design pass: 84 before-screens (every page, tab and dialog, dark + light, 1280 × 800 and 900 × 620) looked at; 6 problems fixed, after-shots checked.

## [3.6.1] — 2026-12-13

Sunday polish, sync and search: a tooltip per stretch size, one Check again, plain plurals everywhere, a new website guide generated from the app's stretch levels.

### Changed
- **Stretch size tooltips.** `Preset.tip` + `Valorant.STRETCH_TIPS`: one sentence per level (Light / Classic 4:3 / Strong / Extreme) on the size tiles of *VALORANT › Stretch*. The website guide uses the same sentences.
- **One "Check again" on the Stretch tab.** The button under the size tiles called the same `engine.refresh` as the one in the page header; removed.
- **Plain plurals.** `system.count(n, word)`: "1 change" / "3 changes" in Optimize Max apply/undo notifications, "N accounts" in the Inside VALORANT notes, monitor drivers, settings files and shader stutters (was "change(s)", "account(s)" …). Optimize Max's "Couldn't apply" uses `plain_error` instead of the raw exception text.
- **Website: [/best-stretched-resolution-valorant/](https://truestretch.pro/best-stretched-resolution-valorant/)** (generated by `tools/make_site_pages.py` from `presets_for`): every stretch level for 1080p, 1440p, 1366 × 768, 1600 × 900, 1920 × 1200, 4K and ultrawide, who each level is for, a numbered how-to and an FAQ with FAQPage data. Linked from the home page, every guide, README, `llms.txt` and the sitemap.

### Fixed
- `ServersTab._on_status` ignored a live Riot status reply that arrived after `set_demo`: the example data for screenshots and tests could be replaced by this PC's real region notices.

### Tests
- `test_support` (new, CI): the support file keeps only display lines of VALORANT's log, scrubs account ids and links, drops chat and nicknames, finds the Desktop (also in OneDrive), zips logs + settings (support.py was the least-covered file, 0 %).
- `test_ui`: one Check again on the VALORANT page; every size tile has a tooltip; `changes()` / `count()` plurals; no `thing(s)` text left in the app; a late live status reply doesn't replace the example data.

### Checked today (full QA, 2026-12-13)

- ✅ **Every code file:** 117 files in 6 folders, 27,018 lines — all compile
- ✅ **Lint (pyflakes) on every file:** no problems
- ✅ **Every app module imports on its own:** yes
- ✅ **Every flow tested:** 32/32 test files, 1,313 checks passed, 0 failed
- ✅ **Code lines the tests run:** 80.6 % of the app (9,696 of 12,034 statements). Least covered: amd.py 33 %, watchdog.py 40 %, intel.py 49 %, ui/update.py 55 %, guides.py 55 %
- ✅ **Website, README, docs:** check_docs + 214 local links on 10 pages
- ✅ **Every screen:** 118 screenshots (every page, tab and dialog; dark and light; 3 window sizes) — looked at, every one (in contact sheets)
- `tools/qa.py`: root-relative links (the 404 page) are resolved from docs/ (they were reported as broken).

## [3.6.0] — 2026-12-12

Saturday new-player flows pass: VALORANT started outside *Play stretched*, the first session's sign-in, an unplugged chosen screen, and notices for a copy started in the tray.

### Added
- **Start check (`Engine.start_check`).** When the game process appears, TrueStretch checks whether this session can stretch, then says it in one sentence:
  - **Never set up:** a notification the first time (`app.outside_hint_shown`), a routine line after that.
  - **Monitor drivers enabled again:** warning.
  - **The file of the account signed in last (`_session_target`) isn't ready:** the account file no longer has the size, Fill and window mode TrueStretch set (`target_ready`). That session is marked `_not_set_up`: `_follow_match` doesn't switch the desktop, which only flickered the screen. `_after_close` repairs the file as before.
  - **Silent:** after Restore (`undone`), in a first session, and when everything is ready.
- **First-session sign-in (`_watch_first_sign_in`).** Every 5 s during a first session, TrueStretch looks for the new account folder. When it appears, one note says that closing VALORANT and pressing Play stretched gives a stretched game now.
- **`Engine.chosen_screen_missing`.** Play stretched says when the chosen screen isn't connected and the main screen is used. *VALORANT › Advanced › Monitor* lists the saved choice as "Other screen — not connected (using main)" instead of silently showing Main display.

### Changed
- **Start-up notices (hotkeys taken / fallback keys) are now `MainWindow.startup_notices()`.** A copy started with `--minimized` (start with Windows, quiet-update restart) shows them the first time its window opens (`started_in_tray`). Before, it never showed them.
- **`tests/shots_site.py` uses example crash-doctor sessions for mypc.png.** Before, it showed this PC's own session count.

### Tests
- `test_flows`: start check (set up, never set up first time / later, Restore, drivers on, not ready, first session, account signed in last, no account); a match in a not-set-up session doesn't stretch; sign-in note (waits for the folder, every 5 s, once, only in a first session); the chosen screen missing / present / main.
- `test_ui`: an unplugged chosen screen in the Advanced combo; tray start shows the hotkey warning once, when the window first opens.

### Checked today (full QA, 2026-12-12)

- ✅ **Every code file:** 107 files in 6 folders, 25,204 lines — all compile
- ✅ **Lint (pyflakes) on every file:** no problems
- ✅ **Every app module imports on its own:** yes
- ✅ **Every flow tested:** 29/29 test files, 1,249 checks passed, 0 failed
- ✅ **Code lines the tests run:** 80.2 % of the app (9,638 of 12,023 statements). Least covered: support.py 0 %, amd.py 33 %, watchdog.py 40 %, intel.py 49 %, ui/update.py 55 %
- ✅ **Website, README, docs:** check_docs + 49 local links on 3 pages
- ✅ **Every screen:** 118 screenshots (every page, tab and dialog; dark and light; 3 window sizes) — looked at, every one (in contact sheets)
- `tools/qa.py` (new): the daily full QA that produced this list; `check_docs` requires its "Checked today" section in release notes from 3.6.1 on.

## [3.5.0] — 2026-12-11

Friday Optimize Max pass: three real power-plan settings, one row instead of three for the keyboard shortcuts, the result card says what each change does, lighter rows.

### Added
- **Optimize Max › Windows power › Processor maximum state (plugged in).** `PROCTHROTTLEMAX` (Maximum processor state) read and written through powrprof like the other plan rows; target 100 %. Anything lower caps the clock (99 % switches turbo off on many PCs). High impact.
- **Optimize Max › Windows power › Intel graphics power plan (plugged in).** The Intel driver's own power setting (`Intel(R) Graphics Settings › Intel(R) Graphics Power Plan`, GUIDs `44f3beca…` / `3619c3f2…`): Maximum battery life / Balanced / **Maximum performance**. Skipped when the plan hasn't got it (no Intel graphics). When it exists, the *Inside Intel Graphics* list no longer shows its read-only "Power plan for graphics" row: TrueStretch sets it.
- **Optimize Max › Windows power › AMD switchable graphics (plugged in).** `Switchable Dynamic Graphics › Global Settings` (`e276e160…` / `a1662ab2…`): target **Optimize performance**; *Maximize performance* counts as optimized too (`ALSO_FINE`). Skipped when absent. Not verified on AMD hardware (see the journal); a wrong GUID can only mean "no row".
- `powerplan.ALIASES`: `PROCTHROTTLEMAX`. `optimizer_more.SKIP_WHEN_ABSENT` / `ALSO_FINE`.

### Changed
- **One row for the keyboard shortcut pop-ups.** `accessibility_hotkey_items()` returns one `hotkeys` row (was `hotkey_sticky` / `hotkey_filter` / `hotkey_toggle`, three rows with the same sentence). Its value says *On*, *2 of 3 on*, *Off until the next sign-in* or *Off*; a feature in use is named in the note and never touched; apply turns off every shortcut that is on or stored for the next sign-in; the snapshot keeps each shortcut's own original; a `hotkeys` fallback kind puts them back from the undo file alone. Undo entries written by older versions (`hotkey_<id>`) are still restored (`Optimizer.undo`, `accesskeys.feature`).
- **Result card by effect.** After Optimize, one line per effect: the badge says what it improves (MORE FPS, LOWER INPUT DELAY …) and the text names the changes that do it. `summarize()` adds `by_impact`; the badges no longer carry only a count with one long list of names under them.
- **Group notes come from the rows.** `Item.group_note`: one sentence under the group heading. *Inside VALORANT* names the account there once ("Read from Account 1's last VALORANT session …") instead of "(read from Account 1)" on all 14 rows (`riotsettings.group_sentence`). The AMD / Intel panel rows carry the "only inside that program" sentence the same way; the page has no hard-coded group texts any more.
- **No per-row "Technical details".** The hidden block and its toggle are gone from every row (75 rows carried one); every value is in the Technical report, unchanged.
- Scan step label: "Power plan: processor, graphics, USB, PCI Express, Wi-Fi". Dead `os` import / `__all__` entry removed from optimizer.py.

### Tests
- `test_optimizer_undo`: the three new rows with a fake plan (absent → no row / unavailable; 99 % → to do; apply writes; 100 % / Maximum performance / Maximize performance → optimized; power fallbacks; the Intel panel row disappears when the plan has the setting); the merged shortcut row with fake Windows answers (On, 1 of 2 on with a feature in use, stored-for-sign-in, all off, all in use; apply / snapshot / restore / fallback; an old `hotkey_sticky` undo entry).
- `test_accesskeys` (real PC): one row; every free shortcut on → apply → off (live + registry), only the shortcut bit changed, a feature in use untouched, undo identical.
- `test_ingame`: the account is in the group note once, not in the row notes. `test_ui`: the result card names the changes under each effect; no Technical details buttons; the Inside VALORANT sentence appears once.
- `test_powerplan` compares the new rows with `powercfg` (8 of 9 on this PC; AMD absent).

## [3.4.0] — 2026-12-10

Thursday simplify pass (roadmap Audit 2 "UI cuts"): fewer rows, one sentence + tooltip, no empty scroll on the VALORANT page.

### Added
- **Settings › Keep TrueStretch updated** (`Segmented` Automatic / Ask me / Off). It writes the existing `auto_update` + `quiet_update` keys, and `pages.update_mode()` reads them back, so saved choices carry over (check off → Off; check on + quiet off → Ask me).
- **Settings › Report a problem** holds *Support file* and *Open form* side by side (was two rows).

### Changed
- **VALORANT page tab height.** New `FitTabs(QTabWidget)`: `sizeHint`, `minimumSizeHint` and `heightForWidth` follow the open tab. Qt's own `QTabWidget`/`QStackedLayout` take the tallest page, and wrapped labels make the page lay out height-for-width. So the Stretch tab scrolled 1,548 px past its content at 1280×800 (now 104 px), and Advanced 1,548 px (now 878 px).
- **Settings › General.** Removed *Start minimized to the tray*: the Run key already passes `--minimized`, and `main.py` no longer reads `start_minimized`, so a manual start shows the window. Also removed *Switch back after* and *Automatic backups to keep*; `confirm_seconds` / `keep_backups` keep their saved values. Match report and Riot server status are one sentence, with the detail (incl. "only the region code is sent") in the row tooltip.
- **Game Color / Play Mode / Aim.** The intro is one sentence, with the long text in its tooltip. The three "Fair play" / "someone else plays on this PC" footnotes moved into tooltips (Color and Power intro, Aim badge). *Try it* lost its repeated description.
- **Play Mode.** The *VALORANT's own battery limit* row only shows when the limit is on (it's the only state with something to do).
- **Advanced › Launching.** No *Give up waiting after* combo; `launch_timeout_min` (default 10) still applies. *Your graphics* says "stretching now" / "stretch is set when you play". The display number and Windows scaling name are in the tooltip.
- README, website and PRIVACY name the new places (Settings › Report a problem › Support file, Settings › Keep TrueStretch updated).

### Tests
- `test_ui`: update choice ↔ both keys (all three choices and the four saved combinations); the removed rows are gone; the support file and form share one row; short descriptions with tooltips; no footnotes under Color/Power/Aim; no Give up waiting row or driver jargon; every VALORANT tab is as tall as its own content. The Servers ping-board check waits for its loader thread (big real logs took more than 0.3 s).
- `tests/shots3.py`: `SHOT_SCROLL=0.5|1` captures the middle or bottom of long pages.

## [3.3.1] — 2026-12-09

Wednesday safety pass (roadmap Audit 2 F2, F4, F7, F13, F14, F15) plus plain-language errors.

### Fixed
- **Administrator batches report one exit code per command (F4).** `system.run_elevated_each` still uses one UAC prompt, but after each command it appends `index:exit code:` to a file in a fresh `mkdtemp` folder (`call echo %^errorlevel%` expands when that line runs). Checked against the real cmd.exe. Before, `cmd /c "a & b"` only gave back the last command's code. `Optimizer.apply` now judges each admin item by its own commands, so a failed earlier change no longer counts as done or stays in "Your changes". `Optimizer.undo` keeps only the entries whose commands failed. If the code file can't be read, the runner's own exit code is used, as before.
- **Admin timeout keeps the undo entry (F15).** A `TimeoutError` (the elevated command may still finish) is excluded from the phantom-entry cleanup, and the result says to press Check again.
- **Game Color keyed by the monitor (F2).** `Screen.monitor` holds the DisplayConfig monitor device path, and color.json stores it. `put_back()` finds the screen by that path first. It refuses when the old DISPLAYn now belongs to another monitor, and falls back to the only screen left when the stored one is gone. An original for another screen is never overwritten: it moves to a `waiting` list in color.json, which is retried on every restore.
- **Windows shutdown / sign-out (F7).** `QGuiApplication.commitDataRequest` → `Engine.session_ending()` turns Game Color and Play Mode off. Their ticks then pause for 60 s, so a cancelled shutdown simply resumes.
- **Match-report worker (F14).** It no longer calls `notify()` from its thread. A queued `_from_worker` signal adds the message to `engine.history` on the UI thread.
- **Optimize Max undo of VALORANT graphics rows is byte-identical again.** When a settings file had no `[ScalabilityGroups]` section (VALORANT's default `WindowsClient` file after a fresh start), applying added it, and undo removed the values but left an empty header. This run's `test_optimizer` caught it on a real file. The snapshot now records that the section was missing and how the file ended (`IniFile.trailing`), and undo calls `IniFile.drop_section_if_empty`. Undo also runs newest-first, so the change that added the section goes back last.
- **Install watcher back-off (F13).** A `quick_installed` round slower than 0.5 s doubles the interval (15 → 120 s max). A fast round resets it.

### Changed
- **Plain-language errors.** `system.plain_error()` turns raw Windows errors (`[WinError 5] … 'C:\path'`) into one sentence with no file path: access denied, file in use, missing file, disk full, prompt declined. `system.code_words()` does the same for admin exit codes. It's used in Optimize Max results and undo history, Undo everything, the error boxes and the hotkey errors. TrueStretch's own worded errors pass through unchanged.

### Tests
- `test_gamecolor`: re-plugged monitors (the original goes to the same monitor; the old DISPLAYn on another monitor is left alone; the only screen left gets it back) and the waiting list (kept, then restored once the monitor returns).
- `test_optimizer_undo`: per-command results for apply and undo, a cmd.exe stand-in, a real cmd.exe run recording 5 / 3010 / 0 / -2, timeout keeps the entry, plain errors.
- `test_safety`: added-then-undone sections give the same bytes for four file endings (CRLF, blank line at the end, no final newline, empty file); a section still in use is kept.
- `test_ui`: worker messages land on the UI thread; shutdown puts colour/power back and pauses the ticks; the install check backs off and resets.

## [3.3.0] — 2026-12-08

Tuesday feature (roadmap C6): Crash & error doctor in Performance › My PC. Read-only.

### Added
- **`truestretch/doctor.py`.**
  - `explain(text)`: Riot's meaning and fix for a typed error code (`VAN 9003`, `van9001`, `VAL 29`, `29`, `-81`, `VAN: RESTRICTION: 3`). 76 codes and named errors, written from Riot's support pages: the VALORANT error-code list (bare numbers = VAL) and the Vanguard error-code articles (read 2026-12-08). An unknown code links to Riot's guide.
  - `sessions(log_dir)`: whether each recent `ShooterGame*.log` ends with `Log file closed` (format checked on 6 real logs). The live log of a running game is skipped. Results are cached per size and modified time, and only the head and the last 600 bytes are read.
  - `crashes(crash_dir)`: Unreal crash folders in `Saved\Crashes`, with the date and a short cause from `<ErrorMessage>` (graphics driver / video memory / memory / generic). The raw text never leaves the module.
- **My PC › VALORANT crashes & error codes card.** A status line (closed normally / closed unexpectedly N times / crash reports, with advice and an Open crash folder button), plus the "Got an error code?" box with the answer and a Riot's guide link.
- **Troubleshooting.** A new "VALORANT shows an error code" row points to the box.
- **Docs.** PRIVACY (what's read from `Saved\Crashes`), README, website feature card + JSON-LD featureList, llms.txt.

### Tests
- New `tests/test_doctor.py` (29 checks: code parsing, fake logs in the real format, fake crash folders), in CI.
- `test_ui`: the card shows a status, typing a code shows the answer, text without a code asks for one, clearing hides it.

## [3.2.1] — 2026-12-08

Monday design pass: less repeated information, one name per action, plain account words, readable faint text.

### Changed
- **Stretch tab.** The "X works on <screen>" row under the size tiles is hidden when the size simply works (the ready card already says it); an expanding gap keeps the buttons on the right. It still shows a size that isn't narrower than the screen, or one that's created on Play. The size intro is one line (`_size_text`); the "when it switches" detail moved to its tooltip. "Change hotkeys" uses the Ghost button style like its neighbours.
- **Optimize Max score card.** The four counts beside the score are gone; `Segmented.set_text` puts them on the filter tabs. Each count equals the rows that tab shows (To do = to improve + set in game). The card's Reflow breakpoint went 1000 → 700 px, so the buttons stay beside the score at 900 px (card 232 → 170 px tall).
- **One name.** Rescan / Scan again / Re-check display → **Check again** (VALORANT header, Stretch tab, My PC, Optimize, optimizer message).
- **Accounts list.** Column "Stretch setting" → "In VALORANT", with `account_state()` words: Ready — fills the screen / Black bars — Play fixes it / Black bars (not ticked) / Fresh file on next Play. The raw values are in the tooltip.
- **Contrast.** Faint text `#7d8b97` → `#8a97a3` (dark) and `#68717a` → `#5a636c` (light): at least 4.5:1 on surfaces and cards (was 4.0–4.3:1 on cards).
- Website and README screenshots regenerated.

### Tests
- `test_ui`: every re-read button is called Check again; account words for all four states; size row and gap never both visible; a working size isn't repeated; one-line intro with tooltip; filter tabs carry counts matching their rows; score card ≤ 200 px with buttons beside the score at 900 px.

## [3.2.0] — 2026-12-06

Sunday polish: clearer Game Color, Aim and Optimize texts, a hotkeys link where the keys are used, and a new black bars guide.

### Added
- **Stretch tab › Change hotkeys.** A link next to "Stretched resolution" calls the new `MainWindow.open_hotkeys()`. It opens Settings › General and `SettingsPage.show_hotkeys()` scrolls to the Hotkeys group, which sat below the fold at 1280×800.
- **Website: [VALORANT black bars fix](https://candyqueenjr.github.io/TrueStretch/valorant-black-bars-fix/).** A table goes from where the bars are to the cause and the fix, then 4 steps and an FAQ with FAQPage data. Linked from the home page, the true stretched guide, the README, llms.txt and the sitemap.

### Changed
- **Game Color preview.** While Game Color is off, the second strip shows the chosen strength, labelled "If turned on". Before, both strips were identical and the strength buttons seemed to do nothing.
- **Aim findings.** Sensitivity and scoped warnings name the accounts twice instead of four times.
- **Optimize Max › Inside VALORANT.** Row notes no longer repeat the group's "these live in your Riot account" sentence. Each row says where the setting is, plus the account it was read from.
- **True stretched guide.** Its FAQ structured data now lists every question shown on the page (the TPM/Secure Boot question was missing, and one name didn't match).

### Tests
- `tools/check_docs.py` checks every guide page: its JSON-LD must be valid JSON, and every FAQ question shown must be in its FAQPage data.
- `test_ui`: Change hotkeys opens Settings scrolled to Hotkeys; the Game Color preview shows the strength while off.

## [3.1.1] — 2026-12-06

Fix release: a desktop left stretched (and saved by Windows as the normal resolution) after VALORANT closed.

### Fixed
- **Root cause.** A chain of three bugs:
  1. `create_custom_resolution` could leave the desktop at the newly added size (some NVIDIA drivers switch to it) when going back to the old mode failed (fewer refresh rates right after the monitor drivers are disabled).
  2. `prepare()` launched VALORANT on that stretched desktop.
  3. `stretch_now()` (Test stretch) stored the stretched size as `previous`, and `revert_display` switched "back" to it with `persist=True`, saving it in Windows.
- **Desktop always put back.** New `Engine._put_back()` after every custom-resolution attempt. It goes back to the old mode without saving, and falls back to `display.back_to_native()`, which tries every refresh rate of the native size.
- **Stretched sizes are never "previous" or a revert target.** `stretch_now` and `_revert_target` skip them; the target defaults to the native size.
- **Nothing saves a stretched size to Windows.**
  - `display.set_mode(persist=True)` downgrades to a temporary switch for a stretched size, whoever calls it.
  - `displayconfig.set_scaling(save=True)` doesn't save while the screen is at a stretched size.
- **Leftover stretches are fixed automatically.** New `Engine.fix_leftover_stretch()` handles a current or Windows-saved stretched size with no stretch on record. It runs at start, before launch and after the game closes, never while VALORANT runs, and tells the player.
- **New display helpers:** `display.is_stretch_like()`, `native_size()`, `saved_mode()`, `back_to_native()`.
- **No contradictory message.** "Driver can't add X, so it uses X" no longer appears when the size was actually added.
- **No false crash.** A `KeyboardInterrupt` from Windows closing the app isn't logged as a crash any more.

### Tests
- New `tests/test_leftover.py` replays the bug with a fake screen (13 checks). It runs in CI.
## [3.1.0] — 2026-12-05

New-player flows day: welcome tour, driver restart wording, sleep during launch, Optimize restart handling.

### Added
- Welcome tour: the anti-cheat step also reads Riot's TPM 2.0 / Secure Boot rule (`security.check()`); a warning on Windows 11 when something is off.
- Optimize Max: *Restart now* button next to the restart reminder (`system.restart_windows`, `shutdown /r` without `/f`, confirmation first, disabled while VALORANT runs).

### Changed
- Welcome scan rows have three states (`welcome.scan_summary`): good, needs you (warning), handled automatically (info). Monitor drivers still on and no accounts yet are info; the Vanguard row is replaced by "comes with VALORANT" when the game is missing; a download in progress is named.
- Welcome last step: tips depend on whether the game is installed and use the current page names.
- Optimize Max: a scan no longer pre-ticks changes that need a restart (`Item.restart`); a player's own tick is kept.

### Fixed
- A custom size the driver saved but Windows lists only after a restart was reported as "your driver can't add it". `Engine.size_needs_restart()`; the notification, the Play-screen check and the summary line now say "after a restart" and name the size used until then.
- The launch timeout counted time the PC was asleep (`Engine._skip_sleep`: a poll gap over 30 s moves the launch start forward).

### Tests
- New `tests/test_flows.py` (run_all and CI): scan rows, restart-pending size, sleep gap, Optimize pre-ticks. `test_ui.py`: last tour step with and without the game.

## [3.0.0] — 2026-12-04

Second full audit (UI simplification, new-player flows, code review of 2.0.1–2.11.0). Simpler and safer, no new features.

### Changed
- **VALORANT page: 8 tabs → 3.**
  - Stretch · Game setup (Color, Aim, Power on laptops only) · Advanced (Accounts, Display, Launch).
  - `show_tab()` accepts the old names and scrolls to the section.
- **Top navigation: 5 pages → 3.** VALORANT · Performance (Optimize, Matches, Servers, My PC) · Settings.
  - New `TabShell` holds the sub-pages.
  - `navigate("optimize")` and `pages["matches"]` etc. keep working.
  - Servers moved off the VALORANT page into `ServersPage`.
- **One health source on the Play screen.** `engine.checks()` now includes TPM 2.0 / Secure Boot (`security.check()`, blocking on Windows 11). Battery is no longer a check.
- **Not-installed state.**
  - The top button becomes Get VALORANT, or Downloading… while Riot is still downloading.
  - The duplicate card button, the "Show" toggle and the extra "not installed" badges are gone.
- **Notifications.**
  - `notify(..., routine=True)` for stretch/revert: never shown as tray banners, and in the window only while it's active.
  - Warnings while the game is in front go to the tray.
  - Toasts queue instead of replacing each other.
- **Monitor-driver admin prompt.** Explained once first, with Try again after a decline.
- **Stretch tiles from the screen's real size.** `presets_for(native)` on the game page and in the welcome tour; tiles rebuild when the screen changes.
- **Removed the window-mode choice.** Windowed fullscreen is enforced in `prepare()`.
- **Shorter texts.**
  - One-line summary.
  - Matches: labels fixed, chart hidden under 5 matches, Stretch column hidden when unknown.
- **Quit while VALORANT runs asks first.**
- **Settings › Riot server status switch** (`riot_status`). PRIVACY.md and README list both network requests.

### Fixed
- **`engine.restore()`** clears `prepared` and sets `undone`, so the next match no longer stretches and `_after_close` no longer rewrites the files.
- **`Engine.poll()`** runs each step in its own try. A failing log read can't starve Game Color / Play Mode restore.
- **Play Mode is laptop-only.** `PlayMode` adopts a stale `playmode.json` as its own owner.
- **Undo everything** also restores a leftover `color.json`, and has a Play Mode step.
- **Power-plan undo.** Snapshots store the scheme; `write_ac` re-activates only the active scheme.
- **Quiet updates.**
  - Respect `is_busy()` and the match-report worker.
  - `quiet_update_tried` is set only after a successful install.
  - Update handshake: the new version writes `update-started.json`, the old one waits up to 45 s, otherwise `roll_back()` restores the previous exe.
  - `_restart` failures are caught.
- **VALORANT counts as installed only when `VALORANT-Win64-Shipping.exe` exists** (not during the download). The first detection mentions the Vanguard restart.
- **Hotkey toggle in menus** pauses/resumes auto-stretch instead of stretching the desktop.
- **Tray "Play stretched"** is disabled, and `play()` is guarded, when the game isn't installed.

### Tests
- `test_safety.py` covers:
  - poll isolation
  - restore stopping
  - hotkey in menus
  - power undo plan
  - update roll-back and start confirmation
  - 1440p presets
- `test_ui.py` is updated for the new layout.
## [2.11.0] — 2026-12-04

Optimize Max & performance day: readiness for Riot's TPM + Secure Boot rule (VALORANT 13.11), Optimize Max power row in line with Play Mode, clearer Memory integrity row.

### Added
- `truestretch/security.py`: read-only TPM version (`Tbsi_GetDeviceInfo`, no admin) and Secure Boot state (`HKLM\SYSTEM\CurrentControlSet\Control\SecureBoot\State\UEFISecureBootEnabled`; missing value = Legacy/CSM boot = off). `Readiness` with title, detail and Riot's support guides; Windows 11 by build number (22000+).
- My PC: *TPM 2.0 and Secure Boot* row in the VALORANT group (`health.security_row`): good when both are on, warning with *How to turn on TPM* / *How to turn on Secure Boot* / *Open Riot's guides* when something is off, info when Windows doesn't say. TrueStretch never changes security or firmware settings.
- `tests/test_security.py` (run_all and CI): every readiness case, the My PC row and its buttons, a failing read, a read-only probe of the real PC, and the power row with Play Mode on and off.

### Changed
- Optimize Max *Power mode*: with Play Mode on, a power mode below Best performance counts as done ("… · Best while VALORANT runs") and the note explains Play Mode; with Play Mode off the note points to it.
- Optimize Max *Memory integrity is on*: target "On is fine" instead of "Your choice", and the text says it is not part of Riot's rule.

## [2.10.0] — 2026-12-03

Feature day: Laptop Play Mode - full power only while VALORANT runs, battery warnings, screen wiring (ROADMAP C5).

### Added
- **Power tab** on the VALORANT page (`truestretch/playmode.py`, `ui/power_tab.py`):
  - **Full power while VALORANT runs** (`PlayMode`, setting `play_mode`, on by default): Windows' power mode overlay goes to Best performance when the game starts and back to the previous mode when it closes. Only the plugged-in value is changed; on battery nothing is raised. The previous mode is written to `playmode.json` before the change; the next start and the guard process (`playmode.restore_saved`) put it back after a crash. A mode the player picks during the game is left alone. If the charger is out when the game closes, the plugged-in mode is put back as soon as the charger returns. Nothing is done on the High / Ultimate performance plans or when the mode is already Best performance. Footer note *FULL POWER ON*.
  - **Battery warnings** (`BatteryWatch`, setting `battery_warnings`): game started on battery, charger pulled mid-game, charger back, battery at 20% or less with Windows' time estimate, battery saver on. Each once.
  - **Your screens** (`playmode.screens`): which graphics chip drives every screen on a PC with an integrated and a dedicated chip. An external screen on the integrated chip is a warning (laptop: try the other video port; desktop: the cable is in the motherboard port); a screen wired to the dedicated card while the game plays elsewhere gets *Play on this screen*.
  - **VALORANT's own battery limit**, read-only (`EAresBoolSettingName::LimitFramerateOnBattery` of the account that signed in last).
- `Engine._tick_power` (every 2 s): follows the charger, keeps `pc.on_battery` current and refreshes the pages when it changes. `Engine.checks` gains a *Running on battery* line while on battery (shared with My PC's battery row).
- `tests/test_playmode.py` (run_all and CI; fake power calls, temporary files, plus a real power-mode round trip on PCs with the slider, skipped on CI). `tests/test_ui.py`: Power tab at 1280 and 900 px (eight tabs fit), every badge state, screen rows, Play on this screen, battery line on the VALORANT page, engine raise / restore / wait for the charger, warnings on and off, footer, quitting while the game runs. `tests/shots3.py`: `game:valorant:power`, `power-battery`, `power-desktop`; `tests/shots_site.py`: `power.png`.

### Changed
- README: *Laptop Play Mode* row and picture. Website: Play Mode in the *Knows your PC* card.

### Fixed
- `Optimizer.apply` treated exit code 3010 (done, restart needed) of the administrator commands as a failure, while `undo` accepted it. Both accept it now; the change is marked as waiting for a restart.

## [2.9.0] — 2026-12-02

Code-health day: one hotkey module instead of keys hard-wired in eight places, and a fix for phantom Optimize Max undo entries.

### Added
- `truestretch/hotkeys.py`: registers the three global hotkeys as a matching set. On *Automatic* (default) a set with any key held by another program is given back whole and the next is tried (Ctrl+Alt, then Ctrl+Alt+Shift); Ctrl+Shift is never chosen automatically because Ctrl+Shift+Up/Down select text in other programs. When no set is completely free, the first set keeps the keys it got and the missing ones are reported. `label()` gives every text in the window the keys that work.
- Settings → **Hotkeys**: Automatic / Ctrl+Alt / Ctrl+Alt+Shift / Ctrl+Shift, registered at once (`MainWindow.change_hotkeys`), with a status line (warning colour when a key is missing). Setting `hotkeys`; `hotkeys_seen` so the "keys moved" note shows once per change, not at every start.
- `tests/test_hotkeys.py` (run_all and CI, fake RegisterHotKey): fallback, no half sets, never Ctrl+Shift by itself, partial sets, own choice, release. `tests/test_ui.py`: fallback in the real window, Stretch tab / Settings / Troubleshooting texts follow the active keys, picking keys in Settings, missing key shown. `tests/test_optimizer_undo.py`: failed admin change.

### Changed
- Stretch tab, *Stretch automatically in matches*, in-match status, summary line, Troubleshooting, stretch-level and Test stretch messages name the active hotkeys instead of a fixed *Ctrl+Alt*. The start-up warning names the key that is missing and points to Settings → Hotkeys.
- README and website: hotkeys can move or be chosen.

### Fixed
- `Optimizer.apply`: an administrator change that failed and left the value unchanged kept its new undo entry, so *Your changes* listed it, the restart reminder could name it and Undo ran its commands. The entry is now dropped when the re-scan shows the old value; it is kept when the value moved (half done).

## [2.8.0] — 2026-12-01

Feature day: Aim - every account's sensitivity, crosshair and 3D sound side by side (ROADMAP C4).

### Added
- **Aim tab** on the VALORANT page (`truestretch/aim.py`, `ui/aim_tab.py`), read-only:
  - Per account, from `…\Saved\Config\<account>\Windows\RiotUserSettings.ini`: `MouseSensitivity`, `MouseSensitivityADS`, `MouseSensitivityZoomed`, `EnableHRTF` and the crosshair in use (`SavedCrosshairProfileData`: `currentProfile` → `profiles[].primary` colour, outline, centre dot, inner and outer lines). A missing key is shown as *Game default*, never as a guessed number; an unreadable crosshair document only drops the crosshair.
  - **What differs** (`aim.findings`), compared with the account that signed in last: a different sensitivity (how many times faster or slower, both turn distances, the number to type and where), a different scoped multiplier, 3D sound on for some and off for others, different crosshairs (a note, not a warning). Sensitivities within half a percent count as the same. The differing values are highlighted in the list.
  - **Crosshair preview** (`CrosshairPreview`): the standing-still crosshair painted from the profile, all accounts at the same enlargement.
  - **Turn distance** at the player's mouse DPI (setting `mouse_dpi`, default 800): 360 / (0.07 × sensitivity) counts.
  - **Same aim in other games**: converts both ways between VALORANT (0.07° per count), Counter-Strike 2 and Apex Legends (0.022) and Overwatch 2 (0.0066), with Copy buttons.
- `tests/test_aim.py` (run_all and CI; invented files in a temporary folder): reading, crosshair document incl. damaged ones, formatting, turn distance, conversions there and back, every kind of finding. `tests/test_ui.py`: Aim tab at 1280 and 900 px (seven tabs fit, rows side by side), badge and texts, highlighted values, painted crosshair, converter, clipboard, DPI saved, empty and one-account states, reading through the engine without the default file. `tests/shots3.py`: `game:valorant:aim`, `game:valorant:aim-same`; `tests/shots_site.py`: `aim.png`.

### Changed
- README: *Aim check* row and picture. Website: *Aim check* card; match history and servers share one card so the grid stays 3 × 3.

## [2.7.0] — 2026-11-30

UI/UX day: stretch figures, the tabs first, shorter lists.

### Added
- **Stretch figures** on the resolution tiles (`widgets.draw_figure`, `stretch_factor`; VALORANT page and welcome tour), scaled to the player's own screen shape; no figure when the screen can't be read.
- `tests/test_ui.py`: tab position at 900×620, warning icon, figure widths to scale, toggle knob, update notes, Test stretch dialog, welcome tour install watcher.

### Changed
- The ready-to-play card lives on the Stretch tab (`GamePage._build_action_card`); the tab shows a warning icon while something needs the player. Tabs sit right under the header.
- Optimize rows: impact beside the title, technical details beside the values, no badge that repeats the filter.
- `update.player_notes`: the update window leaves out the heading it already shows and the hash block.
- Welcome tour refreshes itself when the game is installed (*Look again* removed).
- Disabled primary buttons are neutral; *Star on GitHub* on About is no longer red; My PC header matches the other pages; *Server* (Launch & tweaks) is now *Game version*; corrected the fullscreen-optimizations description.
- `tests/shots_site.py` uses a neutral monitor, install and PC, always in the dark theme; app, stretch, optimize, My PC and banner images regenerated.

### Fixed
- Toggle knob drawn over the right edge when on; gap in the Test stretch dialog; *last signed in* cut off; NOW/TARGET captions misaligned when a value wraps.

## [2.6.0] — 2026-11-29

Polish & bundle day: undo everything, one source of truth for what needs attention.

### Added
- **Undo everything** (`undoall.py`, `ui/undo_dialog.py`; Settings → General and Backups): `plan()` lists what is in place (desktop, Game Color, Optimize Max, VALORANT files that differ from their original, disabled monitor drivers, autostart); every chosen step runs, is checked by looking again, and fails on its own. Screen/colour steps on the UI thread, the rest through `run_background`. Files without an original are left alone; the current file is backed up first. `finish()` clears `prepared` and sets `undone`, so neither `_after_close` nor match stretching re-applies anything before the next Play.
- Riot Client watcher (`Valorant.quick_launcher`), *Show my last match* on the Optimize result card (`OptimizePage.show_item`), *GAME COLOR ON* in the footer.
- `tests/test_undoall.py` (run_all and CI); `tests/test_ui.py`: shared verdict, My PC order and folding, Undo everything dialog, Riot Client watcher. `tests/shots3.py`: `undoall`, `undoall:partial`.

### Changed
- **One verdict**: `Check.auto` / `needs_player`; My PC rows take their status from `Engine.checks()` (`health._same_verdict`). Vanguard is checked on the VALORANT page too; a missing Riot Client is a warning on both. Power mode, Game Mode, GPU preference and refresh rate are counted only by Optimize Max (`health.optimizer_row`); the fullscreen-optimizations tip is gone.
- **My PC**: problems first, tips next, passed checks folded into one line.
- Icons have room before button and tab text (`icons.padded`); line icon on the VALORANT tab without the game; no dead buttons on an empty Backups page.

### Fixed
- `Optimizer.undo` ignored the exit code of the elevated commands and dropped the originals after a failure. They are now kept and the failure is reported (0 and 3010 count as done).
- `Engine.monitor` returns None instead of raising when the display can't be read.

### Removed
- `HomePage` (never shown) and the My PC fixes that duplicated Optimize Max.

## [2.5.0] — 2026-11-28

Flows day: updates install by themselves, a game installed later is noticed by itself, a clear "not installed" page.

### Added
- **Quiet updates** (`ui/update.py` `QuietUpdater`, setting `quiet_update`, Settings → Updates → *Install updates by itself*): a newer release found by the background check is downloaded, verified (SHA-256, same `updater.install` as *Update now*) and installed while the window is hidden in the tray or minimized, no dialog is open, no game is running or starting, the desktop isn't stretched, Game Color is off and no background step runs; otherwise it looks again every minute (and 2 s after the window is closed to the tray). A game that starts during the download delays the restart to the next safe moment. The new version starts in the tray (`updater.restart_into(exe, minimized=True)` adds `--minimized`). A failed quiet install is logged and left to *Update now* (not retried for that version). Each version is installed quietly at most once (`quiet_update_tried` in settings), so a mislabelled download can never cause an update loop on every start. The tray balloon is skipped when the update will install quietly.
- **Install watcher** (`Engine._watch_installs`, `Game.quick_installed`, `Valorant.quick_installed`): while a game is missing, a cheap check (Windows uninstall entry, Riot product settings, Riot Client installs list, usual folders on fixed drives; no log reading; ~1 ms) runs every 15 s from the poll; when it answers yes, a full detection runs and the player is told. A game process that starts while marked missing triggers the check on the same poll.
- Tests: `tests/test_ui.py` not-installed page (badge, card, hidden buttons, folded checks, top bar, tooltip), install watcher (interval, cheap check first, full detection after, notification, page/top bar recover, running → immediate check), quiet updates (window open / game running / stretched block it, install + restart in the tray + quit, delayed restart after a game started, failure remembered, setting off, developer checkout, toggle greyed out without update checks). `tests/test_updater.py`: `restart_into` arguments with and without `--minimized`.

### Changed
- **VALORANT page when the game isn't installed**: one card (*Install VALORANT to play* / *VALORANT isn't on this PC yet* / stretch size saved, noticed by itself) with a primary *Get VALORANT* button; Test stretch and Restore normal hidden (unless the desktop is stretched); the "installed" check is left out of the list, the rest folds into *Everything else is ready (N checks passed)* or *Also: …*; header badge *Not installed* (warning) and subtitle *not installed yet*. Before, "not found" appeared five times and two dead buttons were shown.
- Top bar *VALORANT NOT INSTALLED* (warning instead of danger); Play tooltip, welcome results, welcome last step and My PC's game row say TrueStretch notices the install by itself instead of asking for Rescan.
- Update bar: shorter text that wraps, says the update also installs by itself from the tray.
- Welcome scan, results and stretch-size steps run inside one `readcache.reads()` block each.
- README *Updates itself* row and the website card describe quiet updates; the website's FAQ schema text now matches the visible FAQ (Riot status feed).

### Fixed
- The welcome tour showed "VALORANT 13.10" above "Not installed": `Valorant.detect` took the version from a log left behind by an uninstall. The version is now only reported for an installed game.

## [2.4.0] — 2026-11-27

Optimize Max day: results explained, every change listed and undoable without the scan, restart reminders, one new check.

### Added
- **Result card after Optimize** (`ui/optimize_page.py` `summarize`, `ResultCard`): changes made and verified, what they improve (impact counts), the settings changed, failures with their reason, a restart hint; shown at the top of the list until dismissed and scrolled into view on small windows. Before, fixed rows left the default *To do* view and the only feedback was a toast.
- **Your changes** (`ChangesDialog`, button with a count replacing *Undo all* on the score card): every change still in place, newest first, with from → to, group, time, a *Restart to finish* tag and Undo per change; *Undo all* needs a second click.
- **Restart reminder** on the score card (`Optimizer.restart_pending`): changes that need a restart are flagged in the undo file and reminded until Windows' boot time (`GetTickCount64`) is later than the change.
- **Windows Update uploads (Delivery Optimization)** check in *Network* (`optimizer_more.delivery_item`): reads `Get-DOConfig` (DownloadMode / DownloadModeProvider / MaxUploadRatePct); mode 3 (*PCs on the internet*) set by Windows' default or Settings → to do, switched to 1 (*PCs on my local network*) via `HKU\S-1-5-20\…\DeliveryOptimization\Settings\DownloadMode` (administrator, restart); undo restores 3 or deletes the value; set by policy/MDM → information only.
- `tests/test_optimizer_undo.py` (scratch registry key, captured admin commands and power writes: fallback undo byte-identical incl. REG_BINARY and a value that didn't exist, admin undo commands kept, restart reminder vs boot time, change list order, Delivery Optimization states, summary) in `run_all.py` and the CI list. `tests/test_ui.py`: result card (text, fits at 900 px, scrolled into view, dismiss), Your changes (count, rows, two-step Undo all, Undo per row), restart reminder. `tests/shots3.py`: `optimize:result` and `changes` with example data.

### Changed
- **Undo no longer depends on today's scan** (`Item.fallback`, `fallback_backup`, `run_fallback`): each undo entry stores a self-describing backup (registry values incl. binary as hex, power-plan index, power mode) and, for administrator changes, the undo commands. Undo uses the item's own restore when the scan lists it and the stored backup otherwise; entries with neither are reported as failed and kept. Registry, power-plan, power-mode, startup-app, transparency and mouse rows carry one.
- Undo entries also keep group, from, to and impact for the list.

### Fixed
- An Undo button wired with a default argument received Qt's `checked` flag instead of the change id (caught by the new UI test before release; the per-row buttons in the dialog use `_checked=False`).

## [2.3.0] — 2026-11-26

Feature day: Game Color (ROADMAP C3).

### Added
- **Game Color** (`truestretch/gamecolor.py`, `ui/color_tab.py`, new **Color** tab on the VALORANT page): NVIDIA digital vibrance (`NvAPI_GetDVCInfoEx` / `NvAPI_SetDVCLevelEx`, screens matched by `NvAPI_GetAssociatedNvidiaDisplayName`) or AMD saturation (`ADL_Display_Color_Get/Set`, `ADL_DISPLAY_COLOR_SATURATION`) raised only while VALORANT is the foreground window (`GetForegroundWindow` → `QueryFullProcessImageNameW`, checked in the engine's 500 ms poll; no driver call unless something changed).
  - Strengths Light / Medium / Strong / Max = 30 / 50 / 70 / 100 % of the way from the driver's normal level to its maximum (NVIDIA 50 → 65 / 75 / 85 / 100 %).
  - The level before is written to `%APPDATA%\TrueStretch\color.json` (atomic) before anything changes; restored on alt-tab, game exit, switching off, app exit, by the guard process when TrueStretch ends (`restore_saved(only_owner=pid)`), and at the next start after a crash or power cut. A restore the driver refused keeps the file, and turning on again keeps the true original instead of the boosted level.
  - A driver error or unsupported screen (e.g. a laptop panel on the Intel GPU) is reported once and not retried every half second; changing a setting or pressing Preview tries again.
  - Preview (4 s on the desktop, not while VALORANT runs) and a painted before/after colour strip.
- `tests/test_gamecolor.py` (fake driver: foreground logic, strengths, exact restore, crash recovery, guard ownership, failed-restore safety, error handling; plus a real NVIDIA round trip when an NVIDIA screen exists) in `run_all.py` and the CI list. `tests/test_ui.py`: Color tab layout at 900/1280 px, settings saved, engine on/off with the game in front, tab refresh on switch.
- `tests/shots_site.py`: `color.png` (example NVIDIA screen) and `SITE_ONLY=` to write only named images.

### Fixed
- The VALORANT page's tabs refresh when opened (`GamePage._tab_switched`); Accounts, Display and Launch showed what they had at the last engine change. Tabs are addressed by name (`TAB_KEYS`) instead of index numbers.

### Changed
- Website: feature cards "Safe by design" and "Updates itself" merged, new Game Color card; FAQ "Is Game Color allowed?" and an accurate "Does it collect data?" (it also reads Riot's public status feed since 2.1.0). README: Game Color row and screenshot.

## [2.2.0] — 2026-11-25

Code-health day: slow Windows calls off the UI thread, power-plan values through the Windows API, one display query per refresh.

### Added
- **Set in game filter** on the Optimize Max page (the six settings only VALORANT's own menu can change had a count in the header but no filter of their own).
- **Background steps** (`MainWindow.run_background`): the monitor-driver switch (from Play stretched and from the My PC fixes, `Health.background`) runs in a worker thread; the PLAY button reads *Working…* with the step named in the badge next to it, and Play continues by itself when it's done. Errors in the worker are delivered to the UI thread and shown once.
- `truestretch/powerplan.py`: the active power plan through `powrprof.dll` (`PowerGetActiveScheme`, `PowerReadACValueIndex` / `PowerReadDCValueIndex`, `PowerWriteACValueIndex` + `PowerSetActiveScheme`), with powercfg's aliases (`SUB_PROCESSOR`, `PROCTHROTTLEMIN`, `PERFBOOSTMODE`, `CPMINCORES`, `SUB_PCIEXPRESS`, `ASPM`) resolved to GUIDs.
- `truestretch/readcache.py`: a thread-local, per-refresh read cache. `display.list_displays`, `display.available_modes`, `display.mode_accepted`, `displayconfig.monitors` and `monitors.list_monitor_devices` answer from it inside `with reads():` (the window wraps construction and every page refresh in one) and stay live everywhere else, so the engine always reads the screen back fresh after changing it.
- `tests/test_powerplan.py` (GUID handling; every power row's API value compared with `powercfg /qh` where that text exists; a real 100 → 99 → 100 write-and-restore of core parking) and `tests/test_readcache.py` (caching rules, thread isolation, the readers wired through it) — both in `run_all.py` and the CI list. `tests/test_ui.py`: background step states and threading, display-call counts per refresh, the Set in game filter at 900 px.

### Changed
- **Optimize Max power rows read Windows' power API instead of parsing `powercfg` text.** The old parser looked for the English line "Current AC Power Setting Index", which powercfg translates — on every non-English Windows the six rows said *Not in this power plan* and could never be optimized. Apply and undo use the same API (no `powercfg /setactive` round trip).
- **One elevated runner** `system.run_elevated(commands, hwnd, timeout, what)` for the monitor-driver switch and Optimize Max (two copies before, one of them reading the wrong last-error value). A command still running after its time limit raises `TimeoutError` with a sentence instead of surfacing exit code 259; the engine turns that into "Windows is still changing the monitor drivers — wait a moment and press Play stretched again".
- Opening the window ran `QueryDisplayConfig` 33 times and listed the displays 21 times; a VALORANT page refresh 8 / 5, My PC 9 / 6. Each is now once per refresh.

### Removed
- `Engine._nvidia_stretches` (never called).

## [2.1.0] — 2026-11-24

### Added
- **Servers tab** on the VALORANT page (`ping.py`, `ui/servers_tab.py`): VALORANT's own ping to every game server of the player's region, measured by the game at each start and read from `ShooterGame.log` (`Party_FetchPlayer` lines; the account ID on the same line is never kept).
  - Measurements are kept in `%APPDATA%\TrueStretch\ping.json` (atomic writes, last 400, damaged file moved aside) so the history survives VALORANT deleting its logs; updated in the background after each match and when the tab is opened.
  - Board: every server lowest-ping first, bar for the current ping, mark for the two-week median, tags for VALORANT's preferred server and the lowest one, tooltips with best/worst; cards for *Your server*, *Lowest ping* and *Between game starts*.
  - Insights: preferred vs lowest server, ping quality, between-session steadiness with the matching Network Buffering advice.
  - Riot's public status feed for the region (incidents and maintenance for Windows, English, newest first; notices older than 30 days counted separately), fetched in a worker thread, with a link to the status page.
- `tests/test_ping.py` (parsing, ID stripping, history file, board statistics, insights, status parsing — offline), in `run_all.py` and the CI list; Servers-tab layout checks in `tests/test_ui.py`.

### Changed
- `StatCard` moved to `ui/widgets.py` (shared by Matches and Servers).
- `tests/shots3.py` and `tests/shots_site.py` capture the Servers tab with example data; `docs/assets/screens/servers.png` added to the website and README.

## [2.0.1] — 2026-11-23

A design pass over every page, tab and dialog in both themes at 1280×800 and 900×620.

### Changed
- **Checks that fail say what's wrong** (`Check.problem` / `Check.headline` in `engine.py`): "VALORANT not found", "Riot Client not found", "Monitor drivers still on", "No account ticked", "1440 × 1080 isn't available on your display", "Stretch scaling isn't automatic". The one-line summary uses a red cross for a blocking problem and a yellow triangle for a warning.
- **VALORANT page when the game is missing:** a Get VALORANT button next to the problem; no version shown for a game that isn't installed; the first-run tour no longer lists the missing game twice.
- **Top navigation on narrow windows:** all five tabs keep their labels (tighter font and padding under 1000 px) instead of four icons and one word; buttons re-measure after the font change so labels aren't clipped when the window grows again.
- **Optimize Max score card:** score and counts stay on one row on narrow windows, only the buttons wrap (232 px tall at 900 px instead of 320).
- **Settings tab bar** is a centred `QTabBar` over a `QStackedWidget` (document-mode `QTabWidget` ignored the centre alignment).
- **Matches summary cards** are top-aligned so captions line up when one subtitle wraps.
- **My PC screen rows** in plain words (Windows scaling, monitor driver state, connection, graphics card).

### Fixed
- **My PC page could open half-empty** (empty "Your screens" card, health cards stretched to fill the space) until the window was resized: widgets added to a visible card during a refresh waited for Qt's queued show, which didn't arrive in that flow. `Page.settle()` (run by the window after every refresh) shows such widgets at once, as Qt would, and requests a layout pass. The screens section is also guarded: a failed display read shows a one-line note and the rest of the page still refreshes.

### Internal
- `tests/test_ui.py`: offscreen layout tests on the real window (check wording, Get VALORANT visibility, nav labels at 900/1100/1280, centred Settings tabs, score-card height, Matches alignment, My PC failure path). Added to `run_all.py`.
- `tests/shots3.py` captures every page, tab and dialog (`SHOT_THEMES`, `SHOT_PAGES`, including welcome, update, troubleshooting, confirm and report dialogs).

## [2.0.0] — 2026-11-22

A full audit of the UI, the code and player requests, and the fixes that came out of it.

### Added
- **Matches page and after-match report** (`history.py`, `ui/matches_page.py`).
  - Every finished match is stored in `%APPDATA%\TrueStretch\matches.json`, written atomically, keeping the last 300.
  - Each match records the map, length, average FPS, slow-frame share, engine latency and the FPS limiter, plus the stretch size and whether Optimize Max was active.
  - The page shows summary cards, an FPS chart and "what changed your FPS" insights (Optimize Max before/after, by stretch size, most common limiter).
  - A short report appears after each match. It can be turned off in Settings › Behaviour.
  - Round blocks now carry the map name.
- **Troubleshooting window.**
  - Opens from the VALORANT page and from Settings › Help.
  - Opens by itself after a failed Test stretch.

### Changed
- **VALORANT page.**
  - Compact header; the "more games soon" line is gone.
  - The checklist collapses to one line when everything passes; failing checks are listed first.
  - The duplicate "In VALORANT right now" card is folded into the summary.
  - The unused setup-guide tab, which was still being built and refreshed, is removed.
  - The "Set full-screen scaling automatically" switch is back, now on the Display tab.
  - Only the visible tab is refreshed.
- **Accounts tab.**
  - Rename button.
  - The list is rebuilt only when it changes, and never while a name is being edited.
  - The "Locked" column only appears when a file is locked.
- **Optimize Max.**
  - Filters are To do / Optional / Already optimal / Everything, defaulting to To do.
  - One Optimize button; the per-row Apply buttons are gone.
  - Selections are kept by item id across filters and scans.
  - The technical report opens in a dialog.
  - The score is coloured by value.
  - Plainer labels: "Optional" and "Set in game".
  - Undo failures are reported.
- **Theme.**
  - Red is reserved for primary actions.
  - Toggles and checkboxes use off-white instead of red.
  - Links use the text colour.
  - A distinct danger colour.
  - Higher-contrast faint text in both themes.
  - Light-theme colour fixes.
  - Keyboard focus outlines appear only after Tab.
  - Accessible names on rows and tiles.
  - Switching theme rebuilds the pages so icons follow at once.
- **Main window.**
  - Sized to fit the screen.
  - PLAY shows Starting… and is disabled while launching or when VALORANT isn't installed.
  - The status badge only appears when there's something to say.
  - Errors appear once, in a message box only, not also as a toast.
  - A warning when another program holds the hotkeys.
  - Pages aren't refreshed while the window is hidden.
  - Question dialogs have verb buttons instead of Yes/No.
- **First-run tour.**
  - A "VALORANT isn't installed" step with Get VALORANT and Look again.
  - Fix buttons sit inline next to each problem.
  - A responsive grid for the stretch tiles, with the same availability rule as the VALORANT page.
- **Test stretch.** A timeout no longer counts as "black bars", and Enter means "it fills".

### Fixed
- **In-match scaling no longer saves to Windows' display database.** It is applied without `SDC_SAVE_TO_DATABASE`, which had written the stretched mode into Windows' saved display settings, so a power cut mid-match could boot the PC stretched.
- **`revert_display` is reliable.**
  - The target comes from the display that was actually stretched.
  - Falls back to Windows' saved mode.
  - Clears the session only after checking that the screen left the stretched size.
  - Otherwise it retries every few seconds, never mid-match, and tells the player once.
- **`Engine.poll` is guarded.** Each distinct error is logged and shown once, and the crash handler is non-reentrant.
- **The guard process respects "When TrueStretch quits: keep stretched"** (`keep_on_exit`) and logs to its own `watchdog.log`, so the main log rotates again.
- **Crash-safe writes everywhere.**
  - Atomic, fsynced writes (`paths.atomic_write_text` / `atomic_write_bytes`) for settings, session state, the optimizer undo list, VALORANT ini restores and backup restores.
  - `IniFile.save` uses a unique temp file, an fsync and a process-wide lock.
  - It refuses to save a file that could only be decoded lossily.
  - A damaged `session.json` / `optimizer-undo.json` / `matches.json` is set aside as `.broken.json`, and Optimize refuses to run while the undo list is damaged.
- **Smaller fixes.**
  - A VALORANT log renamed mid-scan no longer makes the game look "not installed".
  - The resolution cache is dropped when a driver update removes the custom resolution.
  - "Switch to X Hz" isn't offered while stretched.
  - The checklist's resolution and scaling rows can now actually fail (they were always green).

### Tests
- New `tests/test_safety.py`: switch-back paths, no-save scaling, the guard's keep-stretched case, atomic writes, damaged files and lossy ini files.
- New `tests/test_history.py`: map parsing (including "Infinity" ≠ the "Init" menu), storage, duplicates, VALORANT log rotation and the after-match note.
- Both run in CI.

## [1.10.1] — 2026-11-22

### Fixed
- **Old versions' unpack folders are now really deleted.** The one-file TrueStretch.exe unpacks itself once per
  version into `%LOCALAPPDATA%\TrueStretch\<version>` (about 80 MB each). The clean-up that was meant to remove the
  previous versions after an update compared the wrong path (the TrueStretch.exe you double-click instead of the
  unpacked copy that actually runs), so it never removed anything and every version you ever ran stayed on the
  drive. The app now finds the folder it really runs from, deletes the other version folders at every start, and
  leaves a folder alone while another copy of TrueStretch is still running from it (it goes at the next start).
  Settings, backups and logs are in a different place and are not touched.

## [1.10.0] — 2026-11-21

### Optimize Max
- **Vignette and Improve Clarity are read for real.** The two *Inside VALORANT* rows that used to say "Set in game"
  now read their values (`VignetteEnabled`, `ImproveClarity`) from the account settings file like the other rows:
  Off is marked as done, On points to VALORANT → Settings → Video → Graphics Quality, and a setting you never touched
  shows "Game default". Read-only, as before: these live in your Riot account, so only the game can change them.

## [1.9.0] — 2026-11-20

### Optimize Max
- **Who took the processor.** When the processor sets your FPS, the *Your last match* row now says how many of your
  processor threads VALORANT itself kept busy on average and how many your other programs took (from the game's own
  per-round statistics). If other programs took a thread or more, the row points to the Startup and Background
  checks; if they took little, the processor's own speed is the limit and the power settings matter. Read-only;
  hidden when the graphics card or the FPS limit sets the FPS, and on logs without the two lines.

## [1.8.0] — 2026-11-19

### Optimize Max
- **Game delay.** The *Your last match* row now shows VALORANT's own *engine latency*: how many milliseconds the
  game itself took per frame on average in your last match, which is the part of your input delay the game adds
  (mouse and monitor add theirs). Averaged over every frame of the match, from the game's per-round statistics.
  Read-only; logs without the line don't show it.
- **Before vs after, now with delay.** When matches before and after your first Optimize Max change can be compared,
  the row also shows the game delay on both sides (only when every compared match has the figure).

## [1.7.1] — 2026-11-18

### Optimize Max
- **Who filled the memory.** When Windows memory was 90% full or more in your last match, the *Your last match* row
  now says how much VALORANT itself used and how much the other programs used (from the game's own per-round
  statistics, at the round where memory was fullest). The advice depends on it: close other apps when they used most
  of it, or more memory (RAM) when the game itself needs most of it. Logs without these lines keep the short advice.

## [1.7.0] — 2026-11-18

### Optimize Max
- **Before vs after Optimize Max.** The *Your last match* row now also compares your real average FPS in the
  matches played after your first Optimize Max change with the matches played before it (up to 5 matches and at
  least 5 minutes of play on each side; a match running at the moment of the change counts on neither side), from
  VALORANT's own per-round statistics. Read-only. Shown only when the logs VALORANT keeps have matches on both sides,
  and not when the in-game FPS limit sets the FPS.

## [1.6.0] — 2026-11-16

### Works on PCs with Smart App Control
- **Install without TrueStretch.exe.** Windows 11's *Smart App Control* blocks every program that isn't code-signed,
  with no "Run anyway" button, so TrueStretch.exe couldn't start on those PCs. There is now a one-command install
  that runs TrueStretch from its open-source code with the official Python (signed by the Python Software
  Foundation) and Qt (signed by The Qt Company), which Smart App Control allows. Open PowerShell and paste
  `irm https://candyqueenjr.github.io/TrueStretch/install.ps1 | iex`. It installs Python for your user if needed,
  puts TrueStretch on the Desktop and in the Start menu, and starts it. It changes no Windows security setting.
- **That install updates itself too.** When a new version is out, *Update and restart* downloads the new source,
  checks it is the right version, and swaps it in on restart. Settings stay.

### App
- **Star on GitHub.** Settings › Help and About have a *Star on GitHub* button: TrueStretch is free and open source,
  and stars help other players find it.

## [1.5.0] — 2026-11-13

### Optimize Max
- **Page file.** The page file is extra room on your drive that Windows uses when memory is full. Some "FPS boost"
  guides and tweak tools switch it off; that adds no FPS, and when memory runs out the game freezes or closes in the
  middle of a match. A new check under Windows shows whether your page file is on. If it is switched off, Apply lets
  Windows manage it again — the factory setting — with one administrator prompt and a restart. A page file that is
  on (managed by Windows, or with a size you picked) is shown as fine and never changed. Undo puts back exactly what
  was there before, and the row tells you when a change is still waiting for a restart.

## [1.4.0] — 2026-11-12

### Optimize Max
- **Your last match.** VALORANT writes its own performance statistics into its log at the end of every round
  (frames drawn, round length, how long the graphics card worked on each frame). TrueStretch now reads the rounds of
  your last match and shows one row under Your PC: your real average FPS, and what limits it — the graphics card
  (lower graphics quality or a stretched resolution helps most), the processor (graphics settings add little; the
  Windows, startup and background checks matter most), or your in-game FPS limit. It also points out stutters (more
  than 1% of frames slower than 60 FPS), memory over 90% full during the match, and shader stutters. Read-only, and
  hidden until you have played a match.

## [1.3.0] — 2026-11-12

### Optimize Max
- **Graphics chip VALORANT used.** On laptops with two graphics chips (the built-in Intel/AMD one and the NVIDIA/AMD
  gaming card), Windows decides which one runs the game, and the built-in chip costs a lot of FPS. VALORANT records
  the chip it used in its own log at every start; TrueStretch now reads that record and shows it under Windows, so
  you can see that the game really runs on the gaming card. If it ran on the built-in chip, the row says so and
  points to "VALORANT on the fast graphics card", which fixes it from the next start. If the game ran with no
  graphics driver at all (Windows' basic display driver), the row warns about that too. Read-only, and hidden on PCs
  with a single graphics card.

## [1.2.0] — 2026-11-09

### Optimize Max
- **Keyboard shortcut pop-ups.** Three new Windows checks: the Sticky Keys shortcut (press Shift 5 times), the
  Filter Keys shortcut (hold the right Shift key for 8 seconds) and the Toggle Keys shortcut (hold Num Lock for
  5 seconds). Windows turns these on by default; all three are things you do while walking, crouching or holding an
  angle, and the pop-up appears over VALORANT and steals focus — Filter Keys also makes Windows ignore quick key
  presses. Apply turns off **only the shortcut**, never the feature: Sticky, Filter and Toggle Keys stay available in
  Windows Settings > Accessibility > Keyboard. If you actually use one of them (it is switched on), TrueStretch leaves
  it alone and shows it as information.
- The change is applied live and kept for the next sign-in; Undo restores the exact original Windows setting and
  registry copy.
- **Inside VALORANT now shows your real settings.** The 14 settings that live in your Riot account (NVIDIA Reflex,
  Multithreaded Rendering, Material/Texture/Detail/UI quality, Anti-Aliasing, Anisotropic Filtering, Bloom,
  Distortion, Cast Shadows, the FPS limit) are read from VALORANT's own settings file for the account you played
  last, instead of a blank "Set in game". Each one is marked **Optimized** or **Manual** with the value it has now,
  the value to pick and the exact menu — for example "Multithreaded Rendering: Off → On" or "60 FPS cap (screen:
  144 Hz)". TrueStretch only reads these; only the game can change them. Settings you never touched show as
  "Game default".

### Fixed
- **Your other per-app graphics choices are kept.** Windows stores several settings for one program in the same
  place — the graphics card to use, Auto HDR, and its own bookkeeping. When TrueStretch set VALORANT to the
  high-performance graphics card (the game page toggle or the Optimize Max check), it replaced that whole entry
  and could drop your Auto HDR choice for VALORANT. It now changes only the graphics-card part and leaves the rest
  exactly as Windows wrote it. The Optimize Max row also says "Power saving" instead of "Let Windows decide" when
  VALORANT is pinned to the slow graphics chip.

## [1.1.1] — 2026-11-06

### Fixed
- **TrueStretch didn't open on some PCs (nothing happened when you clicked it).** Microsoft Defender's
  machine-learning check flagged 1.1.0 as `Program:Win32/Contebrew.A!ml` — a false positive. The single .exe used to
  unpack its program into the Temp folder on every start, and launching programs from Temp is what Defender's model
  treats as suspicious. TrueStretch now unpacks once into its own folder (`%LOCALAPPDATA%\TrueStretch\<version>`),
  which Defender accepts — and it starts faster, because it reuses that folder.
- Old versions' folders are cleaned up automatically after an update.

> If 1.1.0 is blocked on your PC, it can't update itself — download 1.1.1 again from the
> [release page](https://github.com/candyqueenjr/TrueStretch/releases/latest). Your settings are kept.

## [1.1.0] — 2026-11-05

### Optimize Max (new)
- One scan runs **68 checks across 12 categories** and lists **every change on its own** — current value, target
  value, why it matters, and how big the impact is — with an **optimization score** out of 100.
- **Windows:** power mode, Game Mode, Xbox Game Bar background recording, optimizations for windowed games,
  hardware-accelerated GPU scheduling, refresh rate, VALORANT on the fast graphics card, transparency effects,
  pending restarts.
- **Windows power plan:** processor minimum state, processor boost mode, core parking, USB selective suspend,
  PCI Express link power saving, Wi-Fi power saving (plugged-in values only).
- **NVIDIA:** power management, texture filtering, vertical sync, low latency mode, preferred refresh rate and the
  driver frame cap — in VALORANT's own program profile only, so other games are untouched.
- **VALORANT files:** VSync, HDR, dynamic resolution and every graphics quality group, for every account on the PC
  (and HP OMEN AI's copy).
- **Startup apps:** each program that starts with Windows, one by one (Discord, Chrome, Overwolf, …).
- **Background & overlays:** Discord, NVIDIA overlay and Instant Replay, RTSS, Overwolf, Medal, OBS, Wallpaper
  Engine, and programs using lots of memory — with how to turn each one off.
- **Your PC:** memory speed (XMP/EXPO) and single-channel memory, SSD or hard drive, Wi-Fi or cable, driver age,
  battery, memory integrity.
- **Inside VALORANT / AMD Software / Intel Graphics:** the settings only those programs can change, each with where
  to change it.
- Nothing changes until you press Apply. Scanning and applying run in the background with live progress. Every
  change is **verified** afterwards, and **Undo** puts back the exact original value.
- **Diagnostics** tab: the full technical report (every value, where it was read, every change made) — copy it or
  save it to your Desktop. Your Riot account ID is hidden.

### New layout and look
- VALORANT-style top bar with a centered **PLAY** button; four clear sections: VALORANT, Optimize, My PC, Settings
  (with Backups and About inside).
- Tactical design: deep navy, off-white highlights, sharp edges, uppercase condensed headings, framed buttons — and a
  new logo.
- Responsive everywhere: content stays centered on wide monitors and reflows on small windows (down to 900 × 600).
- Faster: only the page on screen redraws.

### Fixed
- Undo of game-file changes now also restores the copy HP OMEN AI keeps, and removes settings that didn't exist
  before.

## [1.0.0] — 2026-11-05

The first public release.

### Stretching
- True stretched resolution for VALORANT using the 2026 method: the game starts at your native resolution and the
  desktop switches to the stretched size only once a match or the Range has loaded.
- Switches back to native the moment a match is found or you return to the menu, so agent select never locks the
  wrong size.
- Four stretch levels (Light, Classic 4:3, Strong, Extreme) plus custom sizes; change live with
  <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>↑</kbd>/<kbd>↓</kbd>, toggle with <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>S</kbd>.

### Automatic setup on every PC
- Adds the custom resolution to the graphics driver automatically — NVIDIA, AMD and Intel.
- Falls back to the closest built-in resolution when a driver can't add one.
- Sets graphics-driver scaling to full screen; turns monitor drivers off with a single Windows prompt.
- Sets up every Riot account, including new ones after their first sign-in, and repairs settings VALORANT or other
  programs (such as HP OMEN AI) changed.

### Safety
- Backups of every file before each change; *Restore normal* puts the originals back.
- A guard process restores your normal resolution even if TrueStretch crashes or is closed.
- Warns when VALORANT locked itself to the wrong size and tells you how to fix it.

### App
- *My PC*: screens, graphics, drivers and Windows settings explained, with one-click fixes.
- Auto-updates from GitHub with SHA-256 verification.
- *Support file* button for bug reports.

[1.0.0]: https://github.com/candyqueenjr/TrueStretch/releases/tag/v1.0.0
