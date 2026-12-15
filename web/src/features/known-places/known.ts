import { type Bundle, fewHomes } from "../../data/bundle";
import { rankOf } from "../../scoring/explain";

/**
 * How a hex cell stands: scored and ranked, left out by a hard limit (scored, not ranked), with no
 * data for the factors that count, or with too few homes to be scored (D22).
 */
export type KnownPlaceStatus = "scored" | "left-out" | "no-data" | "few-homes";

/** A hex cell's score and rank by the user's settings, and why it has none where it has none. */
export interface Standing {
  /** From 0 to 100, or null where it has none. */
  score: number | null;
  /** Its rank among the region's ranked cells, 1 for the best, or null where it is not ranked. */
  rank: number | null;
  status: KnownPlaceStatus;
}

/**
 * The standing of the cell at `index`. `few` marks the cells with few homes (`fewHomes`), and
 * `ascending` holds the ranked scores, for `rankOf`.
 */
export function standingOf(
  index: number,
  few: Uint8Array,
  scores: Float64Array,
  ascending: Float64Array,
  excluded: Uint8Array,
): Standing {
  const score = scores[index];
  const status: KnownPlaceStatus = few[index]
    ? "few-homes"
    : Number.isNaN(score)
      ? "no-data"
      : excluded[index]
        ? "left-out"
        : "scored";
  return {
    score: status === "scored" || status === "left-out" ? score : null,
    rank: status === "scored" ? rankOf(ascending, score) : null,
    status,
  };
}

/** A place most people know, as "Places you may know" lists it. */
export interface KnownPlaceRow extends Standing {
  name: string;
  /** The index of its hex cell in the bundle. */
  index: number;
}

const ORDER: Record<KnownPlaceStatus, number> = {
  scored: 0,
  "left-out": 1,
  "no-data": 2,
  "few-homes": 3,
};

/**
 * The manifest's known places with their scores under the user's preferences, best first: the
 * ranked places by score, then those a hard limit leaves out, then those with no score. A place
 * whose cell the bundle lacks is left out. `ascending` holds the ranked scores, for `rankOf`.
 */
export function knownPlaceRows(
  bundle: Bundle,
  scores: Float64Array,
  ascending: Float64Array,
  excluded: Uint8Array,
): KnownPlaceRow[] {
  const places = bundle.manifest.known_places ?? [];
  if (places.length === 0) return [];
  const position = new Map(bundle.cells.map((cell, i) => [cell, i]));
  const few = fewHomes(bundle);
  const rows: KnownPlaceRow[] = [];
  for (const place of places) {
    const index = position.get(place.cell);
    if (index === undefined) continue;
    rows.push({
      name: place.name,
      index,
      ...standingOf(index, few, scores, ascending, excluded),
    });
  }
  // A tie keeps the region file's order, so that the list never depends on how the sort is made.
  return rows
    .map((row, order) => ({ row, order }))
    .sort(
      (a, b) =>
        ORDER[a.row.status] - ORDER[b.row.status] ||
        (b.row.score ?? 0) - (a.row.score ?? 0) ||
        a.order - b.order,
    )
    .map(({ row }) => row);
}
