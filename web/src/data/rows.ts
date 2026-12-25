import { parquetReadObjects } from "hyparquet";
import type { Bundle, Fetcher } from "./bundle";

/** The rows of one of a bundle's own files beside `cells.parquet`, which its manifest names. */
export async function loadRows(
  bundle: Bundle,
  file: string,
  fetcher: Fetcher = (url) => fetch(url),
): Promise<Record<string, unknown>[]> {
  const url = `${bundle.folder}/${file}`;
  const reply = await fetcher(url);
  if (!reply.ok) throw new Error(`Could not load ${url} (${reply.status})`);
  return (await parquetReadObjects({
    file: await reply.arrayBuffer(),
  })) as Record<string, unknown>[];
}

/** A cell of such a table as a number (Parquet reads whole numbers as big integers), or null. */
export const numberOrNull = (value: unknown): number | null =>
  value === null || value === undefined ? null : Number(value);

/** A cell of such a table as text, or null. */
export const textOrNull = (value: unknown): string | null =>
  value === null || value === undefined ? null : String(value);

/**
 * Where each cell's run of rows starts, for a table in the order of the cells: cell `i` has the
 * rows from `starts[i]` up to `starts[i + 1]`.
 */
export function runsByCell(
  rows: readonly Record<string, unknown>[],
  cellCount: number,
): Int32Array {
  const starts = new Int32Array(cellCount + 1);
  for (const row of rows) starts[Number(row.cell) + 1] += 1;
  for (let i = 0; i < cellCount; i++) starts[i + 1] += starts[i];
  return starts;
}
