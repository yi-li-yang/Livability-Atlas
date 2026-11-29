"""One request to TfL's Unified API, which answers without a key at a modest rate, and the day
that its Journey Planner is asked about."""

import os
import time
from datetime import date, datetime, timedelta
from typing import Any

import requests

API = "https://api.tfl.gov.uk/"
RETRIES = 8
# The day the Journey Planner is asked about, as YYYYMMDD, when the answers are fetched afresh.
TRAVEL_DATE = "ATLAS_TRAVEL_DATE"


def get(path: str, missing: bool = False) -> Any:
    """The JSON that the API answers to `path`, waiting and trying again when TfL asks to slow
    down (429) or fails at its end (500 and above, such as a gateway timeout). With `missing`,
    an answer that there is nothing (400 or 404) gives None."""
    for attempt in range(RETRIES):
        reply = requests.get(API + path, timeout=120)
        if reply.status_code == 429 or reply.status_code >= 500:
            time.sleep(15.0 * (attempt + 1))
            continue
        if missing and reply.status_code in (400, 404):
            return None
        reply.raise_for_status()
        return reply.json()
    raise RuntimeError(f"TfL kept refusing {path}")


def journey_date(default: str) -> str:
    """The day the Journey Planner is asked about: `ATLAS_TRAVEL_DATE` (YYYYMMDD, a weekday) when
    it is set, and otherwise `default`, the day the kept answers were asked for. The Journey
    Planner refuses a day that has passed, so a fresh fetch needs a day to come. The day is an
    input, never the clock, so a build from kept answers gives the same bytes."""
    value = os.environ.get(TRAVEL_DATE, "").strip()
    if not value:
        return default
    try:
        day = datetime.strptime(value, "%Y%m%d").date()
    except ValueError:
        raise ValueError(f"{TRAVEL_DATE} must be a day as YYYYMMDD, not {value!r}") from None
    if len(value) != 8 or day.weekday() >= 5:
        raise ValueError(f"{TRAVEL_DATE} must be a weekday as YYYYMMDD, not {value!r}")
    return value


def coming_wednesday(today: date, ahead: int = 7) -> str:
    """The first Wednesday at least `ahead` days after `today`, as YYYYMMDD: the day to give
    `ATLAS_TRAVEL_DATE` for a fresh fetch. Only the data refresh calls it, never the build."""
    day = today + timedelta(days=ahead)
    return (day + timedelta(days=(2 - day.weekday()) % 7)).strftime("%Y%m%d")
