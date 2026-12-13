/* Popups: preview cards for links, glossary cards, tooltips, one-time hints and the phone sheet.

   In plain words:
   - A link that says where it leads (data-ref for a page or section of this site, data-ext for an
     outside page) shows a small preview card when the mouse rests on it or the keyboard lands on it.
   - A dotted glossary word (button.term) shows the same kind of card. A click or tap keeps it open.
   - Anything with data-tip shows a one-line tooltip.
   - On a touch screen, a tap on an inline cross-reference opens a sheet at the bottom of the screen
     with the same preview and an Open button, instead of leaving the page at once.
   - A one-time hint points out each of these features, once ever per browser.

   The words on the cards come from ALP.data.index (see README.md). The looks are in 70-popups.css.
   There is one card, one tooltip, one hint and one sheet element. Each is reused.

   Nothing here listens to scrolling. A popup is placed in page coordinates, so the browser carries
   it along with the page. The few things that move on their own (the pinned header, a scrolling
   panel inside a dialog) are watched with an IntersectionObserver, and only while a popup is open. */

var ALP = window.ALP;
var doc = document;
var root = doc.documentElement;

/* Distances, in pixels. */
var EDGE = 12;                               /* a popup keeps this far from the edges of the window */
var GAP = { card: 10, tip: 8, hint: 12 };    /* space between a popup and the thing it points at */

/* Waits, in milliseconds. */
var OPEN_AFTER = { card: 120, tip: 350 };    /* how long the mouse must rest before a popup opens */
var CLOSE_AFTER = 100;                       /* time allowed to move the mouse from a link onto its card */
var DWELL = 1200;                            /* how long a link must be in view before a hint points at it */
var FADE = 260;                              /* the CSS fade-out takes 240; after this a closed box leaves the page */

var HINT_KEY = 'alp:hints';
var HINT_IDS = ['xref', 'term', 'trail'];

/* The one card or tooltip that is open (see openPopup for what it holds), or null. */
var current = null;
/* A mouse that has not rested long enough yet: { el, timer }. */
var pending = null;
var closeTimer = 0;
var retireTimers = { card: 0, tip: 0 };
var cardEl = null;
var tipEl = null;
/* The trigger the mouse is over right now, if any. */
var hovered = null;
var lastPointerType = '';
/* True after a press inside the open card: the reader is selecting its text, so it must stay. */
var pressInBox = false;
/* Only for browsers that cannot answer :focus-visible: was the last input a key? */
var keyboardMode = false;
/* True while the Escape key that closed one of our popups is still held down. */
var escapeSwallowed = false;

var sheetEl = null;
var sheetCard = null;
var sheetGo = null;
/* The link the open sheet belongs to, so focus can go back to it. */
var sheetLink = null;
var sheetJumped = false;

var hintEl = null;
/* The hint that is showing: { id, target, anchor, box, footing, ... }, or null. */
var hintUp = null;
/* At most one hint per page view. */
var hintShown = false;
/* Links and words a hint could point at: { el, id, timer, ready }. */
var hintSpots = [];
var hintSpotWatch = null;
var trailReady = false;
var hintRetryTimer = 0;
/* Features the reader has already used on this page view. Nobody needs a hint about those. */
var hintUsed = {};

/* ---------- small helpers ---------- */

function make(tag, className, text) {
  var node = doc.createElement(tag);
  if (className) { node.className = className; }
  if (typeof text === 'string') { node.textContent = text; }
  return node;
}

/* An event can start on a piece of text. We always want the element around it. */
function elementOf(node) {
  while (node && node.nodeType !== 1) { node = node.parentNode; }
  return node || null;
}

function clamp(value, low, high) {
  if (value < low) { return low; }
  if (value > high) { return high; }
  return value;
}

function canHover() { return typeof ALP.canHover === 'function' ? ALP.canHover() : true; }
function motionOff() { return typeof ALP.motionOff === 'function' ? ALP.motionOff() : false; }
function detach(node) { if (node && node.parentNode) { node.parentNode.removeChild(node); } }
function isGone(el) { return el.isConnected === false; }
function anyDialogOpen() { return !!doc.querySelector('dialog[open]'); }

function focusQuietly(el) {
  try { el.focus({ preventScroll: true }); } catch (err) { /* an element that cannot take focus: nothing to do */ }
}

/* Is this element focused in the way that shows a focus ring (the keyboard, not a mouse click)? */
function focusShows(el) {
  try { return el.matches(':focus-visible'); } catch (err) { return keyboardMode; }
}

/* ---------- what an element shows ---------- */

function entryFor(key) {
  var index = ALP.data.index || {};
  if (!Object.prototype.hasOwnProperty.call(index, key)) { return null; }
  var entry = index[key];
  if (!entry || typeof entry.t !== 'string' || !entry.t) { return null; }
  return entry;
}

/* The index key of the card an element asks for, or '' when it asks for none. */
function cardKeyOf(el) {
  if (el.nodeName === 'A') {
    if (el.getAttribute('data-preview') === 'off') { return ''; }
    if (el.hasAttribute('data-ref')) { return el.getAttribute('data-ref'); }
    if (el.hasAttribute('data-ext')) { return 'ext:' + el.getAttribute('data-ext'); }
    return '';
  }
  if (el.nodeName === 'BUTTON' && el.classList.contains('term') && el.hasAttribute('data-term')) {
    return 'term:' + el.getAttribute('data-term');
  }
  return '';
}

function tipTextOf(el) {
  var text = el.getAttribute('data-tip');
  return text ? text.trim() : '';
}

/* What this one element would show: a card, a tooltip, or nothing. A card wins over a tooltip,
   so the two never show for the same element. A key that is not in the index shows nothing. */
function whatItShows(el) {
  var key = cardKeyOf(el);
  if (key) {
    var entry = entryFor(key);
    if (entry) { return { el: el, kind: 'card', entry: entry, isTerm: el.nodeName === 'BUTTON' }; }
  }
  if (tipTextOf(el)) { return { el: el, kind: 'tip', entry: null, isTerm: false }; }
  return null;
}

function isOurs(el) {
  if (cardEl && cardEl.contains(el)) { return true; }
  if (tipEl && tipEl.contains(el)) { return true; }
  if (hintEl && hintEl.contains(el)) { return true; }
  return false;
}

/* Climb from where an event happened to the nearest element that shows something. */
function findTrigger(node) {
  var el = elementOf(node);
  if (!el || isOurs(el)) { return null; }
  while (el && el !== root) {
    var shows = whatItShows(el);
    if (shows) { return shows; }
    el = el.parentElement;
  }
  return null;
}

/* The link that is stretched over a whole card (a.stretched inside [data-preview-anchor]). */
function stretchedLinkOf(card) {
  var links = card.querySelectorAll('a.stretched');
  for (var i = 0; i < links.length; i++) {
    if (links[i].closest('[data-preview-anchor]') === card) { return links[i]; }
  }
  return null;
}

/* The same climb, for the mouse only. To the reader a whole-card link is the card. But the
   link's stretched area can shrink while the card is hovered (a heading that slides sideways pulls
   it back to the heading), so the mouse can be on the card and not on the link. Resting anywhere on
   the plain parts of such a card therefore counts as resting on its link. Buttons and other links
   inside the card are left out: the preview must never seem to describe one of those. */
function findHoverTrigger(node) {
  var el = elementOf(node);
  if (!el || isOurs(el)) { return null; }
  var plain = true;
  while (el && el !== root) {
    var shows = whatItShows(el);
    if (shows) { return shows; }
    if (plain && el.hasAttribute('data-preview-anchor')) {
      var link = stretchedLinkOf(el);
      shows = link ? whatItShows(link) : null;
      if (shows && shows.kind === 'card') { return shows; }
    }
    if (el.matches('a, button, input, select, textarea, summary, label, [tabindex]')) { plain = false; }
    el = el.parentElement;
  }
  return null;
}

/* ---------- building the boxes ---------- */

function cardBox() {
  if (!cardEl) {
    cardEl = make('div', 'pop');
    cardEl.id = 'alp-pop';
    cardEl.setAttribute('role', 'tooltip');
  }
  return cardEl;
}

function tipBox() {
  if (!tipEl) {
    tipEl = make('div', 'tip');
    tipEl.id = 'alp-tip';
    tipEl.setAttribute('role', 'tooltip');
  }
  return tipEl;
}

/* Icons are finished SVG markup made by the build, and the only thing this file inserts as HTML.
   Every word that comes from the page or the index goes in as plain text. */
function addIcon(holder, name) {
  var icons = ALP.data.icons || {};
  if (typeof icons[name] === 'string') { holder.insertAdjacentHTML('afterbegin', icons[name]); }
}

/* The top line of a card says what kind of thing the link leads to. */
function kindLine(entry) {
  if (entry.kind === 'term') { return { icon: 'info', label: 'Definition', where: '' }; }
  if (entry.kind === 'section') { return { icon: 'signpost', label: 'Section', where: entry.k || '' }; }
  if (entry.kind === 'ext') {
    var href = String(entry.href || '');
    if (/\.pdf(?:[?#].*)?$/i.test(href)) { return { icon: 'pdf', label: 'Document', where: '' }; }
    if (/^mailto:/i.test(href)) { return { icon: 'mail', label: 'Outside Link', where: '' }; }
    return { icon: 'arrow_up_right', label: 'Outside Link', where: '' };
  }
  return { icon: 'file', label: 'Page', where: '' };
}

/* Fill a holder with a preview: kind line, title, summary, and the small note when there is one.
   The hover card and the phone sheet both use this, so they always say the same thing. */
function fillPreview(holder, entry, titleTag, titleId) {
  holder.textContent = '';

  var kind = kindLine(entry);
  var top = make('p', 'pop__kind');
  top.appendChild(make('span', '', kind.label));
  if (kind.where) { top.appendChild(make('span', 'pop__where', String(kind.where))); }
  addIcon(top, kind.icon);
  holder.appendChild(top);

  var title = make(titleTag, 'pop__title', entry.t);
  if (titleId) { title.id = titleId; }
  holder.appendChild(title);

  if (entry.s) { holder.appendChild(make('p', 'pop__sum', String(entry.s))); }

  if (entry.m) {
    var note = make('p', 'pop__meta');
    note.appendChild(make('span', '', String(entry.m)));
    addIcon(note, 'link');
    holder.appendChild(note);
  }
}

/* ---------- where a popup goes ---------- */

function viewport() {
  return { w: root.clientWidth, h: root.clientHeight };
}

function boxSize(box) {
  return { w: box.offsetWidth, h: box.offsetHeight };
}

/* Pick the side and the spot for a box of a given size next to a target rectangle. Everything here
   is in window coordinates. The box goes on the preferred side when it fits there, on the other
   side when it only fits there, and on the roomier side when it fits on neither. It never comes
   closer than EDGE to the window's edges. With mustClear, a box that would have to cover its target
   is refused instead (null). */
function choosePlace(spot, size, view, gap, prefer, topLimit, mustClear) {
  var rect = spot.rect;
  var roomAbove = rect.top - gap - topLimit;
  var roomBelow = view.h - EDGE - rect.bottom - gap;
  var fitsAbove = size.h <= roomAbove;
  var fitsBelow = size.h <= roomBelow;

  var side = prefer;
  if (prefer === 'top' && !fitsAbove && (fitsBelow || roomBelow > roomAbove)) { side = 'bottom'; }
  if (prefer === 'bottom' && !fitsBelow && (fitsAbove || roomAbove > roomBelow)) { side = 'top'; }
  var fits = side === 'top' ? fitsAbove : fitsBelow;
  if (mustClear && !fits) { return null; }

  /* The size we read is rounded to whole pixels, so allow one more pixel at the far edges. */
  var maxY = Math.max(topLimit, Math.floor(view.h - EDGE - size.h) - 1);
  var across = placeAcross(spot, size, view);
  var y = side === 'top' ? rect.top - gap - size.h : rect.bottom + gap;
  y = clamp(Math.round(y), topLimit, maxY);
  return { x: across.x, y: y, side: side, notch: across.notch };
}

/* Left to right: centred on the aim, but never closer than EDGE to the window's sides. */
function placeAcross(spot, size, view) {
  var maxX = Math.max(EDGE, Math.floor(view.w - EDGE - size.w) - 1);
  var x = clamp(Math.round(spot.aimX - size.w / 2), EDGE, maxX);
  /* The little notch points at the target even when the box had to slide sideways. */
  var notch = clamp(Math.round(spot.aimX - x), 16, Math.max(16, size.w - 16));
  return { x: x, y: 0, side: 'top', notch: notch };
}

/* Is the target wholly above or below the window? That happens when the keyboard lands on a link
   the browser has yet to scroll to (Chrome reports the focus first and then glides the page
   there), and when the window changes size while an open card's link is scrolled out of view. */
function isOutOfWindow(rect, view) {
  return rect.bottom <= 0 || rect.top >= view.h;
}

/* The place for a box whose target is out of the window: beside the target where it is, not held
   inside the window, so the two are together when the target is scrolled into view. Above, or
   below when above would be off the top of the page (pageTop, in window coordinates). */
function placeUnseen(spot, size, view, gap, pageTop) {
  var at = placeAcross(spot, size, view);
  at.y = Math.round(spot.rect.top - gap - size.h);
  if (at.y < pageTop + EDGE) {
    at.side = 'bottom';
    at.y = Math.round(spot.rect.bottom + gap);
  }
  return at;
}

function writePlace(box, footing, origin, at, gap) {
  box.classList.toggle('is-fixed', footing.type === 'window');
  box.style.left = (at.x - origin.x) + 'px';
  box.style.top = (at.y - origin.y) + 'px';
  box.setAttribute('data-placement', at.side);
  box.style.setProperty('--pop-x', at.notch + 'px');
  box.style.setProperty('--pop-gap', gap + 'px');
}

/* ---------- footing: what a popup is fastened to ----------
   "page":   the usual case. The box sits in the page at page coordinates and scrolls with it.
   "window": the trigger is pinned to the window (the sticky header once it has stuck, or anything
             fixed), so the box is pinned too (the CSS class is-fixed).
   "dialog": the trigger is inside an open dialog. The box goes inside that dialog, because a
             modal dialog is drawn above everything else on the page. */

function isStuck(node, style) {
  var top = parseFloat(style.top);
  if (isNaN(top)) { return false; }
  return Math.abs(node.getBoundingClientRect().top - top) < 1.5;
}

function isPinnedToWindow(el) {
  var node = el;
  while (node && node !== doc.body && node !== root) {
    var style = window.getComputedStyle(node);
    if (style.position === 'fixed') { return true; }
    if (style.position === 'sticky' && isStuck(node, style)) { return true; }
    node = node.parentElement;
  }
  return false;
}

function footingFor(el) {
  var dialog = el.closest('dialog[open]');
  if (dialog) { return { type: 'dialog', frame: dialog, parent: dialog }; }
  if (isPinnedToWindow(el)) { return { type: 'window', frame: null, parent: doc.body }; }
  return { type: 'page', frame: doc.body, parent: doc.body };
}

/* Where the footing's own zero point sits in the window right now. Subtracting it turns a place
   in the window into the left and top the box needs. This must agree with the CSS: .pop, .tip
   and .hint are position: absolute (measured from the page, or from the dialog they are inside),
   and position: fixed with is-fixed (measured from the window). */
function footingOrigin(footing) {
  if (footing.type === 'window') { return { x: 0, y: 0 }; }
  if (footing.type === 'dialog') {
    var d = footing.frame;
    var r = d.getBoundingClientRect();
    return { x: r.left + d.clientLeft - d.scrollLeft, y: r.top + d.clientTop - d.scrollTop };
  }
  /* An absolute box in <body> is measured from the top of the page, unless a stylesheet has
     made <body> or <html> a positioned box, in which case it is measured from that box. */
  var body = doc.body;
  if (window.getComputedStyle(body).position !== 'static') {
    var b = body.getBoundingClientRect();
    return { x: b.left + body.clientLeft, y: b.top + body.clientTop };
  }
  if (window.getComputedStyle(root).position !== 'static') {
    var h = root.getBoundingClientRect();
    return { x: h.left + root.clientLeft, y: h.top + root.clientTop };
  }
  return { x: -window.pageXOffset, y: -window.pageYOffset };
}

/* ---------- noticing that a target has moved, without listening to scrolling ----------
   An IntersectionObserver reports when the overlap between an element and a rectangle changes.
   We give it a rectangle drawn exactly around the target, measured from the target's footing (the
   page, the window or a dialog). While the target stays put inside its footing the overlap stays
   whole and nothing runs, however much the page scrolls. The moment the target shifts (the header
   sticks or lets go, a panel inside a dialog scrolls, the layout changes) the overlap shrinks, we
   are told once, and the popup is put back beside its target. */

function frameRect(frame) {
  if (!frame) { return { left: 0, top: 0, right: root.clientWidth, bottom: root.clientHeight }; }
  var r = frame.getBoundingClientRect();
  var left = r.left + frame.clientLeft;
  var top = r.top + frame.clientTop;
  return { left: left, top: top, right: left + frame.clientWidth, bottom: top + frame.clientHeight };
}

function snapshot(el, frame) {
  var a = el.getBoundingClientRect();
  var f = frameRect(frame);
  return {
    left: a.left - f.left, top: a.top - f.top, width: a.width, height: a.height,
    frameWidth: f.right - f.left, frameHeight: f.bottom - f.top,
    /* how far each side of the frame must be pulled in to sit on the target, rounded outwards */
    margin: [Math.ceil(f.top - a.top), Math.ceil(a.right - f.right), Math.ceil(a.bottom - f.bottom), Math.ceil(f.left - a.left)]
  };
}

function differs(a, b) { return Math.abs(a - b) > 0.5; }

function disarmWatch(item) {
  if (item.io) { item.io.disconnect(); }
  if (item.sizeWatch) { item.sizeWatch.disconnect(); }
  item.io = null;
  item.sizeWatch = null;
}

/* What the target is measured against: its dialog, the window (null) or the page.
   One special case, underPage: a hint for something in a pinned panel that the page can slide
   over (a card that sticks while the next card comes up over it). The target stands still in the
   window, so it is measured against the page instead, and we hear about it as the page moves. */
function watchFrameOf(item) {
  if (item.footing.type === 'dialog') { return item.footing.frame; }
  if (item.footing.type === 'window' && !item.underPage) { return null; }
  return doc.body;
}

/* item is an open popup or the open hint: it has anchor, footing, io and moved(). */
function armWatch(item) {
  disarmWatch(item);
  if (!('IntersectionObserver' in window)) { return; }
  var frame = watchFrameOf(item);
  var before = snapshot(item.anchor, frame);

  /* One step for each pixel of the target's longer side, so a move of a pixel or two is noticed. */
  var steps = clamp(Math.ceil(Math.max(before.width, before.height)), 20, 400);
  var thresholds = [];
  for (var i = 0; i <= steps; i++) { thresholds.push(i / steps); }

  var io = null;
  var check = function () {
    if (item.io !== io) { return; }
    var now = snapshot(item.anchor, frame);
    var moved = differs(now.left, before.left) || differs(now.top, before.top) ||
      differs(now.width, before.width) || differs(now.height, before.height);
    if (moved) { item.moved(); return; }
    /* The target is where it was but its footing changed size, so the rectangle we drew is stale. */
    if (differs(now.frameWidth, before.frameWidth) || differs(now.frameHeight, before.frameHeight)) { armWatch(item); }
  };
  try {
    io = new IntersectionObserver(check, { root: frame, rootMargin: before.margin.join('px ') + 'px', threshold: thresholds });
  } catch (err) {
    return;
  }
  io.observe(item.anchor);
  item.io = io;

  /* The rectangle's far sides are measured from the footing's far sides. When the page grows
     above the target, the target and the bottom of the page move down together and the overlap
     stays whole, so the observer above says nothing. A change in the footing's size is therefore
     watched as well, and the target is looked at again when it happens. */
  if (frame && 'ResizeObserver' in window) {
    item.sizeWatch = new ResizeObserver(check);
    item.sizeWatch.observe(frame);
  }
}

/* ---------- cards and tooltips: placing ---------- */

/* A link that covers a whole card ([data-preview-anchor] on an ancestor) is placed against that
   card's box. Glossary words and tooltips always use their own box. */
function anchorOf(shows) {
  if (shows.kind === 'card' && !shows.isTerm) {
    var box = shows.el.closest('[data-preview-anchor]');
    if (box) { return box; }
  }
  return shows.el;
}

/* A link that wraps over two lines is two rectangles. Use the one the mouse came in on, or the
   first one when the keyboard opened the card. */
function choosePart(parts, point) {
  var best = -1;
  var bestGap = Infinity;
  for (var i = 0; i < parts.length; i++) {
    var r = parts[i];
    if (r.width === 0 || r.height === 0) { continue; }
    if (!point) { return i; }
    var dx = Math.max(r.left - point.x, 0, point.x - r.right);
    var dy = Math.max(r.top - point.y, 0, point.y - r.bottom);
    if (dx + dy < bestGap) { bestGap = dx + dy; best = i; }
  }
  return best;
}

function lineRect(popup, whole) {
  var parts = popup.trigger.getClientRects();
  if (parts.length < 2) { return whole; }
  if (popup.part < 0) { popup.part = choosePart(parts, popup.point); }
  if (popup.part < 0 || popup.part >= parts.length) { return whole; }
  return parts[popup.part];
}

/* Across a wide card, aim at where the mouse came in rather than the middle, so the preview opens
   near the pointer. It is remembered as a share of the width, so it still holds after a resize. */
function aimAcross(popup, rect) {
  if (popup.aim < 0) {
    popup.aim = 0.5;
    if (popup.point && rect.width > 0) { popup.aim = clamp((popup.point.x - rect.left) / rect.width, 0, 1); }
  }
  var inset = Math.min(24, rect.width / 2);
  return clamp(rect.left + rect.width * popup.aim, rect.left + inset, rect.right - inset);
}

/* The rectangle a popup points at and the x it aims for, or null when its target is gone or hidden. */
function aimFor(popup) {
  var el = popup.anchor;
  if (isGone(el)) { return null; }
  var rect = el.getBoundingClientRect();
  if (rect.width === 0 && rect.height === 0) { return null; }
  if (popup.anchor !== popup.trigger) { return { rect: rect, aimX: aimAcross(popup, rect) }; }
  if (popup.kind === 'card') { rect = lineRect(popup, rect); }
  return { rect: rect, aimX: rect.left + rect.width / 2 };
}

/* Read everything first, then write. Returns false (and closes the popup) when its target is gone. */
function positionPopup(popup) {
  var spot = aimFor(popup);
  if (!spot) {
    if (current === popup) { closePopup(true); }
    return false;
  }
  var size = boxSize(popup.box);
  var view = viewport();
  var footing = footingFor(popup.trigger);
  var origin = footingOrigin(footing);
  var unseen = isOutOfWindow(spot.rect, view);
  var at = unseen ? placeUnseen(spot, size, view, GAP[popup.kind], origin.y)
    : choosePlace(spot, size, view, GAP[popup.kind], 'top', EDGE, false);

  popup.footing = footing;
  writePlace(popup.box, footing, origin, at, GAP[popup.kind]);
  if (unseen) { awaitArrival(popup); } else { stopArrival(popup); }
  return true;
}

/* A popup that was placed while its target was out of the window is placed again, properly, once
   the target has come into view. No scroll listener: an IntersectionObserver on the target against
   the window, kept only until the target has arrived (or the popup closes). */
function stopArrival(popup) {
  if (popup.arrival) { popup.arrival.disconnect(); }
  popup.arrival = null;
}

function awaitArrival(popup) {
  if (popup.arrival || !('IntersectionObserver' in window)) { return; }
  var io = null;
  io = new IntersectionObserver(function (entries) {
    if (popup.arrival !== io) { return; }
    var last = entries[entries.length - 1];
    /* Wait until enough of the target shows for the box to sit at its proper distance from it. */
    var enough = Math.min(24, last.boundingClientRect.height * 0.7);
    if (!last.isIntersecting || last.intersectionRect.height < enough) { return; }
    stopArrival(popup);
    if (current === popup && positionPopup(popup)) { armWatch(popup); }
  }, { threshold: [0, 0.25, 0.5, 0.75, 1] });
  io.observe(popup.anchor);
  popup.arrival = io;
}

/* ---------- cards and tooltips: the link to the trigger for screen readers ---------- */

/* aria-describedby gains our box's id, after whatever was already there. */
function describeWith(popup) {
  if (popup.described) { return; }
  var before = popup.trigger.getAttribute('aria-describedby');
  popup.trigger.setAttribute('aria-describedby', before ? before + ' ' + popup.box.id : popup.box.id);
  popup.described = { before: before };
}

/* Put aria-describedby back exactly as it was. If something else changed it in the meantime,
   take out only our own id and leave the rest alone. */
function describeNoMore(popup) {
  if (!popup.described) { return; }
  var id = popup.box.id;
  var before = popup.described.before;
  var ours = before ? before + ' ' + id : id;
  var now = popup.trigger.getAttribute('aria-describedby');
  popup.described = null;

  if (now === ours) {
    if (before === null) { popup.trigger.removeAttribute('aria-describedby'); }
    else { popup.trigger.setAttribute('aria-describedby', before); }
    return;
  }
  if (now === null) { return; }
  var rest = now.split(/\s+/).filter(function (token) { return token && token !== id; });
  if (rest.length) { popup.trigger.setAttribute('aria-describedby', rest.join(' ')); }
  else { popup.trigger.removeAttribute('aria-describedby'); }
}

/* A tooltip that only repeats the element's own aria-label would be read out twice, so it is
   left unlinked. Any other tooltip is linked like a card. */
function syncTipDescription(popup) {
  var label = (popup.trigger.getAttribute('aria-label') || '').trim();
  if (label === tipTextOf(popup.trigger)) { describeNoMore(popup); } else { describeWith(popup); }
}

/* Scripts change data-tip (the theme and motion buttons do). While a tooltip is open it follows. */
function refreshTip(popup) {
  var text = tipTextOf(popup.trigger);
  if (!text) { closePopup(); return; }
  if (popup.box.textContent !== text) { popup.box.textContent = text; }
  syncTipDescription(popup);
  if (positionPopup(popup)) { armWatch(popup); }
}

function watchTipText(popup) {
  if (!('MutationObserver' in window)) { return; }
  popup.textWatch = new MutationObserver(function () {
    if (current === popup) { refreshTip(popup); }
  });
  popup.textWatch.observe(popup.trigger, { attributes: true, attributeFilter: ['data-tip', 'aria-label'] });
}

/* ---------- cards and tooltips: opening and closing ----------
   A popup stays open while something holds it: the mouse (hover), keyboard focus (focus), or a
   click on a glossary word (pinned). It closes when the last hold lets go. */

function stopCloseTimer() {
  clearTimeout(closeTimer);
  closeTimer = 0;
}

function closeIfUnheld() {
  closeTimer = 0;
  if (current && !current.hover && !current.focus && !current.pinned) { closePopup(); }
}

/* The short wait is what lets the mouse cross the gap from a link onto its card. */
function startCloseTimer() {
  stopCloseTimer();
  closeTimer = setTimeout(closeIfUnheld, CLOSE_AFTER);
}

function cancelPending() {
  if (pending) { clearTimeout(pending.timer); }
  pending = null;
}

function startPending(shows, point) {
  cancelPending();
  var el = shows.el;
  var timer = setTimeout(function () {
    pending = null;
    if (isGone(el)) { return; }
    var fresh = whatItShows(el);          /* look again: the page may have changed while we waited */
    if (fresh) { openPopup(fresh, 'hover', point); }
  }, OPEN_AFTER[shows.kind]);
  pending = { el: el, timer: timer };
}

function addHold(popup, reason) {
  if (reason === 'hover') { popup.hover = true; }
  if (reason === 'focus') { popup.focus = true; }
  if (reason === 'pin') { popup.pinned = true; }
  stopCloseTimer();
}

/* A closed box fades out, then leaves the page, so a stale box can never stretch the page. */
function retireBox(box, kind, atOnce) {
  clearTimeout(retireTimers[kind]);
  if (atOnce || motionOff()) { detach(box); return; }
  retireTimers[kind] = setTimeout(function () {
    if (!current || current.box !== box) { detach(box); }
  }, FADE);
}

/* The reader has found this feature unaided, so the hint about it can stay away on this page view. */
function noteUsed(popup) {
  if (popup.isTerm) { hintUsed.term = true; return; }
  if (popup.trigger.classList.contains('xref')) { hintUsed.xref = true; }
}

/* shows: what findTrigger or whatItShows returned. reason: 'hover', 'focus' or 'pin'.
   point: where the mouse came in, when there was a mouse. */
function openPopup(shows, reason, point) {
  if (current && current.trigger === shows.el) { addHold(current, reason); return; }
  closePopup(true);                       /* one at a time */
  cancelPending();
  dismissHint();                          /* a hint steps aside for the real thing */

  var isCard = shows.kind === 'card';
  var box = isCard ? cardBox() : tipBox();
  if (isCard) { fillPreview(box, shows.entry, 'p', ''); } else { box.textContent = tipTextOf(shows.el); }

  var footing = footingFor(shows.el);
  clearTimeout(retireTimers[shows.kind]);
  if (box.parentNode !== footing.parent) { footing.parent.appendChild(box); }

  var popup = {
    kind: shows.kind,
    trigger: shows.el,
    isTerm: shows.isTerm,
    box: box,
    anchor: anchorOf(shows),
    footing: footing,
    point: point || null,     /* where the mouse came in */
    part: -1,                 /* which line of a wrapped link the card points at */
    aim: -1,                  /* where across a wide card it aims, as a share of the width */
    hover: reason === 'hover' || hovered === shows.el,
    focus: reason === 'focus' || (doc.activeElement === shows.el && focusShows(shows.el)),
    pinned: reason === 'pin',
    described: null,
    textWatch: null,
    io: null,
    sizeWatch: null,
    arrival: null,
    moved: null
  };
  popup.moved = function () {
    if (current === popup && positionPopup(popup)) { armWatch(popup); }
  };
  current = popup;
  if (!positionPopup(popup)) { return; }

  /* Reading the box here makes the browser take note of where it starts, so that it eases in. */
  if (!motionOff()) { box.getBoundingClientRect(); }
  box.classList.add('is-open');

  if (isCard) {
    describeWith(popup);
    popup.trigger.classList.add('is-open');
    if (popup.isTerm) { popup.trigger.setAttribute('aria-expanded', 'true'); }
    noteUsed(popup);
  } else {
    syncTipDescription(popup);
    watchTipText(popup);
  }
  armWatch(popup);
}

/* atOnce: no fade, because another popup is taking its place or its dialog has closed. */
function closePopup(atOnce) {
  var popup = current;
  if (!popup) { return; }
  current = null;
  stopCloseTimer();
  pressInBox = false;
  disarmWatch(popup);
  stopArrival(popup);
  if (popup.textWatch) { popup.textWatch.disconnect(); }
  popup.textWatch = null;

  describeNoMore(popup);
  if (popup.kind === 'card') {
    popup.trigger.classList.remove('is-open');
    if (popup.isTerm) { popup.trigger.setAttribute('aria-expanded', 'false'); }
  }
  popup.box.classList.remove('is-open');
  retireBox(popup.box, popup.kind, atOnce === true);
  if (atOnce !== true) { tryHintsSoon(); }  /* a hint that was waiting for the card to go may show now */
}

/* Is this element part of the open popup: its trigger, the card box it is placed against, or the
   popup itself? The mouse may wander over all three without the popup closing. */
function isPartOfCurrent(el) {
  if (!current) { return false; }
  if (current.trigger.contains(el) || current.box.contains(el)) { return true; }
  return current.anchor !== current.trigger && current.anchor.contains(el);
}

/* ---------- glossary words ----------
   A click toggles the card. One exception: when the card is only open because the mouse is resting
   on the word, a mouse click keeps it open (pins it) rather than snatching it away from under the
   pointer. The next click closes it. From the keyboard, Enter and Space always toggle. */

function clickSource(event) {
  if (typeof event.pointerType === 'string') {
    if (event.pointerType === '') { return 'keyboard'; }
    return event.pointerType;
  }
  if (event.detail === 0) { return 'keyboard'; }
  return lastPointerType || 'mouse';
}

function toggleTerm(shows, event) {
  var isOpen = !!current && current.trigger === shows.el;
  if (!isOpen) { openPopup(shows, 'pin', null); return; }
  if (current.pinned || clickSource(event) === 'keyboard') { closePopup(); return; }
  current.pinned = true;
}

/* ---------- the phone sheet ----------
   A tap on an inline cross-reference (a.xref with no data-preview) opens this instead of following
   the link at once: the same preview, a real link to go on, and a Close button. */

function closeSheet() {
  if (!sheetEl) { return; }
  if (typeof ALP.closeDialog === 'function') { ALP.closeDialog(sheetEl); }
  else if (typeof sheetEl.close === 'function') { sheetEl.close(); }
}

/* Does this link only move to another place on the page we are already on? */
function isSamePageJump(link) {
  if (!link.hash || link.target === '_blank') { return false; }
  return link.host === window.location.host && link.pathname === window.location.pathname &&
    link.search === window.location.search;
}

function onSheetClosed() {
  var link = sheetLink;
  if (link) {
    link.classList.remove('is-open');
    /* Focus goes back to the link the sheet came from, unless the reader has just jumped
       somewhere else on this page. sheetLink is still set here, so no card opens for it. */
    if (!sheetJumped && !isGone(link) && doc.activeElement !== link) { focusQuietly(link); }
  }
  sheetLink = null;
  sheetJumped = false;
}

function sheetBox() {
  if (sheetEl) { return sheetEl; }
  sheetEl = make('dialog', 'sheet');
  sheetEl.setAttribute('aria-labelledby', 'alp-sheet-title');
  var panel = make('div', 'sheet__panel');
  sheetCard = make('div', 'sheet__card');
  var actions = make('div', 'sheet__actions');
  sheetGo = make('a', 'btn btn--accent', 'Open');
  var close = make('button', 'btn btn--quiet', 'Close');
  close.type = 'button';

  actions.appendChild(sheetGo);
  actions.appendChild(close);
  panel.appendChild(sheetCard);
  panel.appendChild(actions);
  sheetEl.appendChild(panel);

  close.addEventListener('click', closeSheet);
  /* Close first, then let the link do its work, so a jump within the page is not hidden behind the sheet. */
  sheetGo.addEventListener('click', function () {
    sheetJumped = isSamePageJump(sheetGo);
    closeSheet();
  });
  sheetEl.addEventListener('close', onSheetClosed);
  doc.body.appendChild(sheetEl);
  return sheetEl;
}

function copyAttribute(from, to, name) {
  if (from.hasAttribute(name)) { to.setAttribute(name, from.getAttribute(name)); }
  else { to.removeAttribute(name); }
}

function openSheet(shows) {
  var link = shows.el;
  var box = sheetBox();
  fillPreview(sheetCard, shows.entry, 'h2', 'alp-sheet-title');
  copyAttribute(link, sheetGo, 'href');
  copyAttribute(link, sheetGo, 'target');
  copyAttribute(link, sheetGo, 'rel');
  copyAttribute(link, sheetGo, 'aria-describedby');     /* the "Opens in a new tab." note, when the link has it */

  sheetLink = link;
  sheetJumped = false;
  link.classList.add('is-open');
  hintUsed.xref = true;
  dismissHint();
  ALP.openDialog(box);
}

/* Only a plain tap or click is held back. Ctrl, Cmd, Shift and Alt clicks mean "open this somewhere
   else" and always go straight through, and so does anything another script has already handled. */
function shouldOpenSheet(shows, event, cardWasOpen) {
  var link = shows.el;
  if (shows.kind !== 'card' || shows.isTerm) { return false; }
  if (!link.classList.contains('xref') || link.hasAttribute('data-preview')) { return false; }
  if (event.defaultPrevented) { return false; }
  if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) { return false; }
  if (typeof ALP.openDialog !== 'function') { return false; }

  var source = clickSource(event);
  if (source === 'touch') { return true; }
  if (canHover()) { return false; }
  /* No hover on this device. A keyboard reader who has just read the card on focus goes straight on. */
  if (source === 'keyboard' && cardWasOpen) { return false; }
  return true;
}

/* ---------- one-time hints ----------
   Each hint shows once ever per browser (ids kept in alp:hints), one at a time, at most one per
   page view, never while a dialog or a card is open, and never on top of what it points at. */

function readSeenHints() {
  var raw = ALP.store && typeof ALP.store.get === 'function' ? ALP.store.get(HINT_KEY) : null;
  if (!raw) { return []; }
  try {
    var list = JSON.parse(raw);
    if (Array.isArray(list)) { return list.filter(function (id) { return typeof id === 'string'; }); }
  } catch (err) {
    /* something unreadable was saved: carry on as if nothing was */
  }
  return [];
}

function markHintSeen(id) {
  var list = readSeenHints();
  if (list.indexOf(id) === -1) { list.push(id); }
  if (ALP.store && typeof ALP.store.set === 'function') { ALP.store.set(HINT_KEY, JSON.stringify(list)); }
}

function hintCopy(id) {
  if (id === 'xref') {
    if (canHover()) { return { icon: 'cursor', text: 'Hover a marked link to preview where it goes.' }; }
    return { icon: 'tap', text: 'Tap a marked link to preview where it goes.' };
  }
  if (id === 'term') { return { icon: 'info', text: 'Dotted words open a short definition.' }; }
  return { icon: 'path', text: 'This ring tracks your route through the site.' };
}

/* Returns the paragraph that holds the words. */
function fillHint(box, id) {
  var copy = hintCopy(id);
  box.textContent = '';
  var icon = make('span', 'hint__icon');
  icon.setAttribute('aria-hidden', 'true');
  addIcon(icon, copy.icon);
  var words = make('p', 'hint__text', copy.text);
  var close = make('button', 'hint__close', 'Got It');
  close.type = 'button';
  box.appendChild(icon);
  box.appendChild(words);
  box.appendChild(close);
  return words;
}

function siteHeader() { return ALP.$('[data-header]'); }

function headerHeight() {
  var header = siteHeader();
  return header ? Math.round(header.getBoundingClientRect().height) : 0;
}

/* Can the reader actually see this element in the window right now? */
function isOnScreen(el) {
  if (isGone(el)) { return false; }
  var r = el.getBoundingClientRect();
  if (r.width === 0 && r.height === 0) { return false; }
  if (r.bottom <= 0 || r.right <= 0 || r.top >= root.clientHeight || r.left >= root.clientWidth) { return false; }
  if (typeof el.checkVisibility === 'function') {
    return el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true, opacityProperty: true, visibilityProperty: true });
  }
  return window.getComputedStyle(el).visibility !== 'hidden';
}

/* Is something else drawn on top of this element (a pinned card that has slid over it, say)? */
function isCovered(el) {
  var parts = el.getClientRects();
  if (!parts.length) { return false; }
  var r = parts[0];
  var x = r.left + r.width / 2;
  var y = r.top + r.height / 2;
  if (x < 0 || y < 0 || x >= root.clientWidth || y >= root.clientHeight) { return false; }
  var top = doc.elementFromPoint(x, y);
  if (!top || top === el || el.contains(top) || top.contains(el)) { return false; }
  return true;
}

/* Would a hint box at this place lie on top of another link or button near its target? (Marked
   links often come in a short list, one under the other, and the hint should not hide the next one.) */
function liesOnAnother(hint, at, size) {
  var near = hint.target.closest('section, article, aside, nav, header, footer, main') || doc.body;
  var others = near.querySelectorAll('a[href], button');
  for (var i = 0; i < others.length; i++) {
    var el = others[i];
    if (el === hint.target || el.contains(hint.target) || hint.box.contains(el)) { continue; }
    var parts = el.getClientRects();
    for (var j = 0; j < parts.length; j++) {
      var r = parts[j];
      if (r.right > at.x && r.left < at.x + size.w && r.bottom > at.y && r.top < at.y + size.h) { return true; }
    }
  }
  return false;
}

/* Put the hint below its target, or above when there is no room below or when it would hide a
   neighbouring link there and would not above. It is never allowed to cover the target, and a hint
   for something in the page stays clear of the pinned header. Returns false when no such place exists. */
function placeHint(hint) {
  var rect = hint.anchor.getBoundingClientRect();
  if (rect.width === 0 && rect.height === 0) { return false; }
  var size = boxSize(hint.box);
  var view = viewport();
  var footing = footingFor(hint.anchor);
  var origin = footingOrigin(footing);
  var header = siteHeader();
  var topLimit = EDGE;
  if (header && !header.contains(hint.anchor)) {
    topLimit = Math.max(EDGE, Math.round(header.getBoundingClientRect().bottom) + 4);
  }
  var spot = { rect: rect, aimX: rect.left + rect.width / 2 };
  var at = choosePlace(spot, size, view, GAP.hint, 'bottom', topLimit, true);
  if (!at) { return false; }
  if (at.side === 'bottom' && liesOnAnother(hint, at, size)) {
    var above = choosePlace(spot, size, view, GAP.hint, 'top', topLimit, true);
    if (above && above.side === 'top' && !liesOnAnother(hint, above, size)) { at = above; }
  }

  hint.footing = footing;
  /* Pinned to the window, but not part of the header: the page can slide over it (see watchFrameOf). */
  hint.underPage = footing.type === 'window' && !(header && header.contains(hint.anchor));
  writePlace(hint.box, footing, origin, at, GAP.hint);
  return true;
}

function stopHintSpots() {
  if (hintSpotWatch) { hintSpotWatch.disconnect(); }
  hintSpotWatch = null;
  hintSpots.forEach(function (spot) { clearTimeout(spot.timer); });
  hintSpots = [];
  trailReady = false;
}

function dismissHint() {
  var hint = hintUp;
  if (!hint) { return; }
  hintUp = null;
  disarmWatch(hint);
  if (hint.viewWatch) { hint.viewWatch.disconnect(); }
  if (hint.dialogWatch) { hint.dialogWatch.disconnect(); }
  hint.target.classList.remove('is-hinted');

  /* If the keyboard was on "Got It", hand focus to the thing the hint was about. */
  var hadFocus = hint.box.contains(doc.activeElement);
  hint.box.classList.remove('is-open');
  if (hadFocus && !isGone(hint.target)) { focusQuietly(hint.target); }

  /* One hint per page view, so the box is not needed again: let it fade, then take it out. */
  var box = hint.box;
  hintEl = null;
  if (motionOff()) { detach(box); } else { setTimeout(function () { detach(box); }, FADE + 80); }
}

/* While a hint is up: keep it beside its target, and take it down when the target leaves the
   window, is covered, or a dialog opens. */
function watchHint(hint) {
  hint.moved = function () {
    if (hintUp !== hint) { return; }
    if (isCovered(hint.target) || !placeHint(hint)) { dismissHint(); return; }
    armWatch(hint);
  };
  armWatch(hint);

  var header = siteHeader();
  var underHeader = header && !header.contains(hint.target) ? headerHeight() : 0;
  hint.viewWatch = new IntersectionObserver(function (entries) {
    var last = entries[entries.length - 1];
    if (hintUp === hint && !last.isIntersecting) { dismissHint(); }
  }, { rootMargin: '-' + underHeader + 'px 0px 0px 0px', threshold: 0 });
  hint.viewWatch.observe(hint.target);

  if ('MutationObserver' in window) {
    hint.dialogWatch = new MutationObserver(function () {
      if (hintUp === hint && anyDialogOpen()) { dismissHint(); }
    });
    hint.dialogWatch.observe(doc.body, { attributes: true, attributeFilter: ['open'], subtree: true });
  }
}

/* Try to show one hint. Returns true when it is now on screen. */
function showHint(id, target) {
  if (hintUsed[id] || !hintEl) { return false; }
  if (readSeenHints().indexOf(id) !== -1) { return false; }
  if (!isOnScreen(target) || isCovered(target)) { return false; }

  var hint = {
    id: id, target: target, anchor: target, box: hintEl,
    footing: null, underPage: false, io: null, moved: null, viewWatch: null, dialogWatch: null
  };
  var words = fillHint(hint.box, id);
  if (!placeHint(hint)) { hint.box.textContent = ''; return false; }

  hintUp = hint;
  hintShown = true;
  markHintSeen(id);                 /* it counts as seen the moment it shows */
  stopHintSpots();                  /* one hint per page view: nothing more to look for */
  target.classList.add('is-hinted');
  if (!motionOff()) { hint.box.getBoundingClientRect(); }
  hint.box.classList.add('is-open');
  /* Writing the words again now that the box can be seen gives a screen reader a change to announce. */
  words.textContent = hintCopy(id).text;
  watchHint(hint);
  return true;
}

/* Called when a hint may be due: a link has been in view long enough, or the reader has passed
   the page head. Shows the first hint that is ready, if nothing is in its way. */
function tryHints() {
  if (!hintEl || hintShown || hintUp) { return; }
  if (current || anyDialogOpen()) { return; }
  for (var i = 0; i < hintSpots.length; i++) {
    var spot = hintSpots[i];
    if (spot.ready && showHint(spot.id, spot.el)) { return; }
  }
  if (trailReady) {
    var ring = ALP.$('[data-header] [data-trail-toggle]');
    if (ring) { showHint('trail', ring); }
  }
}

/* A card or a dialog has just closed. Give the reader a moment before a waiting hint appears, so
   it never flashes up in the middle of what they are doing. One timer, run once. */
function tryHintsSoon() {
  if (!hintEl || hintShown) { return; }
  clearTimeout(hintRetryTimer);
  hintRetryTimer = setTimeout(tryHints, 600);
}

function spotOf(el) {
  for (var i = 0; i < hintSpots.length; i++) {
    if (hintSpots[i].el === el) { return hintSpots[i]; }
  }
  return null;
}

/* A link or word becomes "ready" once it has been fully in view for DWELL, and stops being
   ready when it leaves. */
function onHintSpotsSeen(entries) {
  entries.forEach(function (entry) {
    var spot = spotOf(entry.target);
    if (!spot) { return; }
    var inView = entry.isIntersecting && entry.intersectionRatio >= 0.98;
    if (!inView) {
      clearTimeout(spot.timer);
      spot.timer = 0;
      spot.ready = false;
      return;
    }
    if (spot.timer || spot.ready) { return; }
    spot.timer = setTimeout(function () {
      spot.timer = 0;
      spot.ready = true;
      tryHints();
    }, DWELL);
  });
}

function collectHintSpots(list, id) {
  list.forEach(function (el) {
    var shows = whatItShows(el);
    if (!shows || shows.kind !== 'card') { return; }
    /* "Marked links" are the ones that preview on a hover and on a tap alike. */
    if (id === 'xref' && el.hasAttribute('data-preview')) { return; }
    hintSpots.push({ el: el, id: id, timer: 0, ready: false });
  });
}

function onDeep(event) {
  trailReady = !!(event && event.detail && event.detail.deep);
  if (trailReady) { tryHints(); }
}

function setUpHints() {
  if (!('IntersectionObserver' in window) || !doc.body) { return; }
  var seen = readSeenHints();
  var left = HINT_IDS.filter(function (id) { return seen.indexOf(id) === -1; });
  if (!left.length) { return; }

  /* The box is in the page from the start, empty and hidden, so that a screen reader is already
     listening to it (role="status") when the words arrive. */
  hintEl = make('div', 'hint');
  hintEl.setAttribute('role', 'status');
  doc.body.appendChild(hintEl);

  var main = ALP.$('main');
  if (main && left.indexOf('xref') !== -1) { collectHintSpots(ALP.$$('a.xref', main), 'xref'); }
  if (main && left.indexOf('term') !== -1) { collectHintSpots(ALP.$$('button.term[data-term]', main), 'term'); }
  if (hintSpots.length) {
    hintSpotWatch = new IntersectionObserver(onHintSpotsSeen, {
      rootMargin: '-' + headerHeight() + 'px 0px 0px 0px',
      threshold: [0, 0.98]
    });
    hintSpots.forEach(function (spot) { hintSpotWatch.observe(spot.el); });
  }

  if (left.indexOf('trail') !== -1) {
    doc.addEventListener('alp:deep', onDeep);
    var header = siteHeader();
    if (header && header.classList.contains('is-deep')) { onDeep({ detail: { deep: true } }); }
  }
}

/* ---------- events: one set of listeners on the document for every trigger ---------- */

function onPointerOver(event) {
  if (event.pointerType === 'touch') { return; }      /* a finger does not hover */
  var target = elementOf(event.target);
  if (!target) { return; }

  var overBox = !!current && current.box.contains(target);
  var shows = overBox ? null : findHoverTrigger(target);
  hovered = shows ? shows.el : null;

  if (current) {
    if (isPartOfCurrent(target)) {
      current.hover = true;
      stopCloseTimer();
    } else if (current.hover) {
      current.hover = false;
      startCloseTimer();
    }
  }

  if (!shows || (current && current.trigger === shows.el)) { cancelPending(); return; }
  if (pending && pending.el === shows.el) { return; }
  cancelPending();
  /* Count only a real arrival. Moving between the words inside one link is not a new visit, so a
     card that was just put away with a click or Escape does not come straight back. */
  var cameFrom = event.relatedTarget ? findHoverTrigger(event.relatedTarget) : null;
  if (cameFrom && cameFrom.el === shows.el) { return; }
  startPending(shows, { x: event.clientX, y: event.clientY });
}

function onPointerOut(event) {
  if (event.pointerType === 'touch') { return; }
  if (event.relatedTarget) { return; }                /* it went to another element: onPointerOver sees that */
  /* The mouse left the page altogether. */
  hovered = null;
  cancelPending();
  if (current && current.hover) {
    current.hover = false;
    startCloseTimer();
  }
}

function onPointerDown(event) {
  lastPointerType = event.pointerType || 'mouse';
  keyboardMode = false;
  cancelPending();                                    /* a press is not a rest */
  var target = elementOf(event.target);
  pressInBox = !!current && !!target && current.box.contains(target);
  if (!current || !target || pressInBox) { return; }
  if (!current.trigger.contains(target)) { closePopup(); return; }     /* a press anywhere else puts it away */
  if (current.kind === 'tip') { closePopup(); }       /* pressing the thing a tooltip names hides the tooltip */
}

function onFocusIn(event) {
  var target = elementOf(event.target);
  if (!target) { return; }
  if (sheetLink && target === sheetLink) { return; }  /* focus coming back from the sheet: the preview was just read */
  var shows = findTrigger(target);
  if (!shows) { return; }
  if (!focusShows(target)) { return; }                /* a mouse click also focuses; only the keyboard opens */
  openPopup(shows, 'focus', null);
}

function onFocusOut(event) {
  var target = elementOf(event.target);
  if (!current || !target) { return; }
  if (!current.trigger.contains(target)) { return; }
  current.focus = false;
  if (current.hover || pressInBox) { return; }        /* the mouse is on it, or the reader pressed inside the card */
  closePopup();
}

function followLink(shows, event, cardWasOpen) {
  if (cardWasOpen) { closePopup(); }
  if (!shouldOpenSheet(shows, event, cardWasOpen)) { return; }
  event.preventDefault();
  openSheet(shows);
}

function onClick(event) {
  var target = elementOf(event.target);
  if (!target) { return; }
  if (target.closest('[data-trail-toggle]')) { hintUsed.trail = true; }

  if (hintEl && hintEl.contains(target)) {
    if (target.closest('.hint__close')) { dismissHint(); }
    return;
  }
  if (current && current.box.contains(target)) { return; }       /* a click inside the card: leave it be */

  var shows = findTrigger(target);
  var onOpenOne = !!current && !!shows && shows.el === current.trigger;
  if (current && !onOpenOne) { closePopup(); }        /* a click elsewhere closes */
  if (!shows) { return; }
  cancelPending();

  if (shows.kind === 'tip') {
    if (onOpenOne) { closePopup(); }
    return;
  }
  if (shows.isTerm) { toggleTerm(shows, event); return; }
  followLink(shows, event, onOpenOne);
}

function stopKey(event) {
  event.preventDefault();
  event.stopPropagation();
}

/* Escape closes our card or tooltip and nothing else: the key is stopped there, so a dialog
   underneath stays open and focus does not move. With nothing of ours open, Escape is left
   entirely alone (a hint is dismissed along the way, without stopping the key). */
function onKeyDown(event) {
  var isEscape = event.key === 'Escape' || event.key === 'Esc';
  if (!isEscape) {
    keyboardMode = true;
    escapeSwallowed = false;
    return;
  }
  /* Still the same press, held down: it must not go on to close what is underneath. */
  if (event.repeat && escapeSwallowed) { stopKey(event); return; }
  escapeSwallowed = false;
  cancelPending();
  if (current) {
    closePopup();
    escapeSwallowed = true;
    stopKey(event);
    return;
  }
  if (hintUp) { dismissHint(); }
}

function onKeyUp(event) {
  if (event.key === 'Escape' || event.key === 'Esc') { escapeSwallowed = false; }
}

/* Chrome and Firefox do not close a dialog when the Escape key press was stopped. Browsers that
   decide separately ask the dialog first with a "cancel" event, and this refuses it for that one press. */
function onDialogCancel(event) {
  if (escapeSwallowed) { event.preventDefault(); }
}

function onDialogClose(event) {
  if (current && current.footing.type === 'dialog' && current.footing.frame === event.target) { closePopup(true); }
  tryHintsSoon();
}

function onResize() {
  if (current && positionPopup(current)) { armWatch(current); }
  if (!hintUp) { return; }
  if (placeHint(hintUp)) { armWatch(hintUp); } else { dismissHint(); }
}

/* Leaving the page: put everything away, so a return with the Back button starts clean. */
function onPageHide() {
  cancelPending();
  closePopup(true);
}

/* ---------- start ---------- */

/* A glossary word says whether its card is open. They all start closed. */
function primeTerms() {
  ALP.$$('button.term[data-term]').forEach(function (button) {
    var shows = whatItShows(button);
    if (shows && shows.kind === 'card' && !button.hasAttribute('aria-expanded')) {
      button.setAttribute('aria-expanded', 'false');
    }
  });
}

function start() {
  doc.addEventListener('pointerover', onPointerOver);
  doc.addEventListener('pointerout', onPointerOut);
  doc.addEventListener('pointerdown', onPointerDown);
  doc.addEventListener('focusin', onFocusIn);
  doc.addEventListener('focusout', onFocusOut);
  doc.addEventListener('click', onClick);
  /* Keys are heard on the way down the page (capture), ahead of anything that would act on Escape. */
  doc.addEventListener('keydown', onKeyDown, true);
  doc.addEventListener('keyup', onKeyUp, true);
  doc.addEventListener('cancel', onDialogCancel, true);
  doc.addEventListener('close', onDialogClose, true);
  window.addEventListener('resize', onResize);
  window.addEventListener('pagehide', onPageHide);

  primeTerms();
  setUpHints();
}

if (ALP && ALP.data && typeof ALP.$ === 'function' && typeof ALP.$$ === 'function') { start(); }
