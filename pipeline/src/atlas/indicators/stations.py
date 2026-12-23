"""The region's stations and the ways into them, for every indicator that walks to a station.

A station is one that a line stops at, by the operator's own data. The ways into it are its own
point, its entrances in NaPTAN, and TfL's step-free doors. The walk to the nearest station, the
lines near a cell, the step-free walk and the travel estimate all take their stations from this one
table, so that none of them can know a station that another lacks.

The station's own point stays beside its entrances. It lies near the middle of the station and not
always on its street, but NaPTAN lists too few entrances for some stations, and a point can join a
street that leads nowhere near: with both, no single one can hide a station.
"""

import numpy as np
import pandas as pd
from scipy.spatial import KDTree

# An entrance whose code names no station belongs to the nearest one, if it is this near. In London
# the farthest is 341 m away (Blackfriars, whose south entrance is across the Thames).
ENTRANCE_METRES = 350.0


def ways_in(stops: pd.DataFrame, nodes: pd.DataFrame) -> pd.DataFrame:
    """A row (`stop`, `Easting`, `Northing`) for each way into each station of `stops` (the same
    columns; a stop may be repeated, once for each of its lines): first the stations' own points,
    then their entrances.

    `nodes` are the known stations and entrances (`naptan.read_stations`, and more entrances in
    the same form). An entrance belongs to
    the station whose code it carries. If its code is that of a station where no line stops, such
    as a cable car's, a heritage railway's or one that is closed or not open yet, it belongs to
    none. If its code names no station, it belongs to the nearest."""
    stations = pd.DataFrame(
        stops.drop_duplicates("stop")[["stop", "Easting", "Northing"]]
    ).reset_index(drop=True)
    is_entrance = nodes["entrance"].to_numpy(dtype=bool)
    entrances = pd.DataFrame(nodes.loc[is_entrance])
    if stations.empty or entrances.empty:
        return stations
    ids = [str(stop) for stop in stations["stop"]]
    served = {stop[4:]: position for position, stop in reversed(list(enumerate(ids)))}
    known = set(nodes.loc[~is_entrance, "code"])
    found = KDTree(stations[["Easting", "Northing"]].to_numpy(dtype=float)).query(
        entrances[["Easting", "Northing"]].to_numpy(dtype=float)
    )
    metres, nearest = (np.asarray(part).tolist() for part in found)
    rows = []
    for code, east, north, gap, near in zip(
        entrances["code"], entrances["Easting"], entrances["Northing"], metres, nearest, strict=True
    ):
        if code in served:
            rows.append((ids[served[code]], east, north))
        elif code not in known and gap <= ENTRANCE_METRES:
            rows.append((ids[near], east, north))
    doors = pd.DataFrame(rows, columns=stations.columns)
    return pd.DataFrame(pd.concat([stations, doors], ignore_index=True)) if rows else stations
