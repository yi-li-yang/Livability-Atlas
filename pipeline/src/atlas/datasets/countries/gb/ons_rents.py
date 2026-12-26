"""The ONS's Price Index of Private Rents (dataset `ons-private-rents`): the average monthly
private rent in pounds for the UK, its countries, regions and local authorities. Open Government
Licence v3.0.

Each month's file has its own address, whose name does not follow a rule (`...statistics10.xlsx`
in November 2026), so a fetch takes the newest that the dataset's page links. The file is kept in
`data/raw/ons-pipr/`, so later builds read the same rents until it is deleted.
"""

import datetime
import re
from pathlib import Path

from openpyxl import load_workbook

from atlas.fetch import download, get_patiently

NAME = "priceindexofprivaterentsukmonthlypricestatistics"
PAGE = f"https://www.ons.gov.uk/economy/inflationandpriceindices/datasets/{NAME}"
# A link to one month's file: the day of its release, as "16december2026", and the file's name.
LINKED = re.compile(rf"/datasets/{NAME}/(\d{{1,2}}[a-z]+\d{{4}})/([\w.-]+\.xlsx)")
SHEET = "Table 1"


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


def read_rents(path: Path) -> dict[str, float]:
    """The average monthly rent (pounds) of each area, by ONS code, in its latest month that has
    a price."""
    book = load_workbook(path, read_only=True, data_only=True)
    latest: dict[str, tuple[datetime.datetime, float]] = {}
    header_seen = False
    for row in book[SHEET].iter_rows(values_only=True):
        if not header_seen:
            header_seen = row[0] == "Time period"
            continue
        month, code, price = row[0], row[1], row[7]
        if not isinstance(month, datetime.datetime) or not isinstance(price, int | float):
            continue
        if not isinstance(code, str):
            continue
        if code not in latest or month > latest[code][0]:
            latest[code] = (month, float(price))
    book.close()
    return {code: price for code, (_, price) in latest.items()}
