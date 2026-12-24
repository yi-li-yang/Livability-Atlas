import { useState } from "react";
import { dayText } from "../../data/dates";
import { officialPage, resultText, type School, whomFor } from "./schools";

/** How many schools show before the user asks for the rest. */
const AT_FIRST = 3;

/**
 * The state schools of one phase nearest to a hex cell, inside the factor that their results count
 * in, so that a family can check the schools behind the number. In the order of the walk only: it
 * neither ranks a school nor says that a home there gets a place.
 */
export function NearestSchoolsList({
  phase,
  near,
}: {
  /** "primary" or "secondary", as the heading writes it. */
  phase: string;
  near: readonly { school: School; minutes: number }[];
}) {
  const [all, setAll] = useState(false);
  if (near.length === 0) return null;
  const shown = all ? near : near.slice(0, AT_FIRST);
  const title = `Nearest state ${phase} schools`;
  return (
    <section aria-label={title} className="mt-3 border-l border-rule pl-3">
      <h4 className="text-xs font-medium">{title}</h4>
      <ul className="mt-1 space-y-2 text-xs">
        {shown.map(({ school, minutes }) => (
          <li key={school.urn}>
            <p className="flex justify-between gap-2">
              <a
                href={officialPage(school)}
                target="_blank"
                rel="noopener noreferrer"
                className="underline"
              >
                {school.name}
                <span className="sr-only"> (opens in a new tab)</span>
              </a>
              <span className="shrink-0 text-muted">
                {school.walk_estimated && "about "}
                <span className="font-mono tabular-nums">{minutes}</span> min
                walk
              </span>
            </p>
            <p>{resultText(school)}</p>
            {school.closes && (
              <p>Proposed to close on {dayText(school.closes)}</p>
            )}
            <p className="text-muted">{whomFor(school)}</p>
          </li>
        ))}
      </ul>
      {near.length > AT_FIRST && (
        <button
          type="button"
          aria-expanded={all}
          className="mt-2 text-xs underline"
          onClick={() => setAll(!all)}
        >
          {all ? "Show the nearest only" : `Show all ${near.length}`}
        </button>
      )}
      {shown.some(({ school }) => school.walk_estimated) && (
        <p className="mt-2 text-xs text-muted">
          An “about” walk goes to a school outside London, where we have no
          street map. It can be much longer, so check the route.
        </p>
      )}
      <p className="mt-2 text-xs text-muted">
        Near does not mean a place: each school has its own admission rules. A
        result shows who goes to a school as well as its teaching. The points
        above count every state school within reach, the near and the large ones
        most. Special and private schools are not listed.
      </p>
    </section>
  );
}
