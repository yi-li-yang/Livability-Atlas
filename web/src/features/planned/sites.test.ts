import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { gridDisk, gridRing } from "h3-js";
import { describe, expect, it } from "vitest";
import { type Bundle, loadBundle } from "../../data/bundle";
import { dayText } from "../../data/dates";
import {
  drawn,
  loadSites,
  oldRecordsNear,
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
  rooms: 0,
  rooms_left: 0,
  counted: 900,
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
    expect(sites).toHaveLength(8);
    expect(sites[0]).toEqual({
      name: "Example Yard",
      borough: "Example",
      ref: "EX/01/TEST",
      stage: "building",
      lat: 51.5136,
      lng: -0.1337,
      homes: 900,
      left: 340,
      rooms: 0,
      rooms_left: 0,
      counted: 340,
      floorspace: null,
      storeys: 12,
      since: "2024-06",
    });
  });

  it("keeps apart a site without homes and one whose homes nobody counted", async () => {
    const bundle = await loadBundle("/bundles", "london", fixtureFetch);
    const sites = await loadSites(bundle, fixtureFetch);
    const homes = (name: string) => sites.find((s) => s.name === name)?.homes;
    expect(homes("Example Offices")).toBe(0);
    expect(homes("Example Works")).toBeNull();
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

describe("oldRecordsNear", () => {
  const middle = "89195da4987ffff";
  const cells = gridDisk(middle, 3);
  const at = (ring: number) => cells.indexOf(gridRing(middle, ring)[0]);
  // Only the middle cell is in the council whose records are old.
  const bundle = (total?: number | null) =>
    ({
      cells,
      columns:
        total === undefined ? {} : { planned_homes: cells.map(() => total) },
      neighbourhoodOf: cells.map((cell) => (cell === middle ? 0 : 1)),
      manifest: {
        neighbourhoods: [
          { name: "Biggin Hill", area: "Bromley" },
          { name: "New Addington", area: "Croydon" },
        ],
        planned_sites: { old_records: { Bromley: "2025-07" } },
      },
    }) as unknown as Bundle;
  const bromley = { council: "Bromley", until: "2025-07" };

  it("names the council for its own hex cells and those that its land is near", () => {
    expect(oldRecordsNear(bundle(null), at(0))).toEqual(bromley);
    expect(oldRecordsNear(bundle(null), at(2))).toEqual(bromley);
    expect(oldRecordsNear(bundle(), at(2))).toEqual(bromley);
  });

  it("says nothing further away, or where the hex cell has a total", () => {
    expect(oldRecordsNear(bundle(null), at(3))).toBeUndefined();
    expect(oldRecordsNear(bundle(0), at(2))).toBeUndefined();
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

  it("tells homes from the rooms of students and of shared living", () => {
    const mixed = site({
      homes: 243,
      left: 243,
      rooms: 1374,
      rooms_left: 1374,
    });
    expect(whatIsComing(mixed)).toBe(
      "243 homes and 1,374 student or shared-living rooms to be built",
    );
    expect(whatIsComing({ ...mixed, left: 100, rooms_left: 600 })).toBe(
      "100 of 243 homes and 600 of 1,374 student or shared-living rooms still to be built",
    );
    expect(
      whatIsComing(site({ homes: 0, left: 0, rooms: 90, rooms_left: 90 })),
    ).toBe("90 student or shared-living rooms to be built");
  });

  it("does not say that a site has no homes where nobody counted them", () => {
    const unknown = site({ homes: null, left: null, floorspace: 41000 });
    expect(whatIsComing(unknown)).toBe(
      "41,000 m² of floorspace, number of homes not recorded",
    );
  });

  it("does not speak of building where the permission ran out", () => {
    expect(whatIsComing(site({ stage: "lapsed" }))).toBe("900 homes allowed");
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
    expect(stageText(site({ stage: "lapsed", since: "2026-12" }))).toBe(
      "Permission ran out in December 2026, and no start is on record",
    );
  });
});

it("writes the day of the records in words", () => {
  expect(dayText("2026-12-23")).toBe("23 December 2026");
});

it("leaves a permission that ran out off the map", () => {
  const sites = [site(), site({ stage: "lapsed" }), site({ stage: "waiting" })];
  expect(drawn(sites).map((s) => s.stage)).toEqual(["permission", "waiting"]);
});

it("draws a site with an area that follows what is left to be built", () => {
  expect(siteRadius(site({ counted: 400 }))).toBe(
    2 * siteRadius(site({ counted: 100 })),
  );
  expect(siteRadius(site({ counted: 0 }))).toBeGreaterThan(0);
});
