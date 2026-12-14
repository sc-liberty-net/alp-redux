"""Open every built page at phone, tablet and desktop widths, in light and dark, and report layout and accessibility faults."""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sitetest  # noqa: E402

from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGES = ["", "principles/", "theplan/", "whitepaper/", "massie/", "404.html"]

# Runs inside the page. Returns a list of {kind, level, sel, detail}; level is "error" or "note".
COLLECT = r"""
(opts) => {
  const vw = document.documentElement.clientWidth;
  const out = [];
  const styles = new Map();
  const cs = el => { let s = styles.get(el); if (!s) { s = getComputedStyle(el); styles.set(el, s); } return s; };
  function path(el) {
    const parts = [];
    let n = el;
    while (n && n.nodeType === 1 && parts.length < 4 && n !== document.body) {
      let s = n.tagName.toLowerCase();
      if (n.id) { parts.unshift(s + '#' + n.id); break; }
      const cls = (n.getAttribute('class') || '').trim().split(/\s+/).filter(Boolean).slice(0, 2);
      if (cls.length) s += '.' + cls.join('.');
      parts.unshift(s);
      n = n.parentElement;
    }
    return parts.join(' > ') || 'html';
  }
  const add = (kind, level, el, detail) => out.push({ kind, level, sel: path(el), detail });
  const rendered = el => el.getClientRects().length > 0 && cs(el).visibility !== 'hidden';
  const shown = el => { if (!rendered(el)) return false; const r = el.getBoundingClientRect(); return r.width > 1.5 && r.height > 1.5; };
  const ownText = el => Array.from(el.childNodes).some(n => n.nodeType === 3 && n.textContent.trim().length > 0);
  const all = Array.from(document.body.querySelectorAll('*'));

  /* 1. sideways scroll, and what causes it */
  const docW = document.documentElement.scrollWidth;
  if (docW > vw + 1) add('sideways-scroll', 'error', document.documentElement, 'page is ' + docW + 'px wide in a ' + vw + 'px window');
  const cutByAncestor = el => {
    let p = el.parentElement;
    while (p && p !== document.body) {
      const s = cs(p);
      if (s.position === 'fixed') return true;
      if (s.overflowX !== 'visible') { const r = p.getBoundingClientRect(); if (r.right <= vw + 1 && r.left >= -1) return true; }
      p = p.parentElement;
    }
    return false;
  };
  const poke = [];
  for (const el of all) {
    if (!shown(el) || cs(el).position === 'fixed') continue;
    const r = el.getBoundingClientRect();
    if ((r.right > vw + 1 || r.left < -1) && !cutByAncestor(el)) poke.push(el);
  }
  for (const el of poke) {
    if (poke.includes(el.parentElement)) continue;
    const r = el.getBoundingClientRect();
    add('pokes-out', 'error', el, 'spans ' + Math.round(r.left) + ' to ' + Math.round(r.right) + 'px in a ' + vw + 'px window');
  }

  /* 2. text cut off by its own box */
  for (const el of all) {
    if (!shown(el) || !ownText(el)) continue;
    const s = cs(el);
    if (s.overflowX !== 'visible' && s.textOverflow !== 'ellipsis' && el.scrollWidth > el.clientWidth + 1)
      add('text-cut-off', 'error', el, 'needs ' + el.scrollWidth + 'px, has ' + el.clientWidth + 'px');
    if (s.overflowY !== 'visible' && s.overflowY !== 'auto' && s.overflowY !== 'scroll' && el.scrollHeight > el.clientHeight + 2)
      add('text-cut-off', 'error', el, 'needs ' + el.scrollHeight + 'px of height, has ' + el.clientHeight + 'px');
  }

  /* 3. contrast of text against the solid colour behind it */
  function parse(c) {
    let m = /^rgba?\(([^)]+)\)$/.exec(c);
    if (m) { const p = m[1].split(/[\s,\/]+/).filter(Boolean).map(parseFloat); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; }
    m = /^color\(srgb ([^)]+)\)$/.exec(c);
    if (m) { const p = m[1].split(/[\s\/]+/).filter(Boolean).map(parseFloat); return [p[0] * 255, p[1] * 255, p[2] * 255, p.length > 3 ? p[3] : 1]; }
    return null;
  }
  const over = (top, under) => { const a = top[3]; return [0, 1, 2].map(i => top[i] * a + under[i] * (1 - a)).concat([1]); };
  const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
  const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  const hex = c => '#' + [0, 1, 2].map(i => ('0' + Math.round(c[i]).toString(16)).slice(-2)).join('');
  function behind(el) {
    const layers = [];
    let n = el, image = false;
    while (n && n.nodeType === 1) {
      const s = cs(n);
      if (s.backgroundImage !== 'none' && n !== document.body && n !== document.documentElement) image = true;
      const c = parse(s.backgroundColor);
      if (c && c[3] > 0) { layers.push(c); if (c[3] >= 0.999) break; }
      n = n.parentElement;
    }
    let base = [255, 255, 255, 1];
    for (let i = layers.length - 1; i >= 0; i--) base = over(layers[i], base);
    return { color: base, image };
  }
  const opacityOf = el => { let o = 1, n = el; while (n && n.nodeType === 1) { o *= parseFloat(cs(n).opacity); n = n.parentElement; } return o; };
  const seen = new Set();
  for (const el of all) {
    if (!shown(el) || !ownText(el) || el.closest('[disabled]')) continue;
    const s = cs(el);
    const fg = parse(s.color);
    if (!fg || fg[3] < 0.05) continue;
    const op = opacityOf(el);
    if (op < 0.05) continue;
    const bg = behind(el);
    if (bg.image) continue;
    const ink = over([fg[0], fg[1], fg[2], fg[3] * op], bg.color);
    const size = parseFloat(s.fontSize), weight = parseInt(s.fontWeight, 10) || 400;
    const need = (size >= 24 || (size >= 18.66 && weight >= 700)) ? 3 : 4.5;
    const got = ratio(ink, bg.color);
    if (got + 0.005 < need) {
      const key = path(el) + hex(ink) + hex(bg.color);
      if (seen.has(key)) continue;
      seen.add(key);
      add('low-contrast', 'error', el, got.toFixed(2) + ':1 (needs ' + need + ':1) ' + hex(ink) + ' on ' + hex(bg.color) + ', ' + Math.round(size) + 'px "' + el.textContent.trim().slice(0, 40) + '"');
    }
  }

  /* 4. things that can be tapped: size on a phone, and a name for screen readers */
  const controls = Array.from(document.body.querySelectorAll('a[href], button, select, textarea, input:not([type="hidden"]), summary, [role="button"], [tabindex]:not([tabindex="-1"])'));
  for (const el of controls) {
    if (!rendered(el)) continue;
    const tag = el.tagName.toLowerCase();
    let name = (el.getAttribute('aria-label') || '').trim();
    if (!name && el.getAttribute('aria-labelledby')) name = el.getAttribute('aria-labelledby').split(/\s+/).map(id => { const t = document.getElementById(id); return t ? t.textContent : ''; }).join(' ').trim();
    if (!name && (tag === 'input' || tag === 'select' || tag === 'textarea')) name = el.labels && el.labels.length ? el.labels[0].textContent.trim() : '';
    if (!name) name = (el.textContent || '').trim();
    if (!name) { const img = el.querySelector('img[alt]'); if (img) name = img.getAttribute('alt').trim(); }
    if (!name) name = (el.getAttribute('title') || '').trim();
    if (!name) add('no-name', 'error', el, 'a screen reader has nothing to call this ' + tag);

    if (!opts.phone) continue;
    let box = el;
    if ((tag === 'input') && el.closest('label') && parseFloat(cs(el).opacity) < 0.05) box = el.closest('label');
    const after = getComputedStyle(el, '::after');
    if (after.content !== 'none' && after.position === 'absolute' && el.offsetParent) box = el.offsetParent;
    const s = cs(el);
    /* a link or glossary word inside a sentence is exempt, as WCAG 2.5.8 allows */
    const inline = s.display.indexOf('inline') === 0 && tag !== 'input' && el.parentElement && ownText(el.parentElement);
    if (inline) continue;
    const r = box.getBoundingClientRect();
    if (r.width < 1.5 || r.height < 1.5) continue;
    const least = Math.min(r.width, r.height);
    if (least < 24) add('tap-target', 'error', el, Math.round(r.width) + 'x' + Math.round(r.height) + 'px, under the 24px floor');
    else if (least < 43.5) add('tap-target', 'note', el, Math.round(r.width) + 'x' + Math.round(r.height) + 'px, under the 44px comfortable size');
  }
  for (const img of Array.from(document.body.querySelectorAll('img'))) {
    if (!img.hasAttribute('alt')) add('no-alt', 'error', img, 'image has no alt attribute');
  }

  /* 5. heading outline */
  const heads = Array.from(document.body.querySelectorAll('h1, h2, h3, h4, h5, h6')).filter(h => h.getClientRects().length > 0);
  const h1s = heads.filter(h => h.tagName === 'H1');
  if (h1s.length !== 1) add('headings', 'error', document.body, h1s.length + ' h1 elements (want exactly one)');
  let prev = 0;
  for (const h of heads) {
    const level = parseInt(h.tagName.slice(1), 10);
    if (prev && level > prev + 1) add('headings', 'error', h, 'jumps from h' + prev + ' to h' + level + ' "' + h.textContent.trim().slice(0, 40) + '"');
    if (!prev && level !== 1) add('headings', 'error', h, 'first heading is h' + level + ', not h1');
    prev = level;
  }

  /* 6. buttons whose label wrapped onto a second line (desktop only) */
  if (!opts.phone) {
    for (const el of Array.from(document.body.querySelectorAll('.btn'))) {
      if (!shown(el)) continue;
      const s = cs(el);
      const inner = el.getBoundingClientRect().height - parseFloat(s.paddingTop) - parseFloat(s.paddingBottom) - parseFloat(s.borderTopWidth) - parseFloat(s.borderBottomWidth);
      const line = parseFloat(s.lineHeight) || parseFloat(s.fontSize) * 1.2;
      if (inner > line * 1.7) add('button-wraps', 'error', el, '"' + el.textContent.trim().slice(0, 40) + '" runs to more than one line');
    }
  }

  /* 7. anything the scroll reveals were meant to show that is still invisible */
  for (const el of Array.from(document.body.querySelectorAll('[data-reveal], [data-stagger] > *, [data-split], [data-read]'))) {
    if (!shown(el)) continue;
    if (opacityOf(el) < 0.05) add('still-hidden', 'error', el, 'never revealed');
  }
  return out;
}
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--docs", default=os.path.join(ROOT, "docs"), help="built site folder to check")
    ap.add_argument("--pages", nargs="*", default=PAGES, help="site paths to check (default: all six)")
    ap.add_argument("--widths", nargs="*", type=int, default=[320, 375, 768, 1280], help="window widths in pixels")
    ap.add_argument("--schemes", nargs="*", default=["light", "dark"], choices=["light", "dark"])
    ap.add_argument("--engine", choices=["chromium", "firefox", "webkit"], default="chromium")
    ap.add_argument("--motion", action="store_true",
                    help="leave motion on and scroll through each page first (default: reduced motion)")
    ap.add_argument("--notes", action="store_true", help="also list notes, not just errors")
    a = ap.parse_args()

    found = {}   # (page, level, kind, sel, detail) -> [where, ...]
    order = []
    with sync_playwright() as p:
        for width in a.widths:
            phone = width < 600
            for scheme in a.schemes:
                browser = sitetest.launch(p, a.engine, scheme=scheme, reduced_motion=not a.motion, touch=phone)
                opts = dict(viewport={"width": width, "height": 812 if phone else 900}, color_scheme=scheme,
                            reduced_motion="no-preference" if a.motion else "reduce")
                if phone and a.engine != "firefox":
                    opts.update(is_mobile=True, has_touch=True)
                ctx = browser.new_context(**opts)
                base = sitetest.mount(ctx, a.docs)
                for target in a.pages:
                    page = ctx.new_page()
                    faults = []
                    page.on("pageerror", lambda e, f=faults: f.append(("script-error", str(e))))
                    page.on("console", lambda m, f=faults: f.append(("console-error", m.text)) if m.type == "error" else None)
                    before = len(getattr(ctx, "alp_log", []))
                    page.goto(base + target, wait_until="load")
                    page.wait_for_timeout(500)
                    height = page.evaluate("document.documentElement.scrollHeight")
                    y = 0
                    while y < height:
                        page.evaluate("y => window.scrollTo({top: y, left: 0, behavior: 'instant'})", y)
                        page.wait_for_timeout(140 if a.motion else 30)
                        y += 500
                    page.wait_for_timeout(1400 if a.motion else 200)
                    rows = page.evaluate(COLLECT, {"phone": phone})
                    for kind, text in faults:
                        rows.append({"kind": kind, "level": "error", "sel": "", "detail": text})
                    for status, url in ctx.alp_log[before:]:
                        if status not in (200, 301) and not (target == "404.html" and status == 404):
                            rows.append({"kind": "request-failed", "level": "error", "sel": "", "detail": "%s %s" % (status, url)})
                    where = "%d %s" % (width, scheme)
                    for r in rows:
                        key = (target or "home", r["level"], r["kind"], r["sel"], r["detail"])
                        if key not in found:
                            found[key] = []
                            order.append(key)
                        found[key].append(where)
                    page.close()
                ctx.close()
                browser.close()

    errors = notes = 0
    last = None
    for key in order:
        page_name, level, kind, sel, detail = key
        if level == "note":
            notes += 1
            if not a.notes:
                continue
        else:
            errors += 1
        if page_name != last:
            print("\n== %s ==" % page_name)
            last = page_name
        print("%-5s %-15s %s\n      %s\n      at: %s" % (level, kind, sel, detail, ", ".join(found[key])))
    print("\n%d errors, %d notes across %d pages x %d widths x %d schemes%s"
          % (errors, notes, len(a.pages), len(a.widths), len(a.schemes),
             "" if a.notes or not notes else " (run with --notes to list the notes)"))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
