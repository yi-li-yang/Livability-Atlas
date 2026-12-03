# A short guide on the first visit

Status: approaches approved by the owner on 2026-12-03 (T1, built by hand). This document waits for their approval.

## The problem

Colleagues who tried the app found the first screen complex. They did not know where to start. The page opens on the map with the "What matters to you" panel over it (on a desktop, top left; on a phone, a bar along the bottom). The panel holds Top neighbourhoods, Start from, the factor tree, How the factors combine, Your places and Hard limits. Nothing tells a newcomer what to do first.

## Goals, non-goals, anti-goals

- **Goal:** on the first visit, a newcomer learns in under a minute what the map's colours mean, where to say what matters to them, and how to see why an area scores what it does.
- **Goal:** the guide can be skipped at any step, and it does not come back once skipped or finished. A link shows it again.
- **Non-goal:** explaining every control, the scoring method or the data. Those stay behind their own layers (progressive disclosure, D17).
- **Non-goal:** a new first step that asks questions (T3; the "pick your top few" idea stays in the backlog).
- **Anti-goal:** a guide that blocks a person who knows the app, that hides the map behind a modal, that breaks keyboard use, or that sends anything anywhere (D08: the flag that it was seen stays in the browser).

## Approaches

| | What | Trade-off |
| --- | --- | --- |
| **T1 (chosen)** | A guided tour of 4 short steps. Each step outlines one real part of the page and puts a short card beside it, with "Skip" and "Next" | Points at where to start, which is what the feedback asks; must work on a desktop and a phone |
| T2 | One welcome card with three lines and "Start" and "Skip" | The simplest, but it does not show *where* things are |
| T3 | A first step that asks the user to pick the few factors that matter most | Changes the start itself (D14); the most work |

**Built by hand, no library (the agent's call).** The steps are few, and on a phone the tour must open the preferences sheet, which only the app's own state can do. A library would add a dependency for little.

## The design

### The steps

The words are a draft, for the owner to edit, so they are kept as data and the tests check the structure ("2 of 4", Skip, Next), not the wording. They use only the glossary's "In the app" terms, and they hold true whether or not the link carries a profile (grey means left out by a hard limit, so step 1 does not use it).

| # | Outlines | Card |
| --- | --- | --- |
| 1 | The legend | **The map shows how well each area fits you.** Blue-green fits best, red least. Areas left clear have few or no homes. |
| 2 | "What matters to you" (the factor tree) | **Tell it what matters to you.** Move a slider to say how much each thing matters, or count more factors from the list below. |
| 3 | Start from | **Or start from a ready-made profile,** such as a young family or a student. |
| 4 | The map | **Click an area to see why it scores what it does.** Add the places you travel to often under Your places, and travel time counts them. |

Each card says the step ("2 of 4") and has "Skip" and "Next" ("Done" on the last), and "Back" from step 2.

```text
┌──────────────────────────────┐
│ 2 of 4                       │
│ Tell it what matters to you. │
│ A few essentials count at …  │
│ [Skip]          [Back][Next] │
└──────────────────────────────┘
```

### How it behaves

- **When it shows:** once the map data has loaded, on a visit with no flag in the browser's storage, whether or not the link carries a profile.
- **The flag:** `atlas.guide.v1` in `localStorage`, set when the user skips or finishes. A later change to the steps can bump the version to show it again.
- **Showing it again:** a small "How it works" button in the header starts the guide from step 1.
- **The outline:** the step's target gets a ring in the accent colour (DESIGN.md), and the rest of the page stays visible and is not dimmed, so the map is never hidden. The card sits beside the target and stays inside the window.
- **On a phone:** the cards sit at the top of the screen, clear of the bottom sheet. Steps 2 and 3 open the sheet to "half" and scroll it to the target. If the reasons for a cell are open, which hides the sheet, these steps close them first (the agent's call: the guide is short, and the cell is one tap away again). Step 4 shuts the sheet, so the map is in sight, and the guide leaves it shut when it ends.
- **Keyboard and screen readers:** the card is a non-modal dialog labelled by its heading, focus moves to it at each step, Esc skips, and focus returns to where it was at the end. A user who prefers reduced motion gets no movement.
- **While it shows,** the page underneath still works. A click outside the card does not end the guide.

### Code

A new feature folder, `web/src/features/guide/`: the steps as data, a pure `guide.ts` (the next step, whether to show, reading and writing the flag) with unit tests, and `Guide.tsx` for the card and the outline. Targets are found by a `data-guide="…"` attribute on the legend, the factor tree, Start from and the map. `App.tsx` holds the step state and opens the sheet on a phone.

### Tests

- Unit tests for `guide.ts`: shown when there is no flag, not shown when there is one, the flag set on skip and on done, and the order of the steps.
- Playwright (`web/e2e/guide.spec.ts`), on a desktop and a phone: a new visit sees step 1; Skip hides the guide, and a reload does not bring it back; "How it works" starts it again; Next walks the four steps; on a phone step 2 opens the sheet.
- **The other e2e tests** would meet the guide on every new page. A storage state in `web/playwright.config.ts` sets the flag for every test, and the contexts that two tests open by hand set it too; `guide.spec.ts` clears it.

### Documents to change

`docs/interface.md` (the guide, a line under Progressive disclosure), `docs/glossary.md` ("How it works" in "In the app"), `docs/decisions.md` (D27's choice gains a clause: small changes that answer the feedback of users, each with the owner's go-ahead, are allowed; a dated history line; the agent's call), `docs/progress.md` "Now", `docs/backlog.md`, `docs/progress.md`. The look is checked with `/impeccable critique` against DESIGN.md before review.

## Left to the builder

- The exact placement of the card next to each target, and the look of the outline within DESIGN.md.
- Whether "How it works" sits in the header or beside the panel's heading on a phone, if the header has no room.
