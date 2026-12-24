import json

import h3
from pyproj import Transformer
from shapely.geometry import box, mapping
from shapely.ops import transform

from atlas.datasets.countries.gb import ons_local_authorities

TO_BNG = Transformer.from_crs("EPSG:4326", "EPSG:27700", always_xy=True)
TO_WGS84 = Transformer.from_crs("EPSG:27700", "EPSG:4326", always_xy=True)
CELL = h3.latlng_to_cell(51.4, 0.02, 9)
X, Y = TO_BNG.transform(*h3.cell_to_latlng(CELL)[::-1])


def test_a_cell_across_the_boundary_is_near_a_district(tmp_path):
    def district(code: str, west: float) -> dict:
        land = transform(TO_WGS84.transform, box(X + west, Y - 900, X + west + 900, Y + 900))
        return {"properties": {"LAD25CD": code}, "geometry": mapping(land)}

    path = tmp_path / "london.geojson"
    path.write_text(json.dumps({"features": [district("E1", -500), district("E2", 450)]}), "utf-8")
    assert ons_local_authorities.near(path, [CELL], {"E1"}, 500) == [True]  # it lies inside
    assert ons_local_authorities.near(path, [CELL], {"E2"}, 500) == [True]
    assert ons_local_authorities.near(path, [CELL], {"E2"}, 400) == [False]
