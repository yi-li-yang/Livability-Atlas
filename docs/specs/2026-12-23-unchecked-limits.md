# A hard limit that cannot be checked

Status: built on 2026-12-23.

## The problem

A hard limit kept a hex cell that had no data for it, and only an opened cell said so. With the price of a house limited to £600,000 and "Everything, equally", the 50 best hex cells all had no house price: the list offered places that nobody knew to meet the limit, in place of places that did.

## The rule

A hard limit is a must-have. A place that is not known to meet it must not be offered as one that does. So a hex cell counts only if it is known to meet every limit; one that fails a limit and one that could not be checked are both left out of the rank, the top neighbourhoods, their stability, the spread and "Rank in London".

The old rule was in [scoring.md](../methodology/scoring.md#6-hard-limits) with no reason given, so both engines and the golden case `hard-limit-could-not-check` change with it: `excluded` is true for any result but `pass`.

The cost is that some places that would meet the limit are not ranked, because the data are thin there. The app therefore says how many, so that the user can loosen or remove the limit.

## What the user sees

- **Map:** both are grey, since grey means "not ranked". One without data has a dot in its middle. A second colour was tried on paper first: under simulated colour blindness, every one tried came close to a score's colour or to the grey. A shape has no such problem.
- **Legend:** "Left out by your hard limits: n of N" and "No data to check: n of N", each with its key and only when it is not 0. A cell that fails one limit and lacks data for another is in the first.
- **Beside each limit:** "No data to check: n hex cells", for that limit alone.
- **An opened cell, the quick look, "Places you may know" and the shortlist** name the two apart. All keep the score, for reference, and give no rank.

## The legend and the preferences

With two keys more, the legend grew under a desktop's preferences panel, whose height was a fixed guess at the legend's. Both now stand in one column, so the preferences give way by as much as the legend takes.

## Out of reach is not unknown

A cell with no way to a station, or to a place of the user's, had no travel time, so "at most 45 minutes" said "No data to check" where the answer is known to be no. Such a travel time is now infinite in the app (`OUT_OF_REACH`), so it fails like any time that is too long, with no special case in the limits. The travel files hold no station within 40 minutes for all 35 of London's cells with homes that have no travel time, so the app reads an empty travel time in a bundle this way. The travel factor's own score is as it was: no curve scores an infinite value.

## When nothing is left

Where the limits leave no neighbourhood to list, the panel says so in place of the list, with how many cells have no data to check, and that loosening a limit may help.

## The form

The form refused "450,000" and "£450,000" with a dead button and no reason. It now reads a number as people write it: a pound sign, a comma or a space between groups of three digits, and "450k". It does not guess at what can be read in two ways ("450.000", "4,5", "1500 2000", "500 m"), nor take a number below 0 for a measure that has none, and says what to type instead.

## Left as it is

A limit that the form could not have made, such as one on a choice in an edited link, or on a measure that the bundle no longer has, is dropped when the profile is read (`pruneProfile`, `canLimit`). The app drops the other unknown parts of a link in the same silence, and has no place yet to say so.
