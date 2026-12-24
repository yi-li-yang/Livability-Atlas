import zipfile
from pathlib import Path

import geopandas as gpd
import h3
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import Point, box

from atlas.catalogue.load import load_catalogue
from atlas.datasets.countries.gb import (
    forestry_commission,
    natural_england,
    os_open_greenspace,
    planning_data,
)
from atlas.datasets.world import openstreetmap
from atlas.families import Context, discover
from atlas.families import green_space as family
from atlas.indicators import green_space
from atlas.paths import CATALOGUE_DIR
from atlas.spatial.grid import cell_centres_bng
from atlas.spatial.walking import SPEED, Network

HECTARE = 10_000.0


def square(x: float, y: float, hectares: float):
    side = (hectares * HECTARE) ** 0.5
    return box(x, y, x + side, y + side)


def hectares(grounds: green_space.Grounds) -> list[float]:
    return sorted(round(float(h), 1) for h in np.unique(grounds.hectares))


def road(*points: tuple[float, float]) -> Network:
    return Network.from_ways([[(i, x, y) for i, (x, y) in enumerate(points)]])


NOWHERE = road((-9000, -9000), (-9000, -9100))


class TestGrounds:
    side = (12 * HECTARE) ** 0.5

    def halves(self, gap: float) -> list:
        """Two 12 ha halves of a common, side by side."""
        return [square(0, 0, 12), square(self.side + gap, 0, 12)]

    def test_the_same_park_in_two_sources_counts_once(self):
        park = square(0, 0, 9)
        assert hectares(green_space.grounds([park, park], [], NOWHERE)) == [9.0]

    def test_pieces_with_a_street_between_them_are_one_ground(self):
        between = road((self.side + 9, -50), (self.side + 9, 100), (self.side + 9, 400))
        found = green_space.grounds(self.halves(18), [], between)
        assert len(found.pieces) == 2
        assert hectares(found) == [24.0]  # the road is not counted as green

    def test_a_path_from_one_to_the_other_makes_them_one_ground(self):
        path = road((self.side - 30, 100), (self.side + 40, 100))
        assert hectares(green_space.grounds(self.halves(18), [], path)) == [24.0]

    def test_pieces_with_a_railway_between_them_are_two_grounds(self):
        # Each has a path, but the way round to the other is far longer than a minute.
        s = self.side
        round_it = road((s - 30, 100), (s - 30, -300), (s + 50, -300), (s + 50, 100))
        assert hectares(green_space.grounds(self.halves(18), [], round_it)) == [12.0]
        assert hectares(green_space.grounds(self.halves(18), [], NOWHERE)) == [12.0]

    def test_pieces_further_apart_are_two_grounds(self):
        path = road((self.side - 5, 100), (self.side + 65, 100))
        found = green_space.grounds(self.halves(60), [], path)
        assert hectares(found) == [12.0] and len(found.pieces) == 2

    def test_a_closed_part_is_taken_out(self):
        # A 5 ha golf course at the far end of a 21 ha park.
        park, golf = box(0, 0, 300, 700), box(0, 0, 300, 500 / 3)
        assert hectares(green_space.grounds([park], [golf], NOWHERE)) == [16.0]

    def test_no_green_space_gives_no_ground(self):
        assert len(green_space.grounds([], [], NOWHERE).pieces) == 0


SOHO = h3.latlng_to_cell(51.5136, -0.1337, 9)
X, Y = cell_centres_bng([SOHO])[0]


def street(length: int = 2000) -> Network:
    """A street that runs east from the cell's centre, with a node every 80 m (a minute)."""
    return Network.from_ways([[(i, X + 80.0 * i, Y) for i in range(length // 80 + 1)]])


NO_GATES = np.empty((0, 2))


class TestMinutes:
    def test_the_walk_ends_where_the_path_enters_the_ground(self):
        park = box(X + 300, Y - 100, X + 700, Y + 100)  # 8 ha
        walks = green_space.minutes(
            street(), green_space.grounds([park], [], street()), NO_GATES, [SOHO], at_least=2
        )
        # The first node inside is at 320 m, not the boundary's nearest point.
        assert walks.tolist()[0] == pytest.approx(320 / SPEED, abs=0.01)

    def test_a_path_that_only_runs_along_the_edge_is_not_a_way_in(self):
        beside = box(X + 300, Y - 2, X + 700, Y + 300)  # its edge lies on the street
        inside = box(X + 1000, Y - 100, X + 1400, Y + 100)
        walks = green_space.minutes(
            street(),
            green_space.grounds([beside, inside], [], street()),
            NO_GATES,
            [SOHO],
            at_least=2,
        )
        assert walks.tolist()[0] == pytest.approx(1040 / SPEED, abs=0.01)

    def test_a_mapped_gate_is_a_way_in(self):
        beside = box(X + 300, Y + 8, X + 700, Y + 300)
        gates = np.array([[X + 480, Y + 10], [X, Y]])  # the second leads into no green space
        walks = green_space.minutes(
            street(), green_space.grounds([beside], [], street()), gates, [SOHO], at_least=2
        )
        assert walks.tolist()[0] == pytest.approx(490 / SPEED, abs=0.01)

    def test_a_ground_too_small_does_not_count(self):
        small = box(X + 100, Y - 100, X + 300, Y + 100)  # 4 ha
        large = box(X + 800, Y - 300, X + 1300, Y + 300)  # 30 ha
        grounds = green_space.grounds([small, large], [], street())
        near = green_space.minutes(street(), grounds, NO_GATES, [SOHO], at_least=2)
        far = green_space.minutes(street(), grounds, NO_GATES, [SOHO], at_least=20)
        assert near.tolist()[0] == pytest.approx(160 / SPEED, abs=0.01)
        assert far.tolist()[0] == pytest.approx(880 / SPEED, abs=0.01)

    def test_no_ground_of_the_size_gives_no_value(self):
        grounds = green_space.grounds([box(X + 100, Y - 100, X + 300, Y + 100)], [], street())
        walks = green_space.minutes(street(), grounds, NO_GATES, [SOHO], at_least=20)
        assert np.isnan(walks.tolist()[0])


@pytest.mark.parametrize(
    "name, public",
    [
        ("Memorial Recreation Ground", True),
        ("Northwick Park", True),
        ("Hoblingwell Wood Recreational Ground", True),
        ("King George's Field", True),
        ("King George V Playing Fields", True),
        ("Coldharbour Open Space", True),
        ("Brentford Football Club Training Ground", False),
        ("King's College Playing Fields", False),
        ("Philathletic Ground", False),
        ("Parkway Sports Ground", False),
        ("Barnet Rugby Club, Byng Park", False),
        (None, False),
    ],
)
def test_a_sports_field_is_public_when_its_name_says_so(name, public):
    assert green_space.is_public_ground(name) is public


class TestTheFamily:
    @pytest.fixture
    def ctx(self, tmp_path, monkeypatch) -> Context:
        region = load_catalogue(CATALOGUE_DIR).regions["london"]
        monkeypatch.setattr(os_open_greenspace, "fetch", lambda data_dir: Path("os"))
        monkeypatch.setattr(os_open_greenspace, "read_sites", lambda path, bounds: self.sites)
        monkeypatch.setattr(
            os_open_greenspace, "read_access_points", lambda path, bounds: self.gates
        )
        monkeypatch.setattr(openstreetmap, "fetch", lambda data_dir, region: Path("osm"))
        monkeypatch.setattr(openstreetmap, "read_green_areas", lambda path: self.osm)
        monkeypatch.setattr(natural_england, "fetch", lambda data_dir, bounds: Path("ne"))
        monkeypatch.setattr(natural_england, "read_areas", lambda path: self.commons)
        monkeypatch.setattr(planning_data, "fetch", lambda data_dir, dataset: Path(dataset))
        monkeypatch.setattr(planning_data, "read_areas", lambda path, box: self.reserves)
        monkeypatch.setattr(forestry_commission, "fetch", lambda data_dir, bounds: Path("fc"))
        monkeypatch.setattr(forestry_commission, "read_woods", lambda path: np.array(self.woods))
        self.woods = []
        self.sites = self.table([], function=[], name=[])
        self.osm = self.table([], kind=[], name=[], closed=[])
        self.commons, self.reserves = self.table([]), self.table([]).to_crs("EPSG:4326")
        self.gates = NO_GATES
        return Context("london", region, [SOHO], tmp_path, pd.DataFrame(), street())

    @staticmethod
    def table(shapes: list, **columns: list) -> gpd.GeoDataFrame:
        return gpd.GeoDataFrame(columns, geometry=shapes, crs="EPSG:27700")

    def at(self, metres: float, hectares: float):
        half = (hectares * HECTARE) ** 0.5
        return box(X + metres, Y - half / 2, X + metres + half, Y + half / 2)

    def walks(self, ctx: Context) -> tuple[float | None, float | None]:
        out = family.columns(ctx)
        assert set(out) == {"nearest-green-space", "large-park-walk"}
        return out["nearest-green-space"][0], out["large-park-walk"][0]

    def test_a_small_park_near_and_a_large_one_further_give_two_walks(self, ctx):
        self.sites = self.table(
            [self.at(150, 3), self.at(1190, 25)],
            function=["Public Park Or Garden"] * 2,
            name=["Small", "Large"],
        )
        near, far = self.walks(ctx)
        assert near == pytest.approx(2.0, abs=0.01) and far == pytest.approx(15.0, abs=0.01)

    @pytest.mark.parametrize("source", ["osm", "commons", "reserves", "woods"])
    def test_every_source_counts(self, ctx, source):
        shapes = [self.at(150, 25)]
        if source == "osm":
            self.osm = self.table(shapes, kind=["park"], name=["Olympic Park"], closed=[False])
        elif source == "commons":
            self.commons = self.table(shapes)
        elif source == "woods":
            self.woods = shapes
        else:
            self.reserves = self.table(shapes).to_crs("EPSG:4326")
        near, far = self.walks(ctx)
        assert near == far == pytest.approx(2.0, abs=0.01)

    def test_a_garden_that_charges_does_not_count_whoever_maps_it(self, ctx):
        kew = self.at(150, 25)
        self.sites = self.table([kew], function=["Public Park Or Garden"], name=["Kew"])
        self.osm = self.table([kew.buffer(1)], kind=["garden"], name=["Kew"], closed=[True])
        assert self.walks(ctx) == (None, None)

    def test_a_reserve_on_the_list_of_closed_grounds_does_not_count(self, ctx):
        reserve = self.at(150, 27)
        self.osm = self.table(
            [reserve], kind=["nature_reserve"], name=["Ruxley Gravel Pits"], closed=[False]
        )
        self.woods = [reserve]
        assert self.walks(ctx) == (None, None)

    def test_a_golf_course_and_a_club_s_field_do_not_count(self, ctx):
        self.osm = self.table(
            [self.at(150, 25), self.at(900, 25)],
            kind=["golf_course", "recreation_ground"],
            name=["Golf", "King's College Playing Fields"],
            closed=[True, False],
        )
        self.sites = self.table(
            [self.at(1500, 5)], function=["Playing Field"], name=["Saracens Football Club"]
        )
        assert self.walks(ctx) == (None, None)

    def test_a_recreation_ground_counts_in_both_sources(self, ctx):
        self.sites = self.table(
            [self.at(150, 5)], function=["Playing Field"], name=["Manor Recreation Ground"]
        )
        self.osm = self.table(
            [self.at(1190, 25)], kind=["recreation_ground"], name=["Northwick Park"], closed=[False]
        )
        near, far = self.walks(ctx)
        assert near == pytest.approx(2.0, abs=0.01) and far == pytest.approx(15.0, abs=0.01)

    def test_a_garden_that_is_free_counts_only_where_ordnance_survey_lists_it(self, ctx):
        self.osm = self.table([self.at(150, 25)], kind=["garden"], name=["Hall"], closed=[False])
        assert self.walks(ctx) == (None, None)


def test_the_family_is_found_and_its_indicators_are_in_the_catalogue():
    assert "green-space" in {f.name for f in discover()}
    text = (CATALOGUE_DIR / "factors.yaml").read_text(encoding="utf-8")
    assert "id: nearest-green-space" in text and "id: large-park-walk" in text


GREEN_OSM = """<?xml version="1.0" encoding="UTF-8"?>
<osm version="0.6">
  {nodes}
  {ways}
</osm>
"""


def osm_file(tmp_path: Path, areas: list[dict[str, str]]) -> Path:
    """An OpenStreetMap file with one square of about 200 m for each set of tags."""
    nodes, ways = [], []
    for i, tags in enumerate(areas):
        lng, lat = -0.13 + 0.01 * i, 51.51
        corners = [(lng, lat), (lng + 0.003, lat), (lng + 0.003, lat + 0.002), (lng, lat + 0.002)]
        for j, (x, y) in enumerate(corners):
            nodes.append(f'<node id="{10 * i + j + 1}" version="1" lat="{y}" lon="{x}"/>')
        refs = "".join(f'<nd ref="{10 * i + j + 1}"/>' for j in (0, 1, 2, 3, 0))
        kept = "".join(f'<tag k="{k}" v="{v}"/>' for k, v in tags.items())
        ways.append(f'<way id="{i + 1}" version="1">{refs}{kept}</way>')
    path = tmp_path / "green.osm"
    path.write_text(
        GREEN_OSM.format(nodes="".join(nodes), ways="".join(ways)), encoding="utf-8", newline="\n"
    )
    return path


def test_openstreetmap_s_green_areas_say_what_they_are_and_whether_they_are_closed(tmp_path):
    areas = [
        {"leisure": "park", "name": "Olympic Park"},
        {"leisure": "nature_reserve", "access": "permissive"},
        {"landuse": "village_green"},
        {"landuse": "recreation_ground", "name": "Northwick Park"},
        {"leisure": "park", "access": "private"},
        {"leisure": "garden", "fee": "yes", "name": "Kew"},
        {"leisure": "golf_course"},
        {"leisure": "park", "landuse": "cemetery"},  # a cemetery is not for a walk in the park
        {"building": "yes"},
    ]
    found = openstreetmap.read_green_areas(osm_file(tmp_path, areas))
    assert list(zip(found["kind"], found["closed"], strict=True)) == [
        ("park", False),
        ("nature_reserve", False),
        ("village_green", False),
        ("recreation_ground", False),
        ("park", True),
        ("garden", True),
        ("golf_course", True),
    ]
    assert found["name"].tolist()[0] == "Olympic Park"
    assert found.crs == "EPSG:27700"
    assert found.geometry.area.between(40_000, 50_000).all()  # about 208 m by 222 m


def test_ordnance_survey_s_sites_keep_their_function_and_name(tmp_path):
    package = tmp_path / "opgrsp_gb.gpkg"
    gpd.GeoDataFrame(
        {
            "id": ["a", "b", "c"],
            "function": ["Public Park Or Garden", "Playing Field", "Golf Course"],
            "distinctive_name_1": ["Park", None, "Golf"],
        },
        geometry=[square(0, 0, 1), square(500, 0, 1), square(900, 0, 1)],
        crs="EPSG:27700",
    ).to_file(package, layer="greenspace_site", driver="GPKG")
    gpd.GeoDataFrame(
        {"access_type": ["Pedestrian", "Motor Vehicle And Pedestrian", "Motor Vehicle"]},
        geometry=[Point(1, 1), Point(2, 2), Point(3, 3)],
        crs="EPSG:27700",
    ).to_file(package, layer="access_point", driver="GPKG", mode="a")
    bounds = (-10.0, -10.0, 2000.0, 2000.0)
    sites = os_open_greenspace.read_sites(package, bounds)
    assert sites["function"].tolist() == ["Public Park Or Garden", "Playing Field"]
    assert sites["name"].fillna("none").tolist() == ["Park", "none"]
    assert os_open_greenspace.read_access_points(package, bounds).tolist() == [[1, 1], [2, 2]]


def test_natural_england_s_commons_are_kept_in_their_own_folder(tmp_path, monkeypatch):
    asked = {}

    def fake(data_dir, name, service, field, bounds, folder):
        asked.update(name=name, service=service, folder=folder)
        return data_dir / "x"

    monkeypatch.setattr(natural_england, "fetch_features", fake)
    natural_england.fetch(tmp_path, (0, 0, 1, 1))
    assert "CRoW_Act_2000_Section_15_Land" in asked["service"]
    assert asked["folder"] == "natural-england"


def test_only_the_woods_open_to_the_public_are_asked_for(tmp_path, monkeypatch):
    asked = {}

    def fake(data_dir, name, service, field, bounds, **more):
        asked.update(more, service=service)
        return data_dir / "x"

    monkeypatch.setattr(forestry_commission, "fetch_features", fake)
    forestry_commission.fetch(tmp_path, (0, 0, 1, 1))
    assert "Woods_For_All" in asked["service"] and asked["where"] == "access='public access'"
    assert asked["folder"] == "forestry-commission"


def test_a_strip_along_a_right_of_way_is_a_wood_only_inside_an_open_wood(tmp_path):
    # An open wood that the dataset cuts in two along a path, and a private wood with a path.
    parts = [box(0, 0, 190, 400), box(190, 0, 210, 400), box(210, 0, 400, 400)]
    private = box(1000, 0, 1020, 900)
    path = tmp_path / "woods.geojson"
    gpd.GeoDataFrame(geometry=[*parts, private], crs="EPSG:27700").to_file(path, driver="GeoJSON")
    woods = forestry_commission.read_woods(path)
    assert len(woods) == 1
    assert woods[0].area == pytest.approx(16 * HECTARE, rel=0.01)
    assert not woods[0].intersects(private)


def test_the_great_britain_file_is_downloaded_and_its_geopackage_unpacked(tmp_path, monkeypatch):
    asked = []

    def fake_download(url, target):
        asked.append(url)
        target.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(target, "w") as archive:
            archive.writestr("Data/opgrsp_gb.gpkg", "the package")
            archive.writestr("Doc/licence.txt", "a licence")

    monkeypatch.setattr(os_open_greenspace, "download", fake_download)
    path = os_open_greenspace.fetch(tmp_path)
    assert path.name == "opgrsp_gb.gpkg" and path.read_text(encoding="utf-8") == "the package"
    assert "OpenGreenspace" in asked[0] and "GeoPackage" in asked[0]
