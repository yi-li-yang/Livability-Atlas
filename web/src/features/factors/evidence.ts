import { OUT_OF_REACH } from "../../data/bundle";
import type {
  EvidenceType,
  ManifestIndicator,
} from "../../generated/manifest.schema";

type Curve = ManifestIndicator["curve"];

/**
 * A number with few enough figures to read: whole above 100, one decimal above 10, else two. A
 * year is written without a thousands comma.
 */
export function formatNumber(value: number, unit = ""): string {
  const size = Math.abs(value);
  const digits = size >= 100 ? 0 : size >= 10 ? 1 : 2;
  return new Intl.NumberFormat("en-GB", {
    maximumFractionDigits: digits,
    useGrouping: !unit.startsWith("year"),
  }).format(value);
}

/**
 * A raw value with its unit, as a person says it: "7.5 minutes on foot", "12.3% of residents",
 * "£6,102 per m²", "PTAL band 6b".
 */
export function formatValue(
  value: number | bigint | string | null | undefined,
  unit: string,
): string {
  if (value === null || value === undefined) return "No data here";
  if (value === OUT_OF_REACH) return "No way within reach";
  if (typeof value === "string") return unit ? `${unit} ${value}` : value;
  const number = formatNumber(Number(value), unit);
  if (unit.startsWith("%")) return `${number}%${unit.slice(1)}`;
  if (unit.startsWith("£")) return `£${number}${unit.slice(1)}`;
  return unit ? `${number} ${unit}` : number;
}

/**
 * What a measured indicator says of a place. An estimate is "about" its value, to the nearest 5 in
 * its third figure ("about £1,550 a month"), or to the nearest year: that is 5% of the value at
 * most, and the finer figures would claim more than an estimate knows. Zero stays "0", since it
 * means none. A number that is not a measured value, such as a hard limit or the end of a scoring
 * curve, is exact and uses `formatValue`.
 */
export function formatMeasured(
  value: number | bigint | string | null | undefined,
  { unit, evidence_type }: Pick<ManifestIndicator, "unit" | "evidence_type">,
): string {
  const number = Number(value);
  if (
    evidence_type !== "estimate" ||
    typeof value === "string" ||
    !number ||
    !Number.isFinite(number) // a travel time that is out of reach has no size to round
  )
    return formatValue(value, unit);
  const step = unit.startsWith("year")
    ? 1
    : 5 * 10 ** (Math.floor(Math.log10(Math.abs(number))) - 2);
  return `about ${formatValue(Math.round(number / step) * step, unit)}`;
}

/**
 * How a measured indicator's value becomes a score from 0 to 1, in words. Where the user has
 * turned the direction round (`flipped`), it says the user's way. `region` names the region whose
 * own values set the ends of a region ramp (D25).
 */
export function describeCurve(
  curve: Curve | undefined,
  unit: string,
  flipped = false,
  region = "the region",
): string {
  if (!curve) return "It has no scoring curve yet.";
  const number = (x: number) => formatNumber(x, unit);
  switch (curve.shape) {
    case "ramp": {
      const [t0, t1] = flipped ? [curve.t1, curve.t0] : [curve.t0, curve.t1];
      const better = formatValue(t1, unit);
      const worse = number(t0);
      const ends =
        t1 < t0
          ? `Full marks at ${better} or less, none at ${worse} or more.`
          : `Full marks at ${better} or more, none at ${worse} or less.`;
      const from = curve.from_region
        ? ` Both ends come from ${region}'s own values.`
        : "";
      const between = !curve.log
        ? ""
        : curve.offset
          ? " In between, the first few count most."
          : " In between, each step of the same percentage counts the same.";
      return `${ends}${from}${between}`;
    }
  }
  const turned = flipped
    ? " You have it turned round, so each score is 100% minus this one."
    : "";
  switch (curve.shape) {
    case "ideal-range":
      return `Full marks from ${number(curve.l1)} to ${formatValue(curve.u1, unit)}, falling to none at ${number(curve.l0)} and at ${number(curve.u0)}.${turned}`;
    case "lookup": {
      const each = Object.entries(curve.scores).map(
        ([value, score]) => `${value} gives ${Math.round(score * 100)}%`,
      );
      return `Each value has its own score: ${each.join(", ")}.${turned}`;
    }
  }
}

const EVIDENCE_TEXT: Record<EvidenceType, string> = {
  direct: "Measured directly",
  estimate: "An estimate, worked out approximately",
  indirect: "Indirect: a sign of the thing, not the thing",
  perception: "How people see the place",
  ranking: "From a published ranking",
};

/** What kind of evidence a measured indicator is, in plain words (the glossary's evidence types). */
export function evidenceTypeText(type: EvidenceType): string {
  return EVIDENCE_TEXT[type];
}
