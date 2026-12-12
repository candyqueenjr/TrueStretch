"""Render the website's icons from assets/logo.svg (the same drawing as the app icon).

    python tools/make_web_icons.py

Writes docs/assets/logo.svg, icon-192.png, icon-512.png and docs/favicon.ico (16/32/48). Needs Playwright with
Chrome (`pip install playwright`); Qt isn't needed, so it runs on the system Python.
"""
import io
import pathlib
import shutil

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
SVG = ROOT / "assets" / "logo.svg"
OUT = ROOT / "docs" / "assets"


def render(page, size):
    page.set_viewport_size({"width": size, "height": size})
    svg = SVG.read_text(encoding="utf-8").replace("<svg ", f'<svg width="{size}" height="{size}" ', 1)
    page.set_content(f'<html><body style="margin:0">{svg}</body></html>')
    return Image.open(io.BytesIO(page.screenshot(clip={"x": 0, "y": 0, "width": size, "height": size}))).convert("RGBA")


def main():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page()
        for size in (192, 512):
            render(page, size).save(OUT / f"icon-{size}.png", optimize=True)
        big = render(page, 256)
        browser.close()
    big.save(ROOT / "docs" / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
    shutil.copyfile(SVG, OUT / "logo.svg")
    print("wrote docs/assets/icon-192.png, icon-512.png, logo.svg and docs/favicon.ico")


if __name__ == "__main__":
    main()
