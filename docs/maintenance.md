# Maintenance

New work on London started again on 2026-12-23 (D27), and the automation runs beside it. GitHub Actions keep the London map running and its data current. This page says what runs, what each failure means, and what to do. People and agents both use it.

## What runs, and when

| Workflow | When | What it does |
| --- | --- | --- |
| `ci.yml` (CI) | Every pull request and every push to `main` | Lint, types, tests, the catalogue's checks, the web build and the end-to-end smoke test. The ruleset "main: require check" lets a pull request merge only when its `check` job passes |
| `site.yml` (Site) | After CI passes on a push to `main`, when `monthly.yml` dispatches it, or by hand | Builds the app from `main` and pushes it to `gh-pages`, keeping the bundle the live site has |
| Dependabot (`dependabot.yml`) | Once a quarter | One grouped pull request each for npm (`web/`), uv (`pipeline/`) and GitHub Actions, majors included |
| `dependabot-merge.yml` | On each Dependabot pull request | Turns on auto-merge (squash), so the pull request merges itself when CI passes |
| `data-refresh.yml` (Data refresh) | 03:17 UTC on 1 January, 1 April, 1 July and 1 October (GitHub may start it hours late), and again on the 2nd and the 3rd if no earlier day passed, or by hand | Rebuilds London's bundle from fresh downloads, checks it against the live bundle, and publishes it only if no check failed |
| `monthly.yml` | The 15th of each month, or by hand | Keeps the scheduled workflows on (GitHub turns them off after 60 days with no activity), dispatches Site so that merged updates reach the live site, and checks that the live site and every dataset's address still answer |

A merge made by a bot with `GITHUB_TOKEN` does not start CI on `main` or Site. This is why `monthly.yml` dispatches Site: a Dependabot update reaches the live site within a month.

## Secrets and settings

Repository secrets, set with `gh secret set <NAME> --repo yi-li-yang/Livability-Atlas` (it asks for the value), or at GitHub → Settings → Secrets and variables → Actions:

- `EPC_TOKEN` (needed). The bearer token for the energy certificates, from the owner's account on GOV.UK's "Get energy performance of buildings data". It gives the count of homes, energy efficiency and buying cost. It can expire. The refresh then fails with "check EPC_TOKEN": sign in again, copy the new token and set the secret again.
- `TFL_APP_KEY` (optional). A free key from TfL's API portal (api-portal.tfl.gov.uk). Without it TfL answers about 50 requests a minute, and a fresh fetch takes close to the 6 hours a job may run. With it, the TfL fetches go about four times quicker.

Repository settings: "Allow auto-merge" is on, and the ruleset "main: require check" requires the `check` job on `main`.

## When something fails

GitHub e-mails the owner when a scheduled run fails. Each failure also leaves one issue, which is updated rather than opened again. It closes by itself when a later run passes and publishes.

**Issue "Quarterly data refresh failed".** Open the run. Its summary holds the QA report. Then find the case:

- *A download failed* (the step "Build and check London" stops with an HTTP error or a missing file). A source moved or changed its format. Find its module in `pipeline/src/atlas/datasets/` and fix the address or the reader in a pull request, with a test. Then start the workflow by hand.
- *"QA failed" with a check in the group Changes.* The new build moved far from the live one: the cells changed, a measure lost 5 points or more of the cells with a value, or a typical value moved by 25% or more (the median, or the mean for a count). Read the measure's row in the report. If the source broke, fix it as above. If the move is real (a new release, a new method), start the workflow by hand with `accept_changes` ticked.
- *"QA failed" with a known fact or a relation.* Read the check's row. A fact can go out of date (a new station, a borough's new rent). Correct it in `pipeline/src/atlas/datasets/cities/london/facts.py` with its source.
- *"check EPC_TOKEN".* Renew the token (above).
- *"the Journey Planner answered nothing".* The travel day had passed. The workflow takes a Wednesday a week ahead (`atlas travel-date`), so this means TfL refused for another reason. Try again later.
- *"TfL kept refusing".* TfL gave no answer to a request on eight tries over nine minutes; the message says how the last one failed. The journeys to the default places ask a refused pair again after the others, and stop only if it is refused again or more than 20 are. Start the workflow by hand another night.
- *The job ran out of time or disk.* Set `TFL_APP_KEY`. If that is not enough, the downloads can be kept between runs (for example as a release asset). That needs a change to the workflow.
- *A noise tile fails with `429 Too Many Requests`* and the step "Sources that refuse GitHub's runners, from their releases" warned that there is no release. Defra refuses GitHub's runners (D28). Make the file again on your own computer, `uv run atlas noise-snapshot london --out noise-london-r4.tar.gz` in `pipeline/`, upload it with `gh release upload noise-london-r4 noise-london-r4.tar.gz --clobber` (or `gh release create` if the release is gone), and start the workflow by hand.
- *Ofcom's download fails with `403 Forbidden`* and the same step warned that there is no release `ofcom-connected-nations-2026`. Ofcom refuses GitHub's runners (D29). On your own computer, in `pipeline/`, let a build download the files (`uv run python -c "from pathlib import Path; from atlas.datasets.countries.gb import ofcom; ofcom.fetch(Path('../data'))"`), pack them with `tar -czf ofcom-connected-nations-2026.tar.gz -C ../data/raw/ofcom fixed.zip fixed.zip.sha256 mobile.zip mobile.zip.sha256`, upload with `gh release upload ofcom-connected-nations-2026 ofcom-connected-nations-2026.tar.gz --clobber` (or `gh release create`), and start the workflow by hand.
- *"Every download server answers" fails* and names a server: the runner could not reach it, or it refused a download address and its front page too, so the build was not started (D30). A scheduled refresh tries again by itself the next night, up to twice. By hand, start the workflow again once: a runner that cannot reach a server can be a fault of that runner. If the same server is refused again, keep its files in a release as D28 and D29 do, and add the release to the list in `data-refresh.yml`.
- *A warning says a dataset's next edition was due*: Ofcom, Defra or another publisher has, or is about to have, a newer edition than the one pinned. Move the module's addresses to the new edition, set its `next_edition` in `catalogue/datasets.yaml` to the day the edition after is due, and remake the release if one holds its files (D30).

**Issue "Data sources to check"** (from `monthly.yml`). One or more dataset addresses in `catalogue/datasets.yaml` stopped answering, or the live site did not. A dataset page that moved needs its `url` corrected. A download that moved will also fail the next refresh, so fix its module too. The issue closes itself when everything answers again.

**A Dependabot pull request with red CI** stays open. Read the failure. A major update can need a code change, which goes in the same pull request or a new one. Close it if the update is not worth it now.

## Releases that a refresh does not move

Most sources give their newest data at the same address, so a refresh picks it up. Some are pinned to a release, and a person or an agent moves them when a new one comes out. Each is a constant in its module:

| Module | Pinned to | Next release |
| --- | --- | --- |
| `cities/london/ons_london_rents.py` | `RELEASE` and the file's name in `fetch` (April 2025 to March 2026) | ONS private rental market in London, published as ad hoc releases, each at its own address; the workbook promised the next for July 2026, but the ONS's search, newest first, had none on 2026-12-24 |
| `countries/gb/ons_hsle.py` | `RELEASE = "2019to2023"` | ONS health state life expectancy, yearly |
| `countries/gb/bres.py` | `YEAR = 2024` | BRES jobs, yearly (autumn) |
| `countries/gb/dft_stats19.py` | `YEARS = (2022, 2023, 2024)` | Road collisions, yearly (autumn) |
| `countries/gb/hm_land_registry.py` | `YEARS = [2024, 2025, 2026]` | Add each new year in January |
| `countries/gb/gpps.py` | the 2026 survey's file | GP Patient Survey, yearly (summer) |
| `countries/gb/voa_dwellings.py` | the table for March 2026 | Valuation Office's Council Tax: stock of properties, yearly (September) |
| `countries/gb/census_*.py` | Census 2021 | The next census, 2031 |
| `countries/gb/defra_noise.py` and the release `noise-london-r4` | Round 4 (2022), kept as a release asset (D28) | Defra's strategic noise maps, Round 5 |
| `countries/gb/ofcom.py` and the release `ofcom-connected-nations-2026` | Connected Nations 2026, kept as a release asset (D29) | Ofcom's Connected Nations, yearly (winter) |

Overture Maps (`world/overture.py`) is not pinned: it deletes a release after about two months, so a fetch takes the newest one. On your own computer the places that you have stay until you delete `data/raw/overture/`. The ONS's borough rents (`countries/gb/ons_rents.py`) work the same way: a fetch takes the newest file that the dataset's page links, and `data/raw/ons-pipr/` keeps it.

To move one: change the constant, run `just data london`, read `qa.md`, look at the map, and open a pull request. Use `--accept-changes` only when the report's Changes rows are what the new release should give.

On the owner's computer, a refresh with `ATLAS_TRAVEL_DATE` set asks the Journey Planner afresh. The TfL timetables it kept earlier stay as they were, so a local refresh mixes two days. A refresh on GitHub starts with nothing kept, so this does not happen there.

## The supermarket rule

`supermarket-walk` picks the supermarkets (280 m² or more) by name, with a rule in `pipeline/src/atlas/indicators/supermarkets.py`, so every build, the unattended refresh included, uses the same method. GEOLYTIX Retail Points gives each chain store's size band, and checks the rule by hand, with each manual update of the rule or of GEOLYTIX's release (Overture's moves with each refresh, and the QA report stops a build whose walks moved far):

1. Download the newest Retail Points zip from GEOLYTIX's blog post "Supermarket Retail Points" (a Google Drive link) into `data/raw/`.
2. Run `just grocery-check data/raw/<the zip>`. It needs London's places in the data folder, and fetches them if they are missing.
3. It prints how many of GEOLYTIX's larger stores the rule finds (aim 85%) and how many of the rule's supermarkets are larger stores (aim 90%), with the names behind each miss. If either is below its aim, fix the lists in `supermarkets.py`, run it again, and set `CHECKED_AGAINST` to the release.

The first run, on v49 (September 2026), found 86.3% and was right for 95.2%. It also lists the supermarkets that are not a large chain, which GEOLYTIX cannot check: look at their names. The rest of the misses are the larger stores among small-format names, such as a large Tesco Express or Co-op, which no name can tell apart.

## NO₂ and PM2.5

Both come from the LAEI 2022, a fixed edition under the Open Government Licence v3.0 (D07), so a refresh gives the same values each time. When the GLA publishes a newer inventory, change the address in `laei.py` and the dates in the catalogue. Defra's background maps stay `public: false` and unused: their own page limits them to local air quality management.

## The list of planned sites

`gla-planning-schemes` is marked `public: false`, so the public build leaves out the file of the planned sites, and the live app shows neither the switch "What is going to be built" nor the list in the reasons. The total for each hex cell, `planned-homes`, is public. When the GLA confirms that the schemes may be republished, or the owner decides, set `public: true` in `catalogue/datasets.yaml` with the licence and its check date, and let the next refresh publish it. Until then `atlas build london --local-only` holds them.

A council whose newest larger application is over half a year older than the records is treated as out of date: its hex cells, and those within 500 m of its boundary, have no `planned-homes`, and the app says when its records end. This follows the dates in the data, so nothing needs a change here when a council catches up. In December 2026 it was Bromley, whose last one is of July 2025.
