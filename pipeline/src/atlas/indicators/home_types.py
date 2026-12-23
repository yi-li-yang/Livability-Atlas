"""What the homes are: the share of them that are houses, and what a flat and a house sell for.

The council tax list counts every home by its type, but only for an LSOA, which may lie over
several cells. The energy certificates say where a home stands, but miss the homes that were not
sold, let or improved since 2008, which are more often houses: about 90% of London's flats have a
certificate and 65% of its houses. So the council tax list says how many homes of each kind an area
has, and the certificates say how they fall between its cells.
"""

import pandas as pd

from atlas.indicators.pooling import pooled_median

# The certificates' property types. A maisonette has a front door of its own but is part of a
# building, and the council tax list counts it with the flats. A park home is neither.
KIND = {"House": "houses", "Bungalow": "houses", "Flat": "flats", "Maisonette": "flats"}

STEPS = 2
MINIMUM_SALES = 10


def share_of_houses(homes: pd.DataFrame, listed: pd.DataFrame, cells: list[str]) -> pd.Series:
    """The percentage of the homes in each cell that are houses, not flats.

    `homes` has the `property_type`, the `area` (an LSOA) and the `cell` of each home with a
    certificate, and `listed` the number of `houses` and `flats` in each area. Homes in an area
    that `listed` lacks count as the certificates have them. A cell with no home has no value."""
    kind = homes["property_type"].map(KIND.get)
    totals = {}
    for name in ("houses", "flats"):
        placed = homes.loc[kind == name, ["area", "cell"]].fillna({"area": ""})
        certified = placed.groupby("area")["cell"].transform("size")
        # Each home with a certificate stands for as many homes of its kind as its area has for
        # each that is certified.
        stands_for = (placed["area"].map(listed[name]).astype(float) / certified).fillna(1.0)
        totals[name] = stands_for.groupby(placed["cell"]).sum().reindex(cells).fillna(0.0)
    every = totals["houses"] + totals["flats"]
    return 100.0 * totals["houses"] / every.where(every > 0)


def prices(sales: pd.DataFrame, cells: list[str]) -> tuple[pd.Series, pd.Series]:
    """The median price of the flats, and of the houses, sold in each cell and the cells within
    `STEPS` of it. `sales` has a `cell`, a `price` and a `type` ("F" is a flat) for each sale. A
    cell with fewer than `MINIMUM_SALES` of a kind around it has no price for it."""
    flat = sales["type"] == "F"
    flats, houses = (
        pooled_median(sales.loc[kind], "price", cells, STEPS, MINIMUM_SALES)
        for kind in (flat, ~flat)
    )
    return flats, houses
