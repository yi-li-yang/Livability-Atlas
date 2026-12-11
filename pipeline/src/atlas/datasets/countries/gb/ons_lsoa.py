"""The 2021 lower layer super output areas of England and Wales (dataset `ons-lsoa-boundaries`).

Each LSOA is the union of its output areas, taken from the ONS's generalised, clipped output area
boundaries (BGC), whose layer names each output area's LSOA. The ONS retired its generalised,
clipped LSOAs in December 2026, and output areas nest exactly in LSOAs, so the union keeps the same
20 m generalisation and the same clipping to the coastline. The Business Register and Employment
Survey publishes its figures for these 2021 areas. Open Government Licence v3.0, with OS data
under Crown copyright.
"""

from pathlib import Path
from typing import cast

import geopandas as gpd

from atlas.datasets.countries.gb import output_areas
from atlas.datasets.countries.gb.arcgis import Bounds, fetch_features


def fetch(data_dir: Path, bounds: Bounds) -> Path:
    """Downloads the output areas that touch `bounds`, each with its LSOA, to
    `data/raw/census/`, once, and returns the file."""
    return fetch_features(data_dir, "lsoa-2021", output_areas.SERVICE, "LSOA21CD", bounds)


def read_boundaries(path: Path) -> gpd.GeoDataFrame:
    """The areas as a table with `LSOA21CD` and a geometry in British National Grid: the output
    areas of each LSOA joined into one shape."""
    pieces = gpd.read_file(path).set_crs("EPSG:27700", allow_override=True)
    areas = pieces[["LSOA21CD", "geometry"]].dissolve(by="LSOA21CD", as_index=False)
    return cast(gpd.GeoDataFrame, areas[["LSOA21CD", "geometry"]])
