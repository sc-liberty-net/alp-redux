"""Make the brand image files from the eagle mark: browser tab icons, the phone home-screen icon and the link-share card."""
import argparse
import base64
import json
import os
import re
import shutil
import sys

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMG = os.path.join(ROOT, "assets", "img")
FONTS = os.path.join(ROOT, "assets", "fonts")

NAVY = "#06204a"
WHITE = "#f2f5fb"
RED = "#e2203d"
GOLD = "#edb200"
# Apps that show link previews remember a card by its address, so a redrawn card gets a new name (build.py uses it too).
CARD = "share-card.jpg"


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def mark_inner(svg):
    """The mark's view box and contents, so it can be placed inside another drawing."""
    svg = re.sub(r"<\?xml.*?\?>|<!--.*?-->|<!DOCTYPE.*?>", "", svg, flags=re.S).strip()
    m = re.match(r"<svg\b([^>]*)>(.*)</svg>\s*$", svg, flags=re.S)
    if not m:
        sys.exit("mark.svg: expected a single <svg> element")
    box = re.search(r'viewBox="([^"]+)"', m.group(1))
    return (box.group(1) if box else "0 0 512 512"), m.group(2).strip()


def coloured(inner, ink, accent):
    """The mark draws in currentColor plus one accent variable; fix both to real colours."""
    inner = re.sub(r"var\(\s*--logo-accent\s*(?:,[^)]*)?\)", accent, inner)
    return inner.replace("currentColor", ink)


def tile_svg(view, inner, pad=0.16, radius=0.22):
    """A rounded navy tile with the mark in white: reads on light and dark browser tabs alike."""
    x, y, w, h = [float(v) for v in view.split()]
    side = max(w, h) / (1 - 2 * pad)
    ox, oy = (side - w) / 2 - x, (side - h) / 2 - y
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {s:g} {s:g}">'
            '<rect width="{s:g}" height="{s:g}" rx="{r:g}" fill="{navy}"/>'
            '<g transform="translate({ox:g} {oy:g})">{inner}</g></svg>').format(
                s=side, r=side * radius, navy=NAVY, ox=ox, oy=oy, inner=coloured(inner, WHITE, RED))


def font_face(family, filename, weight, stretch=None, style="normal"):
    with open(os.path.join(FONTS, filename), "rb") as f:
        data = base64.b64encode(f.read()).decode("ascii")
    extra = ("font-stretch:%s;" % stretch) if stretch else ""
    return ("@font-face{font-family:'%s';src:url(data:font/woff2;base64,%s) format('woff2');"
            "font-weight:%s;font-style:%s;%s}" % (family, data, weight, style, extra))


def og_html(view, inner, name, line, flame, photo, note):
    """The link-share card: the home hero's photo, gold bird and headline, led by the party's name (chosen 2026-12-18)."""
    bird = ('<svg viewBox="%s" xmlns="http://www.w3.org/2000/svg"><path fill="#fff" d="%s"/>%s</svg>'
            % (view, flame, coloured(inner, GOLD, RED)))
    with open(photo, "rb") as f:
        picture = "data:image/webp;base64," + base64.b64encode(f.read()).decode("ascii")
    css = "".join([
        font_face("Baskervville", "baskervville-latin-wght-normal.woff2", "400 700"),
        font_face("Baskervville", "baskervville-latin-wght-italic.woff2", "400 700", style="italic"),
        font_face("Archivo", "archivo-latin-wdth-normal.woff2", "100 900", "62% 125%"),
        "*{margin:0;box-sizing:border-box}svg{display:block;width:100%;height:auto}",
        "body{width:1200px;height:630px;overflow:hidden;position:relative;color:%s;background:%s;"
        "font-family:'Archivo',sans-serif}" % (WHITE, NAVY),
        ".photo{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:50% 49.6%}",
        ".bird{position:absolute;right:58px;top:104px;width:310px;filter:drop-shadow(0 20px 30px rgb(10 26 58/.45))}",
        ".words{position:absolute;left:64px;top:0;bottom:0;width:740px;display:flex;flex-direction:column;justify-content:center}",
        ".name,.line{font-family:'Baskervville',serif;font-weight:500;letter-spacing:-.024em;"
        "text-shadow:0 2px 18px rgb(0 16 40/.55)}",
        ".name{font-size:108px;line-height:1}",
        ".line{margin-top:30px;font-size:41px;line-height:1.2}",
        ".line em{color:%s;white-space:nowrap}" % GOLD,
        ".note{margin-top:36px;align-self:flex-start;padding:10px 22px;border-radius:999px;"
        "border:1.5px solid rgb(255 255 255/.45);background:rgb(6 32 74/.72);font-weight:600;font-size:25px}",
    ])
    return ("<!doctype html><html><head><meta charset='utf-8'><style>%s</style></head><body>"
            "<img class='photo' src='%s' alt=''><div class='bird'>%s</div><div class='words'>"
            "<p class='name'>%s</p><p class='line'>%s</p><p class='note'>%s</p></div></body></html>"
            % (css, picture, bird, name, line, note))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mark", default=os.path.join(IMG, "mark.svg"), help="the eagle mark (default: assets/img/mark.svg)")
    ap.add_argument("--favicon", help="a ready-made favicon drawing to use as assets/img/favicon.svg; "
                                      "without it a navy tile is made from the mark")
    ap.add_argument("--keep-favicon", action="store_true", help="leave an existing assets/img/favicon.svg as it is")
    a = ap.parse_args()

    site = json.loads(read(os.path.join(ROOT, "content", "site.json")))
    # the card repeats the home hero: its headline (broken before the gold words) and its bird's white flame
    hero = read(os.path.join(ROOT, "content", "pages", "index.html"))
    line = re.search(r'<h1 class="hero__title"[^>]*>(.*?)</h1>', hero, flags=re.S).group(1).replace(" <em>", "<br><em>")
    flame = re.search(r'<path class="hero__flame"[^>]*? d="([^"]+)"', hero).group(1)
    view, inner = mark_inner(read(a.mark))

    fav_path = os.path.join(IMG, "favicon.svg")
    if a.favicon:
        if os.path.abspath(a.favicon) != os.path.abspath(fav_path):
            shutil.copyfile(a.favicon, fav_path)
    elif not (a.keep_favicon and os.path.exists(fav_path)):
        with open(fav_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(tile_svg(view, inner) + "\n")
    favicon = read(fav_path)
    touch = tile_svg(view, inner, pad=0.2, radius=0)   # phones round the corners themselves

    def page_for(svg):
        return ("<!doctype html><html><head><style>*{margin:0}html,body{width:100%%;height:100%%;background:transparent}"
                "svg{display:block;width:100vw;height:100vh}</style></head><body>%s</body></html>"
                % re.sub(r"<\?xml.*?\?>", "", svg, flags=re.S))

    with sync_playwright() as p:
        browser = p.chromium.launch()
        for name, svg, size, clear in (("favicon-32.png", favicon, 32, True),
                                       ("apple-touch-icon.png", touch, 180, False)):
            page = browser.new_page(viewport={"width": size, "height": size})
            page.set_content(page_for(svg))
            page.screenshot(path=os.path.join(IMG, name), omit_background=clear)
            page.close()
        page = browser.new_page(viewport={"width": 1200, "height": 630})
        page.set_content(og_html(view, inner, site["name"], line, flame,
                                 os.path.join(ROOT, "assets", "photos", "hero-baked-1600.webp"), "Unofficial Redesign Concept"))
        page.evaluate("Promise.all([document.fonts.ready, document.images[0].decode()])")
        page.wait_for_timeout(150)
        page.screenshot(path=os.path.join(IMG, CARD), type="jpeg", quality=88)
        browser.close()
    for name in ("favicon.svg", "favicon-32.png", "apple-touch-icon.png", CARD):
        print("%s  %d bytes" % (name, os.path.getsize(os.path.join(IMG, name))))


if __name__ == "__main__":
    main()
