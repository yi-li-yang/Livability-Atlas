# Codemap

A map of the repository as it is now. It is kept by hand until the tree reaches about 100 files. After that, `just codemap` generates it from the first line of each directory's `README.md`. The planned layout is in [architecture.md](architecture.md#planned-layout).

```text
Livability-Atlas/
├── README.md              # what the project is, status, licences
├── CLAUDE.md              # operating manual for the coding agents; the one source of rules
├── AGENTS.md              # bridge for other agents (Antigravity): includes CLAUDE.md
├── CONTRIBUTING.md        # how to contribute; the CLA; recipes
├── LICENSE                # AGPL-3.0
├── .gitignore             # keeps data/, .env files and build output out of git
├── .gitattributes         # line-ending normalisation
├── justfile               # every command: setup, check, test, validate, generate, docs
├── .pre-commit-config.yaml  # checks before each commit: ruff, large files, gitleaks
├── .github/workflows/ci.yml  # CI: runs `just check` and the generated-file check
├── .github/workflows/site.yml  # after CI passes on main, publishes the app to GitHub Pages, keeping the live site's data bundles
├── .github/workflows/monthly.yml  # on the 15th: keeps the scheduled workflows on, publishes the app, and keeps the issue "Data sources to check" (`atlas check-sources`)
├── PRODUCT.md             # the product record that the Impeccable design skill reads
├── DESIGN.md              # the app's look (D26): the owner's visual system, copied from its template, and what this app decides on top; design tools read it
├── .claude/
│   ├── settings.json      # shared permissions for the coding agents
│   ├── commands/
│   │   └── research-factor.md  # the recipe for researching one factor, as a Claude Code command
│   ├── skills/impeccable/ # the Impeccable design skill, as its installer wrote it (do not edit)
│   └── agents/            # Impeccable's helper agents, as its installer wrote them
├── pipeline/              # the data pipeline: Python package `atlas`, a uv project
│   ├── CLAUDE.md          # its rules for agents (AGENTS.md beside it includes this)
│   ├── pyproject.toml     # dependencies, ruff, pyright and pytest settings
│   ├── src/atlas/
│   │   ├── cli.py         # the `atlas` command: validate, schemas, build (which checks the bundle before publishing it), qa, travel-check, travel-date, noise-snapshot (D28), check-sources
│   │   ├── paths.py       # the repository's folders
│   │   ├── secrets.py     # reads a token from the environment or the git-ignored `.env`, and never prints it
│   │   ├── scoring/       # engine.py: the reference scorer, which reproduces the golden test cases; travel.py: the reference travel estimate to a user's place, for one cell and for a region
│   │   ├── travel_check.py  # compares the travel estimate with TfL's Journey Planner on a sample (`atlas travel-check`)
│   │   ├── download_check.py  # asks each server a build downloads from once, before the build (`atlas check-downloads`, D30)
│   │   ├── source_check.py  # checks that the live site, its latest bundle and every dataset's page answer, and lists editions due (`atlas check-sources`)
│   │   ├── build.py       # builds a region's data bundle from raw downloads
│   │   ├── families/      # one module per new indicator family, found by `atlas build` with no change to build.py: each names a `FAMILY` (columns, choices, the datasets for commercial builds); see the package docstring
│   │   ├── fetch.py       # downloads with a cache and a checksum
│   │   ├── spatial/       # grid.py: a region's hex cells, walking.py: street walks, neighbourhoods.py: which named MSOA each cell is in
│   │   ├── indicators/    # one module per indicator family: crime.py (rates per 1,000 residents, pooled over two steps with a floor), flood.py (the share of a cell at risk of flooding), transport.py (minutes on foot to a station, lines or routes within a walk, the fare zone, the travel time to the default places), education.py (to a school, the mean of the schools a child would likely go to, and the level of a school's latest inspection), health.py (to a GP practice, patients per GP within a walk, the straight line to an A&E department), green_space.py (which open land makes one ground, its size, and the walk to where a path enters it), air_quality.py (the mean concentration over a cell), noise.py (the mean level at a cell's addresses), housing.py (a borough's value for each of its cells), rents.py (the rent around each cell: the borough's average, moved by prices and by the postcode district's rents), connectivity.py (the gigabit share of a cell's homes), prices.py (the price per square metre of the homes sold nearby), home_types.py (the share of a cell's homes that are houses, and what a flat and a house sell for), pooling.py (the median over a cell and the cells around it), community.py (Simpson's diversity index and group shares of a cell's residents), faith.py (to the nearest place of worship of each religion), stations.py (the one table of stations and the ways into them, for every indicator that walks to a station), station_matrix.py (the minutes from each rail station to each, by a shortest-path search over the timetables, and each cell's quickest stations), station_access.py (each cell's minutes to each station, on foot or by bus, S9), places.py (Overture's and OpenStreetMap's places pooled, with a grocery's category and brand), supermarkets.py (which grocery shops are supermarkets of 280 m² or more, by name, brand and category), amenities.py (to the nearest of a kind, counts and cuisines within a walk, the share of good hygiene ratings), homes.py (the homes in each cell, and the minimum that makes it a place where people live, D22), reach.py (the sum of a value over the cells reached by public transport within a time), turnout.py (a ward's election turnout, joined by name, for the cells whose centre lies in it), cycling.py (the kilometres of cycle track near a cell), regeneration.py (a sum of weights within a radius, such as the new homes built near a cell), planned_sites.py (planning schemes joined into sites, their stage, and the homes still to be built on each)
│   │   ├── datasets/      # one module per dataset, by tier: cities/london/{ptal,laei,ons_london_rents,tfl_api,tfl_lines,tfl_journeys,tfl_timetables,tfl_buses,gla_elections,tfl_stationdata,tfl_bikepoints,planning_datahub,planning_schemes}.py, closed_grounds.py (nature reserves that need a permit or a ticket) and facts.py (London's places, known facts and relations for the QA report), countries/gb/{ons_regions,census_residents,census_ethnic_group,census_religion,ofsted,dfe_ks2,arcgis,ons_msoa,hoc_msoa_names,census_country_of_birth,census_age,nhs_ae,nhs_gp,epc,hm_land_registry,addresses,output_areas,police_uk,ea_flood_risk,naptan,gias,nhs_ods,code_point,os_open_greenspace,natural_england,forestry_commission,defra_noise,fsa,ons_local_authorities,ons_rents,mhclg_council_tax,voa_dwellings,ofcom,ons_wards,gpps}.py, world/{openstreetmap,overture}.py
│   │   ├── publish/       # manifest.py (the contract with the web app), bundle.py (writes the bundle, and publishes a version by moving `latest.json`), listings.py (what a bundle names one by one in files of its own: planned sites, schools) and curves.py (the ends of a region ramp, D25)
│   │   ├── qa/            # the QA report: cells.py (reads a built bundle), checks.py (the bundle, its datasets, its values), stats.py (the spread of each column, how well each factor is covered), relations.py (independent datasets that should agree), stations.py (the parts of a bundle know the same stations), schools.py (the schools named for a cell are the ones behind its numbers), facts.py (known facts), known_places.py (the known places in their boroughs and in scored cells), regional.py (a region's places, facts, relations and known places), changes.py (since the previous build), report.py (writes qa.md), release.py (checks a bundle, then publishes it), format.py, results.py
│   │   └── catalogue/     # models.py (the one definition of the catalogue files), checks.py, load.py, schema.py
│   ├── tests/
│   └── notebooks/         # spike scripts: throwaway, never imported by the package; grocery_check.py checks the supermarket rule against GEOLYTIX by hand (`just grocery-check`)
├── web/                   # the web app: Vite, React and TypeScript
│   ├── CLAUDE.md          # its rules for agents (AGENTS.md beside it includes this)
│   ├── src/
│   │   ├── data/          # bundle.ts: reads a data bundle (manifest and Parquet cells)
│   │   ├── travel/        # estimate.ts: the travel estimate to a user's place, for every cell; load.ts: reads the travel files and the postcodes when a first place is added
│   │   ├── scoring/       # curves.ts: scoring curves; engine.ts: the scorer for one hex cell; region.ts: the fast scorer for the whole region; explain.ts: one cell's score, factor by factor, with its rank. All reproduce the golden test cases, as the Python reference scorer does
│   │   ├── useIsPhone.ts  # whether the window is narrow enough for the phone layout
│   │   ├── profile/       # storage.ts: the preference profile in the browser's storage and the link (the rest of the link is in features/share)
│   │   ├── features/factors/  # FactorTree (the factors as boxes or rings, with sliders), treemap (the box layout), Rings and arcs (the sunburst and its geometry), layout (which of the two the browser remembers), level (what each level shows), colours, QuickLook (the hover card), ModeSwitch ("Add up" or "No weak spots"), preferences (the direction switch and the band of full marks), WhyPanel (the reasons for a hex cell's score), EvidenceDetails and evidence (the value, curve, evidence type and sources behind a measure)
│   │   ├── visual-preference/  # the owner's visual system, version 1.0.0: tokens.css and tailwind-v4.css, copied as they are (do not edit; copy again for a new version)
│   │   ├── index.css      # the base styles: the system's files, the accent, the factors' colour mixes, the focus ring, the group labels
│   │   ├── features/map/  # HexMap (the basemap with the hex cells drawn inside it), stack (where the cells go among the basemap's layers, the land use, D23, and the dark theme's repaint), theme (the page's theme and the basemap's colours in each), hexcells (shapes and colours), colour (the score scale, the land-use tints and the cells' opacity), Legend (with the "Show on the map" list), views (what that list offers, from the manifest), OnTheMap (the score on the map, in the quick look and the reasons)
│   │   ├── features/known-places/  # KnownPlaces ("Places you may know") and known (each place's score and rank, best first, and the standing of any hex cell, which the shortlist uses too)
│   │   ├── features/limits/  # LimitsPanel (the hard limits form) and limits (what a limit says, which measures take one)
│   │   ├── features/neighbourhoods/  # TopNeighbourhoods (the best neighbourhoods by name and score, and how many stay when a weight moves), top (how they are ranked) and stability
│   │   ├── features/presets/  # PresetPicker ("Start from") and presets (starting from one, undoing it, and which one the profile is at)
│   │   ├── features/guide/  # Guide (the first-visit guide's card and outline), steps (its steps and the flag that it was seen; not `guide.ts`, which a Windows disk cannot tell from `Guide.tsx`) and place (where the outline and the card go)
│   │   ├── features/places/  # PlacesPanel ("Your places"), places (kept in the browser, found by postcode) and withPlaces (the travel time to them in place of the default places)
│   │   ├── features/schools/  # NearestSchoolsList (inside a school factor in the reasons) and schools (loads the nearest schools, and says each in words)
│   │   ├── features/planned/  # PlannedNearby ("What is going to be built" in the reasons) and sites (loads the planned sites, finds those near a cell, and says each in words)
│   │   ├── features/report/  # report (the address of the issue form "A number looks wrong", with the hex cell and the data version filled in)
│   │   ├── features/shortlist/  # Shortlist ("Your shortlist", the comparison table), compare (each place's standing and factor scores side by side) and storage (the shortlist in the browser; not `shortlist.ts`, which a Windows disk cannot tell from `Shortlist.tsx`)
│   │   ├── features/search/  # SearchBox ("Find a postcode or a place" in the header) and search (which names, postcodes and postcode districts match, and where each is)
│   │   ├── features/share/  # CopyLink ("Copy link" in the header) and link (the open hex cell and the map's view in the link, after the profile)
│   │   └── generated/     # TypeScript types from shared/schemas (generated)
│   ├── serve-bundles.ts   # serves data/published/ at /bundles/ in dev and preview
│   ├── index.html         # the one page: its title, description, share preview tags, structured data (JSON-LD), and the words shown before the app loads
│   ├── public/            # copied to the site as they are: favicon.svg, preview.png (the share preview), sitemap.xml, llms.txt (a summary for AI agents), google…html (Search Console's proof of ownership: keep it)
│   ├── scripts/           # publish-site.mjs (`just site`), capture-share-preview.mjs (public/preview.png)
│   └── e2e/               # the Playwright tests, and a small data bundle (fixtures/) to load
├── shared/
│   ├── schemas/           # JSON Schema exported from the Pydantic models (generated)
│   └── fixtures/scoring/  # the golden test cases, written by hand: 19 JSON files and a README
│   └── fixtures/travel/   # the golden test cases of the travel estimate, written by hand
├── catalogue/             # the factor catalogue
│   ├── README.md          # the field reference, and how it is checked
│   ├── factors.yaml       # the factor tree, down to measured indicators
│   ├── datasets.yaml      # every dataset, with its tier and licence
│   ├── regions/           # london.yaml: the boundary, the grid, the default places and the known places
│   └── presets/           # the presets that "Start from" offers
└── docs/
    ├── README.md          # index of all documents
    ├── conceptualisation.md  # the original idea document
    ├── glossary.md        # project terms in plain words
    ├── vision.md          # goals, target users, not-now list, MVP success criteria
    ├── progress.md        # now / next / blocked, and a dated log
    ├── roadmap.md         # phases, steps, spikes, exit criteria
    ├── backlog.md         # features to add, by phase
    ├── decisions.md       # the decision register, D01–D19
    ├── tech-stack.md      # every technology and why
    ├── architecture.md    # system diagram, contracts, planned layout
    ├── interface.md       # progressive disclosure, visual factor tree
    ├── codemap.md         # this file
    ├── factors/           # the factor explorer and research notes (step 0.2)
    │   ├── README.md            # how to open, refresh, test and publish the explorer
    │   ├── explorer.html        # the factor explorer page
    │   ├── explorer-core.js     # its logic, without drawing
    │   ├── embed-catalogue.mjs  # copies the catalogue's two files into the page
    │   ├── artifact-page.mjs    # writes the copy published as an Artifact
    │   ├── *.test.mjs           # tests, run with Node's test runner
    │   ├── rankings.md          # the published rankings, rated for credibility
    │   └── research-notes.md    # research tables from the Phase 0 plan
    ├── methodology/
    │   ├── hard-to-measure.md  # the evidence ladder for factors without a direct measure
    │   ├── scoring.md     # spatial framework and scoring method v0
    │   └── validation.md  # how the data and the method are checked
    ├── plans/             # implementation plans, one per work item
    │   ├── 2026-10-24-catalogue-format.md
    │   ├── 2026-10-24-factor-explorer.md
    │   ├── 2026-10-24-transport-research.md
    │   └── 2026-10-28-scaffold.md
    ├── spikes/            # one page per feasibility experiment (step 0.4)
    │   ├── S1-ptal.md
    │   ├── S2-crime.md
    │   ├── S3-sales-and-rents.md
    │   ├── S4-routing.md
    │   ├── S5-noise-aggregation.md
    │   ├── S6-places.md
    │   ├── S7-culture-ladder.md
    │   └── S8-food-signals.md
    └── specs/             # design specs, one per work item
        ├── 2026-10-24-catalogue-format.md
        ├── 2026-10-24-factor-explorer.md
        ├── 2026-10-24-transport-research.md
        ├── 2026-10-25-community-research.md
        ├── 2026-10-25-daily-amenities-research.md
        ├── 2026-10-25-digital-connectivity-research.md
        ├── 2026-10-25-education-research.md
        ├── 2026-10-25-environment-research.md
        ├── 2026-10-25-housing-research.md
        ├── 2026-10-25-natural-hazards-research.md
        ├── 2026-10-25-safety-research.md
        ├── 2026-10-28-default-weights.md
        ├── 2026-10-28-health-care-research.md
        ├── 2026-10-28-mvp-scope.md
        ├── 2026-10-29-map-by-factor.md
        ├── 2026-10-29-phone-layout.md
        ├── 2026-10-29-qa-report.md
        └── 2026-10-29-user-choice.md
```
