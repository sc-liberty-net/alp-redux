# ALP Redux: Project Notes

An unofficial redesign concept for americanlibertyparty.com. Plain HTML, CSS and JavaScript, no
framework. `README.md` describes the site; this file is how to work on it.

## Source & Generated Files

- Edit `content/` (pages, shared layout, icons, `site.json`) and `assets/` (styles, scripts, fonts, logo).
- `docs/` is the finished site, written by `python -I build.py`. Never edit it by hand.
- The tab icons and the link-share card in `assets/img/` are written by
  `python -I tools/brand.py --keep-favicon` from `assets/img/mark.svg`. Run it after the logo changes.
- Photos are placed with `{{include photo name="" mode="" vars="" sizes="" load=""}}`; `assets/css/45-photos.css` says what each mode does.
- `design/logo/` holds the logo sheets, the small-size cut the tab icon is made from, and the runner-up drawing.

## Where It Ships

- Repo: `sc-liberty-net/alp-redux`, public. The whole project is in it: source, tools, tests and the built site.
- Live site: <https://sc-liberty-net.github.io/alp-redux/>, served by GitHub Pages from `main`, folder `/docs`.
- To update it: rebuild, run the checks, commit, push `main`. Pages rebuilds by itself in about a minute.
- Everything in the repo is public. Run the publish scan on the whole folder before every push.

## Definition Of Done

`python -I tools/verify.py` ends with `ALL CHECKS PASSED`. It builds the site in a temporary folder, runs the link
check, the browser tests in Chrome and Firefox, the layout audits and the label-case checks there, and copies the build into `docs/` only when every check passes.
`REQUIREMENTS.md` lists the owner's decisions; the publish check reads it.

## Tools

| Tool | Job |
| --- | --- |
| `build.py` | Build the site into `docs/` (`--modules <name> --out <folder>` builds a test copy with one feature module) |
| `tools/verify.py` | Build in a temporary folder, run every check, print one line per check, and update `docs/` only on a pass |
| `tools/check.py` | Broken links, missing anchors and missing files (`--external` also tests outside links, slowly) |
| `tools/audit.py` | Layout faults at phone, tablet and desktop widths in both themes: overflow, contrast, touch sizes |
| `tools/shot.py`, `tools/shots.py` | Screenshot one page, or every page, at a chosen width, theme and browser |
| `tools/brand.py` | Tab icons, phone home-screen icon and link-share card from the logo |
| `tools/icons.py` | Copy icons out of the Phosphor set (never draw icon paths by hand) |
| `tools/photos.py` | Crop the source photos and write the 800 and 1600 px WebP copies in `assets/photos/` (credits in its table and the footer) |
| `tools/commons.py` | Search Wikimedia Commons and read each file's licence and author, one request every 5 s (source photos are kept in `../photo-sources/commons/`, outside the repo) |
| `tools/contact_sheet.py` | Numbered contact sheet of photo folders, for choosing pictures |
| `tools/split_shot.py` | Cut a tall full-page screenshot into viewable slices |
| `tools/logosheet.py` | Render a logo drawing at every size and colourway on one sheet |
| `tests/run.py` | Run every `tests/test_*.py` in Chrome and Firefox |

## Rules That Hold Everywhere

- Every page keeps the "Unofficial Redesign Concept" banner and asks search engines not to list it.
- The wording is a shorter retelling of the party's own pages. Nothing is invented: no quotes, numbers or endorsements.
- The sign-up form is a demo. It sends nothing and stores nothing.
- Titles, headings, buttons and other labels are Title Case with & for "and". Sentences stay sentences.
- No long dashes in anything a visitor can read (the build fails on them).
- One accent colour (the red). Buttons and inputs have 12px corners, cards 22px, chips fully round.
- Scripts never listen for `scroll` events and animate only position and opacity. All motion stops for
  visitors who ask for less motion or press Pause Motion. `assets/js/README.md` has the script rules.
- Firefox tests drive the installed Firefox: the copy bundled with Playwright does not start on this machine.
