# Requirements

Decisions the project owner made for this site, oldest first. A line may name a marker that must
still be in a built file; the publish check reads them. Add new decisions at the end. Never edit
or delete a line to make the check pass.

- 2026-12-12 The layout is responsive on phone, tablet and desktop.  check: name="viewport"  in: docs/index.html
- 2026-12-12 Hover features, tooltips and hints.  check: data-tip=  in: docs/index.html
- 2026-12-12 Information is revealed gradually and floats onto the screen as the reader scrolls.  check: data-reveal  in: docs/index.html
- 2026-12-12 Elements move as they come into frame.  check: data-stagger  in: docs/index.html
- 2026-12-12 The reader can see where they are on the site, with visual trackers.  check: data-rail  in: docs/theplan/index.html
- 2026-12-12 The reader can see their route through the site.  check: data-route-visited  in: docs/index.html
- 2026-12-12 Important documents on the site link to each other.  check: data-ref=  in: docs/whitepaper/index.html
- 2026-12-12 Linked documents show preview pop-ups.  check: 70-popups  in: docs/assets/site.js
- 2026-12-12 The site has movement.  check: data-flag  in: docs/index.html
- 2026-12-12 The eagle logo is redrawn.  check: id="alp-mark"  in: docs/index.html
- 2026-12-12 The site is published from the public repo sc-liberty-net/alp-redux.  check: sc-liberty-net.github.io/alp-redux  in: docs/index.html
