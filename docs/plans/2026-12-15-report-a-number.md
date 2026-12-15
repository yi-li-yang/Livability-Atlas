# "Does a number here look wrong?": plan

Spec: [2026-12-15-report-a-number.md](../specs/2026-12-15-report-a-number.md). Branch: `feat/report-a-number`.

1. **The issue form.** Add `.github/ISSUE_TEMPLATE/data-error.yml` with the fields `area`, `version`, `measure`, `expected` (required) and `source`, and `config.yml` that keeps blank issues open.
2. **The link (test first).** `web/src/features/report/report.ts` exports `REPOSITORY` and `reportUrl(report: { cell: string; neighbourhood: Neighbourhood | null; version: string }): string`. `report.test.ts` checks that the address opens `issues/new` with `template=data-error.yml`, fills `area` with "Soho, Westminster (hex cell 89…)" and `version`, sets the title, falls back to the hex cell where no neighbourhood is named, and carries nothing else.
3. **The panel.** `WhyPanel` takes an optional `report` (the address) and shows the line at its foot when the reasons are open. `App` passes `reportUrl` for the selected cell, with the manifest's version.
4. **End to end.** In `e2e/explain.spec.ts`, after a click on a hex cell, the link "Tell us" points to the form with the cell's id and opens in a new tab.
5. **Docs.** Backlog (the feedback button: shipped in part), glossary if a new term appears, progress log.

Check: `npm run lint`, `npm run types`, `npm test`, `npm run build`, the e2e tests; then a code review and a pull request.
