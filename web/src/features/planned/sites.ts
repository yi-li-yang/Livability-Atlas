import { gridDisk } from "h3-js";
import { parquetReadObjects } from "hyparquet";
import { type Bundle, type Fetcher, neighbourhoodAt } from "../../data/bundle";

/**
 * How far a site has come: being built, with permission and not started, asked for, or with a
 * permission that ran out in the last year.
 */
export type Stage = "building" | "permission" | "waiting" | "lapsed";

/** The stages that the map draws, in the order the legend lists them, and the app's name of each. */
export const STAGES: readonly { id: Stage; name: string }[] = [
  { id: "building", name: "Being built" },
  { id: "permission", name: "Has permission" },
  { id: "waiting", name: "Waiting for a decision" },
];

/** A site where something is going to be built (manifest.py says what each field holds). */
export interface PlannedSite {
  name: string;
  borough: string;
  ref: string;
  stage: Stage;
  lat: number;
  lng: number;
  /** Null where the site has homes and the records do not say how many. */
  homes: number | null;
  left: number | null;
  rooms: number;
  rooms_left: number;
  counted: number;
  floorspace: number | null;
  storeys: number | null;
  since: string | null;
}

const number = (value: unknown): number | null =>
  value === null || value === undefined ? null : Number(value);

/** Loads the sites, or none where the bundle's manifest names no file of them. */
export async function loadSites(
  bundle: Bundle,
  fetcher: Fetcher = (url) => fetch(url),
): Promise<PlannedSite[]> {
  const planned = bundle.manifest.planned_sites;
  if (!planned || !bundle.folder) return [];
  const url = `${bundle.folder}/${planned.file}`;
  const reply = await fetcher(url);
  if (!reply.ok) throw new Error(`Could not load ${url} (${reply.status})`);
  const rows = await parquetReadObjects({ file: await reply.arrayBuffer() });
  return rows.map((row) => ({
    name: String(row.name ?? ""),
    borough: String(row.borough ?? ""),
    ref: String(row.ref ?? ""),
    stage: row.stage as Stage,
    lat: Number(row.lat),
    lng: Number(row.lng),
    homes: number(row.homes),
    left: number(row.left),
    rooms: Number(row.rooms),
    rooms_left: Number(row.rooms_left),
    counted: Number(row.counted),
    floorspace: number(row.floorspace),
    storeys: number(row.storeys),
    since: row.since === null ? null : String(row.since),
  }));
}

/** The sites the map draws: a permission that ran out is only told of in a hex cell's reasons. */
export const drawn = (sites: readonly PlannedSite[]): readonly PlannedSite[] =>
  sites.filter((site) => site.stage !== "lapsed");

/**
 * The council whose records of larger sites are old and that a hex cell's 500 m reach into, and the
 * month those end: the cell's own, or else one within two hex cells (about 600 m).
 */
export function oldRecordsNear(
  bundle: Bundle,
  index: number,
): { council: string; until: string } | undefined {
  const old = bundle.manifest.planned_sites?.old_records ?? {};
  if (!Object.keys(old).length) return undefined;
  // The pipeline measures to the boundary, and leaves out the total of the cells that it reaches.
  const total = bundle.columns.planned_homes?.[index];
  if (total !== null && total !== undefined) return undefined;
  const near = new Set(gridDisk(bundle.cells[index], 2));
  const councils = [
    neighbourhoodAt(bundle, index)?.area,
    ...bundle.cells.map((cell, i) =>
      near.has(cell) ? neighbourhoodAt(bundle, i)?.area : undefined,
    ),
  ];
  const council = councils.find((name) => name && old[name]);
  return council ? { council, until: old[council] } : undefined;
}

const METRES_A_DEGREE = 111_320;

/** The metres between two places, in a straight line. Flat, which is right within a city. */
function metresBetween(
  a: { lat: number; lng: number },
  b: { lat: number; lng: number },
): number {
  const north = (a.lat - b.lat) * METRES_A_DEGREE;
  const east =
    (a.lng - b.lng) *
    METRES_A_DEGREE *
    Math.cos((((a.lat + b.lat) / 2) * Math.PI) / 180);
  return Math.hypot(north, east);
}

/** The sites within `radius` metres of a point, nearest first, each with how far it is. */
export function sitesNear(
  sites: readonly PlannedSite[],
  point: { lat: number; lng: number },
  radius: number,
): { site: PlannedSite; metres: number }[] {
  return sites
    .map((site) => ({ site, metres: metresBetween(site, point) }))
    .filter(({ metres }) => metres <= radius)
    .sort((a, b) => a.metres - b.metres);
}

const wholeNumber = new Intl.NumberFormat("en-GB");

const counted = (n: number, one: string, many: string): string =>
  `${wholeNumber.format(n)} ${n === 1 ? one : many}`;

/** The homes and the rooms of a site, as "243 homes and 1,374 student or shared-living rooms". */
function placesToLive(site: PlannedSite): string {
  const { homes, left, rooms, rooms_left } = site;
  if (homes === null || left === null) return "number of homes not recorded";
  const some = left + rooms_left < homes + rooms;
  const of = (remain: number) =>
    some ? `${wholeNumber.format(remain)} of ` : "";
  const parts: string[] = [];
  if (homes) parts.push(of(left) + counted(homes, "home", "homes"));
  if (rooms)
    parts.push(
      of(rooms_left) +
        counted(
          rooms,
          "student or shared-living room",
          "student or shared-living rooms",
        ),
    );
  if (!parts.length) return "no homes";
  const what = parts.join(" and ");
  switch (site.stage) {
    case "waiting":
      return `${what} asked for`;
    case "lapsed":
      return `${what} allowed`;
    default:
      return some ? `${what} still to be built` : `${what} to be built`;
  }
}

/** What a site will hold, as "340 of 900 homes still to be built, up to 12 storeys". */
export function whatIsComing(site: PlannedSite): string {
  const parts = [placesToLive(site)];
  if (site.floorspace)
    parts.unshift(`${wholeNumber.format(site.floorspace)} m² of floorspace`);
  if (site.storeys)
    parts.push(
      site.storeys === 1 ? "1 storey" : `up to ${site.storeys} storeys`,
    );
  return parts.join(", ");
}

const MONTHS =
  "January February March April May June July August September October November December".split(
    " ",
  );

/** A month such as 2024-06 as "June 2024", or nothing where there is none. */
export function monthText(month: string | null): string {
  const [year, number] = (month ?? "").split("-");
  return year && number ? `${MONTHS[Number(number) - 1]} ${year}` : "";
}

/** "Being built, permission in June 2024": the stage, and since when. */
export function stageText(site: PlannedSite): string {
  const when = monthText(site.since);
  if (site.stage === "lapsed")
    return `Permission ran out in ${when}, and no start is on record`;
  const name = STAGES.find((s) => s.id === site.stage)?.name ?? "";
  if (!when) return name;
  return site.stage === "building"
    ? `${name}, permission in ${when}`
    : `${name} since ${when}`;
}

/** The day the records were taken, as "23 December 2026". */
export function dayText(day: string): string {
  const [year, month, date] = day.split("-").map(Number);
  return `${date} ${MONTHS[month - 1]} ${year}`;
}

/**
 * The radius a site is drawn with, in metres on the ground: its area follows its homes still to be
 * built, with several rooms to a home, so that twice the homes look twice as much. The map keeps it between a dot and a disc.
 */
export function siteRadius(site: PlannedSite): number {
  return 12 * Math.sqrt(Math.max(site.counted, 10));
}
