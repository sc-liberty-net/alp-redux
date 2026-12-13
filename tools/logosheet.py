"""Render a logo mark SVG as a contact sheet: big, small, light, dark, one-colour and in a lockup."""
import argparse
import html
import os
import re
import sys
import tempfile

from playwright.sync_api import sync_playwright

# The mark must be a single <svg viewBox="0 0 512 512"> that paints with only two paints:
#   fill="currentColor"                      the ink (navy on light, off-white on dark)
#   fill="var(--logo-accent, #C8102E)"       the accent (red)
# The sheet recolours it through CSS, so a mark that hard-codes other colours shows up wrong here.

SHEET = """<!doctype html><meta charset="utf-8">
<style>
  * { box-sizing: border-box; margin: 0; }
  body { font: 13px/1.3 system-ui, sans-serif; width: 1400px; background: #d9dee8; padding: 16px; }
  h1 { font-size: 15px; margin-bottom: 10px; color: #071022; }
  .row { display: flex; gap: 12px; margin-bottom: 12px; }
  .cell { border-radius: 10px; padding: 14px; display: flex; flex-direction: column; gap: 8px; }
  .cell > span { font-size: 11px; opacity: .7; }
  .light { background: #F5F7FA; color: #0B1F47; }
  .dark  { background: #071022; color: #F2F5FA; }
  .mono  { --logo-accent: currentColor; }
  .big svg { width: 380px; height: 380px; display: block; }
  .mid svg { width: 170px; height: 170px; display: block; }
  .sizes { flex-direction: row; align-items: flex-end; gap: 18px; flex-wrap: wrap; }
  .sizes div { display: flex; flex-direction: column; align-items: center; gap: 4px; font-size: 10px; }
  .badge { width: 120px; height: 120px; border-radius: 50%; background: #F5F7FA; color: #0B1F47;
           display: grid; place-items: center; }
  .badge svg { width: 84px; height: 84px; }
  .badge.red { background: #C8102E; color: #fff; --logo-accent: #fff; }
  .lock { display: flex; align-items: center; gap: 12px; }
  .lock svg { width: 44px; height: 44px; }
  .lock b { font: 600 19px/1 Georgia, serif; letter-spacing: .06em; text-transform: uppercase; }
  .lock small { display: block; font: 500 10px/1.6 system-ui, sans-serif; letter-spacing: .22em; opacity: .7; }
</style>
<h1>__NAME__</h1>
<div class="row">
  <div class="cell light big"><span>two-colour on light, 380px</span>__SVG__</div>
  <div class="cell dark big"><span>two-colour on dark, 380px</span>__SVG__</div>
  <div style="display:flex;flex-direction:column;gap:12px">
    <div class="row" style="margin:0">
      <div class="cell light mid mono"><span>one colour, light</span>__SVG__</div>
      <div class="cell dark mid mono"><span>one colour, dark</span>__SVG__</div>
    </div>
    <div class="row" style="margin:0">
      <div class="cell dark" style="flex-direction:row;gap:14px;align-items:center">
        <div class="badge">__SVG__</div><div class="badge red">__SVG__</div>
        <span>app icon / avatar</span>
      </div>
    </div>
  </div>
</div>
<div class="row">
  <div class="cell light sizes"><span>sizes on light</span>__SIZES__</div>
  <div class="cell dark sizes"><span>sizes on dark</span>__SIZES__</div>
  <div class="cell light"><span>header lockup, light</span>
    <div class="lock">__SVG__<div><b>American Liberty Party</b><small>AMERICA FIRST. FREEDOM. JUSTICE.</small></div></div></div>
  <div class="cell dark"><span>header lockup, dark</span>
    <div class="lock">__SVG__<div><b>American Liberty Party</b><small>AMERICA FIRST. FREEDOM. JUSTICE.</small></div></div></div>
</div>
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("svg", help="the mark, an SVG file with viewBox 0 0 512 512")
    ap.add_argument("out", help="PNG contact sheet to write")
    ap.add_argument("--name", default="Logo mark")
    a = ap.parse_args()

    with open(a.svg, encoding="utf-8") as f:
        svg = f.read()
    svg = re.sub(r"<\?xml[^>]*\?>", "", svg).strip()
    if "<svg" not in svg:
        sys.exit("not an SVG file")
    # Drop any fixed width/height on the root element so the sheet can size it.
    svg = re.sub(r"(<svg\b[^>]*?)\s(?:width|height)=\"[^\"]*\"", r"\1", svg, count=2)

    sized = svg.replace("<svg", '<svg style="width:100%;height:100%;display:block"', 1)
    sizes = "".join(
        '<div><div style="width:%dpx;height:%dpx">%s</div>%dpx</div>' % (s, s, sized, s)
        for s in (96, 64, 48, 32, 24, 16)
    )
    page_html = (SHEET.replace("__NAME__", html.escape(a.name))
                 .replace("__SIZES__", sizes).replace("__SVG__", svg))

    tmp = tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8")
    tmp.write(page_html)
    tmp.close()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 1432, "height": 800}, device_scale_factor=1)
            page.goto("file:///" + tmp.name.replace("\\", "/"))
            page.wait_for_timeout(200)
            page.screenshot(path=a.out, full_page=True)
            browser.close()
    finally:
        os.unlink(tmp.name)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
