import { cellToLatLng, latLngToCell } from "h3-js";
import type { Bundle, Fetcher } from "../data/bundle";
import { loadRows, runsByCell } from "../data/rows";
import type { PostcodeTable } from "../features/places/places";
import type { Point, TravelData } from "./estimate";

const num = (value: unknown): number => Number(value);

/**
 * Finds the position of the cell that holds a point among `cells` (H3 cells of `resolution`), or
 * -1 where none does, such as a place just outside the region.
 */
export function cellFinder(
  cells: readonly string[],
  resolution: number,
): (point: Point) => number {
  const position = new Map(cells.map((cell, i) => [cell, i]));
  return (point) =>
    position.get(latLngToCell(point.lat, point.lng, resolution)) ?? -1;
}

/**
 * Loads what the travel estimate needs from the bundle's travel files, or null where the bundle
 * has none. The app asks for them only once the user adds a place, since the matrix is large.
 */
export async function loadTravel(
  bundle: Bundle,
  fetcher?: Fetcher,
): Promise<TravelData | null> {
  const travel = bundle.manifest.travel;
  if (!travel || !bundle.folder) return null;
  const [stations, links, matrix] = await Promise.all([
    loadRows(bundle, travel.stations, fetcher),
    loadRows(bundle, travel.cell_stations, fetcher),
    loadRows(bundle, travel.matrix, fetcher),
  ]);
  return {
    stations: stations.map((s) => ({ lat: num(s.lat), lng: num(s.lng) })),
    matrix: Uint16Array.from(matrix, (row) => num(row.minutes)),
    cellStart: runsByCell(links, bundle.cells.length),
    cellStation: Int32Array.from(links, (link) => num(link.station)),
    cellMinutes: Float64Array.from(links, (link) => num(link.minutes)),
    centres: bundle.cells.map((cell) => {
      const [lat, lng] = cellToLatLng(cell);
      return { lat, lng };
    }),
    cellOf: cellFinder(bundle.cells, bundle.manifest.grid.resolution),
    constants: {
      reach_minutes: travel.reach_minutes,
      walk_metres_a_minute: travel.walk_metres_a_minute,
      street_factor: travel.street_factor,
      unreachable: travel.unreachable,
    },
  };
}

/** A station and its name, for the search. */
export interface NamedStation {
  name: string;
  lat: number;
  lng: number;
}

/** Loads the stations that the bundle names: none where an older bundle has no names. */
export async function loadStations(
  bundle: Bundle,
  fetcher?: Fetcher,
): Promise<NamedStation[]> {
  const file = bundle.manifest.travel?.stations;
  if (!file || !bundle.folder) return [];
  const table = await loadRows(bundle, file, fetcher);
  return table.flatMap((row) =>
    row.name
      ? [{ name: String(row.name), lat: num(row.lat), lng: num(row.lng) }]
      : [],
  );
}

/**
 * Loads the region's table of postcodes, or null where the bundle has none. It is read whole, so
 * that the postcode a user types is looked up here and sent nowhere.
 */
export async function loadPostcodes(
  bundle: Bundle,
  fetcher?: Fetcher,
): Promise<PostcodeTable | null> {
  const file = bundle.manifest.travel?.postcodes;
  if (!file || !bundle.folder) return null;
  const table = await loadRows(bundle, file, fetcher);
  return {
    postcodes: table.map((row) => String(row.postcode)),
    lat: Float64Array.from(table, (row) => num(row.lat)),
    lng: Float64Array.from(table, (row) => num(row.lng)),
  };
}
