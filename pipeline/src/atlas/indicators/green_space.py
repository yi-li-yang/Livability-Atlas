"""The green spaces that anyone can walk into, and the walks to them.

A **ground** is one place to a person who walks there, whatever the maps call it: pieces of green
land that touch, or that only a street or a path parts, are one ground, and its size is the land in
all of them. So Wanstead Flats is one common and not eight, and a park that two sources map counts
once.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd
import shapely

from atlas.spatial.grid import cell_centres_bng
from atlas.spatial.walking import Network

GAP = 20.0  # metres between two pieces of one ground: the width of a street with its pavements
EDGE = 5.0  # metres: a path this near the boundary runs along the ground, not into it
GATE = 5.0  # metres: a mapped gate stands this near the ground it opens on
SLIVER = 100.0  # square metres: smaller leftovers of an overlay are not land

# A sports field is a public ground where its name says so. A club's or a school's is not.
_PUBLIC = re.compile(
    r"\b(recreation(al)?|parks?|open space|common|green|king george)\b", re.IGNORECASE
)
_MEMBERS = re.compile(
    r"\b(club|fc|rfc|school|college|university|training|sports (ground|centre))\b", re.IGNORECASE
)


def is_public_ground(name: str | None) -> bool:
    """Whether the name of a playing field or recreation ground says that it is the public's. The
    maps do not tell a council's recreation ground from a club's pitches in any other way."""
    if not isinstance(name, str):
        return False
    return bool(_PUBLIC.search(name.replace("’", "'"))) and not _MEMBERS.search(name)


@dataclass(frozen=True)
class Grounds:
    """The pieces of open green land, and for each the hectares of the ground it belongs to."""

    pieces: np.ndarray
    hectares: np.ndarray


def _whole(shapes: Sequence[shapely.Geometry]) -> shapely.Geometry:
    valid = shapely.make_valid(np.asarray(shapes, dtype=object))
    return shapely.union_all(shapely.buffer(valid, 0))  # the buffer drops lines and points


def grounds(open_land: Sequence[shapely.Geometry], closed: Sequence[shapely.Geometry]) -> Grounds:
    """The grounds made of `open_land` without the parts that are `closed` (polygons in metres)."""
    land = shapely.get_parts(shapely.difference(_whole(open_land), _whole(closed)))
    pieces = land[shapely.area(land) > SLIVER]
    if len(pieces) == 0:
        return Grounds(pieces, np.empty(0))
    joined = shapely.get_parts(shapely.union_all(shapely.buffer(pieces, GAP / 2, quad_segs=4)))
    piece, ground = shapely.STRtree(joined).query(
        shapely.point_on_surface(pieces), predicate="within"
    )
    belongs = np.empty(len(pieces), dtype=np.int64)
    belongs[piece] = ground
    size = np.bincount(belongs, weights=shapely.area(pieces) / 10_000.0, minlength=len(joined))
    return Grounds(pieces, size[belongs])


def ways_in(network: Network, pieces: np.ndarray, gates: np.ndarray) -> np.ndarray:
    """The easting and northing of each way into the pieces: every node of the walking network
    inside one, so that a walk ends where its path enters, and each of the mapped `gates` that
    stands on one's boundary."""
    if len(pieces) == 0:
        return np.empty((0, 2))
    nodes = network.nodes
    inner = shapely.buffer(pieces, -EDGE)
    inside = shapely.STRtree(np.asarray(shapely.points(nodes))).query(inner, predicate="contains")[
        1
    ]
    found = [nodes[np.unique(inside)]]
    if len(gates):
        at = shapely.STRtree(np.asarray(shapely.points(gates))).query(
            pieces, predicate="dwithin", distance=GATE
        )[1]
        found.append(gates[np.unique(at)])
    return np.concatenate(found)


def minutes(
    network: Network, found: Grounds, gates: np.ndarray, cells: list[str], at_least: float
) -> pd.Series:
    """The walking minutes from each cell's centre, along streets and paths, to the nearest way
    into a ground of `at_least` that many hectares. No value where there is none."""
    entrances = ways_in(network, found.pieces[found.hectares >= at_least], gates)
    if len(entrances) == 0:
        return pd.Series(np.nan, index=cells)
    walks = network.minutes_to_nearest(places=entrances, origins=cell_centres_bng(cells))
    return pd.Series(walks, index=cells)
