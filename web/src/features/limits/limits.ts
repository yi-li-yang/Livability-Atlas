import type { Bundle, Value } from "../../data/bundle";
import type { ManifestIndicator } from "../../generated/manifest.schema";
import type { Limit, Profile } from "../../scoring/region";
import { formatValue } from "../factors/evidence";

/** A limit in words: "Renting cost: at most £2,000 a month". */
export function describeLimit(
  limit: Limit,
  indicator: ManifestIndicator | undefined,
): string {
  const name = indicator?.name ?? limit.indicator;
  const unit = indicator?.unit ?? "";
  if ("max" in limit) return `${name}: at most ${formatValue(limit.max, unit)}`;
  if ("min" in limit)
    return `${name}: at least ${formatValue(limit.min, unit)}`;
  const list = [...limit.in];
  const last = list.pop();
  const values = list.length > 0 ? `${list.join(", ")} or ${last}` : `${last}`;
  return `${name}: only ${unit ? `${unit} ` : ""}${values}`;
}

/**
 * The number in what a person typed, such as "450,000", "£450 000" or "450k", or null where it is
 * not plainly one number. A comma or a space counts only between groups of three digits, and what
 * people read in two ways is refused: "450.000" is 450 to some and 450,000 to others. A number
 * below 0 counts only where the measure can have one (`belowZero`).
 */
export function parseNumber(text: string, belowZero = false): number | null {
  const found =
    /^([-−])?\s*£?\s*(\d+|\d{1,3}(?:,\d{3})+|\d{1,3}(?: \d{3})+)(\.\d+)?\s*(k)?$/i.exec(
      text.trim(),
    );
  if (!found) return null;
  const [, minus, whole, part = "", thousands] = found;
  if (minus && !belowZero) return null;
  // Three figures after a point, as in "450.000", may be thousands; after a lone 0 they cannot be.
  if (/^\.\d{3}$/.test(part) && whole !== "0" && /^\d{1,3}$/.test(whole)) {
    return null;
  }
  // Moving the point in the text, not multiplying, keeps 2.3k at 2,300 exactly.
  const number = Number(
    `${whole.replace(/[, ]/g, "")}${part}${thousands ? "e3" : ""}`,
  );
  return minus ? -number : number;
}

/**
 * What to say where the hard limits leave no neighbourhood to list, or null where they are not the
 * reason. The counts are the legend's: of the cells that would count (`of`), how many fail a
 * limit, and how many have no data to check one.
 */
export function nothingListed(
  leftOut: { failed: number; unchecked: number; of: number } | null,
): string | null {
  if (!leftOut) return null;
  const { failed, unchecked, of } = leftOut;
  if (failed + unchecked === 0) return null;
  const what =
    failed + unchecked === of
      ? "No place meets all your hard limits."
      : "Too few places meet all your hard limits to list neighbourhoods.";
  const count = new Intl.NumberFormat("en-GB").format(unchecked);
  const gaps =
    unchecked === 0
      ? ""
      : unchecked === 1
        ? " 1 hex cell has no data to check."
        : ` ${count} hex cells have no data to check.`;
  return `${what}${gaps} Loosening or removing a limit may help.`;
}

/** An indicator that a limit can be set on, and what kind of value it holds. */
export interface Limitable {
  indicator: ManifestIndicator;
  /** `number` for values that can be compared (at most, at least), else `category`. */
  kind: "number" | "category";
  /** For a category, its values in the data, sorted. */
  values: string[];
}

/** Whether a value can be compared as a number; a travel time can also be `OUT_OF_REACH`. */
const isNumber = (value: Value): boolean =>
  value !== null && value !== "" && !Number.isNaN(Number(value));

/**
 * The measured indicators that a limit can be set on: those with a column of their own (a choice
 * indicator has a column for each option, and no limit of its own), by name.
 */
export function limitableIndicators(bundle: Bundle): Limitable[] {
  const found: Limitable[] = [];
  for (const indicator of bundle.manifest.indicators) {
    if (indicator.options) continue;
    const present = (bundle.columns[indicator.column] ?? []).filter(
      (v) => v !== null,
    );
    if (present.length === 0) continue;
    const numeric = present.every(isNumber);
    const values = numeric
      ? []
      : [...new Set(present.map(String))].sort((a, b) =>
          a.localeCompare(b, "en-GB", { numeric: true }),
        );
    found.push({ indicator, kind: numeric ? "number" : "category", values });
  }
  return found.sort((a, b) =>
    a.indicator.name.localeCompare(b.indicator.name, "en-GB"),
  );
}

/**
 * Whether the form could have made a limit: on a measure it offers, a number for one with numbers,
 * and for one with categories a list with at least one that the data have. No place could meet any
 * other, and the user would not see why.
 */
export function canLimit(
  limitable: readonly Limitable[],
  limit: Limit,
): boolean {
  const on = limitable.find((l) => l.indicator.id === limit.indicator);
  if (!on) return false;
  return "in" in limit
    ? limit.in.some((value) => on.values.includes(value))
    : on.kind === "number";
}

/** The lowest, middle and highest of the numbers in a column, or null where there are none. */
export function rangeOf(
  values: readonly Value[],
): { min: number; median: number; max: number } | null {
  const sorted = values
    .filter(isNumber)
    .map(Number)
    .filter(Number.isFinite)
    .sort((a, b) => a - b);
  if (sorted.length === 0) return null;
  const middle = sorted.length >> 1;
  const median =
    sorted.length % 2 === 0
      ? (sorted[middle - 1] + sorted[middle]) / 2
      : sorted[middle];
  return { min: sorted[0], median, max: sorted[sorted.length - 1] };
}

/** The profile with a limit set: it replaces the one on the same indicator. */
export function withLimit(profile: Profile, limit: Limit): Profile {
  const others = (profile.limits ?? []).filter(
    (l) => l.indicator !== limit.indicator,
  );
  return { ...profile, limits: [...others, limit] };
}

/** The profile without the limit on an indicator. */
export function withoutLimit(profile: Profile, indicator: string): Profile {
  const rest = (profile.limits ?? []).filter((l) => l.indicator !== indicator);
  const { limits: _, ...others } = profile;
  return rest.length > 0 ? { ...others, limits: rest } : others;
}
