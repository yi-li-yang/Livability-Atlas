import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { loadBundle } from "../../data/bundle";
import {
  loadSchools,
  officialPage,
  resultText,
  type School,
  schoolsNear,
  whomFor,
} from "./schools";

const school = (changes: Partial<School> = {}): School => ({
  urn: 101,
  phase: "primary",
  name: "Park Primary School",
  low_age: 3,
  high_age: 11,
  sex: null,
  faith: null,
  selective: false,
  result: 71.4,
  years: ["2023/24", "2024/25", "2025/26"],
  latest: 78,
  since: null,
  closes: null,
  walk_estimated: false,
  ...changes,
});

const none = { result: null, latest: null };

const FIXTURES = fileURLToPath(
  new URL("../../../e2e/fixtures/bundles/", import.meta.url),
);

/** A fetch that reads the fixture bundle from disk, as a static server would serve it. */
async function fixtureFetch(url: string | URL | Request): Promise<Response> {
  const path = String(url).replace(/^\/bundles\//, "");
  return new Response(await readFile(FIXTURES + path));
}

describe("loadSchools", () => {
  it("gives each hex cell its schools, nearest first", async () => {
    const bundle = await loadBundle("/bundles", "london", fixtureFetch);
    const nearest = await loadSchools(bundle, fixtureFetch);
    if (!nearest) throw new Error("the fixture names no schools");
    for (const cell of [0, bundle.cells.length - 1]) {
      const near = schoolsNear(nearest, cell, "primary");
      expect(near.map((n) => n.minutes)).toEqual([4, 7, 9, 12, 15]);
      expect(near[2].school).toEqual({
        ...school({ urn: 3, name: "Example Church School" }),
        faith: "Church of England",
        result: 64,
        years: ["2025/26"],
        latest: null,
      });
    }
    expect(schoolsNear(nearest, 0, "secondary")).toEqual([]);
  });

  it("asks for nothing where the manifest names no schools", async () => {
    const bundle = await loadBundle("/bundles", "london", fixtureFetch);
    const manifest = { ...bundle.manifest, schools: null };
    const refuse = async () => {
      throw new Error("asked");
    };
    expect(await loadSchools({ ...bundle, manifest }, refuse)).toBeNull();
  });
});

describe("resultText", () => {
  it("gives three years together, as the average reads them, and the last one", () => {
    expect(resultText(school())).toBe(
      "71% of pupils reached the expected standard in reading, writing and maths at 11, 2023/24 to 2025/26 (78% in 2025/26)",
    );
  });

  it("gives one year where there is one", () => {
    const one = school({ years: ["2025/26"], latest: null });
    expect(resultText(one)).toBe(
      "71% of pupils reached the expected standard in reading, writing and maths at 11, 2025/26",
    );
  });

  it("names no range over a year that has no figure", () => {
    const gap = school({
      result: 86,
      years: ["2023/24", "2025/26"],
      latest: 81,
    });
    expect(resultText(gap)).toBe(
      "86% of pupils reached the expected standard in reading, writing and maths at 11, 2023/24 and 2025/26 (81% in 2025/26)",
    );
  });

  it("gives the Attainment 8 score of a secondary school", () => {
    const secondary = school({
      phase: "secondary",
      result: 48.3,
      years: ["2024/25"],
      latest: null,
    });
    expect(resultText(secondary)).toBe(
      "48.3 points at GCSE (Attainment 8), 2024/25",
    );
  });

  it("says that an infant school ends before the tests", () => {
    expect(resultText(school({ ...none, high_age: 7 }))).toBe(
      "No result: its pupils leave at 7, before the tests at 11",
    );
  });

  it("guesses no reason where a school has none for another cause", () => {
    expect(resultText(school({ ...none, since: "2024-09" }))).toBe(
      "No final result for 2023/24 to 2025/26. In its present form since September 2024",
    );
  });

  it("says that the year has no final result, since a provisional one may be published", () => {
    const opened = { phase: "secondary", years: ["2024/25"], since: "2021-09" };
    expect(resultText(school({ ...none, ...opened }))).toBe(
      "No final result for 2024/25. In its present form since September 2021",
    );
  });
});

describe("whomFor", () => {
  it("says the ages, and what narrows who can go there", () => {
    expect(whomFor(school())).toBe("Ages 3 to 11");
    const narrow = school({
      low_age: 11,
      high_age: 18,
      sex: "girls",
      faith: "Roman Catholic",
      selective: true,
    });
    expect(whomFor(narrow)).toBe(
      "Ages 11 to 18, girls only, Roman Catholic, selects pupils by ability",
    );
  });

  it("does not guess an age that the register leaves out", () => {
    expect(whomFor(school({ low_age: null, sex: "boys" }))).toBe("Boys only");
  });
});

it("links to the Department for Education's page of the school", () => {
  expect(officialPage(school())).toBe(
    "https://find-compare-schools-colleges.service.gov.uk/school/101",
  );
});
