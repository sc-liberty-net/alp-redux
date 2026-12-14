/* Form: the three-step sign-up demonstration.

   The page promises that this form checks what is typed and sends nothing. That promise is the
   first rule of this file: it makes no request of any kind, saves nothing that was typed, and
   never copies what was typed back into the page. All it does is decide which step is showing
   and which messages appear under which fields. */

var doc = document;
var root = doc.documentElement;
var ALP = window.ALP || {};

/* ---------- the promise: nothing is ever sent ---------- */

/* This comes first, and covers the whole page, so that it still holds if anything further down
   this file goes wrong. Left alone, a browser "submits" a form by loading a new address with the
   typed values attached to it. Here that is cancelled, every time. */
doc.addEventListener('submit', function (event) {
  var form = event.target;
  if (form && form.matches && form.matches('form[data-join]')) { event.preventDefault(); }
}, true);

/* ---------- small helpers ---------- */

var $ = ALP.$ || function (sel, scope) { return (scope || doc).querySelector(sel); };
var $$ = ALP.$$ || function (sel, scope) { return Array.prototype.slice.call((scope || doc).querySelectorAll(sel)); };

function motionOff() { return ALP.motionOff ? ALP.motionOff() : root.classList.contains('motion-off'); }
function setHidden(el, yes) { if (el) { el.hidden = yes; } }

/* Every sign-up form on the page that has been set up (normally there is one). */
var joins = [];

/* ---------- what counts as a proper entry ---------- */

/* Used only when the page does not carry its own sentence (data-msg, data-msg-format). */
var FALLBACK_MISSING = 'This field needs an answer.';
var FALLBACK_FORMAT = 'This entry does not look right. Check it and try again.';
var FALLBACK_GROUP = 'Pick at least one.';

/* The ending of an address (.org, .us): two or more letters in any alphabet, or the coded
   form browsers use for endings that are not in Latin letters. */
var EMAIL_ENDING = /^(?:\p{L}{2,}|xn--[a-z0-9-]+)$/iu;

/* One @ with something before it, no spaces, and after it a name with a dot and a proper ending.
   Deliberately loose: the only real test of an address is sending mail to it, and this form
   sends nothing. */
function looksLikeEmail(value) {
  if (/\s/.test(value)) { return false; }
  var halves = value.split('@');
  if (halves.length !== 2 || halves[0] === '') { return false; }
  var labels = halves[1].split('.');
  if (labels.length < 2 || labels.indexOf('') !== -1) { return false; }
  return EMAIL_ENDING.test(labels[labels.length - 1]);
}

/* Five digits, or ZIP+4 such as 12345-6789. */
function looksLikeZip(value) {
  return /^\d{5}(-\d{4})?$/.test(value);
}

/* People write numbers with spaces, dots, brackets and dashes of every kind (a pasted number
   often carries a dash that only looks like the one on the keyboard), so those are set aside,
   along with a + at the front. What is left must be digits, ten or more. In the pattern, "Pd"
   is the name browsers give to dashes as a family, so no dash has to be typed into this file. */
var PHONE_PUNCTUATION = /[\s().\p{Pd}]/gu;

function looksLikePhone(value) {
  var bare = value.replace(PHONE_PUNCTUATION, '').replace(/^\+/, '');
  return /^\d{10,}$/.test(bare);
}

function kindOf(control) {
  var type = (control.getAttribute('type') || '').toLowerCase();
  if (type === 'email') { return 'email'; }
  if (type === 'tel') { return 'phone'; }
  if (control.name === 'zip' || control.getAttribute('autocomplete') === 'postal-code') { return 'zip'; }
  return 'plain';
}

function isTickBox(control) { return control.type === 'checkbox' || control.type === 'radio'; }

function anyTicked(boxes) {
  return boxes.some(function (box) { return box.checked; });
}

/* A required tick box that is still empty. The browser already knows how a set of radio buttons
   shares one answer, so it is asked where it can be. */
function tickMissing(control) {
  if (!control.required) { return false; }
  return control.validity ? control.validity.valueMissing : !control.checked;
}

function isInternational(join) {
  return !!join.state && String(join.state.value).trim().toLowerCase() === 'international';
}

/* The sentence to show under a field, or '' when the field is fine. The sentences themselves
   belong to the page (data-msg for nothing entered, data-msg-format for the wrong shape). */
function problemWith(join, field) {
  var el = field.el;
  if (field.isGroup) {
    /* a set with no boxes in it cannot be answered, so it is not held against the visitor */
    if (!field.boxes.length) { return ''; }
    return anyTicked(field.boxes) ? '' : (el.getAttribute('data-msg') || FALLBACK_GROUP);
  }
  if (isTickBox(el)) {
    return tickMissing(el) ? (el.getAttribute('data-msg') || FALLBACK_MISSING) : '';
  }

  var value = String(el.value).trim();
  var kind = kindOf(el);
  /* an address abroad has no ZIP code, so anything goes there, including nothing */
  if (kind === 'zip' && isInternational(join)) { return ''; }
  if (value === '') {
    return el.required ? (el.getAttribute('data-msg') || FALLBACK_MISSING) : '';
  }

  var rightShape = true;
  if (kind === 'email') { rightShape = looksLikeEmail(value); }
  if (kind === 'zip') { rightShape = looksLikeZip(value); }
  if (kind === 'phone') { rightShape = looksLikePhone(value); }
  return rightShape ? '' : (el.getAttribute('data-msg-format') || FALLBACK_FORMAT);
}

/* ---------- the fields of a form ---------- */

var NOT_A_FIELD = { hidden: true, submit: true, button: true, reset: true, image: true };

function boxesOf(group) {
  var name = group.getAttribute('data-required-group');
  var boxes = $$('input[type="checkbox"], input[type="radio"]', group);
  var named = boxes.filter(function (box) { return box.name === name; });
  return named.length ? named : boxes;
}

/* The message under a field lives in its [data-error] element, normally inside the same
   [data-field] wrapper. Failing that, the control's own aria-describedby says where it is. */
function errorElementFor(el, wrap) {
  var inWrap = wrap ? $('[data-error]', wrap) : null;
  if (inWrap) { return inWrap; }
  var ids = (el.getAttribute('aria-describedby') || '').split(/\s+/);
  for (var i = 0; i < ids.length; i++) {
    var named = ids[i] ? doc.getElementById(ids[i]) : null;
    if (named && named.hasAttribute('data-error')) { return named; }
  }
  return null;
}

/* One thing the visitor answers: a single control, or a set of tick boxes that share a rule. */
function makeField(el, stepIndex, isGroup) {
  var wrap = el.closest('[data-field]');
  return {
    el: el,                 /* the control, or the element around a set of boxes */
    isGroup: isGroup,
    boxes: isGroup ? boxesOf(el) : [],
    step: stepIndex,
    wrap: wrap,
    error: errorElementFor(el, wrap),
    changed: false          /* has the visitor typed or picked anything here yet? */
  };
}

function readFields(join) {
  join.steps.forEach(function (step, stepIndex) {
    $$('input, select, textarea, [data-required-group]', step).forEach(function (el) {
      var isGroup = el.hasAttribute('data-required-group');
      /* a box inside a set is judged with its set, not on its own */
      if (!isGroup && (NOT_A_FIELD[el.type] || el.closest('[data-required-group]'))) { return; }
      join.fields.push(makeField(el, stepIndex, isGroup));
    });
  });
}

function fieldOf(join, el) {
  for (var i = 0; i < join.fields.length; i++) {
    var field = join.fields[i];
    if (field.el === el || (field.isGroup && field.el.contains(el))) { return field; }
  }
  return null;
}

function isMarked(field) { return field.el.getAttribute('aria-invalid') === 'true'; }

function markWrong(field, sentence) {
  field.el.setAttribute('aria-invalid', 'true');
  if (field.wrap) { field.wrap.classList.add('is-invalid'); }
  if (field.error) {
    if (field.error.textContent !== sentence) { field.error.textContent = sentence; }
    field.error.hidden = false;
  }
}

/* The message is emptied as well as hidden: a screen reader still reads a hidden message that a
   control points at, so stale words must not be left in it. */
function markFine(field) {
  field.el.removeAttribute('aria-invalid');
  if (field.wrap) { field.wrap.classList.remove('is-invalid'); }
  if (field.error) {
    field.error.textContent = '';
    field.error.hidden = true;
  }
}

/* Check one field and show or clear its message. True when the field is fine. */
function check(join, field) {
  var sentence = problemWith(join, field);
  if (sentence) { markWrong(field, sentence); } else { markFine(field); }
  return !sentence;
}

/* Check every field of one step. Returns the ones that are still wrong, in page order. */
function checkStep(join, stepIndex) {
  return join.fields.filter(function (field) {
    return field.step === stepIndex && !check(join, field);
  });
}

/* For an address outside the United States a ZIP code is not asked for. The field's own
   "required" flag follows the state choice, so a screen reader says the right thing too. */
function followState(join) {
  if (!join.zip) { return; }
  join.zip.el.required = join.zipRequired && !isInternational(join);
  if (isMarked(join.zip)) { check(join, join.zip); }
}

/* ---------- not nagging early ---------- */

/* A message appearing under a field pushes everything below it down the page. If that happened
   while a mouse button or a finger was still down on something lower (a tick box, the Back
   button), that thing would slide out from under the press and the press would be lost. So while
   a press is in progress, a check that could show a message waits for the click that ends it. */
var pressing = false;
function pressEnded() { pressing = false; }

/* only the main button (or a finger): a right-click opens a menu and may never report its release */
doc.addEventListener('mousedown', function (event) { if (event.button === 0) { pressing = true; } }, true);
doc.addEventListener('mouseup', pressEnded, true);
/* a press that turns into a drag, or ends in another window, never reports a release either */
doc.addEventListener('dragend', pressEnded, true);
window.addEventListener('blur', pressEnded);
doc.addEventListener('click', function () { joins.forEach(runWaitingChecks); });

function holdsFocus(field) {
  var active = doc.activeElement;
  return !!active && (active === field.el || (field.isGroup && field.el.contains(active)));
}

function runWaitingChecks(join) {
  var waiting = join.waiting;
  join.waiting = [];
  waiting.forEach(function (field) {
    /* Back never checks anything, so a field on a step that has just been left is let be; and
       a visitor who clicked a field's own label is still working on that field */
    var stillShowing = !join.finished && field.step === join.current;
    if (stillShowing && field.changed && !isMarked(field) && !holdsFocus(field)) { check(join, field); }
  });
}

/* The visitor typed or picked something. From now on the field may be checked when they leave
   it; and if it is already showing a message, it is checked at once so the message goes the
   moment the entry is right. */
function noteChange(join, el) {
  var field = fieldOf(join, el);
  if (field) {
    field.changed = true;
    if (isMarked(field)) { check(join, field); }
  }
  if (el === join.state) { followState(join); }
}

/* The visitor is leaving a field. It is checked only if they changed it: tabbing through an
   empty form must not fill it with complaints. */
function noteLeave(join, event) {
  var field = fieldOf(join, event.target);
  if (!field || !field.changed || isMarked(field)) { return; }
  var goingTo = event.relatedTarget;
  if (field.isGroup && goingTo && field.el.contains(goingTo)) { return; }   /* still among the same boxes */
  if (pressing) { join.waiting.push(field); return; }
  /* no destination means they left the window for another tab or program, not the field */
  if (goingTo) { check(join, field); }
}

/* ---------- the spoken status line ---------- */

/* [data-join-status] is read aloud by screen readers whenever its words change. They stay silent
   when a line is replaced by the very same words, so a repeat is emptied first and written again
   a moment later. */
var SAY_AGAIN_MS = 150;

function say(join, sentence) {
  if (!join.status) { return; }
  window.clearTimeout(join.sayTimer);
  if (sentence && join.status.textContent === sentence) {
    join.status.textContent = '';
    join.sayTimer = window.setTimeout(function () { join.status.textContent = sentence; }, SAY_AGAIN_MS);
    return;
  }
  join.status.textContent = sentence;
}

/* ---------- showing one step at a time ---------- */

/* Which step a progress item stands for: the one with the same number, or failing that the one
   in the same position. */
function stepOfTab(join, tab, position) {
  var number = tab.getAttribute('data-join-tab');
  for (var i = 0; i < join.steps.length; i++) {
    if (join.steps[i].getAttribute('data-join-step') === number) { return i; }
  }
  return position;
}

/* Draw the whole form from two facts: which step the visitor is on, and whether they have
   finished. Hidden steps carry the hidden attribute, so the Tab key cannot reach into them. */
function paint(join) {
  var here = join.finished ? join.steps.length : join.current;
  var onLast = join.current === join.steps.length - 1;

  join.steps.forEach(function (step, i) {
    step.hidden = i !== here;
    step.classList.toggle('is-current', i === here);
  });
  join.tabs.forEach(function (tab, position) {
    var at = stepOfTab(join, tab, position);
    tab.classList.toggle('is-current', at === here);
    tab.classList.toggle('is-done', at < here);
    if (at === here) { tab.setAttribute('aria-current', 'step'); } else { tab.removeAttribute('aria-current'); }
  });
  setHidden(join.back, join.finished || join.current === 0);
  /* Continue on every step but the last, the final button on the last. Should the page lack one
     of the two, the other stays in view on every step and does both jobs, so the form can still
     be finished. */
  setHidden(join.next, join.finished || (onLast && !!join.submit));
  setHidden(join.submit, join.finished || (!onLast && !!join.next));
  join.form.classList.toggle('is-done', join.finished);
  setHidden(join.done, !join.finished);
}

/* The slide-in lasts 450ms in 80-form.css. If the browser never reports that it finished, this
   takes the class off anyway. */
var ENTRANCE_GUARD_MS = 900;

function stopEntrance(join) {
  window.clearTimeout(join.entranceTimer);
  join.entering = null;
  join.steps.forEach(function (step) { step.classList.remove('is-entering', 'is-back'); });
}

/* The step that appears slides in from the side it came from. With motion off it is simply there. */
function playEntrance(join, direction) {
  stopEntrance(join);
  if (motionOff()) { return; }
  var step = join.steps[join.current];
  step.classList.add(direction === 'back' ? 'is-back' : 'is-entering');
  join.entering = step;
  join.entranceTimer = window.setTimeout(function () { stopEntrance(join); }, ENTRANCE_GUARD_MS);
}

/* ---------- one press, one move ---------- */

/* A double click or a double tap is one gesture, but it arrives as two clicks. When the first of
   them changes the step, everything in the form moves, and the second lands on whatever is under
   the pointer by then: the next step's button (which then complains about a step nobody has read
   yet), the news tick box, or the link under the buttons. So a click that comes straight after a
   change of step, on the spot where the press that caused it was made, is dropped. "Straight
   after" and "the same spot" are measured here, the way a computer tells a double click from two
   clicks, because browsers do not agree on how they count the second click once the first has
   changed the page. A click made from the keyboard has no spot and is never dropped. */
var ECHO_MS = 500;
var ECHO_PX = 30;

function near(x1, y1, x2, y2, reach) {
  return Math.abs(x1 - x2) < reach && Math.abs(y1 - y2) < reach;
}

function isEcho(join, event) {
  var cause = join.movedBy;
  return !!cause && event.detail > 0 && event.timeStamp - cause.at < ECHO_MS
    && near(event.clientX, event.clientY, cause.x, cause.y, ECHO_PX);
}

/* ---------- a pointer left where it was ---------- */

/* A change of step also changes the form's height, so the small print under the buttons slides
   to wherever the pointer was left. Its link would then count as pointed at, and the site would
   open that link's preview on top of the buttons, though nobody pointed at anything. While the
   form carries .is-settling, 80-form.css lets the small print ignore the pointer. The class comes
   off as soon as the pointer really moves (a browser also reports a "move" of no distance when
   the page shifts under a pointer that is lying still, and that one does not count). */
var REAL_MOVE_PX = 6;
var settling = false;
var restX = null;
var restY = null;

function settled() {
  settling = false;
  doc.removeEventListener('pointermove', pointerMoved, true);
  doc.removeEventListener('pointerdown', pointerPressed, true);
  joins.forEach(function (join) { join.form.classList.remove('is-settling'); });
}

function pointerMoved(event) {
  if (restX === null) { restX = event.clientX; restY = event.clientY; return; }
  if (near(event.clientX, event.clientY, restX, restY, REAL_MOVE_PX)) { return; }
  settled();
}

/* A finger or a pen is not left lying on the page, and it reports no move before it presses. On a
   screen that has both a mouse and touch, the first touch ends the wait at once, so that a tap on
   the small print's link is not lost. */
function pointerPressed(event) {
  if (event.pointerType !== 'mouse') { settled(); }
}

/* Called whenever the form shows something else: another step, or the result panel. */
function noteMove(join) {
  var cause = join.press;         /* the press that did it, or null when the keyboard did */
  join.movedBy = cause;
  restX = cause ? cause.x : null;
  restY = cause ? cause.y : null;
  join.form.classList.add('is-settling');
  if (!settling) {
    settling = true;
    doc.addEventListener('pointermove', pointerMoved, true);
    doc.addEventListener('pointerdown', pointerPressed, true);
  }
}

function goTo(join, stepIndex, direction) {
  join.current = stepIndex;
  paint(join);
  playEntrance(join, direction);
  noteMove(join);
}

/* ---------- moving focus without making the page jump ---------- */

/* How much of the top of the window the fixed header covers, as the stylesheet declares it. */
function headerAllowance() {
  return parseFloat(window.getComputedStyle(document.getElementById('main') || root).scrollMarginTop) || 0;
}

/* From a list that runs from large to small, the first block that fits in the room there is. */
function biggestThatFits(blocks, room) {
  var choice = null;
  for (var i = 0; i < blocks.length; i++) {
    if (!blocks[i]) { continue; }
    choice = blocks[i];
    if (choice.getBoundingClientRect().height <= room) { break; }
  }
  return choice;
}

/* Put the keyboard on `target`. In the usual case the form is in view and nothing scrolls at
   all. Only when the top of the form has been scrolled out of the window is the page moved, and
   then by the shortest distance that shows the biggest useful block (the whole form if it fits,
   else the step, else the one field). Everything is measured first and moved afterwards. */
function landOn(join, target, around) {
  if (!target) { return; }
  var windowHeight = window.innerHeight || root.clientHeight;
  var formTop = join.form.getBoundingClientRect().top;
  var box = target.getBoundingClientRect();
  var formTopOutside = formTop < 0 || formTop >= windowHeight;
  var targetInside = box.top >= 0 && box.bottom <= windowHeight;
  var block = formTopOutside
    ? biggestThatFits([join.form].concat(around, [target]), windowHeight - headerAllowance())
    : null;

  if (block) {
    target.focus({ preventScroll: true });
    block.scrollIntoView({ block: 'nearest' });
  } else if (targetInside) {
    target.focus({ preventScroll: true });
  } else {
    /* rare: the form's top is in view but this control is below the window. The browser brings
       just that control into view. */
    target.focus();
  }
}

function firstControl(step) {
  return $('input:not([type="hidden"]):not([disabled]), select:not([disabled]), textarea:not([disabled])', step);
}

function focusStep(join) {
  var step = join.steps[join.current];
  landOn(join, firstControl(step), [step]);
}

/* After a failed check: the keyboard goes to the first problem, then the status line says how
   many there are. Focus moves first so that a screen reader reads the field and then the count,
   instead of dropping the count when focus moves. */
function pointOut(join, wrong) {
  var first = wrong[0];
  var target = first.isGroup ? first.boxes[0] : first.el;
  landOn(join, target, [join.steps[first.step], first.wrap]);
  say(join, wrong.length === 1 ? '1 field needs attention.' : wrong.length + ' fields need attention.');
}

/* ---------- what the buttons do ---------- */

/* Continue checks the step in view and nothing else. */
function onContinue(join) {
  if (join.current >= join.steps.length - 1) { onSubmit(join); return; }
  var wrong = checkStep(join, join.current);
  if (wrong.length) { pointOut(join, wrong); return; }
  say(join, '');
  goTo(join, join.current + 1, 'forward');
  focusStep(join);
}

/* Back never checks anything and never clears anything. */
function onBack(join) {
  if (join.current === 0) { return; }
  say(join, '');
  goTo(join, join.current - 1, 'back');
  focusStep(join);
}

/* The last button checks every step again, in case an earlier answer has changed since it was
   passed. The visitor is taken to the first step that still has a problem. */
function onSubmit(join) {
  var wrongByStep = join.steps.map(function (step, stepIndex) { return checkStep(join, stepIndex); });
  var firstBad = -1;
  wrongByStep.forEach(function (wrong, stepIndex) {
    if (wrong.length && firstBad < 0) { firstBad = stepIndex; }
  });
  if (firstBad < 0) { finish(join); return; }
  if (firstBad !== join.current) { goTo(join, firstBad, firstBad < join.current ? 'back' : 'forward'); }
  pointOut(join, wrongByStep[firstBad]);
}

/* A clean run ends here, and this is all that happens: the result panel is shown. Nothing is
   sent anywhere and nothing is kept. */
function finish(join) {
  say(join, '');
  stopEntrance(join);
  join.finished = true;
  paint(join);
  noteMove(join);
  landOn(join, join.done, []);
}

/* Escape puts the result panel away and shows the last step again exactly as it was left, answers
   and all. (Start Over is the button that empties the form.) */
function reopen(join) {
  join.finished = false;
  goTo(join, join.current, 'back');
  focusStep(join);
}

function startOver(join) {
  join.form.reset();
  join.fields.forEach(function (field) {
    field.changed = false;
    markFine(field);
  });
  join.waiting = [];
  followState(join);
  say(join, '');
  join.finished = false;
  goTo(join, 0, 'back');
  focusStep(join);
}

/* ---------- wiring ---------- */

function wire(join) {
  var form = join.form;

  /* Heard on the way down, ahead of everything else in the form: the second click of a double
     press is stopped here (see "one press, one move"), and every other click made with a pointer
     is noted, in case it turns out to be the one that changes the step. */
  form.addEventListener('click', function (event) {
    if (isEcho(join, event)) {
      event.preventDefault();
      event.stopPropagation();
      return;
    }
    join.press = event.detail > 0 ? { at: event.timeStamp, x: event.clientX, y: event.clientY } : null;
  }, true);
  /* The press that begins such a click is not allowed to pull the keyboard away from the field it
     has just been put on. */
  form.addEventListener('mousedown', function (event) {
    if (isEcho(join, event)) { event.preventDefault(); }
  }, true);

  /* The Enter key in a text field, and the last button, both arrive here as the browser's
     "submit". It is never allowed through. Before the last step it means Continue, so Enter can
     never skip a check. */
  form.addEventListener('submit', function (event) {
    event.preventDefault();
    if (join.finished) { return; }
    if (join.current < join.steps.length - 1) { onContinue(join); } else { onSubmit(join); }
  });

  /* These three buttons do what this file says and nothing more. Cancelling the browser's own
     response matters only if a page ever marks one of them up as a submit or reset button: the
     press would otherwise be answered twice. */
  form.addEventListener('click', function (event) {
    var hit = event.target;
    if (!hit || !hit.closest) { return; }
    if (hit.closest('[data-join-next]')) { event.preventDefault(); onContinue(join); return; }
    if (hit.closest('[data-join-back]')) { event.preventDefault(); onBack(join); return; }
    if (hit.closest('[data-join-reset]')) { event.preventDefault(); startOver(join); }
  });

  /* The site's rule is that Escape dismisses whatever a script has shown. Here that is the result
     panel. It answers only while the keyboard is somewhere in the form, so Escape pressed
     elsewhere on the page changes nothing here; and not if something else (a tooltip, say) has
     already used that key press. */
  form.addEventListener('keydown', function (event) {
    var isEscape = event.key === 'Escape' || event.key === 'Esc';
    join.press = null;      /* whatever happens next is the keyboard's doing, not the last click's */
    if (isEscape && join.finished && !event.defaultPrevented) { reopen(join); }
    /* A key held down reports itself over and over. Enter held a moment too long would carry on
       into the step it has just opened and ask that one to move on as well, before anyone has
       read it. One press of Enter is one Continue, however long it is held. */
    if (event.key === 'Enter' && event.repeat && event.target.tagName !== 'TEXTAREA') { event.preventDefault(); }
  });

  form.addEventListener('input', function (event) { noteChange(join, event.target); });
  form.addEventListener('change', function (event) { noteChange(join, event.target); });
  form.addEventListener('focusout', function (event) { noteLeave(join, event); });

  /* only the step's own slide-in counts, not an animation that ended on something inside it */
  join.steps.forEach(function (step) {
    step.addEventListener('animationend', function (event) {
      if (event.target === step && join.entering === step) { stopEntrance(join); }
    });
  });
}

function setUp(form) {
  var steps = $$('[data-join-step]', form);
  if (!steps.length) { return; }

  var join = {
    form: form,
    steps: steps,
    tabs: $$('[data-join-tab]', form),
    back: $('[data-join-back]', form),
    next: $('[data-join-next]', form),
    submit: $('[data-join-submit]', form),
    status: $('[data-join-status]', form),
    done: $('[data-join-done]', form),
    state: $('[name="state"]', form),
    fields: [],
    zip: null,
    zipRequired: false,
    current: 0,
    finished: false,
    waiting: [],            /* fields whose check is waiting for a press to end */
    press: null,            /* the latest click made with a pointer: { at, x, y } */
    movedBy: null,          /* the press that last changed the step, if a press did */
    entering: null,         /* the step that is sliding in, if any */
    entranceTimer: 0,
    sayTimer: 0
  };

  readFields(join);
  join.zip = join.fields.filter(function (field) { return !field.isGroup && kindOf(field.el) === 'zip'; })[0] || null;
  join.zipRequired = !!join.zip && join.zip.el.required;

  /* This file does the checking, so the browser's own check is switched off. Left on, the browser
     would stop Enter and the last button at the first wrong field, even one on a hidden step,
     show its own bubble, and never tell this file that anything had been pressed. The page says
     this already (novalidate); it is repeated here so that nothing depends on the page saying it. */
  form.noValidate = true;

  wire(join);
  followState(join);
  paint(join);              /* start at step 1, whatever the page or a restored tab says */
  joins.push(join);
}

$$('form[data-join]').forEach(setUp);

/* Motion was switched off while a step was sliding in: it goes straight to its place. */
doc.addEventListener('alp:motion', function (event) {
  if (event.detail && event.detail.off) { joins.forEach(stopEntrance); }
});

/* A browser may put earlier answers back into the fields when a page is reloaded or returned
   to, without saying so. The ZIP rule is read again once the page is fully shown. */
window.addEventListener('pageshow', function () { joins.forEach(followState); });
