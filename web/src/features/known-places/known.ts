import { type Bundle, fewHomes } from "../../data/bundle";
import { rankOf } from "../../scoring/explain";
import { FAILED, UNCHECKED } from "../../scoring/region";

/**
 * How a hex cell stands: scored and ranked; scored but not ranked, because it fails a hard limit
 * ("left-out") or there is no data to check one ("unchecked"); with no data for the factors that
 * count; or with too few homes to be scored (D22).
 */
export type KnownPlaceStatus =
  | "scored"
  | "unchecked"
  | "left-out"
  | "no-data"
  | "few-homes";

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
      : excluded[index] === FAILED
        ? "left-out"
        : excluded[index] === UNCHECKED
          ? "unchecked"
          : "scored";
  return {
    score: status === "no-data" || status === "few-homes" ? null : score,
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
  unchecked: 1,
  "left-out": 2,
  "no-data": 3,
  "few-homes": 4,
};

/**
 * The manifest's known places with their scores under the user's preferences, best first: the
 * ranked places by score, then those with no data to check a hard limit, then those that fail one, then those with no score. A place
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
