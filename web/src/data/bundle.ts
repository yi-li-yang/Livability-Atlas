import { parquetReadObjects } from "hyparquet";
import type { Manifest } from "../generated/manifest.schema";

/**
 * The bundle format this app reads. Format 2 (D25) has no percentile curve, may put a ramp on a log
 * scale, and may give each option of a choice its own curve.
 */
export const FORMAT_VERSION = 2;

export type Cell = string;
export type Value = string | number | null;

/**
 * A travel time to a place that cannot be reached: infinite, so it fails any limit of "at most" as
 * it should. It is known, where `null` is a value that nobody has. No curve scores it
 * (docs/methodology/scoring.md, section 7).
 */
export const OUT_OF_REACH = Number.POSITIVE_INFINITY;

/** A region's data bundle, read: its manifest, its hex cells, and one column of values for each indicator. */
export interface Bundle {
  manifest: Manifest;
  /** H3 cell indexes, sorted. */
  cells: Cell[];
  /** Each indicator's raw values, keyed by the manifest's column name, in the order of `cells`. */
  columns: Record<string, Value[]>;
  /**
   * For each cell, the position of its neighbourhood in the manifest's `neighbourhoods`, or null
   * where it has none (or the bundle names none).
   */
  neighbourhoodOf?: (number | null)[];
  /**
   * The number of homes in each cell, where the bundle counts them (the manifest's `homes`). A
   * cell with fewer than the manifest's minimum is not a place where people live, so it has no
   * score (D22).
   */
  homes?: number[];
  /** The address of the bundle's folder, from which its other files (the travel files) load. */
  folder?: string;
}

/** A named area that cells belong to, such as "Soho" in Westminster. */
export interface Neighbourhood {
  name: string;
  area: string;
}

/** The neighbourhood a cell is in, or null. */
export function neighbourhoodAt(
  bundle: Bundle,
  cellIndex: number,
): Neighbourhood | null {
  const position = bundle.neighbourhoodOf?.[cellIndex];
  if (position === null || position === undefined) return null;
  return bundle.manifest.neighbourhoods?.[position] ?? null;
}

/**
 * The columns with `OUT_OF_REACH` in the travel indicator that the manifest's `travel` names, where
 * the file has no value: the build leaves one out only where there is no way to a station or from
 * it to a place.
 */
export function withOutOfReach(
  manifest: Manifest,
  columns: Record<string, Value[]>,
): Record<string, Value[]> {
  const id = manifest.travel?.indicator;
  const column = manifest.indicators.find((i) => i.id === id)?.column;
  if (!column) return columns;
  return {
    ...columns,
    [column]: columns[column].map((value) => value ?? OUT_OF_REACH),
  };
}

const fewHomesCache = new WeakMap<Bundle, Uint8Array>();

/**
 * 1 for each cell with few or no homes (fewer than the manifest's minimum), such as a park, an
 * airport or an industrial estate, and 0 for each place where people live. Without a count of
 * homes, every cell is a place where people live.
 */
export function fewHomes(bundle: Bundle): Uint8Array {
  const known = fewHomesCache.get(bundle);
  if (known) return known;
  const out = new Uint8Array(bundle.cells.length);
  const minimum = bundle.manifest.homes?.minimum;
  if (minimum !== undefined && bundle.homes) {
    bundle.homes.forEach((count, i) => {
      if (count < minimum) out[i] = 1;
    });
  }
  fewHomesCache.set(bundle, out);
  return out;
}

export type Fetcher = (url: string) => Promise<Response>;

async function get(fetcher: Fetcher, url: string): Promise<Response> {
  const reply = await fetcher(url);
  if (!reply.ok) throw new Error(`Could not load ${url} (${reply.status})`);
  return reply;
}

/**
 * Loads the newest bundle of a region from `${baseUrl}/${region}/`: `latest.json` names the version,
 * and the version's folder holds `manifest.json` and `cells.parquet`. Everything stays in the
 * browser: the app only reads these static files.
 */
export async function loadBundle(
  baseUrl: string,
  region: string,
  fetcher: Fetcher = (url) => fetch(url),
): Promise<Bundle> {
  const root = `${baseUrl}/${region}`;
  const { version } = (await (
    await get(fetcher, `${root}/latest.json`)
  ).json()) as { version: string };
  const manifest = (await (
    await get(fetcher, `${root}/${version}/manifest.json`)
  ).json()) as Manifest;
  if (manifest.format_version !== FORMAT_VERSION) {
    throw new Error(
      `The bundle's format is ${manifest.format_version}, which this app cannot read`,
    );
  }
  const file = await (
    await get(fetcher, `${root}/${version}/cells.parquet`)
  ).arrayBuffer();
  const rows = (await parquetReadObjects({ file })) as Record<string, Value>[];

  const cells = rows.map((row) => row.cell as Cell);
  const columns: Record<string, Value[]> = {};
  for (const indicator of manifest.indicators) {
    // A choice indicator has a column for each option, and none of its own.
    const named = indicator.options?.map((o) => o.column) ?? [indicator.column];
    for (const column of named) {
      // Parquet reads a whole-number column as big integers, which no arithmetic here takes.
      columns[column] = rows.map((row) => {
        const value = row[column] ?? null;
        return typeof value === "bigint" ? Number(value) : value;
      });
    }
  }
  const named = rows.map((row) => {
    const position = row.neighbourhood;
    return position === null || position === undefined
      ? null
      : Number(position);
  });
  const homesColumn = manifest.homes?.column;
  const homes = homesColumn
    ? rows.map((row) => Number(row[homesColumn] ?? 0))
    : undefined;
  return {
    manifest,
    cells,
    columns: withOutOfReach(manifest, columns),
    neighbourhoodOf: named,
    homes,
    folder: `${root}/${version}`,
  };
}
