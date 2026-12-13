"""Shared scaffolding for the browser tests: opens pages from a built folder and collects pass and fail."""
import argparse
import os
import sys
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import sitetest  # noqa: E402

from playwright.sync_api import sync_playwright  # noqa: E402


class Suite:
    """A list of browser tests for one part of the site.

        suite = Suite("motion")

        @suite.test("reveals appear when scrolled to", path="", width=1280)
        def _(page):
            ...asserts...

        if __name__ == "__main__":
            suite.main()

    Each test gets a fresh browser context and a page already loaded at `path`.
    A test fails on an assertion, on any uncaught script error, or on a failed request,
    unless it was registered with allow_errors=True.

    Engines: every test runs in Chromium and in Firefox unless `engines` narrows it. In Firefox the
    colour scheme, reduced motion and phone settings are applied as browser preferences, so tests
    that share those settings share one browser. Firefox cannot run with JavaScript switched off
    here, so js=False tests are skipped there. A phone in Firefox has a coarse pointer and no hover
    (so ALP.canHover() is false) but page.tap() is not available: use click().
    """

    def __init__(self, name):
        self.name = name
        self.tests = []

    def test(self, title, path="", width=1280, height=800, scheme="light", reduced_motion=False,
             mobile=False, js=True, storage=None, allow_errors=False, engines=None, wait=350):
        """Register a test. `storage` is a dict of localStorage values set before the page loads.
        `engines` limits the test to some engines, e.g. ("chromium",)."""
        def register(fn):
            self.tests.append(dict(title=title, fn=fn, path=path, width=width, height=height, scheme=scheme,
                                   reduced_motion=reduced_motion, mobile=mobile, js=js, storage=storage or {},
                                   allow_errors=allow_errors, engines=engines, wait=wait))
            return fn
        return register

    def main(self, argv=None):
        ap = argparse.ArgumentParser(description="Browser tests: " + self.name)
        ap.add_argument("--docs", default=os.path.join(ROOT, "docs"), help="built site folder to test")
        ap.add_argument("--engine", choices=["chromium", "firefox", "webkit"], default="chromium")
        ap.add_argument("--only", help="run only tests whose title contains this text")
        a = ap.parse_args(argv)

        tally = dict(passed=0, failed=0, skipped=0)
        groups = {}   # browser settings -> tests; one group for engines that emulate per page
        for t in self.tests:
            if a.only and a.only.lower() not in t["title"].lower():
                continue
            if t["engines"] and a.engine not in t["engines"]:
                tally["skipped"] += 1
                print("SKIP  %s (not for %s)" % (t["title"], a.engine))
                continue
            if a.engine == "firefox" and not t["js"]:
                tally["skipped"] += 1
                print("SKIP  %s (Firefox cannot run without JavaScript here)" % t["title"])
                continue
            key = (t["scheme"], t["reduced_motion"], t["mobile"]) if a.engine == "firefox" else ()
            groups.setdefault(key, []).append(t)

        with sync_playwright() as p:
            for key, tests in groups.items():
                if key:
                    browser = sitetest.launch(p, a.engine, scheme=key[0], reduced_motion=key[1], touch=key[2])
                else:
                    browser = sitetest.launch(p, a.engine)
                for t in tests:
                    self._run(browser, t, a, tally)
                browser.close()
        print("\n%s on %s: %d passed, %d failed, %d skipped"
              % (self.name, a.engine, tally["passed"], tally["failed"], tally["skipped"]))
        sys.exit(1 if tally["failed"] else 0)

    @staticmethod
    def _run(browser, t, a, tally):
        opts = dict(viewport={"width": t["width"], "height": t["height"]}, color_scheme=t["scheme"],
                    reduced_motion="reduce" if t["reduced_motion"] else "no-preference",
                    java_script_enabled=t["js"])
        if t["mobile"] and a.engine != "firefox":
            opts.update(has_touch=True, is_mobile=True)
        ctx = browser.new_context(**opts)
        base = sitetest.mount(ctx, a.docs)
        if t["storage"]:
            pairs = ";".join("localStorage.setItem(%r,%r)" % (k, v) for k, v in t["storage"].items())
            ctx.add_init_script("try{%s}catch(e){}" % pairs)
        page = ctx.new_page()
        page.alp_base = base
        errors = []
        page.on("pageerror", lambda e: errors.append("script error: %s" % e))
        page.on("console", lambda m: errors.append("console error: %s" % m.text) if m.type == "error" else None)
        problem = None
        try:
            page.goto(base + t["path"], wait_until="load")
            page.wait_for_timeout(t["wait"])
            t["fn"](page)
            if not t["allow_errors"]:
                bad = ["request failed: %s %s" % (s, u) for (s, u) in sitetest.failures(ctx)
                       if not (s == 404 and t["path"].endswith("404.html"))]
                if errors or bad:
                    problem = "\n".join(errors + sorted(set(bad)))
        except AssertionError as e:
            line = traceback.extract_tb(e.__traceback__)[-1]
            problem = "assert failed at line %d: %s%s" % (line.lineno, line.line, (" :: %s" % e) if str(e) else "")
        except Exception as e:  # a timeout or a Playwright error is a failure too
            problem = "%s: %s" % (type(e).__name__, str(e).splitlines()[0] if str(e) else "")
        ctx.close()
        if problem:
            tally["failed"] += 1
            print("FAIL  %s\n      %s" % (t["title"], problem.replace("\n", "\n      ")))
        else:
            tally["passed"] += 1
            print("PASS  %s" % t["title"])


def scroll_to(page, y, settle=250):
    """Jump the window to a position (no smooth scrolling) and give observers time to react."""
    page.evaluate("y => window.scrollTo({top: y, left: 0, behavior: 'instant'})", y)
    page.wait_for_timeout(settle)


def scroll_into_view(page, selector, block="center", settle=350):
    """Bring an element into view, then wait for observers."""
    page.evaluate("([s, b]) => document.querySelector(s).scrollIntoView({block: b, behavior: 'instant'})", [selector, block])
    page.wait_for_timeout(settle)


def has_class(page, selector, name):
    return page.evaluate("([s, n]) => { const e = document.querySelector(s); return !!e && e.classList.contains(n); }", [selector, name])


def css_var(page, selector, name):
    """A custom property as the browser resolves it on the element (empty string when unset)."""
    return page.evaluate("([s, n]) => getComputedStyle(document.querySelector(s)).getPropertyValue(n).trim()", [selector, name])
