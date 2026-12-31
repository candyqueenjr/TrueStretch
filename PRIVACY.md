# Privacy

TrueStretch runs entirely on your PC. It has no account, no analytics, no telemetry and no ads.

## Network requests

TrueStretch makes only these requests, and none of them contains anything about you or your PC beyond what any web
request contains (your IP address, seen by the server).

1. **Update check — GitHub.** TrueStretch asks GitHub's public API for the latest release of this repository
   (`https://api.github.com/repos/candyqueenjr/TrueStretch/releases/latest`) when it starts and a few times a day
   while it runs. When a newer version exists, the new `TrueStretch.exe` is downloaded from GitHub (as
   `TrueStretch-update.exe`, the same file published twice so the website's download counter counts only people
   and not updates) and its SHA-256 checksum is checked before it replaces the old one. By default this happens by itself while TrueStretch sits in
   the tray and no game is running; if the new version doesn't start, the previous one is put back.
   See [GitHub's privacy statement](https://docs.github.com/site-policy/privacy-policies/github-general-privacy-statement).
   Turn it off in **Settings › Keep TrueStretch updated › Off**.
2. **Riot server status — Riot Games.** When you open **Performance → Servers**, TrueStretch reads Riot's public
   VALORANT status feed for your region (for example
   `https://valorant.secure.dyn.riotcdn.net/channels/public/x/status/eu.json`), at most every 10 minutes, to show
   whether Riot reports a problem. The request contains only the region code. Turn it off in
   **Settings → General → Riot server status**.

3. **The picture on the Stretch tab — our website.** The first time you open the Stretch tab or the welcome tour, TrueStretch downloads one
   picture (about 250 KB) from `https://truestretch.pro/assets/app/scene-1.jpg` and keeps it in `%APPDATA%\TrueStretch`,
   so it happens once (if the website can't be reached, the same file comes from `raw.githubusercontent.com`). The website is hosted by GitHub Pages, and the request says only "TrueStretch" and its version.
   With **Settings › Keep TrueStretch updated › Off** it isn't downloaded and the tab works without it.

Buttons such as *Report a problem*, *Get VALORANT* or *Get the latest driver* open a web page in your browser only
when you click them.

The file check on our [download page](https://truestretch.pro/download/) runs in your browser: it reads GitHub's public list of releases and compares
your file with it. The file isn't uploaded.

## What stays on your PC

- If you put TrueStretch in the Start menu, Windows gets a shortcut and an entry under Installed apps with its name, version and where the file is.
- **Settings › Remove TrueStretch** moves the settings folder below to the Recycle Bin (unless you keep it) and shows you the program's files to delete.
- Settings, backups, logs and your match history are stored in `%APPDATA%\TrueStretch`. The program itself unpacks
  into `%LOCALAPPDATA%\TrueStretch\<version>`.
- If you choose a second screen for VALORANT, the settings remember which monitor it is (Windows' ID for that monitor),
  and while the desktop is stretched `session.json` does the same, so the right screen always goes back to normal.
- The settings keep your stretch size for each of your last 8 monitors, with the monitor's name, its own resolution, the graphics
  card it is on and Windows' ID for it. If you show TrueStretch where VALORANT is, that folder is remembered too.
- If VALORANT isn't where Riot's own records say, TrueStretch looks for a VALORANT folder one level deep on your hard drives.
  Only folder names are read, and nothing is sent anywhere.
- **Share** (*Stretch* tab) draws a picture with your screen's size and your stretched size, nothing else. It goes to the clipboard or to the file you
  choose, only when you press the button; TrueStretch never uploads it.
- After *Test stretch* the settings keep your answer (fills / black bars), the size and which monitor it was (Windows' ID).
- The *small window* keeps its last place on your screen in the settings, so it opens where you left it.
- While Game Color is on, `color.json` there remembers the screen's previous colour level and which monitor it belongs
  to (Windows' ID for that monitor), so the normal colour always goes back to the right screen. It's deleted once the
  colour is back.
- **Mouse check** (*VALORANT › Game setup › Aim › Check my mouse*): only while its window is open, TrueStretch counts how many times a second your mouse reports a movement (Windows Raw Input). Keys, clicks and where the pointer is are not recorded; only the resulting number (for example 1000 Hz) is saved in the settings, and listening stops when the window closes.
- **Sound check** (*Something is wrong?* › *Steps sound wrong*, and *My PC*): TrueStretch asks Windows which spatial sound is on for your speakers or headphones and reads whether HRTF is on in VALORANT's settings. No sound is recorded, and the answer isn't saved.
- **Hotkey test** (*Something is wrong?* › *Hotkeys do nothing*): while that page is open it shows when one of TrueStretch's own three hotkeys arrives. No other key is seen.
- **Other programs** (*VALORANT › Game setup › Your screens*): during a match, and when you press *Check now*, TrueStretch reads from Windows how much of the graphics card each program uses (the numbers of Task Manager's GPU column) and which screen its window is on. Window contents and titles are never read. The result is kept in memory only and is gone when TrueStretch closes.
- TrueStretch reads VALORANT's own settings files and log (`%LOCALAPPDATA%\VALORANT\Saved`) to set the resolution, to
  know when a match has loaded, and to show your match statistics, ping and account settings side by side. *My PC*
  also checks whether the game's logs closed normally and reads the date and cause of VALORANT's crash reports
  (`Saved\Crashes`); the raw crash text is never shown, stored or sent. Account IDs found in the log are never stored
  or shown in reports. It never reads game memory and never sends any of it
  anywhere.

## Support file

**Settings › Report a problem › Support file** creates a zip on *your* Desktop with TrueStretch's logs and settings, a summary of your
screens and graphics card, and only the display-related lines of VALORANT's log. Account IDs, web addresses and the names
you gave your accounts and setups are removed. Nothing is uploaded: you decide whether to attach it to a bug report.

## TrueStretch Social (our posting tool)

The TrueStretch team publishes its own update videos with a small tool called TrueStretch Social. It is used only for
TrueStretch's own TikTok, YouTube, Instagram, Facebook and Threads accounts and is never offered to other people.

- It asks each platform only for the account's basic profile (name, avatar, ID), permission to publish videos to that
  same account, on Instagram permission to answer the comments under our own posts, and the results of our own posts: views, likes, and the number of comments and followers.
- It may read the public comments under our own posts (name, text, date), only so we can answer them. It never reads
  private messages or anyone's private profile.
- Comments and sign-in tokens are kept only on the maintainer's PC, never in the repository or on any server. Tokens are
  deleted when access is revoked (TikTok: Settings › Security › Apps and services; Google: account permissions;
  Facebook, Instagram and Threads: apps and websites). To have a saved comment of yours deleted, write to
  truestretchapp+feedback@gmail.com.
- Nothing it receives is sold, shared or used for ads or tracking.

## Statement

This program will not transfer any information to other networked systems unless specifically requested by the user
or the person installing or operating it, except the anonymous update check and the Riot server status request
described above, both of which can be turned off.
