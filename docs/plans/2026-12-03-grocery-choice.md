# Groceries: choice and a real supermarket — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Groceries scores high only where many grocery shops and a supermarket of 280 m² or more are an easy walk away.

**Architecture:** The pooled places keep each grocery's category and brand; a new module picks the supermarkets by category and name; the amenity family adds a count of grocery shops within 10 minutes and a walk to the nearest supermarket; the catalogue turns `groceries` into a sub-factor of the two. A script checks the name rule against GEOLYTIX Retail Points by hand.

**Tech Stack:** Python 3.13 (pandas, scipy), pytest, the catalogue YAML, React/TypeScript for one profile fix.

**Spec:** [docs/specs/2026-12-03-grocery-choice.md](../specs/2026-12-03-grocery-choice.md)

## Global Constraints

- New ids: `grocery-choice` (unit "shops", name "Grocery shops nearby") and `supermarket-walk` (unit "minutes on foot", name "Walk to a supermarket"); `groceries` stays as the sub-factor's id with `starts_counted: true`.
- `grocery-choice` curve: `{shape: region-ramp, better: higher, log: true, offset: 1}`. `supermarket-walk` curve: `{shape: ramp, t0: 15, t1: 5}`. Both default weight 3.
- A supermarket is a store of 280 m² or more; the check's aim is 90% both ways among matched stores, else no merge.
- British English; words the app shows come from the glossary's "In the app".

## Review Focus

- A place both sources list, one as `convenience`, one as `supermarket`: it counts once, and the Overture category decides (the existing pooling keeps the Overture twin). Test in Task 1.
- A name in another case or with punctuation ("TESCO EXPRESS", "Sainsbury's Local", "Co-op Food"): the rule still matches. Test in Task 2.
- A place with no name and no brand: a candidate by category is a supermarket. Test in Task 2.
- A saved hard limit on `groceries`: dropped, not "could not check" everywhere. Test in Task 5.
- A region with no grocery at all: both columns exist, counts 0 and walks missing. Test in Task 3.

---

### Task 1: The pooled places keep a grocery's category and brand

**Files:** Modify `pipeline/src/atlas/indicators/places.py` (`pool`, `_without_duplicates`); Test `pipeline/tests/test_places.py`.

**Interfaces:** Produces: every table from `pool()` has the columns `Easting`, `Northing`, `name`, `cuisine`, `category` (Overture's category, or OpenStreetMap's `shop` value, else None) and `brand` (OpenStreetMap's `brand`, else None).

- [ ] Test `test_pooled_groceries_keep_their_category_and_brand`: an Overture `convenience_store` "Tesco Express" and an OSM `shop=supermarket` "Lidl" with `brand="Lidl"` 1 km apart give `found["grocery"]` rows with category `convenience_store` / `supermarket` and brand None / "Lidl".
- [ ] Test `test_a_twin_keeps_the_overture_category`: an Overture `convenience_store` "Tesco Express" and an OSM `shop=supermarket` "Tesco Express" 10 m apart give one row with category `convenience_store`.
- [ ] Run `cd pipeline; uv run pytest tests/test_places.py -q`: both FAIL (KeyError `category`).
- [ ] Carry `category` and `brand` through `pool` and `_without_duplicates`.
- [ ] Run the file again: PASS. Commit `feat(places): keep a grocery's category and brand`.

### Task 2: Which groceries are supermarkets

**Files:** Create `pipeline/src/atlas/indicators/supermarkets.py`; Test `pipeline/tests/test_supermarkets.py`.

**Interfaces:** Produces `is_supermarket(category: str | None, name: str | None, brand: str | None) -> bool` and `supermarkets(groceries: pd.DataFrame) -> pd.DataFrame` (the rows of the grocery table that are supermarkets, same columns). Constants `CANDIDATES` (categories of a large store: `supermarket`, plus `hypermarket` and `wholesale_store` if Overture uses them), `CONVENIENCE` (name patterns of small formats), `FULL_SIZE` (name patterns of large formats), and `CHECKED_AGAINST = "GEOLYTIX Retail Points v49 (September 2026)"`.

- [ ] Parametrised test `test_is_supermarket`: True for (`supermarket`, "Lidl", None), (`supermarket`, "Tesco Superstore", None), (`supermarket`, None, None), (`convenience_store`, "Tesco Extra", None); False for (`supermarket`, "Tesco Express", None), (`supermarket`, "TESCO EXPRESS", None), (`supermarket`, "Sainsbury's Local", None), (`supermarket`, "X", "Co-op"), (`convenience_store`, "Londis", None), (`greengrocer`, "Fresh Fruit", None).
- [ ] Run: FAIL (module missing). Implement with lower-cased, punctuation-free names and word-boundary patterns. A name pattern beats the category; brand is read like the name.
- [ ] Run: PASS. Commit `feat(amenities): tell a supermarket from a convenience shop`.

### Task 3: The two indicators in the amenity family and the build

**Files:** Modify `pipeline/src/atlas/indicators/amenities.py` (`NEAREST`: `"supermarket-walk": "supermarket"` replaces `"groceries": "grocery"`; `COUNTED` gains `"grocery-choice": "grocery"`), `pipeline/src/atlas/build.py` (`_amenity_columns`: `found["supermarket"] = supermarkets(found["grocery"])` when groceries exist, and `grocery` in the `reach_of` groups); Tests `pipeline/tests/test_amenities.py`, `pipeline/tests/test_build.py` (rename `groceries` to `supermarket-walk`; the synthetic west grocery becomes an Overture `supermarket`).

- [ ] Tests: `nearest_minutes` returns `supermarket-walk` from the `supermarket` table; `counts_within_a_walk` returns `grocery-choice`; with no grocery table, `grocery-choice` is 0 and `supermarket-walk` NaN. The build test asserts `grocery-choice` and `supermarket-walk` are in the manifest and `groceries` is not a column.
- [ ] Run `uv run pytest tests/test_amenities.py tests/test_build.py -q`: FAIL. Implement. Run: PASS. Commit `feat(amenities): count grocery shops and walk to a supermarket`.

### Task 4: The catalogue, the dataset entry and a golden case

**Files:** Modify `catalogue/factors.yaml` (the `groceries` node becomes a sub-factor with the two children; `method` and `curve_reason` texts; the supermarket method names the 280 m² line and the name rule), `catalogue/datasets.yaml` (`geolytix-retail-points`, licence as the spec quotes, used for the check only, not public in any bundle); Create `shared/fixtures/scoring/groceries-one-small-shop.json` (Groceries with one shop on a log ramp 0→30 and a supermarket 20 minutes away scores under 0.25); `docs/factors/` via `just docs`.

- [ ] Add the golden case; run `cd pipeline; uv run pytest -q -k golden` and `cd web; npm test -- curves engine`: both engines PASS it (it uses existing curve shapes).
- [ ] Edit the catalogue; run `just validate`: PASS. Run `just docs`. Commit `feat(catalogue): Groceries counts the choice and a supermarket`.

### Task 5: Old hard limits on `groceries`

**Files:** Modify `web/src/profile/storage.ts` (`pruneProfile(profile, known, indicators?: ReadonlySet<string>)`: limits keep only ids in `indicators` when given), `web/src/App.tsx` (pass the manifest's indicator ids); Test `web/src/profile/storage.test.ts`.

- [ ] Test `limits on a factor that is not a measured indicator are dropped`: a limit on `groceries` with `indicators = {"supermarket-walk"}` is gone; a limit on `supermarket-walk` stays.
- [ ] Run `cd web; npx vitest run src/profile`: FAIL. Implement. PASS. Commit `fix(profile): drop hard limits on what is no longer measured`.

### Task 6: The QA facts

**Files:** Modify `pipeline/src/atlas/datasets/cities/london/facts.py` (`AMENITIES` uses `supermarket-walk`; the median-order line keeps pharmacies and libraries only; a new fact "Groceries: Soho has the choice": Soho's `grocery-choice` is above the region's 90th percentile and its `supermarket-walk` under 6); Test `pipeline/tests/test_london_facts.py`.

- [ ] Test the new fact passes on a synthetic table and fails when Soho has one shop. Run: FAIL, implement, PASS. Commit `feat(qa): check the choice of groceries`.

### Task 7: The check against GEOLYTIX

**Files:** Create `pipeline/notebooks/grocery_check.py` (reads the GEOLYTIX zip or xlsx from a path argument, keeps Greater London, matches the pipeline's pooled groceries within 100 m, prints the two shares, the coverage share and the fascias behind each miss); Modify `justfile` (`grocery-check path`).

- [ ] Fetch London's places (Overture and OpenStreetMap) into a data folder and run `just grocery-check <path>`.
- [ ] Tune `CONVENIENCE` and `FULL_SIZE` until both shares are 90% or more, or stop and report. Record the numbers in the spec and `CHECKED_AGAINST`. Commit `feat(qa): check the supermarket rule against GEOLYTIX`.

### Task 8: The documents and the whole check

**Files:** `docs/glossary.md`, `docs/decisions.md` (D27 clause and history line), `docs/maintenance.md` (the manual check), `docs/backlog.md`, `docs/codemap.md`, `docs/progress.md`.

- [ ] Edit them; run `just check`: every step PASS. Commit `docs: groceries by choice and a supermarket`.
