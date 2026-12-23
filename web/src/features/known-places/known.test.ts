import { describe, expect, it } from "vitest";
import type { Bundle } from "../../data/bundle";
import type { Manifest } from "../../generated/manifest.schema";
import { sortedScores } from "../../scoring/explain";
import { FAILED, UNCHECKED } from "../../scoring/region";
import { knownPlaceRows } from "./known";

const manifest = (): Manifest => ({
  format_version: 2,
  version: "t",
  region: { id: "t", name: "T" },
  grid: { system: "h3", resolution: 9 },
  cell_count: 5,
  factors: [],
  indicators: [],
  datasets: [],
  homes: { column: "homes", minimum: 10 },
  known_places: [
    { name: "Soho", cell: "c0" },
    { name: "Brixton", cell: "c1" },
    { name: "Hyde Park", cell: "c2" },
    { name: "Walthamstow", cell: "c3" },
    { name: "Peckham", cell: "c4" },
    { name: "Elsewhere", cell: "c9" },
  ],
});

const bundle = (): Bundle => ({
  manifest: manifest(),
  cells: ["c0", "c1", "c2", "c3", "c4"],
  columns: {},
  // c2 is a park: too few homes for a score (D22).
  homes: [100, 100, 0, 100, 100],
});

const N = Number.NaN;

describe("knownPlaceRows", () => {
  it("lists the places best first, with each one's score and rank among the cells that count", () => {
    const scores = Float64Array.from([60, 80, N, 70, 50]);
    const excluded = new Uint8Array(5);
    const rows = knownPlaceRows(
      bundle(),
      scores,
      sortedScores(scores),
      excluded,
    );
    expect(rows.slice(0, 4).map((r) => [r.name, r.score, r.rank])).toEqual([
      ["Brixton", 80, 1],
      ["Walthamstow", 70, 2],
      ["Soho", 60, 3],
      ["Peckham", 50, 4],
    ]);
    expect(rows[0].index).toBe(1);
    expect(
      rows.every((r) => r.status === "scored" || r.name === "Hyde Park"),
    ).toBe(true);
  });

  it("puts a place with few homes last, with no score", () => {
    const scores = Float64Array.from([60, 80, N, 70, 50]);
    const rows = knownPlaceRows(
      bundle(),
      scores,
      sortedScores(scores),
      new Uint8Array(5),
    );
    expect(rows.at(-1)).toMatchObject({
      name: "Hyde Park",
      status: "few-homes",
      score: null,
      rank: null,
    });
  });

  it("keeps the score of a place that a hard limit leaves out, but gives it no rank", () => {
    const scores = Float64Array.from([60, 80, N, 70, 50]);
    const excluded = Uint8Array.from([0, 1, 0, 0, 0]);
    const ranked = sortedScores(scores.map((s, i) => (excluded[i] ? N : s)));
    const rows = knownPlaceRows(bundle(), scores, ranked, excluded);
    const brixton = rows.find((r) => r.name === "Brixton");
    expect(brixton).toMatchObject({
      status: "left-out",
      score: 80,
      rank: null,
    });
    // Left out comes after the places that are ranked.
    expect(rows.map((r) => r.name).indexOf("Brixton")).toBe(3);
    expect(rows.find((r) => r.name === "Walthamstow")?.rank).toBe(1);
  });

  it("sets a place that a hard limit could not check apart from one that fails it", () => {
    const scores = Float64Array.from([60, 80, N, 70, 50]);
    const excluded = Uint8Array.from([FAILED, UNCHECKED, 0, 0, 0]);
    const ranked = sortedScores(scores.map((s, i) => (excluded[i] ? N : s)));
    const rows = knownPlaceRows(bundle(), scores, ranked, excluded);
    expect(rows.map((r) => [r.name, r.status, r.score, r.rank])).toEqual([
      ["Walthamstow", "scored", 70, 1],
      ["Peckham", "scored", 50, 2],
      ["Brixton", "unchecked", 80, null],
      ["Soho", "left-out", 60, null],
      ["Hyde Park", "few-homes", null, null],
    ]);
  });

  it("says when a place's cell has no data for the factors that count", () => {
    const scores = Float64Array.from([N, 80, N, 70, 50]);
    const rows = knownPlaceRows(
      bundle(),
      scores,
      sortedScores(scores),
      new Uint8Array(5),
    );
    expect(rows.find((r) => r.name === "Soho")).toMatchObject({
      status: "no-data",
      score: null,
      rank: null,
    });
  });

  it("leaves out a place whose cell the bundle does not have, and lists none without the field", () => {
    const scores = Float64Array.from([60, 80, N, 70, 50]);
    const rows = knownPlaceRows(
      bundle(),
      scores,
      sortedScores(scores),
      new Uint8Array(5),
    );
    expect(rows.map((r) => r.name)).not.toContain("Elsewhere");
    const { known_places: _, ...without } = manifest();
    expect(
      knownPlaceRows(
        { ...bundle(), manifest: without },
        scores,
        sortedScores(scores),
        new Uint8Array(5),
      ),
    ).toEqual([]);
  });
});
