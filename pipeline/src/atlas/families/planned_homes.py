"""Urban form and change: the homes still to be built within 500 m of a cell (`planned-homes`), and
the sites they are on, for the map and the reasons.

The larger planning applications of the GLA's Planning London Datahub (`planning_schemes`) are
joined into sites, and the certificates of new dwellings (`epc.new_dwellings`) take off the homes
that stand already (`indicators.planned_sites`). The total for each cell is public, as
`regeneration`'s is; the list of sites follows the marking of its own dataset in the catalogue.
"""

from collections.abc import Sequence
from datetime import date
from typing import Any

import numpy as np
import pandas as pd
from pyproj import Transformer

from atlas.datasets.cities.london import planning_schemes
from atlas.datasets.cities.london.planning_schemes import Scheme
from atlas.datasets.countries.gb import epc, ons_local_authorities
from atlas.families import Context, Family
from atlas.indicators import planned_sites, regeneration
from atlas.indicators.planned_sites import Site
from atlas.publish.listings import PlannedSite, PlannedSites

RADIUS = 500.0  # metres, in a straight line: near enough to hear and to walk past
DATASET = "gla-planning-schemes"
ALSO_FROM = ("epc-domestic", "os-code-point-open")
TO_WGS84 = Transformer.from_crs("EPSG:27700", "EPSG:4326", always_xy=True)


def _sites(ctx: Context) -> tuple[list[Site], date, dict[str, date]]:
    """The region's sites, the day the planning records were taken, and `_old_records`."""
    schemes, today = planning_schemes.read_schemes(
        planning_schemes.fetch(ctx.data_dir), ctx.postcodes
    )
    inside = ctx.postcodes_inside()
    inside = inside.loc[~inside.index.duplicated()]
    homes = epc.new_dwellings(ctx.data_dir, ctx.region_id, set(inside.index))
    where = inside.reindex(pd.Index(homes["postcode"]))
    homes = homes.assign(x=where["Easting"].to_numpy(), y=where["Northing"].to_numpy())
    return planned_sites.sites(schemes, homes, today), today, _old_records(ctx, schemes, today)


def _old_records(ctx: Context, schemes: Sequence[Scheme], today: date) -> dict[str, date]:
    """The local authorities, as the ONS names them, whose planning records are out of date. The
    Datahub shortens a name ("Richmond") and writes "&" for "and". A development corporation has
    no area of its own here, so it is left out."""
    old = planning_schemes.old_records(schemes, today)
    names = ons_local_authorities.names(
        ons_local_authorities.fetch(ctx.data_dir, ctx.region_id)
    ).values()
    return {
        name: when
        for borough, when in old.items()
        for name in names
        if name.startswith(borough.replace("&", "and"))
    }


def columns(ctx: Context) -> dict[str, Sequence[Any]]:
    found, _, old = _sites(ctx)
    coming = [s for s in found if s.stage in ("building", "permission") and s.counted > 0]
    near = regeneration.sum_within(
        np.array([(s.x, s.y) for s in coming], dtype=float).reshape(-1, 2),
        np.array([s.counted for s in coming], dtype=float),
        ctx.cells,
        RADIUS,
    )
    boundaries = ons_local_authorities.fetch(ctx.data_dir, ctx.region_id)
    behind = {c for c, name in ons_local_authorities.names(boundaries).items() if name in old}
    # A total that reaches into old records would look like a fact: 0 there may be a new estate, and
    # a larger number may leave one out. So the cell has none, on either side of the boundary.
    unknown = (
        ons_local_authorities.near(boundaries, ctx.cells, behind, RADIUS)
        if behind
        else [False] * len(ctx.cells)
    )
    return {
        "planned-homes": [
            None if gap else float(round(v)) for gap, v in zip(unknown, near, strict=True)
        ]
    }


def planned(ctx: Context) -> PlannedSites:
    found, today, old = _sites(ctx)
    lng, lat = TO_WGS84.transform([s.x for s in found], [s.y for s in found])
    return PlannedSites(
        sites=[
            PlannedSite(
                name=s.name,
                borough=s.borough,
                ref=s.ref,
                stage=s.stage,
                lat=round(float(a), 6),
                lng=round(float(b), 6),
                homes=None if s.unrecorded else s.homes,
                left=None if s.unrecorded else s.left,
                rooms=s.rooms,
                rooms_left=s.rooms_left,
                counted=s.counted,
                floorspace=round(s.floorspace) or None,
                storeys=s.storeys,
                since=f"{s.since:%Y-%m}" if s.since else None,
            )
            for s, a, b in zip(found, lat, lng, strict=True)
        ],
        dataset=DATASET,
        also_from=ALSO_FROM,
        radius=RADIUS,
        as_of=today.isoformat(),
        old_records={name: f"{when:%Y-%m}" for name, when in old.items()},
    )


# The Datahub is London's, and its licence is not stated (D07): a commercial build leaves it out.
FAMILY = Family(
    "planned homes",
    columns,
    regions=("london",),
    built_from={"planned-homes": ("gla-planning-london-datahub", "epc-domestic")},
    listing=planned,
    listing_from=(DATASET, *ALSO_FROM),
)
