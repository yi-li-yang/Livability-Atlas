"""The ONS's private rents in London by borough and postcode district (dataset
`ons-london-rents-by-district`): the count and the median of a year's rents, by number of
bedrooms. Open Government Licence v3.0.

The release is pinned: each has its own address, and a build reads the same file until the release
is changed here.
"""

from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

from atlas.fetch import download

RELEASE = "3389privaterentalmarketinlondonapril2025tomarch2026/londonrentalstatsaccessibleq12026"
URL = (
    "https://www.ons.gov.uk/file?uri=/economy/inflationandpriceindices/adhocs/" + RELEASE + ".xlsx"
)
BOROUGHS, DISTRICTS = "2", "3"  # the sheets
# Homes of one to three bedrooms: 88% of the rents. A room or a studio is another kind of home, and
# "four or more" mixes sizes, so its median follows the mix.
SIZES = ("One Bedroom", "Two Bedrooms", "Three Bedrooms")


def fetch(data_dir: Path) -> Path:
    """Downloads the workbook to `data/raw/ons-rents/` once (about 130 kB)."""
    target = data_dir / "raw" / "ons-rents" / "london-2026-03.xlsx"
    download(URL, target)
    return target


def read_rents(path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The rents by borough and by postcode district: the `area` (a borough's name, or a district
    such as SW16), the `bedrooms`, the `count` of rents (rounded to 10 by the ONS) and the `median`
    in pounds a month. An area whose rents the ONS holds back has no row."""
    book = load_workbook(path, read_only=True, data_only=True)
    tables = [_table(book[sheet].iter_rows(values_only=True)) for sheet in (BOROUGHS, DISTRICTS)]
    book.close()
    return tables[0], tables[1]


def _table(rows) -> pd.DataFrame:
    found = [
        (row[0], row[1], float(row[2]), float(row[5]))
        for row in rows
        if len(row) > 5
        and row[1] in SIZES
        and isinstance(row[2], int | float)
        and isinstance(row[5], int | float)
    ]
    return pd.DataFrame(found, columns=["area", "bedrooms", "count", "median"])
