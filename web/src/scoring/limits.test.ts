import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { type Bundle, fewHomes, loadBundle } from "../data/bundle";
import { type HardLimit, scoreCell } from "./engine";
import {
  excludedCells,
  FAILED,
  type Limit,
  limitResultsFor,
  scoreCaseFor,
  UNCHECKED,
  uncheckedCounts,
} from "./region";

const FIXTURES = fileURLToPath(
  new URL("../../e2e/fixtures/bundles/", import.meta.url),
);

async function fixtureFetch(url: string | URL | Request): Promise<Response> {
  return new Response(
    await readFile(FIXTURES + String(url).replace(/^\/bundles\//, "")),
  );
}

const load = (): Promise<Bundle> =>
  loadBundle("/bundles", "london", fixtureFetch);

const LIMITS: Limit[] = [
  { indicator: "station-proximity", max: 8 },
  { indicator: "service-level", in: ["3", "4", "5", "6a", "6b"] },
  { indicator: "burglary", max: 20 },
  { indicator: "gp-walk", min: 6 },
];

/** The bundle with no walk to a station in some cells. */
const withGap = (bundle: Bundle, ...cells: number[]): Bundle => ({
  ...bundle,
  columns: {
    ...bundle.columns,
    station_proximity: bundle.columns.station_proximity.map((v, i) =>
      cells.includes(i) ? null : v,
    ),
  },
});

describe("excludedCells", () => {
  it("passes a value that meets a number exactly, and fails one beyond it", async () => {
    const bundle = await load();
    const index = bundle.columns.station_proximity.findIndex(
      (v) => v !== null && Number(v) > 0,
    );
    const value = Number(bundle.columns.station_proximity[index]);
    const at = (max: number) =>
      limitResultsFor(
        bundle,
        [{ indicator: "station-proximity", max }],
        index,
      )[0].result;
    expect(at(value)).toBe("pass");
    expect(at(value - 0.001)).toBe("fail");
  });

  it("checks a minimum and a list of categories", async () => {
    const bundle = await load();
    const i = 10;
    const walk = Number(bundle.columns.gp_walk[i]);
    const results = (limits: Limit[]) =>
      limitResultsFor(bundle, limits, i).map((r) => r.result);
    expect(results([{ indicator: "gp-walk", min: walk }])).toEqual(["pass"]);
    expect(results([{ indicator: "gp-walk", min: walk + 1 }])).toEqual([
      "fail",
    ]);
    const band = String(bundle.columns.service_level[i]);
    expect(results([{ indicator: "service-level", in: [band] }])).toEqual([
      "pass",
    ]);
    expect(results([{ indicator: "service-level", in: ["zz"] }])).toEqual([
      "fail",
    ]);
  });

  it("leaves out a cell that lacks the data, and marks it apart from one that fails", async () => {
    const bundle = withGap(await load(), 0);
    const loose: Limit = { indicator: "station-proximity", max: 1000 };
    const tight: Limit = { indicator: "burglary", max: -1 };
    expect(limitResultsFor(bundle, [loose], 0)[0].result).toBe(
      "could_not_check",
    );
    const checked = excludedCells(bundle, [loose]);
    expect(checked[0]).toBe(UNCHECKED);
    expect(checked[1]).toBe(0);
    // A place that is known to fail one limit fails, whatever is not known about another.
    expect(excludedCells(bundle, [loose, tight])[0]).toBe(FAILED);
    expect(excludedCells(bundle, [tight, loose])[0]).toBe(FAILED);
  });

  it("can check no cell against a limit on an indicator that the bundle does not have", async () => {
    const bundle = await load();
    const checked = excludedCells(bundle, [{ indicator: "nonsense", max: 1 }]);
    expect(checked.every((e) => e === UNCHECKED)).toBe(true);
  });

  it("counts, for each limit, the cells that count and have no data to check it", async () => {
    const bundle = withGap(await load(), 0, 1, 2);
    const limits: Limit[] = [
      { indicator: "station-proximity", max: 1000 },
      { indicator: "burglary", max: 1000 },
    ];
    expect(uncheckedCounts(bundle, limits, (i) => i !== 2)).toEqual([2, 0]);
  });

  it("excludes a cell that fails any one limit, and no cell with no limits", async () => {
    const bundle = await load();
    expect(excludedCells(bundle, []).every((e) => e === 0)).toBe(true);
    const some = excludedCells(bundle, LIMITS);
    const count = some.filter((e) => e !== 0).length;
    expect(count).toBeGreaterThan(0);
    expect(count).toBeLessThan(bundle.cells.length);
  });

  it("agrees with the one-cell engine, as the region scorer does for scores", async () => {
    const bundle = withGap(await load(), 3, 4, 5, 60, 61);
    const excluded = excludedCells(bundle, LIMITS);
    const hard_limits: HardLimit[] = LIMITS.map((limit, n) =>
      "in" in limit
        ? { id: `limit-${n}`, indicator: limit.indicator, in: [...limit.in] }
        : { id: `limit-${n}`, ...limit },
    );
    // A cell with few or no homes has no values in the one-cell engine, and the map leaves it clear
    // whatever its limits (D22), so only the places where people live are compared.
    const few = fewHomes(bundle);
    bundle.cells.forEach((_, i) => {
      if (few[i]) return;
      const reference = scoreCell({
        ...scoreCaseFor(bundle, { weights: {} }, i),
        hard_limits,
      });
      expect(excluded[i] !== 0, `cell ${i}`).toBe(reference.excluded);
      const results = limitResultsFor(bundle, LIMITS, i).map((r) => r.result);
      expect(results, `cell ${i}`).toEqual(
        hard_limits.map((l) => reference.limits[l.id]),
      );
    });
  });
});
