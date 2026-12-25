"""Woods that the public may walk in (dataset `woods-for-all`), from the Forestry Commission.

The Commission reads the woods of the National Forest Inventory against the records of who lets the
public in: access land, the Woodland Trust, the National Trust, the RSPB, Forestry England and
others. A wood with no such record is "no known public access" and is not asked for. Open
Government Licence v3.0.
"""

from pathlib import Path

import geopandas as gpd
import numpy as np
import shapely

from atlas.datasets.countries.gb.arcgis import Bounds, fetch_features

SERVICE = (
    "https://services2.arcgis.com/mHXjwgl3OARRqqD4/arcgis/rest/services/"
    "Woods_For_All/FeatureServer/0/query"
)
OPEN = "access='public access'"
# Metres. Through a private wood, the dataset marks a strip of 10 m on each side of a public right
# of way, which is a path and not a wood to walk in. Land narrower than twice this is dropped.
STRIP = 11.0


def fetch(data_dir: Path, bounds: Bounds) -> Path:
    """Downloads the woods open to the public that touch `bounds` (x min, y min, x max, y max, in
    metres of British National Grid) to `data/raw/forestry-commission/`, once, and returns the
    GeoJSON file."""
    return fetch_features(
        data_dir,
        "woods-for-all-open",
        SERVICE,
        "access",
        bounds,
        folder="forestry-commission",
        where=OPEN,
        decimals=1,
    )


def read_woods(path: Path) -> np.ndarray:
    """The outlines of the woods in British National Grid, without the strips along rights of way.
    The dataset cuts a wood into many parts, so the parts are put together first: a strip inside an
    open wood is then a part of that wood."""
    parts = np.asarray(gpd.read_file(path).geometry)
    # Rounded coordinates can fold a sliver into a line, which is dropped.
    valid = shapely.make_valid(parts, method="structure", keep_collapsed=False)
    whole = shapely.get_parts(shapely.union_all(shapely.buffer(valid, 0)))
    core = shapely.buffer(whole, -STRIP, quad_segs=2)
    woods = shapely.buffer(core[~shapely.is_empty(core)], STRIP, quad_segs=2)
    return shapely.get_parts(woods)
