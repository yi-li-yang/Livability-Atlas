import { type Bundle, fewHomes, type Value } from "../data/bundle";
import type {
  ManifestFactor,
  ManifestIndicator,
  ManifestOption,
} from "../generated/manifest.schema";
import { type Band, curveScore, withBand } from "./curves";
import {
  type ScoreCase,
  type ScoreNode,
  type ScoringMode,
  WEAK_FLOOR,
} from "./engine";

/** What the user has chosen. A weight that is absent is the factor's start weight (`weightIn`). */
export interface Profile {
  /** Weights from 0 to 5, keyed by the id of a factor or measured indicator. */
  weights: Record<string, number>;
  /** Ids of measured indicators whose direction the user has flipped (1 - score). */
  flipped?: readonly string[];
  /**
   * For each choice indicator, the ids of the options the user has picked. These stay in this
   * browser and out of shared links (D08): they can say a faith or an ethnic group.
   */
  choices?: Readonly<Record<string, readonly string[]>>;
  /**
   * For each user-range indicator whose band the user has set, the lowest and highest values that
   * score in full. An indicator without one keeps the catalogue's band.
   */
  ranges?: Readonly<Record<string, Band>>;
  /** The must-have rules: a cell that fails one is greyed out and not ranked. */
  limits?: readonly Limit[];
  /** "balanced" is "no weak spots": the weighted geometric mean in place of the arithmetic. */
  mode?: ScoringMode;
  /**
   * Whether a factor the profile does not set counts at its default weight ("Everything,
   * equally", and every profile from before D14's start changed), rather than at its start weight,
   * which leaves all but a few essentials not counted.
   */
  everything?: true;
}

/**
 * A must-have rule on the raw value of a measured indicator (docs/methodology/scoring.md, section
 * 6): at most a number, at least a number, or one of a list of categories.
 */
export type Limit = { indicator: string } & (
  | { max: number }
  | { min: number }
  | { in: readonly string[] }
);

export type LimitResult = "pass" | "fail" | "could_not_check";

/** The id of the tree's root, which holds the top-level factors. */
export const ROOT_ID = "livability";

/**
 * A factor's weight in a profile: the one the user set, or else its start weight (D14), which is
 * 0 at the top of a branch that holds none of the essentials, or its default weight where the
 * profile counts everything.
 */
export const weightIn = (profile: Profile, factor: ManifestFactor): number =>
  profile.weights[factor.id] ??
  (profile.everything
    ? factor.default_weight
    : (factor.start_weight ?? factor.default_weight));

const kidsOf = (factor: ManifestFactor): ManifestFactor[] =>
  factor.children ?? [];

/** A composite factor whose children all weigh 0 counts as weight 0 (scoring.md). */
export function effectiveWeight(
  factor: ManifestFactor,
  profile: Profile,
): number {
  const kids = kidsOf(factor);
  if (kids.length > 0 && kids.every((k) => effectiveWeight(k, profile) === 0))
    return 0;
  return weightIn(profile, factor);
}

const indicatorOf = (
  bundle: Bundle,
  id: string | null | undefined,
): ManifestIndicator | undefined =>
  bundle.manifest.indicators.find((i) => i.id === id);

/**
 * The curve that scores an indicator, or one option of a choice: an option has its own where its
 * ends come from its own values (a region ramp, D25), and else takes the indicator's.
 */
export const curveOf = (
  indicator: ManifestIndicator,
  option?: ManifestOption,
): ManifestIndicator["curve"] => option?.curve ?? indicator.curve ?? null;

/** The options of a choice indicator that the user has picked and the bundle has. */
function pickedOptions(
  indicator: ManifestIndicator,
  picked: readonly string[] = [],
): ManifestOption[] {
  return (indicator.options ?? []).filter((o) => picked.includes(o.id));
}

/**
 * The score of every cell on one measured indicator, from 0 to 1, with NaN where the cell has no
 * value or the curve cannot score it. It does not depend on the weights, so it is worked out once
 * and reused for every change of weights. A flipped direction becomes 1 - score, and a user's
 * band moves an ideal range.
 */
export function leafScores(
  bundle: Bundle,
  indicator: ManifestIndicator,
  flipped = false,
  picked: readonly string[] = [],
  band?: Band,
): Float64Array {
  if (!indicator.options) {
    const curve = indicator.curve ? withBand(indicator.curve, band) : null;
    return columnScores(bundle, indicator.column, curve, flipped);
  }
  // A choice indicator scores the best of the options picked, in a fixed direction. With none
  // picked it has no score.
  const out = new Float64Array(bundle.cells.length).fill(Number.NaN);
  for (const option of pickedOptions(indicator, picked)) {
    const scores = columnScores(
      bundle,
      option.column,
      curveOf(indicator, option),
      false,
    );
    for (let i = 0; i < out.length; i++) {
      if (Number.isNaN(scores[i])) continue;
      if (Number.isNaN(out[i]) || scores[i] > out[i]) out[i] = scores[i];
    }
  }
  return out;
}

/** The score of every cell on one column of the bundle, with the given curve. */
function columnScores(
  bundle: Bundle,
  column: string,
  curve: ManifestIndicator["curve"],
  flipped: boolean,
): Float64Array {
  const values = bundle.columns[column];
  const out = new Float64Array(values.length).fill(Number.NaN);
  if (!curve) return out;
  // A cell with few or no homes has no score (D22).
  const few = fewHomes(bundle);
  for (let i = 0; i < values.length; i++) {
    const value = values[i];
    if (value === null || few[i]) continue;
    const score = curveScore(curve, value);
    if (score !== null) out[i] = flipped ? 1 - score : score;
  }
  return out;
}

/**
 * The user's band for an indicator, where it is a user range. A band on any other indicator (from
 * an edited link, say) is ignored: the user would have no slider to see or undo it.
 */
function bandFor(
  indicator: ManifestIndicator,
  ranges: Profile["ranges"],
): Band | undefined {
  return indicator.preference_type === "user-range"
    ? ranges?.[indicator.id]
    : undefined;
}

/**
 * The leaf scores of every measured indicator of a bundle, with the given directions flipped, the
 * given options picked and the given bands set.
 */
export function allLeafScores(
  bundle: Bundle,
  flippedIds: readonly string[] = [],
  choices: Profile["choices"] = {},
  ranges: Profile["ranges"] = {},
): Map<string, Float64Array> {
  const flipped = new Set(flippedIds);
  return new Map(
    bundle.manifest.indicators.map((i) => [
      i.id,
      leafScores(
        bundle,
        i,
        flipped.has(i.id),
        choices?.[i.id],
        bandFor(i, ranges),
      ),
    ]),
  );
}

/** The factor, or measured indicator, of a factor tree that has this id. */
export function findFactor(
  factors: readonly ManifestFactor[],
  id: string,
): ManifestFactor | undefined {
  for (const factor of factors) {
    if (factor.id === id) return factor;
    const inside = findFactor(kidsOf(factor), id);
    if (inside) return inside;
  }
  return undefined;
}

/**
 * The livability score of every cell, from 0 to 100, with NaN where no factor has data. It is the
 * weighted mean of the children that have data, down the factor tree, as `scoreCell` computes it
 * for one cell, but without building a tree for each cell, so a change of weights recolours the
 * whole region quickly.
 *
 * With `only`, the id of a factor or measured indicator, it gives that node's own score instead:
 * the weighted mean of the children inside it, by the weights inside it, whatever its own weight.
 * An id that the tree does not have gives the livability score.
 */
export function scoreRegion(
  bundle: Bundle,
  profile: Profile,
  leaves: ReadonlyMap<string, Float64Array>,
  only?: string,
): Float64Array {
  const size = bundle.cells.length;

  const balanced = profile.mode === "balanced";
  const scoreOf = (factor: ManifestFactor): Float64Array => {
    const kids = kidsOf(factor);
    if (kids.length === 0) {
      return (
        leaves.get(factor.indicator ?? "") ??
        new Float64Array(size).fill(Number.NaN)
      );
    }
    const total = new Float64Array(size);
    const sum = new Float64Array(size);
    for (const kid of kids) {
      const weight = effectiveWeight(kid, profile);
      if (weight === 0) continue;
      const scores = scoreOf(kid);
      for (let i = 0; i < size; i++) {
        if (!Number.isNaN(scores[i])) {
          total[i] += weight;
          sum[i] +=
            weight *
            (balanced ? Math.log(Math.max(scores[i], WEAK_FLOOR)) : scores[i]);
        }
      }
    }
    const out = new Float64Array(size);
    for (let i = 0; i < size; i++) {
      if (total[i] <= 0) out[i] = Number.NaN;
      else out[i] = balanced ? Math.exp(sum[i] / total[i]) : sum[i] / total[i];
    }
    return out;
  };

  const root: ManifestFactor = {
    id: ROOT_ID,
    name: ROOT_ID,
    default_weight: 1,
    children: bundle.manifest.factors,
  };
  const target =
    only === undefined ? undefined : findFactor(bundle.manifest.factors, only);
  // A copy, because a measured indicator's scores are the leaf scores that other calls share.
  const scores = Float64Array.from(scoreOf(target ?? root));
  for (let i = 0; i < size; i++) scores[i] *= 100;
  return scores;
}

/**
 * The picked option of a choice indicator that scores best in one cell, or null where none of the
 * picked options has a value there.
 */
export function bestPickedOption(
  bundle: Bundle,
  indicator: ManifestIndicator,
  picked: readonly string[] | undefined,
  cellIndex: number,
): { option: ManifestOption; score: number } | null {
  let best: { option: ManifestOption; score: number } | null = null;
  for (const option of pickedOptions(indicator, picked)) {
    const score = columnScores(
      bundle,
      option.column,
      curveOf(indicator, option),
      false,
    )[cellIndex];
    if (!Number.isNaN(score) && (best === null || score > best.score)) {
      best = { option, score };
    }
  }
  return best;
}

/** The scoring case for one cell, to explain its score with `scoreCell`. */
export function scoreCaseFor(
  bundle: Bundle,
  profile: Profile,
  cellIndex: number,
): ScoreCase {
  const flipped = new Set(profile.flipped);
  // A cell with few or no homes has no score, so none of its values counts (D22).
  const lived = !fewHomes(bundle)[cellIndex];
  const valueAt = (column: string): Value =>
    lived ? bundle.columns[column][cellIndex] : null;
  /** A choice indicator in this cell: the picked option that scores best, with its own value. */
  const buildChoice = (
    factor: ManifestFactor,
    weight: number,
    indicator: ManifestIndicator,
  ): ScoreNode => {
    const best = bestPickedOption(
      bundle,
      indicator,
      profile.choices?.[indicator.id],
      cellIndex,
    );
    return {
      id: factor.id,
      weight,
      curve: curveOf(indicator, best?.option) ?? undefined,
      value: best ? valueAt(best.option.column) : null,
    };
  };
  const build = (factor: ManifestFactor): ScoreNode => {
    const weight = weightIn(profile, factor);
    const kids = kidsOf(factor);
    if (kids.length > 0) {
      return { id: factor.id, weight, children: kids.map(build) };
    }
    const indicator = indicatorOf(bundle, factor.indicator);
    if (indicator?.options) return buildChoice(factor, weight, indicator);
    return {
      id: factor.id,
      weight,
      curve: indicator?.curve ?? undefined,
      value: indicator ? valueAt(indicator.column) : null,
      flipped: indicator ? flipped.has(indicator.id) : false,
      band: indicator ? bandFor(indicator, profile.ranges) : undefined,
    };
  };
  return {
    tree: {
      id: ROOT_ID,
      weight: 1,
      children: bundle.manifest.factors.map(build),
    },
    mode: profile.mode,
  };
}

/** Whether a raw value meets a limit: a value that meets a number exactly passes. */
function checkValue(limit: Limit, value: Value | undefined): LimitResult {
  if (value === undefined || value === null) return "could_not_check";
  if ("max" in limit) return Number(value) <= limit.max ? "pass" : "fail";
  if ("min" in limit) return Number(value) >= limit.min ? "pass" : "fail";
  return limit.in.includes(String(value)) ? "pass" : "fail";
}

/** The values a limit is checked against, or undefined where the bundle has none for it. */
function valuesFor(bundle: Bundle, limit: Limit): readonly Value[] | undefined {
  const indicator = indicatorOf(bundle, limit.indicator);
  return indicator && !indicator.options
    ? bundle.columns[indicator.column]
    : undefined;
}

/** The result of each limit in one cell, in the order of the limits. A limit on an indicator that
 * the bundle does not have could not be checked. */
export function limitResultsFor(
  bundle: Bundle,
  limits: readonly Limit[],
  cellIndex: number,
): { limit: Limit; result: LimitResult }[] {
  return limits.map((limit) => ({
    limit,
    result: checkValue(limit, valuesFor(bundle, limit)?.[cellIndex]),
  }));
}

/** Why a cell is left out, in what `excludedCells` returns; 0 is a cell that meets every limit. */
export const FAILED = 1;
export const UNCHECKED = 2;

/**
 * Which cells the limits leave out, over the whole region, and why. A limit is a must-have, so a
 * cell counts (0) only where it is known to meet every one. It is `FAILED` if it fails any one
 * limit, and `UNCHECKED` if it fails none but lacks the data to check some limit.
 */
export function excludedCells(
  bundle: Bundle,
  limits: readonly Limit[],
): Uint8Array {
  const excluded = new Uint8Array(bundle.cells.length);
  for (const limit of limits) {
    const values = valuesFor(bundle, limit);
    for (let i = 0; i < excluded.length; i++) {
      const result = checkValue(limit, values?.[i]);
      if (result === "fail") excluded[i] = FAILED;
      else if (result === "could_not_check") excluded[i] ||= UNCHECKED;
    }
  }
  return excluded;
}

/** For each limit, in order, how many of the cells that count have no data to check it. */
export function uncheckedCounts(
  bundle: Bundle,
  limits: readonly Limit[],
  counts: (cellIndex: number) => boolean,
): number[] {
  return limits.map((limit) => {
    const values = valuesFor(bundle, limit);
    return bundle.cells.filter(
      (_, i) =>
        checkValue(limit, values?.[i]) === "could_not_check" && counts(i),
    ).length;
  });
}
