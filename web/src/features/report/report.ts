import type { Neighbourhood } from "../../data/bundle";

/** The project's repository, where reports go as issues. */
export const REPOSITORY = "https://github.com/yi-li-yang/Livability-Atlas";

/** What a report names: the hex cell, its neighbourhood, and the version of the data shown. */
export interface Report {
  cell: string;
  neighbourhood: Neighbourhood | null;
  version: string;
}

/**
 * The address of the issue form "A number looks wrong" (`.github/ISSUE_TEMPLATE/data-error.yml`),
 * with the area, the version and the title filled in. Opening it reaches GitHub before the user
 * submits anything, so it carries the hex cell and nothing of the user's profile (D08).
 */
export function reportUrl({ cell, neighbourhood, version }: Report): string {
  const place = neighbourhood
    ? [neighbourhood.name, neighbourhood.area].filter(Boolean).join(", ")
    : null;
  const params = new URLSearchParams({
    template: "data-error.yml",
    title: `A number looks wrong: ${place ?? `hex cell ${cell}`}`,
    area: place ? `${place} (hex cell ${cell})` : `hex cell ${cell}`,
    version,
  });
  return `${REPOSITORY}/issues/new?${params.toString()}`;
}
