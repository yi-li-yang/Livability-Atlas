import { type ReactNode, useState } from "react";
import { bestColumns, type ComparedPlace, type Comparison } from "./compare";

const wholeNumber = new Intl.NumberFormat("en-GB");

/** What a place with no score shows in its place. */
const NO_SCORE = {
  "few-homes": "Few or no homes",
  "no-data": "No data",
} as const;

/** A cell of the table: in bold where it is the best of its row, which a screen reader is told. */
function Cell({ best, children }: { best: boolean; children: ReactNode }) {
  return (
    <td
      className={`px-0.5 py-0.5 font-mono ${best ? "font-semibold text-ink" : ""}`}
    >
      {children}
      {best && <span className="sr-only"> (best)</span>}
    </td>
  );
}

const Muted = ({ children }: { children: ReactNode }) => (
  <span className="font-sans text-muted">{children}</span>
);

/**
 * "Your shortlist": the places the user has shortlisted, side by side, by their own settings: the
 * livability score, the rank and each counted factor's score, the best of each row in bold. The
 * places are listed by number above the table, whose narrow columns carry the numbers; choosing a
 * name takes the map there, and "Remove" takes it off. It shows only when the shortlist has a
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
  const bestScore = bestColumns(columns.map((c) => c.standing.score));
  const bestRank = bestColumns(
    columns.map((c) => (c.standing.rank === null ? null : -c.standing.rank)),
  );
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
      <ol className="mt-1 space-y-1 text-xs">
        {columns.map((place, i) => (
          <li key={place.cell} className="flex justify-between gap-2">
            <span>
              <span className="mr-1 font-mono text-muted">{i + 1}</span>
              <button
                type="button"
                className="text-left underline"
                onClick={() => onChoose(place)}
              >
                {place.name}
              </button>
              {place.area && <span className="text-muted">, {place.area}</span>}
            </span>
            <button
              type="button"
              className="shrink-0 text-muted underline"
              onClick={() => onRemove(place)}
            >
              Remove
              <span className="sr-only">
                {" "}
                {i + 1} {place.name}
              </span>
            </button>
          </li>
        ))}
      </ol>
      <table className="mt-2 w-full table-fixed text-xs tabular-nums">
        <thead>
          <tr>
            <td className="w-[5.5rem]" />
            {columns.map((place, i) => (
              <th
                key={place.cell}
                scope="col"
                className="px-0.5 text-left font-mono font-normal text-muted"
              >
                {i + 1}
                <span className="sr-only"> {place.name}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          <tr className="border-t border-rule">
            <th scope="row" className="py-0.5 text-left font-normal">
              Livability score
            </th>
            {columns.map((place, i) => (
              <Cell key={place.cell} best={bestScore.has(i)}>
                {place.standing.status === "few-homes" ||
                place.standing.status === "no-data" ? (
                  <Muted>{NO_SCORE[place.standing.status]}</Muted>
                ) : (
                  Math.round(place.standing.score ?? 0)
                )}
              </Cell>
            ))}
          </tr>
          <tr>
            <th scope="row" className="py-0.5 text-left font-normal">
              Rank
            </th>
            {columns.map((place, i) => (
              <Cell key={place.cell} best={bestRank.has(i)}>
                {place.standing.rank !== null ? (
                  wholeNumber.format(place.standing.rank)
                ) : place.standing.status === "left-out" ? (
                  <Muted>Left out</Muted>
                ) : place.standing.status === "unchecked" ? (
                  <Muted>No data to check</Muted>
                ) : (
                  <Muted>–</Muted>
                )}
              </Cell>
            ))}
          </tr>
          {rows.map((row, r) => {
            const best = bestColumns(row.scores);
            return (
              <tr
                key={row.id}
                className={r === 0 ? "border-t border-rule" : ""}
              >
                <th
                  scope="row"
                  className="py-0.5 pr-1 text-left font-normal text-muted"
                >
                  {row.name}
                </th>
                {row.scores.map((score, i) => (
                  <Cell key={columns[i].cell} best={best.has(i)}>
                    {score === null ? <Muted>–</Muted> : Math.round(score)}
                  </Cell>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="mt-2 text-xs text-muted">
        Scores out of 100 by your settings, the best of each row in bold.
        {columns.some((c) => c.standing.status === "left-out") &&
          " Left out: it fails one of your hard limits, so it is not ranked."}
        {columns.some((c) => c.standing.status === "unchecked") &&
          " No data to check: there is no data there for one of your hard limits, so it may not meet it, and it is not ranked."}{" "}
        The shortlist stays in this browser.
      </p>
    </details>
  );
}
