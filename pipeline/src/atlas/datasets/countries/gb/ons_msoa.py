"""The 2021 middle layer super output areas (MSOAs) of England and Wales (dataset
`ons-msoa-boundaries`).

The ONS's full-resolution boundaries to the extent of the realm (BFE, version 8), served by its
ArcGIS service in British National Grid. They are not clipped to the coastline, so they cover the
tidal Thames: the ONS retired its generalised, clipped MSOAs in December 2026. Each MSOA has about
7,000 to 10,000 residents. Open Government Licence v3.0, with OS data
under Crown copyright.
"""

from pathlib import Path
from typing import cast

import geopandas as gpd

from atlas.datasets.countries.gb.arcgis import Bounds, fetch_features

SERVICE = (
    "https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/"
    "MSOA_2021_EW_BFE_V8_RUC/FeatureServer/3/query"
)


def fetch(data_dir: Path, bounds: Bounds) -> Path:
    """Downloads the MSOAs that touch `bounds` (x min, y min, x max, y max, in metres of British
    National Grid) to `data/raw/census/`, once, and returns the GeoJSON file."""
    return fetch_features(data_dir, "msoa", SERVICE, "MSOA21CD", bounds)


def read_boundaries(path: Path) -> gpd.GeoDataFrame:
    """The MSOAs as a table with `MSOA21CD` and a geometry in British National Grid."""
    areas = gpd.read_file(path).set_crs("EPSG:27700", allow_override=True)
    return cast(gpd.GeoDataFrame, areas[["MSOA21CD", "geometry"]])
