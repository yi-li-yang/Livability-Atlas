"""Writes the small data bundle that the web app's tests load: the cells within 8 steps of Soho.

The service level, the walk to the nearest station, the travel time to the default places, the
five crime rates, the options of the two choice indicators, the neighbourhoods, the homes in each
cell (so the parks around Soho have few or none), and the travel
files cut to these cells (their stations, the matrix between those, and the postcodes around)
come from a real
London bundle, so run `just data london` first. The other four indicators are FABRICATED, only so
that the tests have several factors to weigh, and so are the planned sites, whose real list may not
be published, and the schools: see README.md beside this file. From the repo root:

    uv run --project pipeline python web/e2e/fixtures/make_fixture.py
"""

import json
import shutil

import h3
import numpy as np
import pyarrow.parquet as pq

from atlas.catalogue.load import load_catalogue
from atlas.indicators import crime
from atlas.paths import REPO_ROOT, data_dir
from atlas.publish.bundle import (
    Choice,
    Homes,
    Neighbourhoods,
    Travel,
    write_bundle,
)
from atlas.publish.listings import PlannedSite, PlannedSites, School, Schools

OUT = REPO_ROOT / "web" / "e2e" / "fixtures" / "bundles"
SOHO = h3.latlng_to_cell(51.5136, -0.1337, 9)
CRIME = list(crime.CATEGORIES)
# The options of the two choice indicators that the fixture keeps, from the real bundle.
OPTIONS = {
    "faith": ("hindu", "sikh"),
    "your-community": ("religion-hindu", "ethnic-indian"),
}


def main() -> None:
    published = data_dir() / "published" / "london"
    version = json.loads((published / "latest.json").read_text(encoding="utf-8"))["version"]
    table = pq.read_table(published / version / "cells.parquet").to_pydict()
    values = dict(zip(table["cell"], table["service_level"], strict=True))
    cells = sorted(set(h3.grid_disk(SOHO, 8)) & set(values))
    row = {c: i for i, c in enumerate(table["cell"])}
    real = {
        "service-level": [values[c] for c in cells],
        "station-proximity": [table["station_proximity"][row[c]] for c in cells],
        "travel-time-to-places": [table["travel_time_to_places"][row[c]] for c in cells],
        **{
            indicator: [table[indicator.replace("-", "_")][row[c]] for c in cells]
            for indicator in CRIME
        },
    }
    manifest = json.loads((published / version / "manifest.json").read_text(encoding="utf-8"))
    choices = {}
    for indicator in manifest["indicators"]:
        wanted = OPTIONS.get(indicator["id"])
        if wanted is None:
            continue
        choices[indicator["id"]] = [
            Choice(
                id=option["id"],
                name=option["name"],
                group=option["group"],
                values=[table[option["column"]][row[c]] for c in cells],
            )
            for option in indicator["options"]
            if option["id"] in wanted
        ]
    # The neighbourhoods the cells are in, renumbered for the cells that the fixture keeps.
    old = [table["neighbourhood"][row[c]] for c in cells]
    kept = sorted({i for i in old if i is not None})
    renumbered = {i: n for n, i in enumerate(kept)}
    neighbourhoods = Neighbourhoods(
        listing=[
            (
                manifest["neighbourhoods"][i]["name"],
                manifest["neighbourhoods"][i]["area"],
            )
            for i in kept
        ],
        of_cell=[None if i is None else renumbered[i] for i in old],
        datasets=["hoc-msoa-names", "ons-msoa-boundaries"],
    )
    homes = (
        Homes(
            of_cell=[table["homes"][row[c]] for c in cells],
            minimum=manifest["homes"]["minimum"],
            datasets=["epc-domestic"],
        )
        if "homes" in manifest
        else None
    )
    # With no value around Soho, so that the tests have hex cells a hard limit cannot check.
    around_soho = set(h3.grid_disk(SOHO, 1))
    fabricated = {
        # A pattern that varies from cell to cell.
        "nearest-green-space": [4 + (i * 7) % 12 for i in range(len(cells))],
        "gp-walk": [None if c in around_soho else 5 + (i * 5) % 9 for i, c in enumerate(cells)],
        "primary-schools": [float(WALKS[0])] * len(cells),
        "primary-school-results": [float(60 + (i * 3) % 20) for i in range(len(cells))],
    }
    travel = _travel(published / version, manifest, table["cell"], cells)
    shutil.rmtree(OUT, ignore_errors=True)
    bundle = write_bundle(
        load_catalogue(),
        region_id="london",
        cells=cells,
        columns={**real, **fabricated},
        choices=choices,
        neighbourhoods=neighbourhoods,
        homes=homes,
        travel=travel,
        listings=[_planned(), _schools(len(cells))],
        out_dir=OUT,
    )
    print(f"{len(cells)} cells in {bundle}")


# The minutes on foot to each of the invented schools, the same from every cell.
WALKS = (4, 7, 9, 12, 15)


def _schools(cell_count: int) -> Schools:
    """Five invented primary schools: one with three years of results, one whose pupils leave before
    the tests, one with a single year, one too new to have any, and one that is proposed to close,
    lacks a year and is off the streets, so that the reasons cut the list short."""

    def school(n: int, name: str, **what) -> School:
        fields = {
            "low_age": 3,
            "high_age": 11,
            "sex": None,
            "faith": None,
            "selective": False,
            "result": None,
            "years": ("2023/24", "2024/25", "2025/26"),
            "latest": None,
            "since": None,
            "closes": None,
            "walk_estimated": False,
        }
        return School(urn=n, phase="primary", name=name, **{**fields, **what})

    return Schools(
        schools=[
            school(1, "Example Primary School", result=71.4, latest=78.0),
            school(2, "Example Infant School", high_age=7),
            school(
                3,
                "Example Church School",
                faith="Church of England",
                result=64.0,
                years=("2025/26",),
            ),
            school(4, "Example New School", since="2024-09"),
            school(
                5,
                "Example Park School",
                result=55.0,
                years=("2023/24", "2025/26"),
                latest=50.0,
                closes="2026-12-31",
                walk_estimated=True,
            ),
        ],
        nearest=[(c, s, float(m)) for c in range(cell_count) for s, m in enumerate(WALKS)],
        factors={"primary": "primary-education"},
        datasets=("dfe-gias", "dfe-ks2-performance"),
    )


def _planned() -> PlannedSites:
    """Eight invented sites around Soho: one of each stage, one without homes, one with rooms, one
    whose homes nobody counted, and enough of them near the middle that a hex cell's reasons cut the
    list short. The records of one invented council are old, the City of London's."""

    def site(n: int, name: str, stage: str, lat: float, lng: float, **what) -> PlannedSite:
        fields = {
            "homes": 0,
            "left": what.get("homes", 0),
            "rooms": 0,
            "rooms_left": what.get("rooms", 0),
            "counted": float(what.get("left", what.get("homes", 0)) or 0),
            "floorspace": None,
            "storeys": None,
            "since": "2024-06",
        }
        return PlannedSite(
            name, "Example", f"EX/{n:02}/TEST", stage, lat, lng, **{**fields, **what}
        )

    return PlannedSites(
        sites=[
            site(
                1,
                "Example Yard",
                "building",
                51.5136,
                -0.1337,
                homes=900,
                left=340,
                storeys=12,
            ),
            site(2, "Example Wharf", "permission", 51.5150, -0.1337, homes=120, storeys=8),
            site(
                3,
                "Example Mews",
                "waiting",
                51.5136,
                -0.1310,
                homes=45,
                since="2026-03",
            ),
            site(4, "Example Offices", "permission", 51.5120, -0.1337, floorspace=12500.0),
            site(5, "Example Arcade", "waiting", 51.5136, -0.1385, homes=18, storeys=5),
            site(6, "Example Dock", "building", 51.5250, -0.1337, homes=2400, left=2400),
            site(
                7,
                "Example Hall",
                "permission",
                51.5165,
                -0.1337,
                homes=20,
                rooms=250,
                counted=120.0,
            ),
            site(
                8,
                "Example Works",
                "lapsed",
                51.5136,
                -0.1375,
                homes=None,
                since="2026-09",
            ),
        ],
        dataset="gla-planning-schemes",
        also_from=(),
        radius=500.0,
        as_of="2026-12-23",
        old_records={"City of London": "2025-07"},
    )


def _travel(folder, manifest, all_cells, cells) -> Travel | None:
    """The real bundle's travel files cut to the fixture's cells: the stations their cells walk
    to, the matrix between those stations, and the postcodes within the cells' box."""
    t = manifest.get("travel")
    if t is None:
        return None
    stations = pq.read_table(folder / t["stations"]).to_pydict()
    links = pq.read_table(folder / t["cell_stations"]).to_pydict()
    n = t["station_count"]
    matrix = pq.read_table(folder / t["matrix"]).column("minutes").to_numpy().reshape(n, n)
    position = {c: i for i, c in enumerate(cells)}
    kept = [
        (position[all_cells[c]], s, m)
        for c, s, m in zip(links["cell"], links["station"], links["minutes"], strict=True)
        if all_cells[c] in position
    ]
    used = sorted({s for _, s, _ in kept})
    renumbered = {s: i for i, s in enumerate(used)}
    centres = np.array([h3.cell_to_latlng(c) for c in cells])
    (south, west), (north, east) = centres.min(axis=0), centres.max(axis=0)
    codes = pq.read_table(folder / t["postcodes"]).to_pydict() if t.get("postcodes") else {}
    postcodes = [
        (p, float(lat), float(lng))
        for p, lat, lng in zip(
            codes.get("postcode", []),
            codes.get("lat", []),
            codes.get("lng", []),
            strict=True,
        )
        if south <= lat <= north and west <= lng <= east
    ]
    return Travel(
        stations=[(stations["stop"][s], stations["lat"][s], stations["lng"][s]) for s in used],
        cell_stations=[(c, renumbered[s], m) for c, s, m in kept],
        matrix=matrix[np.ix_(used, used)],
        indicator=t["indicator"],
        reach_minutes=t["reach_minutes"],
        postcodes=postcodes,
        station_names=[stations["name"][s] for s in used] if "name" in stations else [],
    )


if __name__ == "__main__":
    main()
