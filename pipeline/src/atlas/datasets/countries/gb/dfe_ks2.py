"""How well pupils do in each primary school at the end of year 6 (dataset `dfe-ks2-performance`),
from the Department for Education's key stage 2 performance tables, through its open statistics
API. Open Government Licence v3.0.

Two of the publication's data sets are read. The schools' results have a row for each school, year,
subject and group of pupils. The schools' information has a row for each school, with the number of
pupils in year 6 in the latest year and in the two years before it. The Department works out a
result again under the school's present number (URN), so a school that became an academy keeps its
earlier years.
"""

from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.csv as pacsv

from atlas.datasets.countries.gb.dfe_ks4 import numbers, open_table
from atlas.fetch import download

RESULTS = "019afee4-e5d0-72f9-9a8f-d7a1a56eac1d"
SCHOOLS = "019afee4-ba17-73cb-85e0-f88c101bb734"
URL = "https://api.education.gov.uk/statistics/v1/data-sets/{data_set}/csv"
SUBJECT = "Reading, writing and maths"
REACHED = "expected_standard_pupil_percent"
# The pupils in year 6 in the latest year, a year before it, and two years before it.
PUPILS = (
    "published_eligible_pupil_number",
    "eligible_pupil_count_minus1year",
    "eligible_pupil_count_minus2years",
)


def fetch(data_dir: Path) -> tuple[Path, Path]:
    """Downloads the results (about 390 MB once unpacked) and the schools' information (6 MB) to
    `data/raw/dfe/` once, and returns them."""
    folder = data_dir / "raw" / "dfe"
    results, schools = folder / "ks2-schools.csv.gz", folder / "ks2-school-information.csv.gz"
    download(URL.format(data_set=RESULTS), results)
    download(URL.format(data_set=SCHOOLS), schools)
    return results, schools


def read_results(results: Path, schools: Path) -> pd.DataFrame:
    """The percentage of each school's year 6 pupils who reached the expected standard in all of
    reading, writing and maths (`expected`), over the latest three years together: each year counts
    by its pupils, and `pupils` is their number. The Department publishes the same figure as the
    school's three-year average. A year with no figure (suppressed, or before the school opened) is
    left out, and so is a school with none. `years` holds the years that have a figure, oldest first
    (202526 for 2025/26), and `latest` is the figure of the last of them. Indexed by URN, with
    `LAESTAB`."""
    known = _read(schools, ["time_period", "school_urn", "school_laestab", *PUPILS])
    table = _read(
        results,
        ["time_period", "school_urn", "breakdown", "subject", REACHED],
        only={"breakdown": "Total", "subject": SUBJECT},
    )
    years = sorted(set(table["time_period"]), reverse=True)[: len(PUPILS)]
    if set(known["time_period"]) != {years[0]}:
        raise ValueError(f"the schools' information is not for {years[0]}, the results' last year")
    urn = pd.Index(known["school_urn"].astype(int), name="URN")
    reached, pupils = np.zeros(len(known)), np.zeros(len(known))
    latest = np.full(len(known), np.nan)
    with_figure: list[tuple[int, ...]] = [()] * len(known)
    for year, column in zip(years, PUPILS, strict=False):
        rows = table.loc[table["time_period"] == year]
        share = pd.Series(
            numbers(rows[REACHED].to_numpy()), index=rows["school_urn"].astype(int)
        ).reindex(urn)
        count = numbers(known[column].to_numpy())
        given = share.notna().to_numpy() & (count > 0)
        reached[given] += share.to_numpy()[given] * count[given]
        pupils[given] += count[given]
        newest = given & np.isnan(latest)  # the years run backwards from the latest
        latest[newest] = share.to_numpy()[newest]
        for i in np.flatnonzero(given):
            with_figure[i] = (int(year), *with_figure[i])
    found = pd.DataFrame(
        {
            "LAESTAB": numbers(known["school_laestab"].to_numpy()),
            "expected": reached / np.where(pupils > 0, pupils, np.nan),
            "pupils": pupils,
            "years": pd.Series(with_figure, index=urn, dtype=object),
            "latest": latest,
        },
        index=urn,
    )
    return found.loc[found["pupils"] > 0]


def _read(path: Path, columns: list[str], only: dict[str, str] | None = None) -> pd.DataFrame:
    """The columns of a table as text, with only the rows that hold the values of `only`. The table
    is read piece by piece, since the results' rows for every subject would fill the memory."""
    options = pacsv.ConvertOptions(
        include_columns=columns, column_types={c: pa.string() for c in columns}
    )
    kept = []
    with pacsv.open_csv(open_table(path), convert_options=options) as reader:
        for batch in reader:
            piece = batch.to_pandas()
            for column, value in (only or {}).items():
                piece = piece.loc[piece[column] == value]
            kept.append(piece)
    return pd.concat(kept, ignore_index=True)
