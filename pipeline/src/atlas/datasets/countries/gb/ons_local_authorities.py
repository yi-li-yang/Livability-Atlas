"""The ONS's boundaries of local authority districts, which include London's boroughs (dataset
`ons-local-authority-boundaries`), fetched for the districts of one region. Open Government
Licence v3.0, with credits to the ONS and the Ordnance Survey."""

import json
from pathlib import Path
from urllib.parse import urlencode

import h3
import numpy as np
import shapely
from pyproj import Transformer
from shapely.geometry import shape

from atlas.fetch import download

SERVICE = (
    "https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/"
    "Local_Authority_Districts_DEC_2025_Boundaries_UK_BGC/FeatureServer/0/query"
)
CODE_FIELD = "LAD25CD"
NAME_FIELD = "LAD25NM"
# The start of the ONS codes of a region's districts: London's boroughs are E09.
CODE_PREFIXES = {"london": "E09"}
TO_BNG = Transformer.from_crs("EPSG:4326", "EPSG:27700", always_xy=True)


def url(region_id: str) -> str:
    """The query for a region's districts, as GeoJSON in longitude and latitude (WGS 84)."""
    query = {
        "where": f"{CODE_FIELD} LIKE '{CODE_PREFIXES[region_id]}%'",
        "outFields": f"{CODE_FIELD},{NAME_FIELD}",
        "outSR": 4326,
        "f": "geojson",
    }
    return f"{SERVICE}?{urlencode(query)}"


def fetch(data_dir: Path, region_id: str) -> Path:
    """Downloads the region's districts to `data/raw/ons-local-authorities/` once."""
    path = data_dir / "raw" / "ons-local-authorities" / f"{region_id}.geojson"
    download(url(region_id), path)
    return path


def codes(path: Path) -> dict[str, str]:
    """The ONS code of each district, by its name."""
    collection = json.loads(path.read_text(encoding="utf-8"))
    return {
        f["properties"][NAME_FIELD]: f["properties"][CODE_FIELD] for f in collection["features"]
    }


def names(path: Path) -> dict[str, str]:
    """The name of each district, by its ONS code."""
    collection = json.loads(path.read_text(encoding="utf-8"))
    return {
        f["properties"][CODE_FIELD]: f["properties"][NAME_FIELD] for f in collection["features"]
    }


def borough_of(path: Path, cells: list[str]) -> dict[str, str | None]:
    """The ONS code of the district that holds each cell's centre, or None for a cell in none."""
    collection = json.loads(path.read_text(encoding="utf-8"))
    centres = np.array([h3.cell_to_latlng(cell) for cell in cells])
    lat, lng = centres[:, 0], centres[:, 1]
    owner: list[str | None] = [None] * len(cells)
    for feature in collection["features"]:
        inside = shapely.contains_xy(shape(feature["geometry"]), lng, lat)
        for index in np.flatnonzero(inside):
            owner[index] = feature["properties"][CODE_FIELD]
    return dict(zip(cells, owner, strict=True))


def _to_bng(lng_lat: np.ndarray) -> np.ndarray:
    return np.column_stack(TO_BNG.transform(lng_lat[:, 0], lng_lat[:, 1]))


def near(path: Path, cells: list[str], codes: set[str], metres: float) -> list[bool]:
    """Whether any land of the districts `codes` lies within so many metres of each cell's centre,
    in a straight line."""
    collection = json.loads(path.read_text(encoding="utf-8"))
    land = [
        shapely.transform(shape(f["geometry"]), _to_bng)
        for f in collection["features"]
        if f["properties"][CODE_FIELD] in codes
    ]
    centres = np.array([h3.cell_to_latlng(cell) for cell in cells])
    x, y = TO_BNG.transform(centres[:, 1], centres[:, 0])
    return (shapely.distance(shapely.points(x, y), shapely.union_all(land)) <= metres).tolist()
