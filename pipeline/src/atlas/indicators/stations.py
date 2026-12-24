"""The region's stations and the ways into them, for every indicator that walks to a station.

A station is one that a line stops at, by the operator's own data. The ways into it are its own
point, its entrances in NaPTAN, and TfL's step-free doors. The walk to the nearest station, the
lines near a cell, the step-free walk and the travel estimate all take their stations from this one
table, so that none of them can know a station that another lacks.

The station's own point stays beside its entrances. It lies near the middle of the station and not
always on its street, but NaPTAN lists too few entrances for some stations, and a point can join a
street that leads nowhere near: with both, no single one can hide a station.
"""

from collections import defaultdict

import numpy as np
import pandas as pd

# An entrance whose code names no station belongs to the nearest one, if it is this near. In London
# the farthest is 271 m away.
ENTRANCE_METRES = 350.0


def ways_in(stops: pd.DataFrame, nodes: pd.DataFrame) -> pd.DataFrame:
    """A row (`stop`, `hub`, `Easting`, `Northing`) for each way into each station of `stops` (the
    same columns; a stop may be repeated, once for each of its lines): first the stations' own
    points, then their entrances. `hub` is the interchange that the station is part of, or empty.

    `nodes` are the known stations and entrances (`naptan.read_stations`, and more in the same
    form). An entrance belongs to the station whose code it carries, or if it carries that of an
    interchange, to the nearest station of the interchange. If its code is that of a station where
    no line stops, such as a cable car's, a heritage railway's or one that is closed or not open
    yet, it belongs to none. If its code names no station, it belongs to the nearest."""
    stations = pd.DataFrame(
        stops.drop_duplicates("stop")[["stop", "hub", "Easting", "Northing"]]
    ).reset_index(drop=True)
    is_entrance = nodes["entrance"].to_numpy(dtype=bool)
    entrances = pd.DataFrame(nodes.loc[is_entrance])
    if stations.empty or entrances.empty:
        return stations
    known = set(nodes.loc[~is_entrance, "code"])
    by_code: dict[str, list[int]] = defaultdict(list)
    for position, (stop, hub) in enumerate(stations[["stop", "hub"]].to_numpy()):
        by_code[stop[4:]].append(position)
        if hub:
            by_code[hub].append(position)
    points = stations[["Easting", "Northing"]].to_numpy(dtype=float)
    owners, places = [], []
    for code, east, north in entrances[["code", "Easting", "Northing"]].to_numpy():
        of = by_code.get(code)
        if of is None and code in known:
            continue
        among = np.arange(len(points)) if of is None else np.array(of)
        metres = np.hypot(points[among, 0] - east, points[among, 1] - north)
        nearest = int(metres.argmin())
        if of is None and metres[nearest] > ENTRANCE_METRES:
            continue
        owners.append(int(among[nearest]))
        places.append((east, north))
    doors = pd.DataFrame(stations.loc[owners, ["stop", "hub"]]).reset_index(drop=True)
    doors[["Easting", "Northing"]] = np.array(places, dtype=float).reshape(-1, 2)
    return pd.DataFrame(pd.concat([stations, doors], ignore_index=True)) if owners else stations
