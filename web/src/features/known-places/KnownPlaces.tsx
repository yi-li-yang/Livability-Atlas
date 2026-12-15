import type { KnownPlaceRow } from "./known";

const wholeNumber = new Intl.NumberFormat("en-GB");

/** What a place with no rank shows in place of its score. */
const NO_RANK: Record<
  Exclude<KnownPlaceRow["status"], "scored">,
  { label: string; title: string }
> = {
  "left-out": {
    label: "Left out",
    title: "Fails one of your hard limits, so it is not ranked",
  },
  "no-data": {
    label: "No data",
    title: "There is no data here for the factors you count",
  },
  "few-homes": {
    label: "Few homes",
    title: "Few or no homes in this hex cell, so it has no score",
  },
};

/**
 * Places most people have heard of, with their scores and ranks under the user's own preferences,
 * best first: a list that opens from a link, so a newcomer can check the map against places they
 * know. Choosing one takes the map to it and opens its reasons.
 */
export function KnownPlaces({
  rows,
  total,
  onChoose,
}: {
  rows: KnownPlaceRow[];
  /** How many hex cells are ranked, the last rank. */
  total: number;
  onChoose: (row: KnownPlaceRow) => void;
}) {
  if (rows.length === 0) return null;
  return (
    <details className="mb-3 text-sm" data-testid="known-places">
      <summary className="cursor-pointer underline">
        Places you may know
      </summary>
      <p className="mt-1 text-xs text-muted">
        A score out of 100 at the centre of each, and its rank among{" "}
        {wholeNumber.format(total)} hex cells, by your settings.
      </p>
      <ol className="mt-1 space-y-1">
        {rows.map((row) => (
          <li key={row.name} className="flex justify-between gap-2">
            <button
              type="button"
              className="text-left underline"
              onClick={() => onChoose(row)}
            >
              {row.name}
            </button>
            {row.status === "scored" ? (
              <span className="flex shrink-0 gap-2">
                <span className="text-muted">
                  <span className="sr-only">rank </span>
                  <span aria-hidden="true">#</span>
                  {wholeNumber.format(row.rank ?? 0)}
                </span>
                <span className="w-6 text-right font-mono tabular-nums">
                  {Math.round(row.score ?? 0)}
                </span>
              </span>
            ) : (
              <span
                className="shrink-0 text-muted"
                title={NO_RANK[row.status].title}
              >
                {NO_RANK[row.status].label}
              </span>
            )}
          </li>
        ))}
      </ol>
    </details>
  );
}
