import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { type Bundle, fewHomes, loadBundle } from "../../data/bundle";
import {
  explainCell,
  rankableScores,
  rankOf,
  sortedScores,
} from "../../scoring/explain";
import {
  allLeafScores,
  FAILED,
  type Profile,
  scoreRegion,
  UNCHECKED,
} from "../../scoring/region";
import { bestColumns, comparison } from "./compare";

const FIXTURES = fileURLToPath(
  new URL("../../../e2e/fixtures/bundles/", import.meta.url),
);

async function fixtureFetch(url: string | URL | Request): Promise<Response> {
  return new Response(
    await readFile(FIXTURES + String(url).replace(/^\/bundles\//, "")),
  );
}

const profile: Profile = { weights: {} };

async function setUp(limits: Uint8Array | null = null) {
  const bundle = await loadBundle("/bundles", "london", fixtureFetch);
  const scores = scoreRegion(bundle, profile, allLeafScores(bundle));
  const excluded = limits ?? new Uint8Array(bundle.cells.length);
  const ascending = sortedScores(rankableScores(scores, excluded));
  const few = fewHomes(bundle);
  const scored = [...bundle.cells.keys()].filter(
    (i) => !few[i] && !Number.isNaN(scores[i]),
  );
  const empty = [...bundle.cells.keys()].find((i) => few[i]);
  return { bundle, scores, excluded, ascending, scored, empty };
}

const compare = (
  bundle: Bundle,
  cells: string[],
  scores: Float64Array,
  ascending: Float64Array,
  excluded: Uint8Array,
) => comparison(bundle, profile, cells, scores, ascending, excluded);

describe("comparison", () => {
  it("gives each shortlisted cell a column, in its order, with its name, score and rank", async () => {
    const { bundle, scores, excluded, ascending, scored } = await setUp();
    const [i, j] = [scored[5], scored[40]];
    const table = compare(
      bundle,
      [bundle.cells[j], bundle.cells[i]],
      scores,
      ascending,
      excluded,
    );
    expect(table.columns.map((c) => c.index)).toEqual([j, i]);
    const named = explainCell(bundle, profile, j).neighbourhood;
    expect(table.columns[0].name).toBe(named?.name);
    expect(table.columns[0].area).toBe(named?.area);
    expect(table.columns[0].standing).toEqual({
      status: "scored",
      score: scores[j],
      rank: rankOf(ascending, scores[j]),
    });
  });

  it("gives each counted top-level factor a row, scored out of 100", async () => {
    const { bundle, scores, excluded, ascending, scored } = await setUp();
    const picks = [scored[3], scored[60], scored[120]];
    const table = compare(
      bundle,
      picks.map((i) => bundle.cells[i]),
      scores,
      ascending,
      excluded,
    );
    const lines = picks.map((i) => explainCell(bundle, profile, i).factors);
    expect(table.rows.map((r) => r.id)).toEqual(lines[0].map((f) => f.id));
    table.rows.forEach((row, r) => {
      const expected = lines.map((factors) => {
        const score = factors[r].score;
        return score === null ? null : score * 100;
      });
      expect(row.scores).toEqual(expected);
    });
  });

  it("a cell with few homes has no score, rank or factor scores", async () => {
    const { bundle, scores, excluded, ascending, scored, empty } =
      await setUp();
    if (empty === undefined)
      throw new Error("the fixture has no few-homes cell");
    const table = compare(
      bundle,
      [bundle.cells[scored[0]], bundle.cells[empty]],
      scores,
      ascending,
      excluded,
    );
    expect(table.columns[1].standing).toEqual({
      status: "few-homes",
      score: null,
      rank: null,
    });
    expect(table.rows.every((r) => r.scores[1] === null)).toBe(true);
  });

  it.each([
    [FAILED, "left-out"],
    [UNCHECKED, "unchecked"],
  ])(
    "a cell that a hard limit leaves out (%i) keeps its score but has no rank",
    async (why, status) => {
      const first = await setUp();
      const i = first.scored[7];
      const limits = new Uint8Array(first.bundle.cells.length);
      limits[i] = why;
      const { bundle, scores, excluded, ascending } = await setUp(limits);
      const table = compare(
        bundle,
        [bundle.cells[i]],
        scores,
        ascending,
        excluded,
      );
      expect(table.columns[0].standing).toEqual({
        status,
        score: scores[i],
        rank: null,
      });
    },
  );

  it("leaves out a cell the bundle does not have, and names a cell with no neighbourhood by its id", async () => {
    const { bundle, scores, excluded, ascending, scored } = await setUp();
    const cell = bundle.cells[scored[0]];
    const table = compare(
      { ...bundle, neighbourhoodOf: undefined },
      ["8f0000000000000", cell],
      scores,
      ascending,
      excluded,
    );
    expect(table.columns.map((c) => c.cell)).toEqual([cell]);
    expect(table.columns[0].name).toBe(`Hex cell ${cell}`);
    expect(table.columns[0].area).toBeNull();
  });
});

describe("bestColumns", () => {
  it("marks every column that ties for the highest whole number", () => {
    expect(bestColumns([72.4, 72.1, 60, null])).toEqual(new Set([0, 1]));
    expect(bestColumns([100, 100, 100])).toEqual(new Set([0, 1, 2]));
    expect(bestColumns([40, 88.6, 12])).toEqual(new Set([1]));
  });

  it("marks nothing where fewer than two columns have a number", () => {
    expect(bestColumns([72])).toEqual(new Set());
    expect(bestColumns([72, null, null])).toEqual(new Set());
    expect(bestColumns([])).toEqual(new Set());
  });
});
