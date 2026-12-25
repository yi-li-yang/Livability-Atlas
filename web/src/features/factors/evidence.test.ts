import { describe, expect, it } from "vitest";
import type { ManifestIndicator } from "../../generated/manifest.schema";
import {
  describeCurve,
  evidenceTypeText,
  formatMeasured,
  formatValue,
} from "./evidence";

describe("formatValue", () => {
  it("tells a place that cannot be reached from one with no data", () => {
    expect(formatValue(Number.POSITIVE_INFINITY, "minutes")).toBe(
      "No way within reach",
    );
    expect(formatValue(null, "minutes")).toBe("No data here");
  });

  it("puts a number before its unit and keeps a few significant figures", () => {
    expect(formatValue(7.4999, "minutes on foot")).toBe("7.5 minutes on foot");
    expect(formatValue(12.34, "minutes on foot")).toBe("12.3 minutes on foot");
    expect(formatValue(1234.5, "patients per full-time GP")).toBe(
      "1,235 patients per full-time GP",
    );
  });

  it("writes a percentage and pounds as people do", () => {
    expect(formatValue(12.34, "% of residents")).toBe("12.3% of residents");
    expect(formatValue(6102.4, "£ per m²")).toBe("£6,102 per m²");
    expect(formatValue(2207.55, "£ a year")).toBe("£2,208 a year");
  });

  it("names a category by its unit", () => {
    expect(formatValue("6b", "PTAL band")).toBe("PTAL band 6b");
    expect(formatValue("3", "fare zone")).toBe("fare zone 3");
  });

  it("says when there is no value", () => {
    expect(formatValue(null, "minutes")).toBe("No data here");
  });

  it("works without a unit", () => {
    expect(formatValue(3, "")).toBe("3");
  });

  it("writes a year as a year, without a thousands comma", () => {
    expect(formatValue(1914, "year built")).toBe("1914 year built");
  });
});

describe("formatMeasured", () => {
  const estimate = (unit: string) =>
    ({ unit, evidence_type: "estimate" }) as ManifestIndicator;

  it("says that an estimate is about right, and drops the figures it cannot hold", () => {
    expect(formatMeasured(1551.2, estimate("£ a month"))).toBe(
      "about £1,550 a month",
    );
    expect(formatMeasured(3278, estimate("£ a month"))).toBe(
      "about £3,300 a month",
    );
    expect(formatMeasured(147361, estimate("jobs"))).toBe("about 145,000 jobs");
    expect(formatMeasured(59.11, estimate("minutes"))).toBe("about 59 minutes");
    expect(formatMeasured(53.56, estimate("dB (daytime)"))).toBe(
      "about 53.5 dB (daytime)",
    );
    expect(formatMeasured(99.9, estimate("% of premises"))).toBe(
      "about 100% of premises",
    );
  });

  it("rounds years to a whole year, not to a half century", () => {
    expect(formatMeasured(1939.5, estimate("year built"))).toBe(
      "about 1940 year built",
    );
    expect(formatMeasured(73.85, estimate("years"))).toBe("about 74 years");
  });

  it("leaves none, and a place without a value, as they are", () => {
    expect(formatMeasured(0, estimate("% of the area"))).toBe("0% of the area");
    expect(formatMeasured(null, estimate("minutes"))).toBe("No data here");
    // Not "about NaN": the hard limits read an unreachable place as an infinite time.
    expect(formatMeasured(Infinity, estimate("minutes"))).not.toMatch(
      /about|NaN/,
    );
  });

  it.each(["direct", "indirect", "perception", "ranking"] as const)(
    "gives every figure of a %s value",
    (type) => {
      const indicator = { unit: "£ a year", evidence_type: type };
      expect(formatMeasured(2207.55, indicator)).toBe("£2,208 a year");
      expect(formatMeasured("6b", { ...indicator, unit: "PTAL band" })).toBe(
        "PTAL band 6b",
      );
    },
  );
});

describe("describeCurve", () => {
  const unit = "minutes on foot";

  it("says where a ramp gives full marks and none, whichever way it runs", () => {
    expect(describeCurve({ shape: "ramp", t0: 15, t1: 5 }, unit)).toBe(
      "Full marks at 5 minutes on foot or less, none at 15 or more.",
    );
    expect(describeCurve({ shape: "ramp", t0: 0, t1: 100 }, "% of homes")).toBe(
      "Full marks at 100% of homes or more, none at 0 or less.",
    );
  });

  it("describes an ideal range by its flat top and its slopes", () => {
    expect(
      describeCurve(
        { shape: "ideal-range", l0: 30, l1: 40, u1: 55, u0: 70 },
        "dB",
      ),
    ).toBe("Full marks from 40 to 55 dB, falling to none at 30 and at 70.");
  });

  it("says the user's way round where the direction is flipped", () => {
    expect(describeCurve({ shape: "ramp", t0: 15, t1: 5 }, unit, true)).toBe(
      "Full marks at 15 minutes on foot or more, none at 5 or less.",
    );
    expect(
      describeCurve(
        { shape: "ramp", t0: 0, t1: 115, log: true, offset: 1 },
        "venues",
        true,
      ),
    ).toBe(
      "Full marks at 0 venues or less, none at 115 or more. In between, the first few count most.",
    );
    expect(
      describeCurve({ shape: "lookup", scores: { a: 1 } }, "", true),
    ).toContain("turned round");
  });

  it("lists what a lookup gives each value", () => {
    expect(
      describeCurve(
        { shape: "lookup", scores: { "1": 1, "2": 0.5, "3": 0 } },
        "fare zone",
      ),
    ).toBe(
      "Each value has its own score: 1 gives 100%, 2 gives 50%, 3 gives 0%.",
    );
  });

  it("says where a region ramp's ends come from, and how a log scale counts", () => {
    const rent = {
      shape: "ramp",
      t0: 3739,
      t1: 1540,
      log: true,
      from_region: true,
    } as const;
    expect(describeCurve(rent, "£ a month", false, "London")).toBe(
      "Full marks at £1,540 a month or less, none at 3,739 or more. Both ends come from London's own values. In between, each step of the same percentage counts the same.",
    );
    const cafes = {
      shape: "ramp",
      t0: 0,
      t1: 118,
      log: true,
      offset: 1,
      from_region: true,
    } as const;
    expect(describeCurve(cafes, "cafés", false, "London")).toBe(
      "Full marks at 118 cafés or more, none at 0 or less. Both ends come from London's own values. In between, the first few count most.",
    );
  });

  it("says when an indicator has no curve", () => {
    expect(describeCurve(undefined, unit)).toBe("It has no scoring curve yet.");
  });
});

describe("evidenceTypeText", () => {
  it.each([
    ["direct", "Measured directly"],
    ["estimate", "An estimate, worked out approximately"],
    ["indirect", "Indirect: a sign of the thing, not the thing"],
    ["perception", "How people see the place"],
    ["ranking", "From a published ranking"],
  ] as const)("describes %s", (type, text) => {
    const indicator = { evidence_type: type } as ManifestIndicator;
    expect(evidenceTypeText(indicator.evidence_type)).toBe(text);
  });
});
