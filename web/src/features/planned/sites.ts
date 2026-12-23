import { parquetReadObjects } from "hyparquet";
import type { Bundle, Fetcher } from "../../data/bundle";

/** How far a site has come: being built, with permission and not started, or asked for. */
export type Stage = "building" | "permission" | "waiting";

/** The stages in the order the legend lists them, and what the app calls each. */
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
  homes: number;
  left: number;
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
    homes: Number(row.homes),
    left: Number(row.left),
    floorspace: number(row.floorspace),
    storeys: number(row.storeys),
    since: row.since === null ? null : String(row.since),
  }));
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

/** What a site will hold, as "340 of 900 homes still to be built, up to 12 storeys". */
export function whatIsComing(site: PlannedSite): string {
  const homes = wholeNumber.format(site.homes);
  const few =
    site.homes === 0
      ? "no homes"
      : `${homes} ${site.homes === 1 ? "home" : "homes"}`;
  const parts = [
    site.floorspace
      ? `${wholeNumber.format(site.floorspace)} m² of floorspace, ${few}`
      : site.stage === "waiting"
        ? `${homes} homes asked for`
        : site.left < site.homes
          ? `${wholeNumber.format(site.left)} of ${homes} homes still to be built`
          : `${homes} homes to be built`,
  ];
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

/** "Being built, permission in June 2024": the stage, and since when. */
export function stageText(site: PlannedSite): string {
  const name = STAGES.find((s) => s.id === site.stage)?.name ?? "";
  const [year, month] = (site.since ?? "").split("-");
  if (!year || !month) return name;
  const when = `${MONTHS[Number(month) - 1]} ${year}`;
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
 * built, so that twice the homes look twice as much. The map keeps it between a dot and a disc.
 */
export function siteRadius(site: PlannedSite): number {
  return 12 * Math.sqrt(Math.max(site.left, 10));
}
