import { describe, expect, it } from "vitest";
import {
  loadShortlist,
  MAX_SHORTLIST,
  SHORTLIST_KEY,
  saveShortlist,
  toggled,
} from "./storage";

const A = "89195da4987ffff";
const B = "89195da499bffff";
const C = "89195da4d33ffff";
const D = "89194ad324fffff";
const E = "89195da4837ffff";

function store(initial: Record<string, string> = {}) {
  const items = new Map(Object.entries(initial));
  return {
    getItem: (key: string) => items.get(key) ?? null,
    setItem: (key: string, value: string) => {
      items.set(key, value);
    },
  };
}

describe("the shortlist in the browser", () => {
  it("keeps up to four hex cells and reads them back", () => {
    const s = store();
    saveShortlist([A, B], s);
    expect(loadShortlist(s)).toEqual([A, B]);
    expect(MAX_SHORTLIST).toBe(4);
  });

  it("drops what is not a hex cell id, repeats, and anything past four", () => {
    const s = store({
      [SHORTLIST_KEY]: JSON.stringify([A, "<b>", A, 7, B, C, D, E]),
    });
    expect(loadShortlist(s)).toEqual([A, B, C, D]);
  });

  it("reads nothing from storage that is empty, broken or missing", () => {
    expect(loadShortlist(store())).toEqual([]);
    expect(loadShortlist(store({ [SHORTLIST_KEY]: "{not json" }))).toEqual([]);
    expect(loadShortlist(store({ [SHORTLIST_KEY]: '{"a":1}' }))).toEqual([]);
    expect(loadShortlist(null)).toEqual([]);
  });

  it("survives storage that refuses to save", () => {
    const refusing = {
      getItem: () => null,
      setItem: () => {
        throw new Error("full");
      },
    };
    expect(() => saveShortlist([A], refusing)).not.toThrow();
  });
});

describe("toggled", () => {
  it("adds a cell at the end, and takes it off when it is on", () => {
    expect(toggled([A], B)).toEqual([A, B]);
    expect(toggled([A, B], A)).toEqual([B]);
  });

  it("adds nothing once four are on", () => {
    expect(toggled([A, B, C, D], E)).toEqual([A, B, C, D]);
    expect(toggled([A, B, C, D], C)).toEqual([A, B, D]);
  });
});
