import { useState } from "react";
import type { ComparedPlace, Comparison } from "./compare";

const wholeNumber = new Intl.NumberFormat("en-GB");

/** What a place with no score shows in its place. */
const NO_SCORE = {
  "few-homes": "Few homes",
  "no-data": "No data",
} as const;

/** The index of the highest of `values`, or null where none is a number. */
function highest(values: readonly (number | null)[]): number | null {
  return values.reduce<number | null>(
    (top, value, i) =>
      value !== null && (top === null || value > (values[top] ?? -1)) ? i : top,
    null,
  );
}

/**
 * "Your shortlist": the places the user has shortlisted, side by side, by their own settings: the
 * livability score, the rank and each counted factor's score, the best of each row in bold. Choosing
 * a place's name takes the map there; "Remove" takes it off. It shows only when the shortlist has a
 * place, and stays in this browser (D08).
 */
export function Shortlist({
  table,
  onChoose,
  onRemove,
}: {
  table: Comparison;
  onChoose: (place: ComparedPlace) => void;
  onRemove: (place: ComparedPlace) => void;
}) {
  const [open, setOpen] = useState(true);
  const { columns, rows } = table;
  if (columns.length === 0) return null;
  const scores = columns.map((c) => c.standing.score);
  const bestScore = highest(
    columns.map((c) =>
      c.standing.status === "scored" ? c.standing.score : null,
    ),
  );
  const ranks = columns.map((c) =>
    c.standing.rank === null ? null : -c.standing.rank,
  );
  const bestRank = highest(ranks);
  const strong = (yes: boolean) => (yes ? "font-semibold text-ink" : "");
  return (
    <details
      className="mb-3 text-sm"
      data-testid="shortlist"
      open={open}
      onToggle={(event) => setOpen(event.currentTarget.open)}
    >
      <summary className="cursor-pointer underline">
        Your shortlist ({columns.length})
      </summary>
      <table className="mt-2 w-full table-fixed text-xs">
        <thead>
          <tr>
            <td className="w-24" />
            {columns.map((place) => (
              <th
                key={place.cell}
                scope="col"
                className="break-words px-1 text-left align-bottom font-normal"
              >
                <button
                  type="button"
                  className="text-left underline"
                  title={
                    place.area ? `${place.name}, ${place.area}` : place.name
                  }
                  onClick={() => onChoose(place)}
                >
                  {place.name}
                </button>
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="tabular-nums">
          <tr className="border-t border-rule">
            <th scope="row" className="py-1 text-left font-normal">
              Livability score
            </th>
            {columns.map((place, i) => (
              <td
                key={place.cell}
                className={`px-1 font-mono ${strong(i === bestScore)}`}
              >
                {place.standing.status === "few-homes" ||
                place.standing.status === "no-data" ? (
                  <span className="font-sans text-muted">
                    {NO_SCORE[place.standing.status]}
                  </span>
                ) : (
                  Math.round(scores[i] ?? 0)
                )}
              </td>
            ))}
          </tr>
          <tr>
            <th scope="row" className="py-1 text-left font-normal">
              Rank
            </th>
            {columns.map((place, i) => (
              <td
                key={place.cell}
                className={`px-1 font-mono ${strong(i === bestRank)}`}
              >
                {place.standing.rank !== null ? (
                  `#${wholeNumber.format(place.standing.rank)}`
                ) : place.standing.status === "left-out" ? (
                  <span
                    className="font-sans text-muted"
                    title="Fails one of your hard limits, so it is not ranked"
                  >
                    Left out
                  </span>
                ) : (
                  <span className="font-sans text-muted">–</span>
                )}
              </td>
            ))}
          </tr>
          {rows.map((row, r) => (
            <tr key={row.id} className={r === 0 ? "border-t border-rule" : ""}>
              <th
                scope="row"
                className="py-1 pr-1 text-left font-normal text-muted"
              >
                {row.name}
              </th>
              {row.scores.map((score, i) => (
                <td
                  key={columns[i].cell}
                  className={`px-1 font-mono ${strong(i === row.best)}`}
                >
                  {score === null ? (
                    <span className="font-sans text-muted">–</span>
                  ) : (
                    Math.round(score)
                  )}
                </td>
              ))}
            </tr>
          ))}
          <tr>
            <td />
            {columns.map((place) => (
              <td key={place.cell} className="px-1 pt-1">
                <button
                  type="button"
                  className="text-muted underline"
                  onClick={() => onRemove(place)}
                >
                  Remove<span className="sr-only"> {place.name}</span>
                </button>
              </td>
            ))}
          </tr>
        </tbody>
      </table>
      <p className="mt-2 text-xs text-muted">
        Scores out of 100 by your settings, the best of each row in bold. The
        shortlist stays in this browser.
      </p>
    </details>
  );
}
