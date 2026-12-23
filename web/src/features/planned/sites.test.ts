import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { loadBundle } from "../../data/bundle";
import {
  dayText,
  loadSites,
  type PlannedSite,
  siteRadius,
  sitesNear,
  stageText,
  whatIsComing,
} from "./sites";

const site = (changes: Partial<PlannedSite> = {}): PlannedSite => ({
  name: "Gas Works",
  borough: "Camden",
  ref: "24/0001/FUL",
  stage: "permission",
  lat: 51.5,
  lng: -0.1,
  homes: 900,
  left: 900,
  floorspace: null,
  storeys: null,
  since: "2024-06",
  ...changes,
});

const FIXTURES = fileURLToPath(
  new URL("../../../e2e/fixtures/bundles/", import.meta.url),
);

/** A fetch that reads the fixture bundle from disk, as a static server would serve it. */
async function fixtureFetch(url: string | URL | Request): Promise<Response> {
  const path = String(url).replace(/^\/bundles\//, "");
  return new Response(await readFile(FIXTURES + path));
}

describe("loadSites", () => {
  it("reads the sites of a bundle whose manifest names their file", async () => {
    const bundle = await loadBundle("/bundles", "london", fixtureFetch);
    const sites = await loadSites(bundle, fixtureFetch);
    expect(sites).toHaveLength(6);
    expect(sites[0]).toEqual({
      name: "Example Yard",
      borough: "Example",
      ref: "EX/01/TEST",
      stage: "building",
      lat: 51.5136,
      lng: -0.1337,
      homes: 900,
      left: 340,
      floorspace: null,
      storeys: 12,
      since: "2024-06",
    });
  });

  it("asks for nothing where the manifest names no file", async () => {
    const bundle = await loadBundle("/bundles", "london", fixtureFetch);
    const without = {
      ...bundle,
      manifest: { ...bundle.manifest, planned_sites: null },
    };
    const refuse = async () => {
      throw new Error("asked");
    };
    expect(await loadSites(without, refuse)).toEqual([]);
  });
});

describe("sitesNear", () => {
  it("gives the sites within the radius, nearest first, with their distances", () => {
    const sites = [
      site({ name: "far", lat: 51.51 }), // 1.1 km north
      site({ name: "second", lat: 51.503 }), // 334 m north
      site({ name: "first", lng: -0.103 }), // 208 m west
    ];
    const near = sitesNear(sites, { lat: 51.5, lng: -0.1 }, 500);
    expect(near.map((n) => n.site.name)).toEqual(["first", "second"]);
    expect(near.map((n) => Math.round(n.metres))).toEqual([208, 334]);
  });
});

describe("whatIsComing", () => {
  it("says the homes left of the homes permitted, and the storeys", () => {
    expect(whatIsComing(site({ left: 340, homes: 1900, storeys: 12 }))).toBe(
      "340 of 1,900 homes still to be built, up to 12 storeys",
    );
    expect(whatIsComing(site())).toBe("900 homes to be built");
  });

  it("does not promise what is only asked for", () => {
    expect(whatIsComing(site({ stage: "waiting" }))).toBe(
      "900 homes asked for",
    );
  });

  it("gives the floorspace of a site without homes", () => {
    expect(
      whatIsComing(site({ homes: 0, left: 0, floorspace: 12500, storeys: 1 })),
    ).toBe("12,500 m² of floorspace, no homes, 1 storey");
    expect(
      whatIsComing(site({ homes: 1, left: 1, floorspace: 12500 })),
    ).toMatch(/^12,500 m² of floorspace, 1 home/);
  });
});

describe("stageText", () => {
  it("says the stage in plain words, and since when", () => {
    expect(stageText(site())).toBe("Has permission since June 2024");
    expect(stageText(site({ stage: "building" }))).toBe(
      "Being built, permission in June 2024",
    );
    expect(stageText(site({ stage: "waiting", since: null }))).toBe(
      "Waiting for a decision",
    );
  });
});

it("writes the day of the records in words", () => {
  expect(dayText("2026-12-23")).toBe("23 December 2026");
});

it("draws a site with an area that follows its homes left", () => {
  expect(siteRadius(site({ left: 400 }))).toBe(
    2 * siteRadius(site({ left: 100 })),
  );
  expect(siteRadius(site({ left: 0 }))).toBeGreaterThan(0);
});
