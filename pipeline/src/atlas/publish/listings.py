"""The listings of a data bundle: named things near the hex cells, such as the sites where something
is going to be built or the schools nearest to a home, for the map and the reasons.

A number of a cell says how much; a listing says which. Each listing knows its field in the
manifest, the datasets it is from, and its tables, which `write_bundle` writes beside
`cells.parquet`. A family gives one (`atlas.families.Family.listing`), and `atlas build` keeps it
only where the catalogue lets the build hold every one of its datasets.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import ClassVar, Protocol

import pyarrow as pa
from pydantic import BaseModel

from atlas.publish.manifest import ManifestPlannedSites, ManifestSchools

PLANNED_SITES_FILE = "planned-sites.parquet"
SCHOOLS_FILE = "schools.parquet"
CELL_SCHOOLS_FILE = "cell-schools.parquet"


class Listing(Protocol):
    key: ClassVar[str]  # its field in the manifest

    @property
    def datasets(self) -> Sequence[str]:
        """The datasets to credit."""
        ...

    def entry(self) -> BaseModel:
        """What the manifest says of it."""
        ...

    def tables(self, cell_count: int) -> dict[str, pa.Table]:
        """Its files, by name, after checking that they fit together and the cells."""
        ...


def _table(rows: Sequence[object], kinds: Mapping[str, pa.DataType]) -> pa.Table:
    """A table with a column for each of `kinds`, from the attribute of that name."""
    return pa.table({k: pa.array([getattr(r, k) for r in rows], t) for k, t in kinds.items()})


@dataclass(frozen=True)
class PlannedSite:
    """A site where something is going to be built (see `ManifestPlannedSites` for the fields)."""

    name: str
    borough: str
    ref: str
    stage: str
    lat: float
    lng: float
    homes: int | None
    left: int | None
    rooms: int
    rooms_left: int
    counted: float
    floorspace: float | None
    storeys: int | None
    since: str | None


@dataclass(frozen=True)
class PlannedSites:
    """The planned sites of a region, the dataset they are from and the others to credit, how near
    a site is to a cell, and the day the records were taken."""

    key: ClassVar[str] = "planned_sites"

    sites: Sequence[PlannedSite]
    dataset: str
    also_from: Sequence[str]
    radius: float
    as_of: str
    old_records: Mapping[str, str] = field(default_factory=dict)  # local authority to "2025-07"

    @property
    def datasets(self) -> Sequence[str]:
        return (self.dataset, *self.also_from)

    def entry(self) -> ManifestPlannedSites:
        return ManifestPlannedSites(
            file=PLANNED_SITES_FILE,
            dataset=self.dataset,
            radius=self.radius,
            as_of=self.as_of,
            old_records=dict(self.old_records),
        )

    def tables(self, cell_count: int) -> dict[str, pa.Table]:
        kinds = {
            "name": pa.string(),
            "borough": pa.string(),
            "ref": pa.string(),
            "stage": pa.string(),
            "lat": pa.float64(),
            "lng": pa.float64(),
            "homes": pa.int32(),
            "left": pa.int32(),
            "rooms": pa.int32(),
            "rooms_left": pa.int32(),
            "counted": pa.float64(),
            "floorspace": pa.float64(),
            "storeys": pa.int32(),
            "since": pa.string(),
        }
        return {PLANNED_SITES_FILE: _table(self.sites, kinds)}


@dataclass(frozen=True)
class School:
    """A school in one phase of schooling (see `ManifestSchools` for the fields). An all-through
    school is two of them, since it has a result in each phase."""

    urn: int
    phase: str
    name: str
    low_age: int | None
    high_age: int | None
    sex: str | None
    faith: str | None
    selective: bool
    result: float | None
    years: tuple[str, ...]
    latest: float | None
    since: str | None
    closes: str | None
    walk_estimated: bool


@dataclass(frozen=True)
class Schools:
    """The schools nearest to each cell: the schools, and for each cell its nearest of each phase
    (cell position, school position, minutes on foot), in the order of the cells and then of the
    walk. `factors` names, for each phase, the factor that its results count in."""

    key: ClassVar[str] = "schools"

    schools: Sequence[School]
    nearest: Sequence[tuple[int, int, float]]
    factors: Mapping[str, str]
    datasets: Sequence[str]

    def entry(self) -> ManifestSchools:
        return ManifestSchools(
            file=SCHOOLS_FILE, nearest=CELL_SCHOOLS_FILE, factors=dict(self.factors)
        )

    def tables(self, cell_count: int) -> dict[str, pa.Table]:
        unknown = {s.phase for s in self.schools} - set(self.factors)
        if unknown:
            raise ValueError(f"no factor is named for the phase {', '.join(sorted(unknown))}")
        before: tuple[int, dict[str, float]] = (-1, {})
        for cell, school, minutes in self.nearest:
            if not 0 <= cell < cell_count:
                raise ValueError(f"cell {cell} is not one of the {cell_count} cells")
            if not 0 <= school < len(self.schools):
                raise ValueError(f"school {school} is not one of the {len(self.schools)} schools")
            # The web app reads each cell's schools as one run, the nearest of a phase first.
            if cell < before[0]:
                raise ValueError(f"cell {cell} is after {before[0]}: keep the order of the cells")
            if cell > before[0]:
                before = (cell, {})
            phase = self.schools[school].phase
            if minutes < before[1].get(phase, 0.0):
                raise ValueError(f"the {phase} schools of cell {cell} are not nearest first")
            before[1][phase] = minutes
        kinds = {
            "urn": pa.int32(),
            "phase": pa.string(),
            "name": pa.string(),
            "low_age": pa.int8(),
            "high_age": pa.int8(),
            "sex": pa.string(),
            "faith": pa.string(),
            "selective": pa.bool_(),
            "result": pa.float64(),
            "years": pa.list_(pa.string()),
            "latest": pa.float64(),
            "since": pa.string(),
            "closes": pa.string(),
            "walk_estimated": pa.bool_(),
        }
        links = pa.table(
            {
                "cell": pa.array([c for c, _, _ in self.nearest], pa.int32()),
                "school": pa.array([s for _, s, _ in self.nearest], pa.int32()),
                # Whole minutes: the walk is from the cell's centre, not from a door.
                "minutes": pa.array([round(m) for _, _, m in self.nearest], pa.uint8()),
            }
        )
        return {SCHOOLS_FILE: _table(self.schools, kinds), CELL_SCHOOLS_FILE: links}
