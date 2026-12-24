# The nearest schools by name

Status: built.

## The problem

The reasons give a family a walk and an average: "Primary school results: 79". They do not say which schools are behind it, so the family cannot check them. The average is right for scoring, because few children go to the nearest school ([spec](2026-12-23-primary-results.md)), but a school is what a family looks up.

## What the user sees

Open "Education", then "Primary school" or "Secondary school" in the reasons. Under the measures is a list, nearest first:

> **Dulwich Hamlet Junior School**, 4 min walk
> 80% of pupils reached the expected standard in reading, writing and maths at 11, 2023/24 to 2025/26 (80% in 2025/26)
> Ages 7 to 11

- **Only inside its own factor.** A factor with no weight has no line in the reasons, so a user who does not count schools never meets the list, and the app does not load it. Two clicks deep is right for detail that explains a number (interface.md).
- **In the order of the walk, never of the result.** Nothing is ranked, coloured or judged. The Ofsted level that we work out from the parts of an inspection is ours, not a published grade, so it is not put beside a school's name. The school's official page has its inspections.
- **The name links to the Department for Education's page of the school**, which has its admissions, results and inspections.
- **"Near does not mean a place: each school has its own admission rules."** This shows with every list. Distance is not an admission area, and we have no data on admission areas.

## How many schools

Measured on the 12,300 hex cells with 10 homes or more. "Share" is how much of the average's weight the nearest schools carry; "gap" is the median difference between their own weighted mean and the value of the hex cell, in points (the 90th percentile in brackets).

| Nearest | Primary share | Primary gap | Secondary share | Secondary gap |
| --- | --- | --- | --- | --- |
| 1 | 42% | 3.7 (11.4) | 23% | 4.4 (11.8) |
| 3 | 78% | 1.0 (4.1) | 50% | 1.9 (5.3) |
| 4 | 86% | 0.6 (2.8) | 58% | 1.4 (4.0) |
| **6** | **95%** | **0.2 (1.4)** | **70%** | **0.8 (2.5)** |

Six primary schools explain the number almost whole. Six secondary schools explain it to about a point; more would be a list of schools half an hour away or further. Three show at first, and "Show all 6" gives the rest. One school alone would mislead: in 4.4% of hex cells the nearest primary has no result, often because it is an infant school beside its junior school.

The list has only schools that the average reads: within a 25-minute walk for primary, and 5 km in a straight line for secondary. Where none is that near, the nearest one is named (77 hex cells with homes, for primary).

## Which result

- **Primary: three years together**, as the average uses, because one year of a small school moves by chance. The Department publishes the same three-year figure on its own page. The latest year is beside it, since a school can change: Emmanuel Community School in Walthamstow has 45% over three years and 67% in 2025/26. Where a year between two others has no figure, the years are named one by one ("2023/24 and 2025/26"), never as a range.
- **Secondary: Attainment 8 for 2024/25**, the last final year and the one in the average. The Department's page already shows 2025/26 figures that are not final, so the year is always written.

## Schools without a result

Of 1,871 primary schools named for a hex cell with homes, 118 have none; of 552 secondary schools, 8.

| School | What the list says |
| --- | --- |
| Infant school (106) | "No result: its pupils leave at 7, before the tests at 11" |
| Others (12 primary, 8 secondary), mostly opened or formed again since 2020 | "No final result for 2024/25" (primary: "for 2023/24 to 2025/26"), and "In its present form since September 2024" where the register has the date |

The reason is given only where the register proves it: the age at which pupils leave. For the others the words state two facts and link neither to the other.

The words do not say that nothing is published. A secondary school may have a provisional result for 2025/26 on its official page, and in our own file: Ark Soane 63.7, North Brent 51.8, London Nautical 42. We do not show it, because the others' figures are final and of another year. The 12 primary schools have no figure in any of the three years, in the file or on their pages.

A school that the register calls "Open, but proposed to close" has the day under its name: "Proposed to close on 31 December 2026" (Garden Suburb Junior).

Junior schools show as any other, with their ages. What narrows who can go to a school comes from the register: one sex, a faith, or "selects pupils by ability" (24 grammar schools). Special and private schools are left out, as in the average, and the list says so.

## Walks to schools outside London

The street network ends soon after London does. A walk to a school beyond it follows the streets to the nearest one that we have, and then a straight line. Every London school is within 137 m of a street; of the 167 schools outside London, 146 are more than 150 m from one. **The walks to those 146 are marked: "about 33 min walk"**, with a line that says that we have no street map there and that the walk can be much longer.

- **Why not "at least 33 min"?** It would often be untrue. On 45 such walks, the public OpenStreetMap foot routing gave a median 1.09 times our figure and up to 1.43 times, but 9 of the 45 were shorter, the shortest 0.67 times: a walk can cross the edge where our last street does not. An independent check found longer cases still, such as 52 minutes for a listed 33. On 15 walks to schools beside our streets the median was 1.01.
- **Why not more streets?** The extract that we keep is Greater London's and holds none beyond the edge. A wider one would change every measure of walking, not only the schools.
- **How many:** 240 of the 12,300 hex cells with homes have a marked school among the first three of a phase, and 610 among all six.

**The older measures share the limit, and this work does not change them** (no hex cell's value moves). The walk to the nearest school ends in such a straight line in 65 hex cells with homes (35 for primary, 41 for secondary), and 161 have such a primary school in their average of results, with a weight that comes from its walk. Secondary results use straight lines throughout, so they are not affected.

## How it is built

A family of measures could already list things by name: the planned sites. That is now one idea, a **listing** (`publish/listings.py`): it names the datasets it comes from, its entry in the manifest and its tables. `write_bundle` takes any number of them, and a listing is left out unless every dataset it names may be in the build. A family with a listing must name those datasets, and a listing that credits any other is an error, so a forgotten name stops the build instead of publishing. Planned sites and schools are both listings, and no code in the bundle knows either.

- `schools.parquet`: 2,462 rows (a school in a phase), 62 kB.
- `cell-schools.parquet`: 174,978 links from a hex cell to a school, with whole minutes, 526 kB.

Together they add 3% to a bundle of 19.6 MB, and only a user who counts schools and opens a hex cell loads them. The walks are found from the schools outward, which adds about 100 seconds to a build.

**Licences**, confirmed at the source on 2026-12-24: the register, the key stage 2 and the key stage 4 pages all state the Open Government Licence v3.0, which allows republishing and commercial use. The walks use OpenStreetMap (ODbL), as the walk measures do. The list is in the public build.

## Checks

- **The QA report** fails if the nearest school named is not as far as the measure's walk, or if a hex cell's primary result lies outside the range of its schools where all are named. On London: 77,167 and 97,811 walks and 5,755 hex cells agree.
- **The average, worked out again once from every school in reach**, equals the published columns.
- **Against the Department's pages**, at seven places in seven boroughs, the figures of the nearest three schools of each phase were compared with their official pages. The nearest with a result:

| Place | Nearest primary: ours, official (three years; 2025/26) | Nearest secondary: ours, official (2024/25) |
| --- | --- | --- |
| Muswell Hill, Haringey | Muswell Hill 76.7, 77%; 69, 69% | Fortismere 58.1, 58.1 |
| Richmond | Deer Park 93.5, 93%; 92, 92% | Christ's 57.0, 57.0 |
| Dulwich Village, Southwark | Dulwich Hamlet Junior 79.6, 79%; 80, 80% | Charter North Dulwich 65.0, 65.0 |
| Walthamstow Village, Waltham Forest | Emmanuel Community 45.2, 45%; 67, 67% | Walthamstow Girls 60.0, 60.0 |
| Harold Hill, Havering | Drapers' Brookside Junior 44.3, 44%; 54, 54% | Drapers' Academy 38.8, 38.8 |
| Biggin Hill, Bromley | Biggin Hill 48.3, 48%; 41, 41% | Charles Darwin 38.9, 38.9 |
| Sutton | Robin Hood Junior 80.7, 81%; 79, 79% | Sutton Grammar 80.3, 80.3 |

## Limits

- The Department rounds each school's yearly share to a whole percentage before we pool the years, so our three-year figure can differ from its own by one point (Dulwich Hamlet: 80% and 79%). Where the Department holds back a year for a small school, its own average still counts that year and ours cannot, so the difference can be larger. That is one school in reach, Downe Primary: 86% and 88%.
- The walk starts at the middle of the hex cell, so a home at its edge can be a few minutes nearer or further.
- A school that opened or closed since the register was downloaded is wrong until the next build.
- Nothing is said about admission: how far away the last child offered a place lived is published by each council in its own form.
