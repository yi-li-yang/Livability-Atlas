# What is going to be built nearby

Status: the owner named this direction on 2026-12-23 ("read the planning applications of all London boroughs, so that the map shows what is going to be built on each street"), on the condition that a small trial shows the data are reachable, allowed and accurate.

## The problem

A person choosing a home sees a street as it is today. Whether 900 homes and five years of building work are about to arrive opposite changes the choice, and nothing on the map says so: `regeneration` looks back, at homes completed up to March 2025.

## The trial

Source: the Planning London Datahub (PLD) of the Greater London Authority (GLA), through the guest search API that `planning_datahub.py` already uses.

- **Reachable: yes.** 202,977 applications valid since 1 December 2024, from all 33 boroughs and both development corporations. On 23 December 2026, 25 boroughs had a decision from the last week or so. Behind: Bromley (nothing after October 2025), Wandsworth (September 2026), Tower Hamlets and Ealing (November 2026).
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

**A site** is what stands after joining the schemes that are about the same land: one names the other's reference (in its superseding details or its description), or they lie so close that they are one place. Its homes are the largest live permission's, never the sum over an outline and its parts. Withdrawn, refused, superseded and lapsed schemes add nothing; a permission whose lapse date has passed with no start recorded and no certificates is lapsed.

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
| Canada Water (3,778) | 265 homes of the first phase built; the next phase [paused in October 2026](https://www.constructionenquirer.com/2026/10/26/british-land-puts-brakes-on-3-6bn-london-scheme/) | Being built, 3,643 left |
| Convoys Wharf, Deptford (3,500) | [Work began in 2021](https://www.fromthemurkydepths.co.uk/2021/11/10/construction-finally-begins-at-convoys-wharf-development-in-deptford/), 10 to 15 years in three phases | Being built, 3,486 left |
| Westferry Printworks (1,358) | [Approved in August 2024](https://www.theconstructionindex.co.uk/news/view/tower-hamlets-approves-desmonds-westferry-printworks); no start reported | Has permission |
| New Bermondsey, Surrey Canal Road (3,500) | [Backed in January 2022](https://studioegretwest.com/news/new-bermondsey-receives-unanimous-planning-support-from-lewisham-council); no start reported | Has permission |
| Liverpool Street Station | [Backed by the City in February 2026](https://www.networkrailmediacentre.co.uk/news/planning-approval-for-network-rails-transformation-of-britains-busiest-station); permission not confirmed as issued | Waiting for a decision |
| Beckton Riverside, phase 1 | [Backed in September 2026](https://data.london.gov.uk/download/ep94g/lnc/Beckton%20Riverside%20Phase%201%20Stage%203%20Report.pdf), subject to a legal agreement; 2,977 homes | Waiting for a decision, but **5,776 homes**: the council's record is about double |

All eight are at the right place and stage; one has the wrong number of homes. Known misses: the Stag Brewery in Mortlake (its application is older than three years), High Road West in Tottenham and the London Museum at West Smithfield (recorded as lapsed). "Being built" cannot tell that a builder has paused.

**What is public.** On the full local build of 24 December 2026, the release step refused to publish the bundle ("holds ... gla-planning-schemes ..., which may not be published"). With the same catalogue, a public build makes no file of sites. It keeps `planned-homes`, one total for each hex cell. Where one site alone is near, that total is its homes left; no name, reference or place comes with it.

**London's total.** 251,000 homes are left on sites being built (171,700) or with permission (79,300), and 50,700 more are asked for. The GLA's [Annual Monitoring Report 21](https://data.london.gov.uk/download/2rjko/9kv/AMR%2021%20January%202026.pdf) (paragraph 1.1.5) counts 347,111 homes with permission and not completed at the end of March 2024, about 220,000 of them started. Ours is 28% lower. The reasons are known but were not measured apart: schemes under 10 homes are not here; homes with a certificate are taken off at once, theirs when a council reports them; old permissions with no sign of life are dropped; an outline and its parts count once; and ours is almost three years later. About 5,500 homes are on schemes with no place, and are left out.

**Random sites read against the raw records.** One reader read three samples of 30, each drawn after the faults of the one before were fixed: 29, 29 and 30 were right on join and stage. In the last, one site had the wrong number of homes (2 Trafalgar Way: an older permission for 395 homes is recorded as started beside the later one for 80 that took its place). The spec asks for two people; a second reader has not done it. This checks against the record, not against the street.

**The homes a description states** agree with the recorded number at 709 of 867 sites that state one. Most of the others state one part only, or the council counts shared-living and student rooms as homes. A few records hold exactly twice the homes, as Beckton does. They are not corrected.
