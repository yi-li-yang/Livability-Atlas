# "Places you may know"

Status: approved by the owner on 2026-12-15, with the plan beside it (one of four ideas taken from a comparison with the UK Liveability Index).

## The problem

A newcomer has no quick way to judge whether the map can be trusted. The UK Liveability Index answers this with a page of well-known places and their scores, so a reader can check the method against places they know. Our QA report checks the data against known facts at named places (`datasets/cities/london/facts.py`), but those places were chosen for tests (many are parks or Heathrow, which have no score, D22), and the report is not on the site.

## Goals, non-goals, anti-goals

- **Goal:** a short list of London neighbourhoods that most people have heard of, each with its score and rank **under the user's own preferences**, so a person can see whether the places they know come out where they expect. A click takes the map there and opens the reasons.
- **Non-goal:** publishing the QA report or the known facts in the app.
- **Non-goal:** a fixed "official" ranking of these places. The scores move with the weights, as every score does.
- **Anti-goal:** places named in a way that judges them, or a list that leaves out whole parts of London. The list spans inner and outer London, north, south, east and west, and richer and poorer areas, in plain place names.

## Approaches

| | What | Trade-off |
| --- | --- | --- |
| **A (chosen)** | The list in the region file (`catalogue/regions/london.yaml`, `known_places`), carried in the bundle's manifest as names and hex cells | One home for region facts; the app reads only the bundle (web/CLAUDE.md). The live site shows the list from the next published bundle |
| B | The list in the web app's code, keyed by region | Shows at once with the live bundle, but puts region data in the app and breaks the rule that the app reads only the bundle |
| C | A static page generated from a build, with the default preferences | Fixed scores that do not answer "for me" |

## The design

- **The region file** gets `known_places`: 47 places, at least one in each of London's 33 boroughs (the City counted), each a name, a point in a residential street and the borough it is in. Each point was checked against the bundle of 2026-11-29: its hex cell has enough homes to be scored, and it is in the neighbourhood whose name holds the place's name (Soho is in "Fitzrovia West & Soho"). Covent Garden was left out: no neighbourhood bears its name.
- **The QA report** checks the list on every build, as a warning: each place in the bundle, in a hex cell with a score, in its borough and in a neighbourhood of its name. A slip in a coordinate (a lost minus sign) lands a point in the wrong borough, and a later build that gives a place too few homes shows there.
- **The build** turns each point into its hex cell at the region's resolution and writes `known_places: [{name, cell}]` in the manifest, leaving out a place whose cell the bundle does not have. A bundle without the field shows no list.
- **The app:** a "Places you may know" link under "Top neighbourhoods", opening into the list in the same style: each place with its score out of 100 and its rank in London, best first under the current preferences. A place whose cell has few homes says "Few or no homes" (the glossary's term), one with no data "No data", and one that fails a hard limit "Left out"; a note under the list says what each label present means. Choosing one moves the map to its cell and opens the reasons, as choosing a top neighbourhood does.

## What is left to the builder

The exact places beyond those named in the conversation, as long as the list keeps its spread; the wording of a short line under the list.
