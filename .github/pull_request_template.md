## What this changes
<!-- One or two sentences: what a player will notice, or what it fixes. -->

## How it was tested
- [ ] `python tests/run_all.py` passes (or the tests that apply, with VALORANT closed)
- [ ] `python -m pyflakes truestretch main.py tools tests` is clean
- [ ] UI changes checked in dark and light theme and in a small window
- [ ] README / website / CHANGELOG updated if players will see the change (`python tools/check_docs.py` prints OK)

## Safety
- [ ] Doesn't read or change game memory, Vanguard or Windows security settings
- [ ] Anything it changes on the PC is backed up first and can be undone

See [CONTRIBUTING.md](../CONTRIBUTING.md).
