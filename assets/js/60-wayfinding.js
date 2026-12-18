/* Wayfinding: where you are on the page, and where you have been on the site.

   Four parts, in this order:
   1. Reading progress: how far down the page you are (the bar under the header, the ring in the
      phone pill).
   2. Sections: which part of the page is in front of you (the side rail, the "On This Page"
      lists, the breadcrumb, the phone pill).
   3. When the side rail and the phone pill show.
   4. The route: which of the site's pages you have visited (the ring in the header, the route
      near the foot of each page, the "Where You Are" panel).

   Nothing here listens to scrolling or checks on a timer. The page carries invisible markers and
   the browser reports when one of them crosses a line across the window, which costs nothing
   while the page is still. */

var ALP = window.ALP;
var doc = document;
var root = doc.documentElement;
var $ = ALP.$;
var $$ = ALP.$$;

var canWatch = 'IntersectionObserver' in window;

/* The browser can report when an element enters or leaves a box (an IntersectionObserver).
   Here the box starts a million pixels above the window, further up than any page reaches, and
   ends at a line across the window: `percentDown` 0 is the window's top edge, 30 is three tenths
   of the way down. So an element is "inside" once its top has come up to the line, and it stays
   inside however far it travels on above. A jump straight past the line (the End key, a link to
   another part of the page) is reported the same as a slow crossing, which a bare line would miss. */
function watchLine(percentDown, onChange) {
  return new IntersectionObserver(onChange, {
    rootMargin: '1000000px 0px -' + (100 - percentDown) + '% 0px'
  });
}

/* ---------- 1. reading progress ---------- */

var MARK_COUNT = 100;   /* one mark for each percent of the page */
var marks = [];
var markPassed = [];    /* for each mark: has it gone up past the top of the window? */
var progress = -1;      /* the last value written, so the same value is never written twice */

/* The ruler is invisible and takes no part in the page's layout (its styles are in
   60-wayfinding.css). It is as tall as the distance the page can scroll, with the marks spread
   evenly down it, so the last mark reaches the top of the window just as the page reaches its end. */
function buildRuler() {
  var ruler = doc.createElement('div');
  ruler.className = 'progress-ruler';
  ruler.setAttribute('aria-hidden', 'true');
  for (var i = 1; i <= MARK_COUNT; i += 1) {
    var mark = doc.createElement('div');
    mark.className = 'progress-ruler__mark';
    mark.style.setProperty('--at', (i * 100 / MARK_COUNT) + '%');
    ruler.appendChild(mark);
    marks.push(mark);
  }
  doc.body.appendChild(ruler);
  return ruler;
}

/* The stylesheet works out the ruler's height from the page's height, which the browser reports
   here whenever it changes: a window made narrower, a font arriving, a part of the page opening.
   The window's own height is the stylesheet's business, so a taller or shorter window needs
   nothing from this script. */
function followPageHeight(ruler) {
  new ResizeObserver(function (entries) {
    var body = entries[entries.length - 1];
    var box = body.borderBoxSize && body.borderBoxSize[0];
    var height = box ? box.blockSize : body.contentRect.height;
    ruler.style.setProperty('--page-height', height + 'px');
  }).observe(doc.body);
}

/* Counting the marks above the top of the window gives the share of the page already read.
   None of them: the very top. All of them: the very end. */
function onMarksCrossed(entries) {
  entries.forEach(function (entry) {
    markPassed[marks.indexOf(entry.target)] = entry.isIntersecting;
  });
  showProgress(markPassed.filter(Boolean).length / marks.length);
}

function showProgress(value) {
  if (value === progress) { return; }
  progress = value;
  root.style.setProperty('--progress', String(value));
  /* the section tracker has a rule of its own for the very end of the page */
  setAtBottom(value === 1);
}

function startProgress() {
  if (!canWatch || !('ResizeObserver' in window) || !doc.body) { return; }
  followPageHeight(buildRuler());
  var watcher = watchLine(0, onMarksCrossed);
  marks.forEach(function (mark) { watcher.observe(mark); });
}

/* ---------- 2. sections ---------- */

var READING_LINE = 30;   /* percent of the way down the window */
var sections = [];
var sectionPassed = [];  /* for each section: has its top come up to the reading line? */
var railLinks = [];
var sectionNames = [];   /* the places that show the current section's name */
var atBottom = false;
var currentSection;      /* not set until the first look, so the first look always writes */

function titleOf(section) {
  var title = section.getAttribute('data-title');
  if (title) { return title; }
  var heading = $('h1, h2, h3, h4, h5, h6', section);
  return heading ? heading.textContent.replace(/\s+/g, ' ').trim() : '';
}

/* The id a link on this page jumps to: "summary" for href="#summary". */
function jumpTargetOf(link) {
  var hash = (link.hash || '').slice(1);
  try { return decodeURIComponent(hash); } catch (e) { return hash; }
}

/* The current section is the last one whose top has come up to the reading line. Two edges:
   above the first section there is none, and at the very end of the page it is the last
   section, because a short last section may never climb as far as the line. */
function findCurrentSection() {
  if (!sections.length) { return null; }
  if (atBottom) { return sections[sections.length - 1]; }
  var found = null;
  sections.forEach(function (section, i) {
    if (sectionPassed[i]) { found = section; }
  });
  return found;
}

function showCurrentSection() {
  var section = findCurrentSection();
  if (section === currentSection) { return; }
  currentSection = section;
  var id = section ? section.id : '';
  var title = section ? titleOf(section) : '';
  railLinks.forEach(function (link) {
    var isHere = id !== '' && jumpTargetOf(link) === id;
    link.classList.toggle('is-active', isHere);
    if (isHere) { link.setAttribute('aria-current', 'location'); } else { link.removeAttribute('aria-current'); }
  });
  /* an empty name must leave the element truly empty: the stylesheets hide the "/" before it
     only while nothing at all is inside */
  sectionNames.forEach(function (el) { el.textContent = title; });
}

function onSectionsCrossed(entries) {
  entries.forEach(function (entry) {
    sectionPassed[sections.indexOf(entry.target)] = entry.isIntersecting;
  });
  showCurrentSection();
}

function setAtBottom(value) {
  if (value === atBottom) { return; }
  atBottom = value;
  showCurrentSection();
}

function startSections() {
  sections = $$('[data-section][id]');
  railLinks = $$('[data-rail] a[data-rail-link]');
  sectionNames = $$('[data-crumb-current], [data-pill-section]');
  if (!canWatch || !sections.length) { return; }
  var watcher = watchLine(READING_LINE, onSectionsCrossed);
  sections.forEach(function (section) { watcher.observe(section); });
}

/* ---------- 3. when the side rail and the phone pill show ---------- */

var rails = [];
var pills = [];
var isDeep = false;        /* the page head has scrolled away (core works this out) */
var footerInView = false;
var formsInView = 0;       /* how many sign-up forms are on screen */
var fieldInUse = false;    /* a form field has the focus (a phone keyboard may be up) */

/* Both are for the middle of the page. At the top the page head already says where you are,
   and at the foot they would sit on top of the footer. The pill also steps aside while a
   sign-up form is on screen or being filled in, where it would cover the fields (2026-12-17). */
function showRailAndPill() {
  var show = isDeep && !footerInView;
  rails.forEach(function (rail) { rail.classList.toggle('is-on', show); });
  var showPill = show && !formsInView && !fieldInUse;
  pills.forEach(function (pill) { pill.hidden = !showPill; });
}

function startRailAndPill() {
  rails = $$('.rail');
  pills = $$('[data-pill]');
  /* a page reloaded half way down is deep before this script starts listening */
  var header = $('[data-header]');
  isDeep = !!header && header.classList.contains('is-deep');
  doc.addEventListener('alp:deep', function (event) {
    isDeep = !!(event.detail && event.detail.deep);
    showRailAndPill();
  });
  var footer = $('.site-footer');
  if (canWatch && footer) {
    new IntersectionObserver(function (entries) {
      footerInView = entries[entries.length - 1].isIntersecting;
      showRailAndPill();
    }).observe(footer);
  }
  var forms = $$('.join__form');
  if (canWatch && forms.length) {
    var formSeen = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting !== !!entry.target._alpSeen) {
          entry.target._alpSeen = entry.isIntersecting;
          formsInView += entry.isIntersecting ? 1 : -1;
        }
      });
      showRailAndPill();
    });
    forms.forEach(function (form) { formSeen.observe(form); });
  }
  doc.addEventListener('focusin', function (event) {
    var t = event.target;
    fieldInUse = !!(t && t.matches && t.matches('input, textarea, select'));
    showRailAndPill();
  });
  doc.addEventListener('focusout', function () {
    fieldInUse = false;
    showRailAndPill();
  });
  showRailAndPill();
}

/* ---------- 4. the route ---------- */

var ROUTE_KEY = 'alp:route';
var route = ALP.data && Array.isArray(ALP.data.route) ? ALP.data.route : [];
var pageId = ALP.pageId;
var isStop = route.indexOf(pageId) !== -1;   /* the Not Found page is not a stop on the route */

/* The saved list, cleaned up: only pages that are on the route, each one once. Anything that
   cannot be read (an old format, a hand-edited value) counts as an empty list. */
function readSaved() {
  var saved = null;
  try { saved = JSON.parse(ALP.store.get(ROUTE_KEY)); } catch (e) { saved = null; }
  if (!Array.isArray(saved)) { return []; }
  var clean = [];
  saved.forEach(function (id) {
    if (typeof id === 'string' && route.indexOf(id) !== -1 && clean.indexOf(id) === -1) { clean.push(id); }
  });
  return clean;
}

/* The pages to show as visited: the saved ones, and the page in front of you. */
function visitedPages() {
  var visited = readSaved();
  if (isStop && visited.indexOf(pageId) === -1) { visited.push(pageId); }
  return visited;
}

function save(visited) {
  if (!visited.length) { ALP.store.remove(ROUTE_KEY); return; }
  var text = JSON.stringify(visited);
  /* an unchanged list is left alone, so other open tabs are not told about a change that is none */
  if (ALP.store.get(ROUTE_KEY) !== text) { ALP.store.set(ROUTE_KEY, text); }
}

function recordVisit() {
  if (isStop) { save(visitedPages()); }
}

function showRoute() {
  var visited = visitedPages();
  var share = route.length ? Math.round(visited.length * 10000 / route.length) / 100 : 0;
  /* the count sits inside the header ring's hidden label too, so its spoken name stays right */
  $$('[data-route-visited]').forEach(function (el) { el.textContent = String(visited.length); });
  root.style.setProperty('--route-pct', String(share));
  $$('[data-route-stop]').forEach(function (stop) {
    var id = stop.getAttribute('data-route-stop');
    var seen = visited.indexOf(id) !== -1;
    stop.classList.toggle('is-visited', seen);
    $$('[data-route-state]', stop).forEach(function (state) {
      state.textContent = id === pageId ? 'You Are Here' : (seen ? 'Visited' : 'Not Yet');
    });
  });
}

function startRoute() {
  recordVisit();
  showRoute();
  /* another tab visited a page, or cleared the list */
  window.addEventListener('storage', function (event) {
    if (event.key === null || event.key === ROUTE_KEY) { showRoute(); }
  });
  /* the Back button can bring this page back exactly as it was left, with an out-of-date count */
  window.addEventListener('pageshow', function (event) {
    if (event.persisted) { recordVisit(); showRoute(); }
  });
}

/* ---------- the "Where You Are" panel ---------- */

var trail = null;
var trailToggles = [];
var trailOpener = null;   /* the button that opened the panel, so focus can go back to it */
var trailStatus = null;   /* where screen readers are told what Clear Visited Pages did */

/* The buttons that open the panel say whether it is open, for screen readers. */
function showTrailState() {
  var open = trail.open ? 'true' : 'false';
  trailToggles.forEach(function (button) { button.setAttribute('aria-expanded', open); });
}

/* A browser hands focus back to the button that opened a panel, but only if that button had the
   focus to begin with, and in some browsers a click or a tap does not give a button the focus.
   Without this, a keyboard or screen reader would be left at the top of the page. */
function returnFocusToOpener() {
  var opener = trailOpener;
  trailOpener = null;
  if (!opener || doc.activeElement === opener || typeof opener.focus !== 'function') { return; }
  opener.focus({ preventScroll: true });
}

/* The browser says "close" however the panel went away: its Close button, Escape, a click
   outside it, or a link inside it. */
function onTrailClosed() {
  showTrailState();
  /* an old announcement must not be waiting in the panel the next time it opens */
  if (trailStatus) { trailStatus.textContent = ''; }
  returnFocusToOpener();
}

/* Screen readers read out new text in a "status" element without moving the reader's place.
   The page's own is used when it has one; otherwise an unseen one is added to the panel. */
function findTrailStatus() {
  var status = $('[data-route-status], [role="status"], [aria-live="polite"]', trail);
  if (status) { return status; }
  status = doc.createElement('p');
  status.className = 'visually-hidden';
  status.setAttribute('role', 'status');
  status.setAttribute('data-route-status', '');
  ($('.trail__panel', trail) || trail).appendChild(status);
  return status;
}

/* Forgets every visited page except the one in front of you. The panel stays open and the
   button keeps the focus, so the result can be seen and heard. */
function clearVisited() {
  var kept = isStop ? [pageId] : [];
  save(kept);
  showRoute();
  if (!trailStatus) { return; }
  var said = 'Visited pages cleared. ' + kept.length + ' of ' + route.length + ' pages visited.';
  /* the very same words twice running are not read out again, so a second press in a row adds
     a space nobody sees */
  trailStatus.textContent = trailStatus.textContent === said ? said + ' ' : said;
}

/* A link to another part of this same page, such as href="#summary". */
function jumpsWithinPage(link) {
  return !!link.hash && link.href.split('#')[0] === location.href.split('#')[0];
}

function onTrailClick(event) {
  var target = event.target;
  if (!target || !target.closest) { return; }
  if (target.closest('[data-route-reset]')) {
    clearVisited();
    return;
  }
  if (!trail) { return; }
  var toggle = target.closest('[data-trail-toggle]');
  if (toggle) {
    if (trail.open) {
      ALP.closeDialog(trail);
    } else {
      trailOpener = toggle;
      ALP.openDialog(trail);
    }
    showTrailState();
    return;
  }
  if (target.closest('[data-trail-close]')) {
    ALP.closeDialog(trail);
    showTrailState();
    return;
  }
  /* close first, or the jump would happen out of sight behind the panel */
  var link = target.closest('a[href]');
  if (link && trail.contains(link) && jumpsWithinPage(link)) {
    /* The reader is going to that section, and as the browser makes the jump it puts the
       keyboard's place there too. Handing the focus back to the button that opened the panel
       would take it away again: the next Tab would carry on from the header, not the section. */
    trailOpener = null;
    ALP.closeDialog(trail);
    showTrailState();
  }
}

function startTrail() {
  doc.addEventListener('click', onTrailClick);
  trail = $('dialog[data-trail]');
  if (!trail) { return; }
  trailToggles = $$('[data-trail-toggle]');
  trailStatus = findTrailStatus();
  trail.addEventListener('close', onTrailClosed);
  /* Firefox's Back button can bring the page back with the panel still open, as it was when a
     route link inside it was followed. The reader came back to the page, not to the panel. */
  window.addEventListener('pageshow', function (event) {
    if (event.persisted && trail.open) {
      ALP.closeDialog(trail);
      showTrailState();
    }
  });
  showTrailState();
}

/* The route and its panel come first: they need nothing from the parts that follow. */
startRoute();
startTrail();
startSections();
startRailAndPill();
startProgress();
