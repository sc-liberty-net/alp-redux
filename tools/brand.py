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
NAVY_2 = "#0b2b5e"
WHITE = "#f2f5fb"
RED = "#e2203d"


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


def og_html(view, inner, name, line, note):
    mark = '<svg viewBox="%s" xmlns="http://www.w3.org/2000/svg">%s</svg>' % (view, coloured(inner, WHITE, RED))
    ghost = '<svg viewBox="%s" xmlns="http://www.w3.org/2000/svg">%s</svg>' % (view, coloured(inner, WHITE, WHITE))
    css = "".join([
        font_face("Baskervville", "baskervville-latin-wght-normal.woff2", "400 700"),
        font_face("Archivo", "archivo-latin-wdth-normal.woff2", "100 900", "62% 125%"),
        "*{margin:0;box-sizing:border-box}",
        "body{width:1200px;height:630px;overflow:hidden;position:relative;color:%s;" % WHITE,
        "background:radial-gradient(120%% 90%% at 100%% 0%%, %s 0%%, %s 62%%);font-family:'Archivo',sans-serif}" % (NAVY_2, NAVY),
        ".ghost{position:absolute;right:-70px;bottom:-110px;width:640px;opacity:.07}",
        ".ghost svg,.brand svg{display:block;width:100%;height:auto}",
        ".stripe{position:absolute;left:0;top:0;bottom:0;width:14px;background:%s}" % RED,
        ".wrap{position:absolute;inset:0;padding:74px 84px 70px 98px;display:flex;flex-direction:column}",
        ".brand{display:flex;align-items:center;gap:22px}",
        ".brand div{width:86px;flex:none}",
        ".brand span{font-family:'Baskervville',serif;font-weight:600;font-size:38px;letter-spacing:-.01em}",
        "h1{margin-top:auto;font-family:'Baskervville',serif;font-weight:500;font-size:84px;line-height:1.04;"
        "letter-spacing:-.022em;max-width:900px;text-wrap:balance}",
        ".note{margin-top:34px;align-self:flex-start;padding:11px 22px;border-radius:999px;"
        "border:1.5px solid rgb(255 255 255 / .42);font-weight:600;font-size:24px;font-stretch:108%;letter-spacing:.01em}",
    ])
    return ("<!doctype html><html><head><meta charset='utf-8'><style>%s</style></head><body>"
            "<div class='ghost'>%s</div><div class='stripe'></div><div class='wrap'>"
            "<div class='brand'><div>%s</div><span>%s</span></div><h1>%s</h1><p class='note'>%s</p>"
            "</div></body></html>" % (css, ghost, mark, name, line, note))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mark", default=os.path.join(IMG, "mark.svg"), help="the eagle mark (default: assets/img/mark.svg)")
    ap.add_argument("--favicon", help="a ready-made favicon drawing to use as assets/img/favicon.svg; "
                                      "without it a navy tile is made from the mark")
    ap.add_argument("--keep-favicon", action="store_true", help="leave an existing assets/img/favicon.svg as it is")
    a = ap.parse_args()

    site = json.loads(read(os.path.join(ROOT, "content", "site.json")))
    home = next(p for p in site["pages"] if p["id"] == "home")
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
        page.set_content(og_html(view, inner, site["name"], home["title"], "Unofficial Redesign Concept"))
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(150)
        page.screenshot(path=os.path.join(IMG, "og.png"))
        browser.close()
    for name in ("favicon.svg", "favicon-32.png", "apple-touch-icon.png", "og.png"):
        print("%s  %d bytes" % (name, os.path.getsize(os.path.join(IMG, name))))


if __name__ == "__main__":
    main()
