/**
 * The shortlist: up to four hex cells the user is weighing up, by their ids. It says where someone
 * may live, so it stays in this browser's storage and never goes in a link (D08), as the user's
 * places do.
 */

/** Where the browser keeps the shortlist. */
export const SHORTLIST_KEY = "atlas.shortlist.v1";

/** How many places the shortlist holds: as many as the comparison shows side by side. */
export const MAX_SHORTLIST = 4;

/** The part of `Storage` that the shortlist uses, so that tests can stand in for it. */
interface Store {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
}

const CELL = /^[0-9a-f]{15}$/;

/** The shortlist kept in this browser, or none. What is not a hex cell id is dropped, not an error. */
export function loadShortlist(store: Store | null): string[] {
  try {
    const parsed: unknown = JSON.parse(store?.getItem(SHORTLIST_KEY) ?? "[]");
    if (!Array.isArray(parsed)) return [];
    const cells = parsed.filter(
      (c): c is string => typeof c === "string" && CELL.test(c),
    );
    return [...new Set(cells)].slice(0, MAX_SHORTLIST);
  } catch {
    return [];
  }
}

/** Keeps the shortlist in this browser. Nothing is sent anywhere. */
export function saveShortlist(
  cells: readonly string[],
  store: Store | null,
): void {
  try {
    store?.setItem(SHORTLIST_KEY, JSON.stringify(cells));
  } catch {
    // Storage can be full or blocked: the shortlist lasts until the page closes.
  }
}

/** The shortlist without `cell` if it is on it, or with it at the end while there is room. */
export function toggled(cells: readonly string[], cell: string): string[] {
  if (cells.includes(cell)) return cells.filter((c) => c !== cell);
  return cells.length < MAX_SHORTLIST ? [...cells, cell] : [...cells];
}
