"""The public green spaces of Great Britain and the ways into them, from Ordnance Survey's OS Open
Greenspace (dataset `os-open-greenspace`). Open Government Licence v3.0.

The download is a zip holding one GeoPackage with two layers: `greenspace_site` (the areas, with
the function of each) and `access_point` (the ways in). The GeoPackage is
unpacked once, because reading it from inside the zip takes over a minute.
"""

import zipfile
from pathlib import Path
from typing import cast

import geopandas as gpd
import numpy as np
import pyogrio

from atlas.fetch import download

URL = "https://api.os.uk/downloads/v1/products/OpenGreenspace/downloads?area=GB&format=GeoPackage&redirect"
LAYER_FILE = "Data/opgrsp_gb.gpkg"
PARK = "Public Park Or Garden"
FIELD = "Playing Field"
# The functions that can be a green space to walk in. Play spaces and sports facilities are small
# or for members, and cemeteries and allotments are not for a walk.
FUNCTIONS = (PARK, FIELD)
Bounds = tuple[float, float, float, float]
ON_FOOT = ("Pedestrian", "Motor Vehicle And Pedestrian")


def fetch(data_dir: Path) -> Path:
    """Downloads the Great Britain file to `data/raw/greenspace/` once (about 60 MB), unpacks its
    GeoPackage beside it (about 140 MB), and returns that."""
    folder = data_dir / "raw" / "greenspace"
    archive = folder / "opgrsp_gb.zip"
    download(URL, archive)
    package = folder / "opgrsp_gb.gpkg"
    if not package.exists() or package.stat().st_mtime < archive.stat().st_mtime:
        with zipfile.ZipFile(archive) as unpacked, package.open("wb") as out:
            out.write(unpacked.read(LAYER_FILE))
    return package


def read_sites(path: Path, bounds: Bounds) -> gpd.GeoDataFrame:
    """The parks and playing fields that touch `bounds` (west, south, east, north, in metres of
    British National Grid), with their `function` and `name` (missing for many)."""
    sites = pyogrio.read_dataframe(
        path,
        layer="greenspace_site",
        columns=["function", "distinctive_name_1"],
        bbox=bounds,
    )
    sites = sites.loc[sites["function"].isin(FUNCTIONS)].reset_index(drop=True)
    return cast(gpd.GeoDataFrame, sites.rename(columns={"distinctive_name_1": "name"}))


def read_access_points(path: Path, bounds: Bounds) -> np.ndarray:
    """The easting and northing of each way in on foot to a green space of any kind, inside
    `bounds` (west, south, east, north, in metres of British National Grid)."""
    ways = pyogrio.read_dataframe(path, layer="access_point", columns=["access_type"], bbox=bounds)
    ways = ways.loc[ways["access_type"].isin(ON_FOOT)]
    return np.column_stack([ways.geometry.x.to_numpy(), ways.geometry.y.to_numpy()])
