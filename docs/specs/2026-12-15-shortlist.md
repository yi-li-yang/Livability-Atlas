# A shortlist, compared side by side

Status: approved by the owner on 2026-12-15, with the plan beside it (one of four ideas taken from a comparison with the UK Liveability Index).

## The problem

A person choosing where to live ends with a few candidates. Today they can look at one hex cell's reasons at a time, and must remember the others' numbers. The backlog has long held "side-by-side comparison of two hex cells or neighbourhoods".

## Goals, non-goals, anti-goals

- **Goal:** keep up to four places on a shortlist and see them side by side: the livability score, the rank, and each counted factor's score, all by the user's own settings, so they change when the settings do.
- **Goal:** any hex cell can go on it, from the map, the top neighbourhoods or "Places you may know", through its reasons.
- **Non-goal:** comparing neighbourhoods as wholes, or more than four places.
- **Anti-goal:** the shortlist leaving the browser. It says where someone may live, so it stays in this browser's storage and never goes in the link (D08), as the user's places do.

## Approaches

| | What | Trade-off |
| --- | --- | --- |
| **A (chosen)** | "Add to shortlist" in the reasons; the comparison as a table under "Places you may know" | One way in for every place; the table sits with the other lists |
| B | A shortlist in the link, so it can be shared | Shares where someone may live (D08) |
| C | A separate comparison page | More to build and to find, for at most four places |

## The design

- **Storage:** the hex cell ids, at most four, in this browser (`atlas.shortlist.v1`). A cell that the bundle does not have is left out without an error.
- **The reasons:** a button under the place's name: "Add to shortlist", or "Remove from shortlist" when it is on it. With four on it, the button is off and says the shortlist is full.
- **The comparison:** "Your shortlist (n)", open at first, under "Places you may know", shown only when the shortlist has a place. A table with a column for each place (its neighbourhood's name, which takes the map there and opens its reasons, and "Remove") and these rows: the livability score, the rank, then each top-level factor that counts, with its score out of 100. The best in each row is in bold. A place with few homes, with no data or left out by a hard limit says so where its score or rank would be.

## What is left to the builder

The exact layout of the table in the narrow panel.
