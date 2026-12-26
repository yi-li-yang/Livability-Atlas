"""The renting cost indicator: an estimate of the average monthly private rent around each cell.

The ONS's average for a borough sets the level. Two things move a cell away from it:

    rent = borough average × (price here / price in the borough) ^ PRICE_SLOPE × district factor

then every cell of the borough is scaled by one number, so that the borough's private homes still
average the ONS's figure. The price is the price per square metre (`buying-cost`). The district
factor is how far the rents of the postcode district are from what the borough and the prices say,
size of home by size of home. Spike S3 holds the comparison of the methods and the evidence for
each constant.
"""

from collections.abc import Mapping
from typing import cast

import numpy as np
import pandas as pd

from atlas.indicators import pooling

# Homes that are 10% dearer to buy a square metre are about 5% dearer to rent. Both constants are
# the ones that predict best the rents of boroughs left out of the choice (spike S3). The slope is
# chosen with no district rents in the formula, because it matters most where there are few.
PRICE_SLOPE = 0.55
# A district's rents count as n / (n + 50) of the difference they show: 200 rents count for 80%.
PRIOR_RENTS = 50
# A gap is filled from the nearest cells within this many steps, about 3 km.
REACH = 10


def complete_averages(averages: Mapping[str, float], boroughs: pd.DataFrame) -> dict[str, float]:
    """`averages` (by borough) with a value for each borough that has none and has rents in
    `boroughs` (`area`, `bedrooms`, `count`, `median`), as the City of London does: its rents are
    set against the median borough's, size by size, and the ratio is applied to the averages."""
    logs = pd.DataFrame(np.log(boroughs.pivot(index="area", columns="bedrooms", values="median")))
    counts = boroughs.pivot(index="area", columns="bedrooms", values="count").fillna(0)
    known = [area for area in logs.index if area in averages]
    if not known:
        return dict(averages)
    apart = logs - logs.loc[known].median()
    index = (apart * counts).sum(axis=1) / counts.where(apart.notna(), 0).sum(axis=1)
    level = float(np.median([np.log(averages[area]) - index[area] for area in known]))
    placed = {
        str(area): float(np.exp(level + index[area]))
        for area in logs.index
        if area not in averages and np.isfinite(index[area])
    }
    return {**averages, **placed}


def local_rents(
    averages: Mapping[str, float],
    boroughs: pd.DataFrame,
    districts: pd.DataFrame,
    homes: pd.DataFrame,
    price: pd.Series,
    owner: Mapping[str, str | None],
    cells: list[str],
) -> pd.Series:
    """The estimated rent of each cell. `averages` is the ONS's average rent by borough;
    `boroughs` and `districts` are the medians of its rents by size of home (`area`, `bedrooms`,
    `count`, `median`); `homes` has a row for each home (`cell`, `district`, and whether it is
    `private`ly rented); `price` is the price per square metre by cell, and `owner` the borough of
    each cell.

    A gap is filled from the nearest cells within `REACH`: a cell with no price takes theirs, and
    a cell with no homes takes their rent. Further away, it counts as at the middle of its
    borough. A cell in no borough with an average has no rent."""
    counted = (
        homes.assign(borough=[owner.get(cell) for cell in homes["cell"]])
        .groupby(["cell", "district", "borough"])["private"]
        .agg(["sum", "size"])
        .astype(float)
        .reset_index()
    )
    cell, district = _column(counted, "cell"), _column(counted, "district")
    borough, every = _column(counted, "borough"), _column(counted, "size")
    # A borough's middle is that of its private homes, or of all its homes if none is known to be.
    private = _column(counted, "sum")
    rented = _each(borough, cast(pd.Series, private.groupby(borough).sum())) > 0
    weight = private.where(rented, every)

    log_price = _log(_each(cell, pooling.nearest(price, sorted(set(cell)), REACH)))
    move = PRICE_SLOPE * (log_price - _each(borough, _mean(log_price, weight, borough)))
    move = move.fillna(0.0)
    said = pd.DataFrame({"district": district, "borough": borough, "move": move, "weight": weight})
    apart = _each(district, _district_factor(said, boroughs, districts)).fillna(0.0)
    moved = move + _each(cell, _mean(apart, every, cell))
    factor = pd.Series(np.exp(moved.to_numpy()), index=moved.index)
    average = _each(borough, pd.Series(dict(averages), dtype=float))
    rent = average * factor / _each(borough, _mean(factor, weight, borough))
    # The parts of a cell, one for each district in it, have the same rent.
    found = pooling.nearest(pd.Series(rent.groupby(cell).first()), cells, REACH)
    middle = pd.Series([averages.get(owner.get(c) or "") for c in cells], index=cells, dtype=float)
    return found.fillna(middle)


def by_size(
    estimate: pd.Series,
    averages: Mapping[str, float],
    of_size: Mapping[str, float],
    owner: Mapping[str, str | None],
) -> pd.Series:
    """The estimated rent of a home of one size in each cell: the borough's average for that size
    (`of_size`), moved as far as the cell's rent for all homes (`estimate`) is from the borough's
    average for all homes (`averages`). A borough with no average for the size takes the middle
    borough's step from all homes to the size."""
    steps = {b: of_size[b] / averages[b] for b in of_size if b in averages}
    middle = float(np.median(list(steps.values()))) if steps else np.nan
    boroughs = [owner.get(str(cell)) or "" for cell in estimate.index]
    return estimate * np.array([steps.get(b, middle) for b in boroughs])


def _column(table: pd.DataFrame, name: str) -> pd.Series:
    return cast(pd.Series, table[name])


def _each(keys: pd.Series, values: pd.Series) -> pd.Series:
    """The value of each key, in the order of `keys`, or NaN for a key without one."""
    return pd.Series(values.reindex(pd.Index(keys)).to_numpy(dtype=float), index=keys.index)


def _mean(values: pd.Series, weights: pd.Series, by: pd.Series) -> pd.Series:
    """The weighted mean of `values` in each group, without the missing ones."""
    there = values.notna()
    sums = (values * weights)[there].groupby(by[there]).sum()
    return sums / weights[there].groupby(by[there]).sum()


def _district_factor(
    parts: pd.DataFrame, boroughs: pd.DataFrame, districts: pd.DataFrame
) -> pd.Series:
    """How far each district's rents are, as a logarithm, from what its boroughs' rents and its
    prices say, over the sizes of home by their count, and drawn to 0 where the rents are few."""
    district, weight = _column(parts, "district"), _column(parts, "weight")
    total = pd.Series(0.0, index=sorted(set(districts["area"])))
    count = total.copy()
    for size, rows in districts.groupby("bedrooms"):
        median = _log_median(boroughs.loc[boroughs["bedrooms"] == size])
        said = _each(_column(parts, "borough"), median) + _column(parts, "move")
        found = _log_median(rows)
        apart = (found - _mean(said, weight, district).reindex(found.index)).dropna()
        n = pd.Series(rows["count"].to_numpy(dtype=float), index=found.index).reindex(apart.index)
        total = total.add(apart * n, fill_value=0.0)
        count = count.add(n, fill_value=0.0)
    return total / (count + PRIOR_RENTS)


def _log(values: pd.Series) -> pd.Series:
    return pd.Series(np.log(values.to_numpy(dtype=float)), index=values.index)


def _log_median(rows: pd.DataFrame) -> pd.Series:
    return _log(_column(rows.set_index("area"), "median"))
