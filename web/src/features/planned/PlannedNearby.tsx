import { useState } from "react";
import { dayText, monthText } from "../../data/dates";
import { type PlannedSite, sitesNear, stageText, whatIsComing } from "./sites";

/** How many sites the reasons show before the user asks for the rest. */
const AT_FIRST = 4;

/** The sites near a hex cell where something is going to be built, nearest first. */
export function PlannedNearby({
  sites,
  point,
  radius,
  asOf,
  old,
}: {
  sites: readonly PlannedSite[];
  /** The hex cell's centre. */
  point: { lat: number; lng: number };
  /** How near a site must be, in metres. */
  radius: number;
  /** The day the planning records were taken, as 2026-12-23. */
  asOf: string;
  /** The council near with old records: its name, and the month they end (2025-07). */
  old?: { council: string; until: string };
}) {
  const [all, setAll] = useState(false);
  const near = sitesNear(sites, point, radius);
  const shown = all ? near : near.slice(0, AT_FIRST);
  return (
    <section aria-label="What is going to be built" className="mt-4">
      <h3 className="group-label">What is going to be built</h3>
      {old && (
        <p className="mt-1 text-xs font-medium">
          {old.council}'s records of larger sites end in {monthText(old.until)}.
          Newer sites there are missing here, so homes to come are not counted.
        </p>
      )}
      {near.length === 0 ? (
        <p className="mt-1 text-xs">
          No larger site within {radius} m is on record.
        </p>
      ) : (
        <ul className="mt-1 space-y-2 text-xs">
          {shown.map(({ site, metres }) => (
            <li key={`${site.borough} ${site.ref}`}>
              <p className="flex justify-between gap-2">
                <span className="font-medium">{site.name || "No name"}</span>
                <span className="shrink-0 text-muted">
                  <span className="font-mono tabular-nums">
                    {Math.round(metres / 10) * 10}
                  </span>{" "}
                  m away
                </span>
              </p>
              <p>{whatIsComing(site)}</p>
              <p className="text-muted">{stageText(site)}</p>
              <p className="text-muted">
                {site.borough} planning reference {site.ref}
              </p>
            </li>
          ))}
        </ul>
      )}
      {near.length > AT_FIRST && (
        <button
          type="button"
          aria-expanded={all}
          className="mt-2 text-xs underline"
          onClick={() => setAll(!all)}
        >
          {all ? "Show the nearest only" : `Show all ${near.length} sites`}
        </button>
      )}
      <p className="mt-2 text-xs text-muted">
        Sites of 10 or more homes or 1,000 m², within {radius} m, from the
        councils' planning records of {dayText(asOf)}. Permission does not mean
        that it will be built, building may have paused, and some councils
        report late. A plan that waits for a decision may be for land that has
        permission for another.
      </p>
    </section>
  );
}
