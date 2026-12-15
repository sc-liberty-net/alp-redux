"""Browser tests for popups: link preview cards, glossary cards, tooltips, the phone sheet and one-time hints."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # python -I leaves this folder off the path
from harness import Suite, scroll_to, has_class  # noqa: E402
from harness import scroll_into_view as harness_scroll_into_view  # noqa: E402

suite = Suite("popups")

EDGE = 12        # a popup keeps this far from the edges of the window
CARD_GAP = 10    # space between a card and its link
TIP_GAP = 8      # space between a tooltip and its target
HINT_GAP = 12    # space between a hint and its target
NEAR = 1.5       # how close "the same place" has to be, in pixels

# Every hint already seen. Tests that are about something else start with this, so that no hint
# turns up in the middle of them.
NO_HINTS = {"alp:hints": '["xref","term","trail"]'}

HINT_TEXT = {
    "hover": "Hover a marked link to preview where it goes.",
    "tap": "Tap a marked link to preview where it goes.",
    "term": "Dotted words open a short definition.",
    "trail": "This ring tracks your route through the site.",
}


# ---------- what the tests look at ----------

# Everything about the open card (null when none is open), so a failed check can say what it saw.
CARD = """() => {
  const p = document.querySelector('.pop.is-open');
  if (!p) return null;
  const text = s => { const e = p.querySelector(s); return e ? e.textContent : ''; };
  const r = p.getBoundingClientRect();
  return {
    id: p.id, role: p.getAttribute('role'), placement: p.getAttribute('data-placement'),
    kind: text('.pop__kind span'), where: text('.pop__where'), title: text('.pop__title'),
    sum: text('.pop__sum'), meta: text('.pop__meta'),
    icons: p.querySelectorAll('svg.icon').length,
    focusable: p.querySelectorAll('a, button, input, select, textarea, [tabindex]').length,
    position: getComputedStyle(p).position,
    parent: p.parentNode === document.body ? 'body' : p.parentNode.nodeName.toLowerCase(),
    count: document.querySelectorAll('.pop').length,
    notch: r.left + parseFloat(p.style.getPropertyValue('--pop-x')),
    left: r.left, top: r.top, right: r.right, bottom: r.bottom, width: r.width, height: r.height
  };
}"""

# The same for the tooltip and for the hint.
BOX = """kind => {
  const p = document.querySelector('.' + kind + '.is-open');
  if (!p) return null;
  const r = p.getBoundingClientRect();
  const words = p.querySelector('.hint__text');
  return {
    id: p.id, role: p.getAttribute('role'), placement: p.getAttribute('data-placement'),
    text: words ? words.textContent : p.textContent,
    position: getComputedStyle(p).position,
    count: document.querySelectorAll('.' + kind).length,
    left: r.left, top: r.top, right: r.right, bottom: r.bottom, width: r.width, height: r.height
  };
}"""

# Open, and finished easing into place (a box is slightly small and offset while it eases in).
SETTLED = """kind => {
  const p = document.querySelector('.' + kind + '.is-open');
  if (!p) return false;
  const cs = getComputedStyle(p);
  return cs.opacity === '1' && cs.transform === 'none';
}"""

RECT = """([s, part]) => {
  const e = document.querySelector(s);
  const r = part === null ? e.getBoundingClientRect() : e.getClientRects()[part];
  return {left: r.left, top: r.top, right: r.right, bottom: r.bottom, width: r.width, height: r.height};
}"""

FOCUS_IS = "s => document.activeElement === document.querySelector(s)"

# Stops a click from leaving the page, and notes whether the site's own script had already held it back.
# It listens on window, which hears a click after everything on document has.
CLICK_SPY = """() => {
  window.__held = [];
  window.addEventListener('click', e => { window.__held.push(e.defaultPrevented); e.preventDefault(); });
}"""


# Resolves to true once an element has come to rest: nothing is easing it (or anything it sits
# inside) into place, and its box has not changed for a run of animation frames. When the whole
# site's scripts are present a section may still be sliding into view as a test turns to it, and a
# mouse aimed at where a link was a moment ago would miss it.
STILL = """async ([s, frames, limit]) => {
  const e = document.querySelector(s);
  if (!e) return false;
  const box = () => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.width, r.height].join(' '); };
  const easing = () => document.getAnimations().some(a => {
    const target = a.effect && a.effect.target;
    if (!target || !target.contains(e) || a.playState !== 'running') return false;
    return isFinite(a.effect.getComputedTiming().endTime);
  });
  const started = performance.now();
  let last = box(), same = 0;
  while (same < frames || easing()) {
    if (performance.now() - started > limit) return false;
    await new Promise(next => requestAnimationFrame(next));
    const now = box();
    same = now === last ? same + 1 : 0;
    last = now;
  }
  return true;
}"""


def wait_still(page, selector):
    """Wait until an element has stopped moving, so that what is measured next stays true."""
    assert page.evaluate(STILL, [selector, 6, 5000]), selector + " never came to rest"


def scroll_into_view(page, selector, block="center", settle=350):
    """The harness's scroll, then a wait until the thing scrolled to has finished arriving."""
    harness_scroll_into_view(page, selector, block=block, settle=settle)
    wait_still(page, selector)


def wait_open(page, kind="pop", timeout=6000):
    """Wait for the card ("pop"), tooltip ("tip") or hint ("hint") to be open and settled."""
    page.wait_for_function(SETTLED, arg=kind, timeout=timeout)


def wait_shut(page, kind="pop", timeout=6000):
    page.wait_for_function("kind => !document.querySelector('.' + kind + '.is-open')", arg=kind, timeout=timeout)


def is_open(page, kind="pop"):
    return page.evaluate("kind => !!document.querySelector('.' + kind + '.is-open')", kind)


def rect(page, selector, part=None):
    """Where an element is in the window. With part, one line of an element that wraps over several."""
    return page.evaluate(RECT, [selector, part])


def view(page):
    return page.evaluate("({w: document.documentElement.clientWidth, h: document.documentElement.clientHeight})")


def entry(page, key):
    """What the build's index says about a key: the truth a card is checked against."""
    return page.evaluate("k => ALP.data.index[k]", key)


def attr(page, selector, name):
    return page.evaluate("([s, n]) => document.querySelector(s).getAttribute(n)", [selector, name])


def engine(page):
    return page.context.browser.browser_type.name


def park(page):
    """Rest the mouse in the bottom left corner, on nothing in particular."""
    page.mouse.move(3, page.viewport_size["height"] - 3, steps=2)


def point_at(page, selector, part=0, dx=0.5, dy=0.5, scroll=True):
    """Move the mouse onto an element: onto one of its lines when it wraps, at a share of its width and height."""
    if scroll:
        page.evaluate("s => document.querySelector(s).scrollIntoView({block: 'center', behavior: 'instant'})", selector)
    wait_still(page, selector)
    spot = page.evaluate("""([s, part, dx, dy]) => {
        const r = document.querySelector(s).getClientRects()[part];
        return {x: r.left + r.width * dx, y: r.top + r.height * dy};
    }""", [selector, part, dx, dy])
    page.mouse.move(spot["x"], spot["y"], steps=3)
    return spot


def tab_to(page, selector, scope="body"):
    """Move keyboard focus onto an element the way a reader does: focus whatever comes just before it, then press Tab."""
    wait_still(page, selector)
    found = page.evaluate("""([s, scope]) => {
        const target = document.querySelector(s);
        const all = Array.from(document.querySelector(scope).querySelectorAll('a[href], button, input, select, textarea, [tabindex]'))
          .filter(e => e.tabIndex >= 0 && !e.disabled && e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden');
        const i = all.indexOf(target);
        if (i < 1) return false;
        all[i - 1].focus({preventScroll: true});
        return true;
    }""", [selector, scope])
    assert found, "nothing to tab from, before " + selector
    page.keyboard.press("Tab")
    assert page.evaluate(FOCUS_IS, selector), "Tab did not land on " + selector


def tap(page, selector):
    """Tap an element the way a phone does. Firefox here has no touch input to give, so it clicks."""
    page.evaluate("s => document.querySelector(s).scrollIntoView({block: 'center', behavior: 'instant'})", selector)
    wait_still(page, selector)
    spot = page.evaluate("""s => {
        const r = document.querySelector(s).getClientRects()[0];
        return {x: r.left + r.width / 2, y: r.top + r.height / 2};
    }""", selector)
    if engine(page) == "firefox":
        page.mouse.click(spot["x"], spot["y"])
    else:
        page.touchscreen.tap(spot["x"], spot["y"])


def assert_inside_window(page, box):
    v = view(page)
    assert box["left"] >= EDGE - 0.01 and box["right"] <= v["w"] - EDGE + 0.01, ("too close to a side of the window", box, v)
    assert box["top"] >= EDGE - 0.01 and box["bottom"] <= v["h"] - EDGE + 0.01, ("too close to the top or bottom of the window", box, v)


def assert_beside(box, target, gap):
    """The box sits one gap above its target or one gap below it, as its data-placement says."""
    if box["placement"] == "top":
        assert abs(box["bottom"] - (target["top"] - gap)) <= NEAR, ("not just above its target", box, target)
    else:
        assert box["placement"] == "bottom", box
        assert abs(box["top"] - (target["bottom"] + gap)) <= NEAR, ("not just below its target", box, target)


def overlap(a, b):
    """Shared area of two rectangles, in square pixels."""
    w = min(a["right"], b["right"]) - max(a["left"], b["left"])
    h = min(a["bottom"], b["bottom"]) - max(a["top"], b["top"])
    return max(0, w) * max(0, h)


def luminance(css_colour):
    """Relative luminance of an rgb() or rgba() colour, as WCAG defines it."""
    parts = css_colour[css_colour.index("(") + 1:css_colour.index(")")].replace("/", " ").replace(",", " ").split()
    channels = []
    for raw in parts[:3]:
        c = float(raw) / 255
        channels.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast(colour_a, colour_b):
    hi, lo = sorted([luminance(colour_a), luminance(colour_b)], reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def seen_hints(page):
    raw = page.evaluate("localStorage.getItem('alp:hints')")
    return json.loads(raw) if raw else []


def reload_with_hints_seen(page, seen):
    """Load the page again with these hints already seen.

    The harness's storage option writes its values again on every load, which would undo what the
    page itself saved. A test that reloads to see what was remembered sets the list this way instead."""
    page.evaluate("v => localStorage.setItem('alp:hints', v)", json.dumps(seen))
    page.reload(wait_until="load")
    page.wait_for_timeout(350)


def engage(page):
    """Act like a reader who has started using the page (a key press). Hints about words and links
    only start looking once the reader has engaged, so nothing pops up over the page as it opens."""
    page.keyboard.press("Shift")


# True when an element holds exactly the build's icon of that name (compared as the browser writes both out).
ICON_IS = """([s, name]) => {
  const holder = document.createElement('span');
  holder.innerHTML = ALP.data.icons[name];
  const e = document.querySelector(s);
  return !!e && holder.innerHTML.length > 20 && e.innerHTML === holder.innerHTML;
}"""


def assert_hint_icon(page, name):
    assert page.evaluate(ICON_IS, [".hint .hint__icon", name]), "the hint does not show the " + name + " icon"


# The thing the open hint points at, and whether that is a marked link, a glossary word or the route ring.
HINTED = """() => {
  const all = Array.from(document.querySelectorAll('.is-hinted'));
  if (all.length !== 1) return {count: all.length};
  const e = all[0];
  const r = e.getBoundingClientRect();
  return {count: 1, isXref: e.matches('main a.xref'), isTerm: e.matches('main button.term'), isRing: e.matches('[data-header] [data-trail-toggle]'),
    left: r.left, top: r.top, right: r.right, bottom: r.bottom, width: r.width, height: r.height};
}"""


# ---------- preview cards: content and the link to the trigger ----------

@suite.test("hovering a link opens a card with that link's title and summary, beside it and inside the window",
            path="theplan/", storage=NO_HINTS)
def _(page):
    link = 'main a.xref[data-ref="whitepaper#why-not-new"]'
    want = entry(page, "whitepaper#why-not-new")
    assert attr(page, link, "aria-describedby") is None
    point_at(page, link)
    wait_open(page)
    card = page.evaluate(CARD)
    assert card["title"] == want["t"] and card["sum"] == want["s"], card
    assert card["kind"] == "Section" and card["where"] == want["k"], card
    assert card["meta"] == "" and card["icons"] == 1, card
    assert card["role"] == "tooltip" and card["id"], card
    assert card["focusable"] == 0, "a hover card must hold nothing the keyboard can land on"
    assert card["count"] == 1 and card["parent"] == "body", card
    assert attr(page, link, "aria-describedby") == card["id"]
    assert has_class(page, link, "is-open")
    assert_inside_window(page, card)
    assert_beside(card, rect(page, link, 0), CARD_GAP)

    park(page)
    wait_shut(page)
    assert attr(page, link, "aria-describedby") is None, "aria-describedby was not put back as it was"
    assert not has_class(page, link, "is-open")


@suite.test("the mouse can travel from a link across the gap onto its card; moving away closes it",
            path="theplan/", storage=NO_HINTS)
def _(page):
    link = 'main a.xref[data-ref="whitepaper#why-not-new"]'
    spot = point_at(page, link)
    wait_open(page)
    card = page.evaluate(CARD)
    target = rect(page, link, 0)
    x = min(max(spot["x"], card["left"] + 6), card["right"] - 6)
    gap_y = (card["bottom"] + target["top"]) / 2 if card["placement"] == "top" else (target["bottom"] + card["top"]) / 2
    page.mouse.move(x, gap_y, steps=2)
    page.wait_for_timeout(350)
    assert is_open(page), "the card closed while the mouse was crossing the gap"
    page.mouse.move((card["left"] + card["right"]) / 2, (card["top"] + card["bottom"]) / 2, steps=3)
    page.wait_for_timeout(450)
    assert is_open(page), "the card closed while the mouse was resting on it"
    park(page)
    wait_shut(page)


@suite.test("an outside link's card says Outside Link, shows its note, and aria-describedby is restored exactly",
            storage=NO_HINTS)
def _(page):
    link = "a.site-header__donate"
    want = entry(page, "ext:donate")
    assert attr(page, link, "aria-describedby") == "note-new-tab"
    point_at(page, link)
    wait_open(page)
    card = page.evaluate(CARD)
    assert card["kind"] == "Outside Link" and card["where"] == "", card
    assert card["title"] == want["t"] and card["sum"] == want["s"] and card["meta"] == want["m"], card
    assert card["icons"] == 2, card
    assert attr(page, link, "aria-describedby") == "note-new-tab " + card["id"], "the card's id goes after what was already there"
    park(page)
    wait_shut(page)
    assert attr(page, link, "aria-describedby") == "note-new-tab"


@suite.test("card kinds and their icons: Page for a page, Document for a PDF, Outside Link for an outside page and for a mail address",
            path="whitepaper/", storage=NO_HINTS)
def _(page):
    # True when the open card's top line starts with exactly the build's icon of that name.
    kind_icon_is = """name => {
        const holder = document.createElement('span');
        holder.innerHTML = ALP.data.icons[name];
        const svg = document.querySelector('.pop.is-open .pop__kind svg');
        return !!svg && holder.innerHTML.length > 20 && svg.outerHTML === holder.innerHTML;
    }"""
    title_is = "t => { const e = document.querySelector('.pop.is-open .pop__title'); return !!e && e.textContent === t; }"

    pdf = 'main a[data-ext="whitepaper-pdf"]'
    point_at(page, pdf)
    wait_open(page)
    card = page.evaluate(CARD)
    assert card["kind"] == "Document" and card["title"] == entry(page, "ext:whitepaper-pdf")["t"], card
    assert card["meta"] == entry(page, "ext:whitepaper-pdf")["m"], card
    assert page.evaluate(kind_icon_is, "pdf"), "a PDF's card does not show the pdf icon"

    whole_page = 'main a.xref[data-ref="massie"]'
    point_at(page, whole_page)
    page.wait_for_function(title_is, arg=entry(page, "massie")["t"])
    wait_open(page)
    card = page.evaluate(CARD)
    assert card["kind"] == "Page" and card["where"] == "" and card["count"] == 1, card
    assert page.evaluate(kind_icon_is, "file"), "a page's card does not show the file icon"

    outside = 'footer a[data-ext="official"]'
    point_at(page, outside)
    page.wait_for_function(title_is, arg=entry(page, "ext:official")["t"])
    card = page.evaluate(CARD)
    assert card["kind"] == "Outside Link" and card["meta"] == entry(page, "ext:official")["m"], card
    assert page.evaluate(kind_icon_is, "arrow_up_right"), "an outside page's card does not show the arrow icon"

    # No page links to a mail address any more (the footer's mail link is gone), but site.json may
    # still name one, so the card for it is checked with an index entry and a link made here.
    page.evaluate("""() => {
        ALP.data.index['ext:t-mail'] = {kind: 'ext', t: 'Write To The Party', s: 'A mail address.', m: 'Opens your mail app', href: 'mailto:someone@example.org'};
        document.querySelector('main').insertAdjacentHTML('afterbegin',
          '<p style="padding: 2rem"><a id="t-mail" href="mailto:someone@example.org" data-ext="t-mail">Write To The Party</a></p>');
    }""")
    park(page)
    wait_shut(page)
    point_at(page, "#t-mail")
    page.wait_for_function(title_is, arg="Write To The Party")
    card = page.evaluate(CARD)
    assert card["kind"] == "Outside Link" and card["meta"] == "Opens your mail app" and card["sum"] == "A mail address.", card
    assert page.evaluate(kind_icon_is, "mail"), "a mail address's card does not show the mail icon"


@suite.test("tabbing to a link opens its card at once; Escape closes it and focus stays on the link",
            path="theplan/", storage=NO_HINTS)
def _(page):
    link = "main a.xref[data-ref]"
    key = attr(page, link, "data-ref")
    scroll_into_view(page, link)
    tab_to(page, link)
    assert is_open(page), "no card the moment the keyboard landed on the link"
    wait_open(page)
    card = page.evaluate(CARD)
    assert card["title"] == entry(page, key)["t"], card
    assert attr(page, link, "aria-describedby") == card["id"]
    assert_inside_window(page, card)

    page.keyboard.press("Escape")
    assert not is_open(page), "Escape left the card open"
    assert page.evaluate(FOCUS_IS, link), "Escape moved focus off the link"
    assert attr(page, link, "aria-describedby") is None
    page.wait_for_timeout(400)
    assert not is_open(page), "the card came back after Escape"

    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Tab")
    assert has_class(page, link, "is-open"), "coming back to the link with the keyboard did not open its card again"
    page.keyboard.press("Tab")
    assert not has_class(page, link, "is-open"), "the card stayed open after focus left the link"
    assert attr(page, link, "aria-describedby") is None


@suite.test("tabbing to a link the browser still has to scroll to puts its card beside the link, not where the window was",
            path="theplan/", storage=NO_HINTS)
def _(page):
    # The site scrolls smoothly. Chrome reports the focus first and then glides the page to the
    # link, so the link is still outside the window at the moment its card is placed.
    arrived = "s => { const r = document.querySelector(s).getClientRects()[0]; return r.top >= 0 && r.bottom <= document.documentElement.clientHeight; }"
    step_from = """([s, back]) => {
        const all = Array.from(document.querySelectorAll('a[href], button, input, select, textarea, [tabindex]'))
          .filter(e => e.tabIndex >= 0 && !e.disabled && e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden');
        const i = all.indexOf(document.querySelector(s));
        const from = all[back ? i + 1 : i - 1];
        if (i < 0 || !from) return false;
        from.focus({preventScroll: true});
        return true;
    }"""

    # Forwards: a link well below the window.
    below = page.evaluate("""() => {
        const h = document.documentElement.clientHeight;
        const link = Array.from(document.querySelectorAll('main a.xref[data-ref]')).find(a => a.getBoundingClientRect().top > h + 300);
        if (!link) return false;
        link.id = 't-below';
        return true;
    }""")
    assert below, "no marked link far enough below the window to test with"
    assert page.evaluate(step_from, ["#t-below", False])
    page.keyboard.press("Tab")
    assert page.evaluate(FOCUS_IS, "#t-below"), "Tab did not land on the link"
    page.wait_for_function(arrived, arg="#t-below")
    wait_still(page, "#t-below")
    wait_open(page)
    card = page.evaluate(CARD)
    assert card["title"] == entry(page, attr(page, "#t-below", "data-ref"))["t"], card
    assert_inside_window(page, card)
    assert_beside(card, rect(page, "#t-below", 0), CARD_GAP)

    # Backwards: from the bottom of the page up to a link well above the window.
    page.keyboard.press("Escape")
    page.evaluate("window.scrollTo({top: document.documentElement.scrollHeight, left: 0, behavior: 'instant'})")
    page.wait_for_timeout(300)
    page.evaluate("document.querySelector('#t-below').id = 't-above'")
    assert rect(page, "#t-above", 0)["bottom"] < -300, "the link is not far enough above the window to test with"
    assert page.evaluate(step_from, ["#t-above", True])
    page.keyboard.press("Shift+Tab")
    assert page.evaluate(FOCUS_IS, "#t-above"), "Shift+Tab did not land on the link"
    page.wait_for_function(arrived, arg="#t-above")
    wait_still(page, "#t-above")
    wait_open(page)
    card = page.evaluate(CARD)
    assert_inside_window(page, card)
    assert_beside(card, rect(page, "#t-above", 0), CARD_GAP)


@suite.test("a mouse click on a link closes its card, and the card does not come back while the mouse rests there",
            path="theplan/", storage=NO_HINTS)
def _(page):
    link = 'main a.xref[data-ref="whitepaper#why-not-new"]'
    page.evaluate(CLICK_SPY)
    point_at(page, link)
    wait_open(page)
    page.mouse.down()
    page.mouse.up()
    assert not is_open(page), "the card stayed open after its link was clicked"
    assert page.evaluate("window.__held") == [False], "on a hover device a click must go straight through"
    page.wait_for_timeout(450)
    assert not is_open(page), "the card came back although the mouse had not left the link"
    assert not is_open(page, "sheet") and page.locator("dialog.sheet[open]").count() == 0


@suite.test("only one card at a time: moving to another link swaps the card and frees the first link",
            path="theplan/", storage=NO_HINTS)
def _(page):
    first = 'main a.xref[data-ref="whitepaper#why-not-new"]'
    second = 'main a.xref[data-ref="whitepaper#vehicle"]'
    point_at(page, first)
    wait_open(page)
    point_at(page, second)
    page.wait_for_function("t => { const e = document.querySelector('.pop.is-open .pop__title'); return !!e && e.textContent === t; }",
                           arg=entry(page, "whitepaper#vehicle")["t"])
    card = page.evaluate(CARD)
    assert card["count"] == 1, "there must only ever be one card element"
    assert attr(page, first, "aria-describedby") is None and not has_class(page, first, "is-open")
    assert attr(page, second, "aria-describedby") == card["id"]


@suite.test("a finger never opens a hover card: touch pointer events are ignored, mouse ones are not",
            path="theplan/", storage=NO_HINTS)
def _(page):
    link = 'main a.xref[data-ref="whitepaper#why-not-new"]'
    scroll_into_view(page, link)
    # Each pointer moves (pointermove) and so arrives (pointerover), as a real one does.
    send = """([s, type]) => {
        const e = document.querySelector(s);
        const r = e.getClientRects()[0];
        document.body.dispatchEvent(new PointerEvent('pointermove', {bubbles: true, pointerType: type, clientX: r.left - 6, clientY: r.top - 6}));
        e.dispatchEvent(new PointerEvent('pointerover', {bubbles: true, pointerType: type, clientX: r.left + 2, clientY: r.top + 2}));
    }"""
    page.evaluate(send, [link, "touch"])
    page.wait_for_timeout(500)
    assert not is_open(page), "a touch pointer opened a hover card"
    page.evaluate(send, [link, "mouse"])
    wait_open(page)


# ---------- preview cards: Escape and dialogs ----------

@suite.test("a link that slides under a resting mouse opens no card until the mouse itself moves",
            path="theplan/", storage=NO_HINTS)
def _(page):
    page.evaluate("""() => document.querySelector('main').insertAdjacentHTML('afterbegin',
        '<p style="margin: 0; padding: 30rem 2rem 12rem">' +
        '<a id="t-slide" class="xref" href="../principles/" data-ref="principles">A Sliding Link</a></p>')""")
    top = page.evaluate("Math.round(document.querySelector('#t-slide').getBoundingClientRect().top + window.scrollY)")
    scroll_to(page, top - 300)
    wait_still(page, "#t-slide")
    link = rect(page, "#t-slide")
    x, y = (link["left"] + link["right"]) / 2, (link["top"] + link["bottom"]) / 2 + 120
    page.mouse.move(x, y, steps=3)
    page.wait_for_timeout(400)
    assert not is_open(page), "the resting place chosen for the mouse already shows a card"
    # The page moves under the resting mouse (here it scrolls; a form step that got shorter does the
    # same) and the link comes to rest under the mouse.
    page.evaluate("window.scrollBy({top: -120, left: 0, behavior: 'instant'})")
    page.wait_for_timeout(900)
    assert page.evaluate("document.querySelector('#t-slide').matches(':hover')"), "the link did not end up under the mouse"
    assert not is_open(page), "a card opened for a link the mouse never moved onto"
    # The reader moves the mouse a little: now it is a real rest on the link.
    page.mouse.move(x + 3, y, steps=2)
    wait_open(page)
    assert page.evaluate(CARD)["title"] == entry(page, "principles")["t"]


@suite.test("Escape closes a card inside an open dialog and leaves the dialog open; a second Escape closes the dialog",
            width=375, height=812, mobile=True, storage=NO_HINTS)
def _(page):
    dialog_open = "document.querySelector('[data-menu]').open"
    page.locator("[data-menu-open]").click()
    page.wait_for_function("() => " + dialog_open)
    page.wait_for_timeout(400)
    page.evaluate("""() => document.querySelector('[data-menu] .menu__actions').insertAdjacentHTML('afterbegin',
        '<a class="btn btn--ghost" id="t-in-dialog" href="./principles/" data-ref="principles">Our Principles</a>')""")
    tab_to(page, "#t-in-dialog", scope="[data-menu]")
    wait_open(page)
    card = page.evaluate(CARD)
    assert card["title"] == entry(page, "principles")["t"], card
    assert card["parent"] == "dialog", "a card for a link in a dialog must be inside that dialog, or it is drawn underneath"
    assert_inside_window(page, card)
    assert_beside(card, rect(page, "#t-in-dialog"), CARD_GAP)

    page.keyboard.press("Escape")
    assert not is_open(page), "Escape left the card open"
    page.wait_for_timeout(300)
    assert page.evaluate(dialog_open) is True, "the first Escape closed the dialog as well as the card"
    assert page.evaluate(FOCUS_IS, "#t-in-dialog"), "Escape moved focus"

    page.keyboard.press("Escape")
    page.wait_for_function("() => !" + dialog_open)
    assert page.evaluate("document.querySelectorAll('.pop.is-open, .tip.is-open').length") == 0


# ---------- preview cards: which links get one ----------

@suite.test('data-preview="off" never opens a card, by mouse or by keyboard', storage=NO_HINTS)
def _(page):
    link = '.ribbon a[data-ext="official"]'
    assert attr(page, link, "data-preview") == "off"
    point_at(page, link)
    page.wait_for_timeout(600)
    assert not is_open(page), "a card opened for a link marked data-preview=off"
    tab_to(page, link)
    page.wait_for_timeout(300)
    assert not is_open(page), "keyboard focus opened a card for a link marked data-preview=off"
    assert attr(page, link, "aria-describedby") == "note-new-tab"
    assert page.locator(".pop").count() == 0


@suite.test("a key that is not in the index shows nothing and breaks nothing", path="theplan/", storage=NO_HINTS)
def _(page):
    page.evaluate("""() => document.querySelector('main').insertAdjacentHTML('afterbegin',
        '<p id="t-unknown" style="padding: 2rem">' +
        '<a id="t-ref" href="#t-unknown" data-ref="no-such-page#nowhere">Nowhere</a> ' +
        '<a id="t-proto" href="#t-unknown" data-ref="constructor">Constructor</a> ' +
        '<a id="t-ext" class="xref" href="#t-unknown" data-ext="no-such-site">Outside</a> ' +
        '<a id="t-empty" href="#t-unknown" data-ref="">Empty</a> ' +
        '<button id="t-term" type="button" class="term" data-term="no-such-word">word</button></p>')""")
    scroll_to(page, 0)
    for target in ["#t-ref", "#t-proto", "#t-ext", "#t-empty", "#t-term"]:
        point_at(page, target)
        page.wait_for_timeout(350)
        assert not is_open(page), "a card opened for " + target
    tab_to(page, "#t-proto")
    tab_to(page, "#t-term")
    page.keyboard.press("Enter")
    page.locator("#t-term").click()
    page.locator("#t-ext").click()
    page.wait_for_timeout(200)
    assert not is_open(page) and page.locator("dialog.sheet[open]").count() == 0
    assert attr(page, "#t-term", "aria-expanded") is None
    # the real ones on the same page still work
    point_at(page, 'main a.xref[data-ref="whitepaper#why-not-new"]')
    wait_open(page)


@suite.test("a link with both a card and a tooltip shows the card only", path="theplan/", storage=NO_HINTS)
def _(page):
    page.evaluate("""() => document.querySelector('main').insertAdjacentHTML('afterbegin',
        '<p style="padding: 2rem"><a id="t-both" href="../principles/" data-ref="principles" data-tip="A Tooltip">Both</a></p>')""")
    scroll_to(page, 0)
    point_at(page, "#t-both")
    wait_open(page)
    page.wait_for_timeout(500)
    assert not is_open(page, "tip"), "a tooltip opened beside a card for the same link"
    assert is_open(page)


@suite.test("the Not Found page has almost no hooks and still gives its links cards", path="404.html", storage=NO_HINTS)
def _(page):
    link = 'a.lost__stop[data-ref="principles"]'
    point_at(page, link)
    wait_open(page)
    assert page.evaluate(CARD)["title"] == entry(page, "principles")["t"]


# ---------- preview cards: placement ----------

@suite.test("a card goes below its link when there is room, so it does not hide what was just read, and above near the bottom of the window",
            path="theplan/", storage=NO_HINTS)
def _(page):
    roomy = 'main a.xref[data-ref="whitepaper#opportunity"]'
    point_at(page, roomy)
    wait_open(page)
    card = page.evaluate(CARD)
    target = rect(page, roomy, 0)
    assert target["top"] - card["height"] - CARD_GAP > 120, "the test link has no room above it either: nothing to choose"
    assert card["placement"] == "bottom", ("the card opened above its link although there was room below", card, target)
    assert_beside(card, target, CARD_GAP)
    assert_inside_window(page, card)

    # Near the bottom of the window there is no room below, so it goes above.
    park(page)
    wait_shut(page)
    page.evaluate("s => document.querySelector(s).scrollIntoView({block: 'end', behavior: 'instant'})", roomy)
    page.evaluate("window.scrollBy({top: -30, left: 0, behavior: 'instant'})")
    point_at(page, roomy, scroll=False)
    wait_open(page)
    card = page.evaluate(CARD)
    assert card["placement"] == "top", card
    assert_beside(card, rect(page, roomy, 0), CARD_GAP)
    assert_inside_window(page, card)


@suite.test("a popup for something that only peeks into the bottom of the window sits one gap above it, not further",
            path="theplan/", storage=NO_HINTS)
def _(page):
    # A button pinned so that only its top pixel shows at the bottom of the window. Pinned, so that
    # keyboard focus does not scroll it into view first; its tooltip goes through the same placing
    # as a card does.
    page.evaluate("""() => {
        document.querySelector('main').insertAdjacentHTML('afterbegin',
          '<p style="margin: 2rem"><a id="t-before" href="#t-low">Before</a> <button id="t-low" type="button" data-tip="Peeking Out" ' +
          'style="position: fixed; left: 200px; height: 40px; margin: 0; z-index: 30">Peeking Out</button></p>');
        document.querySelector('#t-low').style.top = (document.documentElement.clientHeight - 1) + 'px';
    }""")
    v = view(page)
    tab_to(page, "#t-low")
    wait_open(page, "tip")
    target = rect(page, "#t-low")
    assert v["h"] - 1.5 < target["top"] < v["h"], ("the button is not peeking in by a pixel", target, v)
    tip = page.evaluate(BOX, "tip")
    assert tip["placement"] == "top", tip
    assert_beside(tip, target, TIP_GAP)


@suite.test("a card for a link at the right edge stays 12px inside the window and its notch still points at the link",
            storage=NO_HINTS)
def _(page):
    link = "a.site-header__donate"
    point_at(page, link)
    wait_open(page)
    card = page.evaluate(CARD)
    target = rect(page, link)
    v = view(page)
    centre = (target["left"] + target["right"]) / 2
    assert centre + card["width"] / 2 > v["w"] - EDGE, "this link is not close enough to the edge to test anything"
    assert_inside_window(page, card)
    assert card["right"] >= v["w"] - EDGE - 2, ("the card moved further in than it needed to", card, v)
    assert abs(card["notch"] - centre) <= NEAR, ("the notch does not point at the link", card, target)


@suite.test("on a narrow screen a card keeps 12px clear on both sides", path="principles/", width=375, height=812,
            storage=NO_HINTS)
def _(page):
    link = "main a.xref[data-ref]"
    point_at(page, link)
    wait_open(page)
    card = page.evaluate(CARD)
    assert_inside_window(page, card)
    assert card["width"] <= view(page)["w"] - 2 * EDGE + 0.01, card
    assert_beside(card, rect(page, link, 0), CARD_GAP)


@suite.test("a link that covers a whole card places its preview against that card's box", path="theplan/", storage=NO_HINTS)
def _(page):
    # (The home page's trio and bento links have previews turned off: they would only repeat their card.)
    link = '[data-preview-anchor] a.stretched:not([data-preview="off"])'
    box_of = RECT.replace("document.querySelector(s)", "document.querySelector(s).closest('[data-preview-anchor]')")
    key = attr(page, link, "data-ref") or "ext:" + attr(page, link, "data-ext")
    point_at(page, link)
    wait_open(page)
    card = page.evaluate(CARD)
    outer = page.evaluate(box_of, [link, None])
    inner = rect(page, link)
    assert card["title"] == entry(page, key)["t"], card
    assert outer["top"] < inner["top"] - 4 and outer["bottom"] > inner["bottom"] + 4, "the link fills its card: nothing to tell apart"
    assert_beside(card, outer, CARD_GAP)
    assert overlap(card, outer) == 0, "the preview covers the card it belongs to"

    # anywhere on the card counts as on the link, and the preview opens near the pointer
    park(page)
    wait_shut(page)
    far = page.evaluate("""s => {
        const r = document.querySelector(s).closest('[data-preview-anchor]').getBoundingClientRect();
        return {x: r.right - 40, y: r.bottom - 12};
    }""", link)
    page.mouse.move(far["x"], far["y"], steps=3)
    wait_open(page)
    card = page.evaluate(CARD)
    assert abs(card["notch"] - far["x"]) <= NEAR, ("the preview did not aim at the pointer", card, far)
    assert_inside_window(page, card)


@suite.test("a link that wraps over two lines gets its card against the line the mouse is on",
            path="theplan/", storage=NO_HINTS)
def _(page):
    page.evaluate("""() => document.querySelector('main').insertAdjacentHTML('afterbegin',
        '<p style="width: 15rem; margin: 16rem auto 2rem; font-size: 1rem; line-height: 1.6">Some words first, then ' +
        '<a id="t-wrap" class="xref" href="../principles/#freedom" data-ref="principles#freedom">a long link that has to wrap over two lines</a>' +
        ' and a few more.</p>')""")
    scroll_to(page, 0)
    lines = page.evaluate("document.querySelector('#t-wrap').getClientRects().length")
    assert lines >= 2, "the test link did not wrap"

    point_at(page, "#t-wrap", part=1, scroll=False)
    wait_open(page)
    card = page.evaluate(CARD)
    second = rect(page, "#t-wrap", 1)
    assert_beside(card, second, CARD_GAP)
    assert abs(card["notch"] - (second["left"] + second["right"]) / 2) <= NEAR, (card, second)

    park(page)
    wait_shut(page)
    point_at(page, "#t-wrap", part=0, scroll=False)
    wait_open(page)
    card = page.evaluate(CARD)
    first = rect(page, "#t-wrap", 0)
    assert_beside(card, first, CARD_GAP)
    assert abs(card["notch"] - (first["left"] + first["right"]) / 2) <= NEAR, (card, first)


# ---------- preview cards: travelling with the page ----------

@suite.test("an open card travels with the page as it scrolls (page coordinates, no scroll listener)",
            path="theplan/", storage=NO_HINTS)
def _(page):
    link = "main a.xref[data-ref]"
    scroll_into_view(page, link)
    tab_to(page, link)
    wait_open(page)
    card = page.evaluate(CARD)
    target = rect(page, link, 0)
    assert card["position"] == "absolute", card
    page.evaluate("window.scrollBy({top: 140, left: 0, behavior: 'instant'})")
    page.wait_for_timeout(250)
    card_after = page.evaluate(CARD)
    target_after = rect(page, link, 0)
    assert abs((target["top"] - target_after["top"]) - 140) <= NEAR, "the page did not scroll"
    assert abs((card["top"] - card_after["top"]) - 140) <= NEAR, ("the card did not move with the page", card, card_after)
    assert abs(card["left"] - card_after["left"]) <= NEAR


@suite.test("a card the page carries up to the pinned header changes sides below it, and slides under the header, never over it",
            path="theplan/", storage=NO_HINTS)
def _(page):
    link = 'main a.xref[data-ref="whitepaper#why-not-new"]'
    header_bottom = lambda: page.evaluate("document.querySelector('[data-header]').getBoundingClientRect().bottom")  # noqa: E731
    # The link near the bottom of the window: no room below, so the card held open by keyboard focus goes above.
    page.evaluate("s => document.querySelector(s).scrollIntoView({block: 'end', behavior: 'instant'})", link)
    page.evaluate("window.scrollBy({top: 1200, left: 0, behavior: 'instant'})")
    page.wait_for_timeout(200)
    page.evaluate("s => document.querySelector(s).scrollIntoView({block: 'end', behavior: 'instant'})", link)
    page.evaluate("window.scrollBy({top: 30, left: 0, behavior: 'instant'})")
    wait_still(page, link)
    tab_to(page, link)
    wait_open(page)
    card = page.evaluate(CARD)
    assert card["placement"] == "top", card
    z = page.evaluate("""() => [getComputedStyle(document.querySelector('.pop.is-open')).zIndex,
                                getComputedStyle(document.querySelector('[data-header]')).zIndex].map(Number)""")
    assert z[0] < z[1], ("a card for a link in the page is drawn above the pinned header", z)

    # Scroll until the link is just under the header. Above it there is no longer room for the card,
    # which would now lie over the header: it must come back down, below the link.
    target = rect(page, link, 0)
    page.evaluate("y => window.scrollBy({top: y, left: 0, behavior: 'instant'})", target["top"] - (header_bottom() + 30))
    page.wait_for_function("""([s, hb]) => {
        const p = document.querySelector('.pop.is-open');
        if (!p) return false;
        const r = p.getBoundingClientRect(), b = document.querySelector(s).getClientRects()[0];
        return p.getAttribute('data-placement') === 'bottom' && Math.abs(r.top - (b.bottom + 10)) <= 1.5 && r.top >= hb;
    }""", arg=[link, header_bottom()], timeout=4000)

    # Further, the link goes under the header. The card goes with it, under the header too: wherever
    # it is, no part of the header's area shows the card on top.
    target = rect(page, link, 0)
    page.evaluate("y => window.scrollBy({top: y, left: 0, behavior: 'instant'})", target["bottom"] - header_bottom() + 6)
    page.wait_for_timeout(400)
    over = page.evaluate("""() => {
        const p = document.querySelector('.pop.is-open');
        if (!p) return 'closed';
        const r = p.getBoundingClientRect(), h = document.querySelector('[data-header]').getBoundingClientRect();
        const hits = [];
        for (let x = Math.max(r.left, 1) + 4; x < Math.min(r.right, innerWidth) - 4; x += 24) {
          for (let y = Math.max(r.top, h.top) + 2; y < Math.min(r.bottom, h.bottom) - 1; y += 6) {
            const e = document.elementFromPoint(x, y);
            if (e && p.contains(e)) hits.push([x, y]);
          }
        }
        return hits.length;
    }""")
    assert over == "closed" or over == 0, ("the card is drawn over the pinned header", over)


@suite.test("a popup for something in the pinned header stays beside it while the page scrolls underneath",
            storage=NO_HINTS)
def _(page):
    button = ".site-header [data-theme-toggle]"
    beside = """s => {
        const t = document.querySelector('.tip.is-open');
        if (!t) return false;
        const b = document.querySelector(s).getBoundingClientRect();
        const r = t.getBoundingClientRect();
        return Math.abs(r.top - (b.bottom + 8)) <= 1.5 && r.left < b.right && r.right > b.left && getComputedStyle(t).transform === 'none';
    }"""
    # At the very top the header has not stuck yet (the ribbon sits above it), so the tooltip scrolls with the page.
    tab_to(page, button)
    wait_open(page, "tip")
    page.wait_for_function(beside, arg=button)
    assert page.evaluate(BOX, "tip")["position"] == "absolute"

    # Scroll: the header sticks and stops moving with the page. The tooltip must follow the button, not the page.
    scroll_to(page, 600)
    page.wait_for_function(beside, arg=button)
    tip = page.evaluate(BOX, "tip")
    assert tip["position"] == "fixed", tip
    assert_inside_window(page, tip)
    scroll_to(page, 1500)
    page.wait_for_function(beside, arg=button)
    assert abs(page.evaluate(BOX, "tip")["top"] - tip["top"]) <= NEAR

    # Back to the top: the header lets go again, and the tooltip is still beside the button.
    scroll_to(page, 0)
    page.wait_for_function(beside, arg=button)
    assert page.evaluate(BOX, "tip")["position"] == "absolute"


@suite.test("an open card is put back inside the window when the window changes size", path="theplan/", storage=NO_HINTS)
def _(page):
    link = "main a.xref[data-ref]"
    scroll_into_view(page, link)
    tab_to(page, link)
    wait_open(page)
    page.set_viewport_size({"width": 520, "height": 700})
    page.wait_for_function("""s => {
        const p = document.querySelector('.pop.is-open');
        if (!p) return false;
        const r = p.getBoundingClientRect();
        const b = document.querySelector(s).getClientRects()[0];
        const w = document.documentElement.clientWidth;
        const beside = Math.abs(r.bottom - (b.top - 10)) <= 1.5 || Math.abs(r.top - (b.bottom + 10)) <= 1.5;
        return beside && r.left >= 12 && r.right <= w - 12;
    }""", arg=link)


@suite.test("an open card stays with its link when the window changes size while the link is scrolled out of view",
            path="theplan/", storage=NO_HINTS)
def _(page):
    link = "main a.xref[data-ref]"
    scroll_into_view(page, link)
    tab_to(page, link)
    wait_open(page)
    page.evaluate("window.scrollBy({top: 1400, left: 0, behavior: 'instant'})")
    page.wait_for_timeout(250)
    assert rect(page, link, 0)["bottom"] < -200, "the link did not leave the window"
    page.set_viewport_size({"width": 1100, "height": 700})
    page.wait_for_timeout(400)
    card = page.evaluate(CARD)
    assert card is not None, "the card closed"
    assert card["bottom"] < 0, ("the card was pulled into the window, away from its link", card)
    assert_beside(card, rect(page, link, 0), CARD_GAP)

    # Back in view, it is placed properly again: beside the link and inside the window. The link
    # comes back just under the header, where there is no room above it, so the card that was put
    # above it while it was out of sight has to change sides.
    harness_scroll_into_view(page, link, block="start")
    assert rect(page, link, 0)["top"] < 160, "the link did not come back near the top of the window"
    page.wait_for_function("""s => {
        const p = document.querySelector('.pop.is-open');
        if (!p) return false;
        const r = p.getBoundingClientRect();
        const b = document.querySelector(s).getClientRects()[0];
        const v = document.documentElement;
        const beside = Math.abs(r.bottom - (b.top - 10)) <= 1.5 || Math.abs(r.top - (b.bottom + 10)) <= 1.5;
        return beside && r.left >= 12 && r.right <= v.clientWidth - 12 && r.top >= 12 && r.bottom <= v.clientHeight - 12;
    }""", arg=link, timeout=6000)


@suite.test("an open card follows its link when the page above it grows", path="theplan/", storage=NO_HINTS)
def _(page):
    link = "main a.xref[data-ref]"
    scroll_into_view(page, link)
    tab_to(page, link)
    wait_open(page)
    assert_beside(page.evaluate(CARD), rect(page, link, 0), CARD_GAP)
    # Something above the link gets taller (late text, a font arriving). The link and the bottom of
    # the page move down together, which is the one move the script's observer cannot see by itself.
    page.evaluate("""() => document.querySelector('main').insertAdjacentHTML('afterbegin', '<div style="height: 300px"></div>')""")
    page.wait_for_function("""s => {
        const p = document.querySelector('.pop.is-open');
        if (!p) return false;
        const r = p.getBoundingClientRect();
        const b = document.querySelector(s).getClientRects()[0];
        return Math.abs(r.bottom - (b.top - 10)) <= 1.5 || Math.abs(r.top - (b.bottom + 10)) <= 1.5;
    }""", arg=link, timeout=6000)
    assert page.evaluate(FOCUS_IS, link)


# ---------- glossary words ----------

@suite.test("a glossary word: click toggles its card, a click elsewhere closes it, Escape closes it, aria-expanded follows",
            path="theplan/", storage=NO_HINTS)
def _(page):
    word = 'main button.term[data-term="mises-caucus"]'
    want = entry(page, "term:mises-caucus")
    expanded = lambda: attr(page, word, "aria-expanded")  # noqa: E731
    assert expanded() == "false"
    scroll_into_view(page, word)

    page.locator(word).click()
    wait_open(page)
    card = page.evaluate(CARD)
    assert card["kind"] == "Definition" and card["title"] == want["t"] and card["sum"] == want["s"], card
    assert card["role"] == "tooltip" and card["focusable"] == 0, card
    assert expanded() == "true" and attr(page, word, "aria-describedby") == card["id"]
    assert_inside_window(page, card)
    assert_beside(card, rect(page, word, 0), CARD_GAP)

    page.locator(word).click()
    assert not is_open(page), "a second click did not close the card"
    assert expanded() == "false" and attr(page, word, "aria-describedby") is None

    page.locator(word).click()
    assert is_open(page) and expanded() == "true"
    page.mouse.click(5, 400)
    assert not is_open(page), "a click elsewhere did not close the card"
    assert expanded() == "false"

    page.locator(word).click()
    assert is_open(page) and expanded() == "true"
    page.keyboard.press("Escape")
    assert not is_open(page), "Escape did not close the card"
    assert expanded() == "false" and page.evaluate(FOCUS_IS, word), "Escape moved focus off the word"


@suite.test("a glossary word from the keyboard: focus opens it, Enter and Space toggle it, leaving closes it",
            path="theplan/", storage=NO_HINTS)
def _(page):
    word = 'main button.term[data-term="mises-caucus"]'
    expanded = lambda: attr(page, word, "aria-expanded")  # noqa: E731
    scroll_into_view(page, word)
    tab_to(page, word)
    assert is_open(page) and expanded() == "true", "focus did not open the card"
    page.keyboard.press("Enter")
    assert not is_open(page) and expanded() == "false", "Enter did not close the open card"
    page.keyboard.press("Enter")
    assert is_open(page) and expanded() == "true", "Enter did not open the card"
    page.keyboard.press("Space")
    assert not is_open(page) and expanded() == "false", "Space did not close the card"
    page.keyboard.press("Space")
    assert is_open(page) and expanded() == "true", "Space did not open the card"
    assert page.evaluate(CARD)["title"] == entry(page, "term:mises-caucus")["t"]
    page.keyboard.press("Tab")
    assert not has_class(page, word, "is-open") and expanded() == "false", "the card stayed open after focus left the word"


@suite.test("a glossary card that opened on hover is kept by a click, until the next click or a click elsewhere",
            path="theplan/", storage=NO_HINTS)
def _(page):
    word = 'main button.term[data-term="mises-caucus"]'
    point_at(page, word)
    wait_open(page)
    assert attr(page, word, "aria-expanded") == "true"
    page.mouse.down()
    page.mouse.up()
    assert is_open(page), "the click snatched away a card the reader was looking at"
    park(page)
    page.wait_for_timeout(450)
    assert is_open(page), "a clicked glossary card must stay open after the mouse leaves"
    page.mouse.click(5, 400)
    assert not is_open(page) and attr(page, word, "aria-expanded") == "false"

    # without the click, moving away closes it
    point_at(page, word)
    wait_open(page)
    park(page)
    wait_shut(page)
    assert attr(page, word, "aria-expanded") == "false"


@suite.test("a tap opens a glossary card on a phone and a second tap closes it", path="theplan/", width=375, height=812,
            mobile=True, storage=NO_HINTS)
def _(page):
    word = 'main button.term[data-term="mises-caucus"]'
    tap(page, word)
    wait_open(page)
    card = page.evaluate(CARD)
    assert card["kind"] == "Definition" and attr(page, word, "aria-expanded") == "true", card
    assert_inside_window(page, card)
    page.wait_for_timeout(300)
    assert is_open(page), "the card closed by itself after the tap"
    tap(page, word)
    wait_shut(page)
    assert attr(page, word, "aria-expanded") == "false"


# ---------- tooltips ----------

@suite.test("a tooltip shows the element's data-tip text, follows it when it changes, and hides when the mouse leaves",
            storage=NO_HINTS)
def _(page):
    button = ".site-header [data-theme-toggle]"
    words = attr(page, button, "data-tip")
    assert words == "Switch To Dark Theme" == attr(page, button, "aria-label")
    point_at(page, button)
    page.wait_for_timeout(150)
    assert not is_open(page, "tip"), "a tooltip must wait for the mouse to rest"
    wait_open(page, "tip")
    tip = page.evaluate(BOX, "tip")
    assert tip["text"] == words and tip["role"] == "tooltip" and tip["count"] == 1, tip
    assert_inside_window(page, tip)
    assert_beside(tip, rect(page, button), TIP_GAP)
    assert attr(page, button, "aria-describedby") is None, "a tooltip that repeats the aria-label must not also be linked"

    page.evaluate("s => document.querySelector(s).setAttribute('data-tip', 'Changed While Open')", button)
    page.wait_for_function("() => document.querySelector('.tip.is-open').textContent === 'Changed While Open'")
    tip = page.evaluate(BOX, "tip")
    assert_beside(tip, rect(page, button), TIP_GAP)
    assert attr(page, button, "aria-describedby") == tip["id"], "the tooltip now says more than the label, so it is linked"

    park(page)
    wait_shut(page, "tip")
    assert attr(page, button, "aria-describedby") is None


@suite.test("a tooltip is linked with aria-describedby when it says something the label does not", storage=NO_HINTS)
def _(page):
    ring = ".site-header [data-trail-toggle]"
    assert attr(page, ring, "aria-label") is None and attr(page, ring, "aria-describedby") is None
    point_at(page, ring)
    wait_open(page, "tip")
    tip = page.evaluate(BOX, "tip")
    assert tip["text"] == attr(page, ring, "data-tip") == "Where You Are", tip
    assert attr(page, ring, "aria-describedby") == tip["id"]
    park(page)
    wait_shut(page, "tip")
    assert attr(page, ring, "aria-describedby") is None


@suite.test("a tooltip opens at once on keyboard focus and hides on Escape, on blur and on a click", storage=NO_HINTS)
def _(page):
    button = ".site-header [data-theme-toggle]"
    theme = "document.documentElement.getAttribute('data-theme')"
    tab_to(page, button)
    assert is_open(page, "tip"), "no tooltip the moment the keyboard landed on the button"
    page.keyboard.press("Escape")
    assert not is_open(page, "tip") and page.evaluate(FOCUS_IS, button)

    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Tab")
    assert is_open(page, "tip") and page.evaluate(BOX, "tip")["text"] == "Switch To Dark Theme"
    page.keyboard.press("Shift+Tab")
    assert page.evaluate("document.querySelector('.tip.is-open') ? document.querySelector('.tip.is-open').textContent : ''") != "Switch To Dark Theme", \
        "the tooltip stayed after focus left the button"

    page.keyboard.press("Tab")
    assert is_open(page, "tip")
    page.keyboard.press("Enter")
    assert page.evaluate(theme) == "dark", "the button itself must still work"
    assert not is_open(page, "tip"), "the tooltip stayed open after the button was used"

    park(page)
    point_at(page, button)
    wait_open(page, "tip")
    assert page.evaluate(BOX, "tip")["text"] == "Switch To Light Theme", "the tooltip showed stale text"
    page.mouse.down()
    assert not is_open(page, "tip"), "the tooltip stayed open while its button was pressed"
    page.mouse.up()
    page.wait_for_timeout(500)
    assert not is_open(page, "tip"), "the tooltip came back although the mouse had not left the button"


@suite.test("a tap never opens a tooltip", width=375, height=812, mobile=True, storage=NO_HINTS, engines=("chromium",))
def _(page):
    tag = "main .tag--demo[data-tip]"
    # Watch for a tooltip that opens and is put away again within the same tap: a flash counts too.
    page.evaluate("""() => {
        window.__tipSeen = false;
        new MutationObserver(() => { if (document.querySelector('.tip')) window.__tipSeen = true; })
          .observe(document.body, {subtree: true, childList: true, attributes: true, attributeFilter: ['class']});
    }""")
    tap(page, tag)
    page.wait_for_timeout(700)
    assert not is_open(page, "tip"), "a tap opened a tooltip"
    assert page.locator(".tip").count() == 0
    assert page.evaluate("window.__tipSeen") is False, "a tooltip flashed open during the tap"
    assert page.evaluate(FOCUS_IS, tag), "the test's tap did not land on the tag"


@suite.test("opening a card puts an open tooltip away", storage=NO_HINTS)
def _(page):
    point_at(page, ".site-header [data-theme-toggle]")
    wait_open(page, "tip")
    point_at(page, "a.site-header__donate")
    wait_open(page)
    assert not is_open(page, "tip"), "a tooltip and a card were open together"


# ---------- the phone sheet ----------

@suite.test("on a phone a tap on an inline link opens the sheet and does not leave the page; Close gives focus back",
            path="principles/", width=375, height=812, mobile=True, storage=NO_HINTS)
def _(page):
    link = "main a.xref[data-ref]"
    key = attr(page, link, "data-ref")
    want = entry(page, key)
    here = page.url
    sheet_open = "!!document.querySelector('dialog.sheet') && document.querySelector('dialog.sheet').open"

    tap(page, link)
    page.wait_for_function("() => " + sheet_open)
    page.wait_for_timeout(450)
    assert page.url == here, "the tap left the page"
    sheet = page.evaluate("""s => {
        const d = document.querySelector('dialog.sheet');
        const link = document.querySelector(s);
        const go = d.querySelector('.sheet__actions a');
        const close = d.querySelector('.sheet__actions button');
        const text = q => { const e = d.querySelector(q); return e ? e.textContent : ''; };
        return {
          kind: text('.pop__kind span'), where: text('.pop__where'), title: text('.pop__title'), sum: text('.pop__sum'),
          labelled: d.getAttribute('aria-labelledby') === d.querySelector('.pop__title').id,
          go: go.textContent, goClass: go.className, sameHref: go.href === link.href, goHref: go.getAttribute('href'),
          sameTarget: go.getAttribute('target') === link.getAttribute('target'), sameRel: go.getAttribute('rel') === link.getAttribute('rel'),
          close: close.textContent, closeClass: close.className, closeType: close.type,
          modal: d.matches(':modal'), inBody: d.parentNode === document.body
        };
    }""", link)
    assert sheet["title"] == want["t"] and sheet["sum"] == want["s"], sheet
    assert sheet["kind"] == "Section" and sheet["where"] == want["k"], sheet
    assert sheet["go"] == "Open" and "btn--accent" in sheet["goClass"].split() and "btn" in sheet["goClass"].split(), sheet
    assert sheet["sameHref"] and sheet["goHref"] and sheet["sameTarget"] and sheet["sameRel"], sheet
    assert sheet["close"] == "Close" and "btn--quiet" in sheet["closeClass"].split() and sheet["closeType"] == "button", sheet
    assert sheet["labelled"] and sheet["modal"] and sheet["inBody"], sheet
    assert not is_open(page), "the hover card and the sheet were open together"

    page.locator("dialog.sheet .sheet__actions button").click()
    page.wait_for_function("() => !(" + sheet_open + ")")
    assert page.evaluate(FOCUS_IS, link), "focus did not go back to the link"
    page.wait_for_timeout(300)
    assert not is_open(page), "a card opened when focus came back from the sheet"

    # one sheet, reused; Escape closes it too
    tap(page, link)
    page.wait_for_function("() => " + sheet_open)
    assert page.locator("dialog.sheet").count() == 1
    page.keyboard.press("Escape")
    page.wait_for_function("() => !(" + sheet_open + ")")
    assert page.evaluate(FOCUS_IS, link)
    assert page.url == here


@suite.test("the sheet's Open link copies an outside link's target and rel, and following it closes the sheet",
            width=375, height=812, mobile=True, storage=NO_HINTS)
def _(page):
    link = 'main a.xref[data-ext="official-join"]'
    tap(page, link)
    page.wait_for_function("() => !!document.querySelector('dialog.sheet[open]')")
    page.wait_for_timeout(450)
    got = page.evaluate("""s => {
        const d = document.querySelector('dialog.sheet');
        const go = d.querySelector('.sheet__actions a');
        const link = document.querySelector(s);
        return {href: go.href === link.href, target: go.getAttribute('target'), rel: go.getAttribute('rel'),
          note: go.getAttribute('aria-describedby'), kind: d.querySelector('.pop__kind span').textContent, meta: d.querySelector('.pop__meta').textContent};
    }""", link)
    assert got["href"] and got["target"] == "_blank" and got["rel"] == "noopener" and got["note"] == "note-new-tab", got
    assert got["kind"] == "Outside Link" and got["meta"] == entry(page, "ext:official-join")["m"], got

    # Following the link would open the real site in a new tab, so the test stops the click after the script has seen it.
    page.evaluate(CLICK_SPY)
    page.locator("dialog.sheet .sheet__actions a").click()
    page.wait_for_function("() => !document.querySelector('dialog.sheet[open]')")
    assert page.evaluate("window.__held") == [False], "the Open link must be a real link that the script leaves alone"
    assert page.evaluate(FOCUS_IS, link)


@suite.test("a ctrl-click on a phone goes straight through, and a plain click is held for the sheet",
            path="principles/", width=375, height=812, mobile=True, storage=NO_HINTS)
def _(page):
    link = "main a.xref[data-ref]"
    scroll_into_view(page, link)
    page.evaluate(CLICK_SPY)
    spot = rect(page, link, 0)
    x, y = spot["left"] + spot["width"] / 2, spot["top"] + spot["height"] / 2

    for key in ["Control", "Shift", "Meta"]:
        page.keyboard.down(key)
        page.mouse.click(x, y)
        page.keyboard.up(key)
        page.wait_for_timeout(120)
        assert page.evaluate("window.__held.pop()") is False, key + "-click was held back"
        assert page.locator("dialog.sheet[open]").count() == 0, key + "-click opened the sheet"

    page.mouse.click(x, y)
    page.wait_for_function("() => !!document.querySelector('dialog.sheet[open]')")
    assert page.evaluate("window.__held.pop()") is True, "a plain click on a phone must be held back for the sheet"


@suite.test('on a phone a link marked data-preview="hover" is followed at once, with no sheet',
            width=375, height=812, mobile=True, storage=NO_HINTS)
def _(page):
    link = 'main a[data-ref][data-preview="hover"]'
    page.evaluate(CLICK_SPY)
    tap(page, link)
    page.wait_for_timeout(300)
    assert page.evaluate("window.__held") == [False], "the tap was held back"
    assert page.locator("dialog.sheet[open]").count() == 0


# ---------- one-time hints ----------

@suite.test("a first visit shows exactly one hint; Got It closes it; a reload does not bring it back", path="theplan/")
def _(page):
    assert seen_hints(page) == []
    spot = 'main button.term[data-term="mises-caucus"]'
    engage(page)
    scroll_into_view(page, spot)
    wait_open(page, "hint")
    first = page.evaluate(BOX, "hint")
    assert first["count"] == 1 and first["role"] == "status", first
    assert first["text"] in HINT_TEXT.values(), first
    assert page.evaluate(HINTED)["count"] == 1
    assert len(seen_hints(page)) == 1, "a hint counts as seen the moment it shows"
    assert page.evaluate("document.activeElement === document.body"), "a hint must not take focus"

    page.wait_for_timeout(2200)
    assert page.locator(".hint.is-open").count() == 1 and len(seen_hints(page)) == 1, "a second hint arrived on the same page view"
    assert page.evaluate(BOX, "hint")["text"] == first["text"]

    page.locator(".hint__close").click()
    wait_shut(page, "hint")
    assert page.evaluate("document.querySelectorAll('.is-hinted').length") == 0
    page.wait_for_timeout(2200)
    assert not is_open(page, "hint") and len(seen_hints(page)) == 1, "another hint arrived on the same page view"

    # The same place after a reload: the hint that was seen stays away.
    page.reload(wait_until="load")
    engage(page)
    scroll_into_view(page, spot)
    page.wait_for_timeout(2400)
    again = page.evaluate(BOX, "hint")
    assert again is None or again["text"] != first["text"], "the same hint came back after a reload"

    # There is something else to point out further down, and that hint is a different one.
    if again is None:
        scroll_into_view(page, "main a.xref[data-ref]")
        wait_open(page, "hint")
    second = page.evaluate(BOX, "hint")
    assert second["text"] != first["text"] and second["text"] in HINT_TEXT.values(), second
    assert len(seen_hints(page)) == 2


@suite.test("the marked-link hint points at an inline link that has been in view, and does not cover it",
            path="principles/")
def _(page):
    reload_with_hints_seen(page, ["term", "trail"])
    link = "main a.xref[data-ref]"
    engage(page)
    # Bring the link into view, and note how long after that the hint turns up.
    page.evaluate("""s => {
        window.__hintAfter = null;
        new MutationObserver(() => {
          if (window.__hintAfter === null && document.querySelector('.hint.is-open')) window.__hintAfter = performance.now() - window.__arrived;
        }).observe(document.body, {subtree: true, childList: true, attributes: true, attributeFilter: ['class']});
        document.querySelector(s).scrollIntoView({block: 'center', behavior: 'instant'});
        window.__arrived = performance.now();
    }""", link)
    wait_open(page, "hint")
    waited = page.evaluate("window.__hintAfter")
    assert waited is not None and waited >= 1100, ("the hint did not wait for the link to be in view for a while", waited)
    hint = page.evaluate(BOX, "hint")
    target = page.evaluate(HINTED)
    assert hint["text"] == HINT_TEXT["hover"], hint
    assert_hint_icon(page, "cursor")
    assert page.evaluate("document.querySelector('.hint .hint__close').textContent") == "Got It"
    assert target["count"] == 1 and target["isXref"], target
    assert overlap(hint, target) == 0, ("the hint covers the link it points at", hint, target)
    assert_beside(hint, target, HINT_GAP)
    assert_inside_window(page, hint)
    assert seen_hints(page) == ["term", "trail", "xref"]

    # This link is the first of a short list, with the next marked link right under it. Below is
    # the hint's usual side, but there it would hide that next link, so it goes above instead.
    others = page.evaluate("""() => Array.from(document.querySelectorAll('main a.xref'))
        .filter(a => !a.classList.contains('is-hinted'))
        .flatMap(a => Array.from(a.getClientRects()))
        .map(r => ({left: r.left, top: r.top, right: r.right, bottom: r.bottom}))""")
    under = [o for o in others if -0.5 <= o["top"] - target["bottom"] < 40 and o["left"] < hint["right"] and o["right"] > hint["left"]]
    assert under, ("the test expected another marked link right under the hinted one", target, hint, others[:4])
    assert all(overlap(hint, other) == 0 for other in others), ("the hint hides another marked link", hint, others)

    # A link in the ordinary flow of the page gets its hint in page coordinates, so the hint travels
    # with the page. (When the whole site's scripts are present this link sits in a card that is
    # pinned under the header; that case has its own test further down.)
    pinned = page.evaluate("""() => {
        for (let n = document.querySelector('.is-hinted'); n && n !== document.body; n = n.parentElement) {
          const how = getComputedStyle(n).position;
          if (how === 'sticky' || how === 'fixed') return true;
        }
        return false;
    }""")
    if not pinned:
        assert hint["position"] == "absolute", hint
        page.evaluate("window.scrollBy({top: 60, left: 0, behavior: 'instant'})")
        page.wait_for_timeout(250)
        moved = page.evaluate(BOX, "hint")
        assert moved is not None and abs((hint["top"] - moved["top"]) - 60) <= NEAR, (hint, moved)

    # and it goes away by itself when its link leaves the window
    scroll_to(page, 0)
    wait_shut(page, "hint")
    assert page.evaluate("document.querySelectorAll('.is-hinted').length") == 0

    page.reload(wait_until="load")
    engage(page)
    scroll_into_view(page, link)
    page.wait_for_timeout(2400)
    assert not is_open(page, "hint"), "a hint that was already seen came back"


@suite.test("the glossary hint points at a dotted word", path="theplan/", storage={"alp:hints": '["xref","trail"]'})
def _(page):
    engage(page)
    scroll_into_view(page, "main button.term[data-term]")
    wait_open(page, "hint")
    hint = page.evaluate(BOX, "hint")
    target = page.evaluate(HINTED)
    assert hint["text"] == HINT_TEXT["term"], hint
    assert_hint_icon(page, "info")
    assert target["count"] == 1 and target["isTerm"], target
    assert overlap(hint, target) == 0 and seen_hints(page) == ["xref", "trail", "term"]
    page.keyboard.press("Escape")
    wait_shut(page, "hint")
    assert page.evaluate("document.querySelectorAll('.is-hinted').length") == 0


# Every heading and link in the window that a box overlaps (the hint's own target left out).
COVERS = """kind => {
    const p = document.querySelector('.' + kind + '.is-open');
    if (!p) return null;
    const r = p.getBoundingClientRect();
    const hit = [];
    document.querySelectorAll('h1, h2, h3, h4').forEach(e => {
      if (e.contains(document.querySelector('.is-hinted'))) return;
      for (const q of e.getClientRects()) {
        if (q.right > r.left && q.left < r.right && q.bottom > r.top && q.top < r.bottom) { hit.push(e.textContent.trim().slice(0, 40)); break; }
      }
    });
    return hit;
}"""


@suite.test("no glossary hint over the page as it opens; it waits until the reader has passed the page head",
            path="theplan/", height=1000, storage={"alp:hints": '["xref","trail"]'})
def _(page):
    # Dotted words are in view on the first screen. A hint there would sit on the page's opening lines.
    first = page.evaluate("""() => Array.from(document.querySelectorAll('main button.term[data-term]'))
        .some(b => { const r = b.getBoundingClientRect(); return r.top > 0 && r.bottom < innerHeight; })""")
    assert first, "no dotted word on the first screen: the test proves nothing here"
    page.wait_for_timeout(2600)
    assert not is_open(page, "hint"), "a hint popped up over the page before the reader had done anything"
    assert seen_hints(page) == ["xref", "trail"]

    # Past the page head, a dotted word further down gets the hint.
    word = page.evaluate("""() => {
        const all = Array.from(document.querySelectorAll('main button.term[data-term]'));
        const far = all.find(b => b.getBoundingClientRect().top + scrollY > innerHeight * 1.2);
        if (!far) return null;
        far.id = far.id || 't-far-word';
        return '#' + far.id;
    }""")
    assert word, "no dotted word below the first screen"
    scroll_to(page, 1200)
    page.wait_for_function("() => document.querySelector('[data-header]').classList.contains('is-deep')")
    scroll_into_view(page, word)
    wait_open(page, "hint")
    assert page.evaluate(BOX, "hint")["text"] == HINT_TEXT["term"]
    assert page.evaluate(COVERS, "hint") == [], "the hint lies on a heading"


@suite.test("a glossary hint goes above its word rather than over a heading just below it",
            path="theplan/", storage={"alp:hints": '["xref","trail"]'})
def _(page):
    page.evaluate("""() => document.querySelector('main').insertAdjacentHTML('afterbegin',
        '<div style="padding: 16rem 2rem 30rem"><p style="margin: 0">A sentence with a ' +
        '<button id="t-word" type="button" class="term" data-term="mises-caucus">dotted word</button> in it.</p>' +
        '<h2 id="t-head" style="margin: 0.25rem 0 0">A Heading Right Under The Word</h2></div>')""")
    scroll_to(page, 0)
    engage(page)
    wait_open(page, "hint")
    target = page.evaluate(HINTED)
    assert page.evaluate("document.querySelector('#t-word').classList.contains('is-hinted')"), target
    hint = page.evaluate(BOX, "hint")
    assert overlap(hint, rect(page, "#t-head")) == 0, ("the hint covers the heading under its word", hint)
    assert hint["placement"] == "top", hint
    assert_beside(hint, target, HINT_GAP)


@suite.test("the route hint points at the ring in the header once the reader is past the page head, and stays with it a while",
            storage={"alp:hints": '["xref","term"]'})
def _(page):
    ring = ".site-header [data-trail-toggle]"
    page.wait_for_timeout(1500)
    assert not is_open(page, "hint"), "the route hint showed before the reader had passed the page head"
    scroll_to(page, 1600)
    wait_open(page, "hint")
    hint = page.evaluate(BOX, "hint")
    target = page.evaluate(HINTED)
    assert hint["text"] == HINT_TEXT["trail"], hint
    assert_hint_icon(page, "path")
    assert target["isRing"], target
    assert overlap(hint, target) == 0, ("the hint covers the ring", hint, target)
    assert_beside(hint, target, HINT_GAP)
    assert_inside_window(page, hint)
    assert hint["position"] == "fixed", "the ring is pinned to the window, so its hint must be too"
    scroll_to(page, 1700)
    after = page.evaluate(BOX, "hint")
    assert after is not None and abs(after["top"] - hint["top"]) <= NEAR and abs(after["left"] - hint["left"]) <= NEAR, (hint, after)
    assert has_class(page, ring, "is-hinted")
    assert seen_hints(page) == ["xref", "term", "trail"]

    # The ring never leaves the window, so its hint goes once the reader moves on: a screen further down.
    scroll_to(page, 1700 + view(page)["h"])
    wait_shut(page, "hint", timeout=3000)
    assert not has_class(page, ring, "is-hinted")
    assert seen_hints(page) == ["xref", "term", "trail"]


@suite.test("the route hint goes by itself after a few seconds, even if the reader does not move",
            storage={"alp:hints": '["xref","term"]'})
def _(page):
    scroll_to(page, 1600)
    wait_open(page, "hint")
    page.wait_for_timeout(6000)
    assert is_open(page, "hint"), "the route hint went too soon to be read"
    wait_shut(page, "hint", timeout=4000)
    assert seen_hints(page) == ["xref", "term", "trail"]
    assert page.evaluate("document.querySelectorAll('.is-hinted').length") == 0


@suite.test("the route hint is skipped when the ring cannot be seen", storage={"alp:hints": '["xref","term"]'})
def _(page):
    page.add_style_tag(content="[data-header] [data-trail-toggle] { display: none !important; }")
    scroll_to(page, 1600)
    page.wait_for_timeout(1500)
    assert not is_open(page, "hint")
    assert seen_hints(page) == ["xref", "term"], "a hint that was never shown was counted as seen"


@suite.test("a hint for a link in a pinned card goes away when the next card slides over the link",
            path="principles/", storage={"alp:hints": '["term","trail"]'})
def _(page):
    # The motion module pins these cards under the header so that each next one slides up over the
    # last. It is not part of this build, so the test switches the same stylesheet rule on itself.
    pinned = page.evaluate("""() => {
        const stack = document.querySelector('.stack');
        stack.classList.add('is-stackable');
        const card = stack.querySelector('.stack__card');
        return {sticky: getComputedStyle(card).position === 'sticky', top: Math.round(card.getBoundingClientRect().top + window.scrollY),
          height: Math.round(card.offsetHeight), under: Math.round(parseFloat(getComputedStyle(card).top)),
          link: !!card.querySelector('a.xref[data-ref]')};
    }""")
    assert pinned["sticky"] and pinned["link"], pinned
    scroll_to(page, pinned["top"] - pinned["under"] + 4)
    wait_open(page, "hint")
    hint = page.evaluate(BOX, "hint")
    target = page.evaluate(HINTED)
    assert hint["text"] == HINT_TEXT["hover"] and target["isXref"], (hint, target)
    assert hint["position"] == "fixed", "the link is in a card pinned to the window, so its hint must be pinned too"
    assert overlap(hint, target) == 0

    # A little further the card is still pinned and the link still in plain view: the hint has not moved.
    page.evaluate("window.scrollBy({top: 40, left: 0, behavior: 'instant'})")
    page.wait_for_timeout(300)
    still = page.evaluate(BOX, "hint")
    assert still is not None and abs(still["top"] - hint["top"]) <= NEAR, "the hint left although its link was still in plain view"

    # The next card comes up over the link. The link has not left the window, yet it can no longer be seen.
    page.evaluate("y => window.scrollBy({top: y, left: 0, behavior: 'instant'})", pinned["height"] - 60)
    wait_shut(page, "hint")
    assert page.evaluate("document.querySelectorAll('.is-hinted').length") == 0
    covered = page.evaluate("""() => {
        const link = document.querySelector('.stack__card a.xref[data-ref]');
        const r = link.getClientRects()[0];
        const top = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
        return {inWindow: r.top > 0 && r.bottom < innerHeight, hidden: !!top && top !== link && !link.contains(top)};
    }""")
    assert covered["inWindow"] and covered["hidden"], ("the test did not cover the link the way it meant to", covered)


@suite.test("on a phone the marked-link hint says Tap", path="principles/", width=375, height=812, mobile=True,
            storage={"alp:hints": '["term","trail"]'})
def _(page):
    engage(page)
    scroll_into_view(page, "main a.xref[data-ref]")
    wait_open(page, "hint")
    hint = page.evaluate(BOX, "hint")
    target = page.evaluate(HINTED)
    assert hint["text"] == HINT_TEXT["tap"], hint
    assert_hint_icon(page, "tap")
    assert overlap(hint, target) == 0, (hint, target)
    assert_inside_window(page, hint)


@suite.test("unreadable saved hints are tolerated and replaced", storage={"alp:hints": "nonsense"})
def _(page):
    scroll_to(page, 1600)
    wait_open(page, "hint")
    assert seen_hints(page) == ["trail"], "the saved list was not put right"
    assert page.evaluate(BOX, "hint")["text"] == HINT_TEXT["trail"]


@suite.test("no hint while a dialog is open; it comes once the dialog has closed", path="principles/",
            storage={"alp:hints": '["term","trail"]'})
def _(page):
    engage(page)
    page.evaluate("ALP.openDialog(document.querySelector('[data-menu]'))")
    scroll_into_view(page, "main a.xref[data-ref]")
    page.wait_for_timeout(2400)
    assert not is_open(page, "hint"), "a hint showed behind an open dialog"
    assert seen_hints(page) == ["term", "trail"]
    page.evaluate("ALP.closeDialog(document.querySelector('[data-menu]'))")
    wait_open(page, "hint")
    assert page.evaluate(BOX, "hint")["text"] == HINT_TEXT["hover"]

    # and a dialog that opens while the hint is up puts the hint away
    page.evaluate("ALP.openDialog(document.querySelector('[data-menu]'))")
    wait_shut(page, "hint")
    assert page.evaluate("document.querySelectorAll('.is-hinted').length") == 0


@suite.test("no hint while a card is open; it comes once the card has closed", storage={"alp:hints": '["xref","term"]'})
def _(page):
    tab_to(page, "a.site-header__donate")
    wait_open(page)
    scroll_to(page, 1600)
    page.wait_for_timeout(1500)
    assert is_open(page), "the card closed by itself"
    assert not is_open(page, "hint"), "a hint showed while a card was open"
    assert seen_hints(page) == ["xref", "term"]
    page.keyboard.press("Escape")
    wait_shut(page)
    wait_open(page, "hint")
    assert page.evaluate(BOX, "hint")["text"] == HINT_TEXT["trail"]

    # and a card that opens while the hint is up puts the hint away
    point_at(page, "a.site-header__donate", scroll=False)
    wait_open(page)
    assert not is_open(page, "hint"), "a hint and a card were open together"
    assert page.evaluate("document.querySelectorAll('.is-hinted').length") == 0


# ---------- house rules ----------

@suite.test("the script never listens for scrolling and never starts a repeating timer", path="theplan/",
            storage={"alp:hints": '["xref","trail"]'})
def _(page):
    # Note every listener and repeating timer the site's bundle asks for, with the bundle lines on the
    # call stack at that moment. The lines say which script asked: the test tool adds listeners of its
    # own to the page (mousemove among them), and a full build holds other scripts beside this one.
    page.context.add_init_script("""
        window.__asked = [];
        try { Error.stackTraceLimit = 50; } catch (e) {}
        const bundleLines = () => {
          const lines = [];
          const find = /\\/assets\\/site\\.js[^\\s:)]*:(\\d+):\\d+/g;
          const stack = String(new Error().stack);
          let hit;
          while ((hit = find.exec(stack))) lines.push(Number(hit[1]));
          return lines;
        };
        const add = EventTarget.prototype.addEventListener;
        EventTarget.prototype.addEventListener = function (type) {
          const lines = bundleLines();
          if (lines.length) window.__asked.push([String(type), lines]);
          return add.apply(this, arguments);
        };
        const every = window.setInterval;
        window.setInterval = function () {
          const lines = bundleLines();
          if (lines.length) window.__asked.push(['a repeating timer', lines]);
          return every.apply(this, arguments);
        };
    """)
    page.reload(wait_until="load")
    page.wait_for_timeout(300)

    # Where the popups script sits in the bundle. The build wraps each source file, and the last
    # line of each wrapper names the file, so the script runs from one such line to the next.
    bundle = page.evaluate("""async () => {
        const tag = document.querySelector('script[src*="assets/site.js"]');
        return await (await fetch(tag.src)).text();
    }""").split("\n")
    ends = [n + 1 for n, line in enumerate(bundle) if "[alp] " in line and " failed" in line]
    last = [n + 1 for n, line in enumerate(bundle) if "[alp] 70-popups.js failed" in line]
    assert len(last) == 1, "the popups script is not in this build"
    last = last[0]
    first = max([n for n in ends if n < last] or [0])
    assert last - first > 500, ("the popups script was not found whole in the bundle", first, last)

    # Use everything the script does, so that anything it sets up late is caught too. The hint goes
    # first: it is the one thing here that turns up by itself, a little after its word comes into view.
    word = 'main button.term[data-term="mises-caucus"]'
    engage(page)
    scroll_into_view(page, word)
    wait_open(page, "hint")
    page.locator(".hint__close").click()
    wait_shut(page, "hint")
    link = 'main a.xref[data-ref="whitepaper#why-not-new"]'
    point_at(page, link)
    wait_open(page)
    scroll_to(page, 900)
    point_at(page, ".site-header [data-theme-toggle]", scroll=False)
    wait_open(page, "tip")
    park(page)
    wait_shut(page, "tip")
    scroll_into_view(page, word)
    page.locator(word).click()
    wait_open(page)
    page.keyboard.press("Escape")
    wait_shut(page)
    scroll_to(page, 2400)
    scroll_to(page, 0)
    # Whatever was asked for with a popups line anywhere on the call stack is this script's doing,
    # even when the asking itself happens inside a helper of the core script.
    asked = page.evaluate("window.__asked")
    heard = [what for what, lines in asked if any(first < n <= last for n in lines)]
    for expected in ["click", "pointerover", "pointerout", "pointerdown", "pointermove", "focusin", "focusout", "keydown"]:
        assert expected in heard, "the test did not see the script's own " + expected + " listener"
    # (pointermove is allowed: one listener that only notes where the mouse is, so that a link sliding
    # under a resting mouse is not taken for a hover.)
    for banned in ["scroll", "scrollend", "wheel", "touchmove", "mousemove"]:
        assert banned not in heard, "the script listens for " + banned
    assert "a repeating timer" not in heard, "the script started a repeating timer"
    # One set of listeners for the whole page, not one per link: about a hundred things on this page show a popup.
    triggers = page.evaluate("document.querySelectorAll('a[data-ref], a[data-ext], button.term, [data-tip]').length")
    assert triggers > 20 and heard.count("pointerover") == 1 and heard.count("pointermove") == 1 and heard.count("click") <= 6, (triggers, heard)


@suite.test("without JavaScript a glossary word reads as plain text and every previewed link is still a real link",
            path="theplan/", js=False)
def _(page):
    assert page.locator("html.no-js").count() == 1
    look = page.evaluate("""() => {
        const word = document.querySelector('main button.term[data-term]');
        const para = word.closest('p, li, h1, h2, h3, blockquote') || word.parentElement;
        const w = getComputedStyle(word), p = getComputedStyle(para);
        const links = Array.from(document.querySelectorAll('a[data-ref], a[data-ext]'));
        return {line: w.textDecorationLine, cursor: w.cursor, sameColour: w.color === p.color, sameSize: w.fontSize === p.fontSize,
          links: links.length, dead: links.filter(a => !a.getAttribute('href')).length,
          boxes: document.querySelectorAll('.pop, .tip, .hint, dialog.sheet').length};
    }""")
    # No script, no card: the dotted underline and the help cursor would promise one that never comes.
    assert look["line"] == "none" and look["cursor"] != "help", look
    assert look["sameColour"] and look["sameSize"], look
    assert look["links"] > 20 and look["dead"] == 0, look
    assert look["boxes"] == 0, look


@suite.test("in the dark theme the card and the tooltip are dark-on-light the right way round and easy to read",
            path="theplan/", scheme="dark", storage={**NO_HINTS, "alp:theme": "dark"})
def _(page):
    assert page.evaluate("document.documentElement.getAttribute('data-theme')") == "dark"
    point_at(page, 'main a.xref[data-ref="whitepaper#why-not-new"]')
    wait_open(page)
    colours = page.evaluate("""() => {
        const p = document.querySelector('.pop.is-open');
        const c = s => getComputedStyle(p.querySelector(s)).color;
        return {back: getComputedStyle(p).backgroundColor, ink: getComputedStyle(p).color, title: c('.pop__title'),
          sum: c('.pop__sum'), kind: c('.pop__kind'), where: c('.pop__where'), page: getComputedStyle(document.body).backgroundColor};
    }""")
    assert luminance(colours["back"]) < 0.1, ("the card is not dark in the dark theme", colours)
    assert contrast(colours["title"], colours["back"]) >= 7, colours
    assert contrast(colours["sum"], colours["back"]) >= 4.5, colours
    assert contrast(colours["kind"], colours["back"]) >= 4.5, colours
    assert contrast(colours["where"], colours["back"]) >= 4.5, colours
    assert colours["back"] != colours["page"], "the card has the same colour as the page behind it"

    scroll_to(page, 0)
    point_at(page, ".site-header [data-trail-toggle]", scroll=False)
    wait_open(page, "tip")
    tip = page.evaluate("(() => { const t = getComputedStyle(document.querySelector('.tip.is-open')); return {back: t.backgroundColor, ink: t.color}; })()")
    assert contrast(tip["ink"], tip["back"]) >= 7, tip


@suite.test("in the light theme the card is easy to read too", path="theplan/", storage=NO_HINTS)
def _(page):
    point_at(page, 'main a.xref[data-ref="whitepaper#why-not-new"]')
    wait_open(page)
    colours = page.evaluate("""() => {
        const p = document.querySelector('.pop.is-open');
        const c = s => getComputedStyle(p.querySelector(s)).color;
        return {back: getComputedStyle(p).backgroundColor, title: c('.pop__title'), sum: c('.pop__sum'), kind: c('.pop__kind'), where: c('.pop__where')};
    }""")
    assert luminance(colours["back"]) > 0.8, colours
    for part in ["title", "sum", "kind", "where"]:
        assert contrast(colours[part], colours["back"]) >= 4.5, (part, colours)


@suite.test("with motion off, a card, a tooltip and a hint appear and go without easing", reduced_motion=True,
            storage={"alp:hints": '["xref","term"]'})
def _(page):
    assert has_class(page, "html", "motion-off")
    instant = """kind => {
        const p = document.querySelector('.' + kind + '.is-open');
        if (!p) return null;
        const cs = getComputedStyle(p);
        return {opacity: cs.opacity, transform: cs.transform, visibility: cs.visibility,
          eases: cs.transitionDuration.split(',').some(d => parseFloat(d) > 0.001)};
    }"""
    # (A duration is given in seconds. Anything up to a thousandth of a second counts as no easing:
    # the motion stylesheet, when it is present, cuts every transition to a millionth of one.)
    done = {"opacity": "1", "transform": "none", "visibility": "visible", "eases": False}

    # The hint still appears with motion off, already in its final state.
    scroll_to(page, 1600)
    page.wait_for_function("() => !!document.querySelector('.hint.is-open')")
    assert page.evaluate(instant, "hint") == done, "the hint eased in although motion is off"
    assert page.evaluate(BOX, "hint")["text"] == HINT_TEXT["trail"]
    page.locator(".hint__close").click()
    assert page.locator(".hint").count() == 0, "a dismissed hint must be gone at once when motion is off"

    link = 'main a.xref[data-ref="whitepaper#opportunity"]'
    scroll_into_view(page, link)
    tab_to(page, link)
    assert page.evaluate(instant, "pop") == done, "the card eased in although motion is off"
    page.keyboard.press("Escape")
    assert page.locator(".pop").count() == 0, "a closed card must be gone at once when motion is off"

    tab_to(page, ".site-header [data-theme-toggle]")
    assert page.evaluate(instant, "tip") == done, "the tooltip eased in although motion is off"
    page.keyboard.press("Escape")
    assert page.locator(".tip").count() == 0, "a closed tooltip must be gone at once when motion is off"


@suite.test("every page loads and shows a card with the popups script, without errors", path="principles/", storage=NO_HINTS)
def _(page):
    for path in ["theplan/", "whitepaper/", "massie/", "", "principles/"]:
        page.goto(page.alp_base + path, wait_until="load")
        page.wait_for_timeout(250)
        link = "main a.xref[data-ref]"
        key = attr(page, link, "data-ref")
        point_at(page, link)
        wait_open(page)
        assert page.evaluate(CARD)["title"] == entry(page, key)["t"], path
        park(page)
        wait_shut(page)
        words = page.evaluate("Array.from(document.querySelectorAll('button.term[data-term]')).map(b => b.getAttribute('aria-expanded'))")
        assert all(state == "false" for state in words), (path, words)


if __name__ == "__main__":
    suite.main()
