"""Serve a built site folder to Playwright under the GitHub Pages subpath, with no real server or port."""
from pathlib import Path
from urllib.parse import urlparse, unquote

# The site is published at https://sc-liberty-net.github.io/alp-redux/, so tests run under the
# same /alp-redux/ subpath. A root-absolute link ("/principles/") fails here the way it would live.
BASE = "http://alp.test/alp-redux/"
SUBPATH = "/alp-redux/"

TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
    ".txt": "text/plain; charset=utf-8",
    ".xml": "application/xml; charset=utf-8",
    ".webmanifest": "application/manifest+json",
}


def mount(context, docs_dir):
    """Route http://alp.test/alp-redux/** to files in docs_dir. Returns the base URL.

    Requests made by the page are recorded on context.alp_log as (status, url) tuples, so a test
    can assert that nothing 404'd.
    """
    docs = Path(docs_dir).resolve()
    log = []
    context.alp_log = log

    def handle(route, request):
        url = urlparse(request.url)
        path = unquote(url.path)
        if not path.startswith(SUBPATH):
            log.append((404, request.url))
            return route.fulfill(status=404, content_type="text/plain", body="outside the site subpath")
        target = (docs / path[len(SUBPATH):]).resolve()
        if target != docs and docs not in target.parents:
            log.append((403, request.url))
            return route.fulfill(status=403, content_type="text/plain", body="forbidden")
        if target.is_dir():
            if not path.endswith("/"):
                log.append((301, request.url))
                return route.fulfill(status=301, headers={"Location": url.path + "/"})
            target = target / "index.html"
        if not target.is_file():
            log.append((404, request.url))
            missing = docs / "404.html"
            body = missing.read_bytes() if missing.is_file() else b"Not found"
            return route.fulfill(status=404, content_type=TYPES[".html"], body=body)
        log.append((200, request.url))
        ctype = TYPES.get(target.suffix.lower(), "application/octet-stream")
        return route.fulfill(status=200, content_type=ctype, body=target.read_bytes())

    context.route("http://alp.test/**", handle)
    return BASE


def firefox_prefs(scheme="light", reduced_motion=False, touch=False):
    """Firefox settings that stand in for Playwright's per-page emulation. When the installed Firefox
    is driven (see launch), colour scheme, reduced motion and touch can only be set this way, for the
    whole browser."""
    prefs = {
        "layout.css.prefers-color-scheme.content-override": 0 if scheme == "dark" else 1,
        "ui.prefersReducedMotion": 1 if reduced_motion else 0,
    }
    if touch:   # a phone: one coarse pointer, no hover
        prefs.update({"dom.w3c_touch_events.enabled": 1, "ui.primaryPointerCapabilities": 1,
                      "ui.allPointerCapabilities": 1})
    return prefs


def launch(playwright, engine="chromium", scheme="light", reduced_motion=False, touch=False):
    """Start a headless browser. For Firefox, Playwright's own build is tried first; if it will not
    start (a broken install), the Firefox installed on this computer is driven instead, with a
    throwaway profile. The keyword settings only matter for Firefox; other engines take them per page."""
    kind = getattr(playwright, engine)
    if engine != "firefox":
        return kind.launch()
    prefs = firefox_prefs(scheme, reduced_motion, touch)
    try:
        return kind.launch(firefox_user_prefs=prefs)
    except Exception:
        return kind.launch(channel="moz-firefox", firefox_user_prefs=prefs)


def failures(context):
    """Requests that did not come back 200 or a slash redirect."""
    return [(s, u) for (s, u) in getattr(context, "alp_log", []) if s not in (200, 301)]
