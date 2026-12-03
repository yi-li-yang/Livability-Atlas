# A short guide on the first visit — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A newcomer gets a 4-step guide over the real page on the first visit, can skip it at any step, and can start it again from "How it works".

**Architecture:** A pure module holds the steps and the seen flag; a React component draws the card and the outline beside targets marked with `data-guide`; `App.tsx` holds the step and, on a phone, opens or shuts the preferences sheet. No new dependency.

**Tech Stack:** React 19, TypeScript (strict), Tailwind 4, Vitest, Playwright.

**Spec:** [docs/specs/2026-12-03-first-visit-guide.md](../specs/2026-12-03-first-visit-guide.md)

## Global Constraints

- Storage key `atlas.guide.v1`, value `"seen"`, in `localStorage`; set on Skip and on Done; nothing sent anywhere (D08).
- The four steps and their texts are the spec's table, kept as data; tests check structure ("1 of 4", Skip, Next, Back, Done), not wording.
- Targets: `data-guide="legend"`, `"factors"`, `"start-from"`, `"map"`.
- Non-modal dialog: focus moves to the card, Esc skips, focus returns at the end; no dimming; no motion under `prefers-reduced-motion`.
- Look and colours from DESIGN.md (the accent for the outline); British English.

## Review Focus

- A link that carries a profile on a first visit: the guide still shows, and the profile is unchanged by it. Test in Task 3.
- A storage that throws (private mode): the guide shows and closes without errors, and does not crash the app. Test in Task 1.
- A window resize or a phone rotation mid-guide: the card stays inside the window. Test in Task 3 (resize and check the card's box).
- On a phone with a cell's reasons open, step 2: the reasons close and the sheet opens. Test in Task 3.
- "How it works" pressed while the guide is open: it restarts at step 1, not a second guide. Test in Task 2.

---

### Task 1: The steps and the flag

**Files:** Create `web/src/features/guide/guide.ts`, `web/src/features/guide/guide.test.ts`.

**Interfaces:** Produces `GUIDE_KEY = "atlas.guide.v1"`; `type GuideStep = { target: "legend" | "factors" | "start-from" | "map"; title: string; body: string }`; `GUIDE_STEPS: readonly GuideStep[]` (4 steps, the spec's texts); `shouldShowGuide(store: Storage | null): boolean`; `markGuideSeen(store: Storage | null): void`. Both swallow storage errors (`shouldShowGuide` then returns true).

- [ ] Tests: shows with an empty store; not after `markGuideSeen`; shows and does not throw with a store whose methods throw; and with `null`; four steps in the order legend, factors, start-from, map.
- [ ] `cd web; npx vitest run src/features/guide`: FAIL; implement; PASS. Commit `feat(guide): the steps and the seen flag`.

### Task 2: The card, the outline and the wiring

**Files:** Create `web/src/features/guide/Guide.tsx`; Modify `web/src/App.tsx` (state `guideStep: number | null`, started once the bundle is ready if `shouldShowGuide`; "How it works" button in the header; `data-guide` on the legend wrapper, the factor tree's wrapper, the PresetPicker's wrapper and `<main>`; on a phone, steps 2–3 set `selected` to null and `sheet` to `"half"` and scroll the target into view, step 4 sets `sheet` to `"shut"`), `docs/glossary.md` ("How it works").

**Interfaces:** `Guide({ step, steps, phone, onNext, onBack, onSkip, onDone }: { step: number; steps: readonly GuideStep[]; phone: boolean; onNext(): void; onBack(): void; onSkip(): void; onDone(): void })`. It finds `[data-guide="<target>"]`, draws a fixed ring around its box (recomputed on resize and scroll), and places the card beside it inside the window; on a phone, at the top.

- [ ] Build it; run `just build` and `npm run lint` and `npm run types`: PASS.
- [ ] Look at it on a desktop (1280×800) and a phone (iPhone 13) with a one-off Playwright screenshot for each step; fix what overlaps. Commit `feat(guide): a short guide on the first visit`.

### Task 3: End-to-end tests

**Files:** Modify `web/playwright.config.ts` (a storage state that sets `atlas.guide.v1` for every test's origin), `web/e2e/choice.spec.ts` and `web/e2e/profile.spec.ts` (their `newContext` gets the same state); Create `web/e2e/guide.spec.ts` (clears the state).

- [ ] Tests in `guide.spec.ts`: a new visit shows "1 of 4"; Skip hides it and a reload keeps it hidden; "How it works" shows "1 of 4" again and pressing it again does not add a second card; Next, Next, Next, Done walks all four and Back returns; Esc skips; a link with `?v=2&w=transport:5` shows the guide and keeps `transport` at 5; a resize to 700×500 keeps the card inside the window; on a phone, a tapped cell's reasons close at step 2 and the sheet opens.
- [ ] `just e2e`: all PASS, the other specs unchanged. Commit `test(guide): the first visit end to end`.

### Task 4: The documents

**Files:** `docs/interface.md` (a line under Progressive disclosure), `docs/backlog.md`, `docs/codemap.md` (`web/src/features/guide/`).

- [ ] Edit; `just check`: PASS. Commit `docs: the first-visit guide`.
