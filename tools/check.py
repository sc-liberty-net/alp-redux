"""Check a built site folder for broken links, missing anchors and missing files; with --external, also test outside links one at a time."""
import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent

URL_ATTRS = {"href", "src", "poster", "action", "xlink:href"}
ID_REF_ATTRS = {"aria-labelledby", "aria-describedby", "aria-controls", "aria-owns", "for", "list", "form", "headers"}
META_URL_NAMES = {"og:image", "og:url", "twitter:image"}
# Hosts that turn scripts away whatever the page; a refusal from them says nothing about the link.
SCRIPT_SHY = ("x.com", "twitter.com", "instagram.com", "facebook.com")


class Page(HTMLParser):
    """Collects every id, every address and every id reference on one page."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids = []
        self.urls = []      # (tag, attribute, value, line)
        self.idrefs = []    # (tag, attribute, value, line)
        self.blank = []     # links that open a new tab without rel="noopener"
        self.h1 = 0
        self.title = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        line = self.getpos()[0]
        if a.get("id") is not None:
            self.ids.append(a["id"])
        if tag == "h1":
            self.h1 += 1
        if tag == "title":
            self.title = True
        for name in URL_ATTRS:
            if name in a:
                self.urls.append((tag, name, a[name] or "", line))
        if "srcset" in a and a["srcset"]:
            for part in a["srcset"].split(","):
                bits = part.strip().split()
                if bits:
                    self.urls.append((tag, "srcset", bits[0], line))
        if tag == "meta" and (a.get("property") or a.get("name")) in META_URL_NAMES:
            self.urls.append((tag, "content", a.get("content") or "", line))
        for name in ID_REF_ATTRS:
            # "form" and "for" only mean an id reference on form controls and labels.
            if name not in a or a[name] is None:
                continue
            if name == "for" and tag not in ("label", "output"):
                continue
            if name == "form" and tag not in ("button", "input", "select", "textarea", "fieldset", "output"):
                continue
            if name == "list" and tag != "input":
                continue
            if name == "headers" and tag not in ("td", "th"):
                continue
            for ref in a[name].split():
                self.idrefs.append((tag, name, ref, line))
        if tag == "a" and a.get("target") == "_blank" and "noopener" not in (a.get("rel") or ""):
            self.blank.append((a.get("href") or "", line))

    handle_startendtag = handle_starttag


class Checker:
    def __init__(self, docs, base_url, base_path):
        self.docs = docs
        self.base_url = base_url.rstrip("/") + "/"
        self.base_path = "/" + base_path.strip("/") + "/"
        self.errors = []
        self.notes = []
        self.external = {}   # address -> first place it was seen
        self.pages = {}      # path inside docs -> Page
        self.checked = 0

    def err(self, where, msg):
        self.errors.append(f"{where}: {msg}")

    def note(self, where, msg):
        self.notes.append(f"{where}: {msg}")

    def load(self):
        for f in sorted(self.docs.rglob("*.html")):
            page = Page()
            page.feed(f.read_text(encoding="utf-8"))
            self.pages[f.relative_to(self.docs).as_posix()] = page

    def page_ids(self, rel):
        page = self.pages.get(rel)
        return set(page.ids) if page else set()

    def inside(self, site_path):
        """Turn a path inside the site ('', 'theplan/', 'assets/site.css') into a file, or None."""
        site_path = unquote(site_path)
        parts = []
        for bit in site_path.split("/"):
            if bit in ("", "."):
                continue
            if bit == "..":
                if not parts:
                    return None, "climbs above the site folder"
                parts.pop()
            else:
                parts.append(bit)
        target = self.docs.joinpath(*parts) if parts else self.docs
        if target.is_dir():
            if site_path and not site_path.endswith("/"):
                return target / "index.html", "folder link without its closing slash (the host answers with a redirect)"
            return target / "index.html", None
        return target, None

    def resolve(self, where, rel, value, same_page_ok=True):
        """Check one address found on page `rel`. Returns nothing; records errors and outside links."""
        self.checked += 1
        v = value.strip()
        if v == "":
            self.err(where, "empty address")
            return
        if v.startswith("#"):
            frag = v[1:]
            if frag == "":
                self.err(where, 'dead link "#"')
            elif frag not in self.page_ids(rel):
                self.err(where, f"anchor {v} does not exist on this page")
            return
        parts = urlsplit(v)
        if parts.scheme in ("mailto", "tel"):
            if parts.scheme == "mailto" and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", parts.path):
                self.err(where, f"malformed mail address {v}")
            return
        if parts.scheme in ("data", "blob", "javascript"):
            if parts.scheme == "javascript":
                self.err(where, "javascript: address")
            return
        if parts.scheme in ("http", "https") or v.startswith("//"):
            if v.startswith(self.base_url) or v.rstrip("/") + "/" == self.base_url:
                site_path = parts.path[len(self.base_path):] if parts.path.startswith(self.base_path) else None
                if site_path is None:
                    self.err(where, f"{v} is on this site's host but outside {self.base_path}")
                    return
            else:
                if parts.scheme == "http":
                    self.note(where, f"plain http link {v}")
                self.external.setdefault(v, where)
                return
        elif v.startswith("/"):
            if not parts.path.startswith(self.base_path):
                self.err(where, f"{v} starts at the host root, outside {self.base_path}; it breaks on the live site")
                return
            site_path = parts.path[len(self.base_path):]
        else:
            folder = rel.rsplit("/", 1)[0] + "/" if "/" in rel else ""
            site_path = folder + parts.path
        target, problem = self.inside(site_path)
        if target is None:
            self.err(where, f"{v} {problem}")
            return
        if problem:
            self.note(where, f"{v}: {problem}")
        if not target.is_file():
            self.err(where, f"{v} points at a missing file ({target.relative_to(self.docs).as_posix()})")
            return
        if parts.fragment:
            target_rel = target.relative_to(self.docs).as_posix()
            if target_rel in self.pages and unquote(parts.fragment) not in self.page_ids(target_rel):
                self.err(where, f"{v}: anchor #{parts.fragment} does not exist on {target_rel}")

    def check_pages(self):
        for rel, page in self.pages.items():
            ids = page.ids
            for dupe in sorted({i for i in ids if ids.count(i) > 1}):
                self.err(rel, f'id "{dupe}" is used more than once')
            if page.h1 != 1:
                self.err(rel, f"{page.h1} top-level headings (expected exactly 1)")
            if not page.title:
                self.err(rel, "no <title>")
            for tag, attr, value, line in page.urls:
                self.resolve(f"{rel}:{line} <{tag} {attr}>", rel, value)
            idset = set(ids)
            for tag, attr, ref, line in page.idrefs:
                if ref not in idset:
                    self.err(f"{rel}:{line} <{tag} {attr}>", f'points at id "{ref}", which is not on the page')
            for href, line in page.blank:
                self.err(f"{rel}:{line}", f'opens {href} in a new tab without rel="noopener"')

    def check_css(self):
        for f in sorted(self.docs.rglob("*.css")):
            rel = f.relative_to(self.docs).as_posix()
            text = f.read_text(encoding="utf-8")
            for m in re.finditer(r"url\(\s*(['\"]?)([^'\")]+)\1\s*\)", text):
                value = m.group(2).strip()
                # "#n" and "%23n" are references inside an inline SVG picture, not files.
                if value.startswith(("data:", "#", "%23")):
                    continue
                line = text.count("\n", 0, m.start()) + 1
                self.resolve(f"{rel}:{line} url()", rel, value)

    def check_script_data(self):
        """The scripts get a list of pages and sections (ALP_DATA); every entry must lead somewhere real."""
        js = self.docs / "assets" / "site.js"
        if not js.is_file():
            self.err("assets/site.js", "missing")
            return
        first = js.read_text(encoding="utf-8").split("\n", 1)[0]
        m = re.match(r"window\.ALP_DATA = (\{.*\});\s*$", first)
        if not m:
            self.err("assets/site.js", "the page list (ALP_DATA) is not on the first line")
            return
        data = json.loads(m.group(1))
        pages = data.get("pages", {})
        for pid, p in pages.items():
            if pid == "notfound":
                continue
            target, _ = self.inside(p.get("u", ""))
            if target is None or not target.is_file():
                self.err("assets/site.js", f'page "{pid}" points at a missing address "{p.get("u")}"')
        for pid in data.get("route", []):
            if pid not in pages:
                self.err("assets/site.js", f'route names an unknown page "{pid}"')
        for key, entry in data.get("index", {}).items():
            self.checked += 1
            where = f'assets/site.js index "{key}"'
            if entry.get("kind") == "ext" or "href" in entry:
                href = entry.get("href", "")
                if not href:
                    self.err(where, "outside entry without an address")
                elif not href.startswith("mailto:"):
                    self.external.setdefault(href, where)
                continue
            if entry.get("kind") == "term":
                # A glossary word: it opens a definition, so it needs a title and a meaning.
                if not entry.get("t") or not entry.get("s"):
                    self.err(where, "glossary word without a title or a meaning")
                continue
            pid, _, anchor = key.partition("#")
            if pid not in pages:
                self.err(where, "names an unknown page")
                continue
            target, _ = self.inside(pages[pid].get("u", ""))
            if target is None or not target.is_file():
                self.err(where, "its page file is missing")
                continue
            if anchor and anchor not in self.page_ids(target.relative_to(self.docs).as_posix()):
                self.err(where, f"anchor #{anchor} does not exist on that page")
            if not entry.get("t"):
                self.err(where, "has no title")

    def check_external(self, delay):
        """One request at a time, with a pause between them, so no host sees a burst."""
        results = []
        agent = "Mozilla/5.0 (compatible; site-link-check)"
        for n, (url, where) in enumerate(sorted(self.external.items())):
            if n:
                time.sleep(delay)
            status, detail = None, ""
            for method in ("HEAD", "GET"):
                req = urllib.request.Request(url, method=method, headers={"User-Agent": agent, "Accept": "*/*"})
                try:
                    with urllib.request.urlopen(req, timeout=25) as resp:
                        status = resp.status
                        detail = resp.headers.get("Content-Type", "")
                        break
                except urllib.error.HTTPError as e:
                    status, detail = e.code, str(e.reason)
                    if e.code in (400, 403, 405, 406, 501) and method == "HEAD":
                        time.sleep(delay)
                        continue
                    break
                except Exception as e:  # DNS failure, timeout, TLS trouble
                    status, detail = None, f"{type(e).__name__}: {e}"
                    break
            host = urlsplit(url).hostname or ""
            shy = any(host == h or host.endswith("." + h) for h in SCRIPT_SHY)
            if status is not None and 200 <= status < 400 and shy:
                # These hosts send the same empty shell for any address, so 200 proves the host, not the page.
                verdict = "host answered (page not provable)"
            elif status is not None and 200 <= status < 400:
                verdict = "ok"
            elif shy or status in (401, 403, 429, 999):
                verdict = "refused scripts (check by hand)"
                self.note(where, f"{url} answered {status}; the host turns scripts away, so open it by hand")
            elif status in (404, 410):
                verdict = "BROKEN"
                self.err(where, f"{url} answered {status}")
            else:
                verdict = "no clear answer"
                self.note(where, f"{url} gave no clear answer ({status} {detail})")
            results.append((url, status, verdict, detail))
            print(f"  {status if status is not None else '---'}  {verdict:32}  {url}", flush=True)
        return results


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--docs", default=str(ROOT / "docs"), help="built site folder to check (default: docs)")
    ap.add_argument("--external", action="store_true", help="also request every outside link, one at a time")
    ap.add_argument("--delay", type=float, default=6.0, help="seconds between outside requests (default 6)")
    ap.add_argument("--report", default=None, help="also write the full report to this file")
    a = ap.parse_args()

    docs = Path(a.docs).resolve()
    if not (docs / "index.html").is_file():
        sys.exit(f"{docs} has no index.html; build the site first")
    cfg = json.loads((ROOT / "content" / "site.json").read_text(encoding="utf-8"))

    c = Checker(docs, cfg["base_url"], cfg["base_path"])
    c.load()
    c.check_pages()
    c.check_css()
    c.check_script_data()

    lines = [f"checked {len(c.pages)} pages, {c.checked} addresses, {len(c.external)} distinct outside links"]
    if a.external:
        print(f"requesting {len(c.external)} outside links, {a.delay:g}s apart")
        results = c.check_external(a.delay)
        lines.append("outside links:")
        lines += [f"  {s if s is not None else '---'}  {v}  {u}  {d}" for u, s, v, d in results]
    else:
        lines.append("outside links (not requested; add --external):")
        lines += [f"  {u}" for u in sorted(c.external)]
    lines.append(f"{len(c.errors)} errors, {len(c.notes)} notes")
    lines += [f"ERROR  {e}" for e in c.errors]
    lines += [f"note   {n}" for n in c.notes]
    report = "\n".join(lines) + "\n"
    if a.report:
        Path(a.report).write_text(report, encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(report, end="")
    sys.exit(1 if c.errors else 0)


if __name__ == "__main__":
    main()
