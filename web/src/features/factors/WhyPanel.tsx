import { type ReactNode, useEffect, useState } from "react";
import { OUT_OF_REACH } from "../../data/bundle";
import type { Explanation, FactorLine } from "../../scoring/explain";
import { describeLimit } from "../limits/limits";
import { scoreToCss } from "../map/colour";
import { OnTheMap } from "../map/OnTheMap";
import { EvidenceDetails } from "./EvidenceDetails";

const wholeNumber = new Intl.NumberFormat("en-GB");
const points = (value: number): string => String(Math.round(value));

/** A number in the monospace face, so that it keeps its width as it changes (DESIGN.md). */
function Num({ children }: { children: ReactNode }) {
  return <span className="font-mono tabular-nums">{children}</span>;
}

/**
 * One bar for a factor. The track is the most the factor could add, from its share of the weight,
 * and the filled part is what it adds in this hex cell, so a short fill in a long track is a
 * factor that matters to the user and scores badly here. The fill takes its score's colour on the
 * map, red for worse and blue-green for better, so that a name such as Crime reads as good or bad.
 */
function Bar({ line, widest }: { line: FactorLine; widest: number }) {
  if (line.share === null || line.score === null) {
    return <p className="text-xs text-muted">No data here</p>;
  }
  return (
    <div
      className="h-2 bg-surface ring-1 ring-rule"
      style={{ width: `${(line.share / widest) * 100}%` }}
      aria-hidden="true"
    >
      <div
        data-testid="score-bar"
        data-score={line.score}
        className="h-full ring-1 ring-inset ring-edge/60"
        style={{
          width: `${line.score * 100}%`,
          background: scoreToCss(line.score),
        }}
      />
    </div>
  );
}

/** What a factor shows under its parts once it is open, by the factor's id. */
type Inside = Readonly<Record<string, ReactNode>>;

/**
 * One factor's row in the reasons. It draws no factor colour: beside a score bar, a factor's own
 * colour would read as a score (DESIGN.md, the One Scale Rule).
 */
function Line({
  line,
  widest,
  inside,
}: {
  line: FactorLine;
  widest: number;
  inside?: Inside;
}) {
  const opens = line.children.length > 0;
  const summary = (
    <div className="space-y-1">
      <div className="flex justify-between gap-2">
        <span className="flex items-center gap-1">
          <span
            aria-hidden="true"
            className="inline-block w-3 text-muted transition-transform group-open:rotate-90"
          >
            {opens ? "›" : ""}
          </span>
          {/* A factor that opens is underlined, as every action in the app is. */}
          <span className={opens ? "underline" : undefined}>{line.name}</span>
        </span>
        <span className="text-muted">
          {line.contribution !== null && line.share !== null ? (
            <>
              <Num>{points(line.contribution)}</Num> of{" "}
              <Num>{points(line.share * 100)}</Num> points
            </>
          ) : (
            line.score !== null && (
              <>
                <Num>{points(line.score * 100)}</Num> out of 100
              </>
            )
          )}
        </span>
      </div>
      <Bar line={line} widest={widest} />
    </div>
  );
  if (line.children.length === 0) {
    return (
      <li>
        {summary}
        {line.evidence && <EvidenceDetails evidence={line.evidence} />}
      </li>
    );
  }
  const widestInside = Math.max(
    ...line.children.map((c) => c.share ?? 0),
    Number.MIN_VALUE,
  );
  return (
    <li>
      <details className="group">
        <summary className="cursor-pointer list-none [&::-webkit-details-marker]:hidden">
          {summary}
        </summary>
        <ul className="mt-2 space-y-2 border-l border-rule pl-3">
          {line.children.map((child) => (
            <Line
              key={child.id}
              line={child}
              widest={widestInside}
              inside={inside}
            />
          ))}
        </ul>
        {inside?.[line.id]}
      </details>
    </li>
  );
}

/** Why a hex cell has its score: what each factor adds, with each factor opening into its parts. */
export function WhyPanel({
  explanation,
  rank,
  total,
  onMap,
  places = [],
  report,
  shortlist,
  planned,
  inside,
  phone = false,
  onClose,
}: {
  explanation: Explanation;
  rank: number | null;
  total: number;
  /** What the map shows in place of the livability score, and the cell's score on it. */
  onMap?: {
    name: string;
    score: number | null;
    value?: string | null;
  } | null;
  /** The estimated minutes from this cell to each of the user's own places. */
  places?: readonly { name: string; minutes: number }[];
  /** The address of the form to report a number that looks wrong here. */
  report?: string;
  /** Whether this hex cell is on the shortlist, whether the shortlist is full, and the button. */
  shortlist?: { on: boolean; full: boolean; onToggle: () => void };
  /** What is going to be built near this hex cell, where the bundle has the sites. */
  planned?: ReactNode;
  /**
   * What is behind a factor's numbers here, such as the schools nearest to this hex cell. It shows
   * only inside its own factor, so nobody who does not count that factor meets it.
   */
  inside?: Inside;
  /**
   * Whether to lay it out for a phone: a sheet from the bottom, across the width, which opens as a
   * short peek (the score, the rank, the strengths and weakness) so that the cell tapped stays in
   * sight, and grows to the full reasons on "Show the reasons".
   */
  phone?: boolean;
  onClose: () => void;
}) {
  const [open, setOpen] = useState(!phone);
  useEffect(() => {
    const close = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [onClose]);

  const widest = Math.max(
    ...explanation.factors.map((f) => f.share ?? 0),
    Number.MIN_VALUE,
  );
  return (
    <aside
      aria-label="Why this score"
      data-covers-map
      className={
        phone
          ? "absolute inset-x-0 bottom-0 z-20 max-h-[70%] overflow-y-auto bg-raised p-3 landscape:max-h-[55%] text-sm shadow-float"
          : "absolute right-4 top-4 z-10 max-h-[calc(100%-9rem)] w-80 max-w-[calc(100%-2rem)] overflow-y-auto bg-raised p-3 text-sm shadow-float"
      }
    >
      <div className="flex items-start justify-between gap-2">
        <div>
          <h2 className="group-label">Why this score</h2>
          {explanation.neighbourhood && (
            <p className="text-xs text-muted">
              {explanation.neighbourhood.name}
              {explanation.neighbourhood.area &&
                `, ${explanation.neighbourhood.area}`}
            </p>
          )}
          {shortlist && (
            <button
              type="button"
              className="mt-1 text-xs underline disabled:no-underline disabled:text-muted"
              disabled={!shortlist.on && shortlist.full}
              onClick={shortlist.onToggle}
            >
              {shortlist.on
                ? "Remove from shortlist"
                : shortlist.full
                  ? "Shortlist full: remove a place first"
                  : "Add to shortlist"}
            </button>
          )}
        </div>
        <button type="button" className="underline" onClick={onClose}>
          Close
        </button>
      </div>
      {onMap && (
        <div className="mt-1">
          <OnTheMap {...onMap} />
        </div>
      )}
      {explanation.fewHomes ? (
        <p className="mt-2">
          Few or no homes here, such as in a park, at an airport or on an
          industrial estate. Scores are for places where people live, so this
          hex cell has none.
        </p>
      ) : explanation.score === null ? (
        <p className="mt-2">There is no data here for the factors you count.</p>
      ) : (
        <>
          {onMap && <p className="mt-2 text-xs text-muted">Livability score</p>}
          <p className="mt-1">
            <span className="font-mono text-[25px] font-medium leading-[1.15] tabular-nums">
              {Math.round(explanation.score)}
            </span>{" "}
            out of 100
            {rank !== null && (
              <span className="text-muted">
                , rank {wholeNumber.format(rank)} of {wholeNumber.format(total)}
              </span>
            )}
          </p>
          {/* Beside the score, so that a phone's peek never shows one with no word that it is not ranked. */}
          {explanation.leftOut && (
            <p role="note" className="mt-2 bg-surface p-2 text-xs">
              {explanation.leftOut === "failed"
                ? "Left out of the ranking: this hex cell fails a hard limit."
                : "Left out of the ranking: there is no data here to check one of your hard limits, so it may not meet it. A measure has no value where its source has nothing for a place, or too little to go on."}{" "}
              Its score is shown for reference.
            </p>
          )}
          {/* The answer first, as in the quick look: what helps most, and what holds it back. */}
          {(explanation.strengths.length > 0 || explanation.weakness) && (
            <ul aria-label="In short" className="mt-1">
              {explanation.strengths.map((f) => (
                <li key={f.id}>+ {f.name}</li>
              ))}
              {explanation.weakness && <li>− {explanation.weakness.name}</li>}
            </ul>
          )}
        </>
      )}
      {!open && (
        <button
          type="button"
          aria-expanded="false"
          // The view's one action, so its one filled button, in the accent (DESIGN.md).
          className="mt-2 min-h-11 w-full bg-[var(--accent)] font-medium text-ground"
          onClick={() => setOpen(true)}
        >
          Show the reasons
        </button>
      )}
      {open && (
        <>
          {explanation.mode === "balanced" && explanation.score !== null && (
            <p className="mt-1 text-xs text-muted">
              No weak spots: each factor shows its own score, and a weak one
              pulls the total down harder, so they do not add up to it.
            </p>
          )}
          {places.length > 0 && (
            <section aria-label="Your places" className="mt-3">
              <h3 className="group-label">Your places</h3>
              <ul className="mt-1 space-y-1 text-xs">
                {places.map((place) => (
                  <li key={place.name} className="flex justify-between gap-2">
                    <span>{place.name}</span>
                    <span>
                      {place.minutes === OUT_OF_REACH ? (
                        "No way within reach"
                      ) : (
                        <>
                          <Num>{Math.round(place.minutes)}</Num> minutes
                        </>
                      )}
                    </span>
                  </li>
                ))}
              </ul>
              <p className="mt-1 text-xs text-muted">
                An estimate by public transport on a weekday morning: trains and
                the Tube, with a walk or a bus to and from the station.
              </p>
            </section>
          )}
          {explanation.limits.length > 0 && (
            <section aria-label="Your hard limits" className="mt-3">
              <h3 className="group-label">Your hard limits</h3>
              <ul className="mt-1 space-y-1 text-xs">
                {explanation.limits.map(({ limit, indicator, result }) => (
                  <li
                    key={limit.indicator}
                    className="flex justify-between gap-2"
                  >
                    <span>{describeLimit(limit, indicator)}</span>
                    <span className="shrink-0 font-medium">
                      {result === "pass"
                        ? "Met"
                        : result === "fail"
                          ? "Failed"
                          : "No data to check"}
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          )}
          {explanation.lowCoverage && explanation.score !== null && (
            <p
              role="note"
              className="mt-2 border border-edge bg-surface p-2 text-xs"
            >
              This score rests on thin data: less than 70% of the weight you
              gave has data here.
            </p>
          )}
          {explanation.mode !== "balanced" &&
            explanation.score !== null &&
            !explanation.fewHomes && (
              <p className="mt-3 text-xs text-muted">
                The points from each factor add up to{" "}
                {Math.round(explanation.score)}.
              </p>
            )}
          <ul className="mt-3 space-y-3">
            {!explanation.fewHomes &&
              explanation.factors.map((factor) => (
                <Line
                  key={factor.id}
                  line={factor}
                  widest={widest}
                  inside={inside}
                />
              ))}
          </ul>
          {planned}
          {report && (
            <p className="mt-3 text-xs text-muted">
              Does a number here look wrong?{" "}
              <a
                href={report}
                target="_blank"
                rel="noopener noreferrer"
                className="underline"
              >
                Tell us on GitHub
                <span className="sr-only"> (opens in a new tab)</span>
              </a>
            </p>
          )}
        </>
      )}
    </aside>
  );
}
