# Requirements

Decisions the project owner made for this site, oldest first. A line may name a marker that must
still be in a built file; the publish check reads them. Add new decisions at the end. Never edit
or delete a line to make the check pass. When the owner reverses a decision, add a new dated line
and mark the old one "(replaced on <that date>)" just before its check.

- 2026-12-12 The layout is responsive on phone, tablet and desktop.  check: name="viewport"  in: docs/index.html
- 2026-12-12 Hover features, tooltips and hints.  check: data-tip=  in: docs/index.html
- 2026-12-12 Information is revealed gradually and floats onto the screen as the reader scrolls.  check: data-reveal  in: docs/index.html
- 2026-12-12 Elements move as they come into frame.  check: data-stagger  in: docs/index.html
- 2026-12-12 The reader can see where they are on the site, with visual trackers.  check: data-rail  in: docs/theplan/index.html
- 2026-12-12 The reader can see their route through the site.  check: data-route-visited  in: docs/index.html
- 2026-12-12 Important documents on the site link to each other.  check: data-ref=  in: docs/whitepaper/index.html
- 2026-12-12 Linked documents show preview pop-ups.  check: 70-popups  in: docs/assets/site.js
- 2026-12-12 The site has movement. (replaced on 2026-12-16)  check: data-flag  in: docs/index.html
- 2026-12-12 The eagle logo is redrawn.  check: id="alp-mark"  in: docs/index.html
- 2026-12-12 The site is published from the public repo sc-liberty-net/alp-redux.  check: sc-liberty-net.github.io/alp-redux  in: docs/index.html
- 2026-12-14 Photos blend into the backgrounds of the sections they belong to, including the 2022 Reno convention, and take part in the hover and scroll motion.  check: ph--reveal  in: docs/index.html
- 2026-12-14 The logo is the gold phoenix mark (alp-mark-gold); its gold changed to the richer #EDB200 on 2026-12-15 (owner choice from a side-by-side).  check: #EDB200  in: docs/index.html
- 2026-12-14 Every photo is credited in the footer.  check: Calvin Lu  in: docs/index.html
- 2026-12-14 Each item in The Record on the Massie page links its sources, and the Epstein line says he co-led the push.  check: co-led the bipartisan push  in: docs/massie/index.html
- 2026-12-15 T1: The Draft Massie poster shows the same portrait of Massie in full colour, cut out of its studio backdrop, with the poster stripes behind him.
- 2026-12-15 T2: The phoenix mark, and any gold or yellow on the site, is #EDB200.  check: #EDB200  in: docs/index.html
- 2026-12-15 T4: Each Our Principles card shows its photo in the open space beside the big title (the party's own pictures: the flag and child on America First, the bald eagle on Freedom Forever, Lady Justice on Justice For All; never the Liberty torch), and the third card is titled Justice For All on two lines.  check: Justice<br> For All.  in: docs/principles/index.html
- 2026-12-15 T4: The three Our Principles cards use the party's own wording from its principles page (long dash and missing full stop fixed, Justice split into two sentences at the colon).  check: derives its authority from the people  in: docs/principles/index.html
- 2026-12-15 T4: The principles are America First, Freedom Forever and Justice For All, on the Our Principles cards and in the home What We Stand For list (which uses the party's own wording and the same photos). (replaced on 2026-12-16)  check: Freedom Forever.  in: docs/index.html
- 2026-12-15 T5: The What We Stand For strip titles are a size smaller than the section title, and each whole strip is one link to its principle.  check: class="trio__text"  in: docs/index.html
- 2026-12-15 T6: The Join panel has no faint phoenix watermark behind it.
- 2026-12-15 T7 (revised T8): Each of the four steps on So What's The Plan? has one photo behind its right side as a full-colour wash, a notch below full strength, with no tile card: Head-Start the Mises Caucus "Vote Yes" sign, Issue-Focused the stage over the crowd, The Play the floor vote from the chair's table, Strategic Leverage the Capitol. A long soft fade on the left (a different length per step) so the text sits on plain page, hard edges top, bottom and at the window's right edge; on phones a band below the text. The convention photos are clean copies with no watermark, and the footer credits The System Is Down.  check: class="step-wash"  in: docs/theplan/index.html
- 2026-12-15 Owner decision: Our Principles has an Our Ten Priorities section, one card for each ticker priority, with positions drawn from the Libertarian Party Platform & Statement of Principles (given most weight), the Constitution Party Platform and the Christian Party of America Platform, retold in the party's voice and never contradicting the ALP's own pages. This is the one place the site goes beyond retelling the party's own wording. Sources and the draft are kept outside the repo in party-source/.  check: id="priorities"  in: docs/principles/index.html
- 2026-12-15 T9: The Join panel, set by eye with the slider panel: the Constitution wash at 0.06 strength, rotated -11.5deg and enlarged 1.3x with soft left and right fades; the form card 547px wide, nudged 8px left, 16% see-through surface with a 2.5px frost; the copy block's heading level with the form's "Join The ALP". The checklist reads "Add your name and email.", "Choose how you want to help." and "Opt in to news and updates."; the home page drops the lede. (replaced on 2026-12-16)  check: Opt in to news and updates.  in: docs/index.html
- 2026-12-15 The site opens in the light theme for every first visit, whatever the system setting; the moon button still switches to dark and the choice is remembered.  check: t = 'light'  in: docs/index.html
- 2026-12-15 Each priority in the home-page ticker links to its card in Our Ten Priorities on Our Principles, with a hover preview card naming it.  check: data-ref="principles#sound-money"  in: docs/index.html
- 2026-12-16 Owner decision: the Join panel is put back as it was before 2026-12-15 (We The People wash, the three-line checklist, the lede), without the gold bird. This replaces the T9 line above.  check: Opt in to news and updates, or skip them.  in: docs/index.html
- 2026-12-16 Owner decision: both Draft Massie cards show the portrait bigger, with a soft drop shadow, the fade starting below his beard, and the portrait right of centre so "Draft" has room.  check: translateX(13%)  in: docs/assets/site.css
- 2026-12-16 Owner decision: the What We Stand For rows are all as tall as America First, with bigger words and no full stops (America First, Freedom Forever, Justice For All). This replaces the "Freedom Forever." marker in the T4 line above.  check: grid-auto-rows: 1fr  in: docs/assets/site.css
- 2026-12-16 Owner decision: the hero's animated red and blue ribbons are gone; the rest of the site's motion stays. This replaces the data-flag marker in the 2026-12-12 movement line above.  check: data-reveal  in: docs/index.html
- 2026-12-16 Owner decision: the home hero is a full-width photo, "Wheat Fields After a Storm, Ontario Oregon" (ItsWolfeh, CC BY-SA 3.0), with the sun just below the gold bird, a navy wash at 45 degrees from the top left, "America First" in the bird's gold, the hero bird's flame filled white and its shadow stronger. (replaced on 2026-12-17)  check: wheat-storm  in: docs/index.html
- 2026-12-16 Owner decision: the hero title reads "The New Home for the America First Movement." with "for the" in lower case, the one exception to Title Case (data-titlecase="off").  check: data-titlecase="off">The New Home for the  in: docs/index.html
- 2026-12-17 Owner decision: the eagle goes with America First and the girl with the flag with Freedom Forever, on Our Principles and in the home What We Stand For rows. This replaces the photo pairing in the T4 card line above; that line's Justice For All marker still holds. (Checked by eye: a marker cannot tell which section a photo sits in.)
- 2026-12-17 Owner decision: the Our Ten Priorities cards have the same pointer light and hover lift as the other cards. (replaced on 2026-12-17)  check: data-target data-spotlight  in: docs/principles/index.html
- 2026-12-17 Owner decision: the home hero is the same storm-sunrise photo with the Adobe Stock starry flag baked into it (tools/hero_bake.py). With motion on, only the flag corner sways, the flag photo's own sparkles twinkle, sun rays turn slowly and a few embers rise; all of it holds still while the hero is off screen. This replaces the 2026-12-16 hero line's wheat-storm marker; the rest of that line still holds.  check: hero-baked  in: docs/index.html
- 2026-12-17 Owner decision: the light that followed the pointer across cards is gone, replaced by a gold cursor on every page: a slim solid gold arrowhead, and a thin gold hand over anything to click (cursor D). The cards keep their hover lift.  check: --cursor-hand  in: docs/assets/site.css
- 2026-12-17 Owner decision: the four So What's The Plan tiles on the home page carry photos: the 2024 convention stage, the rally flag, El Paso at dusk (duotone) and the chess board (mirrored); Strategic Leverage loses its scales icon and Operational Head-Start its diagonal stripes.  check: chess-dark  in: docs/index.html
- 2026-12-17 Owner decision: the stars between the ticker's ten issues are white.  check: white stars (chosen 2026-12-17)  in: docs/assets/site.css
- 2026-12-17 Owner decision: "Draft" on the Draft Massie poster is gold, the join panel's checkmarks are red, and the join panel's photo sits at 0.18. (Checked by eye.)
- 2026-12-17 Owner decision: the hero's sun rays no longer turn; three short still rays of different lengths fade out toward their ends and brighten and dim in turn, each to its own strength.  check: ray-glow  in: docs/assets/site.css
- 2026-12-17 Owner decision: the ticker glides at about 30 pixels a second.  check: MARQUEE_SPEED = 30  in: docs/assets/site.js
- 2026-12-17 Owner decision: both gold cursors are gold outlines filled white.  check: %3Cpath d=%22M3 3 L25 13.5  in: docs/assets/site.css
- 2026-12-17 Owner decision: the hero's sparkles show only over the flag side, faint, fading out before the middle; they sway with the flag and twinkle in two diagonal bands out of step.  check: hero__spark--b  in: docs/index.html
- 2026-12-17 Owner decision: the three sun rays point further left, toward the headline (-176, -160 and -144 degrees).  check: --a:-176deg  in: docs/index.html
- 2026-12-17 Owner decision: on a narrow screen the What We Stand For rows run to the screen edges and their words keep the page margin.  check: .trio__list { margin-inline: calc(-1 * var(--gutter)); }  in: docs/assets/site.css
- 2026-12-17 Owner decision: on a phone the hero is framed on the flag's stars, with a wash lighter at the top.  check: --ph-pos: 22% 49.6%  in: docs/assets/site.css
- 2026-12-17 Owner decision: on a phone the hero shows no gold bird watermark and no sun rays.  check: .hero__mark { display: none; }  in: docs/assets/site.css
- 2026-12-17 Owner decision: on a phone the embers rise only low on the right, under the buttons, and the sparkles stay above the headline.  check: ember-rise-low  in: docs/assets/site.css
- 2026-12-17 Owner decision: on touch screens the What We Stand For photos keep to the right and fade out under the words.  check: .trio__row .ph--reveal  in: docs/assets/site.css
- 2026-12-17 Owner decision: on a phone the join panel's photo fades downward across the top instead of sideways.  check: --ph-mask: linear-gradient(180deg, #000 5%, transparent 45%)  in: docs/assets/site.css
- 2026-12-17 Owner decision: the phone pill steps aside while a sign-up form is on screen or a field is in use.  check: formsInView  in: docs/assets/site.js
