"""The region's stations and the ways into them: one table for every indicator that walks to one."""

import h3
import pandas as pd
import pytest

from atlas.datasets.countries.gb import naptan
from atlas.indicators.station_access import cell_access
from atlas.indicators.station_matrix import cell_stations
from atlas.indicators.stations import ways_in
from atlas.indicators.transport import lines_within_a_walk, station_minutes
from atlas.spatial.grid import cell_centres_bng
from atlas.spatial.walking import Network

SOHO = h3.latlng_to_cell(51.5136, -0.1337, 9)

NAPTAN = (
    "ATCOCode,StopType,Status,Easting,Northing,Longitude,Latitude\n"
    "9100BARKRIV,RLY,active,546944,182222,,\n"  # as in NaPTAN: no longitude or latitude
    "4900BKRVS1,RSE,active,546952,182171,0.1166,51.5194\n"
    "9400ZZLUEPK,MET,active,552540,185722,0.1986,51.5498\n"
    "4900ZZLUEPK1,TMU,active,552580,185739,0.1992,51.5499\n"
    "4900ZZLUEPK2,TMU,inactive,552590,185739,0.1994,51.5499\n"  # an entrance that has closed
    "9400ZZALRDK,MET,active,540126,180685,0.0180,51.5078\n"  # the cable car
    "4900ZZALRDK0,TMU,active,540126,180685,0.0180,51.5078\n"
    "9400ZZLUOLD,MET,inactive,500000,100000,0,51\n"
    "4900123,BCT,active,552580,185739,0.1992,51.5499\n"  # a bus stop
)


def nodes(tmp_path) -> pd.DataFrame:
    path = tmp_path / "naptan.csv"
    path.write_text(NAPTAN, encoding="utf-8")
    return naptan.read_stations(path)


def points(**where: tuple[float, float]) -> pd.DataFrame:
    return pd.DataFrame(
        [(stop, x, y) for stop, (x, y) in where.items()], columns=["stop", "Easting", "Northing"]
    )


def doors(found: pd.DataFrame, stop: str) -> set[tuple[int, int]]:
    own = found.loc[found["stop"] == stop, ["Easting", "Northing"]]
    return {(int(x), int(y)) for x, y in own.to_numpy()}


def test_naptan_gives_the_stations_and_their_active_entrances(tmp_path):
    found = nodes(tmp_path)
    assert list(found["code"]) == [
        "BARKRIV", "BKRVS", "ZZLUEPK", "ZZLUEPK", "ZZALRDK", "ZZALRDK", "ZZLUOLD",
    ]  # fmt: skip
    assert list(found["entrance"]) == [False, True, False, True, False, True, False]
    assert found.loc[0, ["Easting", "Northing"]].tolist() == [546944, 182222]


def test_a_station_has_its_own_point_and_the_entrances_that_carry_its_code(tmp_path):
    stops = points(**{"940GZZLUEPK": (552540, 185722)})
    found = ways_in(stops, nodes(tmp_path))
    assert doors(found, "940GZZLUEPK") == {(552540, 185722), (552580, 185739)}


def test_an_entrance_with_another_code_belongs_to_the_nearest_station(tmp_path):
    # Barking Riverside's entrances are BKRVS1 and BKRVS2, and its station is BARKRIV.
    stops = points(**{"910GBARKRIV": (546944, 182222), "940GZZLUEPK": (552540, 185722)})
    found = ways_in(stops, nodes(tmp_path))
    assert doors(found, "910GBARKRIV") == {(546944, 182222), (546952, 182171)}


def test_an_entrance_of_a_station_with_no_trains_belongs_to_none(tmp_path):
    # The cable car's terminal is 187 m from Royal Victoria station, and no line stops there.
    stops = points(**{"940GZZDLRVC": (540000, 180800)})
    found = ways_in(stops, nodes(tmp_path))
    assert doors(found, "940GZZDLRVC") == {(540000, 180800)}
    assert len(found) == 1


def test_an_entrance_far_from_every_station_belongs_to_none(tmp_path):
    stops = points(**{"910GELSEWHR": (546952, 182171 + 400)})
    assert len(ways_in(stops, nodes(tmp_path))) == 1


def test_every_measure_of_a_station_uses_the_same_ways_in():
    """A station whose own point is 1,200 m along the street, with an entrance at 400 m: the walk,
    the lines and the travel links must all find the entrance."""
    x, y = cell_centres_bng([SOHO])[0]
    network = Network.from_ways([[(i, x - 400 + 40.0 * i, y) for i in range(60)]])
    stations = points(near=(x + 1200, y), far=(x + 1600, y))
    ways = pd.concat([stations, points(near=(x + 400, y))], ignore_index=True)
    walk = station_minutes(network, ways, [SOHO])[SOHO]
    assert walk == pytest.approx(5, abs=0.3)
    access = cell_access(network, stations, [SOHO], ways=ways)
    links = cell_stations(access)
    assert [station for _, station, _ in links] == [0, 1]
    assert links[0][2] == pytest.approx(walk, abs=0.06)
    lines = pd.DataFrame({"stop": ["near", "near", "far"], "line": ["a", "b", "c"]})
    assert lines_within_a_walk(network, lines, [SOHO], 12, ways=ways)[SOHO] == 2
