import { describe, expect, it } from "vitest";
import type { ManifestFactor } from "../../generated/manifest.schema";
import {
  atStart,
  CHOSEN_WEIGHT,
  countFactor,
  holding,
  levelAt,
  withChoice,
  withWeight,
} from "./level";

const leaf = (id: string, weight: number): ManifestFactor => ({
  id,
  name: id,
  default_weight: weight,
  indicator: id,
});

const FACTORS: ManifestFactor[] = [
  {
    id: "safety",
    name: "Safety",
    default_weight: 4,
    children: [leaf("crime", 3), leaf("lighting", 1)],
  },
  {
    id: "transport",
    name: "Transport",
    default_weight: 3,
    children: [
      {
        id: "getting-around",
        name: "Getting around",
        default_weight: 2,
        children: [leaf("service-level", 3)],
      },
    ],
  },
  leaf("comfort", 1),
];

const NONE = { weights: {} };

describe("levelAt", () => {
  it("shows the top-level factors with their shares of the weight", () => {
    const level = levelAt(FACTORS, NONE, []);
    expect(level.trail).toEqual([]);
    expect(level.counted.map((f) => [f.id, f.share])).toEqual([
      ["safety", 0.5],
      ["transport", 0.375],
      ["comfort", 0.125],
    ]);
    expect(level.notCounted).toEqual([]);
  });

  it("opens a factor to show its sub-factors, whose shares add to 1 among themselves", () => {
    const level = levelAt(FACTORS, NONE, ["safety"]);
    expect(level.trail.map((t) => [t.id, t.name, t.factor])).toEqual([
      ["safety", "Safety", FACTORS[0]],
    ]);
    expect(level.counted.map((f) => [f.id, f.share])).toEqual([
      ["crime", 0.75],
      ["lighting", 0.25],
    ]);
  });

  it("uses the weights the user has set, over the defaults", () => {
    const level = levelAt(FACTORS, withWeight(NONE, "safety", 1), []);
    expect(level.counted.find((f) => f.id === "safety")?.weight).toBe(1);
    expect(level.counted.find((f) => f.id === "safety")?.share).toBeCloseTo(
      1 / 5,
    );
  });

  it("moves a factor at weight 0 to the list of those not counted", () => {
    const level = levelAt(FACTORS, withWeight(NONE, "comfort", 0), []);
    expect(level.counted.map((f) => f.id)).toEqual(["safety", "transport"]);
    expect(level.notCounted.map((f) => f.id)).toEqual(["comfort"]);
  });

  it("does not count a factor whose sub-factors are all at weight 0", () => {
    const profile = withWeight(withWeight(NONE, "crime", 0), "lighting", 0);
    const level = levelAt(FACTORS, profile, []);
    expect(level.notCounted.map((f) => f.id)).toEqual(["safety"]);
    expect(level.notCounted[0].weight).toBe(4);
  });

  it("marks the factors that open, and gives sub-factors the tint of their top-level factor", () => {
    const top = levelAt(FACTORS, NONE, []);
    expect(top.counted.map((f) => f.opens)).toEqual([true, true, false]);
    const inside = levelAt(FACTORS, NONE, ["transport", "getting-around"]);
    const safety = levelAt(FACTORS, NONE, ["safety"]);
    expect(inside.trail.map((t) => t.id)).toEqual([
      "transport",
      "getting-around",
    ]);
    expect(inside.counted[0].colour).not.toBe(safety.counted[0].colour);
    expect(safety.counted[0].colour).toBe(safety.counted[1].colour);
    expect(safety.counted[0].colour).not.toBe(top.counted[0].colour);
  });

  it("stops where a path leaves the tree or reaches a measured indicator", () => {
    expect(levelAt(FACTORS, NONE, ["nope"]).trail).toEqual([]);
    expect(
      levelAt(FACTORS, NONE, ["safety", "crime"]).trail.map((t) => t.id),
    ).toEqual(["safety"]);
  });

  it("gives every factor of a level a different colour at the top", () => {
    const colours = levelAt(FACTORS, NONE, []).counted.map((f) => f.colour);
    expect(new Set(colours).size).toBe(colours.length);
  });
});

describe("atStart", () => {
  it("is true only for a profile with nothing set", () => {
    expect(atStart({ weights: {} })).toBe(true);
    expect(atStart(withWeight(NONE, "comfort", 2))).toBe(false);
    expect(atStart({ weights: {}, mode: "balanced" })).toBe(false);
    expect(atStart({ weights: {}, everything: true })).toBe(false);
    expect(atStart({ weights: {}, flipped: ["crime"] })).toBe(false);
    expect(atStart({ weights: {}, flipped: [], limits: [] })).toBe(true);
  });
});

describe("holding", () => {
  it("keeps the row of a factor moved to 0 in its place while its slider is in use", () => {
    const level = levelAt(FACTORS, withWeight(NONE, "transport", 0), []);
    const held = holding(level, "transport");
    expect(held.rows.map((f) => f.id)).toEqual([
      "safety",
      "transport",
      "comfort",
    ]);
    expect(held.notCounted).toEqual([]);
  });

  it("lets the factor go to the list of those not counted once the slider is let go", () => {
    const level = levelAt(FACTORS, withWeight(NONE, "transport", 0), []);
    const held = holding(level, null);
    expect(held.rows.map((f) => f.id)).toEqual(["safety", "comfort"]);
    expect(held.notCounted.map((f) => f.id)).toEqual(["transport"]);
  });

  it("holds nothing back for a factor that still counts", () => {
    const level = levelAt(FACTORS, withWeight(NONE, "comfort", 0), []);
    const held = holding(level, "safety");
    expect(held.rows.map((f) => f.id)).toEqual(["safety", "transport"]);
    expect(held.notCounted.map((f) => f.id)).toEqual(["comfort"]);
  });
});

describe("countFactor", () => {
  it("counts a factor and everything inside it at their default weights", () => {
    const profile = withWeight(
      withWeight(withWeight(NONE, "safety", 0), "crime", 0),
      "lighting",
      0,
    );
    const back = countFactor(profile, FACTORS[0]);
    expect(back.weights).toEqual({ safety: 4 });
    expect(levelAt(FACTORS, back, []).counted.map((f) => f.id)).toContain(
      "safety",
    );
  });

  it("counts a factor that starts at 0 (D14), with all of its branch", () => {
    const education: ManifestFactor = {
      id: "education",
      name: "Education",
      default_weight: 3,
      start_weight: 0,
      children: [leaf("schools", 3), leaf("nurseries", 3)],
    };
    const counted = countFactor(NONE, education);
    expect(counted.weights).toEqual({ education: 3 });
    expect(levelAt([education], counted, []).counted.map((f) => f.id)).toEqual([
      "education",
    ]);
  });

  it("brings a factor that starts above its default back at the weight it starts at", () => {
    const safety = { ...leaf("safety", 3), start_weight: 5 };
    const off = withWeight(NONE, "safety", 0);
    expect(countFactor(off, safety).weights).toEqual({ safety: 5 });
    // "Everything, equally" counts every factor at its default weight.
    expect(countFactor({ ...off, everything: true }, safety).weights).toEqual({
      safety: 3,
    });
  });

  it("leaves the weights set elsewhere alone", () => {
    const profile = withWeight(withWeight(NONE, "safety", 0), "comfort", 5);
    expect(countFactor(profile, FACTORS[0]).weights).toEqual({
      safety: 4,
      comfort: 5,
    });
  });

  it("gives a factor whose default weight is 0 the weight of a first pick", () => {
    const factor = leaf("choice", 0);
    expect(countFactor(NONE, factor).weights).toEqual({
      choice: CHOSEN_WEIGHT,
    });
  });

  it("keeps a picked choice inside it counting", () => {
    const community: ManifestFactor = {
      id: "community",
      name: "Community",
      default_weight: 3,
      start_weight: 0,
      children: [
        {
          id: "composition",
          name: "Composition",
          default_weight: 3,
          start_weight: 0,
          children: [leaf("faith", 0), leaf("diversity", 3)],
        },
      ],
    };
    const picked = {
      weights: { community: 0, composition: 3, faith: 3 },
      choices: { faith: ["hindu"] },
    };
    const counted = countFactor(picked, community);
    expect(counted.weights.faith).toBe(3);
    expect(counted.weights.composition).toBe(3);
    expect(counted.weights.community).toBe(3);
  });
});

describe("withChoice", () => {
  const faith = leaf("faith", 0);

  it("picks an option, and gives a factor at weight 0 the weight of a chosen one", () => {
    const profile = withChoice(NONE, faith, "hindu", true);
    expect(profile.choices).toEqual({ faith: ["hindu"] });
    expect(profile.weights.faith).toBe(CHOSEN_WEIGHT);
  });

  it("keeps the weight the user has set when a second option is picked", () => {
    const first = withWeight(
      withChoice(NONE, faith, "hindu", true),
      "faith",
      5,
    );
    const second = withChoice(first, faith, "sikh", true);
    expect(second.choices).toEqual({ faith: ["hindu", "sikh"] });
    expect(second.weights.faith).toBe(5);
  });

  it("does not pick an option twice", () => {
    const once = withChoice(NONE, faith, "hindu", true);
    expect(withChoice(once, faith, "hindu", true).choices).toEqual({
      faith: ["hindu"],
    });
  });

  it("puts the weight back to 0 when the last option is cleared", () => {
    const picked = withChoice(NONE, faith, "hindu", true);
    const cleared = withChoice(picked, faith, "hindu", false);
    expect(cleared.choices).toBeUndefined();
    expect(cleared.weights.faith).toBe(0);
  });

  it("counts the factors opened to reach the choice, if they were at weight 0", () => {
    const parent: ManifestFactor = {
      id: "composition",
      name: "Composition",
      default_weight: 0,
      children: [faith],
    };
    const profile = withChoice(NONE, faith, "hindu", true, [parent]);
    expect(profile.weights).toEqual({
      faith: CHOSEN_WEIGHT,
      composition: CHOSEN_WEIGHT,
    });
    const set = withChoice(
      { weights: { composition: 5 } },
      faith,
      "hindu",
      true,
      [parent],
    );
    expect(set.weights.composition).toBe(5);
  });

  it("keeps the others' choices", () => {
    const both = withChoice(
      withChoice(NONE, faith, "hindu", true),
      leaf("your-community", 0),
      "ethnic-indian",
      true,
    );
    expect(withChoice(both, faith, "hindu", false).choices).toEqual({
      "your-community": ["ethnic-indian"],
    });
  });
});

describe("a level opened inside a factor that does not count", () => {
  const education: ManifestFactor = {
    id: "education",
    name: "Education",
    default_weight: 3,
    start_weight: 0,
    children: [leaf("schools", 3), leaf("nurseries", 3)],
  };

  it("names that factor, since nothing inside it changes the score until it counts", () => {
    expect(levelAt([education], NONE, ["education"]).uncounted?.id).toBe(
      "education",
    );
    const counted = countFactor(NONE, education);
    expect(levelAt([education], counted, ["education"]).uncounted).toBeNull();
    expect(levelAt([education], NONE, []).uncounted).toBeNull();
  });
});

describe("countFactor and a weight the user set", () => {
  it("keeps it, where the factor was not counted only because all inside it were at 0", () => {
    const profile = withWeight(
      withWeight(withWeight(NONE, "safety", 5), "crime", 0),
      "lighting",
      0,
    );
    expect(countFactor(profile, FACTORS[0]).weights).toEqual({ safety: 5 });
  });
});
