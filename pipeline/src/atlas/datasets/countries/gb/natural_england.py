"""Land in England with rights of access older than the Countryside and Rights of Way Act 2000
(dataset `crow-section-15-land`), from Natural England.

Section 15 of the Act covers commons where an earlier law already gives the public the right to
walk, such as Epping Forest, Hayes Common and Chislehurst Common. Natural England's own analysis of
accessible green space counts this land. Open Government Licence v3.0.
"""

from pathlib import Path
from typing import cast

import geopandas as gpd

from atlas.datasets.countries.gb.arcgis import Bounds, fetch_features

SERVICE = (
    "https://services.arcgis.com/JJzESW51TqeY9uat/arcgis/rest/services/"
    "CRoW_Act_2000_Section_15_Land/FeatureServer/0/query"
)


def fetch(data_dir: Path, bounds: Bounds) -> Path:
    """Downloads the land that touches `bounds` (x min, y min, x max, y max, in metres of British
    National Grid) to `data/raw/natural-england/`, once, and returns the GeoJSON file."""
    return fetch_features(
        data_dir, "crow-section-15", SERVICE, "common", bounds, folder="natural-england"
    )


def read_areas(path: Path) -> gpd.GeoDataFrame:
    """The land as a table with a geometry in British National Grid."""
    areas = gpd.read_file(path).set_crs("EPSG:27700", allow_override=True)
    return cast(gpd.GeoDataFrame, areas[["geometry"]])
