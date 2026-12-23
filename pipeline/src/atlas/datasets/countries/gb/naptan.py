"""The stops and stations of Great Britain, from the Department for Transport's NaPTAN (dataset
`naptan`). Open Government Licence v3.0."""

from pathlib import Path

import pandas as pd

from atlas.fetch import download

URL = "https://naptan.api.dft.gov.uk/v1/access-nodes?dataFormat=csv"
# The stop types of a station and of a way into one, for rail and for the metro (Tube, DLR, tram).
STATIONS = ("RLY", "MET")
ENTRANCES = ("RSE", "TMU")


def fetch(data_dir: Path) -> Path:
    """Downloads the national file to `data/raw/naptan/` once (about 100 MB), and returns it."""
    target = data_dir / "raw" / "naptan" / "naptan.csv"
    download(URL, target)
    return target


def read_stations(path: Path) -> pd.DataFrame:
    """The stations and the active entrances to them, with `code`, `entrance` (whether it is an
    entrance), `Easting` and `Northing`.

    The code is the part of the ATCO code that says which station it is: `ZZLUEPK` for the station
    `9400ZZLUEPK` and for its entrance `4900ZZLUEPK1`. Stations that are not active are kept, so
    that an entrance to one can be told from an entrance to a station nearby. The place is in metres
    of British National Grid, because some stations have no longitude or latitude (Barking
    Riverside, for one)."""
    frame = pd.read_csv(
        path,
        usecols=["ATCOCode", "StopType", "Status", "Easting", "Northing"],
        encoding="utf-8",
        dtype={"ATCOCode": str},
    )
    is_station = frame["StopType"].isin(list(STATIONS))
    is_entrance = frame["StopType"].isin(list(ENTRANCES)) & (frame["Status"] == "active")
    kept = frame.loc[is_station | is_entrance].dropna()
    entrance = [kind in ENTRANCES for kind in kept["StopType"]]
    return pd.DataFrame(
        {
            "code": [
                atco[4:].rstrip("0123456789") if door else atco[4:]
                for atco, door in zip(kept["ATCOCode"], entrance, strict=True)
            ],
            "entrance": entrance,
            "Easting": kept["Easting"].to_numpy(dtype=float),
            "Northing": kept["Northing"].to_numpy(dtype=float),
        }
    )
