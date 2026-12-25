# Test fixtures

`bundles/london/` is the small data bundle that the web app's tests load: the 209 hex cells within
8 steps of Soho.

**The service level, the walk to a station, the five crime rates, and two options each of Faith and
Your community are real data** (TfL's PTAL,
NaPTAN with OpenStreetMap streets, and the police.uk rates, from `just data london`).
`nearest-green-space` and `gp-walk` are **fabricated** from a formula in `make_fixture.py`, so that
the tests have factors in Environment and Health care to weigh. `gp-walk` has no value in Soho's cell and the six around it, so that a hard limit has hex cells it cannot check. The eight sites of
`planned-sites.parquet` are **fabricated** too: the real list may not be published. So are
`primary-schools`, `primary-school-results` and the five example schools, the same for every hex cell. They say nothing about London. This bundle is never published, and no build reads it.

The crime rates and Your community are scored by region ramps (D25), so the build works out their ends from these 209 cells, not from all of London: the scores here are Soho's, and a test must not expect London's numbers.

Regenerate it with `uv run --project pipeline python web/e2e/fixtures/make_fixture.py` after
`just data london`.
