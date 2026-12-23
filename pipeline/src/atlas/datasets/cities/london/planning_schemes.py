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
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Literal

import pandas as pd
import requests

from atlas.datasets.cities.london.planning_datahub import HEADERS, SCROLL, SEARCH
from atlas.datasets.countries.gb.code_point import normalise

PAGE = 1000
PAUSE = 0.5  # seconds between two pages, to be gentle with a public service
MINIMUM_HOMES = 10
MINIMUM_FLOORSPACE = 1000.0  # square metres
DECIDED_SINCE = date(2014, 1, 1)
RECEIVED_SINCE = date(2021, 1, 1)
DETAILS = "application_details."
HOMES = f"{DETAILS}residential_details.total_no_proposed_residential_units"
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
    "site_name",
    "site_number",
    "street_name",
    "postcode",
    "description",
    HOMES,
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
    homes: int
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
    return "permission"


def reference_key(reference: str) -> str:
    """A council's reference as its runs of letters and of digits, without the zeros that lead a
    number: how two spellings of one, such as "DC/13/83358" and "DC13/083358", are matched."""
    runs = re.findall(r"[A-Z]+|[0-9]+", reference.upper())
    return ".".join(run.lstrip("0") or "0" for run in runs)


def _digits(text: str) -> int:
    return sum(c.isdigit() for c in text)


# A reference in running text: parts joined by a slash or a hyphen, or digits that end in letters.
_USE_CLASSES = re.compile(r"([A-HS][A-G]?\d{1,2}[A-Z]?)+")  # "B1/A1/A2/A3/A4"
_REFERENCE = re.compile(r"[A-Za-z0-9]+(?:[/_-][A-Za-z0-9.]+)+|\b\d{6}[A-Z]{2,6}\b")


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


BOX = (500_000.0, 155_000.0, 565_000.0, 202_000.0)  # London, in metres of British National Grid


def scheme(record: dict[str, Any], places: pd.DataFrame, latest: date) -> Scheme | None:
    """A record of the Datahub as a scheme, or None where it is not one: a householder's, or too
    small. `places` is Code-Point Open's `Easting` and `Northing` by postcode, for a record without
    a point of its own, and `latest` the newest day a date can be."""
    if "householder" in (record.get("application_type_full") or "").lower():
        return None
    details = record.get("application_details") or {}
    text = record.get("description") or ""
    homes = int(
        _number(
            (details.get("residential_details") or {}).get("total_no_proposed_residential_units")
        )
    )
    space = _floorspace(details, text)
    if homes < MINIMUM_HOMES and space < MINIMUM_FLOORSPACE:
        return None
    postcode = _postcode(record)
    x, y = _number(record.get("centroid_easting")), _number(record.get("centroid_northing"))
    if not (BOX[0] < x < BOX[2] and BOX[1] < y < BOX[3]):
        known = postcode in places.index
        x = float(places.at[postcode, "Easting"]) if known else None  # type: ignore[arg-type]
        y = float(places.at[postcode, "Northing"]) if known else None  # type: ignore[arg-type]
    decided = day(record.get("decision_date"), latest)
    ref = (record.get("lpa_app_no") or "").strip()
    earlier = [s for s in details.get("superseding_details") or [] if isinstance(s, dict)]
    names = references(text).union(*(_named(s.get("lpa_app_no") or "") for s in earlier))
    buildings = [b for b in details.get("building_details") or [] if isinstance(b, dict)]
    completed = day(record.get("actual_completion_date"), latest)
    state = state_of(record.get("status"), record.get("decision"), decided)
    if completed is not None and state in ("permitted", "started"):
        state = "completed"
    if state in ("waiting", "permitted", "started") and _AFTERWARDS.search(text):
        state, completed = "completed", completed or decided  # it asks for what stands already
    return Scheme(
        id=str(record.get("id")),
        ref=ref,
        borough=(record.get("lpa_name") or "").strip(),
        kind=kind_of(record.get("application_type_full"), text),
        state=state,
        x=x,
        y=y,
        homes=homes,
        floorspace=space,
        area=hectares(details.get("site_area")),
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
    )


def _query() -> dict[str, Any]:
    def since(field: str, first: date) -> dict[str, Any]:
        return {"range": {field: {"gte": f"{first:%d/%m/%Y}", "format": "dd/MM/yyyy"}}}

    def either(options: list[dict[str, Any]]) -> dict[str, Any]:
        return {"bool": {"should": options, "minimum_should_match": 1}}

    return {
        "size": PAGE,
        "_source": FIELDS,
        "sort": ["_doc"],
        "query": {
            "bool": {
                "filter": [
                    either(
                        [
                            {"range": {HOMES: {"gte": MINIMUM_HOMES}}},
                            *({"range": {f: {"gte": MINIMUM_FLOORSPACE}}} for f in FLOORSPACE),
                        ]
                    ),
                    either(
                        [
                            since("decision_date", DECIDED_SINCE),
                            since("valid_date", RECEIVED_SINCE),
                        ]
                    ),
                ],
                "must_not": [{"term": {"application_type.raw": "Householder"}}],
            }
        },
    }


def _records() -> Iterator[dict[str, Any]]:
    """Every record of the query, page by page, with a pause between two pages."""

    def ask(url: str, body: dict[str, Any], **params: str) -> dict[str, Any]:
        reply = requests.post(
            url, params=params, headers=HEADERS, data=json.dumps(body), timeout=120
        )
        reply.raise_for_status()
        return reply.json()

    page = ask(SEARCH, _query(), scroll="2m")
    while page["hits"]["hits"]:
        yield from (hit["_source"] for hit in page["hits"]["hits"])
        time.sleep(PAUSE)
        page = ask(SCROLL, {"scroll": "2m", "scroll_id": page["_scroll_id"]})


def fetch(data_dir: Path) -> Path:
    """Fetches the records to `data/raw/gla-planning/` once, in the order of their ids, and returns
    the file (about 20 MB)."""
    target = data_dir / "raw" / "gla-planning" / f"schemes-v1-{DECIDED_SINCE:%Y%m}.json"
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


def read_schemes(path: Path, postcodes: pd.DataFrame) -> tuple[list[Scheme], date]:
    """The schemes in the fetched file, and the day they were taken."""
    records = json.loads(path.read_text(encoding="utf-8"))
    latest = edition(records)
    places = postcodes.loc[~postcodes.index.duplicated()]
    found = [s for r in records if (s := scheme(r, places, latest)) is not None]
    return found, latest
