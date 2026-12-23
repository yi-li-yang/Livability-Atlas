"""Transport: the walk to the nearest station that is step-free from the street to every platform
(`step-free-access`), from TfL's station topology (`tfl_stationdata`), and for the stations that it
does not hold, served by National Rail alone, from OpenStreetMap's `wheelchair=yes`. See the
indicator's method in the catalogue.
"""

from collections.abc import Sequence
from typing import Any

import numpy as np
import pandas as pd
from scipy.spatial import KDTree

from atlas.datasets.cities.london import tfl_stationdata
from atlas.datasets.world import openstreetmap
from atlas.families import Context, Family
from atlas.indicators.transport import place_stops

WHERE = ["Easting", "Northing"]


# An OpenStreetMap station this near a station of TfL's is the same station, or one TfL covers. It
# is also how near a point that names no station of ours must be to one, to be that station.
SAME_STATION_METRES = 300


def step_free_ways(stations: pd.DataFrame, doors: pd.DataFrame, ways: pd.DataFrame) -> pd.DataFrame:
    """The places (`Easting`, `Northing`) at which to enter the stations whose every platform is
    step-free from the street: their step-free doors (`tfl_stationdata.read_doors`), or where the
    data place no door, the ways into them that every other indicator uses (`stations.ways_in`).
    TfL also lists the cable car's terminals: no line stops there, so they are none of `ways`."""
    free = stations.loc[stations["all_step_free"]]
    at_doors = doors.loc[doors["station"].isin(free.index)]
    rest = free.loc[~free.index.isin(at_doors["station"])]
    known = ways.loc[ways["stop"].isin(rest.index)]
    grouped = rest.loc[[str(i).startswith(tfl_stationdata.INTERCHANGE) for i in rest.index]]
    tables = [place_stops(pd.DataFrame(at_doors)), known, _ways_near(grouped, ways)]
    return pd.DataFrame(pd.concat([table[WHERE] for table in tables], ignore_index=True))


def beyond_tfl(osm: pd.DataFrame, tfl: pd.DataFrame, ways: pd.DataFrame) -> pd.DataFrame:
    """The ways (rows of `ways`) into the stations that OpenStreetMap tags `wheelchair=yes`
    (`lng`, `lat`, `wheelchair`), more than `SAME_STATION_METRES` from every station of TfL's
    topology (`Latitude`, `Longitude`). OpenStreetMap says only which stations they are: one where
    no line stops is none of `ways`."""
    tagged = pd.DataFrame(osm.loc[osm["wheelchair"] == "yes"]).rename(
        columns={"lat": "Latitude", "lng": "Longitude"}
    )
    if tagged.empty:
        return ways.iloc[:0]
    ours = place_stops(pd.DataFrame(tfl.dropna(subset=["Latitude", "Longitude"])))
    metres, _ = KDTree(ours[WHERE].to_numpy()).query(place_stops(tagged)[WHERE].to_numpy())
    return _ways_near(pd.DataFrame(tagged.loc[np.asarray(metres) > SAME_STATION_METRES]), ways)


def _ways_near(places: pd.DataFrame, ways: pd.DataFrame) -> pd.DataFrame:
    """The rows of `ways` for the station nearest to each place (`Latitude`, `Longitude`), if it is
    within `SAME_STATION_METRES`."""
    points = ways.drop_duplicates("stop")  # each station's own point comes first
    placed = place_stops(pd.DataFrame(places.dropna(subset=["Latitude", "Longitude"])))
    if placed.empty or points.empty:
        return ways.iloc[:0]
    metres, nearest = KDTree(points[WHERE].to_numpy()).query(placed[WHERE].to_numpy())
    names = list(points["stop"])
    stops = {names[i] for i in np.asarray(nearest)[np.asarray(metres) <= SAME_STATION_METRES]}
    return pd.DataFrame(ways.loc[[stop in stops for stop in ways["stop"]]])


def columns(ctx: Context) -> dict[str, Sequence[Any]]:
    if ctx.ways is None:
        raise ValueError("the step-free walk needs the region's stations")
    gtfs, detailed = tfl_stationdata.fetch(ctx.data_dir)
    stations = tfl_stationdata.read_stations(gtfs, detailed)
    others = beyond_tfl(openstreetmap.stations(ctx.data_dir, ctx.region_id), stations, ctx.ways)
    free = step_free_ways(stations, tfl_stationdata.read_doors(gtfs), ctx.ways)
    places = pd.DataFrame(pd.concat([free, others[WHERE]], ignore_index=True))
    return {"step-free-access": ctx.walk_to_nearest(places)}


# TfL's topology covers London's stations only.
FAMILY = Family("step_free", columns, regions=("london",))
