"""The lines and routes that serve each stop in London (dataset `tfl-unified-api`).

TfL's Unified API lists the stop points of every line: Tube, DLR, Overground, Elizabeth line,
tram and National Rail operators as TfL lists them, and the bus routes, by day and by night. It
answers without a key at a modest rate, and about 700 requests make the whole table, so the table
is kept after the first fetch. TfL's open data licence, with attribution.
"""

import json
import re
import time
from pathlib import Path
from typing import Any

import pandas as pd

from atlas.datasets.cities.london import tfl_api

RAIL_MODES = "tube,dlr,overground,elizabeth-line,tram,national-rail"
KINDS = {"rail": RAIL_MODES, "bus": "bus"}
# TfL's id of a route that runs only at night: n1, n29, n109. The id is what tells: TfL gives these
# routes the service "Regular", as it does a day route.
NIGHT_BUS = re.compile(r"n\d+", re.IGNORECASE)
# The end of TfL's name of a station that says what it is, not where: " Underground Station",
# " Rail Station", " Tram Stop", "-Underground".
WHAT_IT_IS = re.compile(
    r"(?:[\s-]+(?:Underground|Rail|DLR|Overground|Tram|Elizabeth line))?(?:\s+(?:Station|Stop))?$",
    re.IGNORECASE,
)
PAUSE = 1.3  # seconds between requests: without a key TfL allows about 50 a minute


def _get(path: str) -> Any:
    """One request to the API, waiting and trying again when TfL asks to slow down."""
    return tfl_api.get(path)


def _zone(point: dict[str, Any]) -> str:
    """The fare zone TfL gives a stop, such as `2` or `2+3`, or empty text where it gives none."""
    for property in point.get("additionalProperties", []):
        if property.get("key") == "Zone":
            return str(property.get("value", ""))
    return ""


def place_name(name: str) -> str:
    """TfL's name of a station without what it is: "Covent Garden" for "Covent Garden Underground
    Station"."""
    return WHAT_IT_IS.sub("", name.strip())


def night_buses(stops: pd.DataFrame) -> pd.Series:
    """Which rows of `read_stops` are of a bus route that runs only at night."""
    return (stops["kind"] == "bus") & stops["line"].str.fullmatch(NIGHT_BUS)


def fetch(data_dir: Path) -> Path:
    """Fetches the stop points of every line to `data/raw/tfl/line-stops-v4.parquet` once, and
    returns it. Each line's answer is kept in `data/raw/tfl/stops/`, so a stopped fetch carries
    on, and a new table is made from the answers already kept."""
    target = data_dir / "raw" / "tfl" / "line-stops-v4.parquet"
    if target.exists():
        return target
    kept = target.parent / "stops"  # each line's answer, so a stopped fetch carries on
    kept.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, object]] = []
    for kind, modes in KINDS.items():
        for line in (entry["id"] for entry in _get(f"Line/Mode/{modes}")):
            answer = kept / f"{kind}-{line}.json"
            if not answer.exists():
                time.sleep(tfl_api.pace(PAUSE))
                answer.write_text(json.dumps(_get(f"Line/{line}/StopPoints")), encoding="utf-8")
            for point in json.loads(answer.read_text(encoding="utf-8")):
                rows.append(
                    {
                        "kind": kind,
                        "line": line,
                        "stop": point["id"],
                        "name": place_name(point.get("commonName") or ""),
                        "Latitude": point["lat"],
                        "Longitude": point["lon"],
                        "zone": _zone(point),
                        "hub": point.get("hubNaptanCode") or "",
                    }
                )
    target.parent.mkdir(parents=True, exist_ok=True)
    table = pd.DataFrame(rows).drop_duplicates(["kind", "line", "stop"])
    table.to_parquet(target.with_name(target.name + ".part"))
    target.with_name(target.name + ".part").replace(target)
    return target


def read_stops(path: Path) -> pd.DataFrame:
    """A row for each line at each stop: `kind` (`rail` or `bus`), `line`, `stop`, its `name`
    (`place_name`, or empty where TfL gives none), `Latitude`, `Longitude`, the fare `zone` TfL
    gives the stop (empty for most) and its `hub`, the interchange it is part of (`HUBBDS` for the
    Tube and the Elizabeth line at Bond Street, or empty)."""
    return pd.read_parquet(path)
