"""The QA report's checks that every part of a bundle knows the same stations.

The walk to a station, the lines near a cell, the step-free walk and the travel links are separate
columns and files, and each can be plausible alone while they contradict one another. Barking
Riverside once had a line and a travel link, and a walk of 36 minutes to another station, because
one source had no place for it. These checks read the parts against each other.
"""

import h3
import numpy as np
import pyarrow.parquet as pq

from atlas.indicators.transport import LINES_WALK
from atlas.qa.cells import Cells
from atlas.qa.results import Result, some

GROUP = "Stations"
WALK, LINES, STEP_FREE = "station_proximity", "rail_lines_nearby", "step_free_access"
ROUNDING = 0.06  # minutes: the travel links are kept to a tenth
# The travel links leave out the stations more than 3 km outside the cells, 37 minutes on foot.
LINKED = 30.0
# The longest walk to a station from the best of its own cell and the six around it. The cell's own
# centre may lie across a railway from the way in (30 minutes at Elmstead Woods), so its neighbours
# count too. London's longest is 16 minutes, at Heathrow Terminals 2 and 3, which no public path
# reaches; the next is 8.
LONG_WALK = 20.0


def station_checks(cells: Cells) -> list[Result]:
    return [_lines(cells), _travel(cells), _step_free(cells), _own_cells(cells)]


def _result(name: str, bad: np.ndarray, cells: Cells, what: str, ok: str) -> Result:
    if not bad.any():
        return Result(GROUP, name, "pass", ok)
    ids = cells.table["cell"].to_pylist()
    named = some([str(ids[i]) for i in np.flatnonzero(bad)])
    return Result(GROUP, name, "fail", f"{int(bad.sum()):,} cells {what}: {named}")


def _lines(cells: Cells) -> Result:
    name = "A cell has lines nearby exactly where its walk to a station is short enough"
    if not cells.has(WALK, LINES):
        return Result(GROUP, name, "skipped", f"the bundle lacks {WALK} or {LINES}")
    near = cells.numbers(WALK) <= LINES_WALK
    return _result(
        name,
        near != (cells.numbers(LINES) > 0),
        cells,
        f"have lines and no station within {LINES_WALK:g} minutes, or the reverse",
        f"{int(near.sum()):,} cells within {LINES_WALK:g} minutes",
    )


def _travel(cells: Cells) -> Result:
    name = "The travel links reach a station at least as soon as the walk does"
    travel = cells.manifest.travel
    if travel is None or not cells.has(WALK):
        return Result(GROUP, name, "skipped", f"the bundle lacks {WALK} or the travel files")
    links = pq.read_table(cells.folder / travel.cell_stations)
    quickest = np.full(cells.count, np.inf)
    np.minimum.at(quickest, links["cell"].to_numpy(), links["minutes"].to_numpy())
    walk = cells.numbers(WALK)
    return _result(
        name,
        (walk <= LINKED) & (quickest > walk + ROUNDING),
        cells,
        "have a walk to a station that their travel links lack",
        f"{len(links):,} links",
    )


def _step_free(cells: Cells) -> Result:
    name = "A step-free station is not nearer than any station"
    if not cells.has(WALK, STEP_FREE):
        return Result(GROUP, name, "skipped", f"the bundle lacks {WALK} or {STEP_FREE}")
    return _result(
        name,
        cells.numbers(STEP_FREE) < cells.numbers(WALK) - ROUNDING,
        cells,
        "have a step-free station nearer than any station",
        "every cell",
    )


def _own_cells(cells: Cells) -> Result:
    name = "A station is a short walk from its own cell or one beside it"
    travel = cells.manifest.travel
    if travel is None or not cells.has(WALK):
        return Result(GROUP, name, "skipped", f"the bundle lacks {WALK} or the travel files")
    stations = pq.read_table(cells.folder / travel.stations).to_pydict()
    walk = dict(zip(cells.table["cell"].to_pylist(), cells.numbers(WALK), strict=True))
    resolution = cells.manifest.grid.resolution
    far, inside = [], 0
    for stop, lat, lng in zip(stations["stop"], stations["lat"], stations["lng"], strict=True):
        own = h3.latlng_to_cell(lat, lng, resolution)
        if own not in walk:
            continue
        inside += 1
        around = [walk[cell] for cell in h3.grid_disk(own, 1) if cell in walk]
        minutes = float(np.fmin.reduce(around))
        if not minutes <= LONG_WALK:  # no value counts as far
            far.append(f"{stop} ({minutes:.1f} minutes)")
    if far:
        detail = f"over {LONG_WALK:g} minutes to any station from around {some(far)}"
        return Result(GROUP, name, "fail", detail)
    return Result(GROUP, name, "pass", f"{inside:,} stations, all within {LONG_WALK:g} minutes")
