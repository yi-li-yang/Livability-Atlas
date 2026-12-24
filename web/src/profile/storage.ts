import type { Band } from "../scoring/curves";
import type { Limit, Profile } from "../scoring/region";

/** Where the browser keeps the profile between visits. */
export const STORAGE_KEY = "atlas.profile.v1";

const ID = /^[a-z0-9][a-z0-9-]*$/;
const NUMBER = /^-?\d+(\.\d+)?(e-?\d+)?$/;
const CATEGORY = /^[a-z0-9][a-z0-9-]*$/i;
/** A number for the link: a link reads "+" as a space, so "2e+21" is written "2e21". */
const linkNumber = (x: number): string => String(x).replace("e+", "e");
const MAX_WEIGHT = 5;
/** The version of the text: 2 since the start became a few essentials (D14). */
const VERSION = "v=2";
/** The parts that text can carry, besides its version. */
const PARTS = ["w", "f", "l", "r", "m", "c", "s"];

/** A limit as `indicator:kind:value`, a list of categories joined by dots. */
function encodeLimit(limit: Limit): string {
  if ("max" in limit) return `${limit.indicator}:max:${linkNumber(limit.max)}`;
  if ("min" in limit) return `${limit.indicator}:min:${linkNumber(limit.min)}`;
  return `${limit.indicator}:in:${limit.in.join(".")}`;
}

/** The limit that a piece of text holds, or null where it is not well formed. */
function decodeLimit(text: string): Limit | null {
  const [indicator, kind, value, ...rest] = text.split(":");
  if (rest.length > 0 || !ID.test(indicator ?? "") || value === undefined) {
    return null;
  }
  if (
    (kind === "max" || kind === "min") &&
    NUMBER.test(value) &&
    Number.isFinite(Number(value))
  ) {
    return kind === "max"
      ? { indicator, max: Number(value) }
      : { indicator, min: Number(value) };
  }
  const categories = value.split(".");
  if (kind === "in" && categories.every((c) => CATEGORY.test(c))) {
    return { indicator, in: categories };
  }
  return null;
}

/** The band that a piece of text such as `building-age:1890~1930` holds, or null. */
function decodeBand(text: string): [string, Band] | null {
  const [id, range, ...rest] = text.split(":");
  const [lo, hi, ...more] = (range ?? "").split("~");
  if (
    rest.length > 0 ||
    more.length > 0 ||
    !ID.test(id ?? "") ||
    !NUMBER.test(lo ?? "") ||
    !NUMBER.test(hi ?? "") ||
    Number(lo) > Number(hi)
  ) {
    return null;
  }
  return [id, [Number(lo), Number(hi)]];
}

/** The profile as text for the URL's fragment: `w=transport:0,safety:5&f=crime`. */
export function encodeProfile(profile: Profile): string {
  const parts: string[] = [];
  const weights = Object.entries(profile.weights).map(
    ([id, weight]) => `${id}:${weight}`,
  );
  if (weights.length > 0) parts.push(`w=${weights.join(",")}`);
  if (profile.flipped && profile.flipped.length > 0) {
    parts.push(`f=${profile.flipped.join(",")}`);
  }
  if (profile.limits && profile.limits.length > 0) {
    parts.push(`l=${profile.limits.map(encodeLimit).join(",")}`);
  }
  const ranges = Object.entries(profile.ranges ?? {});
  if (ranges.length > 0) {
    parts.push(
      `r=${ranges.map(([id, [lo, hi]]) => `${id}:${linkNumber(lo)}~${linkNumber(hi)}`).join(",")}`,
    );
  }
  if (profile.mode === "balanced") parts.push("m=balanced");
  if (profile.everything) parts.push("s=all");
  // v=2: the start is a few essentials (D14), so a factor the text does not set takes its start
  // weight. Text without it is from before, when every factor counted.
  return parts.length > 0 ? `${VERSION}&${parts.join("&")}` : "";
}

/**
 * The profile as text for the browser's storage: the link's text and the choices, as
 * `c=faith:hindu.sikh,your-community:ethnic-indian`. Choices can say a faith or an ethnic group,
 * so they go no further than this browser (D08).
 */
export function encodeStored(profile: Profile): string {
  const choices = Object.entries(profile.choices ?? {})
    .filter(([, options]) => options.length > 0)
    .map(([id, options]) => `${id}:${options.join(".")}`);
  const link = encodeProfile(profile);
  if (choices.length === 0) return link;
  return `${link || VERSION}&c=${choices.join(",")}`;
}

/**
 * The profile that text from the URL or the browser's storage holds. Anything malformed is left
 * out, never an error: the text comes from outside, and a bad link must not break the app.
 */
export function decodeProfile(text: string): Profile {
  const params = new URLSearchParams(text.replace(/^#/, ""));
  // Text from before v=2 was written when every factor counted from the start, so it still does.
  const before = !params.has("v") && PARTS.some((part) => params.has(part));
  const everything =
    before || (params.get("v") === "2" && params.get("s") === "all");
  const weights: Record<string, number> = {};
  for (const entry of (params.get("w") ?? "").split(",")) {
    const [id, value, ...rest] = entry.split(":");
    const weight = Number(value);
    if (
      rest.length === 0 &&
      ID.test(id ?? "") &&
      value !== undefined &&
      value !== "" &&
      Number.isInteger(weight) &&
      weight >= 0 &&
      weight <= MAX_WEIGHT
    ) {
      weights[id] = weight;
    }
  }
  const flipped = (params.get("f") ?? "")
    .split(",")
    .filter((id) => ID.test(id));
  const choices: Record<string, string[]> = {};
  for (const entry of (params.get("c") ?? "").split(",")) {
    const [id, list, ...rest] = entry.split(":");
    const options = (list ?? "").split(".");
    if (
      rest.length === 0 &&
      ID.test(id ?? "") &&
      options.length > 0 &&
      options.every((option) => ID.test(option))
    ) {
      choices[id] = options;
    }
  }
  const limits = (params.get("l") ?? "")
    .split(",")
    .map(decodeLimit)
    .filter((limit): limit is Limit => limit !== null);
  const ranges = Object.fromEntries(
    (params.get("r") ?? "")
      .split(",")
      .map(decodeBand)
      .filter((band): band is [string, Band] => band !== null),
  );
  return {
    weights,
    ...(flipped.length > 0 ? { flipped } : {}),
    ...(Object.keys(choices).length > 0 ? { choices } : {}),
    ...(limits.length > 0 ? { limits } : {}),
    ...(Object.keys(ranges).length > 0 ? { ranges } : {}),
    ...(params.get("m") === "balanced" ? { mode: "balanced" as const } : {}),
    ...(everything ? { everything: true as const } : {}),
  };
}

/**
 * Measured indicators that became a factor of several, and the one of these that still measures the
 * same thing in the same unit, so that a limit set on the old one keeps its meaning.
 */
const MOVED: Readonly<Record<string, string>> = {
  "walk-to-green-space": "nearest-green-space", // 2026-12-23
};

/**
 * Keeps only the weights, directions, choices, limits and bands of ids that the region's factor tree has. An
 * option is known as `indicator:option`. A limit must also be one that the app's form could make
 * (`canLimit`): an old link may limit a factor that was measured once and now has sub-factors
 * (Groceries, 2026-12-03), and an edited one a choice, which no place could then meet.
 * Its limit moves to the sub-factor that measures the same (`MOVED`), if there is one.
 */
export function pruneProfile(
  profile: Profile,
  known: ReadonlySet<string>,
  canLimit: (limit: Limit) => boolean = () => true,
): Profile {
  const weights = Object.fromEntries(
    Object.entries(profile.weights).filter(([id]) => known.has(id)),
  );
  const flipped = (profile.flipped ?? []).filter((id) => known.has(id));
  const choices = Object.fromEntries(
    Object.entries(profile.choices ?? {})
      .filter(([id]) => known.has(id))
      .map(([id, options]) => [
        id,
        options.filter((option) => known.has(`${id}:${option}`)),
      ])
      .filter(([, options]) => options.length > 0),
  );
  const set = profile.limits ?? [];
  const limits = set
    .map((limit) => {
      const moved = MOVED[limit.indicator];
      return indicators.has(limit.indicator) ||
        moved === undefined ||
        set.some((other) => other.indicator === moved)
        ? limit
        : { ...limit, indicator: moved };
    })
    .filter((limit) => known.has(limit.indicator) && canLimit(limit));
  const ranges = Object.fromEntries(
    Object.entries(profile.ranges ?? {}).filter(([id]) => known.has(id)),
  );
  return {
    weights,
    ...(flipped.length > 0 ? { flipped } : {}),
    ...(Object.keys(choices).length > 0 ? { choices } : {}),
    ...(limits.length > 0 ? { limits } : {}),
    ...(Object.keys(ranges).length > 0 ? { ranges } : {}),
    ...(profile.mode === "balanced" ? { mode: "balanced" as const } : {}),
    ...(profile.everything ? { everything: true as const } : {}),
  };
}

/** The profile without its choices. */
function withoutChoices({ choices: _, ...rest }: Profile): Profile {
  return rest;
}

/** The part of `Storage` that the profile uses, so that tests can stand in for it. */
export interface Store {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
}

/**
 * The profile to start with: the one in the link if it has one (so a shared link wins), else the
 * one saved in this browser, else none. Reading may throw where storage is blocked.
 */
export function loadProfile(fragment: string, store: Store | null): Profile {
  const fromLink = withoutChoices(decodeProfile(fragment));
  let saved: Profile = { weights: {} };
  try {
    saved = decodeProfile(store?.getItem(STORAGE_KEY) ?? "");
  } catch {
    // Storage is blocked: the link alone speaks.
  }
  // A link wins over what is saved, but only for the weights and directions. The choices are
  // this browser's own: a link never carries them.
  const base = encodeProfile(fromLink) !== "" ? fromLink : saved;
  return saved.choices ? { ...base, choices: saved.choices } : base;
}

/** Saves the profile in the browser. It stays there: nothing is sent anywhere (D08). */
export function saveProfile(profile: Profile, store: Store | null): void {
  try {
    store?.setItem(STORAGE_KEY, encodeStored(profile));
  } catch {
    // Storage can be full or blocked, as in a private window: the app works without it.
  }
}
