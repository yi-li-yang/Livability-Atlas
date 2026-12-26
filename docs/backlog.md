# Backlog

Features to add, grouped by target phase. Each item has a status: idea, planned, in progress or done. Link a spec once one exists. Work for Phase 0 and Phase 1 is tracked in the [roadmap](roadmap.md).

## Phase 2: depth and trust

| Item | Status |
| --- | --- |
| Place and street names drawn above the hex cells | shipped: the cells sit under the water, roads and names, over the land use (D23) |
| Make the live site findable by search engines and AI agents: title, description, share preview, structured data, words before the app loads, a sitemap and `llms.txt` ([spec](specs/2026-11-29-search-visibility.md)) | shipped; the owner's Search Console steps are open |
| `DESIGN.md` for the Impeccable design skill (`/impeccable document`), now that the map's look is settled | shipped: "The Field Notebook" |
| The owner's visual system in the web app: stone neutrals, dark as home, the lichen accent, Earth 8 for the factors (D26) | shipped, for the owner to confirm |
| The factor explorer (`docs/factors/`) in the owner's visual system, as the web app is | idea |
| A full `/impeccable critique` of the map and the legend | shipped: 24/40 on 2026-11-23, and its three P1 and two P2 items are fixed (#108, #110 to #113) |
| A `/impeccable critique` of the rest of the app: the factor tree and the preferences panel, the reasons panel, the phone sheets | shipped: 24/40 on 2026-11-25, and its three P1 and three P2 items are fixed (#123 to #127, #129) |
| 44 px targets for the small links of the phone sheet ("Open", "Count", the reasons' "Close"), from the critique of 2026-11-25 | idea |
| Fold "How the factors combine", "Your places" and "Hard limits" into one-line rows that show their state, so the panel is shorter, from the critique of 2026-11-25 | idea |
| A search for a postcode or an area on the map, in the browser only (D08), from the map critique | shipped 2026-12-26: "Find a postcode or a place" in the header |
| The names of stations in that search (a `name` column in the bundle's `stations.parquet`), so that Covent Garden, Farringdon and Barbican are found; the Isle of Dogs and Chinatown need a name of their own | built 2026-12-26; found on the site from the first data bundle built after it |
| A way back to all of London after the map flies to a place, from the map critique | idea |
| Keyboard access to the hex cells, beyond the list of top neighbourhoods, from the map critique | idea |
| A short "how to read the map", from the map critique | shipped in part: the first step of the first-visit guide |
| A short guide on the first visit, four steps over the real page, with "How it works" to show it again, from the feedback of colleagues who found the first screen complex ([spec](specs/2026-12-03-first-visit-guide.md)) | shipped |
| More factors, in catalogue priority order | planned |
| The slope of the streets for cycling, from an open elevation model (such as the Environment Agency's LIDAR composite or OS Terrain 50) | idea |
| Placeholders at WCAG AA contrast (they were 3.9:1), found by `impeccable detect` (2026-11-23; its "card inside a card" was a false positive: a bordered toggle) | shipped: 4.7:1 |
| Crime rates per resident and worker, so that centres with few residents and many workers, like the City of London, stop topping every crime ([spike S2](spikes/S2-crime.md)). Needs a workplace population table whose licence and geography are checked | idea |
| Presets, e.g. a renter commuting to the centre, a family with children, a retiree | shipped: "Start from", from the manifest's `presets` |
| Preference profiles as shareable URLs, with places left out unless the user includes them | shipped: the link has carried the profile since step 1; "Copy link" (2026-12-15) copies it with the open hex cell and what the map shows ([spec](specs/2026-12-15-share-link.md)). Places and choices stay out |
| "Places you may know": well-known places with their live score and rank, so a newcomer can check the map against places they know, from the comparison with the UK Liveability Index | shipped 2026-12-15 ([spec](specs/2026-12-15-places-you-may-know.md)); the live site shows it from the next published bundle |
| Side-by-side comparison of two hex cells or neighbourhoods | shipped 2026-12-15 for hex cells: a shortlist of up to four, compared by score, rank and each counted factor, kept in the browser only ([spec](specs/2026-12-15-shortlist.md)); neighbourhoods as wholes: idea |
| "No weak spots" scoring mode (weighted geometric mean) | shipped: the "How the factors combine" switch |
| Sensitivity view: how stable the top 10 stays when weights shift ±20% | shipped: a line under "Top neighbourhoods" and a mark on the steady ones |
| Rescoring in a Web Worker, so that the stability (30 rescorings, about 1 s in "No weak spots") never holds the page up at all | idea |
| A switch for the direction of each user-direction indicator, and a band for each user-range indicator | shipped: "More is better" and "Less is better", and "Full marks from … to …" |
| Scores coloured by how good they are, so that a factor named for a bad thing (Crime, Noise) reads plainly | shipped: one red → yellow → blue-green scale on the map, the legend and the bars |
| Scoring curves that users can edit | idea |
| Start with a few essentials, and "Everything, equally" in Start from ([spec](specs/2026-11-23-start-with-essentials.md), D14) | shipped |
| A "pick your top few" step for a first visit, from the full list (Bond, Carlson and Keeney 2008; Netzer and Srinivasan 2011), if the essentials start leaves people with flat weights | idea |
| Score by the amount, never by rank: a region ramp, a log scale, no percentile curve ([spec](specs/2026-11-23-score-by-the-amount.md), D25) | shipped |
| The values at the ends of the legend, and the value of a hex cell in the quick look, when the map shows one measured indicator | shipped (with D25) |
| "Areas like X" search (ML) | idea |
| Price and rent models, and value for money (ML) | idea |
| Area types by clustering (ML) | idea |
| Scheduled data refresh with anomaly checks | shipped 2026-11-29: once a quarter on GitHub Actions (`data-refresh.yml`), with change checks against the live bundle in the QA report, not ML (D27) |
| Buses in the travel-time estimate for a user's places (the station matrix has rail only, so a place a bus reaches quicker is estimated too far); cycling, step-free and night-time travel; jobs within 45 min | buses: shipped 2026-11-24, a walk or a bus to and from the stations ([S9](spikes/S9-buses.md)); jobs within 45 minutes: shipped 2026-11-25 (jobs within reach); journeys by bus alone and the rest: idea |
| Postcodes of the user's places geocoded by street address, or by a search for a place name, both still in the browser | idea |
| Personal notes layer: users rate places they have visited, stored in the browser | idea |
| Destinations: the user picks public places or chains, e.g. Costco, IKEA or the nearest airport, and each is scored by distance to the nearest one. Starts as straight-line distance computed in the browser from a small points file per destination (brand tags, checked in spike S6); later car and public-transport times | idea |
| Your industry: jobs in a chosen industry within reach | idea |
| Brand presence: brand groups checked against data | idea |
| "Why we differ" view against published rankings | idea |
| The QA report in the app's "About the data", with the version and the date of each dataset | idea |
| No score where nobody lives: a hex cell with few or no homes (parks, airports, industrial land) is left clear and not ranked (D22) | shipped |
| Walks measured from each hex cell's homes, not its centre. On the London bundle of 2026-11-22 the homes at a park's edge were a median of 48 m from their hex cell's centre, so the gain is small (D22) | idea |
| A source of homes for a commercial edition, since the energy certificates' licence is not for commercial use: OS Open UPRN with a way to tell homes apart, or AddressBase (D22) | idea |
| Measures that say the same thing share their weight (scoring.md, section 10). About 30% of the default weight measures what is within a walk, over 9 top-level factors, against about 7% for parks and nature, so a home beside a large park gains little. Changes every score and D14: for the owner to decide after seeing the map without the parks' scores | idea |
| The nearest schools by name, in the reasons, for a family | shipped ([spec](specs/2026-12-24-nearest-schools.md)) |
| Rent by number of bedrooms: one, two and three ([spec](specs/2026-12-25-rent-by-bedrooms.md)) | built, on the live site after the next data refresh |
| A travel score of 0, not "no data", for a place that public transport cannot reach: a limit on travel time already fails it (2026-12-24) | idea |
| The size of an estimate's error beside its value, such as the rent of a hex cell. It needs one new field in the manifest | idea |
| Report to NaPTAN the misplaced entrances at Borough, Angel and Wembley Central, which make the walks there wrong by a few minutes | idea, needs the owner |
| Mark Kempton, Ruxley and the London Wetland Centre as closed or ticketed in OpenStreetMap, then empty `closed_grounds.py` | idea, needs the owner |
| Planned sites: a second reader for the sample of 40, sites that may count twice (Aylesbury 2B), and records with no type and no FUL or OUT in the reference | idea |
| The balance of the starting weights ([evidence](specs/2026-12-24-balance-of-the-start.md), D14) | shipped 2026-12-25: rent 4, safety 5, the others 3 |

## Phase 3: more places (not planned)

The roadmap marks Phase 3 as not planned. Its items for other cities are under [Not planned](#not-planned); these two would work for London alone.

| Item | Status |
| --- | --- |
| Street-photo and text-derived indicators for hard-to-measure factors (ML, LLM) | idea |
| Finer air quality, noise and rent by ML downscaling | idea |

## Phase 4: product (not planned)

The roadmap marks Phase 4 as not planned. The items stay as ideas.

| Item | Status |
| --- | --- |
| API + PostGIS, accounts, preference profiles saved across devices | idea |
| Routing service for exact door-to-door times, buses included | idea |
| A progressive web app, then native apps | idea |
| Plain-language input and grounded area summaries (LLM, free options first) | idea |
| Privacy policy, terms, and a review of how sensitive data is shown | idea |
| A paid edition, if wanted (AGPL-3.0 with the CLA keeps this possible) | idea |
| Analytics and a "this score looks wrong" feedback button | feedback shipped 2026-12-15: "Does a number here look wrong? Tell us on GitHub" at the foot of the reasons opens a GitHub issue form with the hex cell and the data version filled in ([spec](specs/2026-12-15-report-a-number.md)); analytics: idea |

## Project setup

| Item | Status | When |
| --- | --- | --- |
| CLA text and the CLA Assistant check | planned | Before the first outside contribution is merged |
| Markdown link check and markdownlint in CI, as scripts in the repo (earlier pull requests ran them from a session's scratchpad) | idea | After the scaffold |

## Not now

| Item | Revisit when |
| --- | --- |
| Property listings or live market data | A listings partner or open API exists |
| User accounts | Users need their preference profiles on several devices |
| Exact door-to-door routing for a user's own places | A routing service exists |
| Native mobile apps | The web app works well on phones |
| Forecasts (prices, gentrification) | Trend data is in place |
| A satellite basemap (D23) | A source with street-level detail and a licence that allows this use turns up; EOX's Sentinel-2 cloudless is too coarse, and Esri's free terms are for OpenStreetMap editing |

## Not planned

Livability Atlas is a map of London only (2026-11-29). These items need a place other than London. The catalogue keeps their factors and datasets.

| Item | Needs |
| --- | --- |
| Within-city maps outside London, built by the region recipe | Another region |
| Move an indicator with a national scale from a region ramp to a fixed ramp, so its score compares across regions (school league tables, years of good health), once a second region needs it | A second region |
| Known facts and relations as a data file in the catalogue, once a second city shows which shapes repeat (today they are code in `datasets/cities/<region>/facts.py`, [spec](specs/2026-10-29-qa-report.md)) | A second city |
| Across-cities scale: GHS Urban Centre Database, global datasets, published city rankings | Other cities |
| Global-tier baseline map for any city; more country adapters, open to contributors | Other cities |
| Drill-down from country to city to neighbourhood | Other countries |
| Localisation: currencies, units, UI languages | Users outside the UK |
| Your industry across cities: industry specialisation, firms, institutions, credible rankings | Other cities |
| Climate for the across-cities scale: sunshine duration, daylight, wind, rain, temperature ranges | Other cities |
| Licensed ratings data for food quality, e.g. OpenRice in Hong Kong | Hong Kong |

## Dropped

| Item | Why | Date |
| --- | --- | --- |
| Weights learnt from pairwise choices ("which of these two areas do you prefer?") | Few users know enough areas well to compare them reliably | 2026-10-23 |
