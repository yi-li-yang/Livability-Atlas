"""The manifest of a data bundle: what the web app needs to read and explain `cells.parquet`.

It is the contract between the pipeline and the web app. `atlas schemas` exports it to JSON
Schema, and the web app generates its types from that. It holds no date: a bundle is named by
a hash of its content, so building twice from the same data gives the same bytes.
"""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from atlas.catalogue.models import EvidenceType, Grid, IdealRange, Lookup, PreferenceType, Ramp


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ManifestRamp(Ramp):
    """A ramp as the bundle holds it. `from_region` marks one whose ends the build took from the
    region's own values (a region ramp in the catalogue, D25)."""

    from_region: bool | None = None


# The curves of a bundle: the catalogue's, with each region ramp worked out into a plain ramp.
ManifestCurve = Annotated[ManifestRamp | IdealRange | Lookup, Field(discriminator="shape")]


class ManifestRegion(_Model):
    id: str
    name: str


class ManifestDataset(_Model):
    id: str
    name: str
    publisher: str
    url: str
    licence: str
    attribution: str
    date: str


class ManifestOption(_Model):
    """One of the options a user can pick on a choice indicator, such as a faith."""

    id: str
    name: str
    group: str | None = None  # the title of the picker's section
    column: str  # the column of cells.parquet that holds this option's raw value
    # The option's own curve, where the indicator's is a region ramp: its ends come from this
    # option's values. Without it, the option is scored by the indicator's curve.
    curve: ManifestCurve | None = None


class ManifestKnownPlace(_Model):
    """A place most people have heard of, such as Brixton, and the hex cell it is in, for the app's
    "Places you may know" (catalogue/regions/<region>.yaml, `known_places`)."""

    name: str
    cell: str  # an H3 cell id, one of the bundle's cells


class ManifestNeighbourhood(_Model):
    """A named area that hex cells belong to, such as an MSOA: "Soho", in Westminster."""

    name: str
    area: str  # the local authority it is in


class ManifestIndicator(_Model):
    id: str
    name: str
    # The column of cells.parquet that holds its raw value. A choice indicator has `options`, each
    # with a column of its own, and this is the prefix of their names.
    column: str
    unit: str
    evidence_type: EvidenceType
    preference_type: PreferenceType
    # None where the indicator has no curve, or where each option of a choice has its own.
    curve: ManifestCurve | None = None
    datasets: list[str]
    options: list[ManifestOption] | None = None


class ManifestFactor(_Model):
    """A node of the factor tree, down to the measured indicators that the bundle holds."""

    id: str
    name: str
    # The weight it takes when the user counts it (D14).
    default_weight: int = Field(ge=0, le=5)
    # One of the few essentials that count when a user starts, with everything inside it.
    starts_counted: bool | None = None
    # Its weight when the user has not set one, where that is not `default_weight`: 0 on the top
    # factor of a branch that holds no essential, so that it starts at "Not counted", or the
    # catalogue's `start_weight` on one that counts at the start.
    start_weight: int | None = Field(default=None, ge=0, le=5)
    children: list["ManifestFactor"] | None = None
    indicator: str | None = None  # the id of the measured indicator, on a leaf


class ManifestLimit(_Model):
    """A hard limit of a preset, as the web app's profile holds one: one of max, min and in."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    indicator: str
    max: float | None = None
    min: float | None = None
    in_: list[str] | None = Field(default=None, alias="in")

    @model_validator(mode="after")
    def one_bound(self) -> Self:
        if sum(b is not None for b in (self.max, self.min, self.in_)) != 1:
            raise ValueError("a limit needs exactly one of max, min and in")
        return self


class ManifestPreset(_Model):
    """A ready-made preference profile, cut to the factors and indicators of this bundle."""

    id: str
    name: str
    description: str
    weights: dict[str, int] | None = None
    flipped: list[str] | None = None
    limits: list[ManifestLimit] | None = None


class ManifestTravel(_Model):
    """The files and constants of the travel estimate to a user's places (D10), which the web app
    reads only when the user adds a place. Each file is beside `cells.parquet`."""

    # The measured indicator whose values the estimate replaces once a user has places of their own
    indicator: str
    stations: str  # each station's `stop` id, `lat`, `lng` and `name`, in the matrix's order
    cell_stations: str  # `cell` (position in cells.parquet), `station` and walking `minutes`
    matrix: str  # `minutes` from each station to each, row by row (station_count squared)
    station_count: int
    unreachable: int  # the minutes that stand for "no way there"
    reach_minutes: float  # how far a walk to a station may be
    walk_metres_a_minute: float
    street_factor: float  # a street walk over its straight line, for a walk from a user's place
    # The region's postcodes (`postcode` without a space, `lat`, `lng`), sorted, so that the app
    # finds a user's postcode without sending it anywhere.
    postcodes: str | None = None


class ManifestPlannedSites(_Model):
    """The file of the sites where something is going to be built, beside `cells.parquet`, for the
    map and the reasons. Present only where the build may hold it: its dataset has its own marking
    in the catalogue (`public`), since a list of single schemes is a larger step than a total."""

    # `name`, `borough`, `ref` (the council's reference), `stage` ("building", "permission",
    # "waiting" or "lapsed"), `lat`, `lng`, `homes` (permitted or asked for), `left` (still to be
    # built), `rooms` and `rooms_left` (the same for rooms for students or shared living), `counted`
    # (what is left as homes, with several rooms to a home, as a cell's total counts it),
    # `floorspace` (square metres, where there are fewer than 10 homes and rooms), `storeys` and
    # `since` ("2024-06", when it was permitted, received if it is waiting, or ran out); null where
    # the records do not say.
    file: str
    dataset: str  # the id of the dataset it is from, one of `datasets`
    radius: float  # metres in a straight line within which a site is near a cell
    as_of: str  # the day the records were taken, as they say it
    # The local authorities whose records are out of date, each with the month they end ("2025-07").
    # What was permitted there since is missing, so their cells have no total.
    old_records: dict[str, str] = {}


class ManifestSchools(_Model):
    """The files of the state schools nearest to each cell, beside `cells.parquet`, for the reasons:
    the schools behind the walks and the results. The web app reads them only when a user who counts
    schools opens a hex cell."""

    # Each school in one phase: `urn` (its number in the register), `phase`, `name`, `low_age` and
    # `high_age`, `sex` ("girls" or "boys", null where mixed), `faith` (null where none),
    # `selective` (it chooses pupils by ability), `result` (primary: the percentage of pupils who
    # reached the expected standard; secondary: the Attainment 8 score; null where the Department
    # has no final one), `years` (["2023/24", "2025/26"]: those that the result covers, and where it
    # is null, those that were looked at), `latest` (the result of the last of `years` alone, null
    # where the result is of one year), `since` ("2024-09", when a school without a result opened in
    # its present form), `closes` ("2026-12-31", the day it is proposed to close, null where there
    # is no proposal) and `walk_estimated` (the pipeline holds no streets near the school, as for
    # one outside the region, so the end of the walk is a straight line).
    file: str
    # `cell` (position in cells.parquet), `school` (position in `file`) and walking `minutes`: up to
    # six of each phase, nearest first, in the order of the cells.
    nearest: str
    factors: dict[str, str]  # for each phase, the id of the factor that its schools count in


class ManifestHomes(_Model):
    """Where people live (D22). A score describes the homes in a cell, so a cell with fewer than
    `minimum` homes, such as a park, an airport or an industrial estate, has no score."""

    column: str  # the column of cells.parquet with the number of homes in each cell
    minimum: int


class Manifest(_Model):
    # 2 since D25: the percentile curve is gone, a ramp may be on a log scale, and an option of a
    # choice may carry its own curve. An app that reads format 1 cannot read these.
    format_version: Literal[2] = 2
    version: str  # a hash of the bundle's content
    region: ManifestRegion
    grid: Grid
    cell_count: int
    factors: list[ManifestFactor]
    indicators: list[ManifestIndicator]
    datasets: list[ManifestDataset]
    # The neighbourhoods that cells belong to. The `neighbourhood` column of cells.parquet holds,
    # for each cell, the position of its neighbourhood in this list (empty where it has none).
    neighbourhoods: list[ManifestNeighbourhood] | None = None
    # The homes in each cell. Without it, every cell counts as a place where people live.
    homes: ManifestHomes | None = None
    # Places most people have heard of, each in one of the bundle's cells, in the region file's
    # order; the app orders them by the user's scores. Absent where none is in the bundle.
    known_places: list[ManifestKnownPlace] | None = None
    # Ready-made preference profiles to start from (catalogue/presets/), by name.
    presets: list[ManifestPreset] | None = None
    # The station matrix and each cell's stations, for the travel estimate to a user's places.
    travel: ManifestTravel | None = None
    # The sites where something is going to be built, where the build may hold them.
    planned_sites: ManifestPlannedSites | None = None
    # The state schools nearest to each cell, by name.
    schools: ManifestSchools | None = None
