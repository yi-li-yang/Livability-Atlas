# Glossary

Every term the project uses, in plain words. Each term keeps one meaning and one name in the code, the docs and the app.

The glossary has two parts:

- **[In the app](#in-the-app).** Words the app shows its users, in labels, legends, tooltips and help text. Each must be clear to someone who has never seen the project, so these words carry no jargon.
- **[For contributors](#for-contributors).** Words used only in the docs and the code. Technical terms are fine here, as long as each meaning is written plainly.

When you add a term, put it in the part where it is used. A contributor term that starts to appear in the app moves to "In the app", and gets a plain name first.

## In the app

### Map and places

| Term | Meaning | Example |
| --- | --- | --- |
| Hex cell | One hexagon of the map grid, about 350 m across. The smallest area the app scores | Greater London has about 17,000 |
| Few or no homes | A hex cell with fewer than 10 homes, such as a park, an airport or an industrial estate. Scores are for places where people live, so it has no score: the map leaves it clear with a thin outline | Richmond Park, Heathrow |
| Neighbourhood | A named area of about 8,000 residents, used for names on the map and in the ranked list | About 1,000 in London |
| Shortlist | Up to four hex cells the user is weighing up, added with "Add to shortlist" in the reasons, and compared side by side under "Your shortlist": the livability score, the rank and each counted factor's score. It stays in this browser and never goes in the link | Your shortlist (2): Soho and Peckham |
| Places you may know | A list under "Top neighbourhoods" of places most people have heard of, each with the score of the hex cell at its centre and its rank, by the user's own settings, so a newcomer can check the map against places they know. The places are in the region file (`known_places`) | Brixton: 64, #3,210 |
| Homes still to be built nearby | The homes within 500 m that are being built, or have permission and are not built yet. A permission is not a promise: some of them are never built | 340 of a site's 900 homes |
| What is going to be built | A switch in the legend, and a list in a hex cell's reasons: the larger sites where something is being built (a full mark), has permission (a ring) or waits for a decision (a thin circle). It shows only where the data bundle holds the list of sites | A site of 900 homes, 200 m away |
| Region | The whole area one map covers | Greater London |
| Colour strength | How solid the colours are over the map, from none (only the map) to full; the slider in the legend | 80% at first |
| Rank in London | A way to colour the map: each colour is a fifth of the region's hex cells, from its lowest scores (the bottom fifth) to its highest (the top fifth). The legend's other choice, Score, colours by the score out of 100 | A cell in the top fifth scores higher than 80% of London's |
| Within-city scale | Comparing small areas inside one city | Hex cells across London |
| Across-cities scale | Comparing whole cities, across countries. Not planned: only London is built | London versus Lisbon |
| Comparable across regions | Whether a measured indicator means the same thing everywhere, so that places in different regions can be compared on it | Satellite PM2.5: yes. Crime counts: no, because countries record crime differently |
| Fare zone | One of the numbered rings that London's public transport fares are priced by, from zone 1 in the centre outwards | Bank is in zone 1 |
| Daytime noise level | The average noise level from 7 am to 11 pm, in decibels (dB) | 55 dB (daytime) from road traffic |
| Band D | The council tax band used to compare councils' charges. A home's own band, from A to H in England, sets its real bill | Band D council tax in Wandsworth |
| Surface water flooding | Flooding when heavy rain cannot drain away, as opposed to flooding from rivers or the sea | A street that floods in a summer storm |
| Food hygiene rating | The rating from 0 to 5 that a council gives a food business for hygiene, from 0 (urgent improvement necessary) to 5 (very good) | A café rated 5 |
| Gigabit broadband | Broadband that can reach a gigabit, 1,000 megabits, per second, over full fibre or cable | 90% of homes can get gigabit broadband |
| Ofsted | The body that inspects schools in England and publishes each inspection's results. The app puts a school's latest inspection below the standard, at it or above it, whichever of Ofsted's grades it used | A school's latest Ofsted inspection |
| Expected standard (age 11) | What pupils should know at the end of primary school, set by the Department for Education and tested in year 6 in reading, writing and maths (key stage 2). In 2026, 63% of England's pupils reached it in all three, and 71% of London's | 78% of pupils reach the expected standard |
| Attainment 8 | A pupil's points in eight GCSE-level subjects, with English and maths counted twice, out of 90. A school's score is the mean of its pupils. England's was 46.1 in 2024/25 | "58.1 points at GCSE (Attainment 8), 2024/25" |
| Nearest state schools | The state schools with the shortest walk from the middle of the hex cell, for one phase. Near does not mean a place, and private and special schools are left out | "Dulwich Hamlet Junior School, 4 min walk" |
| Schools a child would likely go to | The schools near a home, each counted by its pupils and by how far it is, as London's children do choose: a school twice as far counts less, not nothing. Never a promise of a place, since each school has its own admission rules | The average for the schools a child living here would likely go to |
| Diversity index | The chance that two residents picked at random belong to different ethnic groups, from 0 (everyone in one group) towards 1 | 0.8: most pairs of residents differ |
| GP practice | A family doctor's surgery that people register with, and the first place the NHS sends them for care | The nearest GP practice is a 7-minute walk away |
| Supermarket | A grocery store with a sales area of 280 m² or more, the line of the Sunday Trading Act 1994. Convenience shops such as a Tesco Express or a Sainsbury's Local are smaller | The walk to a supermarket, one of the two parts of Groceries |
| Grocery shops nearby | The supermarkets, convenience shops, grocery stores and greengrocers within a 10-minute walk | 12 grocery shops nearby |
| Green space | A park, common, wood, nature reserve or public playing field of at least 2 hectares that anyone can enter free of charge. Golf courses, club grounds and most cemeteries are not counted | The walk to a green space, one of the two parts of Green space on foot |
| Large park | A green space of at least 20 hectares, a little less than Clissold Park. A common or a forest counts too | Victoria Park, Epping Forest |
| A&E | The hospital department for emergencies, short for accident and emergency. The app counts only the departments open 24 hours with a consultant in charge, which NHS England calls type 1 | The nearest A&E is 4 km away |

### Factors and scores

| Term | Meaning | Example |
| --- | --- | --- |
| Factor | Something that makes a place better or worse to live in, and that the user can weight | Transport, Safety |
| Factor tree | All the factors, from broad to specific. Each factor opens into sub-factors, down to measured indicators | |
| Sub-factor | A part of a factor, opened from it. It can split again | Air quality, inside Environment |
| Measured indicator | The bottom of the factor tree: one number per hex cell, taken from a dataset | Annual mean NO₂ in µg/m³ |
| Weight | How much a factor matters to the user, from 0 (ignore) to 5 (crucial) | |
| Default weight | The weight a factor takes when it counts and the user has not moved it. Users change it | 3 for most factors |
| Share of total weight | How much of the user's total weight one factor carries. Each factor's share splits among its sub-factors by their weights, and the factor tree draws it as area | Weights of 4, 4 and 2 give shares of 40%, 40% and 20% |
| Show on the map | A list in the legend that colours the map by one factor's or one measured indicator's own score instead of the livability score, to see where one thing is good or bad. The ranking does not change | Safety only |
| Boxes, Rings | The two ways the factor tree is drawn, which the user switches between. Boxes are nested rectangles, one for each factor. Rings are an inner ring of factors with their sub-factors in a ring round it. Either way the size is the factor's share of total weight | The "Boxes" and "Rings" buttons above the factor tree |
| Not counted | A factor at weight 0, or whose sub-factors are all at weight 0. The factor tree leaves it out of the drawing and lists it apart, where "Count" brings it in. At the start, every factor but the essentials is not counted | Education, at the start |
| A few essentials | The start: only a few factors count, and the user counts what else matters to them (D14). Rent weighs 4 and Safety 5, the others 3, so that each moves the score about as much. The first choice in "Start from" | Renting cost, a station, your places, Safety, green space and groceries |
| Everything, equally | The choice in "Start from" that counts every factor at its default weight | |
| Scoring curve | The rule that turns a measured value into a score from 0 (worst) to 1 (best) | PM2.5: 5 µg/m³ scores 1, and 25 µg/m³ scores 0 |
| Ideal range | A band of values the user likes best. The score falls away on both sides | Summer temperature 20–26 °C |
| Full marks from … to … | The words over an ideal range's two sliders, "From" and "To": the values between them score in full | Building age: full marks from 1890 to 1930 |
| Start from | The list of presets above the factor tree. Choosing one sets the weights, directions and hard limits, and "Undo" goes back | Start from: Retired |
| How the factors combine | The switch under the factor tree between "Add up" and "No weak spots" | |
| Add up | The usual way the factors combine: each adds its share of the weight times its score, so a strong factor can make up for a weak one. Its other choice is "No weak spots" | Great schools can make up for poor air |
| Steady (●) | A top neighbourhood that stays in the list whichever factor's weight moves by a fifth | ● beside Wimbledon Broadway South |
| More is better, Less is better | The switch on a measure where people disagree which way is better. The pressed one says which way scores higher for this user | Nightlife: "Less is better" for someone who wants quiet |
| Hard limit | A must-have rule, like a search filter. Only hex cells known to meet every hard limit are ranked; the rest are greyed out | Rent no higher than the user's cap |
| Left out | A hex cell that fails a hard limit, so it is not ranked | |
| No data to check | A hex cell that has no data for a hard limit, so nobody can say whether it meets the limit. It is not ranked, and the map marks it with a dot | A price limit where too few homes were sold |
| Livability score | The 0–100 result for one hex cell, from the user's own weights | |
| Score contribution | How many of the livability score's points one factor adds in a hex cell. The contributions add up to the score | Transport: 32 of 59 points |
| Data coverage | How much of the user's total weight has data in a hex cell. Below 70%, the score is flagged as resting on thin data | |
| Evidence type | What kind of evidence a measured indicator is. Each measured indicator shows one of the five [evidence types](#evidence-types) below | |

### Evidence types

| Term | Meaning | Example |
| --- | --- | --- |
| Direct | It measures the thing itself | Theatres within a 15-minute walk |
| Estimate | It is worked out approximately, for example by a model where data is sparse | Travel time to a user's own places |
| Indirect | It measures something closely related, as a sign of the thing | The variety of cuisines nearby, as a sign of culture |
| Perception | How a place looks or feels to people, judged from photos or written descriptions | Street photos rated for greenery |
| Ranking | It comes from a published ranking | Time Out's neighbourhood lists |

### Preferences

| Term | Meaning | Example |
| --- | --- | --- |
| Preference profile | Everything a user sets: weights, directions, ranges, choices, hard limits and places. It stays in their browser | |
| Your places | Up to 3 places a user travels to often, added by postcode or on the map. Travel times to them are estimated in the browser, and they stay there | Work, family |
| Find a postcode or a place | The search at the top of the page. It takes the map to a postcode, a borough or a neighbourhood, and what is typed stays in the browser | "SW4 7AB", "Clapham" |
| Default places | Used until a user adds their own places: London's main job centres | Bank, Oxford Circus, Canary Wharf, King's Cross |
| Destination | A public place or chain a user chooses, scored by distance to the nearest one. Unlike a user's places, it is not personal | Costco, IKEA, the nearest airport |
| Preset | A ready-made preference profile to start from | Family with children |
| No weak spots | A way of scoring that lets a low score pull a factor down harder, so that one weak area cannot be made up for by strong ones | A cell with great schools and the worst air scores lower than with the default |
| Stability of the top | How many of the best neighbourhoods stay among the best when the user's weights change a little | 8 of 10 stay when a weight moves by a fifth |
| How it works | The button at the top of the page that shows the short guide again: four steps that point at the legend, what matters to you, Start from and the map. The guide shows by itself on a first visit, until the user skips or finishes it | "2 of 4: Tell it what matters to you." |

### Data and sources

| Term | Meaning | Example |
| --- | --- | --- |
| Dataset | A file or service the project takes data from. Every number in the app names its dataset, with its date and licence | Police.uk crime data |
| Published ranking | A list or index of places published by someone else, used as a supporting factor and for comparison | Sunday Times Best Places to Live |
| Credibility rating | The project's high, medium or low judgement of how far a published ranking can be trusted | |
| Industry specialisation | How many times bigger an industry's share of local jobs is than its share nationally or worldwide. Above 1, the place specialises in that industry. Economists call it the location quotient | Fashion in Milan |
| Brand presence | Which chain brands and shopping centres are near a place. Large companies choose their sites carefully, so where they open shows how they rate an area | Gail's and Waitrose nearby; Westfield within reach |

## For contributors

### Map grid

| Term | Meaning | Example |
| --- | --- | --- |
| H3 | An open-source system of hexagon grids covering the globe, from Uber | Resolution 9 gives the hex cells |
| MSOA | Middle layer Super Output Area: the UK census area used for neighbourhoods. The House of Commons Library publishes readable names for them | About 1,000 in London |
| Output area | The smallest area for which the census publishes results. Output areas group into MSOAs | Census 2021 residents by output area |
| Homes (of a hex cell) | The number of homes in a hex cell, from the domestic energy certificates placed at their postcode's centre. Under the manifest's minimum, the hex cell has few or no homes and no score (D22) | `homes` in `cells.parquet` |
| Buffer zone | A 2 km ring around the region, computed but not shown, so that hex cells at the edge count what lies just outside | |
| Dataset tier | How much of the world a dataset covers: one city, one country, or the globe | PTAL is city tier |

### Scoring method

| Term | Meaning | Example |
| --- | --- | --- |
| Top-level factor | The first level of the factor tree, with one weight each | Environment |
| Preference type | Who sets a measured indicator's direction: fixed, user direction, user range or user choice | Rain: user direction |
| Ramp | A scoring curve that runs in a straight line from 0 at one threshold to 1 at another, and stays flat beyond them. It falls when lower values are better | PM2.5: 1 at 5 µg/m³, falling to 0 at 25 µg/m³ |
| Log scale | A way for a ramp to run between its thresholds: by the logarithm of the value, so each step of the same percentage counts the same, or, with an offset of 1, by the logarithm of a count plus one, so the first few count most (D25) | Rent: halfway between £4,000 and £1,000 is £2,000 |
| Region ramp | A ramp whose thresholds come from the region's own values, for a measured indicator that no standard gives thresholds. The build leaves out up to 1 in 100 extreme hex cells at each end, never a whole area, and writes the thresholds into the bundle (D25) | Renting cost: 0 at about £3,530 a month, 1 at about £1,460 |
| Evidence ladder | The kinds of evidence for a factor without a direct measure, from direct counts down to a user's own ratings, each with its evidence type | Culture: venues nearby, then variety, character, activity, perception and rankings |
| Active child | A child factor that counts in a hex cell: its weight is above 0 and it has a score there | |
| Effective share | A factor's share of total weight as it works out in one hex cell. A factor with no data there passes its share to its active siblings | Air quality's 0.1 becomes 0.2 where Noise has no data |

### Interface design

| Term | Meaning | Example |
| --- | --- | --- |
| User | Anyone using the app. The first user is the project's developer | |
| Progressive disclosure | Showing the high-level answer first, and each layer of detail only when the user asks | Hover, then click, then a dropdown, then "details" |
| Quick look | What hovering over a hex cell shows: name, score, rank, main strengths and weakness | "+ Transport, − Cost" |
| Evidence layer | The deepest layer: raw value, scoring curve, dataset, date, licence and evidence type | |
| Visual factor tree | The factor tree drawn so that each factor's area is its share of total weight | |
| Treemap, sunburst | Two ways to draw the visual factor tree: nested rectangles, or rings around a centre. The app calls them "Boxes" and "Rings" | |
| Factor explorer | A standalone page that prototypes the visual factor tree on the factor catalogue | `docs/factors/explorer.html` (step 0.2) |

### Data pipeline

| Term | Meaning | Example |
| --- | --- | --- |
| Factor catalogue | The YAML files that list the factor tree and every dataset | `catalogue/` (step 0.2) |
| Research status | How far a measured indicator has got: idea, researched, spiked (tried in a spike) or built. A factor with sub-factors shows how many of its measured indicators are researched | NO₂ and PM2.5 are researched |
| Public build | A data bundle built for the public site, the default of `atlas build`. It leaves out the indicators from datasets marked `public: false`, whose licence for redistribution is not confirmed (D07). A local-only build (`atlas build --local-only`), for its builder's own use, keeps them and is never published; a commercial build also leaves out datasets without a licence for commercial use | The London map on the live site |
| SPDX licence id | The standard short name of a licence, from the SPDX licence list. A licence the list lacks takes an id that starts `LicenseRef-` | `OGL-UK-3.0` for the Open Government Licence v3.0 |
| Data pipeline | The Python program that downloads datasets and computes measured indicators for every hex cell | `atlas build london` |
| Scheme | One planning application of 10 or more homes, or 1,000 m² or more of floorspace, as the Planning London Datahub records it | An outline permission; the details of one of its plots |
| Site (planned) | The schemes about the same land joined into one, with the homes and rooms of its largest live permission and those still to be built (`indicators/planned_sites.py`) | An outline, six plots and two variations are one site |
| Data bundle | The files the data pipeline publishes for one region. The web app reads only these | `data/published/london/…` |
| Manifest | The index file of a data bundle: factor tree, scoring curves, datasets, dates | `manifest.json` |
| Station travel-time matrix | Public-transport times between every pair of stations in a region, including average waits and changes | `station-matrix.parquet` |
| QA report | The checks run on each build, and their results. A build with a failing check is not published | `qa.md` |
| Relation | Two columns from independent datasets that should rise and fall together, checked in the QA report by their rank correlation | The walk to a station and the PTAL band |
| PTAL | TfL's Public Transport Accessibility Level, from 0 (worst) to 6b (best) | |
| Brand tag | A label in OpenStreetMap or Overture that links a shop to its company | `brand:wikidata` |

### Process

| Term | Meaning | Example |
| --- | --- | --- |
| Phase | A stage of the roadmap. It ends when its exit criteria are met | Phase 1: London MVP |
| MVP | Minimum viable product: the first version good enough to be useful | |
| Cycle | One goal of work. It ends when the goal's check passes | |
| Spike | A small experiment with throwaway code that answers one question | S4: travel times |
| Walking skeleton | The thinnest version that runs end to end | One factor from download to coloured map |
| Recipe | A written checklist for a repeated job | Add a factor |
| Golden test cases | Fixed examples of input and expected score that both scoring engines must reproduce | |
| Known-fact assertion | A check of the data against a fact anyone can verify, run by the QA report on every build. A region lists its own | Heathrow's surroundings have the highest aircraft noise |
| Decision register | The living list of project decisions | `docs/decisions.md` |
| Backlog | The living list of features to add | `docs/backlog.md` |
| AGPL-3.0 | The code licence: open source, and anyone running a modified copy as a web service must publish their changes | |
| CLA | Contributor licence agreement: outside contributors grant rights that keep a paid edition possible | Signed through CLA Assistant |
