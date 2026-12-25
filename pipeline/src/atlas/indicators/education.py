"""The education indicators: the minutes on foot to the nearest primary school and the nearest
secondary school, and what the schools that a child would go to are like.

A child seldom goes to one school that the map can name: in January 2016 only a third of London's
primary pupils went to the school nearest their home. So a measure of the schools is their mean,
each weighted by its pupils and by a weight that falls with the distance as pupils' choices do
(`likely_mean`). The two scales are the ones with which the mean came closest to the schools that
the children of each small area did go to, in the London Schools Atlas's count of pupils from each
area to each school."""

from collections.abc import Sequence

import numpy as np
import pandas as pd
from scipy.spatial import KDTree

from atlas.datasets.countries.gb.ofsted import (
    AREAS,
    GRADED_ON,
    KEY_JUDGEMENTS,
    QUALITY,
    VISITED_ON,
)
from atlas.spatial.grid import cell_centres_bng
from atlas.spatial.walking import SPEED, Network

WALK_SCALE = 5.0  # minutes: a primary school this much further off counts 1/e (0.37) as much
WALK_REACH = 25.0  # minutes: 2,000 m, the CIHT's preferred maximum walk to school
TRAVEL_SCALE = 1000.0  # metres in a straight line, the same for a secondary school
TRAVEL_REACH = 5000.0  # metres: beyond five scales a school's weight is under 1%
NAMED = 6  # the schools of a phase that the reasons can name (spec of 24 December 2026)
LONGEST_WALK = 90.0  # minutes: from every cell with homes a school of each phase is nearer
# Metres from a school to the nearest street: beyond this the walk to it is an estimate. Every
# London school is within 137, and the streets that the pipeline holds end soon after London does.
OFF_STREETS = 150.0

Near = Sequence[tuple[np.ndarray, np.ndarray]]


def _points(schools: pd.DataFrame) -> np.ndarray:
    return np.column_stack([schools["Easting"].to_numpy(), schools["Northing"].to_numpy()])


def school_minutes(
    network: Network, schools: pd.DataFrame, cells: list[str]
) -> dict[str, pd.Series]:
    """The walking minutes from each cell's centre to the nearest school of each phase, along
    streets and paths. `schools` has `Easting`, `Northing`, `primary` and `secondary` columns."""
    origins = cell_centres_bng(cells)
    result: dict[str, pd.Series] = {}
    for indicator, phase in (("primary-schools", "primary"), ("secondary-schools", "secondary")):
        chosen = schools.loc[schools[phase]]
        minutes = network.minutes_to_nearest(places=_points(chosen), origins=origins)
        result[indicator] = pd.Series(minutes, index=cells)
    return result


def primaries_near(network: Network, schools: pd.DataFrame, cells: list[str]) -> Near:
    """For each cell, the positions in `schools` of those within a walk of `WALK_REACH`, and how
    far each is as a multiple of `WALK_SCALE`."""
    found = network.times_within(_points(schools), cell_centres_bng(cells), WALK_REACH)
    return [(which, minutes / WALK_SCALE) for which, minutes in found]


def secondaries_near(schools: pd.DataFrame, cells: list[str]) -> Near:
    """For each cell, the positions in `schools` of those within `TRAVEL_REACH` in a straight line,
    since a secondary pupil goes by bus or train as often as on foot, and how far each is as a
    multiple of `TRAVEL_SCALE`."""
    places, origins = _points(schools).astype(float), cell_centres_bng(cells)
    found = [
        np.array(f, dtype=np.int64) for f in KDTree(places).query_ball_point(origins, TRAVEL_REACH)
    ]
    return [
        (which, np.hypot(*(places[which] - origin).T) / TRAVEL_SCALE)
        for which, origin in zip(found, origins, strict=True)
    ]


def walk_estimated(network: Network, schools: pd.DataFrame) -> np.ndarray:
    """Whether the last part of the walk to each school is a straight line over streets that the
    network does not hold, as for a school outside the region."""
    return network.off_the_streets(_points(schools).astype(float)) > OFF_STREETS


def nearest_schools(
    network: Network,
    schools: pd.DataFrame,
    cells: list[str],
    *,
    walk: float = np.inf,
    line: float = np.inf,
) -> list[tuple[int, int, float]]:
    """The schools to name for each cell, as (position in `cells`, position in `schools`, minutes on
    foot), nearest first: the `NAMED` nearest of those that the cell's measures read, within `walk`
    minutes on foot and `line` metres in a straight line, or the nearest one where none is."""
    origins, places = cell_centres_bng(cells), _points(schools).astype(float)
    # A walk is as long one way as the other, and there are fewer schools near than cells to search
    # from. The register is England's, and a walk is never shorter than the straight line.
    gap, _ = KDTree(origins).query(places)
    near = np.flatnonzero(np.asarray(gap) <= LONGEST_WALK * SPEED)
    if len(near) == 0:
        return []
    reached = network.times_within(origins, places[near], LONGEST_WALK)
    cell = np.concatenate([found for found, _ in reached])
    minutes = np.concatenate([m for _, m in reached])
    school = np.repeat(near, [len(found) for found, _ in reached])
    order = np.lexsort((school, minutes, cell))
    cell, school, minutes = cell[order], school[order], minutes[order]
    straight = np.hypot(*(places[school] - origins[cell]).T)
    nearest = ~pd.Series(cell).duplicated().to_numpy()
    kept = np.flatnonzero(nearest | ((minutes <= walk) & (straight <= line)))
    rank = pd.Series(cell[kept]).groupby(cell[kept]).cumcount().to_numpy()
    kept = kept[rank < NAMED]
    return [
        (int(c), int(s), float(m))
        for c, s, m in zip(cell[kept], school[kept], minutes[kept], strict=True)
    ]


def likely_mean(near: Near, values: np.ndarray, pupils: np.ndarray) -> np.ndarray:
    """The mean of the schools' `values` for each cell, each school weighted by its `pupils` times
    e to the minus how far it is (in scales, from `near`). A school with no value is left out, one
    with no count of pupils weighs as the mean of the others, and a cell with no school in reach
    that has a value gets NaN."""
    known = np.isfinite(values)
    size = np.where(np.isfinite(pupils) & (pupils > 0), pupils, np.nan)
    size = np.where(np.isnan(size), np.nanmean(size) if np.isfinite(size).any() else 1.0, size)
    result = np.full(len(near), np.nan)
    for position, (which, distance) in enumerate(near):
        given = known[which]
        if given.any():
            chosen = which[given]
            # Measured from the nearest, which changes no share and keeps the weights above 0.
            weight = size[chosen] * np.exp(distance[given].min() - distance[given])
            result[position] = float(np.average(values[chosen], weights=weight))
    return result


def both_phases(primary: np.ndarray, secondary: np.ndarray) -> np.ndarray:
    """The mean of the two phases' values for each cell. A child goes through both, so each counts
    the same, however many schools it has. Where one phase has no value, the other's stands."""
    values = np.where(np.isfinite(primary), primary, secondary)
    others = np.where(np.isfinite(secondary), secondary, primary)
    return (values + others) / 2


# What Ofsted's file says of a school's latest inspections, and the level it stands for.
BELOW, MEETS, ABOVE = 0.0, 50.0, 100.0
BELOW_EXPECTED = ["Needs attention", "Urgent improvement"]
STRONG = ["Strong standard", "Exceptional"]
TEACHING = ["Curriculum and teaching", "Achievement"]  # what quality of education became
GRADES = ["1", "2", "3", "4"]  # outstanding, good, requires improvement, inadequate
# A visit without grades says whether the school keeps its grade, or what inspectors would expect
# of an inspection with grades now (Ofsted's school inspection handbooks, "Outcomes of an ungraded
# inspection").
UNCHANGED = {
    "School remains Good": MEETS,
    "School remains Outstanding": ABOVE,
    "Standards maintained": MEETS,  # good or outstanding: the file does not say which
}
CHANGED = {
    "School remains Good (Improving) - S5 Next": ABOVE,  # it might have been judged outstanding
    "Improved significantly": ABOVE,  # every judgement would be outstanding
    "School remains Outstanding (Concerns) - S5 Next": MEETS,  # it might not have been outstanding
    "School remains Good (Concerns) - S5 Next": BELOW,  # it might not have been good
    "Some aspects not as strong": BELOW,  # a judgement would be below good
}


def inspection_level(judgements: pd.DataFrame) -> pd.Series:
    """The level of each school's latest inspection: below the standard (0), meeting it (50) or
    above it (100), or NaN where the file gives no judgement to go on.

    Ofsted has changed its grades twice, so a level rests on what each kind of inspection says:

    - A report card (since November 2025) is below if safeguarding standards are not met or any area
      needs attention or urgent improvement, and above if both curriculum and teaching, and
      achievement, are strong or exceptional.
    - An inspection with grades (2019 to 2025) is below if any of its four key judgements is
      requires improvement or inadequate, and above if its quality of education is outstanding. The
      single overall grade is not used: Ofsted gives none since September 2024.
    - A visit without grades counts by what it says a graded inspection would find: outstanding is
      above, good meets the standard, and less than good is below.

    The latest inspection counts. A visit that finds no change leaves an earlier grade as it was.
    """

    def among(columns: list[str], words: list[str]) -> np.ndarray:
        return np.column_stack(
            [np.isin(judgements[c].to_numpy(dtype=object), words) for c in columns]
        )

    outcomes = judgements["Ungraded inspection overall outcome"].tolist()
    level = np.array([UNCHANGED.get(outcome, np.nan) for outcome in outcomes])

    graded = among([QUALITY], GRADES)[:, 0]
    level[graded] = MEETS
    level[graded & among([QUALITY], ["1"])[:, 0]] = ABOVE
    level[graded & among(KEY_JUDGEMENTS, ["3", "4"]).any(axis=1)] = BELOW

    graded_on, visited_on = (
        pd.to_datetime(judgements[c], format="%d/%m/%Y") for c in (GRADED_ON, VISITED_ON)
    )
    changed = np.array([CHANGED.get(outcome, np.nan) for outcome in outcomes])
    latest = np.isfinite(changed) & (~graded | np.asarray(visited_on > graded_on))
    level[latest] = changed[latest]

    safeguarding = judgements["Safeguarding standards"].to_numpy(dtype=object)
    card = np.asarray(pd.notna(safeguarding))
    level[card] = MEETS
    level[card & among(TEACHING, STRONG).all(axis=1)] = ABOVE
    level[card & ((safeguarding != "Met") | among(AREAS, BELOW_EXPECTED).any(axis=1))] = BELOW
    return pd.Series(level)
