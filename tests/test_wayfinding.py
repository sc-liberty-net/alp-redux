"""Browser tests for wayfinding: reading progress, the section tracker, the rail and pill, the route, and the Where You Are panel."""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # python -I leaves this folder off the path
from harness import Suite, scroll_to  # noqa: E402

from playwright.sync_api import TimeoutError as PlaywrightTimeout  # noqa: E402

suite = Suite("wayfinding")

PAGES = ["", "principles/", "theplan/", "whitepaper/", "massie/", "404.html"]
ROUTE_PAGES = PAGES[:5]   # the Not Found page is not a stop on the route
BOTTOM = 10 ** 7          # further down than any page goes; the browser stops at the end


# ---------- what the tests look at ----------

# Everything the page shows about where you are, so a failed check can say what it saw.
STATE = """() => {
  const all = s => Array.from(document.querySelectorAll(s));
  const root = getComputedStyle(document.documentElement);
  const dialog = document.querySelector('dialog[data-trail]');
  const focus = document.activeElement;
  return {
    y: Math.round(window.scrollY),
    progress: root.getPropertyValue('--progress').trim(),
    routePct: root.getPropertyValue('--route-pct').trim(),
    marked: all('[data-rail]').map(r => Array.from(r.querySelectorAll('a.is-active')).map(a => a.getAttribute('href')).join(' ')),
    current: all('[data-rail]').map(r => Array.from(r.querySelectorAll('[aria-current="location"]')).map(a => a.getAttribute('href')).join(' ')),
    names: all('[data-crumb-current], [data-pill-section]').map(e => e.textContent),
    railOn: all('.rail').map(e => e.classList.contains('is-on')),
    pillHidden: all('[data-pill]').map(e => e.hidden),
    counts: all('[data-route-visited]').map(e => e.textContent).join(' '),
    stops: all('[data-route-stop]').map(e => e.getAttribute('data-route-stop') + (e.classList.contains('is-visited') ? '*' : '')
      + '=' + Array.from(e.querySelectorAll('[data-route-state]')).map(s => s.textContent).join('|')).join(', '),
    saved: localStorage.getItem('alp:route'),
    panelOpen: dialog ? dialog.open : null,
    expanded: all('[data-trail-toggle]').map(e => e.getAttribute('aria-expanded')).join(' '),
    focus: focus ? focus.tagName + '.' + focus.className : null
  };
}"""

PROGRESS = "getComputedStyle(document.documentElement).getPropertyValue('--progress').trim()"

# True when --progress matches the share of the page above the window, worked out from the page
# itself. Progress moves a hundredth at a time, so "matches" means within just over a hundredth.
FOLLOWS_SCROLL = """() => {
  const span = document.body.getBoundingClientRect().height - window.innerHeight;
  const share = Math.min(1, Math.max(0, window.scrollY / span));
  return Math.abs(parseFloat(%s) - share) <= 0.011;
}""" % PROGRESS

# True when the page is exactly as tall as its content: nothing (the measuring ruler, say) props it open.
NO_TALLER_THAN_CONTENT = "() => Math.abs(document.documentElement.scrollHeight - document.body.getBoundingClientRect().height) <= 1"

SECTION_IDS = "Array.from(document.querySelectorAll('[data-section][id]')).map(s => s.id)"

# Where to scroll so a section's top sits `above` pixels above the reading line (negative: below it).
AT_LINE = """([id, above]) => {
  const top = document.getElementById(id).getBoundingClientRect().top + window.scrollY;
  return top - window.innerHeight * 0.3 + above;
}"""

# True when every list marks exactly this section (none, for null) and every name holder shows its title.
SHOWS_SECTION = """id => {
  const all = s => Array.from(document.querySelectorAll(s));
  const hrefs = links => Array.from(links).map(a => a.getAttribute('href')).join(' ');
  const want = id ? '#' + id : '';
  const title = id ? document.getElementById(id).getAttribute('data-title') : '';
  const rails = all('[data-rail]');
  const names = all('[data-crumb-current], [data-pill-section]');
  return rails.length > 0 && names.length > 0
    && rails.every(rail => hrefs(rail.querySelectorAll('a.is-active')) === want
      && hrefs(rail.querySelectorAll('[aria-current="location"]')) === want
      && rail.querySelectorAll('[aria-current]').length === (id ? 1 : 0))
    && names.every(el => el.textContent === title && (title !== '' || el.childNodes.length === 0));
}"""

# Which section ought to be current, worked out from where the sections sit on screen: the last one
# whose top is at or above the line 30% down, or the last of all at the very end of the page.
# "unclear" when a top is within a few pixels of the line or the page is within a few pixels of its end.
EXPECTED_SECTION = """() => {
  const sections = Array.from(document.querySelectorAll('[data-section][id]')).filter(s => s.getClientRects().length > 0);
  const line = window.innerHeight * 0.3;
  const tops = sections.map(s => s.getBoundingClientRect().top);
  const toEnd = document.body.getBoundingClientRect().height - window.innerHeight - window.scrollY;
  if (toEnd < 0.5) { return sections[sections.length - 1].id; }
  if (toEnd < 4 || tops.some(top => Math.abs(top - line) < 4)) { return 'unclear'; }
  let current = '';
  sections.forEach((s, i) => { if (tops[i] <= line) { current = s.id; } });
  return current;
}"""

# Notes any moment a list marks two links at once, or its mark and its aria-current disagree.
WATCH_LISTS = """() => {
  window.__faults = [];
  const rails = Array.from(document.querySelectorAll('[data-rail]'));
  const check = () => rails.forEach((rail, i) => {
    const marked = rail.querySelectorAll('a.is-active');
    const current = rail.querySelectorAll('[aria-current="location"]');
    if (marked.length > 1 || current.length > 1 || marked.length !== current.length || marked[0] !== current[0]) {
      window.__faults.push('list ' + i + ': ' + marked.length + ' marked, ' + current.length + ' current');
    }
  });
  new MutationObserver(check).observe(document.body, {subtree: true, attributes: true, attributeFilter: ['class', 'aria-current']});
  check();
}"""

HEAD_BOTTOM = "(() => { const head = document.querySelector('.hero, .page-head, .lost'); return head.getBoundingClientRect().bottom + window.scrollY; })()"
FOOTER_TOP = "(document.querySelector('.site-footer').getBoundingClientRect().top + window.scrollY)"
RAIL_ON = "on => { const rails = Array.from(document.querySelectorAll('.rail')); return rails.length > 0 && rails.every(r => r.classList.contains('is-on') === on); }"
FORM_ON_SCREEN = "Array.from(document.querySelectorAll('.join__form')).some(f => { const r = f.getBoundingClientRect(); return r.bottom > 0 && r.top < innerHeight; })"
PILL_HIDDEN = "hidden => { const pills = Array.from(document.querySelectorAll('[data-pill]')); return pills.length > 0 && pills.every(p => p.hidden === hidden); }"

# True when the pill draws no "/" before its section name: the name's holder is not shown, or has no slash.
NO_PILL_SLASH = """() => {
  const part = document.querySelector('.pill__section');
  const slash = getComputedStyle(part, '::before').content;
  return getComputedStyle(part).display === 'none' || slash === 'none' || slash === 'normal';
}"""

# True when every count, the ring's share, and every stop's mark and word show exactly these visited pages.
SHOWS_ROUTE = """([visited, here]) => {
  const all = s => Array.from(document.querySelectorAll(s));
  const total = window.ALP.data.route.length;
  const counts = all('[data-route-visited]');
  const stops = all('[data-route-stop]');
  const share = getComputedStyle(document.documentElement).getPropertyValue('--route-pct').trim();
  return counts.length > 0 && stops.length > 0
    && counts.every(el => el.textContent === String(visited.length))
    && /^[0-9]+([.][0-9]+)?$/.test(share) && Math.abs(parseFloat(share) - visited.length * 100 / total) < 0.01
    && stops.every(stop => {
      const id = stop.getAttribute('data-route-stop');
      const wasHere = visited.indexOf(id) !== -1;
      const word = id === here ? 'You Are Here' : (wasHere ? 'Visited' : 'Not Yet');
      const words = Array.from(stop.querySelectorAll('[data-route-state]'));
      return stop.classList.contains('is-visited') === wasHere && words.length === 1 && words[0].textContent === word;
    });
}"""

PANEL_IS = """open => {
  const dialog = document.querySelector('dialog[data-trail]');
  const toggles = Array.from(document.querySelectorAll('[data-trail-toggle]'));
  return !!dialog && dialog.open === open && toggles.length > 0
    && toggles.every(button => button.getAttribute('aria-expanded') === String(open));
}"""

# What the panel's announcement for screen readers says (null when there is no such element).
ANNOUNCED = """(() => {
  const status = document.querySelector('dialog[data-trail] [role="status"], dialog[data-trail] [aria-live="polite"]');
  return status ? status.textContent : null;
})()"""

# True when an element's changes of state happen at once: no transition, or one too short to see.
IS_INSTANT = """selector => {
  const style = getComputedStyle(document.querySelector(selector));
  const longest = Math.max.apply(null, style.transitionDuration.split(',').map(parseFloat));
  return style.transitionProperty === 'none' || longest < 0.01;
}"""

# Runs before the page's own scripts and notes every listener and timer they ask for and every
# use of the browser's storage, each with where it was asked from.
RECORD_CALLS = """(() => {
  const calls = window.__calls = [];
  const note = what => calls.push([what, String(new Error().stack)]);
  const listen = EventTarget.prototype.addEventListener;
  EventTarget.prototype.addEventListener = function (type) {
    note('listen:' + String(type));
    return listen.apply(this, arguments);
  };
  ['setInterval', 'setTimeout', 'requestAnimationFrame'].forEach(name => {
    const real = window[name];
    window[name] = function () { note(name); return real.apply(this, arguments); };
  });
  ['getItem', 'setItem', 'removeItem'].forEach(name => {
    const real = Storage.prototype[name];
    Storage.prototype[name] = function (key) { note('storage:' + String(key)); return real.apply(this, arguments); };
  });
})()"""

# Takes every wayfinding part out of the page, adds something tall to scroll, then runs the given
# script text (this module's own code, cut from the built script) on what is left.
STRIP_AND_RERUN = """code => {
  const parts = '[data-header], .site-footer, [data-rail], .rail, [data-pill], dialog[data-trail], [data-trail-toggle], '
    + '[data-route], [data-route-stop], [data-route-visited], [data-route-reset], [data-crumb-current], '
    + '[data-pill-section], [data-section], [data-progress], .hero, .page-head, .lost';
  document.querySelectorAll(parts + ', .progress-ruler').forEach(el => el.remove());
  const filler = document.createElement('div');
  filler.style.height = '3000px';
  document.body.appendChild(filler);
  const again = document.createElement('script');
  again.textContent = code;
  document.head.appendChild(again);
  return {partsLeft: document.querySelectorAll(parts).length, rulers: document.querySelectorAll('.progress-ruler').length};
}"""


# ---------- helpers ----------

def seen(page):
    """What the page shows right now, as text for a failure message."""
    return json.dumps(page.evaluate(STATE))


def holds(page, condition, arg=None, timeout=5000):
    """Wait for a page-side check to come true. Gives back what it returned, or False if it never did.
    Observers answer a frame or two after a scroll, so the tests wait for the result, not for a set time."""
    try:
        return page.wait_for_function(condition, arg=arg, timeout=timeout, polling=50).json_value()
    except PlaywrightTimeout:
        return False


def progress_is(page, text):
    """Wait for --progress to read exactly this ("0", "1")."""
    return holds(page, "text => %s === text" % PROGRESS, text)


def progress_near(page, share, slack=0.03):
    return holds(page, "([share, slack]) => Math.abs(parseFloat(%s) - share) <= slack" % PROGRESS, [share, slack])


def scroll_span(page):
    """How far the page can scroll."""
    return page.evaluate("document.documentElement.scrollHeight - window.innerHeight")


def shows_section(page, section_id):
    """Wait until every list marks this section (None: no section) and the names follow."""
    return holds(page, SHOWS_SECTION, section_id)


def route_shows(page, visited, here):
    """Wait until counts, ring share, stops and state words all show these visited page ids."""
    return holds(page, SHOWS_ROUTE, [visited, here])


def saved_route(page):
    text = page.evaluate("localStorage.getItem('alp:route')")
    return None if text is None else json.loads(text)


def panel_is(page, is_open):
    """Wait for the panel to be open or closed, with every button that opens it saying the same."""
    return holds(page, PANEL_IS, is_open)


def focus_is(page, selector):
    return holds(page, "selector => document.activeElement === document.querySelector(selector)", selector)


def click_at(page, selector):
    """A real pointer click in the middle of an element. Playwright's own click first scrolls the
    element "into view", which moves the page for anything in the sticky header, so it is not used
    for the buttons that open the panel."""
    box = page.locator(selector).bounding_box()
    assert box, "%s is not on screen" % selector
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)


def ring_name(page):
    """The header ring as a screen reader is told about it."""
    return page.locator(".trail-btn").aria_snapshot()


# Another module may animate one page into the next (a "view transition"). That is not what these
# tests are about, but it gets in their way twice over, so they step around it:
# while the animation runs the browser lets no click through, and a browser that drops the
# animation part way (as it does when a page is left by the Back button) reports a script error
# of its own. Where the site has no such animation, none of this changes anything.
PAGE_ANIMATION_OVER = """() => !document.activeViewTransition
  && !document.getAnimations().some(a => a.effect && String(a.effect.pseudoElement || '').indexOf('::view-transition') === 0)"""


def go(page, path):
    """Open another page of the site in this tab and wait until it can be used."""
    page.goto(page.alp_base + path, wait_until="load")
    holds(page, PAGE_ANIMATION_OVER)


def without_page_animation(page):
    """Switch the page-to-page animation off for this page, before leaving it by the Back button.
    The browser takes the new rule in when it next draws the page. Leaving sooner than that, it
    sometimes started the animation after all and then dropped it, with a script error of its own
    ("Transition was skipped": 3 runs in 12), so this waits until the page has been drawn again."""
    page.add_style_tag(content="@view-transition { navigation: none; }")
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")


def back_to(page, page_id, timeout=10000):
    """Press the browser's Back button and wait for the named page to be in front again. Firefox
    brings the page back exactly as it was left, without loading it, and Playwright's own go_back
    waits for a load that never comes; so this asks the page itself which page it is."""
    page.evaluate("setTimeout(() => history.back(), 0)")
    waited = 0
    while waited < timeout:
        page.wait_for_timeout(100)
        waited += 100
        try:
            if page.evaluate("document.readyState + ' ' + document.documentElement.getAttribute('data-page')") == "complete " + page_id:
                return True
        except Exception:   # the page is changing under the question; ask again
            pass
    return False


def bundle_lines(stack):
    """The line numbers inside the site script that appear in a call stack."""
    return [int(n) for n in re.findall(r"site\.js[^\s:)]*:(\d+):\d+", stack)]


def module_in_bundle(page):
    """Where 60-wayfinding.js sits inside the built script: its first line, its last line, and its
    text. The build writes each file's name in a comment above it and in the error message two
    lines above the end of its wrapper."""
    text = page.evaluate("fetch(document.querySelector('script[src*=\"site.js\"]').src).then(r => r.text())")
    lines = text.split("\n")
    first = [n for n, line in enumerate(lines, 1) if line.strip() == "/* 60-wayfinding.js */"]
    named = [n for n, line in enumerate(lines, 1) if "'[alp] 60-wayfinding.js failed'" in line]
    assert len(first) == 1 and len(named) == 1, "cannot find 60-wayfinding.js in the built script"
    last = named[0] + 2
    code = "\n".join(lines[first[0] - 1:last])
    assert code.rstrip().endswith("})();"), "the built script is not laid out as this test expects"
    return first[0], last, code


# ---------- reading progress ----------

@suite.test("reading progress is exactly 0 at the top, exactly 1 at the bottom, and right in between", path="whitepaper/")
def _(page):
    assert progress_is(page, "0"), seen(page)
    span = scroll_span(page)
    for share in (0.5, 0.25, 0.75):
        scroll_to(page, span * share, settle=60)
        assert progress_near(page, share), (share, seen(page))
    scroll_to(page, span - 40, settle=60)      # nearly there is not there
    assert progress_near(page, 0.99, 0.011) and page.evaluate(PROGRESS) != "1", seen(page)
    scroll_to(page, BOTTOM, settle=60)
    assert progress_is(page, "1"), seen(page)
    bar = "() => new DOMMatrixReadOnly(getComputedStyle(document.querySelector('[data-progress]')).transform).a"
    assert holds(page, "() => (%s)() === 1" % bar), "the bar under the header is not full at the bottom"
    scroll_to(page, 0, settle=60)
    assert progress_is(page, "0"), seen(page)
    assert holds(page, "() => (%s)() === 0" % bar), "the bar under the header is not empty at the top"


@suite.test("reading progress is right again after the window is resized", path="whitepaper/")
def _(page):
    wide_span = scroll_span(page)
    scroll_to(page, BOTTOM, settle=60)
    assert progress_is(page, "1"), seen(page)
    # narrower: the page gets much taller
    page.set_viewport_size({"width": 480, "height": 800})
    assert holds(page, "() => window.innerWidth === 480")
    assert holds(page, FOLLOWS_SCROLL), seen(page)
    assert holds(page, NO_TALLER_THAN_CONTENT), "the page is taller than its content after the resize"
    narrow_span = scroll_span(page)
    assert narrow_span > wide_span + 800, (narrow_span, wide_span)       # the case the next step needs
    scroll_to(page, narrow_span * 0.3, settle=60)
    assert progress_near(page, 0.3, 0.011), seen(page)
    scroll_to(page, BOTTOM, settle=60)
    assert progress_is(page, "1"), seen(page)
    # wider again while at the bottom: the page shrinks by more than a window, and the measuring
    # ruler, still sized for the tall page, must not hold the page open or keep the old reading
    page.set_viewport_size({"width": 1280, "height": 800})
    assert holds(page, "() => window.innerWidth === 1280")
    assert holds(page, NO_TALLER_THAN_CONTENT), "the page stayed taller than its content after the resize"
    assert abs(scroll_span(page) - wide_span) <= 2, (scroll_span(page), wide_span)
    assert progress_is(page, "1"), seen(page)
    assert abs(page.evaluate("window.scrollY") - wide_span) <= 2, seen(page)     # and the window is at the true end
    scroll_to(page, wide_span * 0.5, settle=60)
    assert progress_near(page, 0.5, 0.011), seen(page)
    # a shorter window only (a phone's toolbar, a dragged window edge): the page has further to scroll
    page.set_viewport_size({"width": 1280, "height": 500})
    assert holds(page, "() => window.innerHeight === 500")
    assert holds(page, FOLLOWS_SCROLL), seen(page)
    assert float(page.evaluate(PROGRESS)) < 0.5, seen(page)              # the same spot is a smaller share now
    scroll_to(page, BOTTOM, settle=60)
    assert progress_is(page, "1"), seen(page)
    # taller again at the bottom: the window is left past the end and the browser pulls it back
    page.set_viewport_size({"width": 1280, "height": 800})
    assert holds(page, "() => window.innerHeight === 800")
    assert holds(page, NO_TALLER_THAN_CONTENT), "the page stayed taller than its content after the resize"
    assert progress_is(page, "1"), seen(page)
    scroll_to(page, 0, settle=60)
    assert progress_is(page, "0"), seen(page)


@suite.test("reading progress follows the page when it grows or shrinks")
def _(page):
    scroll_to(page, BOTTOM, settle=60)
    assert progress_is(page, "1"), seen(page)
    # more page arrives below everything on screen: this spot is no longer the end
    page.evaluate("""() => {
      const extra = document.createElement('div');
      extra.id = 'test-extra';
      extra.style.height = '3000px';
      document.body.appendChild(extra);
    }""")
    assert holds(page, FOLLOWS_SCROLL), seen(page)
    assert float(page.evaluate(PROGRESS)) < 0.97, seen(page)
    scroll_to(page, BOTTOM, settle=60)
    assert progress_is(page, "1"), seen(page)
    span = scroll_span(page)
    page.evaluate("document.getElementById('test-extra').remove()")      # the page shrinks under the window
    # the ruler, still sized for the longer page, must let go: the page ends where its content ends
    assert holds(page, NO_TALLER_THAN_CONTENT), "the page stayed taller than its content after it shrank"
    assert abs(scroll_span(page) - (span - 3000)) <= 2, (scroll_span(page), span)
    assert progress_is(page, "1"), seen(page)
    scroll_to(page, scroll_span(page) * 0.5, settle=60)
    assert progress_near(page, 0.5, 0.011), seen(page)
    scroll_to(page, 0, settle=60)
    assert progress_is(page, "0"), seen(page)


# The page's scroll size with the ruler, with it taken away, and with it put back, all in one go,
# along with what the ruler is and where it lies.
RULER_FACTS = """() => {
  const root = document.documentElement;
  const size = () => [root.scrollHeight, root.scrollWidth];
  const ruler = document.querySelector('.progress-ruler');
  const style = getComputedStyle(ruler);
  const marks = Array.from(ruler.children);
  const box = ruler.getBoundingClientRect();
  const facts = {
    rulers: document.querySelectorAll('.progress-ruler').length,
    marks: marks.length,
    tallestMark: Math.max.apply(null, marks.map(m => m.getBoundingClientRect().height)),
    position: style.position,
    pointerEvents: style.pointerEvents,
    ariaHidden: ruler.getAttribute('aria-hidden'),
    left: box.left + window.scrollX,
    right: box.right + window.scrollX,
    bottom: box.bottom + window.scrollY,
    window: [root.clientWidth, root.clientHeight],
    withRuler: size()
  };
  ruler.remove();
  facts.without = size();
  document.body.appendChild(ruler);
  facts.withRulerAgain = size();
  return facts;
}"""


def ruler_adds_nothing(page):
    """On every page: the measuring ruler is there, invisible and untouchable, and taking it away
    changes neither the page's height nor its width."""
    for path in PAGES:
        go(page, path)
        assert holds(page, "() => { const r = document.querySelector('.progress-ruler'); return !!r && r.getBoundingClientRect().height > 0; }"), \
            "no measuring ruler on %r" % path
        scroll_to(page, BOTTOM, settle=60)     # its far end is where it could stick out
        # Other parts of the page may still be moving (things sliding into place change the page's
        # size for a moment). The comparison only counts once the page holds still around it: the
        # same size before the ruler is taken away and after it is put back.
        facts = page.evaluate(RULER_FACTS)
        waited = 0
        while facts["withRuler"] != facts["withRulerAgain"] and waited < 5000:
            page.wait_for_timeout(150)
            waited += 150
            facts = page.evaluate(RULER_FACTS)
        where = (path or "home", facts)
        assert facts["withRuler"] == facts["withRulerAgain"], where           # the page held still for the comparison
        assert facts["withRuler"] == facts["without"], where                  # no extra scroll height, no extra scroll width
        assert facts["rulers"] == 1 and 90 <= facts["marks"] <= 110 and facts["tallestMark"] == 0, where
        assert facts["position"] == "absolute" and facts["pointerEvents"] == "none" and facts["ariaHidden"] == "true", where
        # it lies inside the page: within the window's width, and ending a window's height above the page's end
        assert facts["left"] >= 0 and facts["right"] <= facts["window"][0], where
        assert facts["bottom"] <= facts["without"][0] - facts["window"][1] + 1, where


@suite.test("the measuring ruler adds no scroll height and no sideways scroll on a desktop")
def _(page):
    ruler_adds_nothing(page)


@suite.test("the measuring ruler adds no scroll height and no sideways scroll on a phone", width=375, height=812, mobile=True)
def _(page):
    ruler_adds_nothing(page)


# ---------- the section being read ----------

@suite.test("white paper: each list marks the section whose top has passed the reading line, one at a time", path="whitepaper/")
def _(page):
    ids = page.evaluate(SECTION_IDS)
    assert len(ids) >= 9, ids
    assert page.locator("[data-rail]").count() == 2      # the list beside the text and the one in the panel
    assert page.locator("[data-crumb-current], [data-pill-section]").count() == 3
    assert shows_section(page, None), seen(page)         # above the first section: nothing marked, names empty
    for i in (0, 2, 5, 8):
        scroll_to(page, page.evaluate(AT_LINE, [ids[i], 6]), settle=60)      # its top just above the line
        assert shows_section(page, ids[i]), (ids[i], seen(page))
        scroll_to(page, page.evaluate(AT_LINE, [ids[i], -6]), settle=60)     # its top just below the line
        assert shows_section(page, ids[i - 1] if i else None), (ids[i], seen(page))
    scroll_to(page, BOTTOM, settle=60)
    assert shows_section(page, ids[-1]), seen(page)
    scroll_to(page, 0, settle=60)
    assert shows_section(page, None), seen(page)


@suite.test("on every page the lists and names agree with where the sections sit, all the way down")
def _(page):
    for path in ROUTE_PAGES:
        go(page, path)
        page.evaluate(WATCH_LISTS)
        span = scroll_span(page)
        stops = list(range(0, int(span), int(page.viewport_size["height"] * 0.55))) + [BOTTOM, 0]
        checked = 0
        for y in stops:
            scroll_to(page, y, settle=40)
            want = page.evaluate(EXPECTED_SECTION)
            if want == "unclear":
                continue
            assert shows_section(page, want or None), (path or "home", y, want, seen(page))
            checked += 1
        assert checked >= len(stops) - 3, (path or "home", checked, len(stops))
        assert page.evaluate("window.__faults") == [], (path or "home", page.evaluate("window.__faults"))


@suite.test("at the very bottom the last section is current even though it never reaches the reading line", path="whitepaper/")
def _(page):
    ids = page.evaluate(SECTION_IDS)
    last = ids[-1]
    # end the page right after a shortened last section, so its top stays low in the window
    page.evaluate("""id => {
      document.querySelectorAll('.route, .site-footer').forEach(el => el.remove());
      const section = document.getElementById(id);
      section.style.height = '120px';
      section.style.overflow = 'hidden';
    }""", last)
    scroll_to(page, BOTTOM, settle=60)
    assert progress_is(page, "1"), seen(page)
    top = page.evaluate("id => document.getElementById(id).getBoundingClientRect().top / window.innerHeight", last)
    assert top > 0.35, "the test page did not come out as planned: the last section's top is %.2f of the way down" % top
    assert shows_section(page, last), seen(page)
    # a little short of the end, the line decides again, and the last section is still below it
    scroll_to(page, scroll_span(page) - 60, settle=60)
    by_line = page.evaluate(EXPECTED_SECTION)
    assert by_line not in ("unclear", "", last), by_line
    assert shows_section(page, by_line), seen(page)
    scroll_to(page, BOTTOM, settle=60)
    assert shows_section(page, last), seen(page)


@suite.test("a section without a data-title is named by its first heading", path="whitepaper/")
def _(page):
    section = page.evaluate(SECTION_IDS)[3]
    heading = page.evaluate("""id => {
      const section = document.getElementById(id);
      section.removeAttribute('data-title');
      return section.querySelector('h1, h2, h3, h4, h5, h6').textContent.replace(/\\s+/g, ' ').trim();
    }""", section)
    assert heading, "the section has no heading to fall back on"
    scroll_to(page, page.evaluate(AT_LINE, [section, 6]), settle=60)
    assert holds(page, """text => {
      const names = Array.from(document.querySelectorAll('[data-crumb-current], [data-pill-section]'));
      return names.length > 0 && names.every(el => el.textContent === text);
    }""", heading), (heading, seen(page))


@suite.test("a section's name is written as plain text, never run as markup", path="whitepaper/")
def _(page):
    section = page.evaluate(SECTION_IDS)[2]
    odd = '<img src="nowhere.png" onerror="window.__ran = 1"> & <b>Bold</b>'
    page.evaluate("([id, title]) => document.getElementById(id).setAttribute('data-title', title)", [section, odd])
    scroll_to(page, page.evaluate(AT_LINE, [section, 6]), settle=60)
    assert holds(page, """text => {
      const names = Array.from(document.querySelectorAll('[data-crumb-current], [data-pill-section]'));
      return names.length > 0 && names.every(el => el.textContent === text && el.children.length === 0);
    }""", odd), seen(page)
    assert page.evaluate("window.__ran === undefined")


# ---------- the side rail and the phone pill ----------

@suite.test("the side rail turns on once the page head has gone and off while the footer is in view")
def _(page):
    assert page.locator(".rail").count() == 1
    visibility = "getComputedStyle(document.querySelector('.rail')).visibility"
    assert holds(page, RAIL_ON, False), seen(page)
    assert page.evaluate(visibility) == "hidden"            # out of the keyboard's way too
    scroll_to(page, page.evaluate(HEAD_BOTTOM) - 200, settle=60)     # the page head is still showing
    assert holds(page, RAIL_ON, False), seen(page)
    scroll_to(page, page.evaluate(HEAD_BOTTOM) + 40, settle=60)
    assert holds(page, RAIL_ON, True), seen(page)
    assert holds(page, "() => %s === 'visible'" % visibility)
    assert page.locator(".rail a.is-active").count() == 1, seen(page)
    assert not page.locator("[data-pill]").is_visible()     # the pill is the phone's version
    footer_edge = page.evaluate(FOOTER_TOP + " - window.innerHeight")   # where the footer's top meets the window's foot
    scroll_to(page, footer_edge + 60, settle=60)                        # the footer has come in
    assert holds(page, RAIL_ON, False), seen(page)
    scroll_to(page, footer_edge - 60, settle=60)                        # and gone out again
    assert holds(page, RAIL_ON, True), seen(page)
    scroll_to(page, BOTTOM, settle=60)
    assert holds(page, RAIL_ON, False), seen(page)
    scroll_to(page, 0, settle=60)
    assert holds(page, RAIL_ON, False), seen(page)


@suite.test("phone: the pill is hidden at the top, shown once the page head has gone, hidden at the footer",
            width=375, height=812, mobile=True)
def _(page):
    pill = page.locator("[data-pill]")
    assert pill.count() == 1
    assert holds(page, PILL_HIDDEN, True) and not pill.is_visible(), seen(page)
    scroll_to(page, page.evaluate(HEAD_BOTTOM) - 200, settle=60)
    assert holds(page, PILL_HIDDEN, True), seen(page)
    scroll_to(page, page.evaluate(HEAD_BOTTOM) + 40, settle=60)
    assert holds(page, PILL_HIDDEN, False) and pill.is_visible(), seen(page)
    label = page.evaluate("document.querySelector('.pill__page').textContent")
    assert label and label in pill.inner_text(), (label, pill.inner_text())
    if page.evaluate(EXPECTED_SECTION) == "":
        # no section to name yet, so no slash waiting for one
        assert shows_section(page, None), seen(page)
        assert "/" not in pill.inner_text() and page.evaluate(NO_PILL_SLASH), pill.inner_text()
    # further down it names the section too
    section = page.evaluate(SECTION_IDS)[1]
    scroll_to(page, page.evaluate(AT_LINE, [section, 6]), settle=60)
    assert shows_section(page, section) and pill.is_visible(), seen(page)
    title = page.evaluate("id => document.getElementById(id).getAttribute('data-title')", section)
    assert label in pill.inner_text() and title in pill.inner_text(), (title, pill.inner_text())
    assert not page.evaluate(NO_PILL_SLASH)                      # the slash comes with the name
    # and goes with it: the stylesheet's doing, checked here wherever the sections happen to sit
    page.evaluate("document.querySelector('[data-pill-section]').textContent = ''")
    assert "/" not in pill.inner_text() and page.evaluate(NO_PILL_SLASH), pill.inner_text()
    assert label in pill.inner_text() and pill.is_visible(), pill.inner_text()
    footer_edge = page.evaluate(FOOTER_TOP + " - window.innerHeight")   # where the footer's top meets the window's foot
    scroll_to(page, footer_edge + 60, settle=60)
    assert holds(page, PILL_HIDDEN, True) and not pill.is_visible(), seen(page)
    scroll_to(page, footer_edge - 60, settle=60)
    # back up from the footer it shows again, unless a sign-up form is on screen there (it steps aside for one)
    form_near = page.evaluate(FORM_ON_SCREEN)
    assert holds(page, PILL_HIDDEN, form_near) and pill.is_visible() != form_near, seen(page)
    scroll_to(page, 0, settle=60)
    assert holds(page, PILL_HIDDEN, True) and not pill.is_visible(), seen(page)


@suite.test("phone: a page opened part way down shows the pill and its section straight away",
            path="theplan/#leverage", width=375, height=812, mobile=True)
def _(page):
    assert holds(page, PILL_HIDDEN, False), seen(page)
    assert shows_section(page, "leverage"), seen(page)
    assert float(page.evaluate(PROGRESS)) > 0, seen(page)
    page.reload(wait_until="load")
    assert holds(page, PILL_HIDDEN, False), seen(page)
    assert shows_section(page, "leverage"), seen(page)


@suite.test("a page opened part way down has the side rail on straight away", path="#plan")
def _(page):
    assert holds(page, RAIL_ON, True), seen(page)
    assert shows_section(page, "plan"), seen(page)


@suite.test("started late on a page that is already deep, the rail and pill come on at once")
def _(page):
    scroll_to(page, page.evaluate(HEAD_BOTTOM) + 400, settle=60)
    assert holds(page, RAIL_ON, True) and holds(page, PILL_HIDDEN, False), seen(page)
    assert page.evaluate("document.querySelector('[data-header]').classList.contains('is-deep')")
    _first, _last, code = module_in_bundle(page)
    # Put the rail and pill back as the markup has them and start this module's code a second
    # time. The header already says "deep" and core will not announce it again, so the only way
    # to know is to look at the header, which is what a start after a reload half way down needs.
    after = page.evaluate("""code => {
      document.querySelectorAll('.rail').forEach(rail => rail.classList.remove('is-on'));
      document.querySelectorAll('[data-pill]').forEach(pill => { pill.hidden = true; });
      const again = document.createElement('script');
      again.textContent = code;
      document.head.appendChild(again);
      return [Array.from(document.querySelectorAll('.rail')).map(rail => rail.classList.contains('is-on')),
              Array.from(document.querySelectorAll('[data-pill]')).map(pill => pill.hidden)];
    }""", code)
    assert after == [[True], [False]], after


@suite.test("phone: the pill's name for screen readers is the page and the section, with no stray slash",
            path="whitepaper/", width=375, height=812, mobile=True)
def _(page):
    section = page.evaluate(SECTION_IDS)[2]
    scroll_to(page, page.evaluate(AT_LINE, [section, 6]), settle=60)
    assert shows_section(page, section) and holds(page, PILL_HIDDEN, False), seen(page)
    title = page.evaluate("id => document.getElementById(id).getAttribute('data-title')", section)
    label = page.evaluate("document.querySelector('.pill__page').textContent")
    name = page.locator("[data-pill]").aria_snapshot()
    assert "button" in name and label in name and title in name and "/" not in name, name
    # the slash is still drawn for the eye
    assert page.evaluate("getComputedStyle(document.querySelector('.pill__section'), '::before').content").startswith('"/"')


@suite.test("the browser's own accessibility tree names the ring by its count and the pill without a slash",
            path="whitepaper/", width=375, height=812, mobile=True, engines=("chromium",))
def _(page):
    section = page.evaluate(SECTION_IDS)[2]
    scroll_to(page, page.evaluate(AT_LINE, [section, 6]), settle=60)
    assert shows_section(page, section) and holds(page, PILL_HIDDEN, False), seen(page)
    title = page.evaluate("id => document.getElementById(id).getAttribute('data-title')", section)
    label = page.evaluate("document.querySelector('.pill__page').textContent")
    session = page.context.new_cdp_session(page)
    nodes = session.send("Accessibility.getFullAXTree")["nodes"]
    session.detach()
    names = [n.get("name", {}).get("value", "") for n in nodes
             if n.get("role", {}).get("value") == "button" and not n.get("ignored")]
    assert len([n for n in names if re.search(r"\b1 of 5 pages visited\b", n, re.I)]) == 1, names
    pill = [n for n in names if title in n]
    assert len(pill) == 1 and label in pill[0] and "/" not in pill[0], names


@suite.test("the breadcrumb leaves no stray slash while it has no section to name", path="whitepaper/")
def _(page):
    live = ".crumbs__live"
    slash = """() => {
      const item = document.querySelector('.crumbs__live');
      const drawn = el => { const c = getComputedStyle(el, '::before').content; return c !== 'none' && c !== 'normal' && c !== '""'; };
      return [drawn(item), drawn(item.querySelector('[data-crumb-current]'))];
    }"""
    assert shows_section(page, None), seen(page)
    assert not page.locator(live).is_visible()
    # a browser too old to hide the empty item would still show it: even then there is no slash
    page.add_style_tag(content=".crumbs .crumbs__live { display: list-item !important; }")
    assert page.evaluate(slash) == [False, False]
    section = page.evaluate(SECTION_IDS)[1]
    scroll_to(page, page.evaluate(AT_LINE, [section, 6]), settle=60)
    assert shows_section(page, section), seen(page)
    assert page.evaluate(slash) == [False, True]             # one slash, and it comes with the name
    scroll_to(page, 0, settle=60)
    assert shows_section(page, None), seen(page)
    assert page.evaluate(slash) == [False, False]


# ---------- the ticks beside the section names ----------

# For every link in a list: how long its tick is drawn and how long it is laid out, how far its
# name starts after the drawn end of the tick (all in rem), and where the name is laid out.
TICKS = """selector => {
  const rem = parseFloat(getComputedStyle(document.documentElement).fontSize);
  return Array.from(document.querySelectorAll(selector)).map(link => {
    const tick = link.children[0], name = link.children[1];
    const t = tick.getBoundingClientRect(), n = name.getBoundingClientRect();
    return {active: link.classList.contains('is-active'), drawn: t.width / rem, laidOut: tick.offsetWidth / rem,
            gap: (n.left - t.right) / rem, nameAt: name.offsetLeft};
  });
}"""

# True when exactly one link in the list is the current one, its tick is drawn long and every
# other tick short, each name starts the same distance after the drawn end of its tick, and all
# the ticks are laid out at one length whichever is current.
TICKS_ARE = """([selector, short, long, gap]) => {
  const ticks = (%s)(selector);
  const near = (a, b) => Math.abs(a - b) < 0.05;
  return ticks.length > 1 && ticks.filter(t => t.active).length === 1
    && ticks.every(t => near(t.drawn, t.active ? long : short) && near(t.gap, gap) && near(t.laidOut, ticks[0].laidOut));
}""" % TICKS

# Every part of wayfinding that is told to glide into a new size or place by anything but a
# transform: a change of width, height, margin or the like makes the browser lay the page out
# again on every frame.
LAYOUT_GLIDES = """() => {
  const parts = '.progress, .progress *, .trail-btn, .trail-btn *, .crumbs, .crumbs *, .rail, .rail *, .toc, .toc *, '
    + '.route, .route *, .trail, .trail *, .pill, .pill *';
  const layout = /^(all|width|height|min-.*|max-.*|margin.*|padding.*|top|right|bottom|left|inset.*|font-size|font-weight|line-height|letter-spacing|gap|flex.*|grid.*|border.*width)$/;
  const found = [];
  const seen = document.querySelectorAll(parts);
  seen.forEach(el => {
    const style = getComputedStyle(el);
    const names = style.transitionProperty.split(',').map(s => s.trim());
    const times = style.transitionDuration.split(',').map(parseFloat);
    names.forEach((name, i) => {
      if (times[i % times.length] > 0.01 && layout.test(name)) { found.push(el.className + ': ' + name); }
    });
  });
  return {looked: seen.length, found: found};
}"""


def point_at(page, selector, dx=4):
    """Rest the pointer on the left end of an element, where a rail link's tick is."""
    box = page.locator(selector).bounding_box()
    assert box, "%s is not on screen" % selector
    page.mouse.move(box["x"] + dx, box["y"] + box["height"] / 2, steps=4)


@suite.test("white paper: the ticks beside the section names lengthen by scale alone and move nothing else", path="whitepaper/")
def _(page):
    ids = page.evaluate(SECTION_IDS)
    scroll_to(page, page.evaluate(AT_LINE, [ids[2], 6]), settle=60)
    assert shows_section(page, ids[2]), seen(page)
    assert holds(page, TICKS_ARE, [".toc a", 0.75, 1.5, 0.7]), page.evaluate(TICKS, ".toc a")
    before = page.evaluate(TICKS, ".toc a")
    scroll_to(page, page.evaluate(AT_LINE, [ids[4], 6]), settle=60)     # a long name, which runs to two lines
    assert shows_section(page, ids[4]), seen(page)
    assert holds(page, TICKS_ARE, [".toc a", 0.75, 1.5, 0.7]), page.evaluate(TICKS, ".toc a")
    after = page.evaluate(TICKS, ".toc a")
    assert before[2]["active"] and after[4]["active"] and not after[2]["active"], (before, after)
    # The longer tick is the same box drawn at a larger scale. No tick is laid out at a new length
    # and no name at a new place, so the browser has nothing to lay out again while the tick grows.
    assert [(t["laidOut"], t["nameAt"]) for t in before] == [(t["laidOut"], t["nameAt"]) for t in after], (before, after)
    # a name sliding back beside its shortened tick overhangs the list for a moment: no scrollbar for that
    toc = page.evaluate("""() => {
      const toc = document.querySelector('.toc');
      toc.scrollLeft = 40;
      return [getComputedStyle(toc).overflowX, toc.scrollLeft];
    }""")
    assert toc[0] in ("hidden", "clip") and toc[1] == 0, toc
    glides = page.evaluate(LAYOUT_GLIDES)
    assert glides["looked"] > 80 and glides["found"] == [], glides
    # the same list in the panel
    click_at(page, ".trail-btn")
    assert panel_is(page, True), seen(page)
    assert holds(page, TICKS_ARE, [".trail__sections a", 0.75, 1.5, 0.7]), page.evaluate(TICKS, ".trail__sections a")
    assert page.evaluate(LAYOUT_GLIDES)["found"] == [], page.evaluate(LAYOUT_GLIDES)


@suite.test("the side rail's ticks lengthen by scale alone, and each name sits beside its tick")
def _(page):
    ids = page.evaluate(SECTION_IDS)
    page.mouse.move(640, 700)                                    # the pointer is nowhere near the rail
    scroll_to(page, page.evaluate(AT_LINE, [ids[2], 6]), settle=60)
    assert shows_section(page, ids[2]) and holds(page, RAIL_ON, True), seen(page)
    # names out of sight: each waits a little short of its place beside the tick
    assert holds(page, TICKS_ARE, [".rail a", 0.75, 1.6, 0.2]), page.evaluate(TICKS, ".rail a")
    before = page.evaluate(TICKS, ".rail a")
    scroll_to(page, page.evaluate(AT_LINE, [ids[1], 6]), settle=60)
    assert shows_section(page, ids[1]), seen(page)
    assert holds(page, TICKS_ARE, [".rail a", 0.75, 1.6, 0.2]), page.evaluate(TICKS, ".rail a")
    after = page.evaluate(TICKS, ".rail a")
    assert before[2]["active"] and after[1]["active"] and not after[2]["active"], (before, after)
    assert [(t["laidOut"], t["nameAt"]) for t in before] == [(t["laidOut"], t["nameAt"]) for t in after], (before, after)
    # pointed at, the names come into place: the same distance after a short tick as after the long one
    point_at(page, ".rail a.is-active")
    assert holds(page, TICKS_ARE, [".rail a", 0.75, 1.6, 0.6]), page.evaluate(TICKS, ".rail a")
    glides = page.evaluate(LAYOUT_GLIDES)
    assert glides["looked"] > 40 and glides["found"] == [], glides


# For each link of the side rail: is its name showing, and does the rail (not the page under it)
# get a click in the middle of the name, and one on the tick?
RAIL_TAKES = """() => Array.from(document.querySelectorAll('.rail a')).map(link => {
  const name = link.querySelector('.rail__label');
  const n = name.getBoundingClientRect(), row = link.getBoundingClientRect();
  const inRail = (x, y) => { const el = document.elementFromPoint(x, y); return !!el && !!el.closest('.rail'); };
  return [parseFloat(getComputedStyle(name).opacity) > 0.99, inRail(n.left + n.width / 2, n.top + n.height / 2), inRail(row.left + 4, row.top + row.height / 2)];
})"""

# Notes what the next click lands on, and stops it doing anything (the page under the rail may be a link).
NOTE_NEXT_CLICK = """() => {
  window.__clicked = null;
  document.addEventListener('click', event => {
    window.__clicked = event.target.closest('.rail') ? 'rail' : 'page';
    event.preventDefault();
  }, {capture: true, once: true});
}"""


@suite.test("the side rail's unseen names take no clicks from the page under them; the ticks and the names once shown do")
def _(page):
    ids = page.evaluate(SECTION_IDS)
    page.mouse.move(640, 700)
    links = page.locator(".rail a").count()
    assert links >= 3
    # at the top of the page the rail is off, and then not even its ticks are in the page's way
    assert holds(page, RAIL_ON, False), seen(page)
    assert page.evaluate(RAIL_TAKES) == [[False, False, False]] * links, page.evaluate(RAIL_TAKES)
    scroll_to(page, page.evaluate(AT_LINE, [ids[2], 6]), settle=60)
    assert shows_section(page, ids[2]) and holds(page, RAIL_ON, True), seen(page)
    assert holds(page, "() => getComputedStyle(document.querySelector('.rail')).visibility === 'visible'")
    assert page.evaluate(RAIL_TAKES) == [[False, False, True]] * links, page.evaluate(RAIL_TAKES)
    # a real click where a name lies unseen goes to the page
    name = page.locator(".rail a .rail__label").nth(0).bounding_box()
    page.evaluate(NOTE_NEXT_CLICK)
    page.mouse.click(name["x"] + name["width"] / 2, name["y"] + name["height"] / 2)
    assert holds(page, "() => window.__clicked !== null"), "the click landed nowhere"
    assert page.evaluate("window.__clicked") == "page"
    assert page.evaluate("location.hash") == "" and shows_section(page, ids[2]), seen(page)
    page.mouse.move(640, 700)
    assert page.evaluate(RAIL_TAKES) == [[False, False, True]] * links, page.evaluate(RAIL_TAKES)
    # pointing at a tick brings the names out, and then a name is a link like any other
    point_at(page, ".rail a.is-active")
    assert holds(page, "takes => JSON.stringify((%s)()) === JSON.stringify(takes)" % RAIL_TAKES, [[True, True, True]] * links), page.evaluate(RAIL_TAKES)
    name = page.locator(".rail a[href='#%s'] .rail__label" % ids[0]).bounding_box()
    page.mouse.move(name["x"] + name["width"] / 2, name["y"] + name["height"] / 2, steps=6)
    page.mouse.click(name["x"] + name["width"] / 2, name["y"] + name["height"] / 2)
    assert holds(page, "id => location.hash === '#' + id", ids[0]), page.url
    assert shows_section(page, ids[0]), seen(page)
    # and away from the rail the names go back out of sight and out of the way
    page.mouse.move(640, 700)
    assert holds(page, "takes => JSON.stringify((%s)()) === JSON.stringify(takes)" % RAIL_TAKES, [[False, False, True]] * links), page.evaluate(RAIL_TAKES)
    # a click on a tick alone jumps to its section
    tick = page.locator(".rail a[href='#%s']" % ids[3]).bounding_box()
    page.mouse.click(tick["x"] + 4, tick["y"] + tick["height"] / 2)
    assert holds(page, "id => location.hash === '#' + id", ids[3]), page.url
    assert shows_section(page, ids[3]), seen(page)


@suite.test("a wide touch screen: a tap where a rail name lies unseen goes to the page, not to the rail",
            width=1024, height=768, mobile=True)
def _(page):
    ids = page.evaluate(SECTION_IDS)
    scroll_to(page, page.evaluate(AT_LINE, [ids[2], 6]), settle=60)
    assert shows_section(page, ids[2]) and holds(page, RAIL_ON, True), seen(page)
    assert holds(page, "() => getComputedStyle(document.querySelector('.rail')).visibility === 'visible'")
    assert not page.locator("[data-pill]").is_visible()         # at this width the rail is the one on duty
    links = page.locator(".rail a").count()
    assert page.evaluate(RAIL_TAKES) == [[False, False, True]] * links, page.evaluate(RAIL_TAKES)
    # the rail from the keyboard is unchanged: every name shows and every link works
    page.evaluate("document.querySelector('.rail a').focus({preventScroll: true})")
    assert holds(page, "() => Array.from(document.querySelectorAll('.rail__label')).every(n => parseFloat(getComputedStyle(n).opacity) > 0.99)")
    page.keyboard.press("Enter")
    assert holds(page, "id => location.hash === '#' + id", ids[0]), page.url
    assert shows_section(page, ids[0]), seen(page)


@suite.test("at every width something on the page names the section being read: the pill, then the side rail")
def _(page):
    ids = page.evaluate(SECTION_IDS)
    scroll_to(page, page.evaluate(AT_LINE, [ids[2], 6]), settle=60)
    assert shows_section(page, ids[2]) and holds(page, RAIL_ON, True) and holds(page, PILL_HIDDEN, False), seen(page)
    on_duty = """() => {
      const shown = el => { const s = getComputedStyle(el); return el.getClientRects().length > 0 && s.visibility !== 'hidden' && parseFloat(s.opacity) > 0.99; };
      return [shown(document.querySelector('.rail')), shown(document.querySelector('[data-pill]'))];
    }"""
    for width, want in ((1280, [True, False]), (1024, [True, False]), (1023, [False, True]), (1000, [False, True]),
                        (992, [False, True]), (991, [False, True]), (600, [False, True])):
        page.set_viewport_size({"width": width, "height": 800})
        assert holds(page, "width => window.innerWidth === width", width)
        scroll_to(page, page.evaluate(AT_LINE, [ids[2], 6]), settle=60)     # the page is a new length at each width
        assert holds(page, "want => JSON.stringify((%s)()) === JSON.stringify(want)" % on_duty, want), (width, page.evaluate(on_duty), seen(page))
        assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"), width


# On a very wide screen the current section's name stays in view beside the rail. Where it ends,
# where the page's own column begins, and whether it shows.
RAIL_NAME = """() => {
  const name = document.querySelector('.rail a.is-active .rail__label');
  const column = document.querySelector('main .container');
  if (!name || !column) { return null; }
  return {text: name.textContent, shows: parseFloat(getComputedStyle(name).opacity) > 0.99, right: name.getBoundingClientRect().right,
          width: name.getBoundingClientRect().width, column: column.getBoundingClientRect().left};
}"""


@suite.test("the current section's name stays in view beside the rail only where the margin has room for it",
            width=1600, height=900)
def _(page):
    ids = page.evaluate(SECTION_IDS)
    page.mouse.move(800, 850)
    scroll_to(page, page.evaluate(AT_LINE, [ids[2], 6]), settle=60)
    assert shows_section(page, ids[2]) and holds(page, RAIL_ON, True), seen(page)
    # 1600 wide: the name would lie over the page's own column, so it stays out of sight
    name = page.evaluate(RAIL_NAME)
    assert name and name["right"] > name["column"], name          # the case this test is about
    assert holds(page, "() => !(%s)().shows" % RAIL_NAME), page.evaluate(RAIL_NAME)
    assert page.evaluate(RAIL_TAKES)[2][:2] == [False, False], page.evaluate(RAIL_TAKES)
    # 1920 wide: it shows, and ends before the column begins, whichever section is current
    for path in ("", "principles/", "theplan/", "massie/"):
        go(page, path)
        page.set_viewport_size({"width": 1920, "height": 900})
        assert holds(page, "() => window.innerWidth === 1920")
        sections = page.evaluate("Array.from(document.querySelectorAll('.rail a')).map(a => a.getAttribute('href').slice(1))")
        checked = 0
        for section in sections:
            scroll_to(page, page.evaluate(AT_LINE, [section, 6]), settle=60)
            if page.evaluate(EXPECTED_SECTION) != section:       # the page ends before this section reaches the line
                continue
            assert shows_section(page, section), (path, section, seen(page))
            assert holds(page, "() => { const n = (%s)(); return !!n && n.shows; }" % RAIL_NAME), (path, section, page.evaluate(RAIL_NAME))
            name = page.evaluate(RAIL_NAME)
            assert name["right"] <= name["column"] - 8, (path, section, name)
            checked += 1
        assert len(sections) >= 3 and checked >= len(sections) - 1, (path, checked, sections)
    # a name too long for the margin is cut short there, not run over the page
    page.evaluate("document.querySelector('.rail a.is-active .rail__label').textContent = 'A Section Name Far Too Long For Any Margin Beside The Page'")
    name = page.evaluate(RAIL_NAME)
    assert name["shows"] and name["width"] > 100 and name["right"] <= name["column"] - 8, name


# ---------- the route ----------

@suite.test("a fresh visitor on the home page has visited 1 of 5")
def _(page):
    assert route_shows(page, ["home"], "home"), seen(page)
    assert saved_route(page) == ["home"]
    assert page.locator("[data-route-stop]").count() == 10       # the route near the foot and the one in the panel
    assert re.search(r"\b1 of 5 pages visited\b", ring_name(page), re.I), ring_name(page)
    # the ring's tooltip is the markup's, untouched
    tips = page.evaluate("""async () => {
      const html = await (await fetch(location.href)).text();
      const asBuilt = new DOMParser().parseFromString(html, 'text/html').querySelector('.trail-btn');
      return [asBuilt.getAttribute('data-tip'), document.querySelector('.trail-btn').getAttribute('data-tip')];
    }""")
    assert tips[0] and tips[0] == tips[1], tips


@suite.test("a second page makes it 2 of 5, with the right stops marked and the right words")
def _(page):
    assert route_shows(page, ["home"], "home"), seen(page)
    go(page, "theplan/")
    assert route_shows(page, ["home", "theplan"], "theplan"), seen(page)
    assert saved_route(page) == ["home", "theplan"]
    assert re.search(r"\b2 of 5 pages visited\b", ring_name(page), re.I), ring_name(page)
    # the ring in the header fills to match: its dash offset is 100 less the share visited
    # (browsers word the value differently: "60px", "calc(60px)")
    offset = "getComputedStyle(document.querySelector('[data-route-ring]')).strokeDashoffset"
    assert holds(page, "() => Math.abs(parseFloat((%s.match(/-?[0-9.]+/) || ['x'])[0]) - 60) < 0.5" % offset), page.evaluate(offset)
    go(page, "")                                                 # a page already visited is not counted twice
    assert route_shows(page, ["home", "theplan"], "home"), seen(page)
    assert saved_route(page) == ["home", "theplan"]
    for path in ("principles/", "whitepaper/", "massie/"):
        go(page, path)
    assert route_shows(page, ["home", "theplan", "principles", "whitepaper", "massie"], "massie"), seen(page)
    assert page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--route-pct').trim()") == "100"


@suite.test("Clear Visited Pages keeps only this page, leaves the panel open and the button focused",
            storage={"alp:route": '["home","principles","massie"]'})
def _(page):
    assert route_shows(page, ["home", "principles", "massie"], "home"), seen(page)
    click_at(page, ".trail-btn")
    assert panel_is(page, True), seen(page)
    assert page.evaluate(ANNOUNCED) == "", page.evaluate(ANNOUNCED)      # a quiet, empty place to speak from
    reset = page.locator("[data-route-reset]")
    reset.click()
    assert route_shows(page, ["home"], "home"), seen(page)
    assert saved_route(page) == ["home"]
    assert panel_is(page, True) and focus_is(page, "[data-route-reset]"), seen(page)
    first = page.evaluate(ANNOUNCED)
    assert first and "1 of 5" in first, first                    # screen readers are told what happened
    assert not re.search(r"[–—]", first), first
    reset.click()                                                # the same news again must still be news
    second = page.evaluate(ANNOUNCED)
    assert second != first and second.strip() == first.strip(), (first, second)
    assert panel_is(page, True) and focus_is(page, "[data-route-reset]"), seen(page)
    page.keyboard.press("Escape")
    assert panel_is(page, False), seen(page)
    assert page.evaluate(ANNOUNCED) == ""                        # nothing stale left for the next opening


@suite.test("the Not Found page records nothing and marks no stop as the current one", path="404.html")
def _(page):
    assert route_shows(page, [], None), seen(page)
    assert saved_route(page) is None
    assert re.search(r"\b0 of 5 pages visited\b", ring_name(page), re.I), ring_name(page)
    go(page, "principles/")
    assert route_shows(page, ["principles"], "principles"), seen(page)
    go(page, "404.html")
    assert route_shows(page, ["principles"], None), seen(page)   # the real visit shows; this page adds nothing
    assert saved_route(page) == ["principles"]
    click_at(page, ".trail-btn")
    assert panel_is(page, True), seen(page)
    page.locator("[data-route-reset]").click()                   # here there is no page to keep
    assert route_shows(page, [], None), seen(page)
    assert saved_route(page) is None
    assert panel_is(page, True), seen(page)


@suite.test("a saved route that is not a list at all (plain text) is ignored", storage={"alp:route": "nonsense"})
def _(page):
    assert route_shows(page, ["home"], "home"), seen(page)
    assert saved_route(page) == ["home"]


@suite.test("a saved route of the wrong shape (an object) is ignored", storage={"alp:route": '{"a":1}'})
def _(page):
    assert route_shows(page, ["home"], "home"), seen(page)
    assert saved_route(page) == ["home"]


@suite.test("a saved route keeps its real pages and drops repeats, strangers and non-words",
            storage={"alp:route": '[1,null,"nowhere","massie","massie",{"x":1},["home"],"notfound"]'})
def _(page):
    assert route_shows(page, ["massie", "home"], "home"), seen(page)
    assert saved_route(page) == ["massie", "home"]


@suite.test("a page visited in another tab shows up here without a reload")
def _(page):
    assert route_shows(page, ["home"], "home"), seen(page)
    other = page.context.new_page()
    other.goto(page.alp_base + "massie/", wait_until="load")
    assert route_shows(page, ["home", "massie"], "home"), seen(page)
    other.goto(page.alp_base + "principles/", wait_until="load")
    assert route_shows(page, ["home", "massie", "principles"], "home"), seen(page)
    # the other tab clears the list: its own page stays, and this page still counts itself
    other.evaluate("document.querySelector('[data-route-reset]').click()")
    assert route_shows(page, ["home", "principles"], "home"), seen(page)
    # the other tab wipes everything the site has saved, not only the route
    other.evaluate("localStorage.clear()")
    assert route_shows(page, ["home"], "home"), seen(page)
    other.close()


@suite.test("a page brought back with the Back button shows the up-to-date count")
def _(page):
    assert route_shows(page, ["home"], "home"), seen(page)
    without_page_animation(page)                                 # this page will come back by the Back button
    go(page, "theplan/")
    assert route_shows(page, ["home", "theplan"], "theplan"), seen(page)
    without_page_animation(page)                                 # and this one is left by it
    assert back_to(page, "home"), "the Back button did not bring the home page back"
    assert route_shows(page, ["home", "theplan"], "home"), seen(page)
    # the same when the browser restores the page exactly as it was left, without loading it again
    page.evaluate("localStorage.setItem('alp:route', JSON.stringify(['theplan', 'massie']))")
    page.evaluate("window.dispatchEvent(new PageTransitionEvent('pageshow', {persisted: true}))")
    assert route_shows(page, ["theplan", "massie", "home"], "home"), seen(page)
    assert saved_route(page) == ["theplan", "massie", "home"]


# ---------- the Where You Are panel ----------

@suite.test("the header ring opens the panel; Close, Escape, a click outside and a link inside each close it",
            path="whitepaper/")
def _(page):
    ring = ".trail-btn"
    assert panel_is(page, False), seen(page)                     # every opener says "closed" from the start
    click_at(page, ring)
    assert panel_is(page, True), seen(page)
    page.locator("[data-trail-close]").click()
    assert panel_is(page, False) and focus_is(page, ring), seen(page)

    click_at(page, ring)
    assert panel_is(page, True), seen(page)
    page.keyboard.press("Escape")
    assert panel_is(page, False) and focus_is(page, ring), seen(page)

    click_at(page, ring)
    assert panel_is(page, True), seen(page)
    assert page.evaluate("document.elementFromPoint(40, 400).nodeName") == "DIALOG"   # the dimmed page beside the panel
    page.mouse.click(40, 400)
    assert panel_is(page, False) and focus_is(page, ring), seen(page)

    section = page.evaluate(SECTION_IDS)[5]
    click_at(page, ring)
    assert panel_is(page, True), seen(page)
    page.locator("dialog[data-trail] a[href='#%s']" % section).click()
    assert panel_is(page, False), seen(page)
    assert holds(page, "id => location.hash === '#' + id", section), page.url
    assert shows_section(page, section), seen(page)              # the jump happened, in plain sight


@suite.test("phone: the pill opens the panel and gets the focus back however it closes",
            path="whitepaper/", width=375, height=812, mobile=True)
def _(page):
    pill = "[data-pill]"
    ids = page.evaluate(SECTION_IDS)
    scroll_to(page, page.evaluate(AT_LINE, [ids[2], 6]), settle=60)
    assert holds(page, PILL_HIDDEN, False) and page.locator(pill).is_visible(), seen(page)

    click_at(page, pill)
    assert panel_is(page, True), seen(page)
    assert page.evaluate("document.elementFromPoint(187, 30).nodeName") == "DIALOG"   # the dimmed page above the sheet
    page.mouse.click(187, 30)
    assert panel_is(page, False) and focus_is(page, pill), seen(page)

    click_at(page, pill)
    assert panel_is(page, True), seen(page)
    page.keyboard.press("Escape")
    assert panel_is(page, False) and focus_is(page, pill), seen(page)

    click_at(page, pill)
    assert panel_is(page, True), seen(page)
    page.locator("[data-trail-close]").click()
    assert panel_is(page, False) and focus_is(page, pill), seen(page)

    click_at(page, pill)
    assert panel_is(page, True), seen(page)
    page.locator("dialog[data-trail] a[href='#%s']" % ids[7]).click()
    assert panel_is(page, False), seen(page)
    assert shows_section(page, ids[7]), seen(page)
    # this time the reader has gone to a section, and the focus is not pulled back to the pill
    page.evaluate(AFTER_CLOSE)
    assert page.evaluate("document.activeElement !== document.querySelector('[data-pill]')"), seen(page)


# Comes back once the panel's "close" has been dealt with (the browser announces it a moment after closing).
AFTER_CLOSE = "() => new Promise(done => setTimeout(done, 60))"


@suite.test("a section chosen in the panel takes the keyboard's place with it: the next Tab carries on from that section",
            path="whitepaper/")
def _(page):
    ids = page.evaluate(SECTION_IDS)
    ring = ".trail-btn"
    # Where the focus is: in the header? at or after the start of this section? inside the page's main part?
    place = """id => {
      const at = document.activeElement, section = document.getElementById(id);
      return [!!at.closest('[data-header]'), !!(section.compareDocumentPosition(at) & Node.DOCUMENT_POSITION_FOLLOWING),
              !!at.closest('main'), at.tagName + '.' + at.className];
    }"""
    page.locator(ring).focus()
    page.keyboard.press("Enter")
    assert panel_is(page, True), seen(page)
    page.locator("dialog[data-trail] a[href='#%s']" % ids[5]).focus()
    page.keyboard.press("Enter")
    assert panel_is(page, False), seen(page)
    assert holds(page, "id => location.hash === '#' + id", ids[5]), page.url
    assert shows_section(page, ids[5]), seen(page)
    page.evaluate(AFTER_CLOSE)
    assert page.evaluate("document.activeElement !== document.querySelector('.trail-btn')"), seen(page)
    page.keyboard.press("Tab")
    assert page.evaluate(place, ids[5])[:3] == [False, True, True], page.evaluate(place, ids[5])
    # the same when the panel was opened and the section chosen with the pointer
    scroll_to(page, page.evaluate(AT_LINE, [ids[1], 6]), settle=60)
    click_at(page, ring)
    assert panel_is(page, True), seen(page)
    page.locator("dialog[data-trail] a[href='#%s']" % ids[6]).click()
    assert panel_is(page, False), seen(page)
    assert shows_section(page, ids[6]), seen(page)
    page.evaluate(AFTER_CLOSE)
    assert page.evaluate("document.activeElement !== document.querySelector('.trail-btn')"), seen(page)
    page.keyboard.press("Tab")
    assert page.evaluate(place, ids[6])[:3] == [False, True, True], page.evaluate(place, ids[6])
    # closing without choosing a section still hands the focus back to the ring
    click_at(page, ring)
    assert panel_is(page, True), seen(page)
    page.keyboard.press("Escape")
    assert panel_is(page, False) and focus_is(page, ring), seen(page)


@suite.test("the panel opens, clears and closes from the keyboard alone",
            storage={"alp:route": '["home","theplan"]'})
def _(page):
    page.locator(".trail-btn").focus()
    page.keyboard.press("Enter")
    assert panel_is(page, True), seen(page)
    assert page.evaluate("document.querySelector('dialog[data-trail]').contains(document.activeElement)"), seen(page)
    page.locator("[data-route-reset]").focus()
    page.keyboard.press("Enter")
    assert route_shows(page, ["home"], "home"), seen(page)
    assert panel_is(page, True) and focus_is(page, "[data-route-reset]"), seen(page)
    page.keyboard.press("Escape")
    assert panel_is(page, False) and focus_is(page, ".trail-btn"), seen(page)
    page.keyboard.press("Space")
    assert panel_is(page, True), seen(page)
    page.keyboard.press("Escape")
    assert panel_is(page, False) and focus_is(page, ".trail-btn"), seen(page)


@suite.test("focus goes back to the button that opened the panel even if the browser never focused it")
def _(page):
    # a click made by script opens the panel without giving the button the focus, as a tap does in some browsers
    assert page.evaluate("document.activeElement === document.body")
    page.evaluate("document.querySelector('.trail-btn').click()")
    assert panel_is(page, True), seen(page)
    page.keyboard.press("Escape")
    assert panel_is(page, False) and focus_is(page, ".trail-btn"), seen(page)


# ---------- the house rules ----------

@suite.test("no scroll listener is ever registered; this module asks for no timers and stores only the route, through core",
            path="whitepaper/")
def _(page):
    page.context.add_init_script(RECORD_CALLS)
    page.reload(wait_until="load")
    assert progress_is(page, "0"), seen(page)
    span = scroll_span(page)
    for share in (0.3, 0.6, 1, 0.5):                             # use every part once
        scroll_to(page, span * share, settle=60)
    assert progress_near(page, 0.5), seen(page)
    click_at(page, ".trail-btn")
    assert panel_is(page, True), seen(page)
    page.locator("[data-route-reset]").click()
    page.keyboard.press("Escape")
    assert panel_is(page, False), seen(page)
    page.set_viewport_size({"width": 900, "height": 700})
    assert holds(page, FOLLOWS_SCROLL), seen(page)

    calls = page.evaluate("window.__calls")
    listened = set(what[7:] for what, stack in calls if what.startswith("listen:"))
    assert "click" in listened and "storage" in listened, listened      # the recorder was in place in time
    assert "scroll" not in listened, [stack for what, stack in calls if what == "listen:scroll"]
    assert page.evaluate("window.onscroll === null && document.onscroll === null && document.body.onscroll === null")
    first, last, _code = module_in_bundle(page)
    mine = [(what, bundle_lines(stack)) for what, stack in calls
            if any(first <= line <= last for line in bundle_lines(stack))]
    asked = [what for what, lines in mine]
    assert "listen:storage" in asked, asked                      # this module's calls can be told apart
    assert [what for what in asked if not what.startswith(("listen:", "storage:"))] == [], asked    # no timers, no frame loop
    # what it keeps, it keeps under one name, and always through core's store (the first line of
    # the site script in the trail of calls is core's, above this module), never by its own hand
    kept = [(what, lines) for what, lines in mine if what.startswith("storage:")]
    assert kept, "this module's use of storage was not seen"
    assert all(what == "storage:alp:route" for what, lines in kept), kept
    assert all(lines[0] < first for what, lines in kept), kept


@suite.test("a page with none of the wayfinding parts still starts cleanly and measures progress", path="principles/")
def _(page):
    _first, _last, code = module_in_bundle(page)
    result = page.evaluate(STRIP_AND_RERUN, code)
    assert result == {"partsLeft": 0, "rulers": 1}, result      # the module ran to its last line on a bare page
    assert progress_is(page, "0"), seen(page)
    scroll_to(page, BOTTOM, settle=60)
    assert progress_is(page, "1"), seen(page)
    page.mouse.click(200, 200)                                   # a click with no panel, no buttons, no lists
    scroll_to(page, 0, settle=60)
    assert progress_is(page, "0"), seen(page)
    assert saved_route(page) == ["principles"]


@suite.test("with motion off the side rail, the ring and the bar change at once", reduced_motion=True)
def _(page):
    assert page.evaluate("document.documentElement.classList.contains('motion-off')")
    for part in (".rail", ".rail__tick", ".rail__label", "[data-progress]", "[data-route-ring]", ".route__dot",
                 ".trail__dot", ".route__next", ".route__next-arrow"):
        assert page.evaluate(IS_INSTANT, part), part
    scroll_to(page, page.evaluate(HEAD_BOTTOM) + 40, settle=60)
    assert holds(page, RAIL_ON, True), seen(page)
    assert page.evaluate("getComputedStyle(document.querySelector('.rail')).visibility") == "visible"
    assert page.evaluate("getComputedStyle(document.querySelector('.rail')).opacity") == "1"
    click_at(page, ".trail-btn")
    assert panel_is(page, True), seen(page)
    panel = page.evaluate("""() => {
      const panel = document.querySelector('.trail__panel');
      const box = panel.getBoundingClientRect();
      // the panel's frame is the dialog, which fills the window less any space kept for a scrollbar
      return [getComputedStyle(panel).animationName, Math.round(box.right),
              Math.round(document.querySelector('dialog[data-trail]').getBoundingClientRect().right)];
    }""")
    assert panel[0] == "none" and panel[1] == panel[2], panel   # in place at once, against the right edge
    page.keyboard.press("Escape")
    assert panel_is(page, False), seen(page)


@suite.test("phone: with motion off the pill and the panel appear in place", path="whitepaper/",
            width=375, height=812, mobile=True, reduced_motion=True)
def _(page):
    assert page.evaluate("document.documentElement.classList.contains('motion-off')")
    for part in (".toc a", ".toc__tick", ".toc__label", ".trail__sections a", ".trail__tick", ".trail__label"):
        assert page.evaluate(IS_INSTANT, part), part
    section = page.evaluate(SECTION_IDS)[2]
    scroll_to(page, page.evaluate(AT_LINE, [section, 6]), settle=60)
    assert holds(page, PILL_HIDDEN, False) and shows_section(page, section), seen(page)
    pill = page.evaluate("""() => {
      const style = getComputedStyle(document.querySelector('[data-pill]'));
      return [style.animationName, style.opacity];
    }""")
    assert pill == ["none", "1"], pill
    click_at(page, "[data-pill]")
    assert panel_is(page, True), seen(page)
    panel = page.evaluate("""() => {
      const panel = document.querySelector('.trail__panel');
      return [getComputedStyle(panel).animationName, Math.round(panel.getBoundingClientRect().bottom), document.documentElement.clientHeight];
    }""")
    assert panel[0] == "none" and panel[1] == panel[2], panel   # in place at once, on the bottom edge
    page.keyboard.press("Escape")
    assert panel_is(page, False) and focus_is(page, "[data-pill]"), seen(page)


# Every part of wayfinding that glides or slides in, with the way it is told to move.
MOVING_PARTS = (".progress__bar", ".rail", ".rail__tick", ".rail__label", ".toc a", ".toc__tick", ".toc__label",
                ".trail__sections a", ".trail__tick", ".trail__label", ".route__dot", ".trail__dot", ".route__next",
                ".route__next-arrow", "[data-route-ring]")


@suite.test("Pause Motion part way through a visit: from then on every wayfinding part changes at once")
def _(page):
    assert not page.evaluate("document.documentElement.classList.contains('motion-off')")
    parts = [part for part in MOVING_PARTS if page.locator(part).count()]
    assert len(parts) >= 9, parts                                # the home page has the rail, the route and the panel
    gliding = [part for part in parts if not page.evaluate(IS_INSTANT, part)]
    assert gliding == parts, (gliding, parts)                    # with motion on each of them does glide: the check below can fail
    assert page.evaluate("getComputedStyle(document.querySelector('[data-pill]')).animationName") == "pill-in"
    # What the Pause Motion button does. Where the motion module is not part of the site the
    # button does nothing, so the class it would set is set here: that class is all this module goes by.
    page.evaluate("""() => {
      document.querySelector('[data-motion-toggle]').click();
      if (!document.documentElement.classList.contains('motion-off')) {
        document.documentElement.classList.remove('anim');
        document.documentElement.classList.add('motion-off');
        document.dispatchEvent(new CustomEvent('alp:motion', {detail: {off: true}}));
      }
    }""")
    assert page.evaluate("document.documentElement.classList.contains('motion-off')")
    still_gliding = [part for part in parts if not page.evaluate(IS_INSTANT, part)]
    assert still_gliding == [], still_gliding
    assert page.evaluate("getComputedStyle(document.querySelector('[data-pill]')).animationName") == "none"
    scroll_to(page, page.evaluate(HEAD_BOTTOM) + 40, settle=60)
    assert holds(page, RAIL_ON, True), seen(page)
    assert page.evaluate("getComputedStyle(document.querySelector('.rail')).opacity") == "1"
    click_at(page, ".trail-btn")
    assert panel_is(page, True), seen(page)
    panel = page.evaluate("""() => [getComputedStyle(document.querySelector('.trail__panel')).animationName,
      getComputedStyle(document.querySelector('dialog[data-trail]'), '::backdrop').animationName]""")
    assert panel == ["none", "none"], panel


# ---------- the pill stays out of the way; the panel stays closed when the page comes back ----------

# Every section name on the page, put in the pill one at a time: [name, the name's own box is
# cut short, the pill's width, the most the pill may be]. The pill is shown for the measurement.
PILL_FITS = """() => {
  const pill = document.querySelector('[data-pill]');
  const part = document.querySelector('[data-pill-section]');
  pill.hidden = false;
  const most = parseFloat(getComputedStyle(pill).maxWidth);
  const out = Array.from(document.querySelectorAll('[data-section][id]')).map(s => {
    part.textContent = s.getAttribute('data-title') || '';
    return [part.textContent, part.scrollWidth > part.clientWidth + 0.5, pill.getBoundingClientRect().width, most];
  });
  part.textContent = '';
  return out;
}"""


@suite.test("phone: the pill shows each section name whole unless the pill has reached the window's width",
            path="theplan/", width=375, height=667, mobile=True)
def _(page):
    for path in ("", "principles/", "theplan/", "whitepaper/", "massie/"):
        go(page, path)
        rows = page.evaluate(PILL_FITS)
        assert rows, path
        cut = [row for row in rows if row[1] and row[2] < row[3] - 1]
        assert cut == [], (path, cut)


# Waits for the page to stop moving: two frames running with the window in the same place.
SETTLED = """() => new Promise(done => {
  let last = -1, same = 0, frames = 0;
  const step = () => {
    const y = window.scrollY;
    same = y === last ? same + 1 : 0;
    last = y;
    if (same >= 2 || ++frames > 90) { done(); } else { requestAnimationFrame(step); }
  };
  requestAnimationFrame(step);
})"""

# The focused element when the pill, as drawn, lies over it (null when it does not).
UNDER_PILL = """() => {
  const pill = document.querySelector('[data-pill]');
  const focus = document.activeElement;
  if (!pill || pill.hidden || !focus || focus === document.body || pill.contains(focus)) { return null; }
  if (parseFloat(getComputedStyle(pill).opacity) < 0.01) { return null; }
  const a = pill.getBoundingClientRect();
  const out = [];
  for (const b of focus.getClientRects()) {
    if (b.width && b.height && b.left < a.right && b.right > a.left && b.top < a.bottom && b.bottom > a.top) {
      out.push(focus.tagName + ' ' + (focus.textContent || '').trim().slice(0, 40) + ' @' + Math.round(b.top));
    }
  }
  return out.length ? out[0] : null;
}"""


@suite.test("phone: tabbing through the plan page, the pill never lies over the focused element",
            path="theplan/", width=375, height=667, mobile=True)
def _(page):
    covered, stops = [], 0
    page.locator("body").press("Tab")   # lets the page take the keyboard
    for _ in range(160):
        page.keyboard.press("Tab")
        page.evaluate(SETTLED)
        where = page.evaluate("""() => { const f = document.activeElement;
          return f && f.closest ? (f.closest('main') ? 'main' : f.closest('footer') ? 'footer' : 'other') : 'other'; }""")
        if where == "other":
            if stops:
                break
            continue
        stops += 1
        hit = page.evaluate(UNDER_PILL)
        if hit:
            covered.append(hit)
    assert stops > 20, stops
    assert covered == [], covered


@suite.test("phone: the pill steps aside while the sign-up form is on screen or being filled in, so a press on its button lands",
            width=375, height=667, mobile=True)
def _(page):
    button = ".form [data-join-next]"
    assert page.locator(button).count() == 1
    page.evaluate("""s => { window.__hits = 0;
      document.querySelector(s).addEventListener('click', () => { window.__hits += 1; }); }""", button)
    # mid-page, away from the form, the pill shows
    section = page.evaluate(SECTION_IDS)[1]
    scroll_to(page, page.evaluate(AT_LINE, [section, 6]), settle=60)
    assert not page.evaluate(FORM_ON_SCREEN) and holds(page, PILL_HIDDEN, False), seen(page)
    # the form's button at the window's foot, where the pill would sit: the pill has stepped aside
    page.evaluate("s => document.querySelector(s).scrollIntoView({block: 'end', behavior: 'instant'})", button)
    page.evaluate(SETTLED)
    assert holds(page, PILL_HIDDEN, True), seen(page)
    # someone filling in the form: a field has the keyboard, and the press reaches the button
    field = page.locator(".form input:visible").first
    field.focus()
    page.keyboard.type("A")
    assert holds(page, PILL_HIDDEN, True), seen(page)
    box = page.locator(button).bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
    page.mouse.up()
    assert page.evaluate("window.__hits") == 1, page.evaluate(
        "([x, y]) => document.elementFromPoint(x, y).outerHTML.slice(0, 80)", [x, y])


@suite.test("the panel left open when following a route link is closed when Back brings the page back")
def _(page):
    without_page_animation(page)
    click_at(page, ".trail-btn")
    assert panel_is(page, True), seen(page)
    page.evaluate("document.querySelector('dialog[data-trail] a[href*=\"theplan\"]').click()")
    assert holds(page, "() => document.documentElement.getAttribute('data-page') === 'theplan' && document.readyState === 'complete'",
                 timeout=10000), page.url
    holds(page, PAGE_ANIMATION_OVER)
    without_page_animation(page)
    assert back_to(page, "home"), "the Back button did not bring the home page back"
    assert panel_is(page, False), seen(page)


# The panel's entrance, held at its first frame: [animation name, how far it is shifted across and
# down as a share of its own width and height]. (The shift is read from the style: some browsers
# give an element's box before a paused animation's first frame is applied to it.)
PANEL_FIRST_FRAME = """() => {
  const panel = document.querySelector('.trail__panel');
  const moves = panel.getAnimations();
  const name = getComputedStyle(panel).animationName;
  if (!moves.length) { return [name, null, null]; }
  moves[0].pause();
  moves[0].currentTime = 0;
  const shift = new DOMMatrix(getComputedStyle(panel).transform);
  const across = shift.m41 / panel.offsetWidth, down = shift.m42 / panel.offsetHeight;
  moves[0].finish();
  return [name, Math.round(across * 100) / 100, Math.round(down * 100) / 100];
}"""


@suite.test("the panel enters by one animation at every width, rising on a phone and sliding in on a wide screen",
            path="whitepaper/", width=375, height=812)
def _(page):
    page.evaluate("document.querySelector('dialog[data-trail]').showModal()")
    phone = page.evaluate(PANEL_FIRST_FRAME)
    assert phone[1:] == [0, 1], phone                                         # starts one height down: below the window
    page.evaluate("document.querySelector('dialog[data-trail]').close()")
    page.set_viewport_size({"width": 1024, "height": 812})
    page.evaluate("document.querySelector('dialog[data-trail]').showModal()")
    wide = page.evaluate(PANEL_FIRST_FRAME)
    assert wide[1:] == [1, 0], wide                                           # starts one width across: beyond the right edge
    assert phone[0] == wide[0], (phone, wide)
    # crossing the width with the panel open does not play the entrance again
    page.set_viewport_size({"width": 375, "height": 812})
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
    running = page.evaluate("Array.from(document.querySelector('.trail__panel').getAnimations()).filter(a => a.playState === 'running').length")
    assert running == 0, running


if __name__ == "__main__":
    suite.main()
