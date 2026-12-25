import zipfile

import geopandas as gpd
import h3
import pandas as pd
import pytest
from pyproj import Transformer
from shapely.geometry import Polygon
from shapely.ops import transform

from atlas.catalogue.load import load_catalogue
from atlas.datasets.countries.gb import epc, hm_land_registry, ons_lsoa, voa_dwellings
from atlas.families import Context, discover
from atlas.families import home_types as family
from atlas.indicators import home_types
from atlas.paths import CATALOGUE_DIR

A = h3.latlng_to_cell(51.5136, -0.1337, 9)
B = sorted(h3.grid_ring(A, 1))[0]  # next to A
FAR = h3.latlng_to_cell(51.4214, -0.2056, 9)
TO_BNG = Transformer.from_crs("EPSG:4326", "EPSG:27700", always_xy=True).transform
KINDS = [
    "bungalow_total",
    "flat_mais_total",
    "house_terraced_total",
    "house_semi_total",
    "house_detached_total",
    "annexe",
    "all_properties",
]


def write_table(tmp_path, rows: list[str]):
    header = ",".join(["geography", "ba_code", "ecode", "area_name", "band", *KINDS])
    path = tmp_path / "ctsop.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("CTSOP_3_1/notes.xlsx", "x")
        archive.writestr(
            "CTSOP_3_1/CTSOP3_1_2026_03_31.csv", "\ufeff" + header + "\n" + "\n".join(rows) + "\n"
        )
    return path


def test_the_council_tax_list_counts_the_houses_and_flats_of_each_lsoa(tmp_path):
    path = write_table(
        tmp_path,
        [
            "MSOA,N/A,E02,An MSOA,All,500,500,500,500,500,0,2500",
            "LSOA,N/A,E01,One,All,10,300,[c],40,20,10,380",
            "LSOA,N/A,E01,One,A,0,300,0,0,0,0,300",  # one band of the same homes
        ],
    )
    counts = voa_dwellings.read_counts(path)
    assert counts.index.name == "LSOA21CD" and list(counts.index) == ["E01"]
    # "[c]" is one to four homes, taken as two.
    assert counts.loc["E01"].to_dict() == {"houses": 72.0, "flats": 300.0}


def test_the_council_tax_list_is_fetched_to_its_own_folder(tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(voa_dwellings, "download", lambda url, target: asked.append(target))
    path = voa_dwellings.fetch(tmp_path)
    assert asked == [path] and path.parent == tmp_path / "raw" / "voa"


def homes(rows: list[tuple[str, str, str | None, int]]) -> pd.DataFrame:
    """`n` homes for each (area, cell, property type, n)."""
    return pd.DataFrame(
        [(area, cell, kind) for area, cell, kind, n in rows for _ in range(n)],
        columns=["area", "cell", "property_type"],
    )


def listed(**areas: tuple[int, int]) -> pd.DataFrame:
    return pd.DataFrame.from_dict(areas, orient="index", columns=["houses", "flats"])


class TestTheShareOfHouses:
    def test_the_council_tax_list_puts_right_the_houses_that_never_got_a_certificate(self):
        # Half the area's houses have a certificate, and every flat has: 10 of 30 homes, but the
        # list has 20 houses and 20 flats.
        found = home_types.share_of_houses(
            homes([("o1", A, "House", 10), ("o1", A, "Flat", 20)]), listed(o1=(20, 20)), [A]
        )
        assert found[A] == pytest.approx(50.0)

    def test_an_areas_homes_go_to_the_cells_where_its_certificates_are(self):
        # One area over two cells: its houses stand in A and its flats in B.
        found = home_types.share_of_houses(
            homes([("o1", A, "House", 5), ("o1", B, "Flat", 5)]), listed(o1=(50, 50)), [A, B]
        )
        assert found[A] == pytest.approx(100.0) and found[B] == pytest.approx(0.0)

    def test_a_bungalow_is_a_house_a_maisonette_a_flat_and_a_park_home_neither(self):
        table = homes(
            [("o1", A, "Bungalow", 3), ("o1", A, "Maisonette", 1), ("o1", A, "Park home", 9)]
        )
        found = home_types.share_of_houses(table, listed(o1=(3, 1)), [A])
        assert found[A] == pytest.approx(75.0)

    def test_a_cell_with_no_homes_has_no_value(self):
        found = home_types.share_of_houses(
            homes([("o1", A, "House", 5)]), listed(o1=(5, 0)), [A, B]
        )
        assert pd.isna(found[B])

    def test_homes_in_an_area_the_list_lacks_count_by_their_certificates(self):
        found = home_types.share_of_houses(
            homes([(None, A, "House", 5), ("o9", A, "Flat", 5)]),  # type: ignore[list-item]
            listed(o1=(5, 0)),
            [A],
        )
        assert found[A] == pytest.approx(50.0)


class TestThePrices:
    def test_flats_and_houses_have_their_own_medians(self):
        sales = pd.DataFrame(
            {
                "cell": [A] * 30,
                "type": ["F"] * 10 + ["T"] * 8 + ["S"] * 8 + ["D"] * 4,
                "price": [400000.0] * 10 + [600000.0] * 8 + [700000.0] * 8 + [900000.0] * 4,
            }
        )
        flat, house = home_types.prices(sales, [A, B, FAR])
        assert flat[A] == 400000.0 and house[A] == 700000.0
        assert flat[B] == 400000.0  # the sales within two steps are pooled
        assert pd.isna(flat[FAR]) and pd.isna(house[FAR])

    def test_fewer_than_ten_sales_of_a_kind_give_no_price(self):
        sales = pd.DataFrame(
            {"cell": [A] * 21, "type": ["F"] * 9 + ["T"] * 12, "price": [500000.0] * 21}
        )
        flat, house = home_types.prices(sales, [A])
        assert pd.isna(flat[A]) and house[A] == 500000.0


def test_the_family_builds_its_columns_from_the_region(tmp_path, monkeypatch):
    region = load_catalogue(CATALOGUE_DIR).regions["london"]
    x, y = TO_BNG(*h3.cell_to_latlng(A)[::-1])
    postcodes = pd.DataFrame({"Easting": [x], "Northing": [y]}, index=["W1F9AA"])
    ctx = Context("london", region, [A, FAR], tmp_path, postcodes, None)  # type: ignore[arg-type]
    hexagon = Polygon([(lng, lat) for lat, lng in h3.cell_to_boundary(A)])
    areas = gpd.GeoDataFrame(
        {"LSOA21CD": ["o1"]}, geometry=[transform(TO_BNG, hexagon)], crs="EPSG:27700"
    )
    monkeypatch.setattr(ons_lsoa, "fetch", lambda data_dir, bounds: tmp_path)
    monkeypatch.setattr(ons_lsoa, "read_boundaries", lambda path: areas)
    monkeypatch.setattr(
        epc,
        "stock",
        lambda *a: pd.DataFrame(
            {"postcode": ["W1F9AA"] * 4, "property_type": ["House", "Flat", "Flat", "Flat"]}
        ),
    )
    monkeypatch.setattr(voa_dwellings, "fetch", lambda data_dir: tmp_path)
    monkeypatch.setattr(voa_dwellings, "read_counts", lambda path: listed(o1=(3, 3)))
    monkeypatch.setattr(hm_land_registry, "fetch", lambda data_dir, years: [])
    monkeypatch.setattr(
        hm_land_registry,
        "read_sales",
        lambda paths: pd.DataFrame(
            {
                "postcode": ["W1F 9AA"] * 12 + ["ZZ1 1ZZ"],
                "type": ["F"] * 13,
                "price": [450000.0] * 12 + [1.0],
            }
        ),
    )
    out = family.columns(ctx)
    assert out == {
        "houses": [pytest.approx(50.0), None],
        "flat-price": [450000.0, None],
        "house-price": [None, None],
    }


def _leaves(nodes):
    for node in nodes:
        if node.children is None:
            yield node
        else:
            yield from _leaves(node.children)


def test_the_family_is_found_and_none_of_its_indicators_counts_at_the_start():
    assert "home_types" in {f.name for f in discover()}
    leaves = {n.id: n for n in _leaves(load_catalogue(CATALOGUE_DIR).factors.factors)}
    assert {"houses", "flat-price", "house-price"} <= set(leaves)
    assert not any(leaves[i].starts_counted for i in ("houses", "flat-price", "house-price"))


def test_a_commercial_build_leaves_out_what_needs_the_sales_or_the_certificates():
    assert family.FAMILY.built_from == {
        "houses": ("epc-domestic",),
        "flat-price": ("hm-land-registry-price-paid",),
        "house-price": ("hm-land-registry-price-paid",),
    }
