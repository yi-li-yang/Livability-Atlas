import io
import zipfile

import pandas as pd
import pytest

from atlas.datasets.cities.london import tfl_stationdata
from atlas.indicators.transport import place_stops

HEADER = (
    "stop_id,stop_code,stop_name,stop_desc,stop_lat,stop_lon,location_type,parent_station,"
    "level_id,platform_code\n"
)
STOPS = (
    HEADER
    + """A,A,Alpha,,,,1,,,
A-Outside,,Outside Alpha,,,,3,A,,
A-Plat1,,Platform 1,,,,0,A,,1
A-Plat2,,Platform 2,,,,0,A,,2
B,B,Beta,,,,1,,,
B-Outside,,Outside Beta,,,,3,B,,
B-Plat1,,Platform 1,,,,0,B,,1
B-Plat2,,Platform 2,,,,0,B,,2
C,C,Gamma,,,,1,,,
C-Outside,,Outside Gamma,,,,3,C,,
C-Plat1,,Platform 1,,,,0,C,,1
"""
)

# Alpha: the street reaches a hall, and a lift from the hall reaches both platforms.
# Beta: a one-way ramp leads from platform 2 to the street only, so only platform 1 is reached.
# Gamma: no step-free path at all.
PATHWAYS = """pathway_id,from_stop_id,to_stop_id,pathway_mode,is_bidirectional
p1,A-Outside,A-Hall,1,1
p2,A-Hall,A-Plat1,5,1
p3,A-Plat2,A-Hall,5,1
p4,B-Outside,B-Plat1,1,1
p5,B-Plat2,B-Outside,1,0
"""

POINTS = """UniqueId,StationUniqueId,AreaName,AreaId,Level,Lat,Lon,FriendlyName
A-1,A,Entrance,1,0,51.50,-0.10,Entrance
A-2,A,Hall,2,0,51.52,-0.12,Hall
B-1,B,Entrance,1,0,51.60,-0.20,Entrance
C-1,C,Entrance,1,0,51.70,-0.30,Entrance
"""


def zipped(tmp_path, name: str, files: dict[str, str]):
    path = tmp_path / name
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for file, text in files.items():
            archive.writestr(file, text)
    path.write_bytes(buffer.getvalue())
    return path


@pytest.fixture
def stations(tmp_path):
    gtfs = zipped(tmp_path, "gtfs.zip", {"stops.txt": STOPS, "pathways.txt": PATHWAYS})
    detailed = zipped(tmp_path, "detailed.zip", {"StationPoints.csv": POINTS})
    return tfl_stationdata.read_stations(gtfs, detailed)


def test_it_counts_the_platforms_reached_step_free_from_the_street(stations):
    assert stations.loc["A", ["platforms", "step_free"]].tolist() == [2, 2]
    assert stations.loc["B", ["platforms", "step_free"]].tolist() == [2, 1]
    assert stations.loc["C", ["platforms", "step_free"]].tolist() == [1, 0]


def test_a_station_is_step_free_only_when_every_platform_is(stations):
    assert stations["all_step_free"].to_dict() == {"A": True, "B": False, "C": False}


def test_a_station_lies_at_the_mean_of_its_points(stations):
    assert stations.loc["A", "Latitude"] == pytest.approx(51.51)
    assert stations.loc["A", "Longitude"] == pytest.approx(-0.11)
    assert stations.loc["A", "name"] == "Alpha"


def places(rows: list[tuple[str, float, float]], hubs: dict[str, str] | None = None):
    """Rows of (stop, latitude, longitude) as `stations.ways_in` gives them, in metres, with the
    interchange of each stop that is in one."""
    table = pd.DataFrame(rows, columns=pd.Index(["stop", "Latitude", "Longitude"]))
    table["hub"] = [(hubs or {}).get(stop, "") for stop in table["stop"]]
    return pd.DataFrame(place_stops(table)[["stop", "hub", "Easting", "Northing"]])


def test_the_step_free_doors_are_the_points_that_a_path_joins_to_the_street(tmp_path):
    stops = HEADER + (
        "A,A,Alpha,,,,1,,,\n"
        "A-Outside,,Outside Alpha,,,,3,A,,\n"
        "A-Lift,,Lift,,51.50,-0.10,3,A,,\n"
        "A-Exit,,Exit,,51.51,-0.11,3,A,,\n"  # a way out only
        "A-Hall,,Hall,,51.52,-0.12,3,A,,\n"  # inside
        "A-Plat1,,Platform 1,,,,0,A,,1\n"  # a platform beside the street, with no place
    )
    pathways = """pathway_id,from_stop_id,to_stop_id,pathway_mode,is_bidirectional
p1,A-Lift,A-Outside,1,1
p2,A-Exit,A-Outside,1,0
p3,A-Lift,A-Hall,1,1
p4,A-Outside,A-Plat1,1,1
"""
    gtfs = zipped(tmp_path, "gtfs.zip", {"stops.txt": stops, "pathways.txt": pathways})
    doors = tfl_stationdata.read_doors(gtfs)
    assert doors.to_dict("list") == {"station": ["A"], "Latitude": [51.50], "Longitude": [-0.10]}


def test_the_step_free_doors_carry_their_stations_code():
    doors = pd.DataFrame(
        {
            "station": ["940GZZLUEPK", "HUBKGX"],
            "Latitude": [51.5498, 51.5305],
            "Longitude": [0.1986, -0.1261],
        }
    )
    found = tfl_stationdata.nodes(doors)
    assert found["code"].tolist() == ["ZZLUEPK", "HUBKGX"] * 2
    assert found["entrance"].tolist() == [False, False, True, True]
    assert found.loc[0, ["Easting", "Northing"]].tolist() == pytest.approx([552540, 185722], abs=40)


def test_a_step_free_station_is_walked_to_at_its_step_free_doors():
    from atlas.families.step_free import step_free_ways

    stations = pd.DataFrame(
        {
            "Latitude": [51.50, 51.60, 51.70, 51.80, 51.803],
            "Longitude": [-0.10] * 5,
            "all_step_free": [True, True, False, True, True],
        },
        index=["DOORS", "NONE", "STEPS", "HUBX", "CABLE"],
    )
    doors = pd.DataFrame(
        {
            "station": ["DOORS", "STEPS"],
            "Latitude": [51.501, 51.701],
            "Longitude": [-0.10, -0.10],
        }
    )
    ways = places(
        [
            ("DOORS", 51.502, -0.10),
            ("NONE", 51.601, -0.10),
            ("X", 51.801, -0.10),
            ("NONE", 51.602, -0.10),
        ],
        hubs={"X": "HUBX"},
    )
    found = step_free_ways(stations, doors, ways)
    # Its step-free door; the ways into one without; and those into an interchange without, by its
    # own stations. No line stops at the cable car, so it is no station.
    expected = [
        ("DOORS", 51.501, -0.10),
        ("NONE", 51.601, -0.10),
        ("X", 51.801, -0.10),
        ("NONE", 51.602, -0.10),
    ]
    assert found.to_numpy() == pytest.approx(
        places(expected)[["Easting", "Northing"]].to_numpy(), abs=0.01
    )


def test_a_step_free_station_where_no_line_stops_does_not_count():
    """A station that is closed for long, or not open yet, can stay in TfL's topology."""
    from atlas.families.step_free import step_free_ways

    ids = ["OPEN", "CLOSED", "HUBOPEN", "HUBCLOSED"]
    lat = [51.50, 51.60, 51.70, 51.80]
    stations = pd.DataFrame(
        {"Latitude": lat, "Longitude": [-0.10] * 4, "all_step_free": True}, index=ids
    )
    doors = pd.DataFrame({"station": ids, "Latitude": lat, "Longitude": [-0.10] * 4})
    ways = places([("OPEN", 51.50, -0.10), ("Y", 51.701, -0.10)], hubs={"Y": "HUBOPEN"})
    found = step_free_ways(stations, doors, ways)
    expected = places([("OPEN", 51.50, -0.10), ("HUBOPEN", 51.70, -0.10)])
    assert found.to_numpy() == pytest.approx(expected[["Easting", "Northing"]].to_numpy(), abs=0.01)


STATIONS_OSM = """<?xml version="1.0" encoding="UTF-8"?>
<osm version="0.6">
  <node id="1" lat="51.4670" lon="-0.2420">
    <tag k="railway" v="station"/><tag k="name" v="Barnes"/><tag k="wheelchair" v="yes"/>
  </node>
  <node id="2" lat="51.4500" lon="-0.2000">
    <tag k="railway" v="station"/><tag k="name" v="Steps"/><tag k="wheelchair" v="limited"/>
  </node>
  <node id="3" lat="51.4400" lon="-0.1900">
    <tag k="railway" v="station"/><tag k="name" v="Untagged"/>
  </node>
  <node id="4" lat="51.4300" lon="-0.1800"><tag k="railway" v="halt"/></node>
  <node id="5" lat="51.4000" lon="-0.1000"/>
  <node id="6" lat="51.4000" lon="-0.1020"/>
  <node id="7" lat="51.4020" lon="-0.1020"/>
  <way id="10">
    <nd ref="5"/><nd ref="6"/><nd ref="7"/><nd ref="5"/>
    <tag k="railway" v="station"/><tag k="name" v="Outline"/><tag k="wheelchair" v="yes"/>
  </way>
</osm>
"""


def test_osm_stations_are_read_with_their_wheelchair_tag(tmp_path):
    from atlas.datasets.world import openstreetmap

    path = tmp_path / "stations.osm"
    path.write_text(STATIONS_OSM, encoding="utf-8")
    found = openstreetmap.read_stations(path)
    assert found["name"].tolist() == ["Barnes", "Steps", "Untagged", "Outline"]
    assert found["wheelchair"].tolist()[:2] == ["yes", "limited"]
    assert found["wheelchair"].isna().tolist() == [False, False, True, False]
    outline = found.set_index("name").loc["Outline"]
    assert outline["lat"] == pytest.approx(51.4006667, abs=1e-6)


def test_an_osm_station_counts_away_from_tfl_s_when_tagged_yes_and_a_line_stops_there():
    from atlas.families.step_free import beyond_tfl

    tfl = pd.DataFrame({"Latitude": [51.5000], "Longitude": [-0.1000]})
    osm = pd.DataFrame(
        {
            "name": ["Same as TfL's", "Barnes", "Steps", "A cable car"],
            "lat": [51.5005, 51.4670, 51.4500, 51.4000],
            "lng": [-0.1000, -0.2420, -0.2000, -0.0500],
            "wheelchair": ["yes", "yes", "limited", "yes"],
        }
    )
    ways = places(
        [
            ("TFL", 51.5000, -0.1000),
            ("BARNES", 51.4671, -0.2421),
            ("STEPS", 51.4500, -0.2000),
            ("BARNES", 51.4675, -0.2430),
        ]
    )
    found = beyond_tfl(osm, tfl, ways)
    assert found["stop"].tolist() == ["BARNES", "BARNES"]  # both of the ways into it
