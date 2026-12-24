"""Green space: the walk to a green space, and the walk to a large park (`nearest-green-space`,
`large-park-walk`).

No one source lists London's green spaces. OS Open Greenspace leaves out Epping Forest, Walthamstow
Wetlands, Highgate Wood and most of the Olympic Park, and no map of parks says which woods let the
public in, so the sources are read together, as Natural
England does for its own standard. See the indicators' methods in the catalogue.
"""

from collections.abc import Collection, Sequence
from typing import Any

import geopandas as gpd
import numpy as np

from atlas.datasets.cities.london.closed_grounds import CLOSED_GROUNDS
from atlas.datasets.countries.gb import (
    forestry_commission,
    natural_england,
    os_open_greenspace,
    planning_data,
)
from atlas.datasets.world import openstreetmap
from atlas.families import Context, Family
from atlas.indicators import green_space
from atlas.spatial.grid import bounds_bng, lonlat_box

# The smallest ground that counts for each indicator, in hectares: the "local" size and the "wider
# neighbourhood" size of Natural England's standard, and the London Plan's local and district parks.
SIZES = {"nearest-green-space": 2.0, "large-park-walk": 20.0}
MARGIN = 3000  # metres round the cells: further than a 30-minute walk along streets reaches
# What OpenStreetMap calls a place open to anyone, if it is not marked as closed. A garden there is
# often a square for its residents, so gardens come from Ordnance Survey alone.
OPEN_KINDS = ("park", "nature_reserve", "common", "village_green")
SPORTS_KIND = "recreation_ground"


def _named_public(table: gpd.GeoDataFrame) -> np.ndarray:
    return np.array([green_space.is_public_ground(n) for n in table["name"]], dtype=bool)


def _one_of(table: gpd.GeoDataFrame, column: str, values: Collection[str]) -> np.ndarray:
    return np.array([v in values for v in table[column]], dtype=bool)


def _grounds(ctx: Context) -> green_space.Grounds:
    bounds = bounds_bng(ctx.cells, margin=MARGIN)
    sites = os_open_greenspace.read_sites(os_open_greenspace.fetch(ctx.data_dir), bounds)
    parks = _one_of(sites, "function", [os_open_greenspace.PARK]) | _named_public(sites)
    areas = openstreetmap.read_green_areas(openstreetmap.fetch(ctx.data_dir, ctx.region_id))
    closed = np.array(list(areas["closed"]), dtype=bool) | _one_of(areas, "name", CLOSED_GROUNDS)
    of_kind = _one_of(areas, "kind", OPEN_KINDS)
    field = _one_of(areas, "kind", [SPORTS_KIND]) & _named_public(areas)
    commons = natural_england.read_areas(natural_england.fetch(ctx.data_dir, bounds))
    reserves = planning_data.read_areas(
        planning_data.fetch(ctx.data_dir, "local-nature-reserve"),
        lonlat_box(ctx.cells, margin=0.05),
    ).to_crs("EPSG:27700")
    woods = forestry_commission.read_woods(forestry_commission.fetch(ctx.data_dir, bounds))
    return green_space.grounds(
        [
            *np.asarray(sites.geometry)[parks],
            *np.asarray(areas.geometry)[(of_kind | field) & ~closed],
            *commons.geometry,
            *reserves.geometry,
            *woods,
        ],
        list(np.asarray(areas.geometry)[closed]),
        ctx.network,
    )


def columns(ctx: Context) -> dict[str, Sequence[Any]]:
    found = _grounds(ctx)
    gates = os_open_greenspace.read_access_points(
        os_open_greenspace.fetch(ctx.data_dir), bounds_bng(ctx.cells, margin=MARGIN)
    )
    return {
        indicator: [
            None if np.isnan(m) else float(m)
            for m in green_space.minutes(ctx.network, found, gates, ctx.cells, at_least=size)
        ]
        for indicator, size in SIZES.items()
    }


FAMILY = Family("green-space", columns)
