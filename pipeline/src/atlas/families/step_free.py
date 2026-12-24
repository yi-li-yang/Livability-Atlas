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
# is also how near OpenStreetMap's point must be to a station's own, to be that station.
SAME_STATION_METRES = 300


def step_free_ways(stations: pd.DataFrame, doors: pd.DataFrame, ways: pd.DataFrame) -> pd.DataFrame:
    """The places (`Easting`, `Northing`) at which to enter the stations whose every platform is
    step-free from the street: their step-free doors (`tfl_stationdata.read_doors`), or where the
    data place no door, the ways into them that every other indicator uses (`stations.ways_in`).
    TfL's data also have stations that are not in `ways`, because no line stops there: the cable
    car's terminals, and any that is closed or not open yet. They do not count."""
    served = {*ways["stop"], *ways["hub"]}
    free = served & set(stations.index[stations["all_step_free"].to_numpy(dtype=bool)])
    at_doors = pd.DataFrame(doors.loc[[station in free for station in doors["station"]]])
    rest = free - set(at_doors["station"])
    others = ways.loc[
        [stop in rest or hub in rest for stop, hub in zip(ways["stop"], ways["hub"], strict=True)]
    ]
    tables = [place_stops(at_doors)[WHERE], others[WHERE]]
    return pd.DataFrame(pd.concat(tables, ignore_index=True))


def beyond_tfl(osm: pd.DataFrame, tfl: pd.DataFrame, ways: pd.DataFrame) -> pd.DataFrame:
    """The ways (rows of `ways`) into the stations that OpenStreetMap tags `wheelchair=yes`
    (`lng`, `lat`, `wheelchair`), more than `SAME_STATION_METRES` from every station of TfL's
    topology (`Latitude`, `Longitude`). OpenStreetMap says only which stations they are: one where
    no line stops is none of `ways`."""
    tagged = pd.DataFrame(osm.loc[osm["wheelchair"] == "yes"]).rename(
        columns={"lat": "Latitude", "lng": "Longitude"}
    )
    points = ways.drop_duplicates("stop")  # each station's own point comes first
    if tagged.empty or points.empty:
        return ways.iloc[:0]
    ours = place_stops(pd.DataFrame(tfl.dropna(subset=["Latitude", "Longitude"])))
    theirs = place_stops(tagged)[WHERE].to_numpy()
    from_tfl, _ = KDTree(ours[WHERE].to_numpy()).query(theirs)
    metres, nearest = KDTree(points[WHERE].to_numpy()).query(theirs)
    is_one = (np.asarray(from_tfl) > SAME_STATION_METRES) & (
        np.asarray(metres) <= SAME_STATION_METRES
    )
    names = list(points["stop"])
    stops = {names[i] for i in np.asarray(nearest)[is_one]}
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
