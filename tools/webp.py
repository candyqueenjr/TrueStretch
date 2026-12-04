"""Lighter screenshots for the website and README: a WebP next to every PNG in docs/assets/screens.

  python tools/webp.py          (tests/shots_site.py runs it after taking new screenshots)

The PNGs stay (the website's lightbox and older browsers use them); pages show the WebP, which is about 70% smaller.
"""
import sys
from pathlib import Path

from PySide6.QtGui import QGuiApplication, QImage

ROOT = Path(__file__).resolve().parents[1]
SCREENS = ROOT / "docs" / "assets" / "screens"
QUALITY = 86


def convert(folder=SCREENS):
    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    done = []
    for png in sorted(folder.glob("*.png")):
        webp = png.with_suffix(".webp")
        if webp.exists() and webp.stat().st_mtime >= png.stat().st_mtime:
            continue
        img = QImage(str(png))
        if img.isNull() or not img.save(str(webp), "WEBP", QUALITY):
            raise SystemExit(f"couldn't convert {png.name}")
        done.append((png.name, png.stat().st_size, webp.stat().st_size))
    del app
    return done


if __name__ == "__main__":
    for name, a, b in convert():
        print(f"{name}: {a // 1024} KB -> {b // 1024} KB")
    print("WebP screenshots up to date")
