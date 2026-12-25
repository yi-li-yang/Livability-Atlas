"""Housing and cost: what the homes are (`houses`) and what one costs in all (`flat-price`,
`house-price`), so that a hard limit can ask for a kind of home and a typical price. See the
indicators' methods in the catalogue.
"""

from collections.abc import Sequence
from typing import Any

import geopandas as gpd
import pandas as pd

from atlas.datasets.countries.gb import hm_land_registry, ons_lsoa, voa_dwellings
from atlas.families import Context, Family
from atlas.indicators import home_types
from atlas.spatial.grid import bounds_bng


def _area_of(ctx: Context) -> pd.Series:
    """The LSOA that holds the centre of each postcode, indexed by the postcode."""
    inside = ctx.postcodes_inside()
    points = gpd.GeoDataFrame(
        index=inside.index,
        geometry=gpd.points_from_xy(inside["Easting"], inside["Northing"]),
        crs="EPSG:27700",
    )
    areas = ons_lsoa.read_boundaries(
        ons_lsoa.fetch(ctx.data_dir, bounds_bng(ctx.cells, margin=2000))
    )
    found = points.sjoin(areas, predicate="within")
    return pd.Series(found["LSOA21CD"].to_numpy(), index=found.index).groupby(level=0).first()


def columns(ctx: Context) -> dict[str, Sequence[Any]]:
    homes = ctx.homes.assign(area=_area_of(ctx).reindex(ctx.homes["postcode"]).to_numpy())
    listed = voa_dwellings.read_counts(voa_dwellings.fetch(ctx.data_dir))
    paths = hm_land_registry.fetch(ctx.data_dir, hm_land_registry.YEARS)
    flat, house = home_types.prices(ctx.located(hm_land_registry.read_sales(paths)), ctx.cells)
    built = {
        "houses": home_types.share_of_houses(homes, listed, ctx.cells),
        "flat-price": flat,
        "house-price": house,
    }
    return {i: [None if pd.isna(v) else float(v) for v in values] for i, values in built.items()}


FAMILY = Family(
    "home_types",
    columns,
    built_from={
        "houses": ("epc-domestic",),
        "flat-price": ("hm-land-registry-price-paid",),
        "house-price": ("hm-land-registry-price-paid",),
    },
)
