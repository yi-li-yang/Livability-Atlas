import { describe, expect, it } from "vitest";
import type { Bundle, Value } from "../../data/bundle";
import type {
  Manifest,
  ManifestIndicator,
} from "../../generated/manifest.schema";
import type { Limit } from "../../scoring/region";
import {
  canLimit,
  describeLimit,
  limitableIndicators,
  nothingListed,
  parseNumber,
  rangeOf,
  withLimit,
  withoutLimit,
} from "./limits";

const indicator = (
  id: string,
  unit: string,
  extra: Partial<ManifestIndicator> = {},
): ManifestIndicator => ({
  id,
  name: `Name of ${id}`,
  column: id.replace(/-/g, "_"),
  unit,
  evidence_type: "direct",
  preference_type: "fixed",
  datasets: [],
  ...extra,
});

const manifest = (indicators: ManifestIndicator[]): Manifest => ({
  format_version: 2,
  version: "t",
  region: { id: "t", name: "T" },
  grid: { system: "h3", resolution: 9 },
  cell_count: 5,
  factors: [],
  indicators,
  datasets: [],
});

function bundle(
  columns: Record<string, Value[]>,
  indicators: ManifestIndicator[],
): Bundle {
  return {
    manifest: manifest(indicators),
    cells: ["a", "b", "c", "d", "e"],
    columns,
  };
}

describe("describeLimit", () => {
  const rent = indicator("renting-cost", "£ a month");
  it("says a maximum and a minimum in words with the unit", () => {
    expect(describeLimit({ indicator: "renting-cost", max: 2000 }, rent)).toBe(
      "Name of renting-cost: at most £2,000 a month",
    );
    expect(describeLimit({ indicator: "renting-cost", min: 1500 }, rent)).toBe(
      "Name of renting-cost: at least £1,500 a month",
    );
  });

  it("lists the categories allowed", () => {
    const band = indicator("service-level", "PTAL band");
    expect(
      describeLimit({ indicator: "service-level", in: ["4", "5", "6a"] }, band),
    ).toBe("Name of service-level: only PTAL band 4, 5 or 6a");
  });

  it("names the indicator by its id when the bundle no longer has it", () => {
    expect(describeLimit({ indicator: "gone", max: 3 }, undefined)).toBe(
      "gone: at most 3",
    );
  });
});

describe("limitableIndicators", () => {
  it("offers the indicators with a column of their own, numeric or in categories", () => {
    const indicators = [
      indicator("walk", "minutes"),
      indicator("band", "PTAL band"),
      indicator("faith", "minutes", {
        options: [{ id: "x", name: "X", column: "faith__x" }],
      }),
    ];
    const b = bundle(
      {
        walk: [1, 2, null, 4, 5],
        band: ["1a", "2", "6b", null, "3"],
        faith__x: [1, 2, 3, 4, 5],
      },
      indicators,
    );
    const found = limitableIndicators(b);
    expect(found.map((f) => [f.indicator.id, f.kind])).toEqual([
      ["band", "category"],
      ["walk", "number"],
    ]);
    expect(found[0].values).toEqual(["1a", "2", "3", "6b"]);
  });

  it("offers a travel time as a number where some places cannot be reached", () => {
    const b = bundle({ walk: [1, Number.POSITIVE_INFINITY, 3, null, 5] }, [
      indicator("walk", "minutes"),
    ]);
    expect(limitableIndicators(b)[0].kind).toBe("number");
  });

  it("treats a column of numbers written as text, like fare zones, as numbers", () => {
    const b = bundle({ zone: ["1", "3", "2", null, "5"] }, [
      indicator("zone", "fare zone"),
    ]);
    const [zone] = limitableIndicators(b);
    expect(zone.kind).toBe("number");
  });
});

describe("parseNumber", () => {
  it("reads a number as people write it, with commas, spaces between thousands, a pound sign or a k", () => {
    for (const text of [
      "450000",
      "450,000",
      "450 000",
      "£450,000",
      " £ 450 000 ",
      "450k",
      "£450K",
      "450 k",
    ]) {
      expect(parseNumber(text), text).toBe(450000);
    }
    expect(parseNumber("4.5")).toBe(4.5);
    expect(parseNumber("0.125")).toBe(0.125);
    expect(parseNumber("1.5k")).toBe(1500);
    expect(parseNumber("2.3k")).toBe(2300);
    expect(parseNumber("£1,250.50")).toBe(1250.5);
    expect(parseNumber("1,234,567")).toBe(1234567);
  });

  it("does not guess at what could be two numbers, or is none", () => {
    for (const text of [
      "",
      " ",
      "£",
      "k",
      "abc",
      "450.000", // 450 to some and 450,000 to others
      "4.500k",
      "1.250.000",
      "4,5", // 4.5 to some and 45 to others
      "1,23,456",
      "1500 2000",
      "450 000,000",
      "1 5",
      "5 minutes",
      "500 m", // metres, or half a billion
      "1e3",
      "0x10",
    ]) {
      expect(parseNumber(text), text).toBeNull();
    }
  });

  it("reads a number below 0 only where the measure can have one", () => {
    for (const text of ["-5", "−5", "£-5", "-£5"]) {
      expect(parseNumber(text), text).toBeNull();
    }
    expect(parseNumber("-5", true)).toBe(-5);
    expect(parseNumber("−5", true)).toBe(-5);
  });
});

describe("canLimit", () => {
  const b = bundle(
    {
      walk: [1, 2, null, 4, Number.POSITIVE_INFINITY],
      band: ["1a", "2", "6b", null, "3"],
      faith__x: [1, 2, 3, 4, 5],
    },
    [
      indicator("walk", "minutes"),
      indicator("band", "PTAL band"),
      indicator("faith", "minutes", {
        options: [{ id: "x", name: "X", column: "faith__x" }],
      }),
    ],
  );
  const can = (limit: Limit) => canLimit(limitableIndicators(b), limit);

  it("is true of the limits that the form can make", () => {
    expect(can({ indicator: "walk", max: 5 })).toBe(true);
    expect(can({ indicator: "walk", min: 5 })).toBe(true);
    expect(can({ indicator: "band", in: ["2", "3"] })).toBe(true);
  });

  it("is false of one on a choice, on no measure, or of the wrong kind, which nothing could meet", () => {
    expect(can({ indicator: "faith", max: 5 })).toBe(false);
    expect(can({ indicator: "gone", max: 5 })).toBe(false);
    expect(can({ indicator: "walk", in: ["2"] })).toBe(false);
    expect(can({ indicator: "band", max: 5 })).toBe(false);
    expect(can({ indicator: "band", in: ["9"] })).toBe(false);
  });

  it("keeps a list of categories while the data still have one of them", () => {
    expect(can({ indicator: "band", in: ["2", "9"] })).toBe(true);
  });
});

describe("nothingListed", () => {
  it("says that no place meets the limits, and how many have no data to check", () => {
    expect(nothingListed({ failed: 12056, unchecked: 244, of: 12300 })).toBe(
      "No place meets all your hard limits. 244 hex cells have no data to check. Loosening or removing a limit may help.",
    );
    expect(nothingListed({ failed: 12299, unchecked: 1, of: 12300 })).toContain(
      "1 hex cell has no data to check.",
    );
    expect(
      nothingListed({ failed: 12300, unchecked: 0, of: 12300 }),
    ).not.toContain("no data");
  });

  it("says when some places pass, but too few together to rank a neighbourhood", () => {
    expect(nothingListed({ failed: 98, unchecked: 0, of: 100 })).toContain(
      "Too few places meet all your hard limits to list neighbourhoods.",
    );
  });

  it("says nothing where the limits are not the reason", () => {
    expect(nothingListed(null)).toBeNull();
    expect(nothingListed({ failed: 0, unchecked: 0, of: 0 })).toBeNull();
    expect(nothingListed({ failed: 0, unchecked: 0, of: 5 })).toBeNull();
  });
});

describe("rangeOf", () => {
  it("gives the lowest, the middle and the highest of the numbers that exist", () => {
    const values: Value[] = [10, 20, 30, 40, 50, 60, 70, 80, 90, null, 100];
    expect(rangeOf(values)).toEqual({ min: 10, median: 55, max: 100 });
  });

  it("leaves out a place that cannot be reached, which has no number to show", () => {
    expect(rangeOf([10, 20, Number.POSITIVE_INFINITY, 30])).toEqual({
      min: 10,
      median: 20,
      max: 30,
    });
  });

  it("has nothing to give where no value exists", () => {
    expect(rangeOf([null, null])).toBeNull();
  });
});

describe("withLimit and withoutLimit", () => {
  it("a new limit on an indicator replaces the old one on it", () => {
    const first = withLimit({ weights: {} }, { indicator: "walk", max: 5 });
    const second = withLimit(first, { indicator: "walk", min: 2 });
    expect(second.limits).toEqual([{ indicator: "walk", min: 2 }]);
  });

  it("keeps limits on other indicators, and removes one by its indicator", () => {
    const profile = withLimit(
      withLimit({ weights: { a: 1 } }, { indicator: "walk", max: 5 }),
      { indicator: "rent", max: 9 },
    );
    expect(profile.limits).toHaveLength(2);
    const less = withoutLimit(profile, "walk");
    expect(less.limits).toEqual([{ indicator: "rent", max: 9 }]);
    expect(less.weights).toEqual({ a: 1 });
    expect(withoutLimit(less, "rent").limits).toBeUndefined();
  });
});
