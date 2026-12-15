# "Places you may know": plan

Spec: [2026-12-15-places-you-may-know.md](../specs/2026-12-15-places-you-may-know.md). Branch: `feat/known-places`.

1. **The region file (test first).** `Region.known_places: list[KnownPlace] = []` in `catalogue/models.py`, where `KnownPlace` is a `Place` with its borough (`area`); `tests/test_regions.py` checks it defaults to empty, parses names, points and boroughs, and refuses two places with one name. `catalogue/regions/london.yaml` gets the list.
1b. **The QA check (test first, from the review).** `qa/known_places.py`: each known place in the bundle, in a cell with a score, in its borough and in a neighbourhood of its name, or a warning. `tests/test_qa_known_places.py`.
2. **The manifest (test first).** `ManifestKnownPlace(name: str, cell: str)` and `Manifest.known_places: list[ManifestKnownPlace] | None` in `publish/manifest.py`; `write_bundle` fills it from the region, at the grid's resolution, leaving out a cell the bundle lacks. `tests/test_bundle.py`: a place in the bundle's cells is listed with its cell; one outside is left out; with none in, the field is absent.
3. **Generated files and the fixture.** `atlas schemas`, then `npm run generate`; then `make_fixture.py` from the local bundle, so the e2e bundle holds the places near Soho.
4. **The list (test first).** `web/src/features/known-places/known.ts` exports `knownPlaceRows(bundle, scores, ranked, excluded): KnownPlaceRow[]` with `KnownPlaceRow = { name; index; score: number | null; rank: number | null; status: "scored" | "few-homes" | "left-out" }`, best first, unscored last. `known.test.ts` covers the order, few homes, a hard limit, and a cell missing from the bundle.
5. **The component and the app.** `KnownPlaces.tsx`, shut by default, under `TopNeighbourhoods`; choosing a place selects its cell and moves the map to it.
6. **End to end** (`e2e/known-places.spec.ts`): the list opens, shows the fixture's places with scores and ranks, changes when a weight moves, and a click opens the reasons for that place's neighbourhood.
7. **Docs:** glossary ("Places you may know" under "In the app"), backlog, code map, progress log.

Check: `just check`'s parts (pytest, ruff, pyright, catalogue checks, lint, types, unit tests), build, the e2e tests; then a code review and a pull request.
