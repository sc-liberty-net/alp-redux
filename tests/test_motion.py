"""Browser tests for the motion script: reveals, headline and paragraph effects, the path, the stack, the ticker, the hero ribbons and the Pause Motion button."""
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # python -I leaves this folder off the path
from harness import Suite, scroll_to, scroll_into_view  # noqa: E402

suite = Suite("motion")

PAGES = ["", "principles/", "theplan/", "whitepaper/", "massie/", "404.html"]
HEADLINE = "The New Home For The America First Movement."

# ---------------------------------------------------------------------------------------------
# Questions asked of the page. Each is a JavaScript function run inside the browser.
# ---------------------------------------------------------------------------------------------

# Everything that animates in and is still see-through, or still out of place. Pass true to look
# only at what is inside the window. An empty list means nothing is hidden.
STILL_HIDDEN = r"""(inViewOnly) => {
  const out = [];
  const name = (e) => e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + '.' + String(e.getAttribute('class') || '').trim().split(/\s+/).join('.');
  const skip = (e) => {
    if (!e.getClientRects().length) return true;            // not laid out at this width
    if (!inViewOnly) return false;
    const r = e.getBoundingClientRect();
    return r.bottom <= 0 || r.top >= innerHeight;
  };
  document.querySelectorAll('[data-reveal], [data-stagger] > *, [data-split]').forEach((e) => {
    if (skip(e)) return;
    const style = getComputedStyle(e);
    if (parseFloat(style.opacity) < 0.999 || style.visibility === 'hidden') out.push(name(e) + ' opacity ' + style.opacity);
  });
  document.querySelectorAll('[data-split] .w__i').forEach((e) => {
    if (skip(e)) return;
    const t = getComputedStyle(e).transform;
    if (t !== 'none' && t !== 'matrix(1, 0, 0, 1, 0, 0)') out.push('headline word out of place: ' + e.textContent);
  });
  return out;
}"""

# Reveals that have a place on the page and have not been marked as arrived.
WAITING = r"""() => Array.from(document.querySelectorAll('[data-reveal], [data-stagger], [data-split]'))
  .filter((e) => e.getClientRects().length && !e.classList.contains('is-in'))
  .map((e) => e.tagName.toLowerCase() + '.' + String(e.getAttribute('class') || '').trim().split(/\s+/).join('.'))"""

# The Pause Motion buttons as a visitor and a screen reader meet them.
TOGGLES = r"""() => Array.from(document.querySelectorAll('[data-motion-toggle]')).map((b) => ({
  pressed: b.getAttribute('aria-pressed'),
  label: b.getAttribute('aria-label'),
  tip: b.getAttribute('data-tip'),
  text: b.querySelector('[data-motion-label]') ? b.querySelector('[data-motion-label]').textContent : null
}))"""

ROOT_CLASSES = "document.documentElement.className.split(/\\s+/)"
MARQUEE_ANIMATION = "getComputedStyle(document.querySelector('[data-marquee]').firstElementChild).animationName"
UNLIT = "document.querySelectorAll('.rw:not(.is-lit)').length"

# What is painted on the hero canvas: how much, in which colours, and where. "deep" is the navy of
# the light theme's brand colour, "white" the near white the brand colour becomes in the dark theme.
FLAG = r"""() => {
  const c = document.querySelector('canvas[data-flag]');
  const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
  const out = { w: c.width, h: c.height, cssW: c.clientWidth, cssH: c.clientHeight, dpr: devicePixelRatio,
                painted: 0, deep: 0, white: 0, red: 0, maxAlpha: 0, sum: 0, left: 0, all: 0 };
  for (let p = 0; p < c.width * c.height; p += 7) {
    const i = p * 4;
    const a = d[i + 3];
    if (!a) continue;
    const r = d[i], g = d[i + 1], b = d[i + 2];
    out.painted += 1;
    out.all += a;
    if (p % c.width < c.width / 3) out.left += a;
    if (a > out.maxAlpha) out.maxAlpha = a;
    out.sum = (out.sum + (r * 3 + g * 5 + b * 7 + a * 11) * (p % 1013 + 1)) % 2147483647;
    if (a < 20) continue;                                   // too faint to tell its colour
    if (r < 25 && b - r > 40) out.deep += 1;
    else if (r > 225 && g > 225 && b > 225) out.white += 1;
    else if (r - b > 60 && r - g > 60) out.red += 1;
  }
  return out;
}"""

HAS_FLAG = "() => { const h = document.querySelector('.hero'); return !!h && h.classList.contains('has-flag'); }"
STRIPES = "getComputedStyle(document.querySelector('.hero'), '::before').content"

# Put in place before the page's own scripts run: notes every listener type, every repeating
# timer, every entrance animation, and (while counting is switched on) every frame asked for and
# every box measured.
RECORDER = r"""(() => {
  const rec = window.__rec = { listeners: [], scrollStacks: [], intervals: [], frames: [], rects: [], count: false, animations: [] };
  const add = EventTarget.prototype.addEventListener;
  EventTarget.prototype.addEventListener = function (type) {
    rec.listeners.push(String(type));
    if (String(type) === 'scroll') rec.scrollStacks.push(String(new Error().stack));
    return add.apply(this, arguments);
  };
  const every = window.setInterval;
  window.setInterval = function () {
    rec.intervals.push(String(new Error().stack));
    return every.apply(window, arguments);
  };
  const frame = window.requestAnimationFrame;
  window.requestAnimationFrame = function (callback) {
    if (rec.count) rec.frames.push(String(new Error().stack));
    return frame.call(window, callback);
  };
  const box = Element.prototype.getBoundingClientRect;
  Element.prototype.getBoundingClientRect = function () {
    if (rec.count) rec.rects.push(String(new Error().stack));
    return box.call(this);
  };
  rec.entered = [];
  add.call(document, 'animationstart', (event) => {
    rec.animations.push(event.animationName);
    const e = event.target;
    rec.entered.push({ name: event.animationName, lead: !!(e.closest && e.closest('.hero, .page-head')),
                       who: e.tagName.toLowerCase() + '.' + String(e.getAttribute('class') || '') + (event.pseudoElement || '') });
  }, true);
})();"""

ENTRANCES = ("reveal-up", "reveal-left", "reveal-right", "reveal-scale", "reveal-fade", "word-up")


# ---------------------------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------------------------

def when(question, test):
    """A page function that asks `question` and applies `test` to its answer. Inside `test` the
    answer is called s, and the value handed to becomes_true is called was (the question is handed
    it too, for the few questions that take a selector)."""
    return "(was) => { const s = (" + question + ")(was); return " + test + "; }"


def rendered(page, frames=3):
    """Wait until the browser has drawn a few frames and told its observers what they saw. Headless
    Chromium can spend most of a second on its first frame, so a short fixed pause proves nothing:
    a test that expects the script to have left something alone must first let the script act."""
    page.evaluate("""(frames) => new Promise((done) => {
      const tick = () => { frames -= 1; if (frames > 0) { requestAnimationFrame(tick); } else { setTimeout(done, 0); } };
      requestAnimationFrame(tick);
    })""", frames)


def becomes_true(page, js, arg=None, timeout=6000):
    """Wait for a page expression to turn true. False if it never does, so the caller can assert."""
    try:
        page.wait_for_function(js, arg=arg, timeout=timeout)
        return True
    except Exception:
        return False


def settle_until(page, js, arg=None, timeout=8000, step=150):
    """Ask the page for a list again and again until it is empty; hand back what is left at the end."""
    left = page.evaluate(js, arg)
    waited = 0
    while left and waited < timeout:
        page.wait_for_timeout(step)
        waited += step
        left = page.evaluate(js, arg)
    return left


def settled_box(page, question, arg, tries=30):
    """The answer to a page question about a box (it must give left and top) once that box has stopped moving."""
    last = page.evaluate(question, arg)
    for _ in range(tries):
        rendered(page, 4)
        now = page.evaluate(question, arg)
        if now["left"] == last["left"] and now["top"] == last["top"]:
            return now
        last = now
    return last


def hidden_after_settling(page, in_view=False):
    """What is still hidden once entrances have had time to finish (an empty list when all is well)."""
    return settle_until(page, STILL_HIDDEN, in_view)[:8]


def hidden_now(page):
    """What is hidden anywhere on the page at this instant, with no waiting."""
    return page.evaluate(STILL_HIDDEN, False)[:8]


def hidden_soon(page, frames=6):
    """What is still hidden a few frames after Pause Motion is pressed. The motion-off rule shortens
    every transition to almost nothing instead of removing it, and Firefox takes a frame or two to
    carry such a change out, so the instant after the press is one or two frames too early to look."""
    rendered(page, frames)
    return hidden_now(page)


def classes(page):
    return page.evaluate(ROOT_CLASSES)


def scroll_through(page, share=0.7, settle=90):
    """Read down the whole page a part of a window at a time, then stop at the very end."""
    y = 0
    while True:
        total, height = page.evaluate("[document.documentElement.scrollHeight, window.innerHeight]")
        if y >= total - height:
            break
        scroll_to(page, y, settle=settle)
        y += int(height * share)
    scroll_to(page, total, settle=settle * 2)


def serve_changed(page, change):
    """Load this page again with its HTML passed through `change` first: a stand-in for markup
    the pages do not have today (a link in the ticker, a glossary button in a lit paragraph)."""
    html = page.evaluate("fetch(location.href).then(r => r.text())")
    changed = change(html)
    assert changed != html, "the fixture did not change the page"
    page.route(page.url, lambda route: route.fulfill(status=200, content_type="text/html; charset=utf-8", body=changed))
    page.reload(wait_until="load")
    page.wait_for_timeout(300)


def motion_lines(page):
    """First and last line of the motion script inside the built bundle, to read stack traces by."""
    source = page.evaluate("fetch(document.querySelector('script[src*=\"site.js\"]').src).then(r => r.text())")
    lines = source.split("\n")
    marks = [n for n, line in enumerate(lines, 1) if re.match(r"^/\* \d\d-[\w-]+\.js \*/\s*$", line)]
    start = next(n for n in marks if "50-motion.js" in lines[n - 1])
    later = [n for n in marks if n > start]
    return start, (later[0] - 1 if later else len(lines))


def from_motion(stacks, lines):
    """The stack traces that pass through the motion script."""
    first, last = lines
    mine = []
    for stack in stacks:
        numbers = [int(n) for n in re.findall(r"site\.js[^:\s]*:(\d+):\d+", stack)]
        if any(first <= n <= last for n in numbers):
            mine.append(stack)
    return mine


def start_counting(page):
    page.evaluate("() => { const r = window.__rec; r.frames = []; r.rects = []; r.count = true; }")


def stop_counting(page, lines):
    """What the motion script did since counting began: frames it asked for, boxes it measured."""
    seen = page.evaluate("() => { const r = window.__rec; r.count = false; return { frames: r.frames, rects: r.rects }; }")
    return {"frames": len(from_motion(seen["frames"], lines)), "rects": len(from_motion(seen["rects"], lines))}


def activity(page, lines, ms=500):
    """What the motion script does in a stretch of time during which the test touches nothing."""
    start_counting(page)
    page.wait_for_timeout(ms)
    return stop_counting(page, lines)


def frames_asked(page, lines, ms=500):
    """How many animation frames the motion script asks for in a stretch of time."""
    return activity(page, lines, ms)["frames"]


def turning(page, lines, tries=10):
    """True once the motion script is asking for frames steadily. A browser that shares a busy
    computer can take a second to tell an observer what came into view, so this looks more than once."""
    for _ in range(tries):
        if frames_asked(page, lines) > 5:
            return True
    return False


def record_and_reload(page):
    page.add_init_script(RECORDER)
    page.reload(wait_until="load")
    page.wait_for_timeout(300)


def press_toggle(page):
    """Press the first Pause Motion button the way a script-driven click does, without scrolling to it."""
    page.evaluate("document.querySelector('[data-motion-toggle]').click()")


# ---------------------------------------------------------------------------------------------
# Starting up
# ---------------------------------------------------------------------------------------------

@suite.test("motion on: the script reports ready, keeps anim, and plays the entrances")
def _(page):
    record_and_reload(page)
    assert page.evaluate("window.ALP_READY") is True
    now = classes(page)
    assert "anim" in now and "motion-off" not in now, now
    assert becomes_true(page, "() => window.__rec.entered.some((a) => a.name === 'reveal-up' && a.who.startsWith('h1.hero__title'))"), \
        page.evaluate("window.__rec.entered")
    for button in page.evaluate(TOGGLES):
        assert button["pressed"] is None and button["label"] == "Pause Motion", button
    hidden = hidden_after_settling(page, in_view=True)
    assert hidden == [], hidden


@suite.test("reduced motion: nothing is hidden, nothing waits for a scroll, nothing plays", reduced_motion=True)
def _(page):
    record_and_reload(page)
    now = classes(page)
    assert "motion-off" in now and "anim" not in now, now
    assert page.evaluate("window.ALP_READY") is True
    assert page.evaluate("scrollY") == 0
    opacities = page.evaluate("Array.from(document.querySelectorAll('[data-reveal]')).map(e => getComputedStyle(e).opacity)")
    assert len(opacities) > 5 and all(o == "1" for o in opacities), opacities
    hidden = hidden_now(page)
    assert hidden == [], hidden
    assert page.evaluate(WAITING) == []
    assert page.evaluate(UNLIT) == 0 and page.evaluate("document.querySelectorAll('.rw').length") > 20
    buttons = page.evaluate(TOGGLES)
    assert len(buttons) == 2, buttons
    for button in buttons:
        assert button["label"] == "Play Motion" and button["pressed"] is None, button
    assert buttons[0]["tip"] == "Play Motion" and buttons[1]["text"] == "Play Motion", buttons
    page.wait_for_timeout(400)
    played = page.evaluate("window.__rec.animations")
    assert not [name for name in played if name in ENTRANCES or name == "marquee"], played
    assert page.evaluate(MARQUEE_ANIMATION) == "none"


@suite.test("reduced motion: no frame loop runs, with the hero and the lit paragraph on screen", reduced_motion=True)
def _(page):
    record_and_reload(page)
    lines = motion_lines(page)
    assert becomes_true(page, HAS_FLAG)
    assert frames_asked(page, lines) == 0
    scroll_into_view(page, "[data-read]")
    assert frames_asked(page, lines) == 0


@suite.test("a saved Pause wins without the system asking for less motion", storage={"alp:motion": "off"})
def _(page):
    now = classes(page)
    assert "motion-off" in now and "anim" not in now, now
    hidden = hidden_now(page)
    assert hidden == [], hidden
    for button in page.evaluate(TOGGLES):
        assert button["label"] == "Play Motion" and button["pressed"] is None, button
    assert becomes_true(page, HAS_FLAG)


@suite.test("a saved Play wins over the system's reduced motion setting", reduced_motion=True, storage={"alp:motion": "on"})
def _(page):
    now = classes(page)
    assert "anim" in now and "motion-off" not in now, now
    for button in page.evaluate(TOGGLES):
        assert button["label"] == "Pause Motion" and button["pressed"] is None, button
    assert becomes_true(page, HAS_FLAG)
    first = page.evaluate(FLAG)["sum"]
    assert becomes_true(page, when(FLAG, "s.sum !== was"), first), "the ribbons are not moving"


@suite.test("a fault while starting takes anim away, says so, and hides nothing", allow_errors=True)
def _(page):
    said = []
    page.on("console", lambda m: said.append(m.text))
    page.add_init_script("window.ResizeObserver = function () { throw new Error('test fault'); };")
    page.reload(wait_until="load")
    page.wait_for_timeout(300)
    state = page.evaluate("({ready: window.ALP_READY === true, cls: document.documentElement.className.split(/\\s+/)})")
    assert state["ready"] is False and "anim" not in state["cls"], state
    assert any("motion stopped after a fault" in line for line in said), said
    hidden = hidden_now(page)
    assert hidden == [], hidden


@suite.test("a browser without observers gets the plain page with nothing hidden", allow_errors=True)
def _(page):
    said = []
    page.on("console", lambda m: said.append(m.text))
    page.add_init_script("delete window.IntersectionObserver; delete window.ResizeObserver;")
    page.reload(wait_until="load")
    page.wait_for_timeout(300)
    assert page.evaluate("'IntersectionObserver' in window") is False
    assert "anim" not in classes(page)
    assert not any("motion stopped" in line or "50-motion.js failed" in line for line in said), said
    hidden = hidden_now(page)
    assert hidden == [], hidden


@suite.test("the page with almost no hooks starts cleanly and its button still works", path="404.html")
def _(page):
    assert page.evaluate("window.ALP_READY") is True
    assert "anim" in classes(page)
    assert len(page.evaluate(TOGGLES)) >= 1
    press_toggle(page)
    assert "motion-off" in classes(page)
    assert all(b["label"] == "Play Motion" and b["pressed"] is None for b in page.evaluate(TOGGLES))


# Notes every value the class list of <html> takes, from before the page's own scripts run.
CLASS_HISTORY = r"""(() => {
  window.__classes = [];
  new MutationObserver((changes) => changes.forEach((change) => {
    if (change.target === document.documentElement) { window.__classes.push(document.documentElement.className); }
  })).observe(document, { attributes: true, attributeFilter: ['class'], subtree: true });   // <html> itself does not exist yet
})();"""


@suite.test("a script that starts after the page head gave up waiting brings motion back whole and hides nothing")
def _(page):
    def late(route):
        time.sleep(3.2)                                                    # the page head waits two and a half seconds
        route.fallback()

    page.add_init_script(RECORDER)
    page.add_init_script(CLASS_HISTORY)
    page.route("**/assets/site.js*", late)
    page.reload(wait_until="load")
    assert becomes_true(page, "() => window.ALP_READY === true")
    history = [names.split() for names in page.evaluate("window.__classes")]
    given_up = [n for n, names in enumerate(history) if "anim" not in names and "motion-off" not in names and "js" in names]
    assert given_up, ("the page head never took anim away, so this was not a late start", history)
    assert "anim" in history[-1] and "motion-off" not in history[-1], history
    assert not any("motion-off" in names for names in history), history    # it was never mistaken for a visitor who wants less motion

    assert page.evaluate(TOGGLES) == PLAYING, page.evaluate(TOGGLES)
    assert page.evaluate("scrollY") == 0 and page.evaluate(WAITING) == []  # nothing waits to animate in: it was all on show already
    hidden = hidden_now(page)
    assert hidden == [], hidden
    assert page.evaluate(UNLIT) == 0
    assert becomes_true(page, "() => " + MARQUEE_ANIMATION + " === 'marquee'"), page.evaluate(MARQUEE_ANIMATION)
    assert becomes_true(page, HAS_FLAG)
    first = page.evaluate(FLAG)["sum"]
    assert becomes_true(page, when(FLAG, "s.sum !== was"), first), "the ribbons are not moving"
    page.wait_for_timeout(300)
    hidden = hidden_now(page)
    assert hidden == [], hidden
    # reveal-fade is left out: while the script was awaited the hero's still stripes faded in, as they are meant to
    entered = page.evaluate("window.__rec.entered")
    played = [a for a in entered if a["name"] in ENTRANCES and a["name"] != "reveal-fade" and not a["lead"]]
    assert not played, played                                              # what was already on show did not make an entrance
    lead = [a["who"] for a in entered if a["lead"] and a["name"] in ENTRANCES]
    assert len(lead) == len(set(lead)), lead                               # the top of the page made its entrance once


# ---------------------------------------------------------------------------------------------
# Reveals
# ---------------------------------------------------------------------------------------------

@suite.test("a reveal far down the page is hidden until it is scrolled to, then shown")
def _(page):
    target = ".join__title[data-reveal]"
    before = page.evaluate("""s => {
      const e = document.querySelector(s);
      return { top: e.getBoundingClientRect().top, win: innerHeight, opacity: getComputedStyle(e).opacity, arrived: e.classList.contains('is-in') };
    }""", target)
    assert before["top"] > before["win"] * 2, before
    assert before["opacity"] == "0" and before["arrived"] is False, before
    scroll_into_view(page, target)
    assert becomes_true(page, "s => document.querySelector(s).classList.contains('is-in')", target), "never marked as arrived"
    assert becomes_true(page, "s => getComputedStyle(document.querySelector(s)).opacity === '1'", target), "never became solid"
    assert becomes_true(page, "s => getComputedStyle(document.querySelector(s)).transform === 'none'", target), \
        page.evaluate("s => getComputedStyle(document.querySelector(s)).transform", target)   # the entrance has let go of it


def every_page(path, width, height, mobile):
    title = "nothing is left hidden after reading down %s at %d wide" % (path or "the home page", width)

    @suite.test(title, path=path, width=width, height=height, mobile=mobile)
    def _(page):
        assert page.evaluate("window.ALP_READY") is True
        scroll_through(page)
        hidden = hidden_after_settling(page)
        assert hidden == [], hidden
        assert page.evaluate(WAITING) == []
        assert page.evaluate(UNLIT) == 0


for _path in PAGES:
    every_page(_path, 1280, 800, False)
    every_page(_path, 375, 812, True)


ABOVE_AND_BELOW = r"""() => {
  const all = Array.from(document.querySelectorAll('[data-reveal], [data-stagger], [data-split]')).filter((e) => e.getClientRects().length);
  const above = all.filter((e) => e.getBoundingClientRect().bottom < 0);
  const below = all.filter((e) => e.getBoundingClientRect().top > innerHeight * 1.25);
  return {
    y: scrollY,
    above: above.length,
    aboveWaiting: above.filter((e) => !e.classList.contains('is-in')).length,
    below: below.length,
    belowArrived: below.filter((e) => e.classList.contains('is-in')).length
  };
}"""


def check_loaded_part_way(page):
    assert becomes_true(page, "() => scrollY > 1500"), page.evaluate("scrollY")
    assert becomes_true(page, when(ABOVE_AND_BELOW, "s.above > 5 && s.aboveWaiting === 0")), page.evaluate(ABOVE_AND_BELOW)
    state = page.evaluate(ABOVE_AND_BELOW)
    assert state["below"] >= 1 and state["belowArrived"] == 0, state      # what has not been reached still waits
    scroll_to(page, 0)
    hidden = hidden_after_settling(page, in_view=True)
    assert hidden == [], hidden


@suite.test("a page opened at a section far down has everything above it already revealed", path="#massie")
def _(page):
    check_loaded_part_way(page)


# The site scrolls smoothly, so a browser may glide to a section and see everything on the way.
# Others jump there in one step. This makes the jump one step everywhere, which is the hard case:
# what was passed over was never inside the window at all.
ONE_STEP = """(() => {
  const sheet = new CSSStyleSheet();
  sheet.replaceSync('html { scroll-behavior: auto !important; }');
  document.adoptedStyleSheets = [sheet];
})();"""


@suite.test("a page opened at a section far down in one jump has everything above it already revealed", path="principles/")
def _(page):
    page.add_init_script(ONE_STEP)
    page.goto(page.alp_base + "#massie", wait_until="load")                # a fresh page, opened at the section
    assert page.evaluate("getComputedStyle(document.documentElement).scrollBehavior") == "auto"
    check_loaded_part_way(page)


@suite.test("a jump to a section far down the same page reveals everything it passed over")
def _(page):
    rendered(page)
    assert page.evaluate("scrollY") == 0 and len(page.evaluate(WAITING)) > 5
    page.evaluate(ONE_STEP)
    page.evaluate("location.hash = 'massie'")
    check_loaded_part_way(page)


@suite.test("a page reloaded while scrolled far down has everything above it already revealed")
def _(page):
    scroll_to(page, 3000)
    page.reload(wait_until="load")
    check_loaded_part_way(page)


@suite.test("something taller than the window still arrives", path="theplan/", height=500)
def _(page):
    found = page.evaluate("""() => {
      const e = Array.from(document.querySelectorAll('[data-reveal]')).find((x) => {
        const r = x.getBoundingClientRect();
        return r.height > innerHeight * 1.1 && r.top > innerHeight;
      });
      if (!e) return null;
      e.setAttribute('data-test-tall', '');
      const r = e.getBoundingClientRect();
      return { top: r.top + scrollY, height: r.height, win: innerHeight, opacity: getComputedStyle(e).opacity, arrived: e.classList.contains('is-in') };
    }""")
    assert found, "expected a reveal taller than this short window"
    assert found["opacity"] == "0" and found["arrived"] is False, found
    scroll_to(page, found["top"] - found["win"] * 0.7)       # only its top third can be in the window
    assert becomes_true(page, "() => document.querySelector('[data-test-tall]').classList.contains('is-in')"), "never marked as arrived"
    assert becomes_true(page, "() => getComputedStyle(document.querySelector('[data-test-tall]')).opacity === '1'"), "never became solid"


def with_foot_note(html):
    return html.replace("</body>", '<p data-reveal id="fixture-foot" style="margin:0">A Last Line</p></body>', 1)


@suite.test("something short at the very foot of the page still arrives, though it can never climb the window")
def _(page):
    serve_changed(page, with_foot_note)
    where = """() => {
      const r = document.querySelector('#fixture-foot').getBoundingClientRect();
      return { top: r.top, bottom: r.bottom, win: innerHeight, atEnd: scrollY + innerHeight >= document.documentElement.scrollHeight - 1 };
    }"""
    for _ in range(5):                                                     # a page can grow a little as its last parts settle
        scroll_to(page, 10000000)
        if page.evaluate(where)["atEnd"]:
            break
    foot = page.evaluate(where)
    assert foot["atEnd"] and foot["bottom"] <= foot["win"] + 1, foot
    assert foot["top"] > foot["win"] * 0.92, foot                          # all of it sits in the bottom strip that does not count as "in view"
    assert becomes_true(page, "() => document.querySelector('#fixture-foot').classList.contains('is-in')"), "never marked as arrived"
    assert becomes_true(page, "() => getComputedStyle(document.querySelector('#fixture-foot')).opacity === '1'"), "never became solid"


@suite.test("keyboard focus reveals what holds it, without waiting for a scroll")
def _(page):
    result = page.evaluate("""() => {
      const link = Array.from(document.querySelectorAll('[data-reveal]:not(.is-in) a[href]'))
        .find((e) => e.getClientRects().length && e.getBoundingClientRect().top > innerHeight * 1.4);
      if (!link) return null;
      const host = link.closest('[data-reveal]');
      const before = { arrived: host.classList.contains('is-in'), opacity: getComputedStyle(host).opacity };
      link.focus({ preventScroll: true });
      host.setAttribute('data-test-host', '');
      return { before: before, focused: document.activeElement === link, y: scrollY, after: host.classList.contains('is-in') };
    }""")
    assert result, "expected a link inside a reveal that has not arrived yet"
    assert result == {"before": {"arrived": False, "opacity": "0"}, "focused": True, "y": 0, "after": True}, result
    assert becomes_true(page, "() => getComputedStyle(document.querySelector('[data-test-host]')).opacity === '1'")


@suite.test("print shows everything: arrived, not arrived, or part-way through its entrance", engines=("chromium",))
def _(page):
    waiting = "Array.from(document.querySelectorAll('[data-reveal]:not(.is-in)')).map(e => getComputedStyle(e).opacity)"
    entering = ("document.getAnimations().filter(a => /^(reveal-|word-up)/.test(a.animationName || '') && a.playState === 'running')"
                ".map(a => a.animationName + ' on ' + String(a.effect.target.className) + (a.effect.pseudoElement || ''))")
    scroll_into_view(page, ".statement__text", settle=0)                  # some entrances have only just begun
    assert becomes_true(page, "q => eval(q).some(name => !name.includes('::'))", entering), "expected an entrance to be under way"
    # The same elements are looked at on paper: an observer may still mark one as arrived in between.
    before = page.evaluate("Array.from(document.querySelectorAll('[data-reveal]:not(.is-in)'))"
                           ".map(e => { e.setAttribute('data-test-waiting', ''); return getComputedStyle(e).opacity; })")
    assert len(before) > 3 and all(o == "0" for o in before), before
    page.emulate_media(media="print")
    assert page.evaluate("matchMedia('print').matches") is True
    assert page.evaluate(entering) == [], page.evaluate(entering)
    on_paper = page.evaluate("Array.from(document.querySelectorAll('[data-test-waiting]')).map(e => getComputedStyle(e).opacity)")
    assert len(on_paper) == len(before) and all(o == "1" for o in on_paper), on_paper
    hidden = hidden_now(page)
    assert hidden == [], hidden
    faint = "Array.from(document.querySelectorAll('.rw')).filter(w => getComputedStyle(w).opacity !== '1').length"
    assert page.evaluate("document.querySelectorAll('.rw:not(.is-lit)').length") > 3    # words not read yet: faint on a screen
    assert page.evaluate(faint) == 0, page.evaluate(faint)
    page.emulate_media(media="screen")
    assert all(o == "0" for o in page.evaluate(waiting))
    assert becomes_true(page, "q => eval(q) > 3", faint), page.evaluate(faint)   # back on a screen they fade down again


# ---------------------------------------------------------------------------------------------
# Headlines and the paragraph that lights up
# ---------------------------------------------------------------------------------------------

SPLIT = r"""async () => {
  const raw = new DOMParser().parseFromString(await (await fetch(location.href)).text(), 'text/html');
  const was = Array.from(raw.querySelectorAll('[data-split]'));
  const wordsOf = (text) => text.split(/[ \t\n\r\f]+/).filter(Boolean);
  return Array.from(document.querySelectorAll('[data-split]')).map((h, n) => {
    const masks = Array.from(h.querySelectorAll('.w'));
    return {
      text: h.textContent,
      rawText: was[n].textContent,
      rawWords: wordsOf(was[n].textContent),
      words: masks.map((w) => w.textContent),
      shape: masks.every((w) => w.childNodes.length === 1 && w.firstChild.nodeType === 1 && w.firstChild.className === 'w__i' && w.firstChild.children.length === 0),
      order: masks.map((w) => w.firstChild.style.getPropertyValue('--i').trim()),
      loose: Array.from(h.querySelectorAll('*')).concat([h]).reduce((count, e) => count + Array.from(e.childNodes)
        .filter((c) => c.nodeType === 3 && /[^ \t\n\r\f]/.test(c.nodeValue) && !e.classList.contains('w__i')).length, 0),
      ems: Array.from(h.querySelectorAll('em')).map((e) => ({ text: e.textContent, words: Array.from(e.querySelectorAll('.w')).map((w) => w.textContent) })),
      rawEms: Array.from(was[n].querySelectorAll('em')).map((e) => ({ text: e.textContent, words: wordsOf(e.textContent) })),
      split: h.classList.contains('is-split')
    };
  });
}"""


@suite.test("the headline at the top of each page is left whole and reads exactly as before")
def _(page):
    for path in PAGES[:5]:
        if path:
            page.goto(page.alp_base + path, wait_until="load")
            page.wait_for_timeout(200)
        heads = page.evaluate(SPLIT)
        assert len(heads) == 1, (path, heads)
        head = heads[0]
        assert head["text"] == head["rawText"], (path, head["text"], head["rawText"])
        assert head["split"] is False and head["words"] == [], (path, head)   # its entrance is the stylesheet's alone
        assert becomes_true(page, "() => document.querySelector('[data-split]').classList.contains('is-in')"), path


LOWER_SPLIT = '<h2 class="section-title" data-split>The New Home For The <em>America First</em> Movement.</h2>'


@suite.test("a split headline further down reads exactly as before, word by word, with its emphasis kept")
def _(page):
    serve_changed(page, lambda html: html.replace('<h2 class="section-title" data-reveal>', LOWER_SPLIT + '<h2 class="section-title" data-reveal>', 1))
    heads = page.evaluate(SPLIT)
    assert len(heads) == 2 and heads[0]["split"] is False, heads
    head = heads[1]
    assert head["text"] == head["rawText"] == HEADLINE, (head["text"], head["rawText"])
    assert head["split"] is True
    assert head["words"] == head["rawWords"] and len(head["words"]) >= 3, head["words"]
    assert head["shape"] is True and head["loose"] == 0, head
    assert head["order"] == [str(n) for n in range(len(head["words"]))], head["order"]
    assert head["ems"] == head["rawEms"] == [{"text": "America First", "words": ["America", "First"]}], head["ems"]
    assert page.evaluate("document.querySelectorAll('[data-split]')[1].classList.contains('is-in')") is False
    scroll_into_view(page, "[data-split].section-title")
    assert becomes_true(page, "() => document.querySelectorAll('[data-split]')[1].classList.contains('is-in')")
    hidden = hidden_after_settling(page, in_view=True)
    assert hidden == [], hidden


READ = r"""() => {
  const p = document.querySelector('[data-read]');
  const words = Array.from(p.querySelectorAll('.rw'));
  const lit = words.map((w) => w.classList.contains('is-lit'));
  const r = p.getBoundingClientRect();
  const share = Math.min(1, Math.max(0, (innerHeight * 0.85 - r.top) / (innerHeight * 0.4 + r.height)));
  const firstDark = lit.indexOf(false);
  return {
    total: words.length,
    lit: lit.filter(Boolean).length,
    inOrder: firstDark === -1 || lit.slice(firstDark).every((x) => !x),
    expected: Math.round(share * words.length),
    top: r.top + scrollY, height: r.height, win: innerHeight,
    split: p.classList.contains('is-split')
  };
}"""

READ_TEXT = r"""async () => {
  const raw = new DOMParser().parseFromString(await (await fetch(location.href)).text(), 'text/html');
  const live = document.querySelector('[data-read]');
  const was = raw.querySelector('[data-read]');
  const attrs = (e) => Object.fromEntries(Array.from(e.attributes).map((a) => [a.name, a.value]));
  const pick = (scope, sel) => { const e = scope.querySelector(sel); return e ? { tag: e.tagName, attrs: attrs(e), text: e.textContent } : null; };
  const wordsOf = (text) => text.split(/[ \t\n\r\f]+/).filter(Boolean);
  const loose = Array.from(live.querySelectorAll('*')).concat([live]).reduce((count, e) => count + Array.from(e.childNodes)
    .filter((c) => c.nodeType === 3 && /[^ \t\n\r\f]/.test(c.nodeValue) && !e.classList.contains('rw')).length, 0);
  return {
    text: live.textContent, rawText: was.textContent,
    words: Array.from(live.querySelectorAll('.rw')).map((w) => w.textContent), rawWords: wordsOf(was.textContent),
    loose: loose,
    strong: pick(live, 'strong'), rawStrong: pick(was, 'strong'),
    link: pick(live, '[data-fixture="link"]'), rawLink: pick(was, '[data-fixture="link"]'),
    term: pick(live, '[data-fixture="term"]'), rawTerm: pick(was, '[data-fixture="term"]'),
    wordsIn: {
      strong: live.querySelectorAll('strong .rw').length,
      link: live.querySelectorAll('[data-fixture="link"] .rw').length,
      term: live.querySelectorAll('[data-fixture="term"] .rw').length
    }
  };
}"""


def read_scroll(state, share):
    """The scroll position at which the paragraph has travelled this share of its journey."""
    return state["top"] - state["win"] * 0.85 + share * (state["win"] * 0.4 + state["height"])


@suite.test("the paragraph lights word by word as it travels up the window, and never dims again")
def _(page):
    words = page.evaluate(READ_TEXT)
    assert words["text"] == words["rawText"], (words["text"], words["rawText"])
    assert words["words"] == words["rawWords"] and words["loose"] == 0, words
    assert words["strong"] == words["rawStrong"] and words["wordsIn"]["strong"] > 3, words

    start = page.evaluate(READ)
    assert start["split"] is True and start["total"] > 20, start
    assert start["top"] > start["win"] * 0.85 and start["lit"] == 0, start    # still below the line: every word dim
    faint = page.evaluate("""() => {
      const w = document.querySelector('[data-read] .rw');
      const s = getComputedStyle(w);
      return { opacity: parseFloat(s.opacity), sameColour: s.color === getComputedStyle(w.parentElement).color,
               changes: s.transitionProperty, takes: parseFloat(s.transitionDuration) };
    }""")
    assert 0.1 < faint["opacity"] < 0.5 and faint["sameColour"], faint        # faint, in the paragraph's own colour
    assert faint["changes"] == "opacity" and faint["takes"] > 0.1, faint      # and only its opacity will move

    scroll_to(page, read_scroll(start, 0.5))
    assert becomes_true(page, when(READ, "s.lit === s.expected")), page.evaluate(READ)
    half = page.evaluate(READ)
    assert 0 < half["lit"] < half["total"] and half["inOrder"], half
    assert abs(half["lit"] - half["total"] / 2) <= 2, half

    scroll_to(page, read_scroll(start, 0.8))
    assert becomes_true(page, when(READ, "s.lit === s.expected")), page.evaluate(READ)
    most = page.evaluate(READ)
    assert half["lit"] < most["lit"] < most["total"] and most["inOrder"], most

    scroll_to(page, read_scroll(start, 1) + 10)
    assert becomes_true(page, when(READ, "s.lit === s.total")), page.evaluate(READ)
    assert becomes_true(page, "() => Array.from(document.querySelectorAll('[data-read] .rw')).every((w) => getComputedStyle(w).opacity === '1')"), \
        "a lit word never came up to full strength"

    scroll_to(page, 0)
    page.wait_for_timeout(200)
    back = page.evaluate(READ)
    assert back["lit"] == back["total"], back


def with_link_and_term(html):
    def change(match):
        body = match.group(2)
        body = body.replace("reckless wars", '<a class="xref" href="./whitepaper/#opportunity" data-ref="whitepaper#opportunity" '
                            'data-fixture="link" title="Fixture Link">reckless wars</a>', 1)
        body = body.replace("the American Dream", 'the <button type="button" class="term" data-term="prime-act" '
                            'data-titlecase="off" data-fixture="term">American Dream</button>', 1)
        return match.group(1) + body + match.group(3)
    return re.sub(r'(<p class="statement__text" data-read>)(.*?)(</p>)', change, html, count=1, flags=re.S)


@suite.test("links and glossary buttons inside a lit paragraph keep their attributes and still work")
def _(page):
    serve_changed(page, with_link_and_term)
    words = page.evaluate(READ_TEXT)
    assert words["rawLink"] and words["rawTerm"], "the fixture is missing its link or its glossary button"
    assert words["text"] == words["rawText"], (words["text"], words["rawText"])
    # "Dream." straddles the end of the button: the word inside and the full stop after it are wrapped apart
    expected = []
    for word in words["rawWords"]:
        expected.extend(["Dream", "."] if word == "Dream." else [word])
    assert len(expected) == len(words["rawWords"]) + 1, "the fixture lost its word that straddles the button's edge"
    assert words["words"] == expected and words["loose"] == 0, (words["words"], words["loose"])
    for part in ("link", "term", "strong"):
        live, raw = words[part], words["raw" + part.capitalize()]
        assert live and live["tag"] == raw["tag"] and live["text"] == raw["text"], (part, live, raw)
        for name, value in raw["attrs"].items():
            assert live["attrs"].get(name) == value, (part, name, live["attrs"])
    assert words["wordsIn"] == {"strong": len(words["rawStrong"]["text"].split()), "link": 2, "term": 2}, words["wordsIn"]

    works = page.evaluate("""() => {
      const link = document.querySelector('[data-fixture="link"]');
      const term = document.querySelector('[data-fixture="term"]');
      let pressed = 0;
      term.addEventListener('click', () => { pressed += 1; });
      term.querySelector('.rw').click();                    // a press lands on a word inside the button
      return { href: link.href, focusable: link.tabIndex === 0 && term.tabIndex === 0, pressed: pressed, type: term.type };
    }""")
    assert works["href"].endswith("/whitepaper/#opportunity") and works["focusable"], works
    assert works["pressed"] == 1 and works["type"] == "button", works

    start = page.evaluate(READ)
    scroll_to(page, read_scroll(start, 1) + 10)
    assert becomes_true(page, "() => document.querySelectorAll('[data-read] .rw:not(.is-lit)').length === 0")


# ---------------------------------------------------------------------------------------------
# The plan's path and the stack of cards
# ---------------------------------------------------------------------------------------------

PATH = r"""() => {
  const path = document.querySelector('[data-path]');
  const line = innerHeight * 0.55;
  const share = (r) => (r.height > 0 ? Math.min(1, Math.max(0, (line - r.top) / r.height)) : 0);
  const steps = Array.from(path.querySelectorAll('[data-path-step]'));
  const box = path.getBoundingClientRect();
  const drawn = getComputedStyle(path.querySelector('.path__line-fill')).transform.match(/matrix\(([^)]+)\)/);
  return {
    progress: parseFloat(path.style.getPropertyValue('--path-progress')),
    expected: share(box),
    fill: parseFloat(path.style.getPropertyValue('--path-fill')),
    expectedFill: share(path.querySelector('.path__line').getBoundingClientRect()),
    drawn: drawn ? parseFloat(drawn[1].split(',')[3]) : null,
    reached: steps.map((s) => s.classList.contains('is-reached')),
    passed: steps.map((s) => s.getBoundingClientRect().top <= line),
    tops: steps.map((s) => s.getBoundingClientRect().top + scrollY),
    top: box.top + scrollY, height: box.height, win: innerHeight
  };
}"""

PATH_SETTLED = when(PATH, "Math.abs(s.progress - s.expected) < 0.005 && Math.abs(s.fill - s.expectedFill) < 0.005")


@suite.test("the path fills with the reading line and its stops light once, for good", path="theplan/")
def _(page):
    assert becomes_true(page, PATH_SETTLED), page.evaluate(PATH)
    start = page.evaluate(PATH)
    assert start["progress"] == 0 and start["reached"] == [False, False, False, False], start

    scroll_to(page, start["tops"][1] + 100 - start["win"] * 0.55)        # the reading line is just inside stop two
    assert becomes_true(page, PATH_SETTLED), page.evaluate(PATH)
    mid = page.evaluate(PATH)
    assert 0.1 < mid["progress"] < 0.9, mid
    assert mid["reached"] == [True, True, False, False] and mid["reached"] == mid["passed"], mid
    assert becomes_true(page, when(PATH, "s.drawn !== null && Math.abs(s.drawn - s.fill) < 0.01")), page.evaluate(PATH)

    scroll_to(page, start["top"] + start["height"] - start["win"] * 0.55 + 40)
    assert becomes_true(page, PATH_SETTLED), page.evaluate(PATH)
    end = page.evaluate(PATH)
    assert end["progress"] == 1 and end["fill"] == 1 and end["reached"] == [True, True, True, True], end

    scroll_to(page, 0)
    assert becomes_true(page, PATH_SETTLED), page.evaluate(PATH)
    back = page.evaluate(PATH)
    assert back["progress"] == 0 and back["reached"] == [True, True, True, True], back


@suite.test("the path writes nothing while the page stands still", path="theplan/")
def _(page):
    start = page.evaluate(PATH)
    scroll_to(page, start["tops"][1] + 100 - start["win"] * 0.55)
    assert becomes_true(page, PATH_SETTLED), page.evaluate(PATH)
    hidden = hidden_after_settling(page, in_view=True)
    assert hidden == [], hidden
    page.evaluate("""() => {
      window.__writes = 0;
      const watcher = new MutationObserver((list) => { window.__writes += list.length; });
      const path = document.querySelector('[data-path]');
      watcher.observe(path, { attributes: true, attributeFilter: ['style'] });                       // the two numbers
      path.querySelectorAll('[data-path-step]').forEach((step) => watcher.observe(step, { attributes: true, attributeFilter: ['class'] }));
    }""")
    page.wait_for_timeout(500)
    assert page.evaluate("window.__writes") == 0
    scroll_to(page, start["tops"][1] + 160 - start["win"] * 0.55)        # and it does write when the page moves
    assert becomes_true(page, "() => window.__writes > 0")


STACK = r"""() => {
  const stack = document.querySelector('[data-stack]');
  const cards = Array.from(stack.querySelectorAll('.stack__card'));
  const rootStyle = getComputedStyle(document.documentElement);
  const header = parseFloat(rootStyle.getPropertyValue('--header-h')) * parseFloat(rootStyle.fontSize);
  return {
    stackable: stack.classList.contains('is-stackable'),
    heights: cards.map((c) => c.offsetHeight),
    room: innerHeight - header,
    header: header,
    tops: cards.map((c) => c.getBoundingClientRect().top),
    covered: cards.map((c) => c.style.getPropertyValue('--stack-p')),
    position: cards.map((c) => getComputedStyle(c).position),
    top: stack.getBoundingClientRect().top + scrollY
  };
}"""


@suite.test("the stack only stacks while every card fits under the header", path="principles/")
def _(page):
    assert becomes_true(page, when(STACK, "s.stackable === true")), page.evaluate(STACK)
    tall = page.evaluate(STACK)
    assert len(tall["heights"]) == 3 and all(h <= tall["room"] + 1 for h in tall["heights"]), tall
    assert tall["position"] == ["sticky", "sticky", "sticky"], tall

    page.set_viewport_size({"width": 1280, "height": 400})               # a short window: the cards no longer fit
    assert becomes_true(page, when(STACK, "s.stackable === false")), page.evaluate(STACK)
    short = page.evaluate(STACK)
    assert any(h > short["room"] + 1 for h in short["heights"]), short
    assert short["position"] == ["relative", "relative", "relative"] and short["covered"] == ["", "", ""], short

    page.set_viewport_size({"width": 1280, "height": 800})               # tall again: they fit again
    assert becomes_true(page, when(STACK, "s.stackable === true")), page.evaluate(STACK)
    assert page.evaluate(STACK)["position"] == ["sticky", "sticky", "sticky"]


@suite.test("the stack is checked again when only the window's height changes and no card changes size",
            path="principles/", height=900)
def _(page):
    # A browser that does not know the dvh unit leaves each card only as tall as its words, so a
    # shorter window does not change the cards at all. This line puts every browser in that position.
    page.add_style_tag(content=".stack__card { min-height: 0 !important; }")
    assert becomes_true(page, when(STACK, "s.stackable && s.heights.every((h) => h < s.room - 80)")), page.evaluate(STACK)
    tall = page.evaluate(STACK)

    short = int(max(tall["heights"]) + tall["header"]) - 40               # 40 pixels too short for the tallest card
    page.set_viewport_size({"width": 1280, "height": short})
    assert becomes_true(page, when(STACK, "s.stackable === false")), page.evaluate(STACK)
    now = page.evaluate(STACK)
    assert now["heights"] == tall["heights"], (tall, now)                 # no card changed size: only the window did
    assert now["position"] == ["relative", "relative", "relative"] and now["covered"] == ["", "", ""], now

    page.set_viewport_size({"width": 1280, "height": 900})               # tall again: they fit again
    assert becomes_true(page, when(STACK, "s.stackable === true")), page.evaluate(STACK)
    assert page.evaluate(STACK)["heights"] == tall["heights"]

    # a taller header takes room away just as a shorter window does, and again no card changes size
    page.evaluate("""(room) => {
      const root = document.documentElement;
      root.style.setProperty('--header-h', ((innerHeight - room) / parseFloat(getComputedStyle(root).fontSize)) + 'rem');
    }""", max(tall["heights"]) - 40)
    assert becomes_true(page, when(STACK, "s.stackable === false")), page.evaluate(STACK)
    now = page.evaluate(STACK)
    assert now["heights"] == tall["heights"] and abs(now["room"] - (max(tall["heights"]) - 40)) < 1, (tall, now)
    page.evaluate("document.documentElement.style.removeProperty('--header-h')")
    assert becomes_true(page, when(STACK, "s.stackable === true")), page.evaluate(STACK)


STACK_AGREES = when(STACK, "s.stackable === s.heights.every((h) => h <= s.room + 1)")


@suite.test("on a phone the stack follows the same rule: stacked only if every card fits",
            path="principles/", width=375, height=812, mobile=True)
def _(page):
    rendered(page)                                                        # the script has had its chance to act
    assert becomes_true(page, STACK_AGREES), page.evaluate(STACK)
    upright = page.evaluate(STACK)
    assert len(upright["heights"]) == 3, upright

    page.set_viewport_size({"width": 812, "height": 375})                # turned on its side: far too short for a card
    assert becomes_true(page, when(STACK, "s.room < 320")), page.evaluate(STACK)
    rendered(page)
    sideways = page.evaluate(STACK)
    assert any(h > sideways["room"] + 1 for h in sideways["heights"]), sideways
    assert sideways["stackable"] is False and sideways["position"] == ["relative", "relative", "relative"], sideways

    page.set_viewport_size({"width": 375, "height": 812})
    assert becomes_true(page, when(STACK, "s.room > 700")), page.evaluate(STACK)
    rendered(page)
    again = page.evaluate(STACK)
    assert again["stackable"] == all(h <= again["room"] + 1 for h in again["heights"]), again
    assert again["stackable"] == upright["stackable"], (again, upright)


@suite.test("a stacked card reports how far the next one covers it", path="principles/")
def _(page):
    assert becomes_true(page, when(STACK, "s.stackable === true")), page.evaluate(STACK)
    start = page.evaluate(STACK)
    pinned = start["top"] - start["header"]                              # the scroll position at which card one pins
    height = start["heights"][0]

    scroll_to(page, pinned + height * 0.5)
    assert becomes_true(page, when(STACK, "Math.abs(parseFloat(s.covered[0]) - 0.5) < 0.03")), page.evaluate(STACK)
    half = page.evaluate(STACK)
    assert abs(half["tops"][0] - half["header"]) < 2, half               # card one is held under the header
    assert float(half["covered"][1]) == 0 and half["covered"][2] == "", half

    scroll_to(page, pinned + height + 10)
    assert becomes_true(page, when(STACK, "parseFloat(s.covered[0]) === 1")), page.evaluate(STACK)
    full = page.evaluate(STACK)
    assert abs(full["tops"][1] - full["header"]) < 12 and full["covered"][2] == "", full

    scroll_to(page, 0)
    assert becomes_true(page, when(STACK, "parseFloat(s.covered[0]) === 0")), page.evaluate(STACK)


CARD_ONE = "() => getComputedStyle(document.querySelector('[data-stack] .stack__card')).transform"


@suite.test("a half covered card stands at its full size while motion is paused, and shrinks again on Play", path="principles/")
def _(page):
    assert becomes_true(page, when(STACK, "s.stackable === true")), page.evaluate(STACK)
    start = page.evaluate(STACK)
    scroll_to(page, start["top"] - start["header"] + start["heights"][0] * 0.5)
    assert becomes_true(page, when(STACK, "Math.abs(parseFloat(s.covered[0]) - 0.5) < 0.03")), page.evaluate(STACK)
    shrunk = "s => { const m = (" + CARD_ONE + ")().match(/matrix\\(([^,]+)/); return !!m && parseFloat(m[1]) < 0.999 && parseFloat(m[1]) > 0.9; }"
    assert becomes_true(page, shrunk), page.evaluate(CARD_ONE)             # covered: it has stepped back a little
    press_toggle(page)
    rendered(page, 6)                                                      # Firefox takes a frame or two to carry the change out
    assert page.evaluate(CARD_ONE) == "none", page.evaluate(CARD_ONE)
    assert page.evaluate(STACK)["position"] == ["sticky", "sticky", "sticky"]   # still stacked, only not shrunk
    press_toggle(page)
    assert becomes_true(page, shrunk), page.evaluate(CARD_ONE)


# ---------------------------------------------------------------------------------------------
# The top of the page on a slow connection (B10)
# ---------------------------------------------------------------------------------------------

LEAD_HIDDEN = r"""() => Array.from(document.querySelectorAll(
    ':is(.hero, .page-head) :is([data-reveal], [data-split]), :is(.hero, .page-head) [data-stagger] > *'))
  .filter((e) => e.getClientRects().length && parseFloat(getComputedStyle(e).opacity) < 0.999)
  .map((e) => e.tagName.toLowerCase() + '.' + String(e.getAttribute('class') || '') + ' opacity ' + getComputedStyle(e).opacity)"""


def held_script_check(page, path):
    held = []
    script = page.evaluate("fetch(document.querySelector('script[src*=\"site.js\"]').src).then(r => r.text())")
    page.route("**/assets/site.js*", lambda route: held.append(route))
    page.goto(page.alp_base + path, wait_until="commit")
    page.wait_for_selector("h1", state="attached")
    page.wait_for_timeout(1800)                       # the entrances (under 1.4 s) are over; the head's 2.5 s fallback is not
    state = page.evaluate("({cls: document.documentElement.className.split(/\\s+/), ready: window.ALP_READY === true, lead: (" + LEAD_HIDDEN + ")()})")
    assert held, (path, "the script was never requested")
    assert "anim" in state["cls"] and not state["ready"], (path, state)   # still waiting for the script
    assert state["lead"] == [], (path, state["lead"])
    for route in held:
        route.fulfill(status=200, content_type="text/javascript; charset=utf-8", body=script)
    assert becomes_true(page, "() => window.ALP_READY === true"), path
    page.unroute("**/assets/site.js*")
    page.wait_for_timeout(400)
    assert page.evaluate(LEAD_HIDDEN) == [], path
    entered = page.evaluate("window.__rec.entered")
    lead = [a["who"] for a in entered if a["lead"] and a["name"] in ENTRANCES]
    assert lead and len(lead) == len(set(lead)), (path, lead)            # played once, before the script, and not again


@suite.test("with the script held back, the top of the page still makes its entrance and shows")
def _(page):
    page.add_init_script(RECORDER)
    held_script_check(page, "")
    held_script_check(page, "principles/")


# ---------------------------------------------------------------------------------------------
# A jump to a stacked card (B1)
# ---------------------------------------------------------------------------------------------

# Which card is at the reading line, where the page is scrolled to, and whether the cards are stacked.
AT_LINE = r"""() => {
  const hit = document.elementFromPoint(innerWidth / 2, innerHeight * 0.3);
  const card = hit && hit.closest('.stack__card');
  return { card: card ? card.id : null, y: Math.round(scrollY), hash: location.hash,
           stackable: document.querySelector('[data-stack]').classList.contains('is-stackable') };
}"""

JUMPER = r"""(hash) => {
  let a = document.getElementById('test-jumper');
  if (!a) {
    a = document.createElement('a');
    a.id = 'test-jumper';
    a.textContent = 'jump';
    a.style.cssText = 'position:fixed;left:8px;bottom:8px;z-index:2147483647;padding:12px;background:#ff0;color:#000';
    document.body.appendChild(a);
  }
  a.setAttribute('href', hash);
}"""


def landed(page, card):
    """Wait for the page to stop moving, then say which card is at the reading line."""
    last = None
    for _ in range(40):
        rendered(page, 4)
        now = page.evaluate(AT_LINE)
        if last and now["y"] == last["y"]:
            break
        last = now
    return now


def jump_back_through_stack(page):
    page.goto(page.alp_base + "principles/#justice", wait_until="load")
    assert becomes_true(page, when(AT_LINE, "s.stackable && s.card === 'justice'")), page.evaluate(AT_LINE)
    start = page.evaluate(AT_LINE)
    for target in ("america-first", "freedom", "justice", "america-first"):
        page.evaluate(JUMPER, "#" + target)
        page.locator("#test-jumper").click()
        now = landed(page, target)
        assert now["card"] == target and now["hash"] == "#" + target and now["stackable"], (target, now, start)
    page.evaluate("location.hash = '#freedom'")                           # typed into the address bar
    now = landed(page, "freedom")
    assert now["card"] == "freedom", now


@suite.test("a jump to an earlier stacked card moves the page to it", path="theplan/", height=800)
def _(page):
    jump_back_through_stack(page)


@suite.test("a jump to an earlier stacked card moves the page to it with motion paused",
            path="theplan/", height=800, storage={"alp:motion": "off"})
def _(page):
    assert "motion-off" in classes(page)
    jump_back_through_stack(page)


# ---------------------------------------------------------------------------------------------
# Motion off removes transitions outright (O1), and the ribbons follow a change of screen density (O7)
# ---------------------------------------------------------------------------------------------

@suite.test("motion off: no element keeps a transition, even one too short to see", reduced_motion=True)
def _(page):
    kept = page.evaluate("""() => Array.from(document.querySelectorAll('*'))
      .filter((e) => { const s = getComputedStyle(e); return s.transitionProperty !== 'none' && s.transitionDuration !== '0s'; })
      .slice(0, 6).map((e) => { const s = getComputedStyle(e); return e.tagName.toLowerCase() + '.' + String(e.getAttribute('class') || '') + ' ' + s.transitionProperty + ' ' + s.transitionDuration; })""")
    assert kept == [], kept


DENSITY = r"""(() => {
  const real = window.matchMedia.bind(window);
  const heard = [];
  let ratio = 1;
  Object.defineProperty(window, 'devicePixelRatio', { configurable: true, get: () => ratio });
  window.matchMedia = (query) => {
    if (!/resolution/.test(query)) return real(query);
    return {
      media: query, matches: true,
      addEventListener: (type, fn) => { if (type === 'change') heard.push(fn); },
      removeEventListener: () => {}, addListener: (fn) => heard.push(fn), removeListener: () => {}
    };
  };
  window.__density = (now) => { ratio = now; const told = heard.splice(0); told.forEach((fn) => fn({ matches: false })); return told.length; };
})();"""


@suite.test("the ribbons are redrawn sharp when the window moves to a screen of another density", width=800, height=600)
def _(page):
    page.add_init_script(DENSITY)
    page.reload(wait_until="load")
    assert becomes_true(page, HAS_FLAG)
    before = page.evaluate(FLAG)
    assert before["dpr"] == 1 and before["w"] == before["cssW"], before
    assert page.evaluate("window.__density(2)") >= 1                     # the script was listening
    after = page.evaluate(FLAG)
    assert after["w"] == before["cssW"] * 2 and after["painted"] > 0, after
    assert page.evaluate("window.__density(1)") >= 1                     # and listens again for the next change
    assert page.evaluate(FLAG)["w"] == before["cssW"]


# ---------------------------------------------------------------------------------------------
# The marquee
# ---------------------------------------------------------------------------------------------

MARQUEE = r"""() => {
  const strip = document.querySelector('[data-marquee]');
  const kids = Array.from(strip.children);
  const copy = kids[1] || null;
  const shift = (e) => { const m = getComputedStyle(e).transform.match(/matrix\(([^)]+)\)/); return m ? parseFloat(m[1].split(',')[4]) : 0; };
  return {
    kids: kids.length,
    ready: strip.classList.contains('is-ready'),
    firstHidden: kids[0].getAttribute('aria-hidden'),
    copyHidden: copy ? copy.getAttribute('aria-hidden') : null,
    copyInert: copy ? copy.hasAttribute('inert') : null,
    copyIds: copy ? copy.querySelectorAll('[id]').length + (copy.id ? 1 : 0) : null,
    canFocus: copy ? Array.from(copy.querySelectorAll('a, button, input, select, textarea, summary, [tabindex]')).filter((e) => e.getAttribute('tabindex') !== '-1').length : null,
    sameText: copy ? copy.textContent === kids[0].textContent : null,
    duration: parseFloat(strip.style.getPropertyValue('--marquee-duration')),
    unit: strip.style.getPropertyValue('--marquee-duration').replace(/[\d.]/g, ''),
    width: kids[0].offsetWidth,
    copyWidth: copy ? copy.offsetWidth : null,
    stripWidth: strip.clientWidth,
    animation: getComputedStyle(kids[0]).animationName,
    runsFor: parseFloat(getComputedStyle(kids[0]).animationDuration),
    shift: shift(kids[0])
  };
}"""

MARQUEE_PACED = when(MARQUEE, "s.ready && Math.abs(s.duration - Math.min(90, Math.max(20, s.width / 60))) <= 0.11")


@suite.test("the marquee has one hidden, unfocusable copy and a pace set from its width")
def _(page):
    assert becomes_true(page, MARQUEE_PACED), page.evaluate(MARQUEE)
    state = page.evaluate(MARQUEE)
    assert state["kids"] == 2 and state["ready"] is True, state
    assert state["firstHidden"] is None and state["copyHidden"] == "true" and state["copyInert"] is True, state
    assert state["copyIds"] == 0 and state["canFocus"] == 0 and state["sameText"] is True, state
    assert state["unit"] == "s" and 20 <= state["duration"] <= 90, state
    assert state["width"] > 1500 and abs(state["duration"] - state["width"] / 60) <= 0.11, state   # about 60 pixels a second
    assert state["animation"] == "marquee" and abs(state["runsFor"] - state["duration"]) < 0.01, state
    assert becomes_true(page, when(MARQUEE, "s.shift < was - 2"), state["shift"]), "the strip is not moving"


@suite.test("the marquee keeps its pace in step when its width changes")
def _(page):
    assert becomes_true(page, MARQUEE_PACED), page.evaluate(MARQUEE)
    wide = page.evaluate(MARQUEE)
    page.set_viewport_size({"width": 420, "height": 800})                # smaller type: a narrower copy
    assert becomes_true(page, when(MARQUEE, "s.width < was - 50"), wide["width"]), page.evaluate(MARQUEE)
    assert becomes_true(page, MARQUEE_PACED), page.evaluate(MARQUEE)
    narrow = page.evaluate(MARQUEE)
    assert narrow["duration"] < wide["duration"] - 0.5, (narrow, wide)


@suite.test("on a very wide window each copy of the marquee fills the strip, so the loop shows no gap", width=3000, height=700)
def _(page):
    assert becomes_true(page, MARQUEE_PACED), page.evaluate(MARQUEE)
    state = page.evaluate(MARQUEE)
    assert state["stripWidth"] >= 2900, state
    assert state["width"] >= state["stripWidth"] and state["copyWidth"] >= state["stripWidth"], state


MARQUEE_SPOT = r"""() => {
  const strip = document.querySelector('[data-marquee]');
  const r = strip.getBoundingClientRect();
  return { x: r.left + r.width / 2, y: r.top + r.height / 2, win: innerHeight,
           state: getComputedStyle(strip.firstElementChild).animationPlayState,
           under: strip.matches(':hover'), hovers: matchMedia('(hover: hover)').matches };
}"""


@suite.test("resting a mouse on the marquee holds it still, and moving off lets it go")
def _(page):
    assert becomes_true(page, MARQUEE_PACED), page.evaluate(MARQUEE)
    scroll_into_view(page, "[data-marquee]")
    spot = page.evaluate(MARQUEE_SPOT)
    assert spot["hovers"] is True and spot["state"] == "running" and 0 < spot["y"] < spot["win"], spot
    page.mouse.move(spot["x"], spot["y"])
    assert becomes_true(page, when(MARQUEE_SPOT, "s.under && s.state === 'paused'")), page.evaluate(MARQUEE_SPOT)
    rendered(page, 6)                                                      # a browser may take a frame to bring a running strip to rest
    held = page.evaluate(MARQUEE)["shift"]
    page.wait_for_timeout(300)
    assert page.evaluate(MARQUEE)["shift"] == held
    page.mouse.move(spot["x"], spot["y"] - 200)
    assert becomes_true(page, when(MARQUEE_SPOT, "!s.under && s.state === 'running'")), page.evaluate(MARQUEE_SPOT)
    assert becomes_true(page, when(MARQUEE, "s.shift !== was"), held), "the strip did not start again"


@suite.test("a tap on the marquee does not leave it stopped on a phone", width=375, height=812, mobile=True)
def _(page):
    assert becomes_true(page, MARQUEE_PACED), page.evaluate(MARQUEE)
    scroll_into_view(page, "[data-marquee]")
    spot = page.evaluate(MARQUEE_SPOT)
    assert spot["hovers"] is False and spot["state"] == "running" and 0 < spot["y"] < spot["win"], spot
    try:
        page.touchscreen.tap(spot["x"], spot["y"])                         # a finger, where the browser can be given one
    except Exception:
        page.mouse.click(spot["x"], spot["y"])
    page.wait_for_timeout(300)
    after = page.evaluate(MARQUEE_SPOT)
    assert after["under"] is True, after                                   # the tap landed: the strip counts as hovered from now on
    assert after["state"] == "running", after
    moved = page.evaluate(MARQUEE)["shift"]
    assert becomes_true(page, when(MARQUEE, "s.shift !== was"), moved), "the strip stopped after a tap"


def with_ticker_link(html):
    return html.replace("<span>Free Speech</span>", '<a id="fixture-link" href="./principles/">Free Speech</a>', 1)


@suite.test("a link in the marquee can be reached once: its copy is skipped by the keyboard")
def _(page):
    serve_changed(page, with_ticker_link)
    assert becomes_true(page, MARQUEE_PACED), page.evaluate(MARQUEE)
    links = page.evaluate("""() => Array.from(document.querySelectorAll('[data-marquee] a')).map((a) => ({
      id: a.id, tabindex: a.getAttribute('tabindex'), inCopy: !!a.closest('[data-marquee] > [aria-hidden="true"]') }))""")
    assert links == [{"id": "fixture-link", "tabindex": None, "inCopy": False}, {"id": "", "tabindex": "-1", "inCopy": True}], links
    assert page.evaluate(MARQUEE)["canFocus"] == 0
    page.locator("#fixture-link").focus()
    assert page.evaluate("document.activeElement.id") == "fixture-link"
    page.keyboard.press("Tab")
    after = page.evaluate("({inStrip: !!document.activeElement.closest('[data-marquee]'), tag: document.activeElement.tagName})")
    assert after["inStrip"] is False, after
    forced = page.evaluate("""() => {
      const copy = document.querySelector('[data-marquee] > [aria-hidden="true"] a');
      copy.focus();
      return document.activeElement === copy;
    }""")
    assert forced is False


# ---------------------------------------------------------------------------------------------
# The hero ribbons
# ---------------------------------------------------------------------------------------------

def canvas_scale(flag):
    """Canvas pixels per page pixel the script should have chosen: the screen's, at most 2, within the pixel budget."""
    ratio = min(flag["dpr"], 2)
    if flag["cssW"] * flag["cssH"] * ratio * ratio > 2600000:
        ratio = (2600000 / (flag["cssW"] * flag["cssH"])) ** 0.5
    return ratio


def check_ribbons(page, dark):
    assert becomes_true(page, HAS_FLAG), "the hero never got has-flag"
    assert becomes_true(page, when(FLAG, "s.painted > 500")), page.evaluate(FLAG)
    flag = page.evaluate(FLAG)
    assert flag["cssW"] > 300 and flag["cssH"] > 150, flag
    ratio = canvas_scale(flag)
    assert abs(flag["w"] - flag["cssW"] * ratio) <= 1 and abs(flag["h"] - flag["cssH"] * ratio) <= 1, (flag, ratio)
    assert flag["red"] > 200, flag
    if dark:
        assert flag["white"] > 200 and flag["deep"] < 5, flag            # the brand tone is near white in the dark theme
    else:
        assert flag["deep"] > 200 and flag["white"] < 5, flag            # and navy in the light theme
    assert 25 <= flag["maxAlpha"] <= 128, flag                            # soft, never solid
    assert flag["left"] / flag["all"] < 0.1, flag                         # gone by the left third
    return flag


@suite.test("the ribbons draw in the light theme, in the brand's colours, and move")
def _(page):
    flag = check_ribbons(page, dark=False)
    assert becomes_true(page, when(FLAG, "s.sum !== was"), flag["sum"]), "the ribbons are not moving"
    assert page.evaluate(STRIPES) == "none"                               # the still stripes have stepped aside
    assert becomes_true(page, "() => getComputedStyle(document.querySelector('canvas[data-flag]')).opacity === '1'")


@suite.test("the ribbons draw in the dark theme, in the dark theme's colours, and move", scheme="dark")
def _(page):
    assert page.evaluate("document.documentElement.getAttribute('data-theme')") == "dark"
    flag = check_ribbons(page, dark=True)
    assert becomes_true(page, when(FLAG, "s.sum !== was"), flag["sum"]), "the ribbons are not moving"


@suite.test("the ribbons draw on a phone", width=375, height=812, mobile=True)
def _(page):
    check_ribbons(page, dark=False)


@suite.test("reduced motion: the ribbons are one still picture", reduced_motion=True)
def _(page):
    flag = check_ribbons(page, dark=False)
    page.wait_for_timeout(600)
    assert page.evaluate(FLAG)["sum"] == flag["sum"]


@suite.test("the ribbons take the new colours when the theme is switched")
def _(page):
    check_ribbons(page, dark=False)
    page.locator(".site-header [data-theme-toggle]").click()
    assert page.evaluate("document.documentElement.getAttribute('data-theme')") == "dark"
    assert becomes_true(page, when(FLAG, "s.white > 200 && s.deep < 5")), page.evaluate(FLAG)
    page.locator(".site-header [data-theme-toggle]").click()
    assert becomes_true(page, when(FLAG, "s.deep > 200 && s.white < 5")), page.evaluate(FLAG)


SIZE = "() => { const c = document.querySelector('canvas[data-flag]'); return { w: c.width, h: c.height, cssW: c.clientWidth, cssH: c.clientHeight }; }"


@suite.test("the ribbons never draw at more than twice the page's size, nor past their pixel budget", width=375, height=812)
def _(page):
    page.add_init_script("Object.defineProperty(window, 'devicePixelRatio', { configurable: true, get: () => 3 });")
    page.reload(wait_until="load")
    assert becomes_true(page, HAS_FLAG)
    assert page.evaluate("devicePixelRatio") == 3
    small = page.evaluate(SIZE)
    assert abs(small["w"] - small["cssW"] * 2) <= 1 and abs(small["h"] - small["cssH"] * 2) <= 1, small
    page.set_viewport_size({"width": 1280, "height": 800})
    assert becomes_true(page, when(SIZE, "s.cssW > 1000 && s.w > 1000 && s.w * s.h <= 2600000 * 1.01")), page.evaluate(SIZE)
    large = page.evaluate(SIZE)
    assert large["w"] <= large["cssW"] * 2 + 1 and large["w"] > large["cssW"] * 1.4, large
    assert becomes_true(page, when(FLAG, "s.painted > 500")), page.evaluate(FLAG)


@suite.test("with no drawing surface the still stripes stay and everything else carries on")
def _(page):
    page.add_init_script("HTMLCanvasElement.prototype.getContext = function () { return null; };")
    page.reload(wait_until="load")
    page.wait_for_timeout(400)
    assert page.evaluate("window.ALP_READY") is True
    assert "anim" in classes(page)
    assert page.evaluate(HAS_FLAG) is False
    assert page.evaluate(STRIPES) != "none"
    # with motion wanted the stripes hold back first, so they cannot flash just before ribbons that are about to appear
    held = page.evaluate("""() => {
      const s = getComputedStyle(document.querySelector('.hero'), '::before');
      return [s.animationName, s.animationDelay, s.animationFillMode];
    }""")
    assert held == ["reveal-fade", "1.2s", "backwards"], held
    assert becomes_true(page, "() => getComputedStyle(document.querySelector('.hero'), '::before').opacity === '1'"), "the stripes never showed"
    assert becomes_true(page, "() => document.querySelector('[data-split]').classList.contains('is-in')")
    assert page.evaluate(HAS_FLAG) is False


@suite.test("a fault while drawing leaves the still stripes and hides nothing", allow_errors=True)
def _(page):
    said = []
    page.on("console", lambda m: said.append(m.text))
    page.add_init_script("CanvasRenderingContext2D.prototype.fill = function () { throw new Error('test fault'); };")
    page.reload(wait_until="load")
    assert becomes_true(page, "() => !document.documentElement.classList.contains('anim')"), classes(page)
    assert any("motion stopped after a fault" in line for line in said), said
    assert page.evaluate(HAS_FLAG) is False
    assert page.evaluate(STRIPES) != "none"
    hidden = hidden_now(page)
    assert hidden == [], hidden


# ---------------------------------------------------------------------------------------------
# The Pause Motion button
# ---------------------------------------------------------------------------------------------

LISTEN = "() => { window.__said = []; document.addEventListener('alp:motion', (e) => window.__said.push(e.detail && e.detail.off)); }"
# The name changes with each press, so the buttons carry no aria-pressed: "Play Motion, pressed"
# would tell a screen reader the opposite of what is happening.
PAUSED = [{"pressed": None, "label": "Play Motion", "tip": "Play Motion", "text": None},
          {"pressed": None, "label": "Play Motion", "tip": None, "text": "Play Motion"}]
PLAYING = [{"pressed": None, "label": "Pause Motion", "tip": "Pause Motion", "text": None},
           {"pressed": None, "label": "Pause Motion", "tip": None, "text": "Pause Motion"}]


@suite.test("Pause Motion stops everything, stays paused after a reload, and Play Motion hides nothing")
def _(page):
    record_and_reload(page)
    assert becomes_true(page, HAS_FLAG)
    assert page.evaluate(TOGGLES) == PLAYING
    assert len(page.evaluate(WAITING)) > 5                                 # plenty has not arrived yet
    page.evaluate(LISTEN)

    page.locator(".motion-btn[data-motion-toggle]").click()                # the button in the hero
    now = classes(page)
    assert "motion-off" in now and "anim" not in now, now
    assert page.evaluate("localStorage.getItem('alp:motion')") == "off"
    assert page.evaluate(TOGGLES) == PAUSED, page.evaluate(TOGGLES)
    assert page.evaluate("window.__said") == [True]
    assert page.evaluate(WAITING) == []
    hidden = hidden_soon(page)
    assert hidden == [], hidden
    assert page.evaluate(UNLIT) == 0
    assert page.evaluate(MARQUEE_ANIMATION) == "none"
    page.wait_for_timeout(250)
    frozen = page.evaluate(FLAG)["sum"]
    page.wait_for_timeout(500)
    assert page.evaluate(FLAG)["sum"] == frozen, "the ribbons kept moving after Pause Motion"

    page.reload(wait_until="load")
    page.wait_for_timeout(300)
    now = classes(page)
    assert "motion-off" in now and "anim" not in now, now
    assert page.evaluate(TOGGLES) == PAUSED, page.evaluate(TOGGLES)
    hidden = hidden_now(page)                                              # loaded paused: nothing ever started hidden
    assert hidden == [], hidden
    assert becomes_true(page, HAS_FLAG)

    page.evaluate(LISTEN)
    page.evaluate("window.__rec.animations.length = 0")
    page.locator(".site-footer [data-motion-toggle]").click()              # the button in the footer
    now = classes(page)
    assert "anim" in now and "motion-off" not in now, now
    assert page.evaluate("localStorage.getItem('alp:motion')") == "on"
    assert page.evaluate(TOGGLES) == PLAYING, page.evaluate(TOGGLES)
    assert page.evaluate("window.__said") == [False]
    vanished = hidden_now(page)
    assert not vanished, ("something vanished when motion came back", vanished)
    assert page.evaluate(WAITING) == []
    page.wait_for_timeout(500)
    vanished = hidden_now(page)
    assert not vanished, ("something vanished a moment after motion came back", vanished)
    replayed = [name for name in page.evaluate("window.__rec.animations") if name in ENTRANCES]
    assert not replayed, replayed                                          # no entrance plays a second time
    assert page.evaluate(MARQUEE_ANIMATION) == "marquee"
    scroll_to(page, 0)
    moving = page.evaluate(FLAG)["sum"]
    assert becomes_true(page, when(FLAG, "s.sum !== was"), moving), "the ribbons did not start again"

    page.reload(wait_until="load")
    page.wait_for_timeout(300)
    assert "anim" in classes(page) and page.evaluate(TOGGLES) == PLAYING


# The longest transition and the longest animation on anything in the page, pseudo-elements
# included, in seconds, and whichever animations are still running.
LONGEST = r"""() => {
  const seconds = (list) => Math.max.apply(null, String(list).split(',').map((v) => {
    v = v.trim();
    return v.endsWith('ms') ? parseFloat(v) / 1000 : parseFloat(v) || 0;
  }));
  const out = { looked: 0, transition: 0, animation: 0, repeats: [], who: '' };
  document.querySelectorAll('*').forEach((el) => {
    [null, '::before', '::after'].forEach((pseudo) => {
      const s = getComputedStyle(el, pseudo);
      const name = el.tagName.toLowerCase() + '.' + String(el.getAttribute('class') || '') + (pseudo || '');
      out.looked += 1;
      const t = seconds(s.transitionDuration) + seconds(s.transitionDelay);
      if (t > out.transition) { out.transition = t; out.who = name; }
      if (s.animationName !== 'none') {
        const a = seconds(s.animationDuration) + seconds(s.animationDelay);
        if (a > out.animation) { out.animation = a; out.who = name; }
        if (s.animationIterationCount.split(',').some((n) => n.trim() !== '1')) out.repeats.push(name);
      }
    });
  });
  // an effect in its last twentieth of a second is as good as over
  out.running = document.getAnimations()
    .filter((a) => a.playState === 'running' && a.effect && a.effect.getComputedTiming().endTime - (a.currentTime || 0) > 50)
    .map((a) => (a.animationName || a.transitionProperty || 'script') + ' on ' + (a.effect.target ? a.effect.target.tagName.toLowerCase() + '.' + a.effect.target.className : '?'));
  return out;
}"""


def check_nothing_lasts(page):
    rendered(page, 4)
    longest = page.evaluate(LONGEST)
    assert longest["looked"] > 1500, longest["looked"]
    assert longest["transition"] <= 0.0001 and longest["animation"] <= 0.0001, longest
    assert longest["repeats"] == [] and longest["running"] == [], longest


@suite.test("motion off: no transition and no animation anywhere on the page lasts longer than an instant", reduced_motion=True)
def _(page):
    assert "motion-off" in classes(page)
    check_nothing_lasts(page)
    scroll_through(page, settle=40)
    check_nothing_lasts(page)


@suite.test("Pause Motion cuts every transition and animation on the page short, and Play Motion gives them back")
def _(page):
    moving = when(LONGEST, "s.transition > 0.1 && s.running.some((name) => name.startsWith('marquee')) && s.repeats.length > 0")
    assert becomes_true(page, HAS_FLAG)
    assert becomes_true(page, moving), page.evaluate(LONGEST)             # the page does move while motion is on
    # Start the ribbons' fade-in afresh, so that Pause Motion is pressed with over a second of it still to run.
    page.evaluate("""() => {
      const hero = document.querySelector('.hero');
      const canvas = document.querySelector('canvas[data-flag]');
      canvas.style.transition = 'none';
      hero.classList.remove('has-flag');
      getComputedStyle(canvas).opacity;                     // taken in: the canvas is clear, with no fade
      canvas.style.transition = '';
      hero.classList.add('has-flag');
    }""")
    rendered(page, 3)
    fading = [name for name in page.evaluate(LONGEST)["running"] if name.startswith("opacity on canvas")]
    assert fading, "expected the ribbons to be part-way through fading in when Pause Motion is pressed"
    press_toggle(page)
    assert becomes_true(page, "() => getComputedStyle(document.querySelector('canvas[data-flag]')).opacity === '1'", timeout=400), \
        "the ribbons were still fading in after Pause Motion"
    check_nothing_lasts(page)
    press_toggle(page)
    assert becomes_true(page, moving), page.evaluate(LONGEST)


@suite.test("Pause Motion works from the keyboard")
def _(page):
    page.locator(".motion-btn[data-motion-toggle]").focus()
    page.keyboard.press("Enter")
    assert "motion-off" in classes(page) and page.evaluate(TOGGLES) == PAUSED
    assert page.evaluate("document.activeElement.hasAttribute('data-motion-toggle')") is True
    page.keyboard.press("Space")
    assert "anim" in classes(page) and page.evaluate(TOGGLES) == PLAYING


@suite.test("a page brought back by the Back button follows a choice made on another page")
def _(page):
    page.evaluate(LISTEN)
    page.evaluate("""() => {
      localStorage.setItem('alp:motion', 'off');
      window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: false }));
    }""")
    assert "anim" in classes(page)                                         # an ordinary page show changes nothing
    page.evaluate("window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true }))")
    now = classes(page)
    assert "motion-off" in now and "anim" not in now, now
    assert page.evaluate(TOGGLES) == PAUSED and page.evaluate("window.__said") == [True]
    page.evaluate("""() => {
      localStorage.setItem('alp:motion', 'on');
      window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true }));
    }""")
    assert "anim" in classes(page) and page.evaluate(TOGGLES) == PLAYING
    assert page.evaluate("window.__said") == [True, False]
    hidden = hidden_soon(page)
    assert hidden == [], hidden


# A stand-in for the system's "reduce motion" setting that a test can change while the page is open.
# Only what scripts ask through matchMedia is replaced; __system(true) is the visitor switching it on.
SYSTEM_SETTING = r"""(() => {
  const real = window.matchMedia.bind(window);
  const heard = [];
  let reduce = false;
  window.matchMedia = (query) => {
    if (!/prefers-reduced-motion/.test(query)) return real(query);
    return {
      media: query,
      get matches() { return reduce; },
      addEventListener: (type, fn) => { if (type === 'change') heard.push(fn); },
      removeEventListener: () => {},
      addListener: (fn) => heard.push(fn),
      removeListener: () => {}
    };
  };
  window.__system = (now) => { reduce = now; heard.forEach((fn) => fn({ matches: now, media: '(prefers-reduced-motion: reduce)' })); return heard.length; };
})();"""

SAVED = "localStorage.getItem('alp:motion')"


@suite.test("the system's reduce motion setting is followed while the page is open, unless the visitor chose with the button")
def _(page):
    page.add_init_script(SYSTEM_SETTING)
    record_and_reload(page)
    assert "anim" in classes(page) and len(page.evaluate(WAITING)) > 5
    page.evaluate(LISTEN)

    assert page.evaluate("window.__system(true)") >= 1                     # the visitor asks their system for less motion
    now = classes(page)
    assert "motion-off" in now and "anim" not in now, now
    assert page.evaluate(TOGGLES) == PAUSED and page.evaluate("window.__said") == [True]
    assert page.evaluate(SAVED) is None                                    # followed, not remembered as a choice
    assert page.evaluate(WAITING) == [] and page.evaluate(MARQUEE_ANIMATION) == "none"
    hidden = hidden_soon(page)
    assert hidden == [], hidden

    page.evaluate("window.__rec.animations.length = 0")
    page.evaluate("window.__system(false)")                                # and takes it back
    now = classes(page)
    assert "anim" in now and "motion-off" not in now, now
    assert page.evaluate(TOGGLES) == PLAYING and page.evaluate("window.__said") == [True, False]
    assert page.evaluate(SAVED) is None
    hidden = hidden_soon(page)
    assert hidden == [], hidden
    assert not [name for name in page.evaluate("window.__rec.animations") if name in ENTRANCES]
    page.evaluate("window.__system(false)")                                # told the same thing twice: nothing to do
    assert page.evaluate("window.__said") == [True, False]

    press_toggle(page)                                                     # Pause Motion: a choice
    assert page.evaluate(SAVED) == "off" and page.evaluate("window.__said") == [True, False, True]
    page.evaluate("window.__system(true)")
    page.evaluate("window.__system(false)")
    assert "motion-off" in classes(page) and page.evaluate("window.__said") == [True, False, True]

    press_toggle(page)                                                     # Play Motion: also a choice
    assert page.evaluate(SAVED) == "on"
    page.evaluate("window.__system(true)")
    assert "anim" in classes(page) and page.evaluate(TOGGLES) == PLAYING
    assert page.evaluate("window.__said") == [True, False, True, False]


@suite.test("switching the real system setting on stops motion on an open page", engines=("chromium",))
def _(page):
    assert "anim" in classes(page)
    assert becomes_true(page, HAS_FLAG)
    page.emulate_media(reduced_motion="reduce")
    assert becomes_true(page, "() => document.documentElement.classList.contains('motion-off')"), classes(page)
    assert "anim" not in classes(page) and page.evaluate(TOGGLES) == PAUSED
    assert page.evaluate(MARQUEE_ANIMATION) == "none"
    page.wait_for_timeout(250)
    frozen = page.evaluate(FLAG)["sum"]
    page.wait_for_timeout(400)
    assert page.evaluate(FLAG)["sum"] == frozen, "the ribbons kept moving"
    page.emulate_media(reduced_motion="no-preference")
    assert becomes_true(page, "() => document.documentElement.classList.contains('anim')"), classes(page)
    assert page.evaluate(TOGGLES) == PLAYING


# ---------------------------------------------------------------------------------------------
# The pointer
# ---------------------------------------------------------------------------------------------

SPOT = "[data-spotlight]:not([data-preview-anchor])"    # a card with no hover preview of its own to get in the way

CARD = r"""(selector) => {
  const card = document.querySelector(selector);
  const r = card.getBoundingClientRect();
  return { left: r.left, top: r.top, width: r.width, height: r.height, winW: innerWidth, winH: innerHeight,
           mx: card.style.getPropertyValue('--mx'), my: card.style.getPropertyValue('--my') };
}"""

# A pointer event made by hand, 50 across and 20 down from a card's corner: kind is 'mouse' or 'touch'.
POKE = r"""([selector, kind]) => {
  const card = document.querySelector(selector);
  const r = card.getBoundingClientRect();
  card.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, clientX: r.left + 50, clientY: r.top + 20, pointerType: kind }));
}"""

MARK = r"""() => {
  const mark = document.querySelector('[data-parallax]');
  const r = document.querySelector('.hero').getBoundingClientRect();
  return { left: r.left, top: r.top, width: r.width, height: r.height, win: innerHeight,
           px: mark.style.getPropertyValue('--px'), py: mark.style.getPropertyValue('--py') };
}"""


@suite.test("the light on a card follows the pointer, measured from the card's corner", path="massie/")
def _(page):
    assert page.evaluate("ALP.canHover()") is True
    scroll_into_view(page, SPOT)
    hidden = hidden_after_settling(page, in_view=True)
    assert hidden == [], hidden
    card = page.evaluate(CARD, SPOT)
    assert card["mx"] == "" and card["my"] == "", card
    assert card["width"] > 200 and card["height"] > 60, card

    page.evaluate(POKE, [SPOT, "touch"])                                   # a finger is not a pointer that hovers
    rendered(page)
    assert page.evaluate(CARD, SPOT)["mx"] == ""

    page.mouse.move(card["left"] + 120, card["top"] + 40)
    assert becomes_true(page, when(CARD, "s.mx !== ''"), SPOT), page.evaluate(CARD, SPOT)
    lit = page.evaluate(CARD, SPOT)
    assert lit["mx"].endswith("px") and lit["my"].endswith("px"), lit
    assert abs(float(lit["mx"][:-2]) - 120) <= 8 and abs(float(lit["my"][:-2]) - 40) <= 8, lit   # near: a hovered card rises a little

    lifted = settled_box(page, CARD, SPOT)                                 # once it has stopped rising, the measure is exact
    page.mouse.move(lifted["left"] + 180, lifted["top"] + 55, steps=4)
    assert becomes_true(page, when(CARD, "Math.abs(parseFloat(s.mx) - 180) <= 1 && Math.abs(parseFloat(s.my) - 55) <= 1"), SPOT), \
        page.evaluate(CARD, SPOT)

    press_toggle(page)                                                     # paused: the light goes back to rest and stays there
    assert page.evaluate(CARD, SPOT)["mx"] == ""
    page.mouse.move(card["left"] + 150, card["top"] + 50, steps=3)
    rendered(page)
    assert page.evaluate(CARD, SPOT)["mx"] == ""


@suite.test("the hero mark leans toward the pointer and swings back when it leaves")
def _(page):
    assert page.evaluate("ALP.canHover()") is True
    hero = page.evaluate(MARK)
    assert hero["px"] == "" and hero["py"] == "", hero
    assert hero["top"] + hero["height"] * 0.5 < hero["win"], hero            # the points used below are inside the window
    page.mouse.move(hero["left"] + hero["width"] * 0.75, hero["top"] + hero["height"] * 0.25)
    assert becomes_true(page, when(MARK, "Math.abs(parseFloat(s.px) - 0.5) < 0.05 && Math.abs(parseFloat(s.py) + 0.5) < 0.05")), page.evaluate(MARK)
    page.mouse.move(hero["left"] + hero["width"] * 0.1, hero["top"] + hero["height"] * 0.5)
    assert becomes_true(page, when(MARK, "Math.abs(parseFloat(s.px) + 0.8) < 0.05 && Math.abs(parseFloat(s.py)) < 0.05")), page.evaluate(MARK)
    outside = hero["top"] - 12 if hero["top"] >= 24 else hero["top"] + hero["height"] + 12
    assert 0 < outside < hero["win"], (hero, outside)
    page.mouse.move(hero["left"] + 200, outside)                           # out of the hero
    assert becomes_true(page, when(MARK, "parseFloat(s.px) === 0 && parseFloat(s.py) === 0")), page.evaluate(MARK)


@suite.test("a phone gets no pointer effects", width=375, height=812, mobile=True)
def _(page):
    assert page.evaluate("ALP.canHover()") is False
    scroll_into_view(page, ".hero", block="start")
    hero = page.evaluate(MARK)
    y = min(max(hero["top"] + hero["height"] * 0.25, 100), hero["win"] - 40)
    assert hero["top"] < y < hero["top"] + hero["height"], (hero, y)        # a point inside the hero and inside the window
    page.mouse.move(hero["left"] + hero["width"] * 0.75, y)
    page.mouse.move(hero["left"] + hero["width"] * 0.6, y + 20)
    rendered(page)
    scroll_into_view(page, SPOT)
    card = page.evaluate(CARD, SPOT)
    x = min(max(card["left"] + 60, 10), card["winW"] - 10)                  # on a phone this card is taller than the window
    y = min(max(card["top"] + 30, 80), card["winH"] - 40)
    assert card["left"] < x < card["left"] + card["width"] and card["top"] < y < card["top"] + card["height"], (card, x, y)
    page.mouse.move(x, y)
    page.evaluate(POKE, [SPOT, "mouse"])
    rendered(page)
    card, mark = page.evaluate(CARD, SPOT), page.evaluate(MARK)
    assert card["mx"] == "" and card["my"] == "", card
    assert mark["px"] == "" and mark["py"] == "", mark


# ---------------------------------------------------------------------------------------------
# How it listens and when it draws
# ---------------------------------------------------------------------------------------------

@suite.test("no scroll listener and no repeating timer is ever registered")
def _(page):
    page.add_init_script(RECORDER)
    for path in ["", "principles/", "theplan/"]:
        page.goto(page.alp_base + path, wait_until="load")
        page.wait_for_timeout(300)
        lines = motion_lines(page)
        scroll_through(page, settle=60)
        press_toggle(page)
        press_toggle(page)
        scroll_to(page, 0)
        record = page.evaluate("window.__rec")
        assert len(record["listeners"]) > 3, record["listeners"]            # the recorder is really in place
        whose = "the motion script" if from_motion(record["scrollStacks"], lines) else "another script"
        assert "scroll" not in record["listeners"], (path, "registered by " + whose, record["scrollStacks"][:1])
        assert not from_motion(record["intervals"], lines), (path, from_motion(record["intervals"], lines)[:1])
        assert page.evaluate("window.onscroll === null && document.onscroll === null") is True, path


# Every set of keyframes the motion stylesheet defines, with the properties each one changes.
KEYFRAMES = r"""(names) => {
  const found = {};
  const walk = (rules) => Array.from(rules).forEach((rule) => {
    if (rule.type === CSSRule.KEYFRAMES_RULE && names.includes(rule.name)) {
      const props = new Set();
      Array.from(rule.cssRules).forEach((frame) => Array.from(frame.style).forEach((p) => props.add(p)));
      found[rule.name] = Array.from(props).sort();
    } else if (rule.cssRules) {
      walk(rule.cssRules);
    }
  });
  Array.from(document.styleSheets).forEach((sheet) => walk(sheet.cssRules));
  return found;
}"""


@suite.test("every entrance, the marquee and the lit paragraph change only transform and opacity")
def _(page):
    names = list(ENTRANCES) + ["marquee", "vt-in", "vt-out"]
    found = page.evaluate(KEYFRAMES, names)
    assert sorted(found) == sorted(names), (sorted(found), sorted(names))   # each was found, so each was looked at
    for name, props in found.items():
        assert props and set(props) <= {"transform", "opacity"}, (name, props)
    assert page.evaluate(KEYFRAMES, ["reveal-clip"]) == {}                 # no wipe: it would have to animate clip-path
    moving = page.evaluate("""() => ['.rw', '.hero__flag'].map((s) => getComputedStyle(document.querySelector(s)).transitionProperty)""")
    assert moving == ["opacity", "opacity"], moving


@suite.test("frames are asked for only while something that moves is on screen, motion is on and the tab is showing")
def _(page):
    record_and_reload(page)
    lines = motion_lines(page)
    assert becomes_true(page, HAS_FLAG)
    assert turning(page, lines)                                   # the hero is on screen: the ribbons fly

    scroll_into_view(page, "[data-read]")
    assert turning(page, lines)                                   # the lit paragraph is on screen: the shared loop turns

    spot = page.evaluate("""() => {
      const read = document.querySelector('[data-read]').getBoundingClientRect();
      return { pastRead: read.bottom + scrollY + 80, heroBottom: document.querySelector('.hero').getBoundingClientRect().bottom + scrollY };
    }""")
    assert spot["pastRead"] > spot["heroBottom"], spot
    scroll_to(page, spot["pastRead"], settle=400)                          # neither the hero nor that paragraph is in the window
    assert frames_asked(page, lines) == 0

    scroll_into_view(page, "[data-read]")
    assert turning(page, lines)
    press_toggle(page)                                                     # paused, with the paragraph still on screen
    page.wait_for_timeout(150)
    assert frames_asked(page, lines) == 0
    scroll_to(page, 0, settle=300)                                         # paused, with the hero on screen
    assert frames_asked(page, lines) == 0

    press_toggle(page)
    page.wait_for_timeout(150)
    assert turning(page, lines)

    page.evaluate("""() => {
      Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'hidden' });
      document.dispatchEvent(new Event('visibilitychange'));
    }""")
    page.wait_for_timeout(150)
    assert frames_asked(page, lines) == 0                                  # a tab in the background draws nothing
    page.evaluate("() => { delete document.visibilityState; document.dispatchEvent(new Event('visibilitychange')); }")
    page.wait_for_timeout(150)
    assert turning(page, lines)


def loop_follows(path, selector, name, height=800):
    """These pages have no ribbons, so every frame asked for here belongs to the shared loop."""
    title = "the loop that follows the scroll turns only while %s is on screen, and measures only when the page moves" % name

    @suite.test(title, path=path, height=height)
    def _(page):
        record_and_reload(page)
        lines = motion_lines(page)
        spot = page.evaluate("""s => {
          const r = document.querySelector(s).getBoundingClientRect();
          return { top: r.top + scrollY, bottom: r.bottom + scrollY, win: innerHeight, total: document.documentElement.scrollHeight };
        }""", selector)
        below = spot["bottom"] + 150
        above = spot["top"] - spot["win"] - 150
        assert below + spot["win"] <= spot["total"] or above >= 0, spot       # somewhere on this page it is out of sight
        away = below if below + spot["win"] <= spot["total"] else above

        scroll_into_view(page, selector)
        assert turning(page, lines)                                           # in sight: the loop turns
        busy = activity(page, lines)
        assert busy["frames"] > 0 and busy["rects"] == 0, busy                # but measures nothing while the page is still

        start_counting(page)
        page.evaluate("window.scrollBy(0, 30)")
        page.wait_for_timeout(250)
        moved = stop_counting(page, lines)
        assert moved["rects"] > 0, moved                                      # the page moved: it measures again

        scroll_to(page, away, settle=400)
        assert activity(page, lines)["frames"] == 0                           # out of sight: the loop rests

        scroll_into_view(page, selector)
        assert turning(page, lines)

        press_toggle(page)
        page.wait_for_timeout(150)
        assert activity(page, lines)["frames"] == 0                           # paused: it rests even with the thing in sight
        press_toggle(page)
        page.wait_for_timeout(150)
        assert turning(page, lines)


loop_follows("theplan/", "[data-path]", "the plan's path")
loop_follows("principles/", "[data-stack]", "the stack of cards")
loop_follows("massie/", "[data-read]", "the paragraph that lights up")


if __name__ == "__main__":
    suite.main()
