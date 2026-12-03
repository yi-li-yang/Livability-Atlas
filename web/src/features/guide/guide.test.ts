import { describe, expect, it } from "vitest";
import type { Store } from "../../profile/storage";
import {
  GUIDE_KEY,
  GUIDE_STEPS,
  markGuideSeen,
  shouldShowGuide,
} from "./guide";

const memory = (
  initial: Record<string, string> = {},
): Store & { data: Record<string, string> } => {
  const data = { ...initial };
  return {
    data,
    getItem: (key) => data[key] ?? null,
    setItem: (key, value) => {
      data[key] = value;
    },
  };
};

const blocked: Store = {
  getItem: () => {
    throw new Error("blocked");
  },
  setItem: () => {
    throw new Error("blocked");
  },
};

describe("shouldShowGuide", () => {
  it("shows the guide on a first visit, with nothing stored", () => {
    expect(shouldShowGuide(memory())).toBe(true);
  });

  it("does not show it once it was skipped or finished", () => {
    const store = memory();
    markGuideSeen(store);
    expect(store.data[GUIDE_KEY]).toBe("seen");
    expect(shouldShowGuide(store)).toBe(false);
  });

  it("keeps its flag under its own versioned key", () => {
    expect(GUIDE_KEY).toBe("atlas.guide.v1");
    expect(shouldShowGuide(memory({ "atlas.guide.v0": "seen" }))).toBe(true);
  });

  it("shows it, and nothing throws, where storage is blocked", () => {
    expect(shouldShowGuide(blocked)).toBe(true);
    expect(() => markGuideSeen(blocked)).not.toThrow();
  });

  it("shows it, and nothing throws, where there is no storage", () => {
    expect(shouldShowGuide(null)).toBe(true);
    expect(() => markGuideSeen(null)).not.toThrow();
  });
});

describe("GUIDE_STEPS", () => {
  it("has four steps, in the order legend, factors, start from, map", () => {
    expect(GUIDE_STEPS.map((step) => step.target)).toEqual([
      "legend",
      "factors",
      "start-from",
      "map",
    ]);
  });

  it("gives every step a title and a body", () => {
    for (const step of GUIDE_STEPS) {
      expect(step.title.trim()).not.toBe("");
      expect(step.body.trim()).not.toBe("");
    }
  });
});
