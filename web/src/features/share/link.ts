/**
 * What the link carries besides the profile: the hex cell whose reasons are open and what the map
 * shows in place of the livability score (docs/specs/2026-12-15-share-link.md). The profile's own
 * parts are written by `profile/storage.ts`; these two follow them in the URL's fragment.
 */

/** What the person is looking at: the open hex cell and the map's view, each null where none. */
export interface Seen {
  cell: string | null;
  view: string | null;
}

/** An H3 cell id as the bundle holds it: 15 lower-case hexadecimal digits. */
const CELL = /^[0-9a-f]{15}$/;
const ID = /^[a-z0-9][a-z0-9-]*$/;

/** What is seen, as text for the URL's fragment: `cell=89195da6dabffff&view=noise`. */
export function encodeSeen({ cell, view }: Seen): string {
  const parts: string[] = [];
  if (cell !== null) parts.push(`cell=${cell}`);
  if (view !== null) parts.push(`view=${view}`);
  return parts.join("&");
}

/**
 * What a fragment says is seen. A malformed part is left out, never an error: the text comes from
 * outside, and a bad link must not break the app.
 */
export function decodeSeen(fragment: string): Seen {
  const params = new URLSearchParams(fragment.replace(/^#/, ""));
  const cell = params.get("cell");
  const view = params.get("view");
  return {
    cell: cell !== null && CELL.test(cell) ? cell : null,
    view: view !== null && ID.test(view) ? view : null,
  };
}

/** The whole fragment: the profile's text, then what is seen. */
export function linkText(profileText: string, seen: Seen): string {
  return [profileText, encodeSeen(seen)].filter(Boolean).join("&");
}
