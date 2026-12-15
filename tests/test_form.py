"""Browser tests for the sign-up form: one step at a time, checks before moving on, nothing sent and nothing kept."""
import os
import sys
import time
from urllib.parse import quote, quote_plus

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # python -I leaves this folder off the path
from harness import Suite  # noqa: E402

suite = Suite("form")

FORM = "form[data-join]"
JOIN_PAGES = ["", "principles/", "massie/"]

# What the made-up visitor types. Each value is unusual enough that finding it somewhere it should not
# be (the address bar, a saved setting, the page's own text) cannot be a coincidence.
#
# Nothing here belongs to anybody. The addresses use example.org, which is set aside for examples and
# can never receive mail. The phone number is made of three parts, and exchange 555 with a line from
# 0100 to 0199 is set aside for made-up numbers. It is kept in parts, and written out in each of the
# usual ways only while a test runs, so that the same number is used in every notation and no complete
# phone number is spelled out in this file.
AREA, EXCHANGE, LINE = "803", "555", "0142"


def phone(pattern="(%s) %s-%s"):
    """The made-up number, written the way `pattern` lays out its three parts."""
    return pattern % (AREA, EXCHANGE, LINE)


WHO = {"first": "Zephyrine", "last": "Quillfeather", "email": "zq.tester@example.org",
       "zip": "90210-4477", "phone": phone()}


def traces():
    """The typed values, plus the shapes they would take if packed into an address or a saved setting."""
    found = {phone("%s%s%s")}
    for value in WHO.values():
        found.update([value, quote(value), quote_plus(value)])
    return sorted(found)


# ---------- reading the page ----------

# Everything the form is showing, read in one go so that a test judges a single moment.
STATE = r"""(n) => {
  const form = document.querySelectorAll('form[data-join]')[n || 0];
  const shown = el => !!el && el.getClientRects().length > 0;
  const one = sel => form.querySelector(sel);
  const all = sel => Array.from(form.querySelectorAll(sel));
  const name = el => !el ? null
    : el.id ? el.id
    : el.hasAttribute('data-join-next') ? 'NEXT'
    : el.hasAttribute('data-join-back') ? 'BACK'
    : el.hasAttribute('data-join-submit') ? 'SUBMIT'
    : el.hasAttribute('data-join-reset') ? 'RESET'
    : el.hasAttribute('data-join-done') ? 'DONE'
    : el.hasAttribute('data-required-group') ? 'GROUP:' + el.getAttribute('data-required-group')
    : el.name ? el.name + ':' + el.value
    : el.tagName;
  const errors = {};
  all('[data-error]').forEach(e => { if (shown(e)) { errors[e.id] = e.textContent; } });
  const filled = [];
  all('input, select, textarea').forEach(el => {
    const on = (el.type === 'checkbox' || el.type === 'radio') ? el.checked : el.value !== '';
    if (on) { filled.push(name(el)); }
  });
  const status = one('[data-join-status]');
  return {
    steps: all('[data-join-step]').filter(shown).map(s => s.getAttribute('data-join-step')),
    hiddenAttr: all('[data-join-step]').filter(s => s.hidden).map(s => s.getAttribute('data-join-step')),
    tabs: all('[data-join-tab]').map(t => (t.classList.contains('is-current') ? 'current' : '')
      + (t.classList.contains('is-done') ? 'done' : '')
      + (t.hasAttribute('aria-current') ? '+' + t.getAttribute('aria-current') : '')),
    back: shown(one('[data-join-back]')),
    next: shown(one('[data-join-next]')),
    submit: shown(one('[data-join-submit]')),
    done: shown(one('[data-join-done]')),
    isDone: form.classList.contains('is-done'),
    status: status ? status.textContent : null,
    errors: errors,
    invalid: all('[aria-invalid="true"]').map(name),
    marked: all('[data-field].is-invalid').length,
    filled: filled,
    focus: name(document.activeElement),
    focusInside: form.contains(document.activeElement),
  };
}"""

# What each field holds, whichever step is showing.
VALUES = r"""() => {
  const form = document.querySelector('form[data-join]');
  const v = id => document.getElementById(id).value;
  return {
    first: v('join-first'), last: v('join-last'), email: v('join-email'),
    updates: form.querySelector('input[name=updates]').checked,
    state: v('join-state'), zip: v('join-zip'), phone: v('join-phone'),
    interests: Array.from(form.querySelectorAll('input[name=interests]:checked')).map(b => b.value),
  };
}"""

# Which control points at which message (aria-describedby). The script must leave these alone.
DESCRIBED = r"""() => Array.from(document.querySelectorAll('form[data-join] [aria-describedby]'))
  .map(el => (el.id || el.getAttribute('data-required-group')) + ' -> ' + el.getAttribute('aria-describedby'))"""

# Ask every control inside a hidden step, and every hidden button, to take the keyboard. None should.
HIDDEN_THAT_TAKE_FOCUS = r"""() => {
  const taken = [];
  const hidden = 'form[data-join] [data-join-step][hidden] :is(input, select, textarea, button, a[href]), form[data-join] button[hidden]';
  document.querySelectorAll(hidden).forEach(el => {
    el.focus();
    if (document.activeElement === el) { taken.push(el.id || el.name || el.className); }
  });
  return taken;
}"""

# Anything in the form that pokes out past the form's own padding, and whether the page scrolls sideways.
SPILL = r"""() => {
  const page = document.documentElement;
  const form = document.querySelector('form[data-join]');
  const style = getComputedStyle(form);
  const box = form.getBoundingClientRect();
  const left = box.left + parseFloat(style.borderLeftWidth) + parseFloat(style.paddingLeft);
  const right = box.right - parseFloat(style.borderRightWidth) - parseFloat(style.paddingRight);
  const spill = [];
  form.querySelectorAll('*').forEach(el => {
    if (!el.getClientRects().length) { return; }
    const r = el.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) { return; }
    if (r.right > right + 0.5 || r.left < left - 0.5) {
      spill.push((typeof el.className === 'string' && el.className ? el.className : el.tagName) + ' ' + Math.round(r.left) + '..' + Math.round(r.right));
    }
  });
  /* the form's edges are measured across the page, not the window, so that a page already scrolled
     sideways for some other reason does not read as the form sticking out */
  return { page: page.scrollWidth - page.clientWidth, width: page.clientWidth,
           formLeft: box.left + window.scrollX, formRight: box.right + window.scrollX, spill: spill };
}"""

# Boxes around the form that have been slid along inside themselves. The join panel hides whatever
# sticks out of it, and a browser will still slide such a box when a script asks for something inside
# it to be scrolled to. What then lies past the box's edge is cut off, and the visitor has no way to
# bring it back. So the answer here should always be an empty list.
SLID = r"""() => {
  const out = [];
  let box = document.querySelector('form[data-join]').parentElement;
  for (; box && box !== document.body && box !== document.documentElement; box = box.parentElement) {
    if (box.scrollLeft || box.scrollTop) { out.push(box.className + ' ' + box.scrollLeft + ',' + box.scrollTop); }
  }
  return out;
}"""

# Where things are on screen: the scroll position, the form, the header's lower edge, whatever holds the keyboard.
SPOT = r"""() => {
  const form = document.querySelector('form[data-join]').getBoundingClientRect();
  const header = document.querySelector('[data-header]');
  const active = document.activeElement;
  const box = active && active !== document.body ? active.getBoundingClientRect() : null;
  return {
    y: window.scrollY, form: form.top, formBottom: form.bottom,
    header: header ? header.getBoundingClientRect().bottom : 0,
    /* the room the stylesheet keeps clear at the top of the window when something is scrolled to */
    allowance: parseFloat(getComputedStyle(document.getElementById('main') || document.documentElement).scrollMarginTop) || 0,
    focusTop: box ? box.top : null, focusBottom: box ? box.bottom : null,
    height: window.innerHeight,
  };
}"""

# Resolves once the window has stopped scrolling (a glide can take a few hundred milliseconds).
# Watching the position alone is not enough: on a busy computer a glide can stand still for a moment
# half way, and a reading taken then is not where the page ends up. So the browser's own word is
# taken as well: from the first use on a page, a glide that has begun (a "scroll" event) counts as
# still going until the browser says it is over ("scrollend").
STILL = r"""() => new Promise(done => {
  if (window.__gliding === undefined) {
    window.__gliding = false;
    if ('onscrollend' in window) {
      window.addEventListener('scroll', e => { if (e.target === document) { window.__gliding = true; } }, true);
      window.addEventListener('scrollend', e => { if (e.target === document) { window.__gliding = false; } }, true);
    }
  }
  let last = window.scrollY, same = 0;
  const look = () => {
    if (window.scrollY === last) { same += 1; } else { same = 0; last = window.scrollY; }
    /* (a glide that never reports its end is given up on after two seconds without any movement) */
    if ((same >= 5 && !window.__gliding) || same >= 50) { window.__gliding = false; done(last); } else { setTimeout(look, 40); }
  };
  setTimeout(look, 40);
})"""

# Scroll, without gliding, so the form's top sits `top` pixels below the top of the window.
PLACE = r"""top => {
  const form = document.querySelector('form[data-join]');
  window.scrollTo({ top: window.scrollY + form.getBoundingClientRect().top - top, left: 0, behavior: 'instant' });
}"""

# Scroll the window, and nothing but the window, so that an element sits in the middle of it.
MIDDLE = r"""sel => {
  const r = document.querySelector(sel).getBoundingClientRect();
  window.scrollBy({ top: r.top + r.height / 2 - window.innerHeight / 2, left: 0, behavior: 'instant' });
}"""

# Where a press on an element should land. Waits for the page and the element to stop moving; if the
# element is outside the window (or under the header) and `mayScroll` is set, the window alone is
# scrolled by the shortest distance that shows it; then reports the middle of the element and what
# the browser says is on top at that point. The shortest distance leaves the element at the very edge
# of the window, and on a phone the site keeps a floating "where you are" pill there. A visitor who
# found a button under the pill would scroll a little further, so that is done here too: if something
# pinned to the window is on top, the element is brought to the middle of the window and looked at again.
AIM = r"""async ([sel, n, mayScroll]) => {
  const scope = n === null ? document : document.querySelectorAll('form[data-join]')[n];
  const el = scope ? scope.querySelector(sel) : null;
  if (!el) { return { problem: 'there is no such element' }; }
  if (!el.getClientRects().length) { return { problem: 'it is not showing' }; }
  const header = document.querySelector('[data-header]');
  const roof = () => (header ? header.getBoundingClientRect().bottom : 0);
  const frame = () => new Promise(next => requestAnimationFrame(next));
  const place = () => { const r = el.getBoundingClientRect(); return [window.scrollX, window.scrollY, r.left, r.top, r.width, r.height].join(' '); };
  const rest = async () => {
    let last = place(), same = 0;
    for (let i = 0; i < 300 && same < 3; i++) { await frame(); const now = place(); same = now === last ? same + 1 : 0; last = now; }
    return same >= 3;
  };
  if (!(await rest())) { return { problem: 'it never stopped moving' }; }
  let r = el.getBoundingClientRect();
  let move = 0;
  if (r.top < roof() + 4) { move = r.top - roof() - 4; }
  else if (r.bottom > window.innerHeight - 4) { move = r.bottom - window.innerHeight + 4; }
  if (move !== 0) {
    if (!mayScroll) { return { problem: 'it is not in the window: top ' + r.top + ', bottom ' + r.bottom + ', header ' + roof() + ', window ' + window.innerHeight }; }
    window.scrollBy({ top: move, left: 0, behavior: 'instant' });
    await rest();
    r = el.getBoundingClientRect();
  }
  const onTop = () => {
    const x = r.left + r.width / 2, y = r.top + r.height / 2;
    const top = document.elementFromPoint(x, y);
    return { x: x, y: y, top: top, reaches: !!top && (top === el || el.contains(top)) };
  };
  /* only for something pinned to the window, as the pill is: a card or a message lying over the
     button would still be there after scrolling, and that must be reported, not scrolled away */
  const pinned = h => {
    for (; h && h !== document.documentElement; h = h.parentElement) {
      const how = getComputedStyle(h).position;
      if (how === 'fixed' || how === 'sticky') { return true; }
    }
    return false;
  };
  /* The pill also steps aside without leaving: while a field of the form holds the keyboard it
     turns clear and lets presses through, and it comes back the moment the keyboard leaves the
     field, which a press on a button causes half way through that very press. A press begun on a
     button lying under the unseen pill is then lost. That is for the pill's owner to put right;
     here a button is first brought clear of the place where the pill sits. */
  const underPill = () => {
    const pill = document.querySelector('[data-pill]');
    if (!pill || !pill.getClientRects().length) { return false; }
    const p = pill.getBoundingClientRect();
    const x = r.left + r.width / 2, y = r.top + r.height / 2;
    return x >= p.left && x <= p.right && y >= p.top - 4 && y <= p.bottom + 4;
  };
  let at = onTop();
  if (mayScroll && ((!at.reaches && pinned(at.top)) || underPill())) {
    window.scrollBy({ top: r.top + r.height / 2 - window.innerHeight / 2, left: 0, behavior: 'instant' });
    await rest();
    r = el.getBoundingClientRect();
    at = onTop();
  }
  const name = h => !h ? 'nothing' : h.tagName.toLowerCase() + (h.id ? '#' + h.id : '') + (typeof h.className === 'string' && h.className ? '.' + h.className.trim().split(/\s+/).join('.') : '');
  return { x: at.x, y: at.y, reaches: at.reaches, under: name(at.top) };
}"""

# Whether a tick box is ticked.
TICKED = r"""([sel, n]) => (n === null ? document : document.querySelectorAll('form[data-join]')[n]).querySelector(sel).checked"""

# True while no step carries a slide-in class.
CALM = "() => !document.querySelector('form[data-join] .is-entering, form[data-join] .is-back')"

# How each step is drawn right now.
PARTS = r"""() => Array.from(document.querySelectorAll('form[data-join] [data-join-step]')).map(s => {
  const style = getComputedStyle(s);
  return { n: s.getAttribute('data-join-step'), hidden: s.hidden, display: style.display, opacity: style.opacity,
           transform: style.transform, moving: s.getAnimations().length,
           sliding: s.classList.contains('is-entering') || s.classList.contains('is-back') };
})"""

# Start a record of every slide class a step is given, when it came off, and which animation ran.
WATCH_SLIDES = r"""() => {
  window.__entrances = [];
  window.__entranceLog = [];
  window.__slides = [];
  const form = document.querySelector('form[data-join]');
  const pick = text => String(text || '').split(/\s+/).filter(c => c === 'is-entering' || c === 'is-back').sort().join('+');
  new MutationObserver(list => {
    list.forEach((m, i) => {
      const el = m.target;
      if (!el.hasAttribute('data-join-step')) { return; }
      /* several class changes can arrive together: the value after this one is the "before" of the next */
      let after = el.className;
      for (let j = i + 1; j < list.length; j++) {
        if (list[j].target === el) { after = list[j].oldValue; break; }
      }
      const was = pick(m.oldValue), now = pick(after);
      if (was === now) { return; }
      const step = el.getAttribute('data-join-step');
      if (now) { window.__entrances.push(step + ':' + now); }
      window.__entranceLog.push({ step: step, cls: now, t: performance.now() });
    });
  }).observe(form, { attributes: true, attributeFilter: ['class'], attributeOldValue: true, subtree: true });
  form.addEventListener('animationstart', e => {
    if (e.target.hasAttribute('data-join-step')) { window.__slides.push(e.target.getAttribute('data-join-step') + ':' + e.animationName); }
  }, true);
}"""

# Runs before the page's own scripts: counts every way a page can send something.
SPY = r"""(() => {
  const calls = [];
  window.__calls = calls;
  const wrap = (owner, name, label) => {
    const real = owner && owner[name];
    if (typeof real !== 'function') { return; }
    owner[name] = function () { calls.push(label); return real.apply(this, arguments); };
  };
  wrap(window, 'fetch', 'fetch');
  wrap(XMLHttpRequest.prototype, 'open', 'XMLHttpRequest.open');
  wrap(XMLHttpRequest.prototype, 'send', 'XMLHttpRequest.send');
  wrap(Navigator.prototype, 'sendBeacon', 'sendBeacon');
  wrap(HTMLFormElement.prototype, 'submit', 'form.submit');
  wrap(window, 'open', 'window.open');
  const RealSocket = window.WebSocket;
  if (RealSocket) {
    window.WebSocket = function (url, protocols) { calls.push('WebSocket'); return new RealSocket(url, protocols); };
  }
})();"""

# Everything a page can keep between visits or carry in its address, as one piece of text.
KEPT = r"""() => {
  const dump = store => { const out = {}; for (let i = 0; i < store.length; i++) { const k = store.key(i); out[k] = store.getItem(k); } return out; };
  return JSON.stringify({ local: dump(localStorage), session: dump(sessionStorage), cookie: document.cookie,
                          name: window.name, history: history.state, address: location.href });
}"""

# Runs before the page's own scripts. EDIT is a function handed the form once the whole form has
# arrived and before the site's script starts. The site's script begins by setting ALP_DATA, so
# that moment is used to note whether the change was already made.
EARLY = r"""(function () {
  var applied = false;
  function apply() {
    var form = document.querySelector('form[data-join]');
    /* the form is complete once the element that follows it exists */
    if (applied || !form || !document.querySelector('.join__nojs')) { return; }
    applied = true;
    (EDIT)(form);
  }
  new MutationObserver(apply).observe(document, { childList: true, subtree: true });
  document.addEventListener('readystatechange', apply);
  var data;
  Object.defineProperty(window, 'ALP_DATA', {
    configurable: true,
    get: function () { return data; },
    set: function (value) { data = value; window.__editedBeforeScripts = applied; }
  });
})();"""


def state(page, n=0):
    return page.evaluate(STATE, n)


def spot(page):
    return page.evaluate(SPOT)


def still(page):
    return page.evaluate(STILL)


def settled_spot(page):
    still(page)
    return spot(page)


def top_of(page, selector):
    return page.evaluate("s => document.querySelector(s).getBoundingClientRect().top", selector)


def sentence(page, selector, attr="data-msg"):
    """The sentence the page itself carries for a field: data-msg for nothing entered, data-msg-format for the wrong shape."""
    text = page.locator(selector).first.get_attribute(attr)
    assert text, "the page gives no %s for %s" % (attr, selector)
    return text


# ---------- waiting ----------

def wait_step(page, number, n=0):
    """Wait until exactly this step of the form is showing."""
    page.wait_for_function(
        """([n, k]) => {
          const form = document.querySelectorAll('form[data-join]')[n];
          const showing = Array.from(form.querySelectorAll('[data-join-step]')).filter(s => s.getClientRects().length);
          return showing.length === 1 && showing[0].getAttribute('data-join-step') === k;
        }""", arg=[n, str(number)])


def wait_status(page, text, n=0):
    """Wait until the spoken status line holds exactly this sentence."""
    page.wait_for_function(
        """([n, t]) => {
          const line = document.querySelectorAll('form[data-join]')[n].querySelector('[data-join-status]');
          return !!line && line.textContent === t;
        }""", arg=[n, text])


def wait_error(page, error_id, text):
    """Wait until one field's message is showing exactly this sentence."""
    page.wait_for_function(
        "([id, t]) => { const e = document.getElementById(id); return !!e && !e.hidden && e.textContent === t; }",
        arg=[error_id, text])


def wait_no_error(page, error_id):
    """Wait until one field's message is put away and emptied."""
    page.wait_for_function(
        "id => { const e = document.getElementById(id); return !!e && e.hidden && e.textContent === ''; }", arg=error_id)


def wait_done(page, n=0):
    page.wait_for_function(
        """n => {
          const form = document.querySelectorAll('form[data-join]')[n];
          const panel = form.querySelector('[data-join-done]');
          return form.classList.contains('is-done') && (!panel || panel.getClientRects().length > 0);
        }""", arg=n)


def settle(page):
    """Wait for a step's slide-in to end (the script takes its class off when it does)."""
    page.wait_for_function(CALM)


# ---------- doing what a visitor does ----------

def to_form(page):
    """Bring the form's top to just below the header, by scrolling the window as a visitor would."""
    place(page, 100)


def place(page, top):
    """Put the form's top `top` pixels below the top of the window (a negative number puts it above)."""
    page.set_default_timeout(15000)
    page.evaluate(PLACE, top)
    still(page)


def retype(page, selector, text):
    """Replace a field's text with real key presses, as a visitor would. (page.fill() adds to an email
    field instead of replacing it in the Firefox this suite drives, so it is not used anywhere here.)"""
    page.locator(selector).focus()
    page.keyboard.press("Control+A")
    page.keyboard.press("Delete")
    if text:
        page.keyboard.type(text)


DOUBLE_PRESS_S = 0.7          # comfortably longer than the half second the form treats as one double press


def press(page, selector, n=None, scroll=True, touch=False):
    """A real mouse press and release on an element, the way a visitor makes one. If the element is
    outside the window, the window is scrolled first, and only the window. `n` picks one form when
    the page has several.

    The test driver's own click() is not used anywhere in this file. Before it clicks, it scrolls the
    target towards the middle of every box the target sits in. One of those boxes is the join panel,
    which hides what sticks out of it, so the driver slides the form about inside the panel in a way
    no visitor can and no script of the site's asked for, and the tests would then be measuring the
    driver."""
    at = page.evaluate(AIM, [selector, n, scroll])
    assert "problem" not in at, "cannot press %s: %s" % (selector, at["problem"])
    assert at["reaches"], "a press on %s would land on %s instead" % (selector, at["under"])
    not_a_double_press(page, at["x"], at["y"])
    if touch:
        page.touchscreen.tap(at["x"], at["y"])
    else:
        page.mouse.click(at["x"], at["y"])


def not_a_double_press(page, x, y):
    """Two presses on one spot with no pause between them are a double click, and the form answers a
    double click once (see "one press, one move"). A visitor who means two presses leaves a moment
    between them. This driver is far quicker than any visitor, so when a press would follow the last
    one on nearly the same spot, it waits that moment first. (The tests about double presses do not
    come through here: they use press_twice.)"""
    last = getattr(page, "last_press", None)
    if last and abs(x - last[0]) < 40 and abs(y - last[1]) < 40:
        waited = time.monotonic() - last[2]
        if waited < DOUBLE_PRESS_S:
            page.wait_for_timeout(int((DOUBLE_PRESS_S - waited) * 1000))
    page.last_press = (x, y, time.monotonic())


def press_at(page, selector):
    """The same press, for tests about where the page sits: the element must already be in the window,
    and nothing at all is scrolled to reach it."""
    press(page, selector, scroll=False)


def set_box(page, selector, ticked, n=None):
    """Press a tick box so that it ends up ticked (or not), and make sure the press took."""
    if page.evaluate(TICKED, [selector, n]) != ticked:
        press(page, selector, n)
    assert page.evaluate(TICKED, [selector, n]) is ticked, selector


def fill_step_1(page):
    retype(page, "#join-first", WHO["first"])
    retype(page, "#join-last", WHO["last"])
    retype(page, "#join-email", WHO["email"])


def to_step_2(page):
    fill_step_1(page)
    page.keyboard.press("Enter")       # Enter in a text field is Continue
    wait_step(page, 2)


def fill_step_2(page, state_name="Texas"):
    page.select_option("#join-state", label=state_name)
    retype(page, "#join-zip", WHO["zip"])


def to_step_3(page):
    to_step_2(page)
    fill_step_2(page)
    page.keyboard.press("Enter")
    wait_step(page, 3)


def tick(page, value, n=0):
    """Tick one of the interest boxes on the last step."""
    set_box(page, "input[name=interests][value='%s']" % value, True, n)


def tab_walk(page, presses):
    """Press Tab a number of times and name what holds the keyboard after each press, for as long as
    it stays inside the form."""
    seen = []
    for _ in range(presses):
        page.keyboard.press("Tab")
        s = state(page)
        if not s["focusInside"]:
            break
        seen.append(s["focus"])
    return seen


def before_scripts(page, edit):
    """Reload the page with a change made to the form after its HTML has arrived and before the site's
    script runs. `edit` is a JavaScript function that is handed the form. This is how a test stands in
    for a page that left a piece out, or that arrived in the wrong state."""
    page.set_default_timeout(15000)
    page.context.add_init_script(EARLY.replace("EDIT", edit))
    page.reload(wait_until="load")
    page.wait_for_timeout(350)
    assert page.evaluate("window.__editedBeforeScripts") is True, "the page was not changed before its script ran"


def assert_first_step(s):
    """Step 1 showing and nothing else: no later step, no Back, no final button, no messages."""
    assert s["steps"] == ["1"] and s["hiddenAttr"] == ["2", "3"], s
    assert s["tabs"] == ["current+step", "", ""], s
    assert s["next"] and not s["back"] and not s["submit"], s
    assert not s["done"] and not s["isDone"], s
    assert s["status"] == "" and s["errors"] == {} and s["invalid"] == [] and s["marked"] == 0, s


def assert_step_whole(page, number):
    """The named step is fully shown (not faded, not shifted, not mid-slide) and every other step is put away."""
    for part in page.evaluate(PARTS):
        if part["n"] == str(number):
            assert not part["hidden"] and part["display"] != "none", part
            assert part["opacity"] == "1" and part["transform"] == "none", part
            assert part["moving"] == 0 and not part["sliding"], part
        else:
            assert part["hidden"] and part["display"] == "none", part


# ---------- one step at a time ----------

def only_step_one(page):
    page.set_default_timeout(15000)
    assert page.locator(FORM).count() == 1
    s = state(page)
    assert_first_step(s)
    assert s["filled"] == [], s
    assert page.evaluate(HIDDEN_THAT_TAKE_FOCUS) == []


for _path in JOIN_PAGES:
    suite.test("at load only step 1 shows: %s" % (_path or "home page"), path=_path)(only_step_one)


@suite.test("a form that arrives in the wrong state is put back on step 1")
def _(page):
    # the page (or a tab the browser restored) shows step 3, the final button and the result panel
    before_scripts(page, """function (form) {
      var steps = form.querySelectorAll('[data-join-step]');
      var tabs = form.querySelectorAll('[data-join-tab]');
      steps[0].hidden = true;  steps[0].classList.remove('is-current');
      steps[2].hidden = false; steps[2].classList.add('is-current');
      tabs[0].classList.remove('is-current'); tabs[0].removeAttribute('aria-current');
      tabs[1].classList.add('is-done');
      tabs[2].classList.add('is-current'); tabs[2].setAttribute('aria-current', 'step');
      form.querySelector('[data-join-back]').hidden = false;
      form.querySelector('[data-join-next]').hidden = true;
      form.querySelector('[data-join-submit]').hidden = false;
      form.querySelector('[data-join-done]').hidden = false;
      form.classList.add('is-done');
    }""")
    assert_first_step(state(page))
    assert page.evaluate("document.querySelector('form[data-join] [data-join-step=\"1\"]').classList.contains('is-current')")


@suite.test("the Tab key cannot reach a hidden step")
def _(page):
    to_form(page)
    later = ("join-state", "join-zip", "join-phone", "BACK", "SUBMIT")

    page.locator("#join-first").focus()
    seen = tab_walk(page, 9)
    assert seen[:4] == ["join-last", "join-email", "updates:yes", "NEXT"], seen
    assert not [name for name in seen if name in later or name.startswith("interests")], seen
    assert page.evaluate(HIDDEN_THAT_TAKE_FOCUS) == []

    to_step_2(page)
    assert state(page)["focus"] == "join-state"
    seen = tab_walk(page, 9)
    assert seen[:4] == ["join-zip", "join-phone", "BACK", "NEXT"], seen
    assert not [name for name in seen if name in ("join-first", "join-last", "join-email", "SUBMIT") or name.startswith(("interests", "updates"))], seen
    assert page.evaluate(HIDDEN_THAT_TAKE_FOCUS) == []

    fill_step_2(page)
    page.keyboard.press("Enter")
    wait_step(page, 3)
    assert state(page)["focus"] == "interests:Voter"
    seen = tab_walk(page, 14)
    assert [name for name in seen if name.startswith("interests")] == [
        "interests:Volunteer", "interests:Donor", "interests:Run As A Candidate", "interests:State Chapter Leadership",
        "interests:Phone Banking", "interests:Staff/Admin", "interests:Fundraiser", "interests:Staying Informed",
        "interests:Other (Email Us With Context)"], seen
    assert seen[9:11] == ["BACK", "SUBMIT"], seen
    assert not [name for name in seen if name.startswith(("join-", "updates")) or name == "NEXT"], seen
    assert page.evaluate(HIDDEN_THAT_TAKE_FOCUS) == []


# ---------- checking what was typed ----------

@suite.test("Continue on an empty step names every missing field")
def _(page):
    to_form(page)
    described = page.evaluate(DESCRIBED)
    missing = {"join-first-error": sentence(page, "#join-first"), "join-last-error": sentence(page, "#join-last"),
               "join-email-error": sentence(page, "#join-email")}
    retype(page, "#join-last", "   ")                                        # nothing but spaces is still nothing

    press(page, "[data-join-next]")
    wait_status(page, "3 fields need attention.")
    s = state(page)
    assert s["steps"] == ["1"] and s["tabs"] == ["current+step", "", ""], s
    assert s["errors"] == missing, s
    assert s["invalid"] == ["join-first", "join-last", "join-email"], s      # and not the optional news box
    assert s["marked"] == 3, s
    assert s["focus"] == "join-first", s                                     # the first problem takes the keyboard
    assert page.evaluate("Array.from(document.querySelectorAll('form[data-join] [data-field].is-invalid')).map(w => w.querySelector('input, select').id)") \
        == ["join-first", "join-last", "join-email"]
    assert page.evaluate(DESCRIBED) == described                             # each control still points at its message

    # the first character typed makes that field right, and its message goes at once
    page.keyboard.type("Z")
    s = state(page)
    assert list(s["errors"]) == ["join-last-error", "join-email-error"] and s["invalid"] == ["join-last", "join-email"], s
    assert s["marked"] == 2, s
    assert page.evaluate("(() => { const e = document.getElementById('join-first-error'); return [e.hidden, e.textContent]; })()") == [True, ""]
    page.keyboard.type("ephyrine")

    # Continue again: two left, and the keyboard goes to the first of those
    press(page, "[data-join-next]")
    wait_status(page, "2 fields need attention.")
    s = state(page)
    assert s["focus"] == "join-last" and list(s["errors"]) == ["join-last-error", "join-email-error"] and s["steps"] == ["1"], s

    retype(page, "#join-last", WHO["last"])
    press(page, "[data-join-next]")
    wait_status(page, "1 field needs attention.")
    s = state(page)
    assert s["focus"] == "join-email" and s["errors"] == {"join-email-error": missing["join-email-error"]}, s

    # the step passes: the status line is cleared and step 2 takes over
    retype(page, "#join-email", WHO["email"])
    press(page, "[data-join-next]")
    wait_step(page, 2)
    s = state(page)
    assert s["status"] == "" and s["errors"] == {} and s["invalid"] == [] and s["marked"] == 0, s
    assert s["tabs"] == ["done", "current+step", ""], s
    assert s["back"] and s["next"] and not s["submit"], s
    assert s["focus"] == "join-state", s
    assert page.evaluate(DESCRIBED) == described


@suite.test("a mistyped email is refused, then accepted once corrected")
def _(page):
    to_form(page)
    nothing = sentence(page, "#join-email")
    shape = sentence(page, "#join-email", "data-msg-format")
    assert nothing != shape
    retype(page, "#join-first", WHO["first"])
    retype(page, "#join-last", WHO["last"])

    # nothing entered is one sentence...
    page.locator("#join-email").focus()
    page.keyboard.press("Enter")
    wait_error(page, "join-email-error", nothing)

    # ...the wrong shape is another: no @, no dot after it, two @, a space inside, nothing before the @,
    # an empty part, one letter after the last dot, nothing after the last dot
    for bad in ["plainaddress", "zq@example", "zq@@example.org", "zq tester@example.org", "@example.org",
                "zq@.org", "zq@example.o", "zq@example.org."]:
        retype(page, "#join-email", bad)
        page.keyboard.press("Enter")
        wait_error(page, "join-email-error", shape)
        s = state(page)
        assert s["errors"] == {"join-email-error": shape}, (bad, s)
        assert s["invalid"] == ["join-email"] and s["marked"] == 1, (bad, s)
        assert s["steps"] == ["1"] and s["focus"] == "join-email", (bad, s)

    # the message goes while typing, at the very keystroke that makes the address whole
    retype(page, "#join-email", "zq@example")
    page.keyboard.type(".o")
    assert state(page)["errors"] == {"join-email-error": shape}
    page.keyboard.type("r")
    s = state(page)
    assert s["errors"] == {} and s["invalid"] == [] and s["marked"] == 0, s
    # a field that is no longer marked is left in peace while it is edited
    page.keyboard.press("Backspace")
    assert state(page)["errors"] == {}

    # whole addresses: plain; with spaces around it (they are not part of it); with dots and a plus before
    # the @; with a host of three parts; and with the shortest ending there is, two letters. The last two
    # are made from the plain one while the test runs, so that every address spelled out in this file is
    # an example.org one.
    plain = "zq@example.org"
    several_parts = plain.replace("@", "@mail.")
    two_letter_ending = plain[:-1]
    assert several_parts.count(".") == 2 and two_letter_ending.endswith(".or")
    for good in [plain, "  %s  " % plain, "zq.tester+news@example.org", several_parts, two_letter_ending]:
        retype(page, "#join-email", good)
        page.keyboard.press("Enter")
        wait_step(page, 2)
        s = state(page)
        assert s["errors"] == {} and s["invalid"] == [] and s["status"] == "", (good, s)
        press(page, "[data-join-back]")
        wait_step(page, 1)


@suite.test("a ZIP code must be 5 digits or ZIP+4")
def _(page):
    to_form(page)
    to_step_2(page)
    nothing = sentence(page, "#join-zip")
    shape = sentence(page, "#join-zip", "data-msg-format")
    assert nothing != shape
    page.select_option("#join-state", label="Texas")

    page.locator("#join-zip").focus()
    page.keyboard.press("Enter")
    wait_error(page, "join-zip-error", nothing)
    assert state(page)["steps"] == ["2"]

    for bad in ["1234", "123456", "12345-678", "12345-67890", "1234a", "12345 6789", "123456789", "abcde"]:
        retype(page, "#join-zip", bad)
        page.keyboard.press("Enter")
        wait_error(page, "join-zip-error", shape)
        s = state(page)
        assert s["errors"] == {"join-zip-error": shape} and s["invalid"] == ["join-zip"], (bad, s)
        assert s["steps"] == ["2"] and s["focus"] == "join-zip", (bad, s)

    for good in ["78701", "78701-1234", "  78701  "]:
        retype(page, "#join-zip", good)
        assert state(page)["errors"] == {}, good          # the message went while typing
        page.keyboard.press("Enter")
        wait_step(page, 3)
        press(page, "[data-join-back]")
        wait_step(page, 2)


@suite.test("a phone number is optional but must be whole when given")
def _(page):
    to_form(page)
    to_step_2(page)
    shape = sentence(page, "#join-phone", "data-msg-format")
    fill_step_2(page)

    # seven digits, nine digits, no digits
    for bad in ["%s-%s" % (EXCHANGE, LINE), phone()[:-1], "phone me later"]:
        retype(page, "#join-phone", bad)
        page.keyboard.press("Enter")
        wait_error(page, "join-phone-error", shape)
        s = state(page)
        assert s["errors"] == {"join-phone-error": shape} and s["invalid"] == ["join-phone"], (bad, s)
        assert s["steps"] == ["2"] and s["focus"] == "join-phone", (bad, s)
        assert s["status"] == "1 field needs attention." or s["status"] == "", (bad, s)   # (said again after a pause)

    # left blank, blank but for spaces, and the usual ways of writing ten or more digits: run together,
    # with brackets, dots, spaces, a country code, and the long dash a pasted number often carries
    for good in ["", "   ", phone("%s%s%s"), phone("(%s) %s-%s"), phone("%s.%s.%s"), phone("%s %s %s"),
                 phone("+1 %s %s %s"), phone("%s–%s–%s")]:
        retype(page, "#join-phone", good)
        assert state(page)["errors"] == {}, good
        page.keyboard.press("Enter")
        wait_step(page, 3)
        press(page, "[data-join-back]")
        wait_step(page, 2)


@suite.test("International makes the ZIP code optional, a state makes it required again")
def _(page):
    to_form(page)
    to_step_2(page)
    nothing = sentence(page, "#join-zip")
    shape = sentence(page, "#join-zip", "data-msg-format")
    required = "document.getElementById('join-zip').required"
    chosen = "document.getElementById('join-state').value"
    assert page.evaluate(required) is True

    # real key presses on the closed list: End jumps to its last entry, International
    page.locator("#join-state").focus()
    page.keyboard.press("End")
    assert page.evaluate(chosen) == "International"
    assert page.evaluate(required) is False
    press(page, "[data-join-next]")             # no ZIP code at all
    wait_step(page, 3)
    press(page, "[data-join-back]")
    wait_step(page, 2)
    retype(page, "#join-zip", "SW1A 1AA")                 # a postcode of any shape
    page.keyboard.press("Enter")
    wait_step(page, 3)
    press(page, "[data-join-back]")
    wait_step(page, 2)

    # a state again (one entry up, by key): the same answer is now the wrong shape
    page.locator("#join-state").focus()
    page.keyboard.press("ArrowUp")
    assert page.evaluate(chosen) == "Armed Forces Pacific"
    assert page.evaluate(required) is True
    assert state(page)["errors"] == {}                    # nothing is said until the visitor asks to go on
    press(page, "[data-join-next]")
    wait_error(page, "join-zip-error", shape)
    s = state(page)
    assert s["steps"] == ["2"] and s["invalid"] == ["join-zip"] and s["focus"] == "join-zip", s

    # while that message shows, the state list alone settles it, in both directions
    page.select_option("#join-state", label="International")
    wait_no_error(page, "join-zip-error")
    s = state(page)
    assert s["errors"] == {} and s["invalid"] == [] and s["marked"] == 0, s
    assert page.evaluate(required) is False
    page.select_option("#join-state", label="Ohio")
    assert page.evaluate(required) is True
    assert state(page)["errors"] == {}
    press(page, "[data-join-next]")
    wait_error(page, "join-zip-error", shape)

    # emptied, it is the other sentence; and International clears that one too
    retype(page, "#join-zip", "")
    wait_error(page, "join-zip-error", nothing)
    page.select_option("#join-state", label="International")
    wait_no_error(page, "join-zip-error")
    press(page, "[data-join-next]")
    wait_step(page, 3)


@suite.test("a page that comes back with answers in place has its ZIP rule read again")
def _(page):
    to_form(page)
    required = "document.getElementById('join-zip').required"
    assert page.evaluate(required) is True
    # a browser that restores a page puts the old answers back without telling the page's script
    page.evaluate("document.getElementById('join-state').value = 'International'")
    assert page.evaluate(required) is True
    page.evaluate("window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true }))")
    assert page.evaluate(required) is False


@suite.test("after a reload that brings the answers back, the form is on step 1 and the ZIP rule fits them",
            engines=("firefox",))
def _(page):
    to_form(page)
    to_step_2(page)
    page.locator("#join-state").focus()
    page.keyboard.press("End")
    retype(page, "#join-zip", "SW1A 1AA")
    page.reload(wait_until="load")
    page.wait_for_timeout(350)
    kept = page.evaluate(VALUES)
    # Firefox puts typed answers back after a reload. The test means something only when it has.
    assert kept["first"] == WHO["first"] and kept["state"] == "International" and kept["zip"] == "SW1A 1AA", kept
    assert_first_step(state(page))
    assert page.evaluate("document.getElementById('join-zip').required") is False
    press(page, "[data-join-next]")
    wait_step(page, 2)
    press(page, "[data-join-next]")
    wait_step(page, 3)


@suite.test("tabbing through untouched fields shows nothing; a changed field is checked on leaving")
def _(page):
    to_form(page)
    shape = sentence(page, "#join-email", "data-msg-format")
    page.locator("#join-first").focus()
    for _ in range(4):
        page.keyboard.press("Tab")
    s = state(page)
    assert s["focus"] == "NEXT" and s["errors"] == {} and s["invalid"] == [] and s["status"] == "", s

    # changed and wrong: quiet while typing, checked on the way out, and the keyboard is not pulled back
    retype(page, "#join-email", "nope")
    assert state(page)["errors"] == {}
    page.keyboard.press("Tab")
    wait_error(page, "join-email-error", shape)
    s = state(page)
    assert s["errors"] == {"join-email-error": shape} and s["invalid"] == ["join-email"], s
    assert s["focus"] == "updates:yes" and s["status"] == "", s

    # typed and then emptied counts as changed too
    retype(page, "#join-first", "Z")
    page.keyboard.press("Backspace")
    page.keyboard.press("Tab")
    wait_error(page, "join-first-error", sentence(page, "#join-first"))

    # changed and right: nothing to say
    retype(page, "#join-last", WHO["last"])
    page.keyboard.press("Tab")
    s = state(page)
    assert "join-last-error" not in s["errors"] and "join-last" not in s["invalid"], s


@suite.test("a press that lands while a wrong field is being left is not lost")
def _(page):
    # A message appearing under the field pushes everything below it down. If that happened while the
    # mouse button was down, the box or button would slide out from under the pointer and the press
    # would do nothing. So the check waits for the press to finish.
    place(page, 140)
    shape = sentence(page, "#join-email", "data-msg-format")
    retype(page, "#join-email", "nope")                  # changed and wrong, keyboard still in it
    press_at(page, FORM + " input[name=updates]")
    wait_error(page, "join-email-error", shape)          # the check did run, once the press was over
    assert page.evaluate(VALUES)["updates"] is True      # and the box was ticked by that one press

    # the same with Continue: one press is enough
    retype(page, "#join-first", WHO["first"])
    retype(page, "#join-last", WHO["last"])
    retype(page, "#join-email", WHO["email"])
    press_at(page, "[data-join-next]")
    wait_step(page, 2)

    # and with Back, which then shows step 1 without a word about the phone number
    fill_step_2(page)
    retype(page, "#join-phone", "5")
    press_at(page, "[data-join-back]")
    wait_step(page, 1)
    s = state(page)
    assert s["errors"] == {} and s["invalid"] == [] and s["marked"] == 0, s


# ---------- one press, one move ----------

# What lies under a point of the window, and whether the form is still waiting for the pointer to move.
UNDER = r"""([x, y]) => {
  const form = document.querySelector('form[data-join]');
  const fine = form.querySelector('.form__fine');
  const top = document.elementFromPoint(x, y);
  const inside = sel => !!top && !!top.closest(sel);
  const box = fine.getBoundingClientRect();
  return { next: inside('[data-join-next]'), news: inside('label.check'), link: inside('a'), fine: inside('.form__fine'),
           overFine: x >= box.left && x <= box.right && y >= box.top && y <= box.bottom,
           fineTakesPointer: getComputedStyle(fine).pointerEvents !== 'none',
           settling: form.classList.contains('is-settling'),
           card: !!document.querySelector('.pop.is-open, dialog[open]') };
}"""


def spot_of(page, selector, up=0):
    """The point a press on an element lands on: its middle, or `up` pixels above its middle."""
    at = page.evaluate(AIM, [selector, None, True])
    assert "problem" not in at and at["reaches"], (selector, at)
    return at["x"], at["y"] - up


def press_twice(page, x, y, touch=False):
    """A double click: two presses on one spot with no pause between them, the second landing on whatever
    is under the pointer by then. With `touch` it is a double tap of a finger."""
    if touch:
        page.touchscreen.tap(x, y)
        page.touchscreen.tap(x, y)
    else:
        page.mouse.dblclick(x, y)


def double_press_on_a_phone(page, touch):
    to_form(page)
    start = page.url
    fill_step_1(page)

    # Continue is as wide as the form here, and step 2 is a little shorter than step 1, so the second
    # press lands on Continue again. Step 2 must not be checked before anyone has seen it.
    x, y = spot_of(page, "[data-join-next]")
    press_twice(page, x, y, touch)
    wait_step(page, 2)
    page.wait_for_timeout(600)                           # a late answer to the second press would show by now
    assert page.evaluate(UNDER, [x, y])["next"]          # (the second press did land on Continue)
    s = state(page)
    assert s["steps"] == ["2"] and s["errors"] == {} and s["status"] == "" and s["invalid"] == [], s
    assert s["focus"] == "join-state", s                 # and the keyboard stays where the step put it

    # Back: step 1 is taller by the news box, which arrives where the upper part of Back was. The
    # second press must not tick it.
    x, y = spot_of(page, "[data-join-back]", up=14)
    press_twice(page, x, y, touch)
    wait_step(page, 1)
    page.wait_for_timeout(600)
    assert page.evaluate(UNDER, [x, y])["news"]          # (the second press did land on the news box)
    assert page.evaluate(VALUES)["updates"] is False
    s = state(page)
    assert s["steps"] == ["1"] and s["errors"] == {} and s["focus"] == "join-first", s

    # A press on that same spot a moment later is a press like any other.
    if touch:
        page.touchscreen.tap(x, y)
    else:
        page.mouse.click(x, y)
    assert page.evaluate(VALUES)["updates"] is True
    assert page.url == start


@suite.test("on a phone a double press moves one step and its second press touches nothing",
            width=375, height=812, mobile=True)
def _(page):
    double_press_on_a_phone(page, touch=False)


@suite.test("on a phone a double tap moves one step and its second tap touches nothing",
            width=375, height=812, mobile=True, engines=("chromium",))
def _(page):
    double_press_on_a_phone(page, touch=True)


@suite.test("a double click on Continue opens nothing and checks nothing")
def _(page):
    # On a wide screen the second click of a double click on Continue lands on the small print that
    # slides up under the pointer, where the link to the official form is.
    place(page, 140)
    start = page.url
    opened = []
    page.context.on("page", lambda tab: opened.append(tab.url))
    fill_step_1(page)
    x, y = spot_of(page, "[data-join-next]")
    press_twice(page, x, y)
    wait_step(page, 2)
    page.wait_for_timeout(600)
    assert page.evaluate(UNDER, [x, y])["overFine"]      # (the small print did arrive under the pointer)
    s = state(page)
    assert s["steps"] == ["2"] and s["errors"] == {} and s["status"] == "", s
    assert s["focus"] == "join-state", s
    assert opened == [] and page.url == start, (opened, page.url)

    # the same on the way out of step 2: step 3 is not checked by the second click
    fill_step_2(page)
    x, y = spot_of(page, "[data-join-next]")
    press_twice(page, x, y)
    wait_step(page, 3)
    page.wait_for_timeout(600)
    s = state(page)
    assert s["steps"] == ["3"] and s["errors"] == {} and s["status"] == "" and not s["isDone"], s
    assert page.evaluate(VALUES)["interests"] == []
    assert opened == [] and page.url == start, (opened, page.url)


@suite.test("small print that slides under a resting pointer is not treated as pointed at")
def _(page):
    # Step 2 is shorter than step 1, so after a press on Continue the small print under the buttons
    # comes to rest under the pointer. Its link must not count as pointed at (the site would open the
    # link's preview on top of the buttons) until the pointer really moves.
    place(page, 140)
    fill_step_1(page)
    x, y = spot_of(page, "[data-join-next]")
    page.mouse.click(x, y)
    wait_step(page, 2)
    settle(page)
    page.wait_for_timeout(900)                           # longer than the site waits before it shows a preview
    u = page.evaluate(UNDER, [x, y])
    assert u["overFine"], u                              # (the small print did arrive under the pointer)
    assert u["settling"] and not u["fineTakesPointer"], u
    assert not u["fine"] and not u["link"] and not u["card"], u
    assert page.evaluate(UNDER, [x, y - 44])["next"]     # Continue itself is not covered by anything

    page.mouse.move(x + 2, y + 1)                        # a twitch is not a move
    assert page.evaluate(UNDER, [x, y])["settling"]
    page.mouse.move(x + 14, y)                           # a move is: the small print answers the pointer again
    u = page.evaluate(UNDER, [x + 14, y])
    assert not u["settling"] and u["fineTakesPointer"] and u["fine"], u

    # a step changed from the keyboard does the same, wherever the pointer happens to lie
    fill_step_2(page)
    page.keyboard.press("Enter")
    wait_step(page, 3)
    u = page.evaluate(UNDER, [x, y])
    assert u["settling"] and not u["fineTakesPointer"], u
    page.mouse.move(x + 40, y + 40)
    page.mouse.move(x + 80, y + 80)
    assert not page.evaluate(UNDER, [x, y])["settling"]

    # On a screen with both a mouse and touch, a finger gives no warning before it lands: the first
    # touch anywhere ends the wait, so a tap on the link is not lost. (A mouse press does not: one made
    # without moving first is the second half of a double click.)
    press(page, "[data-join-back]")
    wait_step(page, 2)
    assert page.evaluate(UNDER, [x, y])["settling"]
    down = "t => document.body.dispatchEvent(new PointerEvent('pointerdown', { pointerType: t, bubbles: true }))"
    page.evaluate(down, "mouse")
    assert page.evaluate(UNDER, [x, y])["settling"]
    page.evaluate(down, "touch")
    u = page.evaluate(UNDER, [x, y])
    assert not u["settling"] and u["fineTakesPointer"], u


def hold_enter(page):
    """Press Enter and keep it down long enough for the keyboard to start repeating it."""
    page.keyboard.down("Enter")
    for _ in range(4):
        page.wait_for_timeout(40)
        page.keyboard.down("Enter")                      # a key that is already down reports a repeat
    page.keyboard.up("Enter")


@suite.test("Enter held down is one Continue, however long it is held")
def _(page):
    to_form(page)
    fill_step_1(page)
    hold_enter(page)                                     # the keyboard is in the email field
    wait_step(page, 2)
    page.wait_for_timeout(300)
    s = state(page)
    assert s["steps"] == ["2"] and s["errors"] == {} and s["status"] == "", s

    fill_step_2(page)
    hold_enter(page)                                     # in the ZIP field: step 3 opens with the keyboard on a tick box
    wait_step(page, 3)
    page.wait_for_timeout(300)
    s = state(page)
    assert s["steps"] == ["3"] and s["errors"] == {} and s["status"] == "" and not s["isDone"], s

    # let go and pressed again, Enter is heard as ever: the last step is checked
    page.keyboard.press("Enter")
    wait_status(page, "1 field needs attention.")


@suite.test("on a phone the whole path works by touch", width=375, height=812, mobile=True, engines=("chromium",))
def _(page):
    def tap(selector):
        press(page, selector, touch=True)

    to_form(page)
    shape = sentence(page, "#join-email", "data-msg-format")
    retype(page, "#join-first", WHO["first"])
    retype(page, "#join-last", WHO["last"])
    retype(page, "#join-email", "nope")                  # wrong, and the keyboard is still in it
    tap(FORM + " label.check")                           # one tap ticks the news box although a message appears above it
    wait_error(page, "join-email-error", shape)
    assert page.evaluate(VALUES)["updates"] is True
    retype(page, "#join-email", WHO["email"])
    tap("[data-join-next]")
    wait_step(page, 2)
    page.select_option("#join-state", label="Texas")
    retype(page, "#join-zip", WHO["zip"])
    tap("[data-join-next]")
    wait_step(page, 3)
    tap(FORM + " input[name=interests][value='Donor']")
    tap(FORM + " input[name=interests][value='Phone Banking']")
    assert page.evaluate(VALUES)["interests"] == ["Donor", "Phone Banking"]
    tap("[data-join-submit]")
    wait_done(page)
    assert state(page)["focus"] == "DONE"
    tap("[data-join-reset]")
    wait_step(page, 1)
    assert state(page)["filled"] == []


# ---------- moving between steps ----------

@suite.test("Back keeps everything typed and checks nothing")
def _(page):
    to_form(page)
    fill_step_1(page)
    set_box(page, FORM + " input[name=updates]", True)
    press(page, "[data-join-next]")
    wait_step(page, 2)

    # a half-finished, wrong answer on step 2, with the keyboard still in it
    page.select_option("#join-state", label="Ohio")
    retype(page, "#join-zip", "12")
    press(page, "[data-join-back]")
    wait_step(page, 1)
    s = state(page)
    assert s["errors"] == {} and s["invalid"] == [] and s["marked"] == 0 and s["status"] == "", s
    assert s["tabs"] == ["current+step", "", ""], s        # a step that was left by Back is not "done"
    assert s["next"] and not s["back"] and not s["submit"], s
    assert s["focus"] == "join-first", s
    wrong = {"first": WHO["first"], "last": WHO["last"], "email": WHO["email"], "updates": True,
             "state": "Ohio", "zip": "12", "phone": "", "interests": []}
    assert page.evaluate(VALUES) == wrong

    # forward again: the wrong answer is still there, and still nobody has complained about it
    press(page, "[data-join-next]")
    wait_step(page, 2)
    s = state(page)
    assert s["errors"] == {} and s["invalid"] == [], s
    assert page.evaluate(VALUES) == wrong

    # all the way to the last step and back to the first: nothing is lost on the way
    retype(page, "#join-zip", WHO["zip"])
    retype(page, "#join-phone", WHO["phone"])
    press(page, "[data-join-next]")
    wait_step(page, 3)
    tick(page, "Donor")
    tick(page, "Staff/Admin")
    full = {"first": WHO["first"], "last": WHO["last"], "email": WHO["email"], "updates": True,
            "state": "Ohio", "zip": WHO["zip"], "phone": WHO["phone"], "interests": ["Donor", "Staff/Admin"]}
    press(page, "[data-join-back]")
    wait_step(page, 2)
    s = state(page)
    assert s["tabs"] == ["done", "current+step", ""] and s["focus"] == "join-state", s
    press(page, "[data-join-back]")
    wait_step(page, 1)
    assert page.evaluate(VALUES) == full
    press(page, "[data-join-next]")
    wait_step(page, 2)
    press(page, "[data-join-next]")
    wait_step(page, 3)
    assert page.evaluate(VALUES) == full
    s = state(page)
    assert s["errors"] == {} and s["invalid"] == [] and s["tabs"] == ["done", "done", "current+step"], s


@suite.test("Enter moves on only when the step is right, and never leaves the page")
def _(page):
    to_form(page)
    start = page.url
    moves = []
    page.on("framenavigated", lambda frame: moves.append(frame.url))

    # nothing typed: Enter in a field is Continue, and Continue refuses
    page.locator("#join-first").focus()
    page.keyboard.press("Enter")
    wait_status(page, "3 fields need attention.")
    s = state(page)
    assert s["steps"] == ["1"] and len(s["errors"]) == 3 and s["focus"] == "join-first", s

    # the step is right: Enter in any of its fields goes on (here the first field, not the last)
    fill_step_1(page)
    page.locator("#join-first").focus()
    page.keyboard.press("Enter")
    wait_step(page, 2)
    assert state(page)["status"] == ""

    page.select_option("#join-state", label="Texas")
    retype(page, "#join-zip", "1")
    page.keyboard.press("Enter")
    wait_status(page, "1 field needs attention.")
    s = state(page)
    assert s["steps"] == ["2"] and list(s["errors"]) == ["join-zip-error"], s
    retype(page, "#join-zip", WHO["zip"])
    page.keyboard.press("Enter")
    wait_step(page, 3)

    # on the last step Enter is the final button, and it checks like the final button
    assert state(page)["focus"] == "interests:Voter"
    page.keyboard.press("Enter")
    wait_status(page, "1 field needs attention.")
    s = state(page)
    assert s["steps"] == ["3"] and not s["isDone"] and list(s["errors"]) == ["join-interests-error"], s
    page.keyboard.press("Space")                          # tick the box that holds the keyboard
    page.keyboard.press("Enter")
    wait_done(page)

    # a script that tries to push the form through is checked like anyone else
    press(page, "[data-join-reset]")
    wait_step(page, 1)
    page.evaluate("document.querySelector('form[data-join]').requestSubmit()")
    wait_status(page, "3 fields need attention.")
    page.evaluate("document.querySelector('form[data-join] [data-join-submit]').click()")   # the hidden final button
    wait_status(page, "3 fields need attention.")
    s = state(page)
    assert s["steps"] == ["1"] and not s["isDone"] and len(s["errors"]) == 3, s

    assert page.url == start and moves == [], (page.url, moves)
    assert page.evaluate("location.search + location.hash") == ""


@suite.test("the last step needs one box ticked, and ticking clears the message")
def _(page):
    to_form(page)
    to_step_3(page)
    described = page.evaluate(DESCRIBED)
    needs_one = sentence(page, FORM + " [data-required-group]")
    s = state(page)
    assert s["steps"] == ["3"] and s["tabs"] == ["done", "done", "current+step"], s
    assert s["back"] and s["submit"] and not s["next"], s      # Continue gives way to the final button
    assert s["focus"] == "interests:Voter", s

    press(page, "[data-join-submit]")
    wait_status(page, "1 field needs attention.")
    s = state(page)
    assert s["errors"] == {"join-interests-error": needs_one}, s
    assert s["invalid"] == ["GROUP:interests"], s              # said once, on the set, not on every box
    assert s["marked"] == 1 and s["focus"] == "interests:Voter", s
    assert s["steps"] == ["3"] and not s["isDone"], s
    assert page.evaluate(DESCRIBED) == described

    tick(page, "Donor")
    s = state(page)
    assert s["errors"] == {} and s["invalid"] == [] and s["marked"] == 0, s
    assert page.evaluate("(() => { const e = document.getElementById('join-interests-error'); return [e.hidden, e.textContent]; })()") == [True, ""]

    # unticked again: quiet until the visitor asks to finish, then refused once more
    set_box(page, FORM + " input[name=interests][value='Donor']", False)
    assert state(page)["errors"] == {}
    press(page, "[data-join-submit]")
    wait_error(page, "join-interests-error", needs_one)
    assert not state(page)["isDone"]


@suite.test("a full run ends on the result panel, and Start Over returns to a clean step 1")
def _(page):
    to_form(page)
    for run in (1, 2):                                    # the second run shows that nothing was left behind
        to_step_2(page)
        page.select_option("#join-state", label="International")
        retype(page, "#join-phone", WHO["phone"])
        page.keyboard.press("Enter")
        wait_step(page, 3)
        tick(page, "Voter")
        tick(page, "Fundraiser")
        press(page, "[data-join-submit]")
        wait_done(page)
        s = state(page)
        assert s["isDone"] and s["done"], (run, s)
        assert s["focus"] == "DONE", (run, s)             # the keyboard, and a screen reader, start at the result
        assert s["steps"] == [] and s["hiddenAttr"] == ["1", "2", "3"], (run, s)
        assert not s["back"] and not s["next"] and not s["submit"], (run, s)
        assert s["tabs"] == ["done", "done", "done"], (run, s)
        assert s["status"] == "" and s["errors"] == {} and s["invalid"] == [], (run, s)
        assert page.locator(FORM + " .form__head").is_visible()
        assert page.locator("[data-join-reset]").is_visible()

        press(page, "[data-join-reset]")
        wait_step(page, 1)
        s = state(page)
        assert_first_step(s)
        assert s["filled"] == [], (run, s)                # every answer is gone, the tick boxes too
        assert s["focus"] == "join-first", (run, s)
        assert page.evaluate("document.getElementById('join-zip').required") is True, run   # International is forgotten
        # and the form has forgotten that the fields were ever touched
        page.keyboard.press("Tab")
        page.keyboard.press("Tab")
        s = state(page)
        assert s["errors"] == {} and s["invalid"] == [], (run, s)


@suite.test("Escape puts the result panel away and shows the last step as it was left")
def _(page):
    to_form(page)
    to_step_2(page)
    fill_step_2(page)
    retype(page, "#join-phone", WHO["phone"])

    # While a step is showing, Escape is not this form's business: nothing moves and nothing is checked.
    settle(page)
    page.locator("#join-zip").focus()
    page.keyboard.press("Escape")
    page.wait_for_timeout(200)
    s = state(page)
    assert s["steps"] == ["2"] and s["focus"] == "join-zip", s
    assert s["errors"] == {} and s["status"] == "" and page.evaluate(CALM), s

    page.keyboard.press("Enter")
    wait_step(page, 3)
    tick(page, "Voter")
    tick(page, "Fundraiser")
    answers = page.evaluate(VALUES)
    press(page, "[data-join-submit]")
    wait_done(page)
    assert state(page)["focus"] == "DONE"

    # On the result panel, Escape goes back to the last step with every answer still in place.
    page.keyboard.press("Escape")
    wait_step(page, 3)
    s = state(page)
    assert not s["isDone"] and not s["done"], s
    assert s["tabs"] == ["done", "done", "current+step"], s
    assert s["back"] and s["submit"] and not s["next"], s
    assert s["errors"] == {} and s["invalid"] == [] and s["status"] == "", s
    assert page.evaluate("document.activeElement === document.querySelector('form[data-join] input[name=interests]')"), s
    assert page.evaluate(VALUES) == answers
    assert answers["first"] == WHO["first"] and answers["interests"] == ["Voter", "Fundraiser"], answers

    # ...and the form can be finished again from there.
    press(page, "[data-join-submit]")
    wait_done(page)

    # Escape pressed while the keyboard is somewhere else on the page is not about this form.
    page.evaluate("document.activeElement.blur()")
    assert not state(page)["focusInside"]
    page.keyboard.press("Escape")
    page.wait_for_timeout(200)
    s = state(page)
    assert s["isDone"] and s["done"] and s["steps"] == [], s


@suite.test("the final button checks every step again")
def _(page):
    to_form(page)
    to_step_3(page)
    tick(page, "Voter")
    nothing = sentence(page, "#join-email")

    # As far as the form itself allows it: go back, empty a field, and Continue will not leave that step.
    press(page, "[data-join-back]")
    wait_step(page, 2)
    press(page, "[data-join-back]")
    wait_step(page, 1)
    retype(page, "#join-email", "")
    press(page, "[data-join-next]")
    wait_error(page, "join-email-error", nothing)
    assert state(page)["steps"] == ["1"]
    retype(page, "#join-email", WHO["email"])
    press(page, "[data-join-next]")
    wait_step(page, 2)
    press(page, "[data-join-next]")
    wait_step(page, 3)

    # An answer can also change with no Continue in between (a browser filling in or restoring a form).
    # Stand in for that by emptying the field from outside, then press the final button.
    page.evaluate("document.getElementById('join-email').value = ''")
    press(page, "[data-join-submit]")
    wait_step(page, 1)
    wait_status(page, "1 field needs attention.")
    s = state(page)
    assert not s["isDone"] and not s["done"], s
    assert s["errors"] == {"join-email-error": nothing} and s["invalid"] == ["join-email"], s
    assert s["focus"] == "join-email", s
    assert s["tabs"] == ["current+step", "", ""] and s["next"] and not s["back"] and not s["submit"], s

    # two steps wrong at once: the earlier one is shown first, the later one is waiting with its message
    retype(page, "#join-email", WHO["email"])
    press(page, "[data-join-next]")
    wait_step(page, 2)
    press(page, "[data-join-next]")
    wait_step(page, 3)
    page.evaluate("document.getElementById('join-last').value = ''; document.getElementById('join-zip').value = 'x';")
    press(page, "[data-join-submit]")
    wait_step(page, 1)
    wait_status(page, "1 field needs attention.")          # the count is for the step in view
    s = state(page)
    assert s["errors"] == {"join-last-error": sentence(page, "#join-last")} and s["focus"] == "join-last", s
    retype(page, "#join-last", WHO["last"])
    press(page, "[data-join-next]")
    wait_step(page, 2)
    s = state(page)
    assert s["errors"] == {"join-zip-error": sentence(page, "#join-zip", "data-msg-format")}, s
    retype(page, "#join-zip", WHO["zip"])
    press(page, "[data-join-next]")
    wait_step(page, 3)
    press(page, "[data-join-submit]")
    wait_done(page)


# ---------- the promise: nothing sent, nothing kept, nothing echoed ----------

@suite.test("nothing is sent anywhere")
def _(page):
    page.set_default_timeout(15000)
    page.context.add_init_script(SPY)
    page.reload(wait_until="load")
    page.wait_for_timeout(350)
    to_form(page)
    start = page.url
    requests, moves = [], []
    page.on("request", lambda request: requests.append("%s %s" % (request.method, request.url)))
    page.on("framenavigated", lambda frame: moves.append(frame.url))

    # First show that the watchers work: one request made on purpose is seen by both of them.
    assert page.evaluate("fetch(location.href).then(reply => reply.status)") == 200
    assert page.evaluate("window.__calls") == ["fetch"]
    assert requests == ["GET " + start], requests
    page.evaluate("window.__calls.length = 0")
    del requests[:]

    def quiet(moment):
        page.wait_for_timeout(250)                         # a request made late would still be caught
        assert requests == [], (moment, requests)
        assert page.evaluate("window.__calls") == [], moment
        assert page.url == start and moves == [], (moment, page.url, moves)

    # everything a visitor can do to the form, refusals included
    press(page, "[data-join-next]")
    wait_status(page, "3 fields need attention.")
    fill_step_1(page)
    set_box(page, FORM + " input[name=updates]", True)
    page.keyboard.press("Tab")
    quiet("step 1 typed")
    press(page, "[data-join-next]")
    wait_step(page, 2)
    page.select_option("#join-state", label="Texas")
    retype(page, "#join-zip", "1")
    retype(page, "#join-phone", WHO["phone"])
    press(page, "[data-join-back]")
    wait_step(page, 1)
    press(page, "[data-join-next]")
    wait_step(page, 2)
    retype(page, "#join-zip", WHO["zip"])
    page.keyboard.press("Enter")
    wait_step(page, 3)
    press(page, "[data-join-submit]")
    wait_status(page, "1 field needs attention.")
    tick(page, "Volunteer")
    tick(page, "Phone Banking")
    quiet("just before the final press")

    press(page, "[data-join-submit]")
    wait_done(page)
    quiet("after the final press")

    press(page, "[data-join-reset]")
    wait_step(page, 1)
    quiet("after Start Over")


@suite.test("nothing typed is stored")
def _(page):
    to_form(page)

    def kept():
        return page.evaluate(KEPT).lower()

    def clean(moment):
        text = kept()
        found = [trace for trace in traces() if trace.lower() in text]
        assert not found, (moment, found)

    # First show that the search works: a planted value is found.
    page.evaluate("v => localStorage.setItem('alp:test-plant', v)", WHO["first"])
    assert WHO["first"].lower() in kept()
    page.evaluate("localStorage.removeItem('alp:test-plant')")
    clean("before typing")

    press(page, "[data-join-next]")
    wait_status(page, "3 fields need attention.")
    fill_step_1(page)
    set_box(page, FORM + " input[name=updates]", True)
    page.keyboard.press("Tab")
    clean("step 1 typed")
    press(page, "[data-join-next]")
    wait_step(page, 2)
    fill_step_2(page)
    retype(page, "#join-phone", WHO["phone"])
    press(page, "[data-join-back]")
    wait_step(page, 1)
    press(page, "[data-join-next]")
    wait_step(page, 2)
    clean("step 2 typed")
    press(page, "[data-join-next]")
    wait_step(page, 3)
    tick(page, "Donor")
    press(page, "[data-join-submit]")
    wait_done(page)
    clean("finished")
    press(page, "[data-join-reset]")
    wait_step(page, 1)
    clean("after Start Over")


@suite.test("nothing typed is written back into the page")
def _(page):
    to_form(page)

    def written():
        return page.evaluate("document.documentElement.outerHTML + ' ' + document.body.innerText + ' ' + document.title").lower()

    def clean(moment):
        text = written()
        found = [value for value in WHO.values() if value.lower() in text]
        assert not found, (moment, found)

    # First show that the search works: a planted value is found.
    page.evaluate("v => document.body.setAttribute('data-test-plant', v)", WHO["first"])
    assert WHO["first"].lower() in written()
    page.evaluate("document.body.removeAttribute('data-test-plant')")

    # wrong answers first, so that messages are on screen while the search runs
    retype(page, "#join-first", WHO["first"])
    retype(page, "#join-last", WHO["last"])
    refused = WHO["email"].replace("@", " at ")
    retype(page, "#join-email", refused)
    page.keyboard.press("Enter")
    wait_status(page, "1 field needs attention.")
    assert refused not in written()
    clean("a refused email")
    retype(page, "#join-email", WHO["email"])
    page.keyboard.press("Enter")
    wait_step(page, 2)
    page.select_option("#join-state", label="Texas")
    retype(page, "#join-zip", WHO["zip"] + "9")
    retype(page, "#join-phone", WHO["phone"][:9])
    press(page, "[data-join-next]")
    wait_status(page, "2 fields need attention.")
    clean("a refused ZIP code and phone number")
    retype(page, "#join-zip", WHO["zip"])
    retype(page, "#join-phone", WHO["phone"])
    page.keyboard.press("Enter")
    wait_step(page, 3)
    tick(page, "Donor")
    press(page, "[data-join-submit]")
    wait_done(page)
    clean("the result panel")


# ---------- small screens ----------

def walk_with_every_message(page, check):
    """The whole path, stopping to call `check` with every message a step can show on screen at once."""
    to_form(page)
    check("step 1 at rest")
    press(page, "[data-join-next]")
    wait_status(page, "3 fields need attention.")
    assert len(state(page)["errors"]) == 3
    check("step 1 with every message")

    fill_step_1(page)
    press(page, "[data-join-next]")
    wait_step(page, 2)
    settle(page)
    check("step 2 at rest")
    retype(page, "#join-phone", "123")
    press(page, "[data-join-next]")
    wait_status(page, "3 fields need attention.")
    assert len(state(page)["errors"]) == 3
    check("step 2 with every message")

    page.select_option("#join-state", label="Armed Forces Pacific")     # the longest name in the list
    retype(page, "#join-zip", WHO["zip"])
    retype(page, "#join-phone", WHO["phone"])
    press(page, "[data-join-next]")
    wait_step(page, 3)
    settle(page)
    check("step 3 at rest")
    press(page, "[data-join-submit]")
    wait_status(page, "1 field needs attention.")
    assert len(state(page)["errors"]) == 1
    check("step 3 with its message")
    tick(page, "Other (Email Us With Context)")
    tick(page, "State Chapter Leadership")
    check("step 3 with the longest boxes ticked")

    press(page, "[data-join-submit]")
    wait_done(page)
    page.wait_for_function("() => document.querySelector('form[data-join] [data-join-done]').getAnimations().length === 0")
    assert state(page)["focus"] == "DONE"
    check("the result panel")

    press(page, "[data-join-reset]")
    wait_step(page, 1)
    settle(page)
    s = state(page)
    assert_first_step(s)
    assert s["filled"] == [] and s["focus"] == "join-first", s
    check("step 1 again")


@suite.test("on a phone the whole path works and nothing spills sideways", width=375, height=812, mobile=True)
def _(page):
    def check(moment):
        r = page.evaluate(SPILL)
        assert r["page"] <= 0, (moment, r)                                  # the page does not scroll sideways
        assert r["spill"] == [], (moment, r)                                # nothing pokes out of the form
        assert r["formLeft"] >= 0 and r["formRight"] <= r["width"], (moment, r)
        assert page.evaluate(SLID) == [], moment                            # and the form is not slid aside in its panel
    walk_with_every_message(page, check)


@suite.test("on the narrowest phone the form's own contents still fit", width=320, height=640, mobile=True)
def _(page):
    # (At this width the site's header is a little wider than the window, which is not the form's doing,
    # so the page as a whole is not judged here.)
    def check(moment):
        r = page.evaluate(SPILL)
        assert r["spill"] == [], (moment, r)
        assert r["formLeft"] >= 0 and r["formRight"] <= r["width"], (moment, r)
        assert page.evaluate(SLID) == [], moment
    walk_with_every_message(page, check)


# ---------- motion ----------

@suite.test("with reduced motion each step is simply there", reduced_motion=True)
def _(page):
    to_form(page)
    assert page.evaluate("document.documentElement.classList.contains('motion-off')")
    page.evaluate(WATCH_SLIDES)

    fill_step_1(page)
    page.keyboard.press("Enter")
    assert_step_whole(page, 2)                            # read straight away: there is nothing to wait for
    assert state(page)["focus"] == "join-state"
    press(page, "[data-join-back]")
    assert_step_whole(page, 1)
    press(page, "[data-join-next]")
    assert_step_whole(page, 2)
    fill_step_2(page)
    page.keyboard.press("Enter")
    assert_step_whole(page, 3)
    press(page, "[data-join-submit]")            # refused: still step 3, whole
    wait_status(page, "1 field needs attention.")
    assert_step_whole(page, 3)
    tick(page, "Voter")
    press(page, "[data-join-submit]")
    wait_done(page)
    panel = page.evaluate("""() => {
      const el = document.querySelector('form[data-join] [data-join-done]');
      const style = getComputedStyle(el);
      return { shown: el.getClientRects().length > 0, opacity: style.opacity, transform: style.transform,
               animation: style.animationName, moving: el.getAnimations().length };
    }""")
    assert panel == {"shown": True, "opacity": "1", "transform": "none", "animation": "none", "moving": 0}, panel
    assert state(page)["focus"] == "DONE"
    press(page, "[data-join-reset]")
    assert_step_whole(page, 1)
    assert_first_step(state(page))

    assert page.evaluate("window.__entrances") == []      # no step was ever given a slide class
    assert page.evaluate("window.__slides") == []


@suite.test("a step slides in from the side it came from, and the class comes off when the slide ends")
def _(page):
    to_form(page)
    assert not page.evaluate("document.documentElement.classList.contains('motion-off')")
    # a short slide, so that "the class came off because the slide ended" cannot be mistaken for the
    # script's own fallback timer, which only acts after most of a second
    page.add_style_tag(content=".form__step { animation-duration: 60ms !important; }")
    page.evaluate(WATCH_SLIDES)

    fill_step_1(page)
    page.keyboard.press("Enter")
    wait_step(page, 2)
    settle(page)
    assert page.evaluate("window.__entrances") == ["2:is-entering"]       # forward: one class, and only that one
    assert page.evaluate("window.__slides") == ["2:step-in"]
    assert_step_whole(page, 2)

    press(page, "[data-join-back]")
    wait_step(page, 1)
    settle(page)
    assert page.evaluate("window.__entrances") == ["2:is-entering", "1:is-back"]
    assert page.evaluate("window.__slides") == ["2:step-in", "1:step-in-back"]
    assert_step_whole(page, 1)

    log = page.evaluate("window.__entranceLog")
    assert [(e["step"], e["cls"]) for e in log] == [("2", "is-entering"), ("2", ""), ("1", "is-back"), ("1", "")], log
    assert log[1]["t"] - log[0]["t"] < 850 and log[3]["t"] - log[2]["t"] < 850, log


@suite.test("the slide class still comes off when the browser never reports the slide's end")
def _(page):
    to_form(page)
    page.add_style_tag(content=".form__step { animation: none !important; }")   # no slide, so no "slide ended"
    page.evaluate(WATCH_SLIDES)
    fill_step_1(page)
    page.keyboard.press("Enter")
    wait_step(page, 2)
    page.wait_for_function("() => window.__entranceLog.length >= 2")
    log = page.evaluate("window.__entranceLog")
    assert [(e["step"], e["cls"]) for e in log] == [("2", "is-entering"), ("2", "")], log
    assert log[1]["t"] - log[0]["t"] >= 600, log          # it was the script's own timer, not the browser
    assert page.evaluate("window.__slides") == []
    assert_step_whole(page, 2)


@suite.test("switching motion off in the middle of a slide puts the step in place at once")
def _(page):
    to_form(page)
    page.add_style_tag(content=".form__step { animation-duration: 30s !important; }")   # a slide that will not end by itself
    fill_step_1(page)
    seen = page.evaluate("""() => {
      const form = document.querySelector('form[data-join]');
      const step = form.querySelector('[data-join-step="2"]');
      form.querySelector('[data-join-next]').click();
      const during = step.classList.contains('is-entering');
      /* what the site's Pause Motion button does */
      document.documentElement.classList.add('motion-off');
      document.dispatchEvent(new CustomEvent('alp:motion', { detail: { off: true } }));
      return { during: during, after: step.classList.contains('is-entering') || step.classList.contains('is-back'), shown: !step.hidden };
    }""")
    assert seen == {"during": True, "after": False, "shown": True}, seen
    assert_step_whole(page, 2)

    # while motion stays off, no further step is given a slide class
    page.evaluate(WATCH_SLIDES)
    press(page, "[data-join-back]")
    wait_step(page, 1)
    assert_step_whole(page, 1)
    assert page.evaluate("window.__entrances") == []

    # and switched back on, steps slide again
    page.evaluate("""() => {
      document.documentElement.classList.remove('motion-off');
      document.dispatchEvent(new CustomEvent('alp:motion', { detail: { off: false } }));
    }""")
    press(page, "[data-join-next]")
    wait_step(page, 2)
    assert page.evaluate("window.__entrances") == ["2:is-entering"]


# ---------- where the page sits ----------

def same_place(a, b):
    """Neither the scroll position nor the form's place on screen has moved (to within a pixel)."""
    return abs(a["y"] - b["y"]) <= 1 and abs(a["form"] - b["form"]) <= 1


@suite.test("the page stays put when a step changes and the form's top is in view")
def _(page):
    place(page, 140)
    start = spot(page)

    press_at(page, "[data-join-next]")                    # refused: messages appear, the keyboard moves
    wait_status(page, "3 fields need attention.")
    assert state(page)["focus"] == "join-first"
    now = settled_spot(page)
    assert same_place(now, start), (start, now)

    fill_step_1(page)
    press_at(page, "[data-join-next]")                    # on to step 2 with the mouse
    wait_step(page, 2)
    now = settled_spot(page)
    assert same_place(now, start), (start, now)

    for _ in range(3):                                    # State, ZIP, Phone, then Back
        page.keyboard.press("Tab")
    assert state(page)["focus"] == "BACK"
    page.keyboard.press("Enter")                          # back to step 1 from the keyboard
    wait_step(page, 1)
    now = settled_spot(page)
    assert same_place(now, start), (start, now)

    page.keyboard.press("Enter")                          # the keyboard is in First Name: Enter is Continue
    wait_step(page, 2)
    fill_step_2(page)
    page.keyboard.press("Enter")
    wait_step(page, 3)
    now = settled_spot(page)
    assert same_place(now, start), (start, now)

    press_at(page, "[data-join-submit]")                  # refused on the last step
    wait_status(page, "1 field needs attention.")
    now = settled_spot(page)
    assert same_place(now, start), (start, now)

    # The result panel is much shorter than the steps. On a wide screen the form sits centred beside
    # the panel's text, so a shorter form settles a few pixels lower, and a browser may nudge the
    # scroll position to hold it still instead. Either is fine. A jump made by the script would move
    # both the scroll position and the form.
    press_at(page, FORM + " input[name=interests][value='Voter']")
    press_at(page, "[data-join-submit]")
    wait_done(page)
    now = settled_spot(page)
    assert abs(now["y"] - start["y"]) <= 1 or abs(now["form"] - start["form"]) <= 1, (start, now)
    before = now
    press_at(page, "[data-join-reset]")
    wait_step(page, 1)
    now = settled_spot(page)
    assert abs(now["y"] - before["y"]) <= 1 or abs(now["form"] - before["form"]) <= 1, (before, now)


def brought_back_into_view(page):
    """With the form's top scrolled out above the window, whatever takes the keyboard next is brought
    fully into the window, clear of the header, by the shortest move."""
    def in_view(moment, wanted):
        s = state(page)
        assert s["focus"] == wanted, (moment, s)
        # The glide can start a few frames late on a slow renderer (headless Firefox takes 300-500 ms
        # here), after the stillness check has already passed: give it up to 3 s to bring the field in.
        try:
            page.wait_for_function("""() => { const e = document.activeElement, r = e.getBoundingClientRect();
              const hd = document.querySelector('[data-header]'), h = hd ? hd.getBoundingClientRect().bottom : 0;
              return r.top >= h - 0.5 && r.bottom <= innerHeight + 0.5; }""", timeout=3000)
        except Exception:
            pass                                                           # the assertions below report where it stopped
        at = settled_spot(page)
        assert at["focusTop"] >= at["header"] - 0.5, (moment, at)          # not under the header
        assert at["focusBottom"] <= at["height"] + 0.5, (moment, at)       # not below the window
        # when the whole form fits in the window below the header, its top comes back into view too
        if at["formBottom"] - at["form"] <= at["height"] - at["allowance"]:
            assert at["form"] >= at["header"] - 0.5, (moment, at)
        # only the window was moved: the form was not slid along inside the panel that holds it
        assert page.evaluate(SLID) == [], moment
        return at

    place(page, -150)
    press_at(page, "[data-join-next]")                    # refused
    wait_status(page, "3 fields need attention.")
    in_view("first problem on step 1", "join-first")

    fill_step_1(page)
    place(page, -150)
    press_at(page, "[data-join-next]")
    wait_step(page, 2)
    in_view("first field of step 2", "join-state")

    place(page, -150)
    press_at(page, "[data-join-back]")
    wait_step(page, 1)
    in_view("first field of step 1", "join-first")

    page.keyboard.press("Enter")
    wait_step(page, 2)
    fill_step_2(page)
    page.keyboard.press("Enter")
    wait_step(page, 3)
    tick(page, "Voter")
    still(page)
    # put the final button in the middle of the window, which leaves the form's top well above it
    page.evaluate(MIDDLE, "form[data-join] [data-join-submit]")
    still(page)
    assert spot(page)["form"] < 0
    press_at(page, "[data-join-submit]")
    wait_done(page)
    in_view("the result panel", "DONE")


suite.test("a form whose top is off screen is brought back into view: phone", width=375, height=812, mobile=True)(brought_back_into_view)
suite.test("a form whose top is off screen is brought back into view: desktop")(brought_back_into_view)
# a window too short for the whole form: the step, or failing that the one field, is what is shown
suite.test("a form whose top is off screen is brought back into view: short window", height=560)(brought_back_into_view)


def fields_hold_still(page, top):
    """A message appearing or going changes the form's height. The browser must not answer that by
    moving the field the visitor is looking at or typing in."""
    place(page, top)
    start = spot(page)
    first = top_of(page, "#join-first")
    press_at(page, "[data-join-next]")
    wait_status(page, "3 fields need attention.")
    now = settled_spot(page)
    assert abs(now["y"] - start["y"]) <= 1, (start, now)
    assert abs(top_of(page, "#join-first") - first) <= 1

    # type in the email field until its own message goes: the field must not move under the hands
    page.evaluate("document.getElementById('join-email').focus({ preventScroll: true })")
    email = top_of(page, "#join-email")
    before = spot(page)
    page.keyboard.type(WHO["email"])
    wait_no_error(page, "join-email-error")
    now = settled_spot(page)
    assert abs(now["y"] - before["y"]) <= 1, (before, now)
    assert abs(top_of(page, "#join-email") - email) <= 1


@suite.test("fields hold still while messages come and go: desktop")
def _(page):
    fields_hold_still(page, 140)


@suite.test("fields hold still while messages come and go: phone", width=375, height=812, mobile=True)
def _(page):
    fields_hold_still(page, 120)


# ---------- for screen readers and keyboards ----------

@suite.test("the spoken count is said again when the same count comes up twice")
def _(page):
    to_form(page)
    page.evaluate("""() => {
      window.__said = [];
      const line = document.querySelector('form[data-join] [data-join-status]');
      new MutationObserver(() => window.__said.push(line.textContent)).observe(line, { childList: true, characterData: true, subtree: true });
    }""")
    press(page, "[data-join-next]")
    wait_status(page, "3 fields need attention.")
    assert page.evaluate("window.__said") == ["3 fields need attention."]
    # the same words again would be passed over in silence, so the line is emptied and written afresh
    press(page, "[data-join-next]")
    page.wait_for_function("() => window.__said.length >= 3")
    assert page.evaluate("window.__said") == ["3 fields need attention.", "", "3 fields need attention."]
    # a different count is simply written
    retype(page, "#join-first", WHO["first"])
    press(page, "[data-join-next]")
    wait_status(page, "2 fields need attention.")
    assert page.evaluate("window.__said")[3:] == ["2 fields need attention."]


@suite.test("the whole path can be done from the keyboard, and the result panel shows where the keyboard is")
def _(page):
    to_form(page)
    page.locator("#join-first").focus()
    page.keyboard.type(WHO["first"])
    page.keyboard.press("Tab")
    page.keyboard.type(WHO["last"])
    page.keyboard.press("Tab")
    page.keyboard.type(WHO["email"])
    page.keyboard.press("Tab")
    page.keyboard.press("Space")                          # the news box
    page.keyboard.press("Tab")
    assert state(page)["focus"] == "NEXT"
    page.keyboard.press("Enter")
    wait_step(page, 2)
    assert state(page)["focus"] == "join-state"
    page.keyboard.press("ArrowDown")                      # first state in the list
    page.keyboard.press("Tab")
    page.keyboard.type(WHO["zip"])
    page.keyboard.press("Tab")
    page.keyboard.press("Tab")
    assert state(page)["focus"] == "BACK"
    page.keyboard.press("Tab")
    page.keyboard.press("Space")                          # Continue
    wait_step(page, 3)
    page.keyboard.press("Tab")
    page.keyboard.press("Space")                          # the second box
    for _ in range(9):
        page.keyboard.press("Tab")
    assert state(page)["focus"] == "BACK"
    page.keyboard.press("Tab")
    assert state(page)["focus"] == "SUBMIT"
    page.keyboard.press("Enter")
    wait_done(page)
    assert page.evaluate(VALUES) == {"first": WHO["first"], "last": WHO["last"], "email": WHO["email"], "updates": True,
                                     "state": "Alabama", "zip": WHO["zip"], "phone": "", "interests": ["Volunteer"]}
    ring = page.evaluate("""() => {
      const panel = document.querySelector('form[data-join] [data-join-done]');
      const style = getComputedStyle(panel);
      return { focused: document.activeElement === panel, keyboard: panel.matches(':focus-visible'),
               style: style.outlineStyle, width: parseFloat(style.outlineWidth) };
    }""")
    assert ring["focused"] and ring["keyboard"], ring
    assert ring["style"] == "solid" and ring["width"] >= 2, ring          # the ring is drawn, not removed
    page.keyboard.press("Tab")
    page.keyboard.press("Tab")
    assert state(page)["focus"] == "RESET"
    page.keyboard.press("Enter")
    wait_step(page, 1)
    assert state(page)["focus"] == "join-first"


@suite.test("plain fallback sentences are used when the page gives none")
def _(page):
    to_form(page)
    page.evaluate("""() => document.querySelectorAll('form[data-join] [data-msg], form[data-join] [data-msg-format]').forEach(el => {
      el.removeAttribute('data-msg');
      el.removeAttribute('data-msg-format');
    })""")
    press(page, "[data-join-next]")
    wait_status(page, "3 fields need attention.")
    s = state(page)
    assert s["errors"] == {"join-first-error": "This field needs an answer.", "join-last-error": "This field needs an answer.",
                           "join-email-error": "This field needs an answer."}, s
    retype(page, "#join-first", WHO["first"])
    retype(page, "#join-last", WHO["last"])
    retype(page, "#join-email", "nope")
    wait_error(page, "join-email-error", "This entry does not look right. Check it and try again.")
    retype(page, "#join-email", WHO["email"])
    page.keyboard.press("Enter")
    wait_step(page, 2)
    fill_step_2(page)
    page.keyboard.press("Enter")
    wait_step(page, 3)
    press(page, "[data-join-submit]")
    wait_error(page, "join-interests-error", "Pick at least one.")
    # sentences the script writes itself: no long dashes
    for text in ["This field needs an answer.", "This entry does not look right. Check it and try again.", "Pick at least one.",
                 state(page)["status"]]:
        assert "–" not in text and "—" not in text, text


# ---------- pages that are missing a piece ----------

@suite.test("missing optional pieces cause no error")
def _(page):
    # no status line, no result panel, no Back, no progress items, no message elements, no field wrappers
    before_scripts(page, """function (form) {
      ['[data-join-status]', '[data-join-done]', '[data-join-back]', '[data-join-tab]', '[data-error]'].forEach(function (sel) {
        form.querySelectorAll(sel).forEach(function (el) { el.remove(); });
      });
      form.querySelectorAll('[data-field]').forEach(function (el) { el.removeAttribute('data-field'); });
    }""")
    to_form(page)
    press(page, "[data-join-next]")
    page.wait_for_function("() => document.querySelectorAll('form[data-join] [aria-invalid=\"true\"]').length === 3")
    s = state(page)
    assert s["steps"] == ["1"] and s["focus"] == "join-first" and s["status"] is None, s
    fill_step_1(page)
    assert state(page)["invalid"] == []
    page.keyboard.press("Enter")
    wait_step(page, 2)
    fill_step_2(page)
    page.keyboard.press("Enter")
    wait_step(page, 3)
    press(page, "[data-join-submit]")
    page.wait_for_function("() => document.querySelectorAll('form[data-join] [aria-invalid=\"true\"]').length === 1")
    assert not state(page)["isDone"]
    tick(page, "Voter")
    press(page, "[data-join-submit]")
    wait_done(page)
    s = state(page)
    assert s["isDone"] and s["steps"] == [] and not s["next"] and not s["submit"], s
    # (a script error anywhere above fails the test by itself: the harness watches for them)


@suite.test("with no Continue and no final button nothing breaks and nothing leaves the page")
def _(page):
    before_scripts(page, """function (form) {
      form.querySelectorAll('[data-join-next], [data-join-submit]').forEach(function (el) { el.remove(); });
    }""")
    to_form(page)
    start = page.url
    s = state(page)
    assert s["steps"] == ["1"] and not s["next"] and not s["submit"], s
    fill_step_1(page)
    page.keyboard.press("Enter")                          # with no button to stand for it, Enter does nothing
    page.keyboard.press("Tab")
    page.wait_for_timeout(300)
    s = state(page)
    assert s["steps"] == ["1"] and s["errors"] == {} and s["filled"] == ["join-first", "join-last", "join-email"], s
    assert page.url == start


@suite.test("a form with no steps marked still cannot be submitted")
def _(page):
    before_scripts(page, """function (form) {
      form.querySelectorAll('[data-join-step]').forEach(function (el) { el.removeAttribute('data-join-step'); });
    }""")
    to_form(page)
    start = page.url
    page.evaluate("window.__submits = []; window.addEventListener('submit', event => window.__submits.push(event.defaultPrevented));")
    retype(page, "#join-email", WHO["email"])
    page.keyboard.press("Enter")                          # the browser does try to submit the form here
    page.wait_for_function("() => window.__submits.length === 1")
    assert page.evaluate("window.__submits") == [True]    # ...and was stopped
    page.wait_for_timeout(300)
    assert page.url == start


@suite.test("without a final button, Continue finishes the form")
def _(page):
    before_scripts(page, """function (form) {
      form.querySelectorAll('[data-join-submit]').forEach(function (el) { el.remove(); });
    }""")
    to_form(page)
    fill_step_1(page)
    press(page, "[data-join-next]")
    wait_step(page, 2)
    fill_step_2(page)
    press(page, "[data-join-next]")
    wait_step(page, 3)
    s = state(page)
    assert s["next"] and s["back"], s                     # Continue stays, because nothing else can finish
    press(page, "[data-join-next]")              # nothing ticked: refused like the final button
    wait_status(page, "1 field needs attention.")
    assert not state(page)["isDone"]
    tick(page, "Voter")
    press(page, "[data-join-next]")
    wait_done(page)
    assert not state(page)["next"]


@suite.test("without Continue, the final button does both jobs")
def _(page):
    before_scripts(page, """function (form) {
      form.querySelectorAll('[data-join-next]').forEach(function (el) { el.remove(); });
    }""")
    to_form(page)
    s = state(page)
    assert s["steps"] == ["1"] and s["submit"] and not s["back"], s
    press(page, "[data-join-submit]")            # on step 1 it checks step 1 only, like Continue
    wait_status(page, "3 fields need attention.")
    assert state(page)["steps"] == ["1"]
    fill_step_1(page)
    press(page, "[data-join-submit]")
    wait_step(page, 2)
    fill_step_2(page)
    press(page, "[data-join-submit]")
    wait_step(page, 3)
    tick(page, "Voter")
    press(page, "[data-join-submit]")
    wait_done(page)


@suite.test("an empty set of boxes does not hold the visitor up")
def _(page):
    # a set that must have one box ticked, on a page that left every box out of it
    before_scripts(page, """function (form) {
      form.querySelectorAll('[data-required-group] label').forEach(function (el) { el.remove(); });
    }""")
    to_form(page)
    assert page.locator(FORM + " input[name=interests]").count() == 0
    to_step_3(page)
    press(page, "[data-join-submit]")
    wait_done(page)


@suite.test("a Continue button marked up as a submit button still moves one step at a time")
def _(page):
    # The browser answers a press on a submit button by itself as well. Unless that is cancelled, one
    # press is acted on twice: step 2 would open and be checked, empty, in the same instant.
    before_scripts(page, """function (form) {
      form.querySelector('[data-join-next]').setAttribute('type', 'submit');
    }""")
    to_form(page)
    start = page.url
    fill_step_1(page)
    press(page, "[data-join-next]")
    wait_step(page, 2)
    page.wait_for_timeout(300)                            # a second, late answer to the press would show by now
    s = state(page)
    assert s["steps"] == ["2"] and s["errors"] == {} and s["status"] == "" and s["invalid"] == [], s
    press(page, "[data-join-back]")
    wait_step(page, 1)
    page.locator("#join-email").focus()
    page.keyboard.press("Enter")                          # Enter is still one Continue
    wait_step(page, 2)
    page.wait_for_timeout(300)
    s = state(page)
    assert s["steps"] == ["2"] and s["errors"] == {} and s["status"] == "", s
    assert page.url == start


@suite.test("the browser's own checking stays off even when the page forgets to say so")
def _(page):
    # The page tells the browser to leave the checking to the script (novalidate). Without that, the
    # browser stops Enter and the last button at the first wrong field with a bubble of its own, even a
    # field on a hidden step, and the script never hears that anything was pressed.
    before_scripts(page, "function (form) { form.removeAttribute('novalidate'); }")
    to_form(page)
    assert page.evaluate("document.querySelector('form[data-join]').noValidate") is True
    retype(page, "#join-first", WHO["first"])
    page.keyboard.press("Enter")
    wait_status(page, "2 fields need attention.")
    s = state(page)
    assert s["steps"] == ["1"] and s["focus"] == "join-last", s
    assert list(s["errors"]) == ["join-last-error", "join-email-error"], s

    # the last button, with a wrong answer on a step that is not showing
    retype(page, "#join-last", WHO["last"])
    retype(page, "#join-email", WHO["email"])
    page.keyboard.press("Enter")
    wait_step(page, 2)
    fill_step_2(page)
    page.keyboard.press("Enter")
    wait_step(page, 3)
    tick(page, "Voter")
    page.evaluate("document.getElementById('join-email').value = 'nope'")
    press(page, "[data-join-submit]")
    wait_step(page, 1)
    wait_status(page, "1 field needs attention.")
    s = state(page)
    assert s["focus"] == "join-email" and list(s["errors"]) == ["join-email-error"], s


@suite.test("two forms on one page keep to themselves")
def _(page):
    # a second copy of the form, with its own ids, placed after the first before the site's script runs
    before_scripts(page, """function (form) {
      var copy = form.cloneNode(true);
      var rename = function (id) { return id + '-b'; };
      copy.querySelectorAll('[id]').forEach(function (el) { el.id = rename(el.id); });
      ['for', 'aria-describedby', 'aria-labelledby'].forEach(function (attr) {
        [copy].concat(Array.prototype.slice.call(copy.querySelectorAll('[' + attr + ']'))).forEach(function (el) {
          if (el.hasAttribute(attr)) {
            el.setAttribute(attr, el.getAttribute(attr).split(/\\s+/).filter(Boolean).map(rename).join(' '));
          }
        });
      });
      form.parentNode.insertBefore(copy, form.nextSibling);
    }""")
    assert page.locator(FORM).count() == 2
    assert_first_step(state(page, 0))
    assert_first_step(state(page, 1))

    press(page, "[data-join-next]", n=1)
    wait_status(page, "3 fields need attention.", n=1)
    b = state(page, 1)
    assert b["focus"] == "join-first-b" and len(b["errors"]) == 3, b
    assert_first_step(state(page, 0))                      # the first form heard nothing

    retype(page, "#join-first-b", WHO["first"])
    retype(page, "#join-last-b", WHO["last"])
    retype(page, "#join-email-b", WHO["email"])
    page.keyboard.press("Enter")
    wait_step(page, 2, n=1)
    assert_first_step(state(page, 0))
    assert state(page, 0)["filled"] == []

    page.select_option("#join-state-b", label="International")
    assert page.evaluate("[document.getElementById('join-zip').required, document.getElementById('join-zip-b').required]") == [True, False]

    press(page, "[data-join-next]", n=0)
    wait_status(page, "3 fields need attention.", n=0)
    a, b = state(page, 0), state(page, 1)
    assert a["steps"] == ["1"] and len(a["errors"]) == 3, a
    assert b["steps"] == ["2"] and b["errors"] == {} and b["status"] == "", b

    press(page, "[data-join-next]", n=1)
    wait_step(page, 3, n=1)
    tick(page, "Voter", n=1)
    press(page, "[data-join-submit]", n=1)
    wait_done(page, n=1)
    a, b = state(page, 0), state(page, 1)
    assert b["isDone"] and b["focus"] == "DONE", b
    assert a["steps"] == ["1"] and not a["isDone"] and len(a["errors"]) == 3, a


@suite.test("pages without the form load cleanly", path="theplan/")
def _(page):
    page.set_default_timeout(15000)
    for path in ["theplan/", "whitepaper/", "404.html"]:
        page.goto(page.alp_base + path, wait_until="load")
        page.wait_for_timeout(250)
        assert page.locator(FORM).count() == 0, path
        assert page.locator("h1").count() == 1, path
        # (a script error on any of them fails the test by itself: the harness watches for them)


@suite.test("without JavaScript the form is not offered at all, only the link to the official one", js=False)
def _(page):
    assert page.locator("html.no-js").count() == 1
    assert not page.locator(FORM).is_visible()             # a form that cannot be checked must not be fillable
    assert page.locator(".join__nojs").is_visible()
    assert page.locator(".join__nojs a[href]").count() == 1


if __name__ == "__main__":
    suite.main()
