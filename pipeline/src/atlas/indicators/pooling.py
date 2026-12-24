"""Pooling what happens at points over a cell and the cells around it.

A cell holds too few sales, certificates or places for a stable figure of its own, so a median is
taken over the cell and the cells within a number of steps of it, and a cell with too few around it
has no value.
"""

import h3
import numpy as np
import pandas as pd


def pooled_median(
    table: pd.DataFrame, column: str, cells: list[str], steps: int, minimum: int
) -> pd.Series:
    """The median of `column` over the rows of `table` (which has a `cell` for each) in each cell
    and the cells within `steps` of it. A cell with fewer than `minimum` values around it has no
    value. A missing value is not counted."""
    by_cell = {
        str(cell): group.dropna().to_numpy(dtype=float)
        for cell, group in table.groupby("cell")[column]
    }
    out = np.full(len(cells), np.nan)
    for position, cell in enumerate(cells):
        around = [by_cell[c] for c in h3.grid_disk(cell, steps) if c in by_cell]
        if around:
            values = np.concatenate(around)
            if len(values) >= minimum:
                out[position] = float(np.median(values))
    return pd.Series(out, index=cells)


def per_km2(counts: pd.Series, cells: list[str], steps: int) -> pd.Series:
    """The count a square kilometre over each cell and the cells within `steps` of it that
    `counts` has (indexed by cell). A cell with none of them has no value."""
    present = set(counts.index)
    out = np.full(len(cells), np.nan)
    for i, cell in enumerate(cells):
        near = [c for c in h3.grid_disk(cell, steps) if c in present]
        if near:
            area = sum(h3.cell_area(c, "km^2") for c in near)
            out[i] = float(counts.reindex(near).sum()) / area
    return pd.Series(out, index=cells)


def mean_over_disk(values: pd.Series, cells: list[str], steps: int) -> pd.Series:
    """The mean of `values` (indexed by cell) over each cell and the cells within `steps` of it
    that `values` has, not counting a missing value. A cell with none has no value."""
    out = np.full(len(cells), np.nan)
    for i, cell in enumerate(cells):
        near = [c for c in h3.grid_disk(cell, steps) if c in values.index]
        found = values.reindex(near).dropna()
        if len(found):
            out[i] = float(found.mean())
    return pd.Series(out, index=cells)


def nearest(values: pd.Series, cells: list[str], steps: int) -> pd.Series:
    """`values` (indexed by cell) with its gaps filled: a cell without a value takes the mean of
    the nearest ring of cells that has any, up to `steps` away. Further than that it stays a gap."""
    known = {str(cell): float(value) for cell, value in values.dropna().items()}
    out = np.full(len(cells), np.nan)
    if not known:
        return pd.Series(out, index=cells)
    for i, cell in enumerate(cells):
        if cell in known:
            out[i] = known[cell]
            continue
        for step in range(1, steps + 1):
            near = [known[c] for c in h3.grid_ring(cell, step) if c in known]
            if near:
                out[i] = float(np.mean(near))
                break
    return pd.Series(out, index=cells)
