"""The factor catalogue's two files, as Pydantic models.

These models are the one definition of `catalogue/factors.yaml` and
`catalogue/datasets.yaml`: `atlas validate` checks the files against them, and
`atlas schemas` exports them to JSON Schema for the web app. The field
reference is in catalogue/README.md. Rules that span several records, such as
unique ids, live in checks.py.
"""

import datetime
import re
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StringConstraints,
    model_validator,
)

Id = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Url = Annotated[str, StringConstraints(pattern=r"^https?://\S+$")]
Weight = Annotated[int, Field(ge=0, le=5, strict=True)]
Score = Annotated[float, Field(ge=0, le=1)]

Scale = Literal["within-city", "across-cities"]
Status = Literal["idea", "researched", "spiked", "built"]
PreferenceType = Literal["fixed", "user-direction", "user-range", "user-choice"]
EvidenceType = Literal["direct", "estimate", "indirect", "perception", "ranking"]
Tier = Literal["city", "country", "global"]
Credibility = Literal["high", "medium", "low"]

SCALES: tuple[str, ...] = ("within-city", "across-cities")

# Licences that allow redistribution and commercial use, by SPDX id (D07).
# Only datasets under one of them may go into commercial builds. A licence that
# SPDX does not list takes a LicenseRef- id: TfL's open data licence is
# version 2.0 of the Open Government Licence with TfL's amendments.
OPEN_LICENCES: tuple[str, ...] = (
    "OGL-UK-1.0",
    "OGL-UK-2.0",
    "OGL-UK-3.0",
    "CC-BY-3.0",
    "CC-BY-4.0",
    "CC-BY-SA-3.0",
    "CC-BY-SA-4.0",
    "CC0-1.0",
    "ODbL-1.0",
    "CDLA-Permissive-1.0",
    "CDLA-Permissive-2.0",
    "Apache-2.0",
    "LicenseRef-TfL-Open-Data",
    "LicenseRef-OPL-3.0",
    # GEOLYTIX's Open Data License (version 6, September 2021): the Open Government Licence's
    # terms (copy, publish, adapt, use commercially, with attribution) for Retail Points.
    "LicenseRef-GEOLYTIX-Open-Data",
)


class _Strict(BaseModel):
    """Rejects unknown fields, so a misspelt field name does not pass unseen."""

    model_config = ConfigDict(extra="forbid")


# --- Scoring curves (docs/methodology/scoring.md, section 3) ---


class Ramp(_Strict):
    """A rise or a fall between two stated values: 0 at t0 and 1 at t1. With `log`, the score
    follows ln(value + offset) between the two, so each step of the same percentage counts the
    same; an offset of 1 suits a count, where none and one are a step apart."""

    shape: Literal["ramp"]
    t0: float
    t1: float
    log: StrictBool | None = None
    offset: float | None = None

    @model_validator(mode="after")
    def _ends_differ(self) -> Self:
        if self.t0 == self.t1:
            raise ValueError("a ramp needs two different numbers, t0 and t1")
        if self.offset is not None and not self.log:
            raise ValueError("an offset belongs to a log ramp (log: true)")
        offset = self.offset or 0
        if self.log and min(self.t0, self.t1) + offset <= 0:
            raise ValueError("a log ramp needs both ends above 0 once the offset is added")
        return self


class IdealRange(_Strict):
    shape: Literal["ideal-range"]
    l0: float
    l1: float
    u1: float
    u0: float

    @model_validator(mode="after")
    def _in_order(self) -> Self:
        if not (self.l0 < self.l1 <= self.u1 < self.u0):
            raise ValueError("an ideal-range curve needs numbers with l0 < l1 ≤ u1 < u0")
        return self


class Lookup(_Strict):
    shape: Literal["lookup"]
    scores: dict[str | StrictInt, Score] = Field(min_length=1)


class RegionRamp(_Strict):
    """A ramp whose ends come from the region's own values (D25), for an indicator that no
    standard gives thresholds. The build works out the ends and writes a plain ramp into the
    bundle, so the app never sees this shape."""

    shape: Literal["region-ramp"]
    better: Literal["higher", "lower"]
    log: StrictBool | None = None
    offset: float | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _offset_with_log(self) -> Self:
        if self.offset is not None and not self.log:
            raise ValueError("an offset belongs to a log ramp (log: true)")
        return self


Curve = Annotated[Ramp | IdealRange | Lookup | RegionRamp, Field(discriminator="shape")]


# --- factors.yaml ---

# The fields research adds to a measured indicator.
INDICATOR_FIELDS = (
    "unit",
    "preference_type",
    "curve",
    "curve_reason",
    "evidence_type",
    "comparable_across_regions",
    "method",
    "datasets",
)
_RESEARCHED = (
    "unit",
    "preference_type",
    "evidence_type",
    "comparable_across_regions",
    "method",
    "datasets",
    "curve_reason",
)
# The fields each research status requires of a measured indicator, beyond a
# name and a default weight.
REQUIRED_BY_STATUS: dict[str, tuple[str, ...]] = {
    "idea": (),
    "researched": _RESEARCHED,
    "spiked": (*_RESEARCHED, "curve"),
    "built": (*_RESEARCHED, "curve"),
}


class Factor(_Strict):
    id: Id
    name: Text
    description: Text | None = None
    default_weight: Weight
    weight_reason: Text | None = None
    scales: list[Scale] | None = Field(default=None, min_length=1)
    status: Status | None = None
    # One of the few essentials that count when a user starts (D14), with everything inside it.
    # Every other factor starts at "Not counted", one action from counting.
    starts_counted: StrictBool | None = None
    # Its weight at the start, where that is not `default_weight` (D14). Only on a factor that is
    # an essential or holds one, as every other factor starts at 0.
    start_weight: Weight | None = None
    children: list["Factor"] | None = None
    # Measured indicators only.
    unit: Text | None = None
    preference_type: PreferenceType | None = None
    curve: Curve | None = None
    curve_reason: Text | None = None
    evidence_type: EvidenceType | None = None
    comparable_across_regions: StrictBool | None = None
    method: Text | None = None
    datasets: list[Text] | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _fields_fit_the_kind_of_factor(self) -> Self:
        present = [name for name in INDICATOR_FIELDS if getattr(self, name) is not None]
        if self.children is not None:
            if not self.children:
                raise ValueError("children must be a non-empty list")
            if present:
                raise ValueError(
                    "a factor with sub-factors is not a measured indicator, "
                    f"so it cannot have {', '.join(present)}"
                )
            if self.status is not None:
                raise ValueError(
                    "a factor with sub-factors takes its research status from them, "
                    "so it has none of its own"
                )
            return self
        if self.starts_counted and self.preference_type == "user-choice":
            raise ValueError(
                "a choice cannot start counted: it counts once the user picks something (D18)"
            )
        if self.starts_counted and self.default_weight == 0:
            raise ValueError(
                "a factor at weight 0 cannot start counted: it would count for nothing"
            )
        if self.curve is not None:
            if self.curve_reason is None:
                raise ValueError("a curve needs a curve_reason")
            if self.preference_type == "user-range" and self.curve.shape != "ideal-range":
                raise ValueError(
                    "a user-range measured indicator needs an ideal-range curve, "
                    "because its user drags a band"
                )
        status = self.status or "idea"
        missing = [name for name in REQUIRED_BY_STATUS[status] if getattr(self, name) is None]
        if missing:
            raise ValueError(f"at status {status}, it needs {', '.join(missing)}")
        return self


class FactorsFile(_Strict):
    factors: list[Factor] = Field(min_length=1)


# --- datasets.yaml ---


class Dataset(_Strict):
    id: Id
    name: Text
    publisher: Text
    url: Url
    tier: Tier
    area: Text
    resolution: Text
    date: Text | StrictInt
    licence: Text
    licence_checked: datetime.date | None = None
    # For a dataset pinned to one edition, the day its publisher's next edition is due. From then
    # on the refresh and the monthly check of sources say that the pinned files may be behind.
    next_edition: datetime.date | None = None
    commercial_use: StrictBool
    # False where the dataset may not go into the public build (its licence is not confirmed for
    # redistribution): a build that stays on this computer may still use it.
    public: StrictBool = True
    licence_note: Text | None = None
    attribution: Text | None = None
    tells: list[Text] = Field(min_length=1)
    credibility: Credibility | None = None
    credibility_reason: Text | None = None

    @model_validator(mode="after")
    def _commercial_use_follows_d07(self) -> Self:
        if self.commercial_use:
            # A dataset under several licences at once joins their ids with
            # AND, as SPDX expressions do, and each of them must be open.
            closed = [
                part for part in re.split(r"\s+AND\s+", self.licence) if part not in OPEN_LICENCES
            ]
            if closed:
                raise ValueError(
                    f"commercial_use is true, but {' and '.join(closed)} "
                    f"{'is' if len(closed) == 1 else 'are'} not on D07's list of open licences: "
                    f"{', '.join(OPEN_LICENCES)}"
                )
            if self.licence_checked is None:
                raise ValueError(
                    "commercial_use is true, so it needs licence_checked, "
                    "the date its licence was checked at the source"
                )
            if self.attribution is None:
                raise ValueError("commercial_use is true, so it needs an attribution")
        elif self.licence_note is None:
            raise ValueError("commercial_use is false, so it needs a licence_note saying why")
        if self.credibility is not None and self.credibility_reason is None:
            raise ValueError("credibility needs a credibility_reason")
        return self


class DatasetsFile(_Strict):
    datasets: list[Dataset]


# --- regions/<id>.yaml ---


class Place(_Strict):
    name: Text
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class KnownPlace(Place):
    """A place most people have heard of, and the local authority it is in, which the QA report
    checks its point against, so that a slip in a coordinate does not go unseen."""

    area: Text


class Grid(_Strict):
    system: Literal["h3"]
    resolution: int = Field(ge=0, le=15)


class RegionBoundary(_Strict):
    dataset: Id
    name: Text  # the area's name in that dataset


class Region(_Strict):
    """A region the app can show: where it is, how it is gridded, its default places and the
    places most people know."""

    id: Id
    name: Text
    country: Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")]  # ISO 3166-1 alpha-2
    boundary: RegionBoundary
    grid: Grid
    buffer_m: int = Field(ge=0)  # measured indicators are computed this far beyond the boundary
    default_places: list[Place] = []
    # Neighbourhoods most people have heard of, each a point in a residential street near its
    # centre: the app lists their scores, so a newcomer can check the map against places they know.
    known_places: list[KnownPlace] = []

    @model_validator(mode="after")
    def known_places_have_their_own_names(self) -> Self:
        names = [p.name for p in self.known_places]
        repeated = sorted({n for n in names if names.count(n) > 1})
        if repeated:
            raise ValueError(f"two known places share a name: {', '.join(repeated)}")
        return self


# --- presets/<id>.yaml ---


class Limit(_Strict):
    """A hard limit: a cell that fails it is left out of the ranking. It names a measured
    indicator and one bound: a highest value, a lowest value, or the categories that pass."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    indicator: Id
    max: float | None = None
    min: float | None = None
    in_: list[Text] | None = Field(default=None, alias="in", min_length=1)

    @model_validator(mode="after")
    def one_bound(self) -> Self:
        bounds = [b for b in (self.max, self.min, self.in_) if b is not None]
        if len(bounds) != 1:
            raise ValueError("a limit needs exactly one of max, min and in")
        return self


class Preset(_Strict):
    """A ready-made preference profile to start from. Only what it lists differs from the
    defaults: a factor it does not name keeps its start weight, so a preset adds to the few
    essentials that count at the start (D14)."""

    id: Id
    name: Text
    description: Text
    weights: dict[Id, Weight] = {}
    flipped: list[Id] = []  # indicators whose direction the user may choose, set the other way
    limits: list[Limit] = []
