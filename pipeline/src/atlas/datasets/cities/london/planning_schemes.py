"""The larger planning applications of London, from the GLA's Planning London Datahub (dataset
`gla-planning-schemes`): what each proposes, where, how far it has come and which other
applications it names.

It reads the same guest search as `planning_datahub`, which counts finished homes. Here the
applications are those that propose 10 or more homes or gain 1,000 m² or more of floorspace, and
were decided since 2014 or received since 2021. A householder's application is never fetched: it
says little about a street's future, and it names a private home.

The records hold what each borough typed, so `scheme` reads them with care: statuses come in
variants, a few dates are impossible, one place in twelve is missing, and areas are in hectares or
square metres. The records themselves stay in `data/raw/`. Nothing here may be published scheme by
scheme until its licence is confirmed: see the dataset's licence note.
"""

import json
import re
import time
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Literal

import pandas as pd
import requests
from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from atlas.datasets.cities.london.planning_datahub import HEADERS, SCROLL, SEARCH
from atlas.datasets.countries.gb.code_point import normalise

PAGE = 250
PAUSE = 0.5  # seconds between two pages, to be gentle with a public service
MINIMUM_HOMES = 10
MINIMUM_FLOORSPACE = 1000.0  # square metres
DECIDED_SINCE = date(2014, 1, 1)
RECEIVED_SINCE = date(2021, 1, 1)
DETAILS = "application_details."
HOMES = f"{DETAILS}residential_details.total_no_proposed_residential_units"
UNITS = f"{DETAILS}residential_details.residential_units"
# What is kept of each unit. A record lists every unit apart, up to 10,000 of them.
UNIT_FIELDS = (
    "change_type",
    "unit_type",
    "superseded_by_lpa_app_no",
    "actual_commencement_date",
    "actual_completion_date",
)
FLOORSPACE = (
    f"{DETAILS}total_gia_gained",
    f"{DETAILS}non_residential_details.total_gia_gained",
)
FIELDS = [
    "id",
    "lpa_app_no",
    "lpa_name",
    "status",
    "decision",
    "application_type",
    "application_type_full",
    "valid_date",
    "decision_date",
    "lapsed_date",
    "last_updated",
    "actual_commencement_date",
    "actual_completion_date",
    "centroid_easting",
    "centroid_northing",
    "polygon",
    "site_name",
    "site_number",
    "street_name",
    "postcode",
    "description",
    HOMES,
    *(f"{UNITS}.{field}" for field in UNIT_FIELDS),
    *FLOORSPACE,
    f"{DETAILS}building_details",
    f"{DETAILS}superseding_details",
    f"{DETAILS}existing_proposed_floorspace_details",
    f"{DETAILS}site_area",
]

# What an application is: a permission in its own right, the details or a variation of another, or
# a certificate that something already stands.
Kind = Literal["permission", "detail", "variation", "lawful"]
# How far it has come. "gone" is refused, withdrawn or replaced; "lapsed" was not started in time.
State = Literal["waiting", "permitted", "started", "completed", "lapsed", "replaced", "gone"]


@dataclass(frozen=True)
class Scheme:
    id: str
    ref: str  # the council's own reference, to look it up
    borough: str
    kind: Kind
    state: State
    x: float | None  # metres of British National Grid
    y: float | None
    homes: int  # all that it proposes to live in, rooms included
    floorspace: float  # square metres gained
    area: float | None  # the site's, in hectares
    storeys: int | None
    received: date | None
    decided: date | None
    lapses: date | None
    started: date | None
    completed: date | None
    name: str
    postcode: str
    names: frozenset[str]  # the references it names, as `reference_key` writes them
    student_rooms: int = 0  # how many of `homes` are rooms for students
    shared_rooms: int = 0  # how many are rooms in a shared home: co-living, or many tenants
    finished: int = 0  # how many of `homes` the record says are finished, one by one
    unrecorded: bool = False  # it speaks of new homes, and the record holds no number of them
    outline: BaseGeometry | None = None  # the edge of its land, in metres of British National Grid


STATES: dict[str, State] = {
    "completed": "completed",
    "commenced": "started",
    "superseded": "replaced",
    "lapsed": "lapsed",
    "approved": "permitted",
    "allowed": "permitted",
    "not required": "permitted",
    # Tower Hamlets' and others' own codes, each beside a decision that says what it means
    "parg": "permitted",
    "per106": "permitted",
    "grpri": "permitted",
    "application under consideration": "waiting",
    "application received": "waiting",
    "appeal in progress": "waiting",
    "appeal received": "waiting",
    "called in by secretary of state": "waiting",
    "may": "waiting",  # referred to the Mayor
}
# Where the status says nothing, the decision does.
DECISIONS: dict[str, State] = {
    "approved": "permitted",
    "approve": "permitted",
    "allowed": "permitted",
    "not required": "permitted",
    "parg": "permitted",
    "not yet decided": "waiting",
    "referred to mayor": "waiting",
    "called in by secretary of state": "waiting",
}
SILENT = {"", "unknown", "not_mapped"}


def state_of(status: str | None, decision: str | None, decided: date | None) -> State:
    """How far a scheme has come: its status, or its decision where the status says nothing. What
    neither explains is gone, since a map must not show what may never have been allowed."""
    said = (status or "").replace("\xa0", " ").strip().lower()
    ruled = (decision or "").replace("\xa0", " ").strip().lower()
    if said in SILENT:
        if ruled in SILENT and decided is None:
            return "waiting"
        return DECISIONS.get(ruled, "gone")
    state = STATES.get(said, "gone")
    # "Not required" is also what a council writes of an application that its maker withdrew.
    if said == "not required" and ruled == "withdrawn":
        return "gone"
    # Some boroughs record the decision and leave the status behind.
    if state == "waiting" and decided is not None and "appeal" not in said:
        if ruled in ("withdrawn", "refused"):
            return "gone"
        return DECISIONS.get(ruled, state)
    return state


_LAWFUL = re.compile(
    r"certificate of law|lawful development cert|lawfull?ly (implemented|carried out)"
    r"|lawful (material )?commencement|confirm(ation of|s?) (the )?(implementation|commencement)"
)


_OPENING = 160
_VARIES = re.compile(
    r"\b(variations?|vary|varying|removal) (of |to )?(the )?((approved|planning) )?"
    r"(conditions?|drawings|plans|permission)|deed of variation"
)
_DETAILS_OF = re.compile(
    r"approval of (the )?details|(approve )?details of (the )?conditions?\b"
    r"|(submission|approval) of (all |the )?(reserved matters|details)"
    r"|details (submitted|reserved|pursuant)|reserved matters (application|approval)"
)


def kind_of(full_type: str | None, description: str) -> Kind:
    said = (full_type or "").lower()
    start = " ".join(description.lower().split())[:400]
    if "lawful" in said or _LAWFUL.search(start):
        return "lawful"  # a paper about what stands, or needs no permission
    if "reserved matters" in said and "outline" not in said:
        return "detail"
    if any(w in said for w in ("discharge", "details reserved")):
        return "detail"
    if any(w in said for w in ("s73", "variation", "non-material", "deed of")):
        return "variation"
    if re.search(r"reserved matters|details pursuant|details of (the )?reserved", start) and not (
        re.search(r"outline (planning )?(application|permission).{0,60}(all|some) matters", start)
        or "hybrid" in start[:80]
        or "outline" in said
    ):
        return "detail"
    if re.search(r"section 73|s\.?73|section 96a|non[- ]material|minor material", start):
        return "variation"
    # What it asks for comes first; further on, the same words tell the history of a permission.
    if _VARIES.search(start[:_OPENING]):
        return "variation"
    if _DETAILS_OF.search(start[:_OPENING]):
        return "detail"
    return "permission"


def reference_key(reference: str) -> str:
    """A council's reference as its runs of letters and of digits, without the zeros that lead a
    number: how two spellings of one, such as "DC/13/83358" and "DC13/083358", are matched."""
    runs = re.findall(r"[A-Z]+|[0-9]+", reference.upper())
    return ".".join(run.lstrip("0") or "0" for run in runs)


def _digits(text: str) -> int:
    return sum(c.isdigit() for c in text)


# A reference in running text: parts joined by a slash or a hyphen ("22/01014/REM"), a letter and a
# year after a point ("P0761.20"), or six digits, with letters around them or none ("185938VAR").
_USE_CLASSES = re.compile(r"([A-HS][A-G]?\d{1,2}[A-Z]?)+")  # "B1/A1/A2/A3/A4"
_REFERENCE = re.compile(
    r"[A-Za-z0-9]+(?:[/_-][A-Za-z0-9.]+)+|\b[A-Z]{1,2}\d{4}\.\d{2}\b"
    r"|\b[A-Z]?\d{6}(?:[A-Z]{2,6}\d?[A-Z0-9]*)?\b"
)


def _bare(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def references(text: str) -> set[str]:
    """The planning references a text names. Each holds five digits or more, so that a date, a
    use class or "24/7" is not taken for one."""
    found = set()
    for match in _REFERENCE.findall(text):
        a_day = re.fullmatch(r"\d{1,4}([/_-])\d{1,2}\1\d{1,4}", match)
        if _digits(match) >= 5 and not a_day and not _USE_CLASSES.fullmatch(_bare(match)):
            found.add(reference_key(match))
    return found


def _named(field: str) -> set[str]:
    """The references in the field for them, where a plain number is a reference too."""
    parts = re.split(r"[;,&\s]+|\band\b", field)
    return {reference_key(p) for p in parts if _digits(p) >= 5}


def day(text: str | None, latest: date | None = None) -> date | None:
    """A date as the Datahub writes it, or None where it is missing or cannot be true: before 1990,
    or after `latest`."""
    try:
        found = datetime.strptime((text or "").strip(), "%d/%m/%Y").date()
    except ValueError:
        return None
    if found.year < 1990 or (latest is not None and found > latest):
        return None
    return found


def _number(value: Any) -> float:
    try:
        return max(float(value), 0.0)
    except (TypeError, ValueError):
        return 0.0


SQUARE_METRES_FROM = 200.0  # no single site is this many hectares, so the area is in square metres


def hectares(value: Any) -> float | None:
    """A site's area in hectares. Some records hold square metres."""
    area = _number(value)
    if area > SQUARE_METRES_FROM:
        area /= 10_000
    return area if 0 < area <= SQUARE_METRES_FROM else None


TALLEST = 75  # storeys: no building in London has more
_WORDS = [
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
    "twenty",
]
_NUMBER = r"(?:\d{1,3}|" + "|".join(_WORDS) + r")"
_STOREYS = re.compile(
    rf"\b{_NUMBER}(?:\s*(?:-|/|to|and|or|,)\s*{_NUMBER})*[\s-]*(?:storey|story|stories)", re.I
)


def storeys(recorded: Iterable[Any], description: str) -> int | None:
    """The storeys of a scheme's tallest building, or None where the record cannot be believed:
    out of range, or well under what the scheme's own description says. A description that says
    less is no contradiction, since it may speak of an extension."""
    most = max((_number(n) for n in recorded), default=0.0)
    if not 1 <= most <= TALLEST or most != int(most):
        return None
    said = [
        int(n) if n.isdigit() else _WORDS.index(n.lower()) + 1
        for phrase in _STOREYS.findall(description)
        for n in re.findall(_NUMBER, phrase, re.I)
    ]
    if said and max(said) <= TALLEST and max(said) > 1.5 * most:
        return None
    return int(most)


_EMPTY_NAME = re.compile(
    r"street record|(former )?development (site )?(at|of)?|land (at|of)?|site (at|of)?|\W*|n/?a",
    re.I,
)
_LONGEST_NAME = 60
_POSTCODE = re.compile(r"\b[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}\b", re.I)


def _tidy(text: str) -> str:
    """One line, without the postcode or the city, in capitals only where they mean something."""
    parts = []
    for part in re.split(r"[\r\n,]+", _POSTCODE.sub("", text)):
        part = " ".join(part.split()).strip(" .-")
        if part and part.lower() not in ("london", "greater london") and part not in parts:
            parts.append(part)
    line = ""
    for part in parts:
        if line and len(line) + len(part) + 2 > _LONGEST_NAME:
            break
        line = f"{line}, {part}" if line else part
    line = re.sub(r"^(former )?development (site )?(at|of) ", "", line, flags=re.I)
    if len(line) > 4 and line.upper() == line:
        line = re.sub(r"[A-Z]+('[A-Z]+)?", lambda m: m[0].capitalize(), line)
        line = re.sub(r"(?<=\s)(And|Of|The|At|To|On|In|By)\b", lambda m: m[0].lower(), line)
    if len(line) > _LONGEST_NAME:
        line = line[:_LONGEST_NAME].rsplit(" ", 1)[0].rstrip(" ,-(") + "…"
    return line


def place_name(site: str | None, number: str | int | None, street: str | None) -> str:
    """What to call a site: the name on the application, or its number and street where the name is
    empty, a placeholder such as "Street Record", or a bare number. Empty where there is neither."""
    name = _tidy(site or "")
    road = _tidy(street or "")
    if _EMPTY_NAME.fullmatch(road):
        road = ""
    if not _EMPTY_NAME.fullmatch(name) and re.search(r"[A-Za-z]{2}", name):
        # "Land adjacent 132" needs its street to mean anything.
        named = road.lower() in name.lower() or len(name) + len(road) > _LONGEST_NAME
        return name if named else f"{name}, {road}"
    if not road:
        return ""
    house = _tidy(str(number or "")) or (name if re.search(r"\d", name) else "")
    return f"{house} {road}".strip()


_BUILDING = re.compile(
    r"demoli|erect|redevelop|construct|extension|new build|replacement building|storey"
    r"|mixed[- ]use development|development of|reserved matters",
    re.I,
)
_TEMPORARY = re.compile(
    r"\btemporary (?!works)[^.;]{0,40}\b(building|structure|use|permission|application|period)",
    re.I,
)
_AFTERWARDS = re.compile(r"^\W*retrospective|\(retrospective", re.I)


def _floorspace(details: dict[str, Any], description: str) -> float:
    """The floorspace a scheme gains, in square metres: 0 where nothing is built that stays. A
    record of new cladding, a new use or new plant on a roof often holds the whole building's
    floorspace as gained, so the description has to speak of building."""
    if _TEMPORARY.search(description[:160]) or not _BUILDING.search(description):
        return 0.0
    other = details.get("non_residential_details") or {}
    return max(_number(details.get("total_gia_gained")), _number(other.get("total_gia_gained")))


def _postcode(record: dict[str, Any]) -> str:
    """The postcode of a record: its own, or the first one that its address or its description
    holds, since many records without a point keep it only there."""
    for field in ("postcode", "site_name", "street_name", "description"):
        if (found := _POSTCODE.search(str(record.get(field) or ""))) is not None:
            return normalise(found[0])
    return ""


# What a unit's type says it is. A communal space is a kitchen, a lounge or a corridor: nobody lives
# in it, though the Datahub's own total counts it. A student's room and a room in shared living are
# places to live, but not homes of their own. Every other type is a home with its own front door.
Part = Literal["home", "student", "shared", "communal"]
PARTS: dict[str, Part] = {
    "communal space": "communal",
    "student accommodation": "student",
    "cluster flat": "student",
    "co living unit": "shared",
    "hmo": "shared",
}
# Of these only the description can say what they are: units of another type, and of no type.
OTHER, UNTYPED = "other", ""
_STUDENTS = re.compile(r"student|\bpbsa\b", re.I)
_SHARED = re.compile(r"co-?\s?living|shared[- ]living|\bhmo\b|multiple occupation", re.I)
# Serviced and short-stay flats are a hotel.
_HOME_WORDS = (
    r"\b(?:dwelling(?:house)?s?"
    r"|(?<!serviced )(?<!short[- ]stay )(?:flat|apartment)s?(?![- ](?:roof|hotel))"
    r"|maisonettes?|(?<!public )houses|homes|c3"
    r"|residential (?:units?|accommodation|development|floorspace|uses|buildings|blocks))\b"
)
_HOMES = re.compile(_HOME_WORDS, re.I)
# Homes that are there already: "demolition of two dwellings", "change of use from flats".
_OLD_HOMES = re.compile(
    r"\b(?:existing (?:\w+ ){1,4}\(comprising|demoli\w*|existing|retain\w*|removal of"
    r"|change of use (?:of|from)|conversion of|adjoining)\b"
    r"(?:(?!\band\b|\bto\b|erect|construct|redevelop|provi|compris)[^.;]){0,60}?"
    rf"{_HOME_WORDS}(?:\s*\((?:use )?class(?:es)? c\d[^)]*\))?",
    re.I,
)


def parts_of(units: Iterable[dict[str, Any]], description: str) -> Counter[Part]:
    """How many homes, rooms and communal spaces a scheme adds. A unit without a type is a home,
    unless the description speaks of rooms and of no home. One of another type than the homes beside
    it is the room that the description speaks of."""
    found: Counter[Part] = Counter()
    unsaid: Counter[str] = Counter()
    for unit in units:
        if (unit.get("change_type") or "").strip().lower() != "gain":
            continue
        said = (unit.get("unit_type") or "").strip().lower()
        if said in (OTHER, UNTYPED):
            unsaid[said] += unit["units"]
        else:
            found[PARTS.get(said, "home")] += unit["units"]
    room: Part = (
        "student"
        if _STUDENTS.search(description)
        else "shared"
        if _SHARED.search(description)
        else "home"
    )
    only_rooms, typed = not _HOMES.search(description), found["home"] > 0
    for said, n in unsaid.items():
        found[room if only_rooms or (said == OTHER and typed) else "home"] += n
    if found.total() == found["communal"]:
        # Nobody builds a communal space alone, so here the type is wrong and not the number.
        found = Counter({"home": found["communal"]})
    return found


_SAID_HOMES = re.compile(
    r"(?<![\d.,/])(\d{1,2},\d{3}|\d{1,5})\s*(?:\(?[a-z0-9.\-]+\)?\s+){0,4}?"
    r"(?:homes|dwellings|dwellinghouses|units|flats|apartments|houses)\b",
    re.I,
)
TWICE_FROM = 50  # homes: "two blocks of 12 flats" is 24, so a small number proves nothing


def listed_twice(homes: int, description: str) -> bool:
    """Whether a record lists each home twice, as about one in 200 does: it holds exactly twice the
    one number of homes that its description gives."""
    said = {int(n.replace(",", "")) for n in _SAID_HOMES.findall(description)}
    return len(said) == 1 and homes == 2 * min(said) and min(said) >= TWICE_FROM


_STATED = re.compile(
    r"(?<![\d.,/])(\d{1,2},\d{3}|\d{2,5})(?:\s*(?:no\.?|x))?\s+"
    r"(?:(?!\(?(?:commercial|industrial|retail|office|employment|light|sq|m2|storey"
    r"|serviced|short[- ]stay|hotel|public|street|road|lane|avenue|\d))"
    r"\(?[a-z0-9.,()/\-]+\)?\s+){0,4}?"
    r"(?:homes|dwellings|dwellinghouses|residential units|flats|apartments|houses|bed ?spaces"
    r"|(?:student|co-living|hmo) (?:rooms|beds|units))\b",
    re.I,
)


def _numbers(description: str) -> dict[Part, set[int]]:
    """Every number of new homes, and of rooms, that a description gives."""
    found: dict[Part, set[int]] = {}
    for m in _STATED.finditer(_OLD_HOMES.sub(" ", description)):
        students = _STUDENTS.search(m[0]) or re.search(r"bed ?spaces", m[0], re.I)
        part: Part = "student" if students else "shared" if _SHARED.search(m[0]) else "home"
        found.setdefault(part, set()).add(int(m[1].replace(",", "")))
    return found


def stated(description: str) -> Counter[Part] | None:
    """The new homes and rooms that a description counts, where it gives one number of each: 91 of
    100 records that hold a number of their own hold that one, give or take 5%."""
    found = _numbers(description)
    if not found or any(len(numbers) > 1 for numbers in found.values()):
        return None
    return Counter({part: min(numbers) for part, numbers in found.items()})


# Works to homes that stand: "replacement of windows to a block of 44 flats".
_REPAIRS = re.compile(
    r"^\W*(?:the )?(?:proposed )?(?:replace|install|refurbish|retrofit|fabric|remov|clean|repair)",
    re.I,
)


def says_it_is_large(record: dict[str, Any]) -> bool:
    """Whether a record's description alone tells of a larger scheme: a permission to build 10 or
    more homes, whose record may hold neither their number nor any floorspace."""
    text = record.get("description") or ""
    return (
        kind_of(record.get("application_type_full"), text) == "permission"
        and not _REPAIRS.search(text)
        and bool(_BUILDING.search(text) or re.search(r"change of use|conversion", text, re.I))
        and any(max(numbers) >= MINIMUM_HOMES for numbers in _numbers(text).values())
    )


# Square metres: more than one new home gains. A record of a whole estate often says "1".
ONE_HOME = 4000.0
_OTHER_USES = re.compile(
    r"office|commercial|retail|shop|hotel|worship|church|school|college|nursery|hospital|clinic"
    r"|medical|industr|warehouse|workspace|restaurant|cafe|public house|leisure|community"
    r"|mixed[- ]use|\bclass(?:es)? (?!c3\b)[a-z]",
    re.I,
)


def _finished(units: Iterable[dict[str, Any]], latest: date) -> tuple[int, date | None]:
    """How many homes and rooms the record says are finished, and when the last of them was."""
    done = [
        (unit["units"], finished)
        for unit in units
        if (unit.get("change_type") or "").strip().lower() == "gain"
        and PARTS.get((unit.get("unit_type") or "").strip().lower()) != "communal"
        and (finished := day(unit.get("actual_completion_date"), latest)) is not None
    ]
    return sum(n for n, _ in done), max((when for _, when in done), default=None)


def speaks_of_homes(description: str) -> bool:
    """Whether a scheme is said to add places to live, of a number or of none."""
    new = _OLD_HOMES.sub(" ", description)
    return any(words.search(new) for words in (_HOMES, _STUDENTS, _SHARED))


def outline_of(polygon: Any) -> BaseGeometry | None:
    """The land a record draws, in metres of British National Grid, or None where it draws none in
    London. Records hold it as a polygon or as a collection of them."""
    if not isinstance(polygon, dict):
        return None
    rings = [
        shape.get("coordinates") or []
        for shape in polygon.get("geometries") or [polygon]
        if isinstance(shape, dict)
    ]
    drawn = [Polygon(r[0], r[1:]).buffer(0) for r in rings if r and len(r[0]) >= 4]
    land = unary_union(drawn)
    if land.is_empty or land.area < 1:
        return None
    return land if _in_london(land.centroid.x, land.centroid.y) else None


def _in_london(x: float, y: float) -> bool:
    return BOX[0] < x < BOX[2] and BOX[1] < y < BOX[3]


BOX = (500_000.0, 155_000.0, 565_000.0, 202_000.0)  # London, in metres of British National Grid


def scheme(record: dict[str, Any], places: pd.DataFrame, latest: date) -> Scheme | None:
    """A record of the Datahub as a scheme, or None where it is not one: a householder's, or too
    small. `places` is Code-Point Open's `Easting` and `Northing` by postcode, for a record without
    a point of its own, and `latest` the newest day a date can be."""
    if "householder" in (record.get("application_type_full") or "").lower():
        return None
    details = record.get("application_details") or {}
    text = record.get("description") or ""
    residential = details.get("residential_details") or {}
    units = residential.get("residential_units") or []
    parts = parts_of(units, text)
    homes = parts["home"] + parts["student"] + parts["shared"]
    finished, last = _finished(units, latest)
    if listed_twice(homes, text):
        parts = Counter({part: n // 2 for part, n in parts.items()})
        homes, finished = homes // 2, finished // 2
    space = _floorspace(details, text)
    of_homes = speaks_of_homes(text) or _HOMES.search(text)
    small = 1 <= homes <= 2 or (homes == 0 and space < ONE_HOME and of_homes)
    if small and not _OTHER_USES.search(text) and not _numbers(text):
        return None  # a large private house, which is nobody else's business
    kind = kind_of(record.get("application_type_full"), text)
    unrecorded = speaks_of_homes(text) and (homes == 0 or (homes == 1 and space >= ONE_HOME))
    if unrecorded:
        told = space >= MINIMUM_FLOORSPACE or says_it_is_large(record)
        said = stated(text) if kind == "permission" and told else None
        parts = said or Counter()
        homes, finished, unrecorded = parts.total(), 0, said is None
    large = homes >= MINIMUM_HOMES or space >= MINIMUM_FLOORSPACE
    if not large and not (unrecorded and says_it_is_large(record)):
        return None
    postcode = _postcode(record)
    land = outline_of(record.get("polygon"))
    x, y = _number(record.get("centroid_easting")), _number(record.get("centroid_northing"))
    if not _in_london(x, y) and land is not None:
        x, y = land.centroid.x, land.centroid.y
    if not _in_london(x, y):
        known = postcode in places.index
        x = float(places.at[postcode, "Easting"]) if known else None  # type: ignore[arg-type]
        y = float(places.at[postcode, "Northing"]) if known else None  # type: ignore[arg-type]
    area = hectares(details.get("site_area"))
    if land is not None and area is not None and not 0.5 <= land.area / 10_000 / area <= 2:
        land = None  # the edge of something else, such as one plot of the estate
    decided = day(record.get("decision_date"), latest)
    ref = (record.get("lpa_app_no") or "").strip()
    earlier = [s for s in details.get("superseding_details") or [] if isinstance(s, dict)]
    names = references(text).union(*(_named(s.get("lpa_app_no") or "") for s in earlier))
    names |= {
        reference_key(by)
        for u in units
        if _digits(by := u.get("superseded_by_lpa_app_no") or "") >= 5
    }
    buildings = [b for b in details.get("building_details") or [] if isinstance(b, dict)]
    completed = day(record.get("actual_completion_date"), latest)
    state = state_of(record.get("status"), record.get("decision"), decided)
    if homes and finished >= homes:
        completed = completed or last  # each home is finished, whatever the scheme's status says
    if completed is not None and state in ("permitted", "started"):
        state = "completed"
    if state in ("waiting", "permitted", "started") and _AFTERWARDS.search(text):
        state, completed = "completed", completed or decided  # it asks for what stands already
    return Scheme(
        id=str(record.get("id")),
        ref=ref,
        borough=(record.get("lpa_name") or "").strip(),
        kind=kind,
        state=state,
        x=x,
        y=y,
        homes=homes,
        floorspace=space,
        area=area or (land.area / 10_000 if land else None),
        storeys=storeys((b.get("no_storeys") for b in buildings), text),
        received=day(record.get("valid_date"), latest),
        decided=decided,
        lapses=day(record.get("lapsed_date")),
        started=day(record.get("actual_commencement_date"), latest),
        completed=completed,
        name=place_name(
            record.get("site_name"), record.get("site_number"), record.get("street_name")
        ),
        postcode=postcode,
        names=frozenset(names - {reference_key(ref)}),
        student_rooms=parts["student"],
        shared_rooms=parts["shared"],
        finished=min(finished, homes),
        unrecorded=unrecorded,
        outline=land,
    )


def queries() -> list[dict[str, Any]]:
    """What the Datahub is asked for: the applications whose record holds 10 homes or 1,000 m², and
    the full and outline applications that hold neither and speak of homes. Of the second kind only
    those that `says_it_is_large` are kept. Edgware's town centre, 3,365 homes, was one."""

    def since(field: str, first: date) -> dict[str, Any]:
        return {"range": {field: {"gte": f"{first:%d/%m/%Y}", "format": "dd/MM/yyyy"}}}

    def either(*options: dict[str, Any]) -> dict[str, Any]:
        return {"bool": {"should": list(options), "minimum_should_match": 1}}

    def ask(asked: list[dict[str, Any]], left_out: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "size": PAGE,
            "_source": FIELDS,
            "sort": ["_doc"],
            "query": {
                "bool": {
                    "filter": [
                        *asked,
                        either(
                            since("decision_date", DECIDED_SINCE),
                            since("valid_date", RECEIVED_SINCE),
                        ),
                    ],
                    "must_not": [{"term": {"application_type.raw": "Householder"}}, *left_out],
                }
            },
        }

    space = [{"range": {f: {"gte": MINIMUM_FLOORSPACE}}} for f in FLOORSPACE]
    # Half of the records do not say what type they are, but the end of their reference may.
    asks_to_build = either(
        *({"prefix": {"application_type_full.raw": w}} for w in ("Full planning", "Outline")),
        *({"wildcard": {"lpa_app_no": w}} for w in ("*ful*", "*out*")),
    )
    of_homes = either(*({"match_phrase": {"description": w}} for w in HOME_PHRASES))
    return [
        ask([either({"range": {HOMES: {"gte": MINIMUM_HOMES}}}, *space)], []),
        ask([asks_to_build, of_homes], [{"range": {HOMES: {"gte": 1}}}, *space]),
    ]


HOME_PHRASES = (
    "homes",
    "dwellings",
    "dwellinghouses",
    "residential units",
    "flats",
    "apartments",
    "houses",
    "student",
    "co-living",
)


def condensed(record: dict[str, Any]) -> dict[str, Any]:
    """The record with its units counted: each kind of unit once, with how many there are of it."""
    homes = (record.get("application_details") or {}).get("residential_details") or {}
    units = [u for u in homes.get("residential_units") or [] if isinstance(u, dict)]
    if units:
        counted = Counter(tuple(u.get(field) for field in UNIT_FIELDS) for u in units)
        homes["residential_units"] = [
            {**{f: v for f, v in zip(UNIT_FIELDS, kind, strict=True) if v}, "units": n}
            for kind, n in sorted(counted.items(), key=lambda pair: str(pair[0]))
        ]
    return record


def _records() -> Iterator[dict[str, Any]]:
    """Every record of the two queries, page by page, with a pause between two pages."""

    def ask(url: str, body: dict[str, Any], **params: str) -> dict[str, Any]:
        reply = requests.post(
            url, params=params, headers=HEADERS, data=json.dumps(body), timeout=120
        )
        reply.raise_for_status()
        return reply.json()

    def pages(query: dict[str, Any]) -> Iterator[dict[str, Any]]:
        page = ask(SEARCH, query, scroll="2m")
        while page["hits"]["hits"]:
            yield from (hit["_source"] for hit in page["hits"]["hits"])
            time.sleep(PAUSE)
            page = ask(SCROLL, {"scroll": "2m", "scroll_id": page["_scroll_id"]})

    by_number, by_words = queries()
    yield from map(condensed, pages(by_number))
    yield from (condensed(record) for record in pages(by_words) if says_it_is_large(record))


def fetch(data_dir: Path) -> Path:
    """Fetches the records to `data/raw/gla-planning/` once, in the order of their ids, and returns
    the file (about 35 MB)."""
    target = data_dir / "raw" / "gla-planning" / f"schemes-v3-{DECIDED_SINCE:%Y%m}.json"
    if target.exists():
        return target
    records = sorted(_records(), key=lambda r: str(r.get("id")))
    if not records:
        raise RuntimeError("the Planning London Datahub returned no applications")
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    partial.write_text(json.dumps(records), encoding="utf-8", newline="\n")
    partial.replace(target)
    return target


def edition(records: Iterable[dict[str, Any]]) -> date:
    """The day the records were taken, as they say it: the newest day one was updated. A build reads
    "today" from here, not from the clock, so that the same download gives the same bundle."""
    newest = max(((r.get("last_updated") or "")[:10] for r in records), default="")
    if not newest:
        raise ValueError("no record says when it was updated")
    return date.fromisoformat(newest)


CURRENT_DAYS = 183  # days: every council that still reports has a larger application in half a year


def old_records(schemes: Iterable[Scheme], today: date) -> dict[str, date]:
    """The boroughs whose records are out of date, each with the last day that a larger application
    there was received or decided. What was permitted since is missing from the Datahub."""
    newest: dict[str, date] = {}
    for s in schemes:
        for when in (s.received, s.decided):
            if when is not None:
                newest[s.borough] = max(when, newest.get(s.borough, when))
    return {b: when for b, when in sorted(newest.items()) if (today - when).days > CURRENT_DAYS}


def read_schemes(path: Path, postcodes: pd.DataFrame) -> tuple[list[Scheme], date]:
    """The schemes in the fetched file, and the day they were taken."""
    records = json.loads(path.read_text(encoding="utf-8"))
    latest = edition(records)
    places = postcodes.loc[~postcodes.index.duplicated()]
    found = [s for r in records if (s := scheme(r, places, latest)) is not None]
    return found, latest
