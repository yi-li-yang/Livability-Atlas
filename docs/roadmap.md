# Roadmap

Phases end when their exit criteria are met, not on dates. Features beyond the current phase are kept in the [backlog](backlog.md).

## Phase 0: foundations (done)

Goal: turn the concept into decisions, a researched factor catalogue, a scoring method and a clean scaffold, so that Phase 1 can build without rework.

### Steps

- [x] **0.1 Foundations.** Living documents, licence, `CLAUDE.md`, `CONTRIBUTING.md`, README and `.gitignore`. Docs only. Reviewed and approved by the owner.
- [x] **0.2 Factor catalogue and factor explorer.**
  - [x] Factor explorer: a standalone page that draws the seed factor tree as both a treemap and a sunburst, sized by default weights, with live sliders and drill-down. It is published as a private Artifact for review, and the layout is chosen from it (D17). Both layouts stay, with a switch, and each factor has its own colour.
  - [x] Catalogue format: the fields of measured indicators and datasets, their checks, D07 as a rule, and the research shown in the factor explorer. Proved on NO₂ and PM2.5.
  - [x] The nine MVP candidates researched, one pull request each, with `/research-factor`: Transport, Environment, Safety, Housing and cost, Natural hazards, Daily amenities, Digital connectivity, Education, and Community and people.
  - [x] Top-down pass: expand the 18 top-level factors into sub-factors and measured indicators, each with its preference type (`catalogue/factors.yaml`). All 18 have sub-factors. The ten MVP factors have researched measured indicators with their preference types, and the other eight stay ideas until Phase 2.
  - [x] Bottom-up pass: inventory city, country and global datasets, each with its tier and what it can tell us (`catalogue/datasets.yaml`). It holds 30 datasets and six published rankings. Datasets for the other eight factors are inventoried when they are researched.
  - [x] Assess published rankings against the credibility rubric (`docs/factors/rankings.md`).
  - [x] Draft `docs/methodology/hard-to-measure.md`.
  - [x] Set default weights from evidence, with reasons, and compute the build order (D14).
  - [x] Propose the MVP set: about 10 top-level factors (D21: the nine researched, and Health care).
  - [x] Research Health care, the tenth MVP factor, with `/research-factor health-care`.
- [x] **Before 0.3: install the tools.** Install uv and just with winget. Set `PYTHONUTF8=1`, and point `UV_CACHE_DIR` at a folder on `E:`. Java 21 waits for spike S4.
- [x] **0.3 Scaffold and CI.** Starts with `superpowers:writing-plans`.
  - [x] `pipeline/`: a uv project with ruff, pyright and pytest. `atlas --help` runs, and `atlas validate` checks `catalogue/`.
  - [x] `web/`: a Vite + React + TypeScript app showing a MapLibre basemap of London, with Biome, Vitest and one Playwright smoke test.
  - [x] `shared/schemas/`, TypeScript type generation, and a CI check that the generated files are current.
  - [x] `justfile`, pre-commit, GitHub Actions running `just check`, and `.claude/settings.json`.
  - [x] The nested `CLAUDE.md` files, each with an `AGENTS.md` beside it (D20), for `pipeline/` and `web/`.
- [x] **0.4 Spikes S1–S8** (listed below). S1, S2 and S8 are done. S3 to S7 are partly done, each waiting on something the write-up names.
- [x] **0.5 Method and freeze.**
  - [x] Finalise `methodology/scoring.md`.
  - [x] Commit golden test cases to `shared/fixtures/scoring/`, covering nested trees, missing data, flipped directions and ideal ranges. 15 cases, and a Python reference scorer that reproduces them.
  - [x] Freeze the MVP factor list in the decision register. D21 and the [MVP scope](specs/2026-10-28-mvp-scope.md): ten factors, 41 measured indicators.
  - [x] Detail the Phase 1 milestones here. See Phase 1 below.

### Spikes

A spike is a small experiment with throwaway code. It answers one question, stops once that question is answered, and leaves one page in `docs/spikes/`.

| ID | Question |
| --- | --- |
| S1 | Can the PTAL grid be mapped to hex cells, and is there a PTAL release newer than the Elizabeth line (2022)? Done: [S1](spikes/S1-ptal.md) |
| S2 | What crime rates per hex cell do 12 months of Police.uk data give, with smoothing? Done: [S2](spikes/S2-crime.md) |
| S3 | How many hex cells have enough sales for a price per m² (Land Registry with EPC floor areas)? What is the finest open rent data for London, and is a model of rent from sale prices credible? Partly done: [S3](spikes/S3-sales-and-rents.md); the price per m² waits for the EPC download and Royal Mail |
| S4 | Can r5py with GTFS timetables, or the TfL API, build the station matrix? How large is the error of the in-browser estimate against TfL Journey Planner? What do TfL's terms and limits allow? The answers decide D10. Partly done: [S4](spikes/S4-routing.md); r5py waits for the owner's timetable registrations |
| S5 | How should raster data (air quality, noise) be aggregated to hex cells? Partly done: [S5](spikes/S5-noise-aggregation.md); noise is settled, air quality and flooding are not |
| S6 | How complete are Overture, Foursquare Open Source Places and OpenStreetMap, brand tags included? How much do straight-line and network walking distances differ? Partly done: [S6](spikes/S6-places.md); food, supermarkets and shops are tested, other kinds are not |
| S7 | Does the culture evidence ladder work on a sample of neighbourhoods, with a known-fact assertion for each kind of evidence? Partly done: [S7](spikes/S7-culture-ladder.md); four rungs tested |
| S8 | Do the food signals (hygiene ratings, Michelin in Wikidata, cuisine variety, the independents' share) work for London? Do the brand groups track house prices? Done: [S8](spikes/S8-food-signals.md) |
| S9 | Can a walk-and-bus leg from TfL's bus data, which needs no key, replace the walk to and from the stations in the travel estimate, and how much does it cut the error? A spike of Phase 1. Done: [S9](spikes/S9-buses.md); the error falls from +10.8 to +5.5 minutes |

### Exit criteria

- [x] Decisions D01–D21 are accepted, or marked "revisit" with a reason.
- [x] `just validate` passes. Default weights carry reasons. The MVP factor list is frozen, with each dataset's licence checked.
- [x] The factor explorer shows the full catalogue, and the D17 layout is chosen.
- [x] Spikes S1–S8 are written up with their decisions.
- [x] The scoring specification and the golden test cases are committed.
- [x] `just check` passes locally and in GitHub Actions.
- [x] A fresh Claude Code session finds the next task and the right commands from `CLAUDE.md` and `docs/progress.md` alone. Passed on 2026-11-24: the session found both, and needed git only to see that some facts in "Now" and "Next" were out of date (progress.md, log of that day).

## Phase 1: London MVP (done)

Goal: a public London map, where anyone can find the London area that fits their life. Exit criteria: the MVP success criteria in [vision.md](vision.md#mvp-success-criteria-end-of-phase-1).

Each milestone ends when its checks pass. The order follows what depends on what, and each is a set of pull requests that keep `just check` green. The decisions behind them are in the spike write-ups ([S1 to S8](spikes/S1-ptal.md)), the [MVP scope](specs/2026-10-28-mvp-scope.md) and the [scoring method](methodology/scoring.md).

- [x] **Walking skeleton.** One factor end to end: PTAL → hex cells → data bundle → coloured map.
  - [x] `atlas build london` for one factor writes a data bundle: `manifest.json` and `cells.parquet` for the 16,668 hex cells of Greater London (the ONS region's boundary, by cell centres), and the manifest's schema is exported to `shared/schemas/` and typed in the web app (the contract of [architecture.md](architecture.md#contracts)). Built, and the web app reads it.
  - [x] PTAL becomes a band for each cell by the band that covers most of it, ties to the lower band, and no value outside Greater London (S1). Tests assert it.
  - [x] The web app loads the bundle and colours every cell with deck.gl, and a Playwright test sees the coloured map. The test hides the hex layer, compares screenshots, and requires that the pixels it changed are palette colours; it fails with the cells drawn pure red (255, 0, 0), which no score gives, even with the red end of the score colours since 2026-11-23.
  - Check: the same command run twice gives byte-identical bundles. Tested on synthetic data, and run twice on the real London data, which gave the same version.
- [x] **Scoring and the visual factor tree.** The scoring engine, the chosen treemap or sunburst with sliders and drill-down for 3 factors, and default weights.
  - [x] The TypeScript engine reproduces all 15 golden cases of `shared/fixtures/scoring/`, and CI runs it and the Python reference scorer against them (`just check` runs both test suites).
  - [x] The factor tree as a treemap with a slider for each factor, drill-down, a "Not counted" list and the Salt colours, from the manifest's default weights. Playwright tests resize, drill, count again and recolour the map.
  - [x] Interface layers 2 to 4: a quick look on hover (score, rank, strengths, weakness) and a panel of reasons on click, with each factor opening into its parts.
  - [x] The profile lives in the browser's storage and in the link's fragment, never on a server (D08): weights survive a reload, a link carries them to a friend, and "Reset to defaults" clears both. A bad link is ignored, not an error.
  - [x] The sunburst layout, with a switch between it and the treemap (D17): "Boxes" and "Rings" in the app, the choice kept in the browser. Playwright tests switch, resize, drill down and go back in the rings.
  - [x] The whole region is scored from the factor tree in the manifest (`web/src/scoring/region.ts`), equal to the one-cell engine in a test, and the map is coloured by the livability score. Rescoring 17,000 cells over 10 factors and 40 measured indicators takes about 3 ms.
  - Check: the map recolours within about 100 ms of a weight change over about 17,000 cells. Rescoring is measured in a test (about 3 ms, under 100 ms), the sliders that trigger it are built, and a Playwright test sees the map recolour. The repaint itself is not timed in CI, since headless Chromium has no GPU.
- [x] **MVP factors.** The remaining factors, each added through the factor recipe.
  - [x] All 41 measured indicators of the ten MVP factors are in the London bundle, built in the [build order](specs/2026-10-28-mvp-scope.md#build-order): Safety, Natural hazards, Transport (service level, station walk, rail lines, bus routes, fare zone, travel time), Environment (park walk, air quality, noise), Education (school walks, inspections), Health care (GP walk, patients per GP, A&E), Housing and cost (buying and renting cost, council tax), Daily amenities, Digital connectivity, and Community and people (diversity, and the choices Your community and Faith).
  - [x] The 32 measured indicators that ship at launch, the 5 that needed a curve (from the built data), and the 4 that were blocked on the owner's checks (the energy certificates, the Journey Planner as the fallback for r5py, and the two choices).
  - Check for each: its dataset checks, a known-fact assertion, and coverage in the QA report pass, and `atlas validate` passes. The methods in the catalogue carry the spikes' choices: street walks, residents shared by area, rates pooled with a floor, noise averaged at addresses, and the two sources of places pooled.
- [x] **Travel and hard limits.**
  - [x] the station matrix, from the Journey Planner API: 863 stations to the four default places, at 08:30 on a weekday (D10, [S4](spikes/S4-routing.md)). r5py with timetables stays the better engine, once the owner has registered for the three sources and installed a JDK
  - [x] travel times to the default places, as an estimate from the station times (the evidence type says so)
  - [x] the in-browser estimate for a user's places, with its error checked on a larger sample and several departure times (the station matrix from TfL's timetables; [S4](spikes/S4-routing.md))
  - [x] hard limits, reproducing the `hard-limit-*` golden cases: the region's limits agree with the one-cell engine in a test, and the "Hard limits" section sets them
- [x] **Layers of detail.** Quick look, why this score, inside a factor and the evidence layer; the ranked neighbourhoods; a single-factor view (e.g. crime only).
  - [x] The evidence layer shows each measured indicator's raw value, scoring curve, dataset, date, licence and evidence type.
  - [x] Neighbourhood names come from the House of Commons Library's MSOA names, and the top neighbourhoods are listed by name and score.
  - [x] The phone layout: below 768 px of width the panels become bottom sheets and the map shows above them ([spec](specs/2026-10-29-phone-layout.md)). Playwright tests run in a phone-sized window.
  - [x] A single-factor view: the legend's "Show on the map" colours the map by one factor's or one measured indicator's own score ([spec](specs/2026-10-29-map-by-factor.md)). Its list is made from the manifest alone, and a test compares it with the manifest.
  - Check: contributions shown in the app add up to the livability score, on the same cases as the golden ones.
- [x] **Validation and release.** The QA report runs all its checks. The site is then released as a public static site, with the owner's go-ahead.
  - [x] The QA report runs dataset checks, cross-checks and known-fact assertions ([validation.md](methodology/validation.md)), and each factor's data coverage ([spec](specs/2026-10-29-qa-report.md)). `atlas build` writes `qa.md` beside the bundle and publishes it only if no check failed, and `atlas qa` checks any version again. London's report has 52 checks: 13 of the bundle, its datasets and its values, 12 relations, and 27 known facts.
  - [x] `just build london` rebuilds the bundle from raw downloads, and gives the same result every time. A synthetic build is pinned by a test, and a rebuild of London from the kept downloads reproduced version `09eb39a09d3c` byte for byte.
  - [x] A new factor is added by the recipe with no change to the UI's code. The app builds its factor tree, its "Show on the map" list and its reasons from the manifest alone, and a Playwright test walks the factor tree level by level against the manifest, so that a factor the app hid, or a factor the manifest lacks, fails it.
  - [x] Every dataset in the bundle has a licence entry, with its attribution shown, and is marked for commercial use or not. The QA report fails a bundle whose dataset is not listed or has no attribution, warns on an unknown licence, and lists the commercial-use markings; the app shows each credit once under "About the data", and an indicator's sources with their licences in the evidence layer. A fuller page for the credits is in the [backlog](backlog.md).
  - [x] The site is public on GitHub Pages, released with the owner's go-ahead; it has had the newest bundle (`dc3d5a941943`, with a user's places, D25 and D14) since 2026-11-24. The licences of the LAEI and Defra's background maps are unconfirmed, so NO₂ and PM2.5 left the public build on 2026-11-29 (D07), which closed the phase.

## Phase 2: depth and trust

Paused: the project is in maintenance mode (D27, [maintenance.md](maintenance.md)). The goal was the Phase 2 items in the [backlog](backlog.md#phase-2-depth-and-trust), in priority order, with the exit criteria that the top 20 factors are built and a data refresh runs with one command. The data refresh shipped with maintenance mode: it runs once a quarter on GitHub Actions, with checks that stop a build that moved far from the live one.

## Phase 3: more places (not planned)

Not planned: Livability Atlas is a map of London only. The goal was the across-cities scale, drill-down from country to city to neighbourhood, a global-tier baseline for any city, and a second city built by the region recipe. Its exit criteria would have been that the second city needed no code outside its datasets, and that the across-cities view works. Its items are in the backlog under [Not planned](backlog.md#not-planned).

## Phase 4: product (not planned)

Not planned. The goal was the Phase 4 items in the [backlog](backlog.md#phase-4-product-not-planned), with exit criteria to be decided at the end of Phase 3.

## Cycles

A cycle is one goal, written in [progress.md](progress.md) when it starts. It ends when the goal's check passes, not on a date. Each cycle closes with a demo note (a screenshot and what changed) and three retro lines: keep, change, try.
