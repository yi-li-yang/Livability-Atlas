# A shortlist, compared side by side: plan

Spec: [2026-12-15-shortlist.md](../specs/2026-12-15-shortlist.md). Branch: `feat/shortlist`, on `feat/known-places`.

1. **Storage (test first).** `web/src/features/shortlist/shortlist.ts`: `SHORTLIST_KEY = "atlas.shortlist.v1"`, `MAX_SHORTLIST = 4`, `loadShortlist(store): string[]` (keeps only H3 ids, at most four, no repeats), `saveShortlist(list, store)`, `toggled(list, cell): string[]` (adds while there is room, else removes). Tests in `shortlist.test.ts`.
2. **The standing of a cell.** Move the score, rank and status of one cell out of `known-places/known.ts` into an exported `standingOf(index, few, scores, ascending, excluded)`, so the shortlist uses the same rules.
3. **The comparison (test first).** `compare.ts`: `comparison(bundle, profile, cells, scores, ascending, excluded)` returns the columns (index, name, standing) and the factor rows (id, name, a score out of 100 or null for each column, and which column is best). Tests in `compare.test.ts`.
4. **The interface.** `Shortlist.tsx` (the table); a `shortlist` prop on `WhyPanel` (on it, full, toggle); the state in `App.tsx`, saved on change.
5. **End to end** (`e2e/shortlist.spec.ts`): add two places from their reasons, see both in the table with scores, ranks and factors; a reload keeps them; the link holds none; "Remove" takes one off; a fifth cannot be added.
6. **Docs:** glossary ("Shortlist"), backlog, code map, progress log.
