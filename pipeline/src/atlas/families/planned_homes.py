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
from atlas.datasets.countries.gb import epc
from atlas.families import Context, Family
from atlas.indicators import planned_sites, regeneration
from atlas.indicators.planned_sites import Site
from atlas.publish.bundle import PlannedSite, PlannedSites

RADIUS = 500.0  # metres, in a straight line: near enough to hear and to walk past
DATASET = "gla-planning-schemes"
ALSO_FROM = ("epc-domestic", "os-code-point-open")
TO_WGS84 = Transformer.from_crs("EPSG:27700", "EPSG:4326", always_xy=True)


def _sites(ctx: Context) -> tuple[list[Site], date]:
    """The region's sites, and the day the planning records were taken."""
    schemes, today = planning_schemes.read_schemes(
        planning_schemes.fetch(ctx.data_dir), ctx.postcodes
    )
    inside = ctx.postcodes_inside()
    inside = inside.loc[~inside.index.duplicated()]
    homes = epc.new_dwellings(ctx.data_dir, ctx.region_id, set(inside.index))
    where = inside.reindex(pd.Index(homes["postcode"]))
    homes = homes.assign(x=where["Easting"].to_numpy(), y=where["Northing"].to_numpy())
    return planned_sites.sites(schemes, homes, today), today


def columns(ctx: Context) -> dict[str, Sequence[Any]]:
    found, _ = _sites(ctx)
    coming = [s for s in found if s.stage != "waiting" and s.left > 0]
    near = regeneration.sum_within(
        np.array([(s.x, s.y) for s in coming], dtype=float).reshape(-1, 2),
        np.array([s.left for s in coming], dtype=float),
        ctx.cells,
        RADIUS,
    )
    return {"planned-homes": [float(v) for v in near]}


def planned(ctx: Context) -> PlannedSites:
    found, today = _sites(ctx)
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
                homes=s.homes,
                left=s.left,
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
    )


# The Datahub is London's, and its licence is not stated (D07): a commercial build leaves it out.
FAMILY = Family(
    "planned homes",
    columns,
    regions=("london",),
    built_from={"planned-homes": ("gla-planning-london-datahub", "epc-domestic")},
    planned=planned,
    planned_dataset=DATASET,
)
