# American Liberty Party: Redesign Concept

**Live preview: <https://sc-liberty-net.github.io/alp-redux/>**

An unofficial redesign concept for [americanlibertyparty.com](https://americanlibertyparty.com/).
It is not the party's site. It collects no data, takes no money and tracks nothing. Sign-up and
donation links lead to the party's own pages, every page carries a banner saying it is a concept,
and search engines are asked not to list it.

## What The Current Site Gets Wrong

Seen on 12 December 2026 at phone, tablet and desktop widths.

- **A1** At tablet width the header draws the logo twice, on top of the hero.
- **A2** Below about 800 pixels wide the page links disappear and only Donate is left. There is no menu in their place.
- **A3** The same long sign-up form is repeated on every page.
- **A4** The media section depends on embedded X posts, which did not load in the browser used for the review.
- **A5** The white paper exists only as a PDF, so no page can link to a part of it.

## What The Redesign Does

| Asked For | Built |
| --- | --- |
| Responsive layout | One layout from 320 pixels up, with a full menu on phones, light and dark themes, and touch-sized controls |
| Hover features, tooltips & hints | Preview cards on every cross-reference, glossary cards on party terms, tooltips on icon buttons, and one-time hints that explain each of them once |
| Information that arrives as you scroll | Sections, headlines and lists come into place as they enter the window; long statements light up word by word as they are read |
| Motion | Flag ribbons that move behind the home headline, a priorities ticker, a four-step path that draws itself, and cards that stack. One button pauses all of it, and it stays still for visitors whose device asks for less motion |
| Knowing where you are | A reading bar, a section tracker beside the page (a pill on phones), breadcrumbs that name the current section, and a route tracker that remembers which of the five pages you have visited and points to the next |
| Linked documents with previews | The plan, the principles, the Massie page and a new section-by-section white paper digest link into each other. Each link previews its target, and each section lists the places that refer to it |
| A new eagle logo | Redrawn as one vector mark that works at favicon size, in one colour, and in both themes |

Also new: a three-step sign-up form in place of the long one (a demo here: it checks what is typed
and sends nothing), a page-not-found screen that offers the five pages, and keyboard access throughout.

## The Pages

| Page | Address |
| --- | --- |
| Home | `/` |
| Our Principles | `/principles/` |
| So What's The Plan? | `/theplan/` |
| The White Paper (new) | `/whitepaper/` |
| Recruit Massie! | `/massie/` |

Page addresses and menu names match the current site.

## Words & Pictures

The wording is a shorter retelling of the party's own pages and white paper, kept faithful to their
claims. The full texts stay on the party's site, and the digest links to the original PDF. Nothing
here was invented: no quotes, no numbers, no endorsements.

There are no photographs. A real build wants three: a hero image for the home page, a portrait for
the Draft Massie poster, and one for the Massie page. Stock or generated pictures of people were
left out on purpose.

## How It Is Built

Plain HTML, CSS and JavaScript. No framework, no trackers, no outside requests: fonts and icons are
served from this folder.

| Folder | What Is In It |
| --- | --- |
| `content/` | The pages, the shared layout, the icons and `site.json` (names, links, glossary) |
| `assets/` | Stylesheets, scripts, fonts and the logo |
| `docs/` | The finished site, made by the build. This is what GitHub Pages serves |
| `tools/` | The checks |
| `tests/` | Browser tests, run in Chrome and Firefox |

To rebuild after a change, with Python 3:

```
python -I build.py
```

To rebuild and run every check (needs `pip install playwright`, then `playwright install chromium`, and Firefox).
It builds and checks in a temporary folder and copies the result into `docs/` only when it ends
`ALL CHECKS PASSED`; a failed build or check leaves `docs/` as it was:

```
python -I tools/verify.py
```

The checks cover broken links and anchors, page layout at phone, tablet and desktop widths in both
themes, colour contrast, touch-target sizes and the behaviour of every script. `assets/js/README.md`
explains how the scripts are organised.

## Credits & Licences

- Type: [Baskervville](https://fonts.google.com/specimen/Baskervville) and
  [Archivo](https://fonts.google.com/specimen/Archivo), SIL Open Font License. The licence texts are in `assets/fonts/`.
- Icons: [Phosphor](https://phosphoricons.com/), MIT License. The licence text is in `assets/img/`.
- Photos in `assets/photos/`, made by `tools/photos.py`: Adobe Stock (licensed to the project owner); Reno 2022 convention, Calvin Lu, CC BY-SA 4.0; Reno-Sparks Convention Center, Ken Lund, CC BY-SA 2.0; Rep. Thomas Massie (U.S. House), public domain, from Wikimedia Commons; wheat fields after a storm (home hero), ItsWolfeh, CC BY-SA 3.0, from Wikimedia Commons; the flag, eagle and Lady Justice pictures on Our Principles, the party's own, from americanlibertyparty.com; the 2022 convention photos behind the steps of So What's The Plan?, The System Is Down (thesystemisdown.tv).
- The American Liberty Party name, its words and its positions belong to the party. On the official
  site: Mises Caucus, paid for by Mises PAC.
