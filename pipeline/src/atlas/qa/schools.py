"""The QA report's checks that the schools named for a cell are the ones behind its numbers.

The walk to a school and the results are columns, and the nearest schools are files of their own
(`publish.listings.Schools`). A family reads the names to check the numbers, so they must agree.
"""

import numpy as np
import pyarrow.parquet as pq

from atlas.indicators.education import NAMED, WALK_REACH
from atlas.qa.cells import Cells
from atlas.qa.results import Result, some

GROUP = "Schools"
WALKS = {"primary": "primary_schools", "secondary": "secondary_schools"}
RESULTS = "primary_school_results"
ROUNDING = 0.51  # minutes: the schools' walks are kept to a whole minute
LISTED = 90.0  # minutes: a longer walk to the nearest school is not looked for


def school_checks(cells: Cells) -> list[Result]:
    listed = cells.manifest.schools
    if listed is None:
        return [Result(GROUP, "The nearest schools", "skipped", "the bundle names no schools")]
    schools = pq.read_table(cells.folder / listed.file)
    links = pq.read_table(cells.folder / listed.nearest)
    school = links["school"].to_numpy()
    phase = np.array(schools["phase"].to_pylist(), dtype=object)[school]
    result = np.asarray(schools["result"].to_numpy(zero_copy_only=False), dtype=float)[school]
    cell, minutes = links["cell"].to_numpy(), links["minutes"].to_numpy().astype(float)
    primary = phase == "primary"
    return [
        *(_walk(cells, p, c, cell[phase == p], minutes[phase == p]) for p, c in WALKS.items()),
        _results(cells, cell[primary], minutes[primary], result[primary]),
    ]


def _result(name: str, bad: np.ndarray, cells: Cells, what: str, ok: str) -> Result:
    if not bad.any():
        return Result(GROUP, name, "pass", ok)
    ids = cells.table["cell"].to_pylist()
    named = some([str(ids[i]) for i in np.flatnonzero(bad)])
    return Result(GROUP, name, "fail", f"{int(bad.sum()):,} cells {what}: {named}")


def _walk(cells: Cells, phase: str, column: str, cell: np.ndarray, minutes: np.ndarray) -> Result:
    name = f"The nearest {phase} school named is as far as the walk to one"
    if not cells.has(column):
        return Result(GROUP, name, "skipped", f"the bundle lacks {column}")
    nearest = np.full(cells.count, np.inf)
    np.minimum.at(nearest, cell, minutes)
    walk = cells.numbers(column)
    return _result(
        name,
        (walk < LISTED) & ~(np.abs(nearest - walk) <= ROUNDING),
        cells,
        "name a school at another distance, or none",
        f"{len(cell):,} walks",
    )


def _results(cells: Cells, cell: np.ndarray, minutes: np.ndarray, result: np.ndarray) -> Result:
    """Where every primary school within the walk is named, the cell's value is their mean."""
    name = "A cell's primary results lie between those of its schools, where all are named"
    if not cells.has(RESULTS):
        return Result(GROUP, name, "skipped", f"the bundle lacks {RESULTS}")
    known = np.isfinite(result) & (minutes <= WALK_REACH)
    lowest, highest = np.full(cells.count, np.inf), np.full(cells.count, -np.inf)
    np.minimum.at(lowest, cell[known], result[known])
    np.maximum.at(highest, cell[known], result[known])
    value = cells.numbers(RESULTS)
    all_named = (np.bincount(cell, minlength=cells.count) < NAMED) & np.isfinite(value)
    outside = (value < lowest - 0.06) | (value > highest + 0.06)  # a result is kept to a tenth
    return _result(
        name,
        all_named & outside,
        cells,
        "have a value that no mean of their schools gives",
        f"{int(all_named.sum()):,} cells",
    )
