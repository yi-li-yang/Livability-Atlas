import { cellToLatLng, greatCircleDistance, latLngToCell } from "h3-js";
import { type Bundle, fewHomes, neighbourhoodAt } from "../../data/bundle";
import type { NamedStation } from "../../travel/load";
import { normalisePostcode, type PostcodeTable } from "../places/places";

/**
 * "Find a postcode or a place": what a user's words match, looked up in this browser among the
 * names and the postcodes that the bundle holds, so that they are sent nowhere (D08).
 */

/** Something the search can take the map to. */
export interface Found {
  /** Its own among the results, to key a list. */
  id: string;
  name: string;
  /** What tells it from another of the same name: its borough, or what it is. */
  detail: string;
  lat: number;
  lng: number;
  /** The index of its hex cell, whose reasons open; null for an area too wide for one to stand for. */
  cell: number | null;
  /** Whether it is as wide as a borough, so that the map shows more around it. */
  wide?: boolean;
}

interface Entry extends Found {
  words: string[];
  areaWords: string[];
}

/** A borough has at least this many cells; a council outside the region has one or two on its edge. */
const BOROUGH_CELLS = 10;

/** Two stations of one name less than this many metres apart are one place. */
const SAME_STATION = 500;

/** How many results the list shows. */
export const MAX_FOUND = 8;

/**
 * The words of a name, as they are compared: no accents, capitals or punctuation, "&" and "and"
 * left out, and "Saint" as "St", so that "kings cross" finds "King's Cross".
 */
export function wordsOf(text: string): string[] {
  return text
    .normalize("NFD")
    .replace(/[\u0300-\u036f'’‘`.]/g, "")
    .toLowerCase()
    .split(/[^a-z0-9]+/)
    .filter((word) => word !== "" && word !== "and")
    .map((word) => (word === "saint" ? "st" : word));
}

const middle = (values: number[]): number => {
  const sorted = [...values].sort((a, b) => a - b);
  return sorted[sorted.length >> 1];
};

/**
 * Every name the search knows, in the order that ties keep: the well-known places, the boroughs,
 * then the neighbourhoods. A neighbourhood stands at the one of its cells nearest to their middle,
 * counting only the cells with homes where it has any, so that a park in it does not draw it away.
 */
export function placeIndex(bundle: Bundle): Entry[] {
  const { cells, manifest, neighbourhoodOf } = bundle;
  const few = fewHomes(bundle);
  const position = new Map(cells.map((cell, i) => [cell, i]));
  const entry = (found: Found): Entry => ({
    ...found,
    words: wordsOf(found.name),
    areaWords: wordsOf(found.detail),
  });
  const at = (cell: number) => {
    const [lat, lng] = cellToLatLng(cells[cell]);
    return { lat, lng, cell };
  };

  const known: Entry[] = [];
  for (const place of manifest.known_places ?? []) {
    const cell = position.get(place.cell);
    if (cell === undefined) continue;
    known.push(
      entry({
        id: `known ${place.name}`,
        name: place.name,
        detail: neighbourhoodAt(bundle, cell)?.area ?? manifest.region.name,
        ...at(cell),
      }),
    );
  }

  const list = manifest.neighbourhoods ?? [];
  const members: number[][] = list.map(() => []);
  neighbourhoodOf?.forEach((n, cell) => {
    if (n !== null) members[n]?.push(cell);
  });
  /** The points of the cells with homes, or of them all where none has. */
  const points = (of: number[]) => {
    const lived = of.filter((cell) => !few[cell]);
    return (lived.length > 0 ? lived : of).map(at);
  };
  const same = (a: { name: string; detail: string }, name: string, d: string) =>
    a.name === name && a.detail === d;

  const neighbourhoods: Entry[] = [];
  const boroughs = new Map<string, number[]>();
  list.forEach(({ name, area }, n) => {
    if (members[n].length === 0) return;
    const inBorough = boroughs.get(area) ?? [];
    for (const cell of members[n]) inBorough.push(cell);
    boroughs.set(area, inBorough);
    if (known.some((k) => same(k, name, area))) return;
    const of = points(members[n]);
    const lat = of.reduce((sum, p) => sum + p.lat, 0) / of.length;
    const lng = of.reduce((sum, p) => sum + p.lng, 0) / of.length;
    // A degree of longitude is shorter than one of latitude, so it counts for less.
    const narrow = Math.cos((lat * Math.PI) / 180);
    const away = (p: { lat: number; lng: number }) =>
      (p.lat - lat) ** 2 + ((p.lng - lng) * narrow) ** 2;
    const nearest = of.reduce((a, b) => (away(b) < away(a) ? b : a));
    neighbourhoods.push(
      entry({ id: `neighbourhood ${n}`, name, detail: area, ...nearest }),
    );
  });

  const wide: Entry[] = [];
  for (const [area, of] of boroughs) {
    if (of.length < BOROUGH_CELLS) continue;
    // The City of London is a well-known place and a neighbourhood too: one of them is enough.
    if ([...known, ...neighbourhoods].some((e) => same(e, area, area))) {
      continue;
    }
    const inside = points(of);
    wide.push(
      entry({
        id: `borough ${area}`,
        name: area,
        detail: "Whole borough",
        lat: middle(inside.map((p) => p.lat)),
        lng: middle(inside.map((p) => p.lng)),
        cell: null,
        wide: true,
      }),
    );
  }
  return [...known, ...wide, ...neighbourhoods];
}

/** TfL's own marks at the end of a station's name: the region, or the line it is listed for. */
const LIST_MARK = / (?:\(London\)|E?LL)$/;

/**
 * The stations on the map as names the search knows, to follow the places. TfL lists a station once
 * for each network it is on (Farringdon for the Tube and for the trains), sometimes across
 * a borough's edge, so of those with one name that are close together the first is enough.
 */
export function stationIndex(
  bundle: Bundle,
  stations: readonly NamedStation[],
): Entry[] {
  const { resolution } = bundle.manifest.grid;
  const position = new Map(bundle.cells.map((cell, i) => [cell, i]));
  const entries: Entry[] = [];
  for (const { name: listed, lat, lng } of stations) {
    const name = listed.replace(LIST_MARK, "");
    const cell = position.get(latLngToCell(lat, lng, resolution));
    if (cell === undefined) continue;
    const area = neighbourhoodAt(bundle, cell)?.area;
    const detail = area ? `Station, ${area}` : "Station";
    const near = entries.some(
      (e) =>
        e.name === name &&
        greatCircleDistance([e.lat, e.lng], [lat, lng], "m") < SAME_STATION,
    );
    if (near) continue;
    entries.push({
      id: `station ${entries.length}`,
      name,
      detail,
      lat,
      lng,
      cell,
      words: wordsOf(name),
      areaWords: wordsOf(detail),
    });
  }
  return entries;
}

/**
 * The places that the words match, best first. Each word the user typed must start a word of the
 * name, or of its borough as long as one is in the name ("church end brent"). The exact name comes
 * first, then the names that start as typed, then the rest.
 */
export function findPlaces(index: readonly Entry[], text: string): Found[] {
  const typed = wordsOf(text);
  if (typed.length === 0) return [];
  const phrase = typed.join(" ");
  const grades: Entry[][] = [[], [], []];
  for (const entry of index) {
    const inName = (word: string) =>
      entry.words.some((w) => w.startsWith(word));
    const inArea = (word: string) =>
      !entry.wide && entry.areaWords.some((w) => w.startsWith(word));
    if (!typed.some(inName)) continue;
    if (!typed.every((word) => inName(word) || inArea(word))) continue;
    const name = entry.words.join(" ");
    grades[name === phrase ? 0 : name.startsWith(phrase) ? 1 : 2].push(entry);
  }
  return grades.flat().slice(0, MAX_FOUND);
}

/** Whether the text starts as a postcode does, so that the postcodes are worth loading. */
export function looksLikePostcode(text: string): boolean {
  return /^[A-Z]{1,2}\d[A-Z\d]{0,4}$/.test(normalisePostcode(text));
}

/** Whether the text is a whole postcode, such as "SW4 7AB", not the start of one. */
export function isWholePostcode(text: string): boolean {
  return /^[A-Z]{1,2}\d[A-Z\d]?\d[A-Z]{2}$/.test(normalisePostcode(text));
}

/** The first part of a postcode, such as "SW4". The last three characters are always the second. */
const districtOf = (postcode: string) => postcode.slice(0, -3);

/**
 * The postcode the user typed, or, while it is not whole, the postcode districts it can be: "SW4"
 * for "SW4 7", and "SW1A", "SW1E" and the rest for "SW1". Only what is on the map is found: the
 * table reaches a little beyond the region.
 */
export function findPostcodes(
  bundle: Bundle,
  table: PostcodeTable,
  text: string,
): Found[] {
  if (!looksLikePostcode(text)) return [];
  const wanted = normalisePostcode(text);
  const { resolution } = bundle.manifest.grid;
  const position = new Map(bundle.cells.map((cell, i) => [cell, i]));
  const cellAt = (row: number) =>
    position.get(latLngToCell(table.lat[row], table.lng[row], resolution));

  if (isWholePostcode(text)) {
    const row = table.postcodes.indexOf(wanted);
    const cell = row < 0 ? undefined : cellAt(row);
    if (cell === undefined) return [];
    const name = `${districtOf(wanted)} ${wanted.slice(-3)}`;
    return [
      {
        id: `postcode ${wanted}`,
        name,
        detail: neighbourhoodAt(bundle, cell)?.name ?? "Postcode",
        lat: table.lat[row],
        lng: table.lng[row],
        cell,
      },
    ];
  }

  const districts = new Map<string, number[]>();
  table.postcodes.forEach((postcode, row) => {
    // Only the ones that share the letter and the digit the text starts with can match.
    if (!postcode.startsWith(wanted.slice(0, 2))) return;
    const district = districtOf(postcode);
    const rows = districts.get(district);
    if (rows) rows.push(row);
    else districts.set(district, [row]);
  });
  const [first, rest] = text.trim().toUpperCase().split(/\s+/);
  let names: string[] = [];
  if (rest && /\d/.test(first)) {
    names = [first]; // the space says where the first part ends
  } else {
    // Without one, up to two of the characters may be of the second part.
    for (const cut of [0, 1, 2]) {
      const start = wanted.slice(0, wanted.length - cut);
      if (!/\d/.test(start)) break;
      names = [...districts.keys()].filter(
        (d) => d.startsWith(start) && /^[A-Z]?$/.test(d.slice(start.length)),
      );
      if (names.length > 0) break;
    }
  }
  const found: Found[] = [];
  for (const district of names.sort()) {
    const rows = (districts.get(district) ?? []).filter(
      (row) => cellAt(row) !== undefined,
    );
    if (rows.length === 0) continue;
    found.push({
      id: `district ${district}`,
      name: district,
      detail: "Postcode district",
      lat: middle(rows.map((row) => table.lat[row])),
      lng: middle(rows.map((row) => table.lng[row])),
      cell: null,
    });
  }
  return found.slice(0, MAX_FOUND);
}
