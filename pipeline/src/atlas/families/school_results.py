"""Education: what the schools that a child would go to are like. How well their pupils do at the
end of primary school (`primary-school-results`) and at GCSE (`school-league-tables`), and how
their latest inspections went (`inspection-levels`).

Each is a mean over the open, state-funded, mainstream schools near a cell, weighted by their
pupils and by how likely a child is to go so far (`education.likely_mean`). See the indicators'
methods in the catalogue. The listing names the schools nearest to each cell, with the same results
that the means are made of, so that a family can check the schools behind a number.
"""

from collections.abc import Sequence
from typing import Any

import numpy as np
import pandas as pd

from atlas.datasets.countries.gb import dfe_ks2, dfe_ks4, gias, ofsted
from atlas.families import Context, Family
from atlas.indicators import education
from atlas.publish.listings import School, Schools

# Each phase of schooling, and the factor of the catalogue that its results count in.
FACTORS = {"primary": "primary-education", "secondary": "secondary-education"}
LISTED_FROM = ("dfe-gias", "dfe-ks2-performance", "dfe-ks4-performance", "openstreetmap")


def _phases(ctx: Context) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """The primary schools, their results in the same order, and the same of the secondary ones."""
    register = gias.read_schools(gias.fetch(ctx.data_dir))
    primary = register.loc[register["primary"]].reset_index(drop=True)
    at_eleven = gias.matched(primary, dfe_ks2.read_results(*dfe_ks2.fetch(ctx.data_dir)))
    secondary = register.loc[register["secondary"]].reset_index(drop=True)
    at_sixteen = gias.matched(secondary, dfe_ks4.read_attainment(dfe_ks4.fetch(ctx.data_dir)))
    return primary, at_eleven, secondary, at_sixteen


def columns(ctx: Context) -> dict[str, Sequence[Any]]:
    primary, at_eleven, secondary, at_sixteen = _phases(ctx)
    judgements = ofsted.read_judgements(ofsted.fetch(ctx.data_dir))
    levels = dict(zip(judgements["URN"], education.inspection_level(judgements), strict=True))
    near_primaries = education.primaries_near(ctx.network, primary, ctx.cells)
    near_secondaries = education.secondaries_near(secondary, ctx.cells)

    inspected = [
        education.likely_mean(
            near,
            _numbers([levels.get(urn, np.nan) for urn in schools["URN"]]),
            _numbers(results["pupils"]),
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
        "inspection-levels": _values(education.both_phases(*inspected)),
    }


def _numbers(column: Any) -> np.ndarray:
    return np.asarray(column, dtype=float)


def _values(numbers: np.ndarray) -> list[float | None]:
    return [None if np.isnan(n) else float(n) for n in numbers]


def listing(ctx: Context) -> Schools:
    """The schools nearest to each cell by name, with the results that the means are made of."""
    details = gias.read_details(gias.fetch(ctx.data_dir))
    primary, at_eleven, secondary, at_sixteen = _phases(ctx)
    at_eleven = at_eleven.rename(columns={"expected": "result"})
    # The score is of one year, so it has no latest year of its own.
    at_sixteen = at_sixteen.rename(columns={"attainment8": "result"}).assign(latest=np.nan)

    schools: list[School] = []
    nearest: list[tuple[int, int, float]] = []
    for phase, places, results, reach in (
        ("primary", primary, at_eleven, {"walk": education.WALK_REACH}),
        ("secondary", secondary, at_sixteen, {"line": education.TRAVEL_REACH}),
    ):
        found = education.nearest_schools(ctx.network, places, ctx.cells, **reach)
        used = sorted({school for _, school, _ in found})
        position = {school: len(schools) + i for i, school in enumerate(used)}
        nearest += [(cell, position[school], minutes) for cell, school, minutes in found]
        looked_at = sorted({year for years in results["years"].dropna() for year in years})
        estimated = education.walk_estimated(ctx.network, places)
        schools += [
            _school(
                phase,
                int(places["URN"].iloc[s]),
                details,
                results.iloc[s],
                looked_at,
                bool(estimated[s]),
            )
            for s in used
        ]
    nearest.sort(key=lambda link: link[0])  # by cell: each phase's schools stay nearest first
    return Schools(schools, nearest, FACTORS, LISTED_FROM)


def _school(
    phase: str,
    urn: int,
    details: pd.DataFrame,
    result: pd.Series,
    looked_at: Sequence[int],
    walk_estimated: bool,
) -> School:
    """A school of the listing. One without a result has the years `looked_at` for the others."""
    about = details.loc[urn]
    known = bool(np.isfinite(result["result"]))
    years = result["years"] if known else looked_at
    return School(
        urn=urn,
        phase=phase,
        name=about["name"],
        low_age=_whole(about["low_age"]),
        high_age=_whole(about["high_age"]),
        sex=about["sex"],
        faith=about["faith"],
        selective=bool(about["selective"]),
        result=round(float(result["result"]), 1) if known else None,
        years=tuple(_school_year(year) for year in years),
        latest=float(result["latest"]) if known and len(years) > 1 else None,
        since=None if known else about["since"],
        closes=about["closes"],
        walk_estimated=walk_estimated,
    )


def _whole(number: float) -> int | None:
    return None if np.isnan(number) else int(number)


def _school_year(period: int) -> str:
    """202526 as "2025/26"."""
    text = str(period)
    return f"{text[:4]}/{text[4:]}"


FAMILY = Family("school_results", columns, listing=listing, listing_from=LISTED_FROM)
