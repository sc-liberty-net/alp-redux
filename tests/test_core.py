"""Browser tests for the core script: theme switch, mobile menu, header state, and the no-script fallback."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # python -I leaves this folder off the path
from harness import Suite, scroll_to  # noqa: E402

suite = Suite("core")

THEME = "document.documentElement.getAttribute('data-theme')"


@suite.test("a first visit opens in light, even when the system is set to dark", scheme="dark")
def _(page):
    assert page.evaluate(THEME) == "light"
    assert page.locator(".site-header [data-theme-toggle]").is_visible()
    assert page.locator(".site-header [data-theme-toggle]").get_attribute("aria-label") == "Switch To Dark Theme"


@suite.test("theme button switches the theme and remembers it")
def _(page):
    assert page.evaluate(THEME) == "light"
    page.locator(".site-header [data-theme-toggle]").click()
    assert page.evaluate(THEME) == "dark"
    assert page.evaluate("localStorage.getItem('alp:theme')") == "dark"
    assert page.locator(".site-header [data-theme-toggle]").get_attribute("aria-label") == "Switch To Light Theme"
    page.reload(wait_until="load")
    assert page.evaluate(THEME) == "dark"
    page.locator(".site-header [data-theme-toggle]").click()
    assert page.evaluate(THEME) == "light"


@suite.test("a saved theme wins over the system setting", scheme="dark", storage={"alp:theme": "light"})
def _(page):
    assert page.evaluate(THEME) == "light"


@suite.test("a page brought back by the Back button follows a theme chosen on another page")
def _(page):
    assert page.evaluate(THEME) == "light"
    page.evaluate("""() => {
      localStorage.setItem('alp:theme', 'dark');
      window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: false }));
    }""")
    assert page.evaluate(THEME) == "light"                                  # an ordinary page show changes nothing
    page.evaluate("window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true }))")
    assert page.evaluate(THEME) == "dark"
    assert page.locator(".site-header [data-theme-toggle]").get_attribute("aria-label") == "Switch To Light Theme"
    assert page.evaluate("document.querySelector('meta[name=\"theme-color\"]').getAttribute('content')") == "#060e20"
    assert page.evaluate("localStorage.getItem('alp:theme')") == "dark"


@suite.test("the theme follows the Back button for real, from the back cache", engines=("firefox",))
def _(page):
    page.goto(page.alp_base + "theplan/", wait_until="load")
    page.evaluate("window.__fromCache = 'marker'")
    page.goto(page.alp_base + "principles/", wait_until="load")
    page.locator(".site-header [data-theme-toggle]").click()
    assert page.evaluate(THEME) == "dark"
    page.evaluate("history.back()")
    page.wait_for_timeout(1000)
    restored = page.evaluate("window.__fromCache === 'marker'")
    assert restored is True, "the page was reloaded, not restored from the back cache, so this proves nothing"
    assert page.evaluate(THEME) == "dark"
    assert page.locator(".site-header [data-theme-toggle]").get_attribute("aria-label") == "Switch To Light Theme"


@suite.test("Back and Forward between pages leave a clean console")
def _(page):
    # The harness fails a test on any script error, so an abandoned page transition that nobody
    # caught ("Transition was skipped") fails this test.
    page.goto(page.alp_base + "theplan/", wait_until="load")
    page.wait_for_timeout(300)
    page.goto(page.alp_base + "principles/", wait_until="load")
    page.wait_for_timeout(300)
    seen = []
    for move in ("history.back()", "history.forward()", "history.back()"):
        box = page.evaluate("(() => { const r = document.querySelector('h1').getBoundingClientRect(); return [r.left + 4, r.top + r.height / 2]; })()")
        page.mouse.click(box[0], box[1])                                  # Firefox moves through history only after a real interaction
        page.evaluate(move)
        page.wait_for_timeout(1000)
        seen.append(page.evaluate("location.pathname").rsplit("/", 2)[-2])   # page.url lags behind a back-cache restore in Firefox
    assert seen[0] == "theplan", seen                                      # the moves really happened


@suite.test("desktop shows the nav links and no menu button")
def _(page):
    assert page.locator(".site-nav").is_visible()
    assert not page.locator("[data-menu-open]").is_visible()


@suite.test("phone menu opens, traps nothing, and closes with Escape", width=375, height=812, mobile=True)
def _(page):
    assert not page.locator(".site-nav").is_visible()
    opener = page.locator("[data-menu-open]")
    assert opener.is_visible()
    opener.click()
    page.wait_for_timeout(400)
    assert page.evaluate("document.querySelector('[data-menu]').open") is True
    assert page.locator("[data-menu] a", has_text="Our Principles").is_visible()
    page.keyboard.press("Escape")
    page.wait_for_timeout(200)
    assert page.evaluate("document.querySelector('[data-menu]').open") is False
    assert page.evaluate("document.activeElement && document.activeElement.hasAttribute('data-menu-open')") is True


@suite.test("phone menu closes from its close button and from a link", width=375, height=812, mobile=True)
def _(page):
    page.locator("[data-menu-open]").click()
    page.wait_for_timeout(400)
    page.locator("[data-menu-close]").click()
    page.wait_for_timeout(200)
    assert page.evaluate("document.querySelector('[data-menu]').open") is False
    page.locator("[data-menu-open]").click()
    page.wait_for_timeout(400)
    page.locator("[data-menu] a", has_text="Our Principles").click()
    page.wait_for_load_state("load")
    assert page.url.endswith("/principles/")


@suite.test("header marks itself once the page has scrolled")
def _(page):
    assert page.evaluate("document.querySelector('[data-header]').classList.contains('is-scrolled')") is False
    scroll_to(page, 1600, settle=400)
    assert page.evaluate("document.querySelector('[data-header]').classList.contains('is-scrolled')") is True
    assert page.evaluate("document.querySelector('[data-header]').classList.contains('is-deep')") is True
    scroll_to(page, 0, settle=400)
    assert page.evaluate("document.querySelector('[data-header]').classList.contains('is-scrolled')") is False
    assert page.evaluate("document.querySelector('[data-header]').classList.contains('is-deep')") is False


@suite.test("nothing is left hidden when the motion script is absent or slow")
def _(page):
    state = page.evaluate("({anim: document.documentElement.classList.contains('anim'), ready: !!window.ALP_READY})")
    assert state["ready"] or not state["anim"], state


@suite.test("without JavaScript the page still shows its links and content", width=375, height=812, js=False)
def _(page):
    assert page.locator("html.no-js").count() == 1
    assert page.locator(".site-nav a", has_text="Our Principles").is_visible()
    assert not page.locator("[data-menu-open]").is_visible()
    assert page.locator("#hero-title").is_visible()
    assert page.locator(".join__nojs").is_visible()
    assert page.evaluate("getComputedStyle(document.querySelector('.statement__text')).opacity") == "1"


@suite.test("every page loads without script errors or missing files", path="principles/")
def _(page):
    for path in ["theplan/", "whitepaper/", "massie/", "404.html", ""]:
        page.goto(page.alp_base + path, wait_until="load")
        page.wait_for_timeout(250)
        assert page.locator("h1").count() == 1, path


if __name__ == "__main__":
    suite.main()
