"""Education: what the schools that a child would go to are like. How well their pupils do at the
end of primary school (`primary-school-results`) and at GCSE (`school-league-tables`), and how
their latest inspections went (`school-inspections`).

Each is a mean over the open, state-funded, mainstream schools near a cell, weighted by their
pupils and by how likely a child is to go so far (`education.likely_mean`). See the indicators'
methods in the catalogue.
"""

from collections.abc import Sequence
from typing import Any

import numpy as np

from atlas.datasets.countries.gb import dfe_ks2, dfe_ks4, gias, ofsted
from atlas.families import Context, Family
from atlas.indicators import education


def columns(ctx: Context) -> dict[str, Sequence[Any]]:
    register = gias.read_schools(gias.fetch(ctx.data_dir))
    judgements = ofsted.read_judgements(ofsted.fetch(ctx.data_dir))
    levels = dict(zip(judgements["URN"], education.inspection_level(judgements), strict=True))

    primary = register.loc[register["primary"]].reset_index(drop=True)
    at_eleven = gias.matched(primary, dfe_ks2.read_results(*dfe_ks2.fetch(ctx.data_dir)))
    near_primaries = education.primaries_near(ctx.network, primary, ctx.cells)

    secondary = register.loc[register["secondary"]].reset_index(drop=True)
    at_sixteen = gias.matched(secondary, dfe_ks4.read_attainment(dfe_ks4.fetch(ctx.data_dir)))
    near_secondaries = education.secondaries_near(secondary, ctx.cells)

    inspected = [
        education.likely_mean(
            near, _numbers(schools["URN"].map(levels)), _numbers(results["pupils"])
        )
        for near, schools, results in (
            (near_primaries, primary, at_eleven),
            (near_secondaries, secondary, at_sixteen),
        )
    ]
    return {
        "primary-school-results": _values(
            education.likely_mean(
                near_primaries, _numbers(at_eleven["expected"]), _numbers(at_eleven["pupils"])
            )
        ),
        "school-league-tables": _values(
            education.likely_mean(
                near_secondaries,
                _numbers(at_sixteen["attainment8"]),
                _numbers(at_sixteen["pupils"]),
            )
        ),
        "school-inspections": _values(education.both_phases(*inspected)),
    }


def _numbers(column: Any) -> np.ndarray:
    return np.asarray(column, dtype=float)


def _values(numbers: np.ndarray) -> list[float | None]:
    return [None if np.isnan(n) else float(n) for n in numbers]


FAMILY = Family("school_results", columns)
