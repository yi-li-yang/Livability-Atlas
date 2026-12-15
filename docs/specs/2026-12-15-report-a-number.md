# "Does a number here look wrong?"

Status: approved by the owner on 2026-12-15, with the plan beside it (one of four ideas taken from a comparison with the UK Liveability Index).

## The problem

A person who knows an area may see a value that does not match it: a station that is closer than the map says, crime that looks too low. Today they have no way to tell us, and we have no way to hear it. The backlog keeps "a 'this score looks wrong' feedback button" as an idea.

## Goals, non-goals, anti-goals

- **Goal:** from the reasons for a hex cell, one link opens a short GitHub issue form that already names the hex cell, its neighbourhood and the data bundle's version, so a report can be checked without asking the reporter where they looked.
- **Non-goal:** a form inside the app, or any way to report without a GitHub account. The repo is public and the site is static; GitHub is the one place reports can go.
- **Anti-goal:** sending the user's preference profile anywhere (D08). The link opens github.com, so whatever it carries reaches GitHub before the user submits. It carries the hex cell, its neighbourhood and the bundle's version, and never the weights, limits, choices, places or the score (which depends on the weights).

## Approaches

| | What | Trade-off |
| --- | --- | --- |
| **A (chosen)** | A GitHub issue form (`.github/ISSUE_TEMPLATE/data-error.yml`) with fields the link fills in through the address | Structured reports; needs a GitHub account |
| B | A link to a blank issue with a filled-in body | No required fields, so reports may lack what was expected and why |
| C | An e-mail link | Puts an address in a public page, and the reports are not public for others to see |

## The design

- **Where:** at the foot of the reasons panel, once the reasons are open (on a phone, after "Show the reasons"), a small line: "Does a number here look wrong? Tell us on GitHub", where "Tell us on GitHub" is a link that opens in a new tab (screen readers hear that it does).
- **The form** asks for: the area (filled in: the neighbourhood and borough, and the hex cell's id), the data version (filled in), the measure that looks wrong, what the user expected and why (required), and a source they checked (optional). Its title starts "A number looks wrong:" and names the neighbourhood, or the hex cell where no neighbourhood is named. Its words say that a value can be right for its source and still surprising, and point to the measure's details in the reasons, "About the data" and the factor catalogue.
- **The link** is built by one pure function from the hex cell, its neighbourhood and the version, so it is tested without the page.
- A cell with few or no homes keeps the link: a park can have a wrong value too.

## What is left to the builder

The exact wording of the form's help text. Reports take the label `data`, created for them.
