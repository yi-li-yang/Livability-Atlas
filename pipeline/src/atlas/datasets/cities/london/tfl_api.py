"""One request to TfL's Unified API, and the day that its Journey Planner is asked about.

The API answers without a key at about 50 requests a minute. With a free app key from TfL's API
portal (`TFL_APP_KEY`, in the environment or `.env`) it allows 500, so the fetches go quicker
(`pace`, `workers`); a fresh fetch of every TfL answer then fits a CI runner's time limit.
"""

import os
import time
from datetime import date, datetime, timedelta
from typing import Any

import requests

from atlas.paths import REPO_ROOT
from atlas.secrets import secret

API = "https://api.tfl.gov.uk/"
RETRIES = 8
# The day the Journey Planner is asked about, as YYYYMMDD, when the answers are fetched afresh.
TRAVEL_DATE = "ATLAS_TRAVEL_DATE"
APP_KEY = "TFL_APP_KEY"
SECRETS_ROOT = REPO_ROOT  # where `.env` is
KEYED = 4  # how much quicker a fetch goes with a key: well inside its tenfold rate


class RefusedError(RuntimeError):
    """TfL refused or dropped one request on every try. Others may well be answered."""


def app_key() -> str | None:
    """The TfL app key, if one is set."""
    try:
        return secret(APP_KEY, SECRETS_ROOT)
    except RuntimeError:
        return None


def pace(seconds: float) -> float:
    """The pause before a request, shorter with a key."""
    return seconds / KEYED if app_key() else seconds


def workers(count: int) -> int:
    """The requests at once, more with a key."""
    return count * KEYED if app_key() else count


def get(path: str, missing: bool = False) -> Any:
    """The JSON that the API answers to `path`, waiting and trying again when TfL asks to slow
    down (429), fails at its end (500 and above, such as a gateway timeout) or drops the
    connection, which one of the thousands of requests of a fresh fetch may meet. With `missing`,
    an answer that there is nothing (400 or 404) gives None."""
    key = app_key()
    url = API + path + (f"{'&' if '?' in path else '?'}app_key={key}" if key else "")
    last = ""
    for attempt in range(RETRIES):
        try:
            reply = requests.get(url, timeout=120)
        except (requests.ConnectionError, requests.Timeout):
            # Not passed on: this error names the address, which holds the key.
            last = "no answer"
            time.sleep(15.0 * (attempt + 1))
            continue
        if reply.status_code == 429 or reply.status_code >= 500:
            last = f"HTTP {reply.status_code}"
            time.sleep(15.0 * (attempt + 1))
            continue
        if missing and reply.status_code in (400, 404):
            return None
        if reply.status_code >= 400:
            # The error names the path, not the address, which holds the key.
            raise requests.HTTPError(f"TfL answered {reply.status_code} to {path}", response=reply)
        return reply.json()
    raise RefusedError(f"TfL kept refusing {path} ({last} on the last of {RETRIES} tries)")


def journey_date(default: str) -> str:
    """The day the Journey Planner is asked about: `ATLAS_TRAVEL_DATE` (YYYYMMDD, a weekday) when
    it is set, and otherwise `default`, the day the kept answers were asked for. The Journey
    Planner refuses a day that has passed, so a fresh fetch needs a day to come. The day is an
    input, never the clock, so a build from kept answers gives the same bytes."""
    value = os.environ.get(TRAVEL_DATE, "").strip()
    if not value:
        return default
    try:
        if len(value) != 8 or not value.isdigit():
            raise ValueError
        day = datetime.strptime(value, "%Y%m%d").date()
    except ValueError:
        raise ValueError(f"{TRAVEL_DATE} must be a day as YYYYMMDD, not {value!r}") from None
    if day.weekday() >= 5:
        raise ValueError(f"{TRAVEL_DATE} must be a weekday as YYYYMMDD, not {value!r}")
    return value


def coming_wednesday(today: date, ahead: int = 7) -> str:
    """The first Wednesday at least `ahead` days after `today`, as YYYYMMDD: the day to give
    `ATLAS_TRAVEL_DATE` for a fresh fetch, past the holiday timetables from Christmas Eve to New
    Year's Day. Only the data refresh calls it, never the build."""
    day = today + timedelta(days=ahead)
    day += timedelta(days=(2 - day.weekday()) % 7)
    while (day.month == 12 and day.day >= 24) or (day.month == 1 and day.day == 1):
        day += timedelta(days=7)
    return day.strftime("%Y%m%d")
