"""Build the ALP redesign concept: content/ + assets/ -> docs/, the static site GitHub Pages serves."""
import argparse
import hashlib
import html
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / "content"
ASSETS = ROOT / "assets"

STATES = [
    "Alabama", "Alaska", "Arizona", "Arkansas", "California", "Colorado", "Connecticut", "Delaware",
    "District of Columbia", "Florida", "Georgia", "Hawaii", "Idaho", "Illinois", "Indiana", "Iowa",
    "Kansas", "Kentucky", "Louisiana", "Maine", "Maryland", "Massachusetts", "Michigan", "Minnesota",
    "Mississippi", "Missouri", "Montana", "Nebraska", "Nevada", "New Hampshire", "New Jersey",
    "New Mexico", "New York", "North Carolina", "North Dakota", "Ohio", "Oklahoma", "Oregon",
    "Pennsylvania", "Rhode Island", "South Carolina", "South Dakota", "Tennessee", "Texas", "Utah",
    "Vermont", "Virginia", "Washington", "West Virginia", "Wisconsin", "Wyoming",
    "Armed Forces Europe", "Armed Forces Pacific", "International",
]

# The live form's ten interests, in its order.
INTERESTS = [
    "Voter", "Volunteer", "Donor", "Run As A Candidate", "State Chapter Leadership", "Phone Banking",
    "Staff/Admin", "Fundraiser", "Staying Informed", "Other (Email Us With Context)",
]

ERRORS = []


def fail(msg):
    ERRORS.append(msg)


def esc(text):
    return html.escape(str(text), quote=True)


def read(path):
    return Path(path).read_text(encoding="utf-8")


def write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


ATTR_RE = re.compile(r'([a-zA-Z_:][\w:.-]*)(?:\s*=\s*"([^"]*)")?')
TOKEN_RE = re.compile(r"\{\{\s*([a-z_]+)\s*\}\}")
INCLUDE_RE = re.compile(r"\{\{\s*include\s+([a-z_-]+)((?:\s+[a-z_]+=\"[^\"]*\")*)\s*\}\}")


def attrs_of(tag_inner):
    return {m.group(1): (m.group(2) if m.group(2) is not None else "") for m in ATTR_RE.finditer(tag_inner)}


def fill(text, ctx, where):
    def sub(m):
        key = m.group(1)
        if key not in ctx:
            fail(f"{where}: unknown token {{{{{key}}}}}")
            return ""
        return ctx[key]
    return TOKEN_RE.sub(sub, text)


def logo_parts(svg):
    """The mark is defined once per page as a <symbol> and drawn with <use>, so ids inside it never repeat."""
    svg = re.sub(r"<\?xml.*?\?>|<!--.*?-->|<!DOCTYPE.*?>", "", svg, flags=re.S).strip()
    m = re.match(r"<svg\b([^>]*)>(.*)</svg>\s*$", svg, flags=re.S)
    if not m:
        fail("assets/img/mark.svg: expected a single <svg> element")
        return "", ""
    view = attrs_of(m.group(1)).get("viewBox", "0 0 512 512")
    # var() in a presentation attribute is not dependable everywhere; a style declaration is.
    inner = re.sub(r'\bfill="(var\([^"]+\))"', r'style="fill:\1"', m.group(2).strip())
    sprite = ('<svg class="sprite" aria-hidden="true" focusable="false" width="0" height="0">'
              f'<symbol id="alp-mark" viewBox="{view}">{inner}</symbol></svg>')
    # <use> lays the symbol's own viewBox into a box that starts at 0 0, so the outer box must start
    # there too; with a viewBox like "34 76 400 512" the drawing would otherwise shift and be cut off.
    size = " ".join(view.split()[2:4]) or "512 512"
    use = (f'<svg class="mark" viewBox="0 0 {size}" aria-hidden="true" focusable="false">'
           '<use href="#alp-mark"/></svg>')
    return sprite, use


def expand_includes(text, ctx, where):
    def sub(m):
        name = m.group(1)
        params = dict(re.findall(r'([a-z_]+)="([^"]*)"', m.group(2) or ""))
        partial = read(CONTENT / "partials" / f"{name}.html").strip()
        # A partial may include another (the join panel includes a photo); one level is enough.
        partial = expand_includes(partial, ctx, f"{where} > {name}") if name != "photo" else partial
        return fill(partial, {**ctx, **params}, f"{where} > {name}")
    return INCLUDE_RE.sub(sub, text)


class Site:
    def __init__(self):
        self.cfg = json.loads(read(CONTENT / "site.json"))
        self.pages = {p["id"]: p for p in self.cfg["pages"]}
        self.index = {}      # key -> entry, used for previews, tooltips and link checks
        self.sections = {}   # page id -> [section dict]
        self.fragments = {}  # page id -> html after includes
        self.backlinks = {}  # target key -> [(page id, section id or None)]
        self.icons = {f.stem: read(f).strip() for f in sorted((CONTENT / "partials").glob("icon_*.svg"))}
        self.logo_sprite, self.logo = logo_parts(read(ASSETS / "img" / "mark.svg"))

    # ---------- paths ----------
    def root(self, page):
        # GitHub Pages serves 404.html at any depth, so that page links from the site root.
        if page["id"] == "notfound":
            return self.cfg["base_path"]
        return "../" * page["slug"].count("/") or "./"

    def url(self, from_page, target_id, anchor=None):
        target = self.pages[target_id]
        if target_id == from_page["id"] and anchor:
            return f"#{anchor}"
        base = self.root(from_page) + target["slug"]
        return base + (f"#{anchor}" if anchor else "")

    # ---------- pass 1: includes, sections, index ----------
    def load(self):
        cfg = self.cfg
        for key, ext in cfg["external"].items():
            self.index[f"ext:{key}"] = {"kind": "ext", "t": ext["title"], "s": ext["summary"],
                                        "m": ext["meta"], "href": ext["url"]}
        for key, term in cfg["glossary"].items():
            self.index[f"term:{key}"] = {"kind": "term", "t": term["term"], "s": term["def"]}

        for page in cfg["pages"]:
            pid = page["id"]
            ctx = self.base_ctx(page)
            frag = expand_includes(read(CONTENT / "pages" / page["file"]), ctx, page["file"])
            self.fragments[pid] = frag
            self.index[pid] = {"kind": "page", "t": page["title"], "s": page["summary"],
                               "k": cfg["name"], "u": page["slug"]}
            secs = []
            seen = set()
            for m in re.finditer(r"<([a-z0-9]+)\b([^>]*\bdata-section\b[^>]*)>", frag):
                a = {k: html.unescape(v) for k, v in attrs_of(m.group(2)).items()}
                sid = a.get("id")
                if not sid or not a.get("data-title") or not a.get("data-summary"):
                    fail(f"{page['file']}: a data-section needs id, data-title and data-summary ({m.group(0)[:70]})")
                    continue
                if sid in seen:
                    fail(f"{page['file']}: duplicate section id {sid}")
                seen.add(sid)
                secs.append({"id": sid, "title": a["data-title"], "summary": a["data-summary"],
                             "rail": a.get("data-rail", "on") != "off", "pos": m.start()})
                self.index[f"{pid}#{sid}"] = {"kind": "section", "t": a["data-title"], "s": a["data-summary"],
                                              "k": page["label"], "u": f"{page['slug']}#{sid}"}
            self.sections[pid] = secs
            # A link target inside a section (a card a link elsewhere can land on, with its own preview
            # card), which is not itself a section: the wayfinding lists and the current-section name skip it.
            for m in re.finditer(r"<([a-z0-9]+)\b([^>]*\bdata-target\b[^>]*)>", frag):
                a = {k: html.unescape(v) for k, v in attrs_of(m.group(2)).items()}
                tid = a.get("id")
                if not tid or not a.get("data-title") or not a.get("data-summary"):
                    fail(f"{page['file']}: a data-target needs id, data-title and data-summary ({m.group(0)[:70]})")
                    continue
                if tid in seen:
                    fail(f"{page['file']}: duplicate section id {tid}")
                seen.add(tid)
                self.index[f"{pid}#{tid}"] = {"kind": "section", "t": a["data-title"], "s": a["data-summary"],
                                              "k": page["label"], "u": f"{page['slug']}#{tid}"}

    def section_at(self, pid, pos):
        found = None
        for sec in self.sections[pid]:
            if sec["pos"] <= pos:
                found = sec
        return found

    def collect_backlinks(self):
        for pid, frag in self.fragments.items():
            for m in re.finditer(r'data-ref="([^"]+)"', frag):
                target = m.group(1)
                if target not in self.index:
                    fail(f"{pid}: data-ref points at nothing: {target}")
                    continue
                if "#" not in target:
                    continue  # page-level links do not earn a backlink
                # A link that says data-backlink="off" (teasers, navigation) is skipped.
                tag_start = frag.rfind("<", 0, m.start())
                tag_end = frag.find(">", m.start())
                if 'data-backlink="off"' in frag[tag_start:tag_end]:
                    continue
                src = self.section_at(pid, m.start())
                src_key = (pid, src["id"] if src else None)
                if f"{pid}#{src['id']}" == target if src else False:
                    continue
                self.backlinks.setdefault(target, [])
                if src_key not in self.backlinks[target]:
                    self.backlinks[target].append(src_key)

    # ---------- shared context ----------
    def base_ctx(self, page):
        cfg = self.cfg
        root = self.root(page)
        return {
            **self.icons,
            "root": root,
            "logo": self.logo,
            "logo_sprite": self.logo_sprite,
            "site_name": esc(cfg["name"]),
            "official_url": esc(cfg["official_url"]),
            "official_host": esc(cfg["official_host"]),
            "donate_url": esc(cfg["donate_url"]),
            "email": esc(cfg["email"]),
            "home_url": root,
            "join_url": "#join" if page.get("has_join") else f"{root}#join",
            "state_options": "".join(f"<option>{esc(s)}</option>" for s in STATES),
            "interest_chips": "".join(
                f'<label class="chip"><input type="checkbox" name="interests" value="{esc(i)}">'
                f'<span>{esc(i)}</span></label>' for i in INTERESTS),
        }

    # ---------- pass 2: resolve links ----------
    def backlinks_html(self, page, sec):
        links = self.backlinks.get(f"{page['id']}#{sec['id']}", [])
        if not links:
            return ""
        items = []
        for pid, sid in links:
            key = f"{pid}#{sid}" if sid else pid
            src_page = self.pages[pid]
            label = self.index[key]["t"] if sid else src_page["label"]
            where = "" if not sid or pid == page["id"] else f'<span class="backlinks__doc">{esc(src_page["label"])}</span>'
            items.append(f'<li><a data-ref="{esc(key)}" data-backlink="off">{where}{esc(label)}</a></li>')
        return ('<aside class="backlinks" aria-label="Referenced From">'
                '<h3 class="backlinks__title">Referenced From</h3>'
                f'<ul>{"".join(items)}</ul></aside>')

    def inject_backlinks(self, page, frag):
        """{{backlinks}} inside a section becomes the list of places that link to it.

        Runs on the fragment exactly as load() saw it, because sections are found by offset.
        """
        pid = page["id"]
        out, last = [], 0
        for m in re.finditer(r"\{\{\s*backlinks\s*\}\}", frag):
            sec = self.section_at(pid, m.start())
            out.append(frag[last:m.start()])
            out.append(self.backlinks_html(page, sec) if sec else "")
            last = m.end()
        out.append(frag[last:])
        return "".join(out)

    def resolve_links(self, page, frag):
        def ref(m):
            before, target, after = m.group(1), m.group(2), m.group(3)
            if target not in self.index:
                fail(f"{page['id']}: data-ref points at nothing: {target}")
                return m.group(0)
            if "href=" in before or "href=" in after:
                fail(f"{page['id']}: a data-ref link must not carry its own href ({target})")
            tid, _, anchor = target.partition("#")
            href = self.url(page, tid, anchor or None)
            return f'<a {before}href="{href}" data-ref="{target}"{after}>'
        frag = re.sub(r'<a\s+([^>]*?)data-ref="([^"]+)"([^>]*)>', ref, frag)

        def ext(m):
            before, key, after = m.group(1), m.group(2), m.group(3)
            entry = self.cfg["external"].get(key)
            if not entry:
                fail(f"{page['id']}: data-ext points at nothing: {key}")
                return m.group(0)
            new_tab = ""
            if not entry["url"].startswith("mailto:"):
                new_tab = ' target="_blank" rel="noopener"'
                # Screen readers hear "Opens in a new tab" (a hidden note in the layout).
                if "aria-describedby=" not in before + after:
                    new_tab += ' aria-describedby="note-new-tab"'
            return f'<a {before}href="{esc(entry["url"])}"{new_tab} data-ext="{key}"{after}>'
        frag = re.sub(r'<a\s+([^>]*?)data-ext="([^"]+)"([^>]*)>', ext, frag)

        def term(m):
            key, text = m.group(1), m.group(2)
            if key not in self.cfg["glossary"]:
                fail(f"{page['id']}: data-term points at nothing: {key}")
            # A glossary word is part of its sentence, not a label, so the Title Case check skips it.
            button = f'<button type="button" class="term" data-term="{key}" data-titlecase="off">{text}</button>'
            # A browser may break the line between a button and the punctuation after it,
            # which strands a comma at the start of a line. Tie the two together.
            after = m.group(3)
            return f'<span class="term-wrap">{button}{after}</span>' if after else button
        frag = re.sub(r'<span data-term="([^"]+)">(.*?)</span>([,.;:!?)’”]*)', term, frag, flags=re.S)
        return frag

    # ---------- generated navigation ----------
    def nav_html(self, page):
        items = []
        for pid in self.cfg["nav_order"]:
            p = self.pages[pid]
            cur = ' aria-current="page"' if pid == page["id"] else ""
            items.append(f'<li><a href="{self.url(page, pid)}"{cur}>{esc(p["nav"])}</a></li>')
        return "".join(items)

    def menu_html(self, page):
        items = []
        for pid in self.cfg["route_order"]:
            p = self.pages[pid]
            cur = ' aria-current="page"' if pid == page["id"] else ""
            items.append(f'<li><a href="{self.url(page, pid)}"{cur}>'
                         f'<span class="menu__label">{esc(p["label"])}</span>'
                         f'<span class="menu__sum">{esc(p["summary"])}</span></a></li>')
        return "".join(items)

    def crumbs_html(self, page):
        if page["id"] == "home":
            return ""
        return ('<nav class="crumbs" aria-label="Breadcrumb"><ol>'
                f'<li><a href="{self.root(page)}">Home</a></li>'
                f'<li><span aria-current="page">{esc(page["label"])}</span></li>'
                '<li class="crumbs__live" aria-hidden="true"><span data-crumb-current></span></li>'
                '</ol></nav>')

    def rail_items(self, page, cls):
        items = []
        for sec in self.sections[page["id"]]:
            if not sec["rail"]:
                continue
            items.append(f'<li><a href="#{sec["id"]}" data-rail-link>'
                         f'<span class="{cls}__tick" aria-hidden="true"></span>'
                         f'<span class="{cls}__label">{esc(sec["title"])}</span></a></li>')
        return "".join(items)

    def rail_html(self, page):
        items = self.rail_items(page, "rail")
        if items.count("<li>") < 3 or page.get("inline_toc"):
            return ""
        return f'<nav class="rail" aria-label="On This Page" data-rail><ol>{items}</ol></nav>'

    def toc_html(self, page):
        items = self.rail_items(page, "toc")
        return f'<nav class="toc" aria-label="On This Page" data-rail><h2 class="toc__title">On This Page</h2><ol>{items}</ol></nav>'

    def route_stops(self, page, cls):
        order = self.cfg["route_order"]
        here = order.index(page["id"]) if page["id"] in order else -1
        items = []
        for i, pid in enumerate(order):
            p = self.pages[pid]
            state = "is-current" if i == here else ("is-before" if i < here else "is-after")
            cur = ' aria-current="page"' if i == here else ""
            # In the Where You Are panel a stop's preview card would cover the stops next to it.
            preview = ' data-preview="off"' if cls == "trail" else ""
            # Without JavaScript only "here" is known; the wayfinding script fills in the rest.
            label = "You Are Here" if i == here else ""
            items.append(
                f'<li class="{cls}__stop {state}" data-route-stop="{pid}">'
                f'<a data-ref="{pid}" data-backlink="off"{preview}{cur}>'
                f'<span class="{cls}__dot" aria-hidden="true"></span>'
                f'<span class="{cls}__name">{esc(p["route"])}</span>'
                f'<span class="{cls}__state" data-route-state>{label}</span></a></li>')
        return "".join(items)

    def route_html(self, page):
        order = self.cfg["route_order"]
        if page["id"] not in order:
            return ""
        here = order.index(page["id"])
        if here + 1 < len(order):
            nxt = self.pages[order[here + 1]]
            next_html = (
                f'<a class="route__next" href="{self.url(page, nxt["id"])}" data-preview="off">'
                '<span class="route__next-label">Next Stop</span>'
                f'<span class="route__next-title">{esc(nxt["label"])}</span>'
                f'<span class="route__next-sum">{esc(nxt["summary"])}</span>'
                '<span class="route__next-arrow" aria-hidden="true">{{icon_arrow}}</span></a>')
        else:
            join = "#join" if page.get("has_join") else f"{self.root(page)}#join"
            next_html = (
                f'<a class="route__next route__next--end" href="{join}" data-preview="off">'
                '<span class="route__next-label">End Of The Route</span>'
                '<span class="route__next-title">Join The ALP</span>'
                '<span class="route__next-sum">You have seen the case. Add your name.</span>'
                '<span class="route__next-arrow" aria-hidden="true">{{icon_arrow}}</span></a>')
        total = len(order)
        return (
            '<section class="route" aria-labelledby="route-title" data-route>'
            '<div class="container route__grid">'
            '<div class="route__head">'
            '<h2 class="route__title" id="route-title">Your Route Through The Site</h2>'
            f'<p class="route__count"><span data-route-visited>1</span> Of {total} Pages Visited</p>'
            '</div>'
            f'<ol class="route__track" style="--stops:{total};--here:{here}">{self.route_stops(page, "route")}</ol>'
            f'{next_html}'
            '</div></section>')

    def trail_html(self, page):
        total = len(self.cfg["route_order"])
        on_page = self.rail_items(page, "trail")
        on_page_html = (f'<div class="trail__group"><h3 class="trail__h">On This Page</h3>'
                        f'<ol class="trail__sections" data-rail>{on_page}</ol></div>') if on_page else ""
        return (
            '<dialog class="trail" id="trail" data-trail aria-labelledby="trail-title">'
            '<div class="trail__panel">'
            '<header class="trail__head">'
            '<h2 class="trail__title" id="trail-title">Where You Are</h2>'
            '<button class="icon-btn" type="button" data-trail-close aria-label="Close">{{icon_close}}</button>'
            '</header>'
            '<div class="trail__group">'
            f'<h3 class="trail__h">Your Route <span class="trail__count"><span data-route-visited>1</span>/{total}</span></h3>'
            f'<ol class="trail__route">{self.route_stops(page, "trail")}</ol>'
            '</div>'
            f'{on_page_html}'
            '<button class="trail__reset" type="button" data-route-reset>Clear Visited Pages</button>'
            '</div></dialog>')

    # ---------- page assembly ----------
    def render_page(self, page, layout, partials, asset_ver):
        cfg = self.cfg
        ctx = self.base_ctx(page)
        ctx.update(partials)
        is_home = page["id"] == "home"
        title = (f'{cfg["name"]} | Redesign Concept' if is_home
                 else f'{page["label"]} | {cfg["name"]} (Redesign Concept)')
        body = self.inject_backlinks(page, self.fragments[page["id"]])
        body = body.replace("{{crumbs}}", self.crumbs_html(page)).replace("{{toc}}", self.toc_html(page))
        chrome = {
            "page_id": page["id"],
            "title": esc(title),
            "description": esc(page["summary"]),
            # The not-found page has the home page's empty slug; it must not claim the home address.
            "canonical": esc(cfg["base_url"] + ("404.html" if page["id"] == "notfound" else page["slug"])),
            "og_image": esc(cfg["base_url"] + "assets/img/share-card.jpg"),
            "asset_ver": asset_ver,
            "nav_items": self.nav_html(page),
            "rail": self.rail_html(page),
            "route": self.route_html(page),
            "trail": self.trail_html(page),
            "route_total": str(len(cfg["route_order"])),
            "page_label": esc(page["label"]),
            "body": body,
            "social_links": "".join(
                f'<li><a href="{esc(s["url"])}" target="_blank" rel="noopener" data-tip="{esc(s["tip"])}">'
                f'{partials["icon_" + s["icon"]]}<span class="visually-hidden">{esc(s["name"])} (opens in a new tab)</span></a></li>'
                for s in cfg["social"]),
            "disclaimer": esc(cfg["disclaimer"]),
            "address": esc(cfg["address"]),
            "footer_nav": "".join(
                f'<li><a href="{self.url(page, pid)}">{esc(self.pages[pid]["label"])}</a></li>'
                for pid in cfg["route_order"]),
            "menu_items": self.menu_html(page),
        }
        ctx.update(chrome)
        out = layout
        # Tokens can nest (generated chrome contains icon tokens), so fill until stable.
        for _ in range(4):
            new = fill(out, ctx, page["file"])
            if new == out:
                break
            out = new
        out = self.resolve_links(page, out)
        return out


def wanted(path, modules):
    """Files numbered below 50 are the base and always ship. 50 and up are feature modules
    (50-motion, 60-wayfinding ...); --modules picks which of those to bundle, for testing one alone."""
    m = re.match(r"(\d+)-(.+)$", path.stem)
    if not m or int(m.group(1)) < 50 or modules is None:
        return True
    return m.group(2) in modules


def bundle_css(modules=None):
    parts = []
    for f in sorted((ASSETS / "css").glob("*.css")):
        if not wanted(f, modules):
            continue
        text = read(f).strip()
        if text.count("{") != text.count("}"):
            fail(f"css: unbalanced braces in {f.name}")
        parts.append(f"/* {f.name} */\n" + text + "\n")
    css = "\n".join(parts)

    # Dark tokens are written once, for [data-theme="dark"]; repeat them for visitors without
    # JavaScript whose system asks for dark.
    def dup(m):
        block = m.group(1)
        media = re.sub(r':root\[data-theme="dark"\]', ":root:not([data-theme])", block)
        return block + "\n@media (prefers-color-scheme: dark) {\n" + media + "\n}\n"
    css, n = re.subn(r"/\* @dark \*/(.*?)/\* @enddark \*/", dup, css, flags=re.S)
    if n < 1:
        fail("css: expected at least one /* @dark */ ... /* @enddark */ block")
    return css


def js_syntax_ok(path):
    """A syntax error in one file would stop the whole bundle, so each file is checked on its own."""
    node = shutil.which("node")
    if not node:
        # Without node nothing is checked, and a broken file would ship; that is a failed build.
        msg = "js: node is not installed, so the scripts could not be syntax-checked (install Node.js)"
        if msg not in ERRORS:
            fail(msg)
        return False
    done = subprocess.run([node, "--check", str(path)], capture_output=True, text=True)
    if done.returncode != 0:
        fail(f"js: {path.name} does not parse: {done.stderr.strip().splitlines()[-1] if done.stderr.strip() else 'syntax error'}")
        return False
    return True


# Icons the scripts draw themselves (preview cards, hints). Everything else is placed by the build.
JS_ICONS = ["arrow", "arrow_up_right", "close", "file", "pdf", "link", "info", "signpost", "play",
            "mail", "check", "x", "path", "cursor", "tap"]


def bundle_js(site, modules=None):
    data = {
        "base": site.cfg["base_url"],
        "path": site.cfg["base_path"],
        "route": site.cfg["route_order"],
        "pages": {p["id"]: {"t": p["label"], "r": p["route"], "u": p["slug"]} for p in site.cfg["pages"]},
        "index": site.index,
        "icons": {k: site.icons[f"icon_{k}"] for k in JS_ICONS},
    }
    parts = ["window.ALP_DATA = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";"]
    for f in sorted((ASSETS / "js").glob("*.js")):
        if not wanted(f, modules) or not js_syntax_ok(f):
            continue
        code = read(f).strip()
        parts.append(
            f"\n/* {f.name} */\n;(function () {{\n  try {{\n{code}\n  }} catch (err) {{\n"
            f"    console.error('[alp] {f.name} failed', err);\n  }}\n}})();")
    return "\n".join(parts) + "\n"


VISIBLE_DASH = re.compile(r"[–—]")
# The same dashes written as escapes, as a script or the data might carry them.
ESCAPED_DASH = re.compile(r"\\u201[34]|&[mn]dash;|&#821[12];|&#x201[34];", re.I)


def dash_check(name, text):
    """Fail on any long dash, literal or escaped. Used on pages and on the script bundle, whose data
    (window.ALP_DATA: card summaries, glossary) and script-written strings reach visitors too."""
    for rx in (VISIBLE_DASH, ESCAPED_DASH):
        for m in rx.finditer(text):
            fail(f"{name}: long dash in output near: {text[max(0, m.start() - 40):m.start() + 20]!r}")


def swap_into_place(stage, out):
    """Replace `out` with the finished `stage` folder. Renames when it can (the old site is kept
    until the new one is in place); if Windows holds the folder open, empties it and copies instead."""
    if not out.exists():
        stage.rename(out)
        return
    old = out.parent / f".{out.name}.old"
    if old.exists():
        shutil.rmtree(old)
    try:
        out.rename(old)
    except OSError:
        for child in out.iterdir():
            if child.is_dir():
                shutil.rmtree(child)
            else:
                child.unlink()
        shutil.copytree(stage, out, dirs_exist_ok=True)
        shutil.rmtree(stage, ignore_errors=True)
        return
    try:
        stage.rename(out)
    except OSError:
        old.rename(out)  # put the last good site back before giving up
        raise
    shutil.rmtree(old, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(ROOT / "docs"), help="output folder (default: docs)")
    ap.add_argument("--modules", default=None,
                    help="comma list of feature modules to bundle, e.g. motion,popups (default: all; "
                         "'none' for the base alone). For testing a module by itself; never for docs/.")
    a = ap.parse_args()
    out = Path(a.out).resolve()
    modules = None if a.modules is None else {m.strip() for m in a.modules.split(",") if m.strip() != "none"}
    if modules is not None and out == (ROOT / "docs").resolve():
        sys.exit("--modules builds a partial site; give it its own --out folder, not docs/")

    site = Site()
    site.load()
    site.collect_backlinks()

    css = bundle_css(modules)
    js = bundle_js(site, modules)
    ver = hashlib.sha1((css + js).encode("utf-8")).hexdigest()[:10]

    dash_check("assets/site.js", js)

    partials = site.icons
    layout = read(CONTENT / "partials" / "layout.html")

    # Only ever replace a folder this script made (it leaves a marker file), so a mistyped --out
    # cannot wipe something else. Checked before any work, so a refusal changes nothing.
    marker_name = ".alp-build"
    if out.exists() and any(out.iterdir()) and not (out / marker_name).exists():
        sys.exit(f"refusing to replace {out}: it is not empty and was not made by build.py")

    # Everything is written to a fresh folder beside the target first. The target is replaced only
    # when the build has no errors, so a failed build leaves the last good site exactly as it was.
    out.parent.mkdir(parents=True, exist_ok=True)
    stage = out.parent / f".{out.name}.building"
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir()
    write(stage / marker_name, "made by build.py; safe to delete and rebuild\n")

    for page in site.cfg["pages"]:
        page_html = site.render_page(page, layout, partials, ver)
        if page["id"] == "notfound":
            target = stage / "404.html"
        else:
            target = stage / page["slug"] / "index.html"
        dash_check(page["file"], page_html)
        left = re.findall(r"\{\{[^}]*\}\}", page_html)
        if left:
            fail(f"{page['file']}: unfilled tokens {sorted(set(left))}")
        ids = re.findall(r'\sid="([^"]+)"', page_html)
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        if dupes:
            fail(f"{page['file']}: duplicate ids {dupes}")
        write(target, page_html)

    write(stage / "assets" / "site.css", css)
    write(stage / "assets" / "site.js", js)
    for folder in ("fonts", "img", "photos"):
        src = ASSETS / folder
        if src.is_dir():
            shutil.copytree(src, stage / "assets" / folder)
    write(stage / ".nojekyll", "")

    if ERRORS:
        shutil.rmtree(stage, ignore_errors=True)
        print("BUILD FAILED (nothing written; the output folder is unchanged)")
        for e in ERRORS:
            print("  -", e)
        sys.exit(1)
    swap_into_place(stage, out)
    n_sections = sum(len(v) for v in site.sections.values())
    n_links = sum(len(v) for v in site.backlinks.values())
    print(f"built {len(site.cfg['pages'])} pages, {n_sections} sections, {n_links} backlinks, "
          f"css {len(css) // 1024} KB, js {len(js) // 1024} KB -> {out}")


if __name__ == "__main__":
    main()
