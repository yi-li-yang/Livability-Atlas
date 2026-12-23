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
