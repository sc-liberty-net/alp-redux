/* Core: shared helpers, theme switch, mobile menu, header state.

   Every file in assets/js is wrapped by build.py in its own function and try/catch, so a fault in
   one module cannot stop the others. Modules talk through window.ALP only. */

var doc = document;
var root = doc.documentElement;

function $(sel, scope) { return (scope || doc).querySelector(sel); }
function $$(sel, scope) { return Array.prototype.slice.call((scope || doc).querySelectorAll(sel)); }

var store = {
  get: function (key) { try { return localStorage.getItem(key); } catch (e) { return null; } },
  set: function (key, value) { try { localStorage.setItem(key, value); } catch (e) { /* private mode: carry on without saving */ } },
  remove: function (key) { try { localStorage.removeItem(key); } catch (e) { /* same */ } }
};

/* Motion is "off" when the visitor's system asks for less motion or they pressed Pause Motion.
   Modules ask ALP.motionOff() and listen for "alp:motion" on document to follow changes. */
function motionOff() { return root.classList.contains('motion-off'); }

/* Hover-capable, fine pointer: the only place hover previews and pointer effects make sense. */
var hoverQuery = window.matchMedia ? window.matchMedia('(hover: hover) and (pointer: fine)') : null;
function canHover() { return !!(hoverQuery && hoverQuery.matches); }

window.ALP = {
  data: window.ALP_DATA || { pages: {}, index: {}, route: [], icons: {} },
  $: $,
  $$: $$,
  store: store,
  motionOff: motionOff,
  canHover: canHover,
  pageId: root.getAttribute('data-page') || ''
};

/* If the motion module is missing or failed, nothing must stay hidden waiting for it. Modules run
   one after another in this same script, so by the next tick it has either started or it never will. */
setTimeout(function () {
  if (!window.ALP_READY) { root.classList.remove('anim'); }
}, 0);

/* ---------- page-to-page transitions ----------
   When the browser abandons a cross-page transition (Back, Forward, a page restored from the back
   cache), its promises reject and nobody is listening, so the console reports an error that is not
   one. Catching them here keeps the console for real faults. */
function quietTransition(event) {
  var t = event.viewTransition;
  var ignore = function () { /* the transition was skipped; the page itself is fine */ };
  if (!t) { return; }
  ['ready', 'finished', 'updateCallbackDone'].forEach(function (name) {
    if (t[name] && t[name].catch) { t[name].catch(ignore); }
  });
}
window.addEventListener('pagereveal', quietTransition);
window.addEventListener('pageswap', quietTransition);
/* Chromium rejects one it skips without handing it to either event; only this hears that one. */
window.addEventListener('unhandledrejection', function (event) {
  var r = event.reason;
  if (r && r.name === 'AbortError' && /transition/i.test(String(r.message))) { event.preventDefault(); }
});

/* ---------- theme ---------- */
var THEME_COLOR = { light: '#f3f5f9', dark: '#060e20' };

function applyTheme(theme, save) {
  root.setAttribute('data-theme', theme);
  if (save) { store.set('alp:theme', theme); }
  var next = theme === 'dark' ? 'Light' : 'Dark';
  $$('[data-theme-toggle]').forEach(function (btn) {
    btn.setAttribute('aria-label', 'Switch To ' + next + ' Theme');
    if (btn.hasAttribute('data-tip')) { btn.setAttribute('data-tip', 'Switch To ' + next + ' Theme'); }
  });
  $$('meta[name="theme-color"]').forEach(function (meta) { meta.setAttribute('content', THEME_COLOR[theme]); });
  doc.dispatchEvent(new CustomEvent('alp:theme', { detail: { theme: theme } }));
}

applyTheme(root.getAttribute('data-theme') === 'dark' ? 'dark' : 'light', false);

doc.addEventListener('click', function (event) {
  var btn = event.target.closest && event.target.closest('[data-theme-toggle]');
  if (!btn) { return; }
  applyTheme(root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark', true);
});

/* A page brought back by the Back button is shown exactly as it was left. If the theme was switched
   on another page in the meantime, follow that choice here too. */
window.addEventListener('pageshow', function (event) {
  var saved;
  if (!event.persisted) { return; }
  saved = store.get('alp:theme');
  if (saved === 'light' || saved === 'dark') { applyTheme(saved, false); }
});

/* Follow the system while the visitor has not chosen for themselves. */
if (window.matchMedia) {
  var darkQuery = window.matchMedia('(prefers-color-scheme: dark)');
  var onScheme = function (event) {
    if (!store.get('alp:theme')) { applyTheme(event.matches ? 'dark' : 'light', false); }
  };
  if (darkQuery.addEventListener) { darkQuery.addEventListener('change', onScheme); }
}

/* ---------- dialogs: the menu here; other modules reuse openDialog / closeDialog ---------- */
function openDialog(dialog) {
  if (!dialog || dialog.open) { return; }
  if (typeof dialog.showModal === 'function') { dialog.showModal(); } else { dialog.setAttribute('open', ''); }
  root.classList.add('has-dialog');
}
function closeDialog(dialog) {
  if (!dialog || !dialog.open) { return; }
  if (typeof dialog.close === 'function') { dialog.close(); } else { dialog.removeAttribute('open'); }
}
window.ALP.openDialog = openDialog;
window.ALP.closeDialog = closeDialog;

/* Any dialog closes when its dimmed backdrop is clicked, and the page scroll lock lifts when the
   last one closes. Panels fill only part of the dialog, so a click on the dialog itself is a
   click outside the panel. */
doc.addEventListener('click', function (event) {
  var t = event.target;
  if (t && t.nodeName === 'DIALOG' && t.open) { closeDialog(t); }
});
doc.addEventListener('close', function () {
  if (!$('dialog[open]')) { root.classList.remove('has-dialog'); }
}, true);

var menu = $('[data-menu]');
if (menu) {
  doc.addEventListener('click', function (event) {
    var t = event.target;
    if (!t.closest) { return; }
    if (t.closest('[data-menu-open]')) { openDialog(menu); return; }
    if (t.closest('[data-menu-close]')) { closeDialog(menu); return; }
    /* a link inside the menu: close first, so an in-page jump is not hidden behind it */
    if (menu.open && t.closest('a[href]') && menu.contains(t)) { closeDialog(menu); }
  });
  /* the drawer belongs to narrow screens; if the window grows past them, put it away */
  if (window.matchMedia) {
    var wide = window.matchMedia('(min-width: 62rem)');
    var onWide = function (event) { if (event.matches) { closeDialog(menu); } };
    if (wide.addEventListener) { wide.addEventListener('change', onWide); }
  }
}

/* ---------- header: a hairline once the page has moved, and "Page / Section" once it is deep ---------- */
var header = $('[data-header]');
if (header && 'IntersectionObserver' in window) {
  /* a 1px marker at the very top of the page tells us whether anything has scrolled */
  var topMark = doc.createElement('div');
  topMark.setAttribute('aria-hidden', 'true');
  topMark.style.cssText = 'position:absolute;top:0;left:0;width:1px;height:1px;pointer-events:none';
  doc.body.insertBefore(topMark, doc.body.firstChild);
  new IntersectionObserver(function (entries) {
    header.classList.toggle('is-scrolled', !entries[0].isIntersecting);
  }).observe(topMark);

  var lead = $('.hero, .page-head, .lost');
  if (lead) {
    new IntersectionObserver(function (entries) {
      var e = entries[0];
      header.classList.toggle('is-deep', !e.isIntersecting && e.boundingClientRect.top < 0);
      doc.dispatchEvent(new CustomEvent('alp:deep', { detail: { deep: header.classList.contains('is-deep') } }));
    }, { rootMargin: '-72px 0px 0px 0px' }).observe(lead);
  }
}
