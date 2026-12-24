const MONTHS =
  "January February March April May June July August September October November December".split(
    " ",
  );

/** A month such as 2024-06 as "June 2024", or nothing where there is none. */
export function monthText(month: string | null): string {
  const [year, number] = (month ?? "").split("-");
  return year && number ? `${MONTHS[Number(number) - 1]} ${year}` : "";
}

/** A day such as 2026-12-23 as "23 December 2026". */
export function dayText(day: string): string {
  const [year, month, date] = day.split("-").map(Number);
  return `${date} ${MONTHS[month - 1]} ${year}`;
}
