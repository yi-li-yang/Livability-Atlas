import { gridDisk, latLngToCell } from "h3-js";
import { describe, expect, it } from "vitest";
import type { Bundle } from "../../data/bundle";
import type { Manifest } from "../../generated/manifest.schema";
import type { PostcodeTable } from "../places/places";
import {
  findPlaces,
  findPostcodes,
  isWholePostcode,
  looksLikePostcode,
  placeIndex,
  stationIndex,
  wordsOf,
} from "./search";

// Two places far enough apart to be told from each other: 19 cells round Clapham, 7 round Bow.
const CLAPHAM = { lat: 51.462, lng: -0.138 };
const BOW = { lat: 51.529, lng: -0.02 };
const around = (p: { lat: number; lng: number }, rings: number) =>
  gridDisk(latLngToCell(p.lat, p.lng, 9), rings);
const clapham = around(CLAPHAM, 2);
const bow = around(BOW, 1);

const bundle = (): Bundle => ({
  manifest: {
    format_version: 2,
    version: "t",
    region: { id: "t", name: "London" },
    grid: { system: "h3", resolution: 9 },
    cell_count: 26,
    factors: [],
    indicators: [],
    datasets: [],
    homes: { column: "homes", minimum: 10 },
    neighbourhoods: [
      { name: "Clapham Old Town", area: "Lambeth" },
      { name: "King's Cross & St Paul", area: "Lambeth" },
      { name: "Bow", area: "Tower Hamlets" },
      { name: "Church End", area: "Lambeth" },
      { name: "Nowhere", area: "Lambeth" },
    ],
    known_places: [
      { name: "Clapham", cell: clapham[0] },
      { name: "Bow", cell: bow[0] },
      { name: "Gone", cell: "891fb466257ffff" },
    ],
  } as Manifest,
  cells: [...clapham, ...bow],
  columns: {},
  neighbourhoodOf: [
    ...clapham.map((_, i) => (i < 10 ? 0 : i < 15 ? 1 : 3)),
    ...bow.map(() => 2),
  ],
  homes: [...clapham, ...bow].map((_, i) => (i === 0 ? 0 : 100)),
});

const names = (text: string) =>
  findPlaces(placeIndex(bundle()), text).map((f) => f.name);

describe("wordsOf", () => {
  it("leaves out what people type in different ways", () => {
    expect(wordsOf("King's Cross & Saint Paul")).toEqual(
      wordsOf("kings cross and st. paul"),
    );
    expect(wordsOf("Harrow-on-the-Hill")).toEqual([
      "harrow",
      "on",
      "the",
      "hill",
    ]);
  });
});

describe("the search for a place", () => {
  it("puts the exact name first, then the names that start as typed", () => {
    expect(names("clapham")).toEqual(["Clapham", "Clapham Old Town"]);
    expect(names("clapham old")).toEqual(["Clapham Old Town"]);
  });

  it("finds a name by its later words, without its punctuation", () => {
    expect(names("kings cross")).toEqual(["King's Cross & St Paul"]);
    expect(names("saint paul")).toEqual(["King's Cross & St Paul"]);
  });

  it("takes the borough to tell two places apart, but not in place of a name", () => {
    expect(names("church end lambeth")).toEqual(["Church End"]);
    expect(names("church end tower")).toEqual([]);
    expect(names("lambeth")).toEqual(["Lambeth"]); // the borough alone
  });

  it("lists a well-known place once where a neighbourhood has its name", () => {
    expect(names("bow")).toEqual(["Bow"]);
  });

  it("opens no hex cell for a borough, and leaves out one with a few cells on the edge", () => {
    const [lambeth] = findPlaces(placeIndex(bundle()), "lambeth");
    expect(lambeth).toMatchObject({ cell: null, wide: true });
    expect(names("tower hamlets")).toEqual([]);
  });

  it("stands a neighbourhood at a cell of its own that has homes", () => {
    const [found] = findPlaces(placeIndex(bundle()), "clapham old town");
    expect(found.cell).toBeGreaterThan(0); // cell 0, in the middle, has none
    expect(found.cell).toBeLessThan(10);
  });

  it("leaves out what the bundle has no cell for", () => {
    expect(names("gone")).toEqual([]);
    expect(names("nowhere")).toEqual([]);
  });

  it("finds nothing for text with no letter or number", () => {
    expect(names(" - ")).toEqual([]);
  });
});

describe("the search for a station", () => {
  const index = () => {
    const b = bundle();
    return [
      ...placeIndex(b),
      ...stationIndex(b, [
        { name: "Covent Garden", ...CLAPHAM },
        { name: "Clapham", ...CLAPHAM },
        { name: "Bow", ...BOW },
        { name: "Bow", lat: BOW.lat + 0.0005, lng: BOW.lng }, // on another network
        { name: "Epsom", lat: 51.334, lng: -0.269 }, // off the map
      ]),
    ];
  };
  const found = (text: string) =>
    findPlaces(index(), text).map((f) => `${f.name}, ${f.detail}`);

  it("finds a name that no neighbourhood holds, and opens its hex cell", () => {
    expect(found("covent")).toEqual(["Covent Garden, Station, Lambeth"]);
    expect(findPlaces(index(), "covent garden station")[0].cell).toBe(0);
  });

  it("puts the place before the station of its name, and lists the station once", () => {
    expect(found("bow")).toEqual([
      "Bow, Tower Hamlets",
      "Bow, Station, Tower Hamlets",
    ]);
    expect(found("clapham")[0]).toBe("Clapham, Lambeth");
  });

  it("drops the marks of TfL's list, and then lists the station once", () => {
    const names = (...listed: string[]) =>
      stationIndex(
        bundle(),
        listed.map((name) => ({ name, ...BOW })),
      ).map((e) => e.name);
    expect(names("Stratford", "Stratford (London)")).toEqual(["Stratford"]);
    expect(names("New Cross ELL", "New Cross")).toEqual(["New Cross"]);
    expect(names("London St Pancras International LL")).toEqual([
      "London St Pancras International",
    ]);
    expect(names("Sutton (London)", "Hayes (Kent)")).toEqual([
      "Sutton",
      "Hayes (Kent)",
    ]);
  });

  it("leaves out a station off the map", () => {
    expect(found("epsom")).toEqual([]);
  });
});

describe("what a postcode looks like", () => {
  it("tells the start of one from a name", () => {
    for (const text of ["E1", "sw4 7", "SW1A 1AA", "n1c4"]) {
      expect(looksLikePostcode(text)).toBe(true);
    }
    for (const text of ["", "SW", "Bow", "E", "Bow 3", "SW1A 1AAA"]) {
      expect(looksLikePostcode(text)).toBe(false);
    }
  });

  it("tells a whole one from the start of one", () => {
    expect(isWholePostcode("sw47ab")).toBe(true);
    expect(isWholePostcode("SW1A 1AA")).toBe(true);
    expect(isWholePostcode("SW4 7")).toBe(false);
  });
});

describe("the search for a postcode", () => {
  const row = (postcode: string, p: { lat: number; lng: number }) => ({
    postcode,
    ...p,
  });
  const rows = [
    row("E11AA", BOW),
    row("E111AA", BOW),
    row("E1W1AA", BOW),
    row("KT220AA", { lat: 51.3, lng: -0.33 }), // outside every cell
    row("SW1A1AA", CLAPHAM),
    row("SW1E5AA", CLAPHAM),
    row("SW47AA", CLAPHAM),
    row("SW47AB", { lat: CLAPHAM.lat + 0.001, lng: CLAPHAM.lng }),
  ];
  const table: PostcodeTable = {
    postcodes: rows.map((r) => r.postcode),
    lat: Float64Array.from(rows, (r) => r.lat),
    lng: Float64Array.from(rows, (r) => r.lng),
  };
  const found = (text: string) => findPostcodes(bundle(), table, text);
  const districts = (text: string) => found(text).map((f) => f.name);

  it("finds a whole postcode, however it is typed, with its hex cell and neighbourhood", () => {
    expect(found("sw47aa")).toEqual([
      {
        id: "postcode SW47AA",
        name: "SW4 7AA",
        detail: "Clapham Old Town",
        ...CLAPHAM,
        cell: 0,
      },
    ]);
  });

  it("finds nothing for a postcode off the map or not in the table", () => {
    expect(found("KT22 0AA")).toEqual([]);
    expect(found("KT22")).toEqual([]);
    expect(found("SW4 7ZZ")).toEqual([]);
  });

  it("offers the district until the postcode is whole", () => {
    for (const text of ["SW4", "sw 4", "SW4 7", "SW47", "SW47A"]) {
      expect(districts(text)).toEqual(["SW4"]);
    }
    expect(found("SW4")[0].cell).toBeNull();
  });

  it("does not take E1 for E11, and offers the lettered parts of a district", () => {
    expect(districts("E1")).toEqual(["E1", "E1W"]);
    expect(districts("E1 1")).toEqual(["E1"]);
    expect(districts("E11")).toEqual(["E11"]);
    expect(districts("SW1")).toEqual(["SW1A", "SW1E"]);
  });
});
