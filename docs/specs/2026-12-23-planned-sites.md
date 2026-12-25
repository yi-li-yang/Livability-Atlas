# What is going to be built nearby

Status: the owner named this direction on 2026-12-23 ("read the planning applications of all London boroughs, so that the map shows what is going to be built on each street"), on the condition that a small trial shows the data are reachable, allowed and accurate.

## The problem

A person choosing a home sees a street as it is today. Whether 900 homes and five years of building work are about to arrive opposite changes the choice, and nothing on the map says so: `regeneration` looks back, at homes completed up to March 2025.

## The trial

Source: the Planning London Datahub (PLD) of the Greater London Authority (GLA), through the guest search API that `planning_datahub.py` already uses.

- **Reachable: yes.** 202,977 applications valid since 1 December 2024, from all 33 boroughs and both development corporations. On 23 December 2026, 25 boroughs had a decision from the last week or so. Behind: Bromley (nothing after October 2025, and no larger application after July 2025), Wandsworth (September 2026), Tower Hamlets and Ealing (November 2026).
- **Allowed: to query, yes; to republish scheme by scheme, not confirmed.** The API is documented for the public, but no page names a licence: data.gov.uk says "Not set". The London Datastore's terms let anyone use its data "for any purpose", but the Datahub is not on it. The live site already carries a total per hex cell from this dataset (`regeneration`), which the QA report warns about. A list of single schemes is a larger step, so it stays out of the public build (D07) until the GLA confirms or the owner decides.
- **Accurate: not as recorded, yes once checked against a second source.** Taken as recorded, schemes of 10 or more homes with permission and no completion add up to 405,000 homes, which is far too many: outline permissions, their reserved matters and their variations each repeat the same homes, and finished schemes often keep the stage "Commenced". The energy performance certificates (EPCs) of new dwellings tell which homes exist: every new home needs one, and the register runs to October 2026. New-dwelling certificates since the decision, at the scheme's site, over the homes permitted:

| Stage recorded | Decided | Schemes | Almost none built (under 10%) | Mostly built (80% or more) |
| --- | --- | --- | --- | --- |
| Completed | 2014 to 2017 | 1,695 | 9% | 84% |
| Commenced | 2014 to 2017 | 185 | 25% | 51% |
| Commenced | 2018 to 2020 | 272 | 38% | 39% |
| Commenced | 2023 on | 179 | 70% | 19% |
| Approved | 2023 on | 505 | 91% | 4% |

So the two agree where they should, and the certificates catch what the boroughs did not report.

## Goals, non-goals, anti-goals

- **Goal:** for each hex cell, the homes still to be built nearby, and which sites they are on, at what stage.
- **Goal:** each site once, with the homes that remain, not the homes ever permitted.
- **Non-goal:** small works. House extensions are most applications, say little about a street's future, and name private homes. They are never fetched.
- **Non-goal:** a forecast of what will in fact be built. A permission is not a promise; the words say "has permission", never "will be".
- **Anti-goal:** republishing the Datahub's text. A site carries facts: its name, place, stage, homes, storeys, dates and the council's reference to look up. No description, no applicant, no polygon.

## The design

**A scheme** is an application, other than a householder's, that proposes 10 or more homes or gains 1,000 m² or more of floorspace, and was decided since 2014 or is still waiting for a decision and valid within the last three years.

**A site** is what stands after joining the schemes that are about the same land: one names the other's reference (in its superseding details or its description), or they draw the same land, or they lie so close that they are one place. Its homes are the largest live permission's, never the sum over an outline and its parts. Withdrawn, refused, superseded and lapsed schemes add nothing; a permission whose lapse date has passed with no start recorded and no certificates is lapsed.

**Homes left** are the site's homes less the new-dwelling certificates at the site since its first permission. Each certificate counts for one site, the nearest. A site recorded as completed, or with 80% or more of its homes certified, is finished and drops out.

**Stage**, in plain words: *Being built* (a start is recorded, or some homes are certified), *Has permission*, *Waiting for a decision*.

**In the bundle:**

1. A measured indicator `planned-homes`, "Homes still to be built nearby": the homes left within 500 m on sites being built or with permission. It sits beside `regeneration` in Urban form and change, user-direction, and starts with fewer as better, because years of building work are the certain part. It is a total per cell, as `regeneration` is, and is public on the same footing.
2. A file of the sites, named in the manifest, for the map and the reasons. It is written only by a build that keeps datasets that may not be published (`--local-only`), through one flag in the catalogue, so that a licence turns it on with one line.

**In the app,** when the manifest names the file: a switch "What is going to be built" draws the sites on the map, sized by homes left and marked by stage; the reasons of a hex cell list the sites within 500 m, nearest first, with stage, homes, storeys where credible, and the council's reference. With no file, neither shows.

## Checks

- Known sites: at least eight that anyone can verify (among them ones that are finished, being built, permitted and waiting) come out at the right place and stage. A finished one must be absent.
- London's total of homes left is within reach of the GLA's own published pipeline figure; the report says by how much it differs and why.
- Two people who read 30 random sites against the raw records agree with the join and the stage in at least 27.

## What is left to the builder

The distance at which two schemes are one place, the site radius, the credible range of storeys, the file's format, the drawing. Choose by measurement and write the reason in the method.

## What the build taught

**What is not a scheme.** Three kinds of record state floorspace or homes and build nothing, and are left out: certificates of lawfulness (a loft conversion had 4,680 m²), temporary buildings and uses, and works such as new cladding or roof plant, whose records often hold the whole building's floorspace. A retrospective application is a finished scheme.

**Measured choices** (London, 23 December 2026; the constants are at the top of `indicators/planned_sites.py`):

| Choice | Value | Why |
| --- | --- | --- |
| Reach of a site for certificates | its radius and 60 m | In 1,803 finished schemes, 80% or more of the homes are found within 80 m at 70% to 80% of the sites under a hectare, and at 4% to 10% of points 500 m away. Larger sites need about their own radius and 60 m. |
| A scheme without a point | the place of its council's other schemes that share two rare words of its name, all within 200 m | Tried on schemes with a known point: 86% land within 100 m, 93% within 250 m. It places 40 of 174. |
| When a permission is too old | 8, 9, 9 and 12 years for up to 50, 150, 500 and more homes; 4.5 years with no homes | 99 of 100 finished schemes were finished by then (95 of 100 without homes, where no certificate can tell). |
| Homes of an estate's new plot | certificates from a year after its details were agreed | 75 of 100 schemes of 50 or more homes took 18 months or longer to reach a tenth of their certificates, so earlier ones belong to older plots. |
| A start that only certificates show | 10% of the homes and at least 5; 30% where the council records the permission as lapsed | Below that, a neighbour's homes made lapsed schemes look alive. |

**An estate is not one permission.** A finished phase keeps its own certificates, or they empty the phase still being built. An outline that is recorded as lapsed or completed is live while one of its plots is. Where no permission covers all plots, their homes are added; otherwise never.

**The file** is `planned-sites.parquet`, named in the manifest with its sources, its radius and the day the records were taken. It is part of the bundle's version.

## What the checks found

**Known sites**, against sources outside the Datahub:

| Site | Outside source | Here |
| --- | --- | --- |
| Oaklands Rise, Old Oak Common Lane (605 homes) | Built ([its architect](https://czwg.com/projects/featured-projects/oaklands-rise/)) | Absent |
| West End Gate, Edgware Road (677) | Homes finished and sold; one last building of about 50 homes ([its builder](https://www.berkeleygroup.co.uk/developments/london/marylebone/west-end-gate)) | Absent |
| Canada Water (3,778) | 265 homes of the first phase built; the next phase [paused in October 2026](https://www.constructionenquirer.com/2026/10/26/british-land-puts-brakes-on-3-6bn-london-scheme/) | Being built, 3,529 left |
| Convoys Wharf, Deptford (3,500) | [Work began in 2021](https://www.fromthemurkydepths.co.uk/2021/11/10/construction-finally-begins-at-convoys-wharf-development-in-deptford/), 10 to 15 years in three phases | Being built, 3,486 left |
| Westferry Printworks (1,358) | [Approved in August 2024](https://www.theconstructionindex.co.uk/news/view/tower-hamlets-approves-desmonds-westferry-printworks); no start reported | Has permission |
| New Bermondsey, Surrey Canal Road (3,500) | [Backed in January 2022](https://studioegretwest.com/news/new-bermondsey-receives-unanimous-planning-support-from-lewisham-council); no start reported | Has permission |
| Liverpool Street Station | [Backed by the City in February 2026](https://www.networkrailmediacentre.co.uk/news/planning-approval-for-network-rails-transformation-of-britains-busiest-station); permission not confirmed as issued | Waiting for a decision |
| Beckton Riverside, phase 1 | [Backed in September 2026](https://data.london.gov.uk/download/ep94g/lnc/Beckton%20Riverside%20Phase%201%20Stage%203%20Report.pdf), subject to a legal agreement; 2,977 homes | Waiting for a decision, 2,888 homes (5,776 before communal spaces were left out) |

All eight are at the right place and stage. "Being built" cannot tell that a builder has paused, and the app says so.

## What an independent check changed

A second reader rebuilt the sites and found repeatable errors on 24 December 2026. Each was confirmed on the records before it was fixed at its cause.

| Found | Cause | Now |
| --- | --- | --- |
| 67 live schemes, 8,447 homes, had no place | The land that a record draws was never asked for | The middle of that land is the place. Nine are left (1,870 homes), with neither land nor a usable postcode |
| Beckton had twice its homes | A "Communal Space" is recorded as a unit, on 657 records and 18,271 times | It never counts, unless it is the only type |
| Estates cut or lost | Forms of reference of Havering, Waltham Forest, Brent, Ealing and others were not read; details and variations typed as a permission; an estate's old certificates filled its newest phase; plots of an old outline were merged | Each is read; a new permission that stands by itself keeps its own homes; plots that share no land are sites of their own |
| "No homes" where homes are planned | The record holds no number, or says 1 for a whole estate | The description's number where it gives one, which agrees within 5% on 91 of 100 records that hold both; else "number of homes not recorded" |
| One place counted twice | Points of one site 124 m apart | Schemes whose drawn land is mostly the same are one site. Middlesex Business Centre and Quayside Quarter share no land and are two |
| Neighbours on a high street joined, which hid 25 sites, 55 Bishopsgate among them | A street's name was taken for a site's | Two names with different house numbers are two places |
| Buildings that opened years ago "being built", such as the Royal College of Art in Battersea | A newer permission beside them kept them alive | A permission that is too old gives way to a newer one that stands by itself |
| Private houses in the list, against the non-goal above | A large house gains over 1,000 m² | One or two homes and no other use are left out |

**What each type of unit counts as.** A home has its own front door: houses, flats, studios and live-work units. Student accommodation and cluster flats are student rooms; co-living units and houses in multiple occupation are shared rooms. A unit without a type is a home, unless the description speaks only of rooms: at Canada Water student accommodation is one use in a list of many, and its 3,343 units without a type are homes. A unit of the type "Other" beside typed homes is the room that the description speaks of. Serviced and short-stay flats are a hotel, not homes.

**Rooms in the total.** They count at the [London Plan](https://www.london.gov.uk/programmes-strategies/planning/london-plan/london-plan-2021/chapter-4-housing)'s ratios (paragraph 4.1.9): 2.5 student rooms or 1.8 shared rooms to a home. The factor stands for building work and for people to come. Without rooms, a cell beside a student tower would say 0; with each as a home, it would say too much. The list shows homes and rooms apart.

**Old records.** A council with no larger application received or decided in the 183 days before the records were taken is out of date. Its cells have no value, not 0, and the app says there when the records end. So have the cells outside it whose 500 m reach into it: 198 of them, of which 158 had said 0. A 0 there means only that nobody told the Datahub, and a larger number may leave a site out, so neither is shown as a fact. The app names the council there too. On 24 December 2026 this was Bromley. The two development corporations are also behind, the London Legacy one since November 2024, when it gave its powers back; they have no area of their own in the bundle, so their land carries no notice.

**A permission that ran out.** One that passed its last day within the last year, and that its council still records as approved, is listed in the reasons as "Permission ran out in December 2026, and no start is on record". The council may be late, or the owner may renew. It is not on the map and not in the total.

**London's total.** 231,100 homes and 32,200 rooms are left on sites being built (163,200 homes) or with permission (67,900): 245,100 homes, counted as the London Plan does. A further 53,000 homes and 20,100 rooms are asked for, some of them on land that has permission for others: Barking Riverside alone asks for 13,000 where 9,900 are allowed. The GLA's [Annual Monitoring Report 21](https://data.london.gov.uk/download/2rjko/9kv/AMR%2021%20January%202026.pdf) (paragraph 1.1.5) counts 347,111 homes with permission and not completed at the end of March 2024, about 220,000 of them started. The sites here hold 308,300 homes and rooms in all, and certificates take off 45,000 that stand already, which a council may not have reported. A further 12,700 are on permissions past their last day, and 9,100 on ones too old to believe. What is left is not measured: schemes under 10 homes, which are not here; the ratio for rooms; and almost three years between the two dates.

**Random sites read against the raw records.** Five samples of 30 or 40 led to fixes. The last 40, drawn after the last fix and not acted on, had two wrong in join or stage and four wrong in homes:

- 19-23 Harper Road: a started hotel with 20 homes is shown, and not the later permission for student rooms that takes its place. The record of the later one does not count its rooms.
- 64 Battersea Rise: "being built" may rest on a neighbour's certificates.
- Hatton House: "number of homes not recorded" at a teaching building that replaces student rooms.
- Resco House and 2B Rathmore Road: the record has 60 and 2 more homes than the latest description.

82 Margaret Street, and others in earlier samples, show the floorspace of the whole building where only a part is new. One reader read them all, against the record and not the street.

**Known schemes that are missing.** The Datahub holds no usable record of Bishopsgate Goodsyard (only amendments and details), or Lewisham Shopping Centre, Kew Retail Park's homes and Thamesmead Waterfront (only opinions or other uses). The Stag Brewery's application is older than three years. High Road West, Alton Estate, Ruby Triangle and the Whitgift Centre are recorded as lapsed.

**A second check, on 24 December 2026,** found six more faults:

- *Finished plots of an older permission filled a new one.* 449 homes at Springfield Hospital had vanished. A finished plot now counts only towards a permission that was agreed before it or that it names. Five other sites have more homes left: Barking Reach, Acton Gardens, Great West Road, Commerce Road and 90 Monier Road.
- *Records with nothing but a description were not fetched.* Edgware's town centre, approved on 21 December 2026, holds no number and no floorspace, and its description gives 3,365 homes and 463 rooms. A second query now asks for full and outline applications that speak of homes and hold neither, about 40 pages of 250, and keeps the 340 whose description counts 10 homes or more. 37 sites came from them. A description that gives two numbers of homes, such as Bridge Close in Romford, is listed as "number of homes not recorded". Records that say neither their type nor, in their reference, that they are full or outline applications are still not asked for.
- *A larger plan was hidden behind the permission on its land,* as 532 rooms behind 120 homes at 5 St George's House. A newer application of another size is now listed beside the permission, as waiting (about 33 sites). Like all that wait, it is not in the total.
- Canada Water, hotels' flats and the cells beside Bromley are described above.

**Known limits.** Aylesbury phase 2B (614 homes) lies inside the outline of 2015, and may be counted in both. Greenwich Peninsula's two outlines join into the larger, so its total is too low. A record that lists each home twice is corrected only from 50 homes. Where a finished neighbour has homes to spare, its certificates may show a lapsed permission as begun, as at Crown Honda in Colindale. Two sites of one street name can still join, which hides one from the list: 63 homes at 1 Station Road in Barnet show as Kingmaker House, and 29 flats at Harvist Under Fives in Islington do not show. A description that gives the homes of each block is read by its first number: 30 Russell Hill in Croydon shows 18 homes and has 24, and waits for a decision.

**A third check, of the joined branches,** read all 37 sites that the second query had added: 4 were wrong, and none of 18 others that had changed. Two causes touched the public total and are fixed: a plan recorded as "Not Required" that its maker had withdrawn (187 Ewell Road in Kingston, 59 homes), and a permission that ran out but was larger than the one that took its place (the London Chest Hospital, 291 homes for 274). A permission that ran out now gives way to a newer one of about as many homes. Of 2,178 sites, those two rules change five and nothing else. The other two causes are under the known limits.

**What is public.** On the full local build of 24 December 2026, the release step refused to publish the bundle ("holds ... gla-planning-schemes ..., which may not be published"). With the same catalogue, a public build makes no file of sites. It keeps `planned-homes`, one total for each hex cell. Where one site alone is near, that total is its homes left; no name, reference or place comes with it. The manifest's list of old records is part of the file of sites, so it is not public either.
