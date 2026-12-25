"""The ONS's Price Index of Private Rents (dataset `ons-private-rents`): the average monthly
private rent in pounds for the UK, its countries, regions and local authorities, for all homes and
by number of bedrooms. Open Government Licence v3.0.

Each month's file has its own address, whose name does not follow a rule (`...statistics10.xlsx`
in November 2026), so a fetch takes the newest that the dataset's page links. The file is kept in
`data/raw/ons-pipr/`, so later builds read the same rents until it is deleted.
"""

import datetime
import re
from collections.abc import Sequence
from pathlib import Path

from openpyxl import load_workbook

from atlas.fetch import download, get_patiently

NAME = "priceindexofprivaterentsukmonthlypricestatistics"
PAGE = f"https://www.ons.gov.uk/economy/inflationandpriceindices/datasets/{NAME}"
# A link to one month's file: the day of its release, as "16december2026", and the file's name.
LINKED = re.compile(rf"/datasets/{NAME}/(\d{{1,2}}[a-z]+\d{{4}})/([\w.-]+\.xlsx)")
SHEET = "Table 1"
SIZES = ("one", "two", "three")  # bedrooms, as the headers of the prices by size name them


def newest_file() -> str:
    """The address of the newest workbook that the dataset's page links."""
    found = LINKED.findall(get_patiently(PAGE, timeout=60).text)
    if not found:
        raise RuntimeError(f"The ONS's page links no workbook of rents: {PAGE}")
    release, name = max(found, key=lambda link: datetime.datetime.strptime(link[0], "%d%B%Y"))
    path = PAGE.removeprefix("https://www.ons.gov.uk")
    return f"https://www.ons.gov.uk/file?uri={path}/{release}/{name}"


def fetch(data_dir: Path) -> Path:
    """Downloads the newest workbook to `data/raw/ons-pipr/` once (about 18 MB)."""
    target = data_dir / "raw" / "ons-pipr" / "pipr.xlsx"
    if not target.exists():
        download(newest_file(), target)
    return target


def price_column(headers: Sequence[object], size: str | None) -> int:
    """Where a row holds the rent in pounds: of all homes, or of those with `size` bedrooms."""
    words = [str(h or "").lower().split() for h in headers]
    for i, name in enumerate(words):
        if name[:2] != ["rental", "price"]:
            continue
        rest = name[2:]
        if (size is None and not rest) or (
            size is not None and rest[:1] == [size] and rest[1:2] and rest[1].startswith("bed")
        ):
            return i
    raise RuntimeError(f"The ONS's rents have no price for {size or 'all'} bedrooms: {headers}")


def read_rents(path: Path, size: str | None = None) -> dict[str, float]:
    """The average monthly rent (pounds) of each area, by ONS code, in its latest month that has
    a price: of all homes, or of those with one, two or three bedrooms (`SIZES`)."""
    book = load_workbook(path, read_only=True, data_only=True)
    latest: dict[str, tuple[datetime.datetime, float]] = {}
    column: int | None = None
    for row in book[SHEET].iter_rows(values_only=True):
        if column is None:
            if row[0] == "Time period":
                column = price_column(row, size)
            continue
        month, code, price = row[0], row[1], row[column]
        if not isinstance(month, datetime.datetime) or not isinstance(price, int | float):
            continue
        if not isinstance(code, str):
            continue
        if code not in latest or month > latest[code][0]:
            latest[code] = (month, float(price))
    book.close()
    return {code: price for code, (_, price) in latest.items()}
