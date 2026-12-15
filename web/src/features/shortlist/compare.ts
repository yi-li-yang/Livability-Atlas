import { type Bundle, fewHomes } from "../../data/bundle";
import { explainCell } from "../../scoring/explain";
import type { Profile } from "../../scoring/region";
import { type Standing, standingOf } from "../known-places/known";

/** One shortlisted place: a column of the comparison. */
export interface ComparedPlace {
  cell: string;
  /** The index of its hex cell in the bundle. */
  index: number;
  /** Its neighbourhood, or the hex cell's id where the bundle names none. */
  name: string;
  /** The local authority its neighbourhood is in, or null. */
  area: string | null;
  standing: Standing;
}

/** One top-level factor across the shortlisted places: a row of the comparison. */
export interface ComparedFactor {
  id: string;
  name: string;
  /** Its score out of 100 in each column, or null where that place has no data for it. */
  scores: (number | null)[];
}

export interface Comparison {
  columns: ComparedPlace[];
  rows: ComparedFactor[];
}

/**
 * The shortlisted places side by side, by the user's settings: for each, its name and standing, and
 * for each top-level factor that counts, its score in each place. A cell the bundle does not have is
 * left out. `ascending` holds the ranked scores, for `rankOf`.
 */
export function comparison(
  bundle: Bundle,
  profile: Profile,
  cells: readonly string[],
  scores: Float64Array,
  ascending: Float64Array,
  excluded: Uint8Array,
): Comparison {
  const position = new Map(bundle.cells.map((cell, i) => [cell, i]));
  const few = fewHomes(bundle);
  const places = cells.flatMap((cell) => {
    const index = position.get(cell);
    if (index === undefined) return [];
    const explanation = explainCell(bundle, profile, index);
    const { neighbourhood } = explanation;
    return [
      {
        column: {
          cell,
          index,
          name: neighbourhood?.name ?? `Hex cell ${cell}`,
          area: neighbourhood?.area || null,
          standing: standingOf(index, few, scores, ascending, excluded),
        },
        explanation,
      },
    ];
  });
  // The factors that count are the same in every cell; a cell with few homes has no scores.
  const factors = places[0]?.explanation.factors ?? [];
  const rows = factors.map((factor) => {
    const scoresOf = places.map(({ explanation }) => {
      if (explanation.fewHomes) return null;
      const line = explanation.factors.find((f) => f.id === factor.id);
      return line?.score == null ? null : line.score * 100;
    });
    return { id: factor.id, name: factor.name, scores: scoresOf };
  });
  return { columns: places.map((p) => p.column), rows };
}

/**
 * The columns that hold the best of a row, as the table shows it: the highest whole number, every
 * column that ties for it, and none where fewer than two columns have a number, since one place
 * alone is not the best of anything.
 */
export function bestColumns(values: readonly (number | null)[]): Set<number> {
  const shown = values.map((v) => (v === null ? null : Math.round(v)));
  const numbers = shown.filter((v): v is number => v !== null);
  if (numbers.length < 2) return new Set();
  const top = Math.max(...numbers);
  return new Set(shown.flatMap((v, i) => (v === top ? [i] : [])));
}
