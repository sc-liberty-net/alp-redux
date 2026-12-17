/* Motion: everything on the site that moves.

   Before anything is painted, the script in the page head decides whether motion is wanted. If it
   is, <html> carries the class "anim" and the stylesheet hides whatever is waiting to animate in.
   If the visitor's system asks for less motion, or they pressed Pause Motion on an earlier visit,
   <html> carries "motion-off" instead and nothing is hidden.

   This file supplies what 50-motion.css waits for: the classes that say "this has come into view",
   the numbers that say "the reader is this far through", the ribbons in the hero, and the Pause
   Motion button. It never listens for scroll events and never runs a timer. Observers tell it
   when something enters the window, and it redraws only while that thing can be seen.

   If anything here fails, the "anim" class is taken away. A fault can cost the visitor some
   animation, never a piece of the page. */

var ALP = window.ALP;
var doc = document;
var root = doc.documentElement;

/* ---------- settings ---------- */

var REVEALS = '[data-reveal], [data-stagger], [data-split]';
/* The block at the top of a page. Its entrances run from the stylesheet alone (50-motion.css),
   so a slow connection never leaves the first screen blank while this script is on its way. */
var LEAD = '.hero, .page-head';

/* Something has "come into view" once its top edge is clear of the bottom 8% of the window. The
   watched area also reaches far above the window, so whatever the reader has already passed
   counts too: a page opened half way down, a jump to a section, a very fast scroll. */
var REVEAL_AREA = '200000px 0px -8% 0px';
/* It also counts once all of it is inside the window. Something short at the very foot of a page
   can never climb that 8%, and it must not stay hidden. */
var WHOLLY_SEEN = 0.98;

var READ_FROM = 0.85;       /* a paragraph starts to light when its top is this far down the window */
var READ_TO = 0.45;         /* and is fully lit when its bottom has climbed to here */
var PATH_LINE = 0.55;       /* the reading line the plan's path is measured against */

var MARQUEE_SPEED = 30;     /* pixels a second (slowed from 60, then 40, on 2026-12-17, to glide calmly) */
var MARQUEE_SHORTEST = 20;  /* seconds for one pass, at least */
var MARQUEE_LONGEST = 150;  /* and at most */

/* The ribbons, listed from the top of the hero to the bottom:
   tone   the colour token it takes
   at     where its middle meets the right-hand edge (0 is the top of the hero, 1 the bottom)
   thick  its thickness, as a share of the hero's size
   alpha  how strongly it shows where it is strongest (it fades to nothing toward the headline)
   lag    how far its wave runs behind the first ribbon's, so the cloth rolls instead of moving as a board */
var RIBBONS = [
  { tone: '--brand', at: 0.02, thick: 0.105, alpha: 0.13, lag: 0 },
  { tone: '--accent', at: 0.2, thick: 0.07, alpha: 0.17, lag: 0.55 },
  { tone: '--line-2', at: 0.36, thick: 0.05, alpha: 0.2, lag: 1.1 },
  { tone: '--accent', at: 0.53, thick: 0.085, alpha: 0.15, lag: 1.65 },
  { tone: '--brand', at: 0.76, thick: 0.12, alpha: 0.11, lag: 2.2 }
];
var FLAG_SLOPE = 0.34;          /* how steeply the ribbons climb to the right (about 19 degrees) */
var FLAG_LEFT = 0.2;            /* ribbons begin this far across; left of that there is only the headline */
var FLAG_STEPS = 44;            /* straight pieces per edge: enough to read as one smooth curve */
var FLAG_START = 3.7;           /* the moment of wind the still picture shows */
var FLAG_MAX_SCALE = 2;         /* never draw at more than twice the page's size, whatever the screen offers */
var FLAG_MAX_PIXELS = 2600000;  /* nor with more pixels than this: soft shapes gain nothing from more */
var FLAG_FRAME_MS = 28;         /* about 30 pictures a second: the cloth moves slowly, and this halves the work */

/* ---------- small helpers ---------- */

function clamp(value, low, high) {
  if (value < low) { return low; }
  if (value > high) { return high; }
  return value;
}

function motionIsOff() { return ALP.motionOff(); }

/* The last resort: whatever went wrong, take away the class that hides things. */
function failSafe(err) {
  root.classList.remove('anim');
  if (window.console && console.error) { console.error('[alp] motion stopped after a fault', err); }
}

/* Work that runs later (when an observer reports, on a frame, on a click) gets the same protection
   as the start-up does. */
function guarded(work) {
  return function () {
    try { return work.apply(this, arguments); } catch (err) { failSafe(err); }
  };
}

/* ---------- arriving ---------- */

var revealWatchers = [];   /* the observers still waiting for things to come into view */

function arrive(el) {
  el.classList.add('is-in');
  revealWatchers.forEach(function (watcher) { watcher.unobserve(el); });
}

/* "Settled" means: this has arrived and must never play its entrance again. The stylesheet stops
   animating anything that carries the class, so bringing motion back cannot replay an entrance. */
function settle(el) {
  el.classList.add('is-in');
  el.classList.add('is-settled');
}

/* Whatever holds the keyboard focus must be visible at once, wherever it sits in the window. */
function revealAround(node) {
  var el = node && node.closest ? node.closest(REVEALS) : null;
  while (el) {
    arrive(el);
    el = el.parentElement ? el.parentElement.closest(REVEALS) : null;
  }
}

function watchReveals() {
  var waiting = ALP.$$(REVEALS);
  if (!waiting.length) { return; }
  revealWatchers.push(new IntersectionObserver(guarded(function (entries) {
    entries.forEach(function (entry) {
      if (entry.isIntersecting) { arrive(entry.target); }
    });
  }), { rootMargin: REVEAL_AREA, threshold: 0 }));
  revealWatchers.push(new IntersectionObserver(guarded(function (entries) {
    entries.forEach(function (entry) {
      if (entry.intersectionRatio >= WHOLLY_SEEN) { arrive(entry.target); }
    });
  }), { threshold: WHOLLY_SEEN }));
  waiting.forEach(function (el) {
    revealWatchers.forEach(function (watcher) { watcher.observe(el); });
  });
  doc.addEventListener('focusin', guarded(function (event) { revealAround(event.target); }));
}

function stopWatchingReveals() {
  revealWatchers.forEach(function (watcher) { watcher.disconnect(); });
  revealWatchers = [];
}

/* ---------- splitting text into words ---------- */

var GAP = /([ \t\n\r\f]+)/;     /* the white space a browser treats as a gap between words */
var HAS_WORD = /[^ \t\n\r\f]/;
var NOT_PROSE = /^(script|style|textarea|select|option)$/i;
var HTML_SPACE = 'http://www.w3.org/1999/xhtml';

/* Every run of text inside an element, in reading order. Text that belongs to a drawing (an SVG
   icon) or to a form control is left alone. */
function textRunsIn(el) {
  var runs = [];
  var walker = doc.createTreeWalker(el, NodeFilter.SHOW_TEXT, null);
  var node = walker.nextNode();
  var parent;
  while (node) {
    parent = node.parentNode;
    if (parent && parent.namespaceURI === HTML_SPACE && !NOT_PROSE.test(parent.nodeName) && HAS_WORD.test(node.nodeValue)) {
      runs.push(node);
    }
    node = walker.nextNode();
  }
  return runs;
}

/* Swap one run of text for the same text with each word in a wrapper made by wrapWord. The gaps
   between words stay as plain text, so the sentence reads exactly as before to a screen reader,
   to a search engine and to copy and paste. Links, bold text and glossary buttons are never
   rebuilt: only the text inside them is touched, so they keep every attribute and keep working. */
function wrapWords(run, wrapWord) {
  var parts = run.nodeValue.split(GAP);
  var fragment = doc.createDocumentFragment();
  parts.forEach(function (part, index) {
    if (part === '') { return; }
    if (index % 2 === 1) {
      fragment.appendChild(doc.createTextNode(part));   /* odd places hold the gaps */
    } else {
      fragment.appendChild(wrapWord(part));
    }
  });
  run.parentNode.replaceChild(fragment, run);
}

/* A headline: each word sits in a mask (.w) and rises inside it (.w__i). --i is the word's place
   in the whole headline, which the stylesheet turns into a small delay. */
function splitHeadline(heading) {
  var count = 0;
  if (heading.classList.contains('is-split')) { return; }
  textRunsIn(heading).forEach(function (run) {
    wrapWords(run, function (word) {
      var mask = doc.createElement('span');
      var inner = doc.createElement('span');
      mask.className = 'w';
      inner.className = 'w__i';
      inner.style.setProperty('--i', String(count));
      inner.textContent = word;
      mask.appendChild(inner);
      count += 1;
      return mask;
    });
  });
  heading.classList.add('is-split');
}

/* A paragraph that lights up as it is read. Returns its words in reading order. */
function splitParagraph(paragraph) {
  var words = [];
  if (paragraph.classList.contains('is-split')) { return ALP.$$('.rw', paragraph); }
  textRunsIn(paragraph).forEach(function (run) {
    wrapWords(run, function (word) {
      var span = doc.createElement('span');
      span.className = 'rw';
      span.textContent = word;
      words.push(span);
      return span;
    });
  });
  paragraph.classList.add('is-split');
  return words;
}

/* ---------- things that follow the scroll position ----------

   Three effects depend on exactly where the page is scrolled to: the paragraph that lights up, the
   plan's path, and the stack of cards. They share one loop. An observer starts the loop when any of
   them enters the window and lets it end when the last one leaves. Each turn of the loop first
   measures everything, then writes everything, and does nothing at all if the page has not moved. */

var pieces = [];      /* each has: el, onScreen, measure(view), apply() */
var loopFrame = 0;    /* the frame that is booked, or 0 while the loop rests */
var lastView = '';    /* scroll position and window size at the last turn */
var stale = false;    /* set when something other than scrolling moved things */

function readView() {
  var height = window.innerHeight;
  return {
    height: height,
    /* at the very end of a page nothing can scroll further, so whatever is on screen is finished */
    atEnd: window.scrollY + height >= root.scrollHeight - 2
  };
}

function update(list) {
  var view;
  if (!list.length) { return; }
  view = readView();
  list.forEach(function (piece) { piece.measure(view); });
  list.forEach(function (piece) { piece.apply(); });
}

function isOnScreen(piece) { return piece.onScreen; }

var loopTurn = guarded(function () {
  var view;
  loopFrame = 0;
  if (motionIsOff() || !pieces.some(isOnScreen)) { return; }   /* nothing to follow: rest until the observer calls again */
  view = window.scrollY + ' ' + window.innerWidth + ' ' + window.innerHeight;
  if (view !== lastView || stale) {
    lastView = view;
    stale = false;
    update(pieces.filter(isOnScreen));
  }
  loopFrame = requestAnimationFrame(loopTurn);
});

function runLoopIfNeeded() {
  if (loopFrame || motionIsOff() || !pieces.some(isOnScreen)) { return; }
  lastView = '';
  loopFrame = requestAnimationFrame(loopTurn);
}

function stopLoop() {
  if (loopFrame) { cancelAnimationFrame(loopFrame); }
  loopFrame = 0;
}

function watchPieces() {
  var watcher;
  if (!pieces.length) { return; }
  watcher = new IntersectionObserver(guarded(function (entries) {
    var changed = [];
    entries.forEach(function (entry) {
      pieces.forEach(function (piece) {
        if (piece.el !== entry.target) { return; }
        piece.onScreen = entry.isIntersecting;
        changed.push(piece);
      });
    });
    /* One reading as a piece enters or leaves, so a jump straight past it still leaves it right. */
    if (!motionIsOff()) { update(changed); }
    runLoopIfNeeded();
  }));
  pieces.forEach(function (piece) { watcher.observe(piece.el); });
}

/* How far down a box a level line has come: 0 at its top edge, 1 at its bottom edge. */
function shareAbove(line, box) {
  if (box.height <= 0) { return 0; }
  return clamp((line - box.top) / box.height, 0, 1);
}

/* The paragraph that lights up word by word. Words are only ever lit, never dimmed again. */
function readingPiece(paragraph) {
  var words = splitParagraph(paragraph);
  var piece = { el: paragraph, onScreen: false, words: words, lit: 0 };
  var wanted = 0;

  piece.measure = function (view) {
    var box = paragraph.getBoundingClientRect();
    var travelled = view.height * READ_FROM - box.top;
    var journey = view.height * (READ_FROM - READ_TO) + box.height;
    var share = journey > 0 ? clamp(travelled / journey, 0, 1) : 1;
    if (view.atEnd && box.top < view.height) { share = 1; }
    wanted = Math.round(share * words.length);
  };
  piece.apply = function () {
    while (piece.lit < wanted) {
      words[piece.lit].classList.add('is-lit');
      piece.lit += 1;
    }
  };
  return piece;
}

/* The plan's path: a line that fills as the reader moves down it, and stops that light up once the
   reading line has passed them. A stop that has lit stays lit.
   Two numbers are kept. --path-progress is how far the reading line is through the whole section.
   --path-fill is the same measure taken along the drawn line itself, which starts a little lower
   and ends a little higher than the section does; the stylesheet uses it so that the red reaches
   each numbered stop at the moment that stop lights. */
function pathPiece(path) {
  var steps = ALP.$$('[data-path-step]', path);
  var fill = ALP.$('.path__line-fill', path);
  var track = fill ? fill.parentNode : null;   /* the grey line the red one grows along */
  var piece = { el: path, onScreen: false };
  var passed = [];
  var wanted = { progress: 0, fill: 0 };
  var written = { progress: '', fill: '' };

  piece.measure = function (view) {
    var line = view.height * PATH_LINE;
    var box = path.getBoundingClientRect();
    var trackBox = track ? track.getBoundingClientRect() : box;
    var finished = view.atEnd && box.top < view.height;
    var i;
    wanted.progress = finished ? 1 : shareAbove(line, box);
    wanted.fill = finished ? 1 : shareAbove(line, trackBox);
    for (i = 0; i < steps.length; i += 1) {
      passed[i] = finished || steps[i].getBoundingClientRect().top <= line;
    }
  };
  piece.apply = function () {
    var progress = wanted.progress.toFixed(4);
    var fillShare = wanted.fill.toFixed(4);
    var i;
    if (progress !== written.progress) {
      path.style.setProperty('--path-progress', progress);
      written.progress = progress;
    }
    if (fillShare !== written.fill) {
      path.style.setProperty('--path-fill', fillShare);
      written.fill = fillShare;
    }
    for (i = 0; i < steps.length; i += 1) {
      if (passed[i]) { steps[i].classList.add('is-reached'); }
    }
  };
  return piece;
}

/* A ruler nobody sees: an empty box the browser keeps at a size the script wants to know about. */
function hiddenRuler(shape) {
  var ruler = doc.createElement('div');
  ruler.setAttribute('aria-hidden', 'true');
  ruler.style.cssText = shape + ';left:0;width:0;visibility:hidden;pointer-events:none';
  doc.body.appendChild(ruler);
  return ruler;
}

/* The stack of cards: each card pins under the header and the next slides up over it. That only
   works when every card fits in the room under the header; a taller card would have its end cut
   off, so then the cards simply follow one another down the page. */
function stackPiece(stack) {
  var cards = ALP.$$('.stack__card', stack);
  /* As tall as the header token: the stylesheet pins stacked cards that far below the window's top. */
  var headerRuler = hiddenRuler('position:absolute;top:0;height:var(--header-h,0px)');
  /* As tall as the window, so that the browser reports it when the window's height changes. */
  var windowRuler = hiddenRuler('position:fixed;top:0;bottom:0');
  var piece = { el: stack, onScreen: false, stackable: false };
  var covered = [];   /* how far each card is covered by the one after it, 0 to 1 */
  var written = [];
  var sizeWatcher;

  function checkFit() {
    var room = window.innerHeight - headerRuler.offsetHeight;
    var fits = cards.length > 0 && cards.every(function (card) { return card.offsetHeight <= room + 1; });
    if (fits === piece.stackable) { return; }
    piece.stackable = fits;
    stack.classList.toggle('is-stackable', fits);
    if (!fits) {
      cards.forEach(function (card) { card.style.removeProperty('--stack-p'); });
      written = [];
    }
    stale = true;
  }

  piece.measure = function () {
    var tops = [];
    var i;
    var height;
    if (!piece.stackable) { return; }
    /* A covered card shrinks from its top edge, so its top stays where the layout put it. */
    for (i = 0; i < cards.length; i += 1) { tops[i] = cards[i].getBoundingClientRect().top; }
    for (i = 0; i < cards.length - 1; i += 1) {
      height = cards[i].offsetHeight;
      covered[i] = height > 0 ? clamp((tops[i] + height - tops[i + 1]) / height, 0, 1) : 0;
    }
  };
  piece.apply = function () {
    var i;
    var text;
    if (!piece.stackable) { return; }
    for (i = 0; i < cards.length - 1; i += 1) {
      text = covered[i].toFixed(3);
      if (text !== written[i]) {
        cards[i].style.setProperty('--stack-p', text);
        written[i] = text;
      }
    }
  };

  /* Whether the cards fit changes with the window, with the width of the text column, with the
     header, and when the fonts arrive. The browser reports each of those as a card or a ruler
     changing size. The window ruler matters where a card is only as tall as its words: a shorter
     window does not change such a card, yet it may no longer fit. */
  sizeWatcher = new ResizeObserver(guarded(checkFit));
  cards.forEach(function (card) { sizeWatcher.observe(card); });
  sizeWatcher.observe(headerRuler);
  sizeWatcher.observe(windowRuler);

  /* A jump to a card (the rail, the "Where You Are" panel, any #link) while the cards are stuck
     would barely move the page: the browser measures the card where it is pinned, already under
     the header. So the card is measured where the layout puts it with stacking off for a moment,
     and the page is sent there. The browser still makes the jump itself (address, history,
     keyboard place); this only corrects where it lands. The page's own scroll-behavior decides
     whether the move glides or is instant, so paused or reduced motion jumps at once. */
  function cardFor(id) {
    var card = id ? doc.getElementById(id) : null;
    return card && cards.indexOf(card) !== -1 ? card : null;
  }
  function hashId(hash) {
    var id = (hash || '').slice(1);
    try { return decodeURIComponent(id); } catch (err) { return id; }
  }
  function landOn(card) {
    var top;
    var allowance;
    if (!card || !piece.stackable) { return; }
    stack.classList.remove('is-stackable');
    allowance = (parseFloat(getComputedStyle(root).scrollPaddingTop) || 0) + (parseFloat(getComputedStyle(card).scrollMarginTop) || 0);
    top = card.getBoundingClientRect().top + window.scrollY - allowance;
    stack.classList.add('is-stackable');
    window.scrollTo(0, Math.max(0, Math.round(top)));
  }
  /* On window, so it runs after every other click handler and can see one that cancelled the jump. */
  window.addEventListener('click', guarded(function (event) {
    var link = event.target && event.target.closest ? event.target.closest('a[href]') : null;
    var card;
    if (!link || event.defaultPrevented || !piece.stackable || !link.hash) { return; }
    if (link.href.split('#')[0] !== location.href.split('#')[0]) { return; }
    card = cardFor(hashId(link.hash));
    if (card) { requestAnimationFrame(guarded(function () { landOn(card); })); }   /* after the browser's own jump */
  }));
  window.addEventListener('hashchange', guarded(function () { landOn(cardFor(hashId(location.hash))); }));
  return piece;
}

/* ---------- the marquee ---------- */

/* The strip moves by sliding two identical copies sideways, so the second copy is there only for
   the eye. It is hidden from screen readers and cannot take keyboard focus, but its links still
   answer a click or tap, since half the time it is the copy that sits under the pointer. */
function makeCopy(original) {
  var copy = original.cloneNode(true);
  copy.setAttribute('aria-hidden', 'true');
  copy.removeAttribute('id');
  ALP.$$('[id]', copy).forEach(function (el) { el.removeAttribute('id'); });
  ALP.$$('a, button, input, select, textarea, summary, [tabindex]', copy).forEach(function (el) {
    el.setAttribute('tabindex', '-1');
  });
  return copy;
}

function setUpMarquee(strip) {
  var original = strip.firstElementChild;
  if (!original) { return; }
  strip.appendChild(makeCopy(original));
  /* One pass takes as long as the copy is wide. The browser reports that width once it has laid
     the strip out, and again whenever it changes: when the fonts arrive, when the window is
     resized, when motion is switched on or off. The strip only starts once its pace is known. */
  new ResizeObserver(guarded(function () {
    var seconds = clamp(original.offsetWidth / MARQUEE_SPEED, MARQUEE_SHORTEST, MARQUEE_LONGEST);
    strip.style.setProperty('--marquee-duration', seconds.toFixed(1) + 's');
    strip.classList.add('is-ready');
  })).observe(original);
}

/* ---------- the pointer: a light on cards, a lean on the hero mark ---------- */

var pointer = { x: 0, y: 0, over: null, frame: 0 };
var tilts = [];   /* each has: el (what leans), hero (the area the pointer is measured across) */

function lean(tilt, x, y) {
  var px = clamp(x, -1, 1).toFixed(3);
  var py = clamp(y, -1, 1).toFixed(3);
  if (px === tilt.px && py === tilt.py) { return; }
  tilt.px = px;
  tilt.py = py;
  tilt.el.style.setProperty('--px', px);
  tilt.el.style.setProperty('--py', py);
}

/* Back to upright. A mark that never leaned is left untouched, so a touch screen has nothing
   written on it at all. */
function rest(tilt) {
  if (tilt.px === '') { return; }
  lean(tilt, 0, 0);
}

var followPointer = guarded(function () {
  var over = pointer.over;
  var card;
  var cardBox;
  var heroBoxes;
  pointer.frame = 0;
  if (motionIsOff() || !over || !over.closest) { return; }

  /* measure */
  card = over.closest('[data-spotlight]');
  cardBox = card ? card.getBoundingClientRect() : null;
  heroBoxes = tilts.map(function (tilt) {
    return tilt.hero.contains(over) ? tilt.hero.getBoundingClientRect() : null;
  });

  /* write */
  if (card) {
    card.style.setProperty('--mx', (pointer.x - cardBox.left).toFixed(1) + 'px');
    card.style.setProperty('--my', (pointer.y - cardBox.top).toFixed(1) + 'px');
  }
  tilts.forEach(function (tilt, index) {
    var box = heroBoxes[index];
    if (!box || !box.width || !box.height) { rest(tilt); return; }
    lean(tilt,
      (pointer.x - (box.left + box.width / 2)) / (box.width / 2),
      (pointer.y - (box.top + box.height / 2)) / (box.height / 2));
  });
});

/* Many pointer events can arrive between two frames; only the latest matters, and it is acted on
   once, on the next frame. Touch screens and paused motion get nothing. */
function onPointerMove(event) {
  if (event.pointerType === 'touch' || motionIsOff() || !ALP.canHover()) { return; }
  pointer.x = event.clientX;
  pointer.y = event.clientY;
  pointer.over = event.target;
  if (!pointer.frame) { pointer.frame = requestAnimationFrame(followPointer); }
}

function restPointerEffects() {
  pointer.over = null;
  tilts.forEach(rest);
  ALP.$$('[data-spotlight]').forEach(function (card) {
    card.style.removeProperty('--mx');
    card.style.removeProperty('--my');
  });
}

function watchPointer() {
  ALP.$$('[data-parallax]').forEach(function (el) {
    var hero = el.closest('.hero');
    var tilt;
    if (!hero) { return; }
    tilt = { el: el, hero: hero, px: '', py: '' };
    tilts.push(tilt);
    /* leaving the hero, or the window, lets the mark swing back */
    hero.addEventListener('pointerleave', guarded(function () {
      pointer.over = null;
      rest(tilt);
    }));
  });
  if (!tilts.length && !ALP.$('[data-spotlight]')) { return; }
  doc.addEventListener('pointermove', onPointerMove, { passive: true });
}

/* ---------- the hero ribbons ---------- */

var flags = [];   /* each has: refresh() to start or stop as things stand, recolour() after a theme change */

/* The wind: two swells of different length travelling along the cloth toward its free end.
   "across" runs from 0 at the left edge of the hero to 1 at the right. Returns -1 to 1. */
function wind(across, seconds, lag) {
  var swell = Math.sin(across * 6.2 - seconds * 0.55 - lag);
  var ripple = Math.sin(across * 14.5 - seconds * 0.9 - lag * 1.6 + 1.3);
  return swell * 0.68 + ripple * 0.32;
}

/* A canvas that cannot give a drawing surface, for whatever reason, is simply left alone. */
function drawingSurface(canvas) {
  try {
    return canvas.getContext ? canvas.getContext('2d') : null;
  } catch (err) {
    return null;
  }
}

/* Ask the canvas to read a colour, in whatever form the stylesheet wrote it, and hand back its
   red, green and blue. */
function rgbOf(ctx, colour) {
  var read;
  var hex;
  var numbers;
  ctx.fillStyle = '#000000';
  ctx.fillStyle = colour;        /* a colour the canvas cannot read is ignored, leaving the black */
  read = String(ctx.fillStyle);
  hex = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(read);
  if (hex) { return [parseInt(hex[1], 16), parseInt(hex[2], 16), parseInt(hex[3], 16)]; }
  numbers = read.match(/[\d.]+/g) || [];
  return [Number(numbers[0]) || 0, Number(numbers[1]) || 0, Number(numbers[2]) || 0];
}

function flyFlag(canvas) {
  var hero = canvas.closest('.hero');
  var ctx = hero ? drawingSurface(canvas) : null;
  var width = 0;            /* the canvas as the page sees it, in CSS pixels */
  var height = 0;
  var scale = 1;            /* drawing pixels for each CSS pixel */
  var clock = FLAG_START;   /* seconds of wind so far; it only runs while the ribbons move */
  var lastStamp = -1;       /* when the last picture was drawn; -1 just after starting */
  var frame = 0;
  var onScreen = false;
  var shown = false;
  var paints = [];          /* one fade per ribbon: nothing at the left, its colour at the right */
  var xs = [];
  var tops = [];
  var bottoms = [];
  var step;

  if (!ctx) { return null; }   /* no drawing surface: the stylesheet's still stripes stay in place */

  function mixPaints() {
    var style = getComputedStyle(canvas);
    paints = RIBBONS.map(function (ribbon) {
      var colour = style.getPropertyValue(ribbon.tone).trim() || style.color;
      var rgb = rgbOf(ctx, colour);
      var start = 'rgba(' + rgb[0] + ',' + rgb[1] + ',' + rgb[2] + ',';
      var fade = ctx.createLinearGradient(0, 0, Math.max(width, 1), 0);
      fade.addColorStop(0.24, start + '0)');
      fade.addColorStop(0.5, start + (ribbon.alpha * 0.45).toFixed(3) + ')');
      fade.addColorStop(0.78, start + ribbon.alpha.toFixed(3) + ')');
      fade.addColorStop(1, start + ribbon.alpha.toFixed(3) + ')');
      return fade;
    });
  }

  /* One ribbon is the shape between two wavy edges. Both edges are worked out first, then drawn. */
  function trace(ribbon, unit) {
    var n;
    var across;
    var middle;
    var half;
    for (n = 0; n <= FLAG_STEPS; n += 1) {
      across = FLAG_LEFT + (1.02 - FLAG_LEFT) * n / FLAG_STEPS;
      middle = ribbon.at * height
        + (1 - across) * width * FLAG_SLOPE
        + wind(across, clock, ribbon.lag) * unit * 0.075 * (0.3 + 0.7 * across);
      /* the cloth turns a little as it waves, so a ribbon shows now more, now less of its face */
      half = ribbon.thick * unit * 0.5
        * (0.55 + 0.45 * across)
        * (0.8 + 0.2 * Math.sin(across * 9 - clock * 0.7 - ribbon.lag * 2.1));
      xs[n] = across * width;
      tops[n] = middle - half;
      bottoms[n] = middle + half;
    }
    ctx.beginPath();
    ctx.moveTo(xs[0], tops[0]);
    for (n = 1; n <= FLAG_STEPS; n += 1) { ctx.lineTo(xs[n], tops[n]); }
    for (n = FLAG_STEPS; n >= 0; n -= 1) { ctx.lineTo(xs[n], bottoms[n]); }
    ctx.closePath();
  }

  function draw() {
    /* a narrow hero (a phone) gets finer ribbons than a wide one of the same height */
    var unit = Math.min(height, width * 0.62);
    ctx.setTransform(scale, 0, 0, scale, 0, 0);
    ctx.clearRect(0, 0, width, height);
    RIBBONS.forEach(function (ribbon, index) {
      trace(ribbon, unit);
      ctx.fillStyle = paints[index];
      ctx.fill();
    });
    if (!shown) {
      shown = true;
      hero.classList.add('has-flag');   /* the canvas fades in and the still stripes step aside */
    }
  }

  function shouldFly() {
    return onScreen && width > 0 && !motionIsOff() && doc.visibilityState === 'visible';
  }

  step = guarded(function (stamp) {
    frame = 0;
    if (!shouldFly()) { return; }
    if (lastStamp < 0) {
      lastStamp = stamp;   /* the first turn only notes the time */
    } else if (stamp - lastStamp >= FLAG_FRAME_MS) {
      clock += Math.min(stamp - lastStamp, 60) / 1000;   /* after a long gap the cloth carries on, it does not leap */
      lastStamp = stamp;
      draw();
    }
    frame = requestAnimationFrame(step);
  });

  /* Start or stop, as things stand now. Stopping leaves the last picture on the canvas. */
  function refresh() {
    if (shouldFly()) {
      if (!frame) {
        lastStamp = -1;
        frame = requestAnimationFrame(step);
      }
    } else if (frame) {
      cancelAnimationFrame(frame);
      frame = 0;
    }
  }

  function resize(cssWidth, cssHeight) {
    var ratio = Math.min(window.devicePixelRatio || 1, FLAG_MAX_SCALE);
    if (cssWidth < 1 || cssHeight < 1) {
      width = 0;
      refresh();
      return;
    }
    if (cssWidth * cssHeight * ratio * ratio > FLAG_MAX_PIXELS) {
      ratio = Math.sqrt(FLAG_MAX_PIXELS / (cssWidth * cssHeight));
    }
    width = cssWidth;
    height = cssHeight;
    scale = ratio;
    canvas.width = Math.round(cssWidth * ratio);
    canvas.height = Math.round(cssHeight * ratio);
    mixPaints();
    draw();      /* resizing wipes a canvas, so it is repainted at once: moving or still */
    refresh();
  }

  new ResizeObserver(guarded(function (entries) {
    var box = entries[entries.length - 1].contentRect;
    resize(box.width, box.height);
  })).observe(canvas);

  /* Moving the window to a screen with a different pixel density changes no size the observer
     above can see, yet the canvas needs more or fewer drawing pixels to stay sharp. A query for
     the current density stops matching when that happens; it is then asked again for the new one. */
  function watchDensity() {
    var query = window.matchMedia ? window.matchMedia('(resolution: ' + (window.devicePixelRatio || 1) + 'dppx)') : null;
    if (!query || !query.addEventListener) { return; }
    query.addEventListener('change', guarded(function () {
      if (width) { resize(width, height); }
      watchDensity();
    }), { once: true });
  }
  watchDensity();

  new IntersectionObserver(guarded(function (entries) {
    onScreen = entries[entries.length - 1].isIntersecting;
    refresh();
  })).observe(hero);

  return {
    refresh: refresh,
    recolour: function () {
      if (!width) { return; }
      mixPaints();
      draw();
    }
  };
}

function setUpFlags() {
  ALP.$$('canvas[data-flag]').forEach(function (canvas) {
    var flag = flyFlag(canvas);
    if (flag) { flags.push(flag); }
  });
  if (!flags.length) { return; }
  doc.addEventListener('visibilitychange', guarded(function () {
    flags.forEach(function (flag) { flag.refresh(); });
  }));
  doc.addEventListener('alp:theme', guarded(function () {
    flags.forEach(function (flag) { flag.recolour(); });
  }));
}

/* ---------- the Pause Motion button ---------- */

/* The label always names what a press will do next. Because the name changes, the button carries
   no pressed state as well: "Play Motion, pressed" would tell a screen reader the opposite of
   what is happening. */
function labelMotionButtons() {
  var off = motionIsOff();
  var text = off ? 'Play Motion' : 'Pause Motion';
  ALP.$$('[data-motion-toggle]').forEach(function (button) {
    button.removeAttribute('aria-pressed');
    button.setAttribute('aria-label', text);
    if (button.hasAttribute('data-tip')) { button.setAttribute('data-tip', text); }
    ALP.$$('[data-motion-label]', button).forEach(function (label) { label.textContent = text; });
  });
}

/* Mark the whole page as arrived: every reveal in place, every word lit. */
function settleEverything() {
  stopWatchingReveals();
  ALP.$$(REVEALS).forEach(settle);
  ALP.$$('.rw').forEach(function (word) { word.classList.add('is-lit'); });
  pieces.forEach(function (piece) {
    if (piece.words) { piece.lit = piece.words.length; }
  });
}

function pauseMotion() {
  root.classList.add('motion-off');
  root.classList.remove('anim');
  settleEverything();
  stopLoop();
  flags.forEach(function (flag) { flag.refresh(); });
  restPointerEffects();
}

function playMotion() {
  /* "anim" is the class that hides whatever has not arrived. Everything is marked as arrived
     before it comes back, so switching motion on can never make something on the page vanish.
     Only the effects that run all the time start again. */
  settleEverything();
  root.classList.remove('motion-off');
  root.classList.add('anim');
  stale = true;
  update(pieces);
  runLoopIfNeeded();
  flags.forEach(function (flag) { flag.refresh(); });
}

function setMotion(off, remember) {
  if (remember) { ALP.store.set('alp:motion', off ? 'off' : 'on'); }
  if (off) { pauseMotion(); } else { playMotion(); }
  labelMotionButtons();
  doc.dispatchEvent(new CustomEvent('alp:motion', { detail: { off: off } }));
}

function watchMotionButtons() {
  doc.addEventListener('click', guarded(function (event) {
    var button = event.target && event.target.closest ? event.target.closest('[data-motion-toggle]') : null;
    if (!button) { return; }
    setMotion(!motionIsOff(), true);
  }));
  /* A page brought back by the Back button is shown as it was left. If the visitor changed their
     mind about motion on another page in the meantime, follow that choice here too. */
  window.addEventListener('pageshow', guarded(function (event) {
    var saved;
    if (!event.persisted) { return; }
    saved = ALP.store.get('alp:motion');
    if (saved === 'off' && !motionIsOff()) { setMotion(true, false); }
    if (saved === 'on' && motionIsOff()) { setMotion(false, false); }
  }));
}

/* The system's "reduce motion" setting can change while the page is open. Follow it the way the
   page head does when a page loads: a choice the visitor made with the button comes first. */
function watchSystemSetting() {
  var query = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : null;
  if (!query || !query.addEventListener) { return; }
  query.addEventListener('change', guarded(function (event) {
    var saved = ALP.store.get('alp:motion');
    if (saved === 'on' || saved === 'off') { return; }
    if (!!event.matches !== motionIsOff()) { setMotion(!!event.matches, false); }
  }));
}

/* ---------- start ---------- */

/* The hero's light layers run on the stylesheet alone. They are held still (.is-idle on the hero)
   while the hero is off screen or the tab is hidden, so they cost nothing while you read on. */
function watchHeroLight() {
  var hero = ALP.$('.hero');
  if (!hero || !ALP.$('.hero__fx', hero)) { return; }
  var inView = true;
  function refresh() { hero.classList.toggle('is-idle', !inView || doc.hidden); }
  new IntersectionObserver(guarded(function (entries) {
    inView = entries[entries.length - 1].isIntersecting;
    refresh();
  })).observe(hero);
  doc.addEventListener('visibilitychange', guarded(refresh));
}

function startMotion() {
  ALP.$$('[data-marquee]').forEach(setUpMarquee);
  /* The headline at the top of a page makes its entrance from the stylesheet alone, so it shows
     even while this script is still on its way. Splitting it now would only replay that entrance. */
  ALP.$$('[data-split]').forEach(function (heading) {
    if (!heading.closest(LEAD)) { splitHeadline(heading); }
  });
  ALP.$$('[data-read]').forEach(function (paragraph) { pieces.push(readingPiece(paragraph)); });
  ALP.$$('[data-path]').forEach(function (path) { pieces.push(pathPiece(path)); });
  ALP.$$('[data-stack]').forEach(function (stack) { pieces.push(stackPiece(stack)); });

  labelMotionButtons();
  if (motionIsOff()) {
    settleEverything();
  } else if (!root.classList.contains('anim')) {
    /* Motion is wanted, but this script arrived so late that the page head gave up waiting and took
       "anim" away, so the visitor is already looking at the whole page. Bring "anim" back the way
       Play Motion does, with everything marked as arrived first: the ribbons, the marquee and the
       button then agree with each other, and nothing on the page is hidden again. */
    settleEverything();
    root.classList.add('anim');
  } else {
    watchReveals();
  }
  watchPieces();
  watchPointer();
  setUpFlags();
  watchHeroLight();
  watchMotionButtons();
  watchSystemSetting();
}

if ('IntersectionObserver' in window && 'ResizeObserver' in window) {
  try {
    startMotion();
    window.ALP_READY = true;
  } catch (err) {
    failSafe(err);
  }
} else {
  /* A browser too old for the observers this file leans on gets the plain page, nothing hidden. */
  root.classList.remove('anim');
}
