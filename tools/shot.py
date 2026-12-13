"""Screenshot a built page (or any URL or file) at a chosen size, colour scheme and browser engine."""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sitetest  # noqa: E402

from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def columns(path, col_css_px, page_css_width, gap=24):
    """Rewrite a tall full-page screenshot as side-by-side columns, read top to bottom, left to right."""
    from PIL import Image

    shot = Image.open(path).convert("RGB")
    scale = shot.width / float(page_css_width)
    col_h = max(1, int(round(col_css_px * scale)))
    count = -(-shot.height // col_h)
    sheet = Image.new("RGB", (count * shot.width + (count - 1) * gap, min(col_h, shot.height)), (120, 126, 140))
    for i in range(count):
        tile = shot.crop((0, i * col_h, shot.width, min((i + 1) * col_h, shot.height)))
        sheet.paste(tile, (i * (shot.width + gap), 0))
    sheet.save(path)


def tiles(path, tile_css_px, page_css_width):
    """Cut a tall full-page screenshot into numbered files: shot.png becomes shot-1.png, shot-2.png ..."""
    from PIL import Image

    shot = Image.open(path).convert("RGB")
    scale = shot.width / float(page_css_width)
    tile_h = max(1, int(round(tile_css_px * scale)))
    stem, ext = os.path.splitext(path)
    names = []
    for i in range(-(-shot.height // tile_h)):
        name = "%s-%d%s" % (stem, i + 1, ext)
        shot.crop((0, i * tile_h, shot.width, min((i + 1) * tile_h, shot.height))).save(name)
        names.append(name)
    os.remove(path)
    return names


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("target", help="site path such as 'principles/' (or '' for home), or a full http/file URL")
    ap.add_argument("out", help="PNG file to write")
    ap.add_argument("--docs", default=os.path.join(ROOT, "docs"), help="built site folder to serve")
    ap.add_argument("--width", type=int, default=1440)
    ap.add_argument("--height", type=int, default=900)
    ap.add_argument("--scheme", choices=["light", "dark"], default="light")
    ap.add_argument("--engine", choices=["chromium", "firefox", "webkit"], default="chromium")
    ap.add_argument("--full", action="store_true", help="capture the whole page, not just the viewport")
    ap.add_argument("--mobile", action="store_true", help="touch device with a phone user agent")
    ap.add_argument("--reduced-motion", action="store_true")
    ap.add_argument("--no-js", action="store_true")
    ap.add_argument("--wait", type=int, default=900, help="milliseconds to wait after load")
    ap.add_argument("--scroll", type=int, default=0, help="scroll to this Y before the shot")
    ap.add_argument("--selector", help="capture only this element")
    ap.add_argument("--eval", dest="js", help="JavaScript to run before the shot")
    ap.add_argument("--settle", action="store_true",
                    help="scroll through the page first so scroll reveals have fired")
    ap.add_argument("--sheet", type=int, metavar="PX",
                    help="capture the whole page, then lay it out as side-by-side columns this many "
                         "pixels tall, so a long page fits in one readable image")
    ap.add_argument("--tiles", type=int, metavar="PX",
                    help="capture the whole page, then cut it into numbered files this many pixels tall")
    a = ap.parse_args()
    if a.sheet or a.tiles:
        a.full = True

    with sync_playwright() as p:
        browser = sitetest.launch(p, a.engine, scheme=a.scheme, reduced_motion=a.reduced_motion, touch=a.mobile)
        opts = dict(
            viewport={"width": a.width, "height": a.height},
            color_scheme=a.scheme,
            reduced_motion="reduce" if a.reduced_motion else "no-preference",
            java_script_enabled=not a.no_js,
        )
        if a.mobile and a.engine != "firefox":
            opts.update(is_mobile=True, has_touch=True, device_scale_factor=2)
        elif a.mobile:
            opts.update(has_touch=True)
        ctx = browser.new_context(**opts)
        if a.target.startswith(("http://", "https://", "file://")):
            url = a.target
        else:
            url = sitetest.mount(ctx, a.docs) + a.target.lstrip("/")
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.goto(url, wait_until="load")
        page.wait_for_timeout(a.wait)
        if a.settle:
            height = page.evaluate("document.documentElement.scrollHeight")
            y = 0
            while y < height:
                page.evaluate("y => window.scrollTo({top: y, left: 0, behavior: 'instant'})", y)
                page.wait_for_timeout(120)
                y += int(a.height * 0.7)
            page.evaluate("window.scrollTo({top: 0, left: 0, behavior: 'instant'})")
            page.wait_for_timeout(300)
        if a.scroll:
            page.evaluate("y => window.scrollTo({top: y, left: 0, behavior: 'instant'})", a.scroll)
            page.wait_for_timeout(500)
        if a.js:
            page.evaluate(a.js)
            page.wait_for_timeout(400)
        if a.selector:
            page.locator(a.selector).first.screenshot(path=a.out)
        else:
            page.screenshot(path=a.out, full_page=a.full)
        bad = sitetest.failures(ctx)
        browser.close()

    if a.sheet and not a.selector:
        columns(a.out, a.sheet, a.width)
    if a.tiles and not a.selector:
        for name in tiles(a.out, a.tiles, a.width):
            print("wrote", name)
    else:
        print("wrote", a.out)
    for status, u in bad:
        print("REQUEST", status, u)
    for e in errors:
        print("PAGE ERROR", e)


if __name__ == "__main__":
    main()
