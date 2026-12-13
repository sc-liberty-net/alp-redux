# How The Scripts Are Organised

`build.py` joins every file in this folder, in name order, into `docs/assets/site.js`. Each file is
wrapped in its own function and `try/catch`, so a fault in one cannot stop the others. Files numbered
below 50 always ship. Files numbered 50 and up are feature modules, and
`python -I build.py --modules motion --out <folder>` builds a copy of the site with only the named
ones, for testing one alone.

| File | Job | Tests |
| --- | --- | --- |
| `00-core.js` | Shared helpers, theme switch, mobile menu, header state | `tests/test_core.py` |
| `50-motion.js` | Scroll reveals, headline and paragraph effects, ticker, hero ribbons, pause button | `tests/test_motion.py` |
| `60-wayfinding.js` | Reading bar, section tracker, route tracker, "Where You Are" panel | `tests/test_wayfinding.py` |
| `70-popups.js` | Link previews, glossary cards, tooltips, one-time hints | `tests/test_popups.py` |
| `80-form.js` | The three-step sign-up form (a demo: it sends nothing) | `tests/test_form.py` |

Each module has a stylesheet of the same number in `assets/css/`.

## Rules For Every Module

- Plain JavaScript that runs as written in current Firefox, Chrome and Safari. No imports, no
  libraries, no build step. No top-level `return` (each file must pass `node --check` on its own).
- No `scroll` event listeners and no timers that poll. Use `IntersectionObserver`, `ResizeObserver`,
  and `requestAnimationFrame` only while the thing being animated is on screen.
- Animate `transform` and `opacity` only. Read layout, then write; never interleave the two in a loop.
- Motion is off when `<html>` has the class `motion-off` (the visitor's system asks for less motion,
  or they pressed Pause Motion). Ask `ALP.motionOff()`, and listen for `alp:motion` on `document`.
  With motion off, every effect goes straight to its end state and nothing is ever left hidden.
- Everything works from the keyboard, and everything a script shows can be dismissed with Escape.
- Text a script writes follows the site's label rule: labels and buttons in Title Case ("Pause Motion",
  "Got It"), sentences as sentences. No long dashes anywhere.
- Storage goes through `ALP.store` (it survives private mode) with keys that start `alp:`.
- A module never edits another module's files, `00-core.js`, the page markup or `build.py`.

## What Core Provides (`window.ALP`)

| Name | What it is |
| --- | --- |
| `ALP.data` | The build's data: `base`, `path`, `route` (page ids in route order), `pages` (`{id: {t: title, r: short route name, u: path from the site root}}`), `index` (every preview card, see Popups), `icons` (`{name: "<svg ...>"}`, trusted markup from the build) |
| `ALP.$(sel, scope)`, `ALP.$$(sel, scope)` | `querySelector`, and `querySelectorAll` as a real array |
| `ALP.store.get(key)`, `.set(key, value)`, `.remove(key)` | `localStorage` that never throws |
| `ALP.motionOff()` | `true` while motion is off |
| `ALP.canHover()` | `true` on a device with a mouse or trackpad |
| `ALP.pageId` | This page's id: `home`, `principles`, `theplan`, `whitepaper`, `massie`, `notfound` |
| `ALP.openDialog(dialog)`, `ALP.closeDialog(dialog)` | Open and close a `<dialog>` as a modal. Core closes any dialog when its backdrop is clicked |

Events on `document`: `alp:theme` (`detail.theme` is `light` or `dark`), `alp:motion` (`detail.off`),
`alp:deep` (`detail.deep`: the page head has scrolled away).

The inline script in the page head runs before first paint. It adds `js`, sets `data-theme`, and adds
either `motion-off` or `anim`. `anim` is what hides things that will animate in.

## 50 Motion

Sets `window.ALP_READY = true` when it has finished starting. If starting throws, it removes `anim`
from `<html>` so nothing stays hidden (core does the same when this module is missing).

| Hook | Behaviour |
| --- | --- |
| `[data-reveal]` (values: none, `left`, `right`, `scale`, `fade`, `clip`) | Gets `.is-in` the first time it comes into frame, and at once if it is already above the window. `data-reveal-delay="ms"` becomes `--reveal-delay` |
| `[data-stagger]` | Each child gets `--i` (0, 1, 2 ...); the container gets `.is-in` when it comes into frame |
| `[data-split]` | Headline. Each word is wrapped as `<span class="w"><span class="w__i" style="--i:N">word</span></span>` (inline children such as `<em>` are kept), then the element gets `.is-split`, then `.is-in` when in frame. The heading still reads as one phrase to a screen reader |
| `[data-read]` | Paragraph. Each word is wrapped in `<span class="rw">` (links, `<strong>` and glossary buttons kept working), the element gets `.is-split`, and words gain `.is-lit` in order as the paragraph travels up the window |
| `[data-path]` | `--path-progress` (0 to 1) on the element as the reader moves through it; each `[data-path-step]` has `.is-reached` once its marker passes the reading line |
| `[data-stack]` | Gets `.is-stackable` only while every `.stack__card` fits in the window below the header; each card then gets `--stack-p` (0 to 1) as the next card covers it |
| `[data-spotlight]` | `--mx` and `--my` (pixels from the element's corner) follow the pointer, on hover devices only |
| `[data-parallax]` | `--px` and `--py` (-1 to 1) follow the pointer across the hero, on hover devices only |
| `[data-marquee]` | Its first child is cloned once (the copy is `aria-hidden` and unfocusable), `--marquee-duration` is set from the width (about 60px a second), and it gets `.is-ready` |
| `canvas[data-flag]` | The hero ribbons. Draws while the hero is on screen and the tab is visible; one still frame when motion is off. Adds `.has-flag` to the nearest `.hero` after the first frame. Colours come from the theme tokens and follow `alp:theme` |
| `[data-motion-toggle]` | Button. Toggles motion for the whole site, saves `alp:motion` (`on` or `off`), sets `aria-pressed` (`true` while paused), keeps `aria-label`, `data-tip` and any `[data-motion-label]` text at "Pause Motion" or "Play Motion", and fires `alp:motion` |

Turning motion off marks every reveal as arrived and lights every word, removes `anim` and adds
`motion-off`. Turning it on does the reverse without hiding anything already shown.

## 60 Wayfinding

| Hook | Behaviour |
| --- | --- |
| `:root` | `--progress` (0 to 1): how far down the page the reader is. Measured with an observer over a ruler of markers, never a scroll listener |
| `[data-section]` (has an `id`; title from `data-title` or its first heading) | The section nearest the top third of the window is the current one |
| `[data-rail]` lists | The `a[data-rail-link]` for the current section gets `.is-active` and `aria-current="location"` |
| `[data-crumb-current]`, `[data-pill-section]` | Hold the current section's title (empty above the first section) |
| `.rail` | Gets `.is-on` once the page head has scrolled away and until the footer comes into view |
| `[data-pill]` | The phone pill: un-hidden once the page head has scrolled away |
| Route (saved in `alp:route`) | Pages visited, by id. `[data-route-visited]` holds the count, `--route-pct` on `:root` holds the share (0 to 100), each `[data-route-stop="id"]` gets `.is-visited`, each `[data-route-state]` reads "You Are Here", "Visited" or "Not Yet" |
| `[data-trail-toggle]`, `[data-trail-close]`, `[data-route-reset]` | Open and close `dialog[data-trail]`; forget the visited pages (this page stays visited) |

## 70 Popups

Cards come from `ALP.data.index`. Each entry has `kind` (`page`, `section`, `ext`, `term`), `t` (title),
`s` (summary), and where they apply `k` (the page a section belongs to), `m` (a note such as
"PDF, 6 pages") and `u` or `href`.

| Trigger | Card |
| --- | --- |
| `a[data-ref="page"]` or `"page#section"` | Preview of that page or section (index key is the attribute value) |
| `a[data-ext="key"]` | Preview of an outside document (index key `ext:key`) |
| `button.term[data-term="key"]` | Glossary card (index key `term:key`), opened by hover, focus or a tap |
| `[data-tip="Text"]` | Small tooltip with that text |

`data-preview="off"` means no card. `data-preview="hover"` means a card on hover and keyboard focus
only. Without the attribute, a touch tap on an `a.xref` opens a bottom sheet with the card and
Open and Close buttons instead of following the link at once. `[data-preview-anchor]` on an ancestor
makes the card position against that ancestor (for links that cover a whole card).

Cards are added to `document.body`, or to the open `<dialog>` the trigger sits in. A card is tied to
its trigger with `aria-describedby`, added to whatever is already there and removed again on close.
One-time hints are remembered in `alp:hints`, show one at a time, and never cover what they point at.

## 80 Form

`form[data-join]` holds three `[data-join-step]` fieldsets and three `[data-join-tab]` progress items.
The script shows one step at a time, checks each before moving on, puts messages in each field's
`[data-error]` and marks the `[data-field]` wrapper `.is-invalid`, and moves focus to the first
problem. On a clean finish it adds `.is-done`, shows `[data-join-done]` and focuses it.
`[data-join-reset]` starts over. Nothing is sent anywhere, and nothing typed is stored.
Without JavaScript the form is hidden and a link to the party's own form shows in its place.
