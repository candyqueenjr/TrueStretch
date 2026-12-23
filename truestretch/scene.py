"""The game picture on the Stretch tab ("see your stretch").

It is a frame of Riot's own VALORANT footage, so it is not part of this open-source program: it lives on the website
with its own notice (docs/assets/app/NOTICE.txt) and is downloaded once, then kept in the data folder. The file must
match the checksum below, so nothing else can ever be shown in its place. No picture (offline, or updates switched off)
simply means the Stretch tab without it."""

import hashlib
import os
import urllib.request

from . import APP_NAME, VERSION
from .paths import DATA_DIR, atomic_write_bytes, log

URLS = ("https://truestretch.pro/assets/app/scene-1.jpg",       # then the same file on GitHub: some VPNs can't find the site
        "https://raw.githubusercontent.com/candyqueenjr/TrueStretch/main/docs/assets/app/scene-1.jpg")
SHA256 = "a4d8bd3b0a1633d30e7ed12cec4b26bd33989e58d0e5d0cd2cf47670a3465f1f"
MAX_BYTES = 3_000_000
TIMEOUT = 20
ENV = "TRUESTRETCH_SCENE"          # tests and screenshots: use this file (or none, when empty) and never download

# Where the player stands in the picture, as fractions of its width and height, and how tall the player is.
CENTER = (0.5032, 0.505)
FIGURE = 0.31


def cached():
    return DATA_DIR / "stretch-picture.jpg"


def _good(data):
    return hashlib.sha256(data).hexdigest() == SHA256


def load():
    """The picture's bytes when it's already on this PC, else None."""
    env = os.environ.get(ENV)
    path = cached() if env is None else env
    if not path:
        return None
    try:
        with open(path, "rb") as f:
            data = f.read(MAX_BYTES + 1)
    except OSError:
        return None
    return data if _good(data) else None


def _download():
    for url in URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": f"{APP_NAME}/{VERSION}"})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                data = resp.read(MAX_BYTES + 1)
        except Exception as exc:       # offline, website down ...
            log.info("Stretch picture: not downloaded from %s (%s)", url.split("/")[2], exc)
            continue
        if _good(data):
            return data
        log.warning("Stretch picture: %s sent another file than expected, ignored", url.split("/")[2])
    return None


def fetch():
    """Download the picture once and keep it. Returns its bytes, or None (offline, or not the expected file)."""
    if os.environ.get(ENV) is not None:
        return None
    data = _download()
    if data is None:
        return None
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        atomic_write_bytes(cached(), data)
    except OSError as exc:
        log.info("Stretch picture: couldn't be kept (%s)", exc)
    return data
