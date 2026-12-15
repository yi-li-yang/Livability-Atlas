# "Copy link": plan

Spec: [2026-12-15-share-link.md](../specs/2026-12-15-share-link.md). Branch: `feat/share-link`.

1. **The link's text (test first).** `web/src/features/share/link.ts` exports `encodeSeen(seen: Seen): string` and `decodeSeen(fragment: string): Seen`, where `Seen = { cell: string | null; view: string | null }`, and `linkText(profileText: string, seen: Seen): string`, which joins them with `&`. `link.test.ts`: a cell must be an H3 id (15 lower-case hex digits) and a view an id (`[a-z0-9][a-z0-9-]*`), or it is left out; empty parts write nothing; `decodeSeen` reads a fragment that also holds the profile's parts; `decodeProfile` still reads the profile from a fragment that has `cell` and `view`.
2. **The app.** `App` writes `linkText(encodeProfile(profile), { cell, view })` to the address whenever the profile, the open cell or the view changes. Once the bundle has loaded it reads `decodeSeen(location.hash)` once: a known cell is selected and focused; a view among `viewOptions` is set.
3. **The button.** `web/src/features/share/CopyLink.tsx`: "Copy link", then "Link copied" (`role="status"`), or "Copy the address from the address bar" where `navigator.clipboard.writeText` fails.
4. **End to end** (`e2e/profile.spec.ts`): clicking a hex cell adds `cell=` to the address; a fresh browser that opens it shows that cell's reasons; a link with `view=` shows that measure on the map; "Copy link" puts the address on the clipboard and says "Link copied"; a link with a malformed `cell` opens the app with no reasons and no error.
5. **Docs:** the backlog's shareable-URL line, the glossary if needed, the progress log.

Check: lint, types, unit tests, build, the e2e tests; then a code review and a pull request.
