# Groceries: choice, and a real supermarket

Status: approved by the owner on 2026-12-03 (G1, with GEOLYTIX as the check; a supermarket is 280 m² or more; the two parts weigh the same).

## The problem

A colleague who tried the app lives near one Tesco Express and nothing else, and their cell scores high on Groceries. The cause is the measure: Groceries is the walk to the **nearest** supermarket, convenience shop or greengrocer, scored 1 within 5 minutes and 0 at 15 (`catalogue/factors.yaml`, `groceries`). One small shop 4 minutes away gives full marks.

The owner's rule: a high score means **many grocery shops, close by**. One shop, a shop far away, or only small shops with a short range, must score low. Only the size and range of a shop counts as "better". Price (discounters) is subjective and is left out. Food hygiene already has its own measure and is left out.

## Goals, non-goals, anti-goals

- **Goal:** a cell with one convenience shop and no supermarket within an easy walk scores low on Groceries, and a cell with several shops and a full-size supermarket close by scores high.
- **Goal:** the quarterly data refresh keeps running without a person (D27).
- **Non-goal:** price, brands people like, opening hours, food hygiene, online delivery.
- **Anti-goal:** a measure that changes method from one build to the next, so that the QA change checks stop a refresh, or a score that a user cannot explain from the numbers shown.
- **Anti-goal:** a shop that both sources list counts twice.

## Approaches

| | What | Trade-off |
| --- | --- | --- |
| **G1 (chosen)** | Groceries becomes a sub-factor with two measured indicators: how many grocery shops lie within a 10-minute walk, and the walk to the nearest full-size supermarket. A name rule tells a supermarket from a convenience shop | Each number is plain and can be checked; the name rule misses some shops |
| G2 | One weighted count: a supermarket counts 3, a convenience shop 1, with less for shops further away | One number, but a user cannot tell from it why a cell scores what it does |
| G3 | G1, with GEOLYTIX Retail Points' size bands to tell a supermarket from a convenience shop | The most accurate, but its download is a Google Drive link and not a stable address, so the unattended refresh cannot fetch it |

**Owner's choice:** G1 in every build, and GEOLYTIX used by hand to check and improve the name rule: at the first build and at every manual update. Every build therefore uses the same method, so the change checks compare like with like.

## The design

### The factor tree

`groceries` stays as the id, and turns from a measured indicator into a sub-factor of Everyday amenities, with `starts_counted: true` (so both children count at the start, D14). Profiles and links that weight `groceries` keep working. Its two children, each at default weight 3:

| id | Name in the app | Unit | Curve |
| --- | --- | --- | --- |
| `grocery-choice` | Grocery shops nearby | shops | `region-ramp`, `better: higher`, `log: true`, `offset: 1`: the same curve as Cafés, for the same reason (no standard says how many are enough; the first few count most) |
| `supermarket-walk` | Walk to a supermarket | minutes on foot | `ramp`, `t0: 15`, `t1: 5`: the same CIHT walking distances as the other walks to an amenity |

- **`grocery-choice`** counts every grocery place (supermarkets, grocery stores, convenience shops, greengrocers: today's kind `grocery`) within a 10-minute walk along streets, with `amenities.counts_within_a_walk` and the shared `reach_of` searches.
- **`supermarket-walk`** is the walk along streets to the nearest place of a new kind, `supermarket`, with `amenities.nearest_minutes`. The owner chose the walk over a straight line, as for every other walk to an amenity.

**The two parts weigh the same (the owner's choice).** A cell with many small shops and no supermarket within 15 minutes scores about 50 on Groceries; in London such cells are few, and a user can move the two weights.

A rough check of the reporter's case: if the region's top end is about 30 shops, one shop scores ln 2 / ln 31, about 0.2, and with no supermarket within 15 minutes the second child scores 0, so Groceries scores about 10 out of 100.

### What counts as a supermarket

A new module, `pipeline/src/atlas/indicators/supermarkets.py`, decides from a place's category, name and brand:

- **A candidate:** Overture's `supermarket` (and `hypermarket` or another large-store category, if the kept table has one), or OpenStreetMap's `shop=supermarket`.
- **The line (the owner's choice):** a supermarket has a sales area of 280 m² or more, the line of the Sunday Trading Act 1994 and GEOLYTIX's lowest size band. So Tesco Express, Sainsbury's Local and their like are not supermarkets, and Tesco Metro, most M&S Simply Food and the larger Little Waitrose are. In the check, GEOLYTIX's bands above the lowest are the supermarkets.
- **Not a supermarket:** a candidate whose name or brand marks a convenience format, such as Tesco Express, Sainsbury's Local, Morrisons Daily, Asda Express, Co-op and the like (Tesco Metro, M&S Simply Food and Little Waitrose are left to the check, as their stores sit either side of the line). The list of such formats is a constant in the module, with a comment that names the GEOLYTIX release it was last checked against.
- **A supermarket despite its category:** a `convenience_store` or `grocery_store` whose name is a full-size format (for example "Tesco Extra" or "Superstore"), if the check below shows such cases.

A place that both sources list counts once, by the pooling rule that already exists (`places.pool`, 50 m and shared words). The places table must carry the name and brand that the rule reads. OpenStreetMap's table keeps both. Whether the pooled table keeps Overture's names and brands is for the builder to check.

### The check against GEOLYTIX

- **Dataset entry:** `geolytix-retail-points` in `catalogue/datasets.yaml`. The download holds GEOLYTIX's Open Data License (version 6, September 2021), the Open Government Licence's terms: copy, publish, adapt and use commercially, with attribution. It joins D07's list as `LicenseRef-GEOLYTIX-Open-Data`. It is used for the check only and is never in a bundle, so no indicator names it among its datasets.
- **The download** is by hand: the current file from the link on GEOLYTIX's blog post "Supermarket Retail Points", put in `data/raw/` (gitignored). The build never reads it.
- **The check** is a script under `pipeline/notebooks/`, run by hand (`just grocery-check`, the builder's call on the name). It matches the stores of GEOLYTIX in Greater London to the pipeline's supermarkets within 100 m and reports:
  - the share of GEOLYTIX's larger stores (the size bands above convenience) that the rule calls a supermarket (how much the rule misses);
  - the share of the rule's supermarkets that GEOLYTIX lists as convenience size (how much it wrongly counts);
  - the fascia names behind both kinds of miss, so the list of formats can be fixed.
- **What the shares count (the agent's call):** only GEOLYTIX stores that match a pooled place within 100 m. The places the sources miss altogether (spike S6: the two together hold about 76% of supermarkets and convenience shops) are a gap in coverage, not in the rule, so the script reports that share apart and it does not gate anything.
- **The aim (the agent's call, for the owner to check):** 90% or more both ways among matched stores; "found" became 85% after the first run (below). If the name rule cannot reach the aims, the work does not merge: the numbers go to the owner, and moving to G3 is their decision.
- **The first run:** the builder downloads the file from the blog's link; if the link does not answer from where they work, the owner downloads it. The merge waits for this first check, since the list of formats comes from it.
- **When it runs:** at the first build, and when the owner updates by hand. `docs/maintenance.md` says how.

### What the first check found (v49, September 2026)

- **Overture's categories say little:** it files most chain stores as `grocery_store`, whatever their size (102 of the 120 Lidls it holds), so the rule reads the name first: a large chain's large format (Tesco Extra, Asda Superstore, M&S Foodhall, Aldi Local) is a supermarket, though a "superstore" alone is not, as independent corner shops use the word; a small format (Express, Local, Daily, Co-op, M&S Simply Food, which in the sources is mostly at petrol and railway stations) is not; a chain whose other stores are large (Lidl, Aldi, Iceland, Sainsbury's, Waitrose, Tesco, Asda, Morrisons, M&S) is; otherwise the category.
- **Coverage:** 94.7% of GEOLYTIX's 2,057 stores in Greater London have a pooled grocery of the same chain within 100 m.
- **Both sources' names together.** A place that both sources list is judged by both names and brands at once (the review of 2026-12-03 found the OpenStreetMap twin's name was being dropped): right rose from 93.0% to 95.2%, found stayed at 86.3%. Taking either source's yes gave 88.3% and 90.5%.
- **Independents:** 249 of the 1,383 supermarkets are not a large chain (Oseyo, Longdan, Seoul Plaza and the like), counted by their `supermarket` category; GEOLYTIX lists only chains, so the script names them for a look by eye.
- **Found 86.3%, right 95.2%.** The misses are the larger stores among small-format names (31 of 422 Tesco Express are 280 m² or more, 20 of 259 Co-ops, 10 of 320 Sainsbury's Locals), which no name can tell from the rest of their format; counting them as large would make "right" much worse.
- **The aim moved (the agent's call, within the owner's delegation):** "found" from 90% to 85%, as no name rule can reach 90%; "right" stays at 90%. The error leans one way: a large Express counts as small, so a nearby supermarket can look further than it is.

### The build, the QA report and publishing

- `build.py`'s `_amenity_columns` gives the two new columns, and the old `groceries` column goes.
- `facts.py`: `AMENITIES` and the "near everything" fact use `supermarket-walk` in place of `groceries`. A new fact checks the feedback: Soho has many grocery shops, and a known cell with only small shops scores low. The builder picks the cell from the data.
- The bundle's indicators change, so the first build after the merge needs `--accept-changes`, and the owner's go-ahead to publish (the repo is public). Publish it by hand soon after the merge, so that the January refresh compares against a live bundle with the same method.

### Hard limits saved on `groceries`

A hard limit on `groceries` saved in a browser or a link would point at a sub-factor with no column, and `checkLimits` would mark every cell "could not check". The app drops a limit whose measure is no longer a measured indicator of the bundle, when it reads the profile (the agent's call: the new measures mean something else, so moving the limit would mislead). A unit test covers it.

### Tests

- A unit test of the name rule: Tesco Express, Sainsbury's Local and a `convenience_store` are not supermarkets; a Lidl, a Tesco superstore and an Aldi tagged `shop=supermarket` are.
- A test of the reporter's case on synthetic places: one convenience shop 4 minutes away and no supermarket gives a low Groceries score; eight shops and a supermarket 4 minutes away gives a high one.
- The existing tests of `groceries` move to the new ids.

### Documents to change

`catalogue/factors.yaml` (with `method`, `curve_reason`, datasets), `catalogue/datasets.yaml`, `docs/glossary.md` (the two names in "In the app"), `docs/decisions.md` (D27's choice gains a clause: small changes that answer the feedback of users, each with the owner's go-ahead, are allowed; a dated history line; the agent's call), `docs/maintenance.md` (the manual check), `docs/backlog.md`, `docs/progress.md`, and `just docs` for the factor explorer.

## Left to the builder

- The exact list of convenience formats, from the first run of the check.
- Whether Overture has a large-store category, and whether the pooled table keeps names and brands.
- The name of the `just` recipe and of the script.
- The new QA fact's cell and thresholds.
