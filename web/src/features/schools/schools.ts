import type { Bundle, Fetcher } from "../../data/bundle";
import { monthText } from "../../data/dates";
import {
  loadRows,
  numberOrNull,
  runsByCell,
  textOrNull,
} from "../../data/rows";

/** A state school in one phase of schooling (manifest.py says what each field holds). */
export interface School {
  urn: number;
  phase: string;
  name: string;
  low_age: number | null;
  high_age: number | null;
  sex: string | null;
  faith: string | null;
  selective: boolean;
  result: number | null;
  years: readonly string[];
  latest: number | null;
  since: string | null;
  closes: string | null;
  walk_estimated: boolean;
}

/** The schools nearest to each hex cell, and what finds them. */
export interface NearestSchools {
  schools: readonly School[];
  /** Cell `i` has the links from `starts[i]` up to `starts[i + 1]`, nearest first in each phase. */
  starts: Int32Array;
  school: Int32Array;
  minutes: Uint8Array;
}

/**
 * Loads the schools nearest to each hex cell, or null where the bundle's manifest names none. The
 * app asks for them only once a user who counts schools opens a hex cell.
 */
export async function loadSchools(
  bundle: Bundle,
  fetcher?: Fetcher,
): Promise<NearestSchools | null> {
  const listed = bundle.manifest.schools;
  if (!listed || !bundle.folder) return null;
  const [schools, links] = await Promise.all([
    loadRows(bundle, listed.file, fetcher),
    loadRows(bundle, listed.nearest, fetcher),
  ]);
  return {
    schools: schools.map((row) => ({
      urn: Number(row.urn),
      phase: String(row.phase),
      name: String(row.name),
      low_age: numberOrNull(row.low_age),
      high_age: numberOrNull(row.high_age),
      sex: textOrNull(row.sex),
      faith: textOrNull(row.faith),
      selective: Boolean(row.selective),
      result: numberOrNull(row.result),
      years: (row.years as unknown[]).map(String),
      latest: numberOrNull(row.latest),
      since: textOrNull(row.since),
      closes: textOrNull(row.closes),
      walk_estimated: Boolean(row.walk_estimated),
    })),
    starts: runsByCell(links, bundle.cells.length),
    school: Int32Array.from(links, (link) => Number(link.school)),
    minutes: Uint8Array.from(links, (link) => Number(link.minutes)),
  };
}

/** The schools of one phase nearest to a hex cell, nearest first, with the minutes on foot. */
export function schoolsNear(
  nearest: NearestSchools,
  cell: number,
  phase: string,
): { school: School; minutes: number }[] {
  const found = [];
  for (let i = nearest.starts[cell]; i < nearest.starts[cell + 1]; i++) {
    const school = nearest.schools[nearest.school[i]];
    if (school.phase === phase)
      found.push({ school, minutes: nearest.minutes[i] });
  }
  return found;
}

/** The age at which the tests behind a primary school's result are taken. */
const TESTED_AT = 11;

/**
 * School years in words: "2023/24 to 2025/26" only where no year between them is missing, and else
 * each year by name.
 */
export function yearsText(years: readonly string[]): string {
  const [first, last] = [years[0], years[years.length - 1]];
  const start = (year: string) => Number(year.slice(0, 4));
  if (years.length > 2 && start(last) - start(first) === years.length - 1)
    return `${first} to ${last}`;
  return years.join(" and ");
}

/**
 * A school's result in words, with its years. Without one, only what is known: that its pupils
 * leave before the tests, or that the years we read have no final result, and since when it is
 * open in its present form. Never a reason that the Department does not give, and never that
 * nothing is published: its page shows a secondary school's newest result before it is final.
 */
export function resultText(school: School): string {
  const { result, years, latest, high_age } = school;
  const when = yearsText(years);
  if (result !== null) {
    if (school.phase === "secondary")
      return `${result.toFixed(1)} points at GCSE (Attainment 8), ${when}`;
    const share = `${Math.round(result)}% of pupils reached the expected standard in reading, writing and maths at 11`;
    return latest === null
      ? `${share}, ${when}`
      : `${share}, ${when} (${Math.round(latest)}% in ${years[years.length - 1]})`;
  }
  if (school.phase === "primary" && high_age !== null && high_age < TESTED_AT)
    return `No result: its pupils leave at ${high_age}, before the tests at 11`;
  const since = monthText(school.since);
  const none = `No final result for ${when}`;
  return since ? `${none}. In its present form since ${since}` : none;
}

/** Whom a school is for, from the register: its ages, and what narrows who can go there. */
export function whomFor(school: School): string {
  const { low_age, high_age, sex, faith, selective } = school;
  const parts: string[] = [];
  if (low_age !== null && high_age !== null)
    parts.push(`ages ${low_age} to ${high_age}`);
  if (sex) parts.push(`${sex} only`);
  if (faith) parts.push(faith);
  if (selective) parts.push("selects pupils by ability");
  const text = parts.join(", ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** The Department for Education's own page of a school: its results, inspections and admissions. */
export const officialPage = (school: School): string =>
  `https://find-compare-schools-colleges.service.gov.uk/school/${school.urn}`;
