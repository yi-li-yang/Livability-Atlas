"""Every home on the council tax list by its type, for each LSOA (dataset `voa-dwellings`).

Table CTSOP3.1 of the Valuation Office's "Council Tax: stock of properties", at 31 March 2026. It
counts every dwelling with a council tax band, lived in or empty, rounded to the nearest 10. The
release is pinned: each year's file has its own address. Open Government Licence v3.0.
"""

import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from atlas.fetch import download

URL = "https://assets.publishing.service.gov.uk/media/6ab2566afe72ed1e2b02ee4c/CTSOP_3_1__1_.zip"
HOUSES = (
    "bungalow_total",
    "house_terraced_total",
    "house_semi_total",
    "house_detached_total",
)
FLATS = ("flat_mais_total",)
FEW = "[c]"  # one to four homes, which the table does not say
FEW_HOMES = 2.0


def fetch(data_dir: Path) -> Path:
    """Downloads the table to `data/raw/voa/` once, and returns the zip."""
    archive = data_dir / "raw" / "voa" / "ctsop-3-1-2026.zip"
    download(URL, archive)
    return archive


def read_counts(path: Path) -> pd.DataFrame:
    """For each 2021 LSOA, indexed by its code: the number of `houses` (bungalows are among them)
    and of `flats` (maisonettes are among them). Annexes, mobile homes and homes of a type the
    office does not know are neither (1% of London's)."""
    kinds = [*HOUSES, *FLATS]
    with zipfile.ZipFile(path) as archive:
        name = next(n for n in archive.namelist() if n.endswith(".csv"))
        with archive.open(name) as file:
            table = pd.read_csv(
                file,
                encoding="utf-8-sig",
                usecols=["geography", "ecode", "band", *kinds],
                dtype=str,
            )
    table = table.loc[(table["geography"] == "LSOA") & (table["band"] == "All")]
    numbers = {
        kind: np.array([FEW_HOMES if n == FEW else float(n) for n in table[kind]]) for kind in kinds
    }
    return pd.DataFrame(
        {
            "houses": sum(numbers[k] for k in HOUSES),
            "flats": sum(numbers[k] for k in FLATS),
        },
        index=pd.Index(table["ecode"], name="LSOA21CD"),
    )
