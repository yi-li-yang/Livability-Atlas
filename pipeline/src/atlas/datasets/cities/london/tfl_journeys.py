"""Journey times from stations to a region's default places, from TfL's Journey Planner (dataset
`tfl-unified-api`).

The Journey Planner gives the quickest journey by all modes between two points, from the
timetables of the day asked for. A cell's own journey cannot be asked for (17,000 cells), so each
station is asked for its journey to each default place, and a cell takes the walk to a station
and that station's journey (`transport.travel_minutes`). One departure is asked for: the morning
of a weekday, 08:30, as D10 says. The answers are kept, one line at a time, so a stopped fetch
carries on. TfL's open data licence, with attribution.
"""

import csv
import time
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import pandas as pd

from atlas.datasets.cities.london import tfl_api
from atlas.datasets.cities.london.tfl_timetables import check_answered

DATE = "20261104"  # a Wednesday: the day the kept answers were asked for (`tfl_api.journey_date`)
TIME = "0830"
PAUSE = 1.3  # seconds a worker waits before each request
WORKERS = 3  # requests at once: without a key TfL allows a modest rate, and 429 makes us wait

# With more refused than this, TfL is down, not one question: the fetch stops, to run another day.
REFUSED = 20


def _get(path: str, missing: bool = False) -> Any:
    return tfl_api.get(path, missing=missing)


def _quickest(answer: Any) -> float | None:
    """The shortest duration, in minutes, of the journeys in an answer."""
    durations = [j["duration"] for j in (answer or {}).get("journeys", []) if "duration" in j]
    return float(min(durations)) if durations else None


def fetch(
    data_dir: Path,
    region_id: str,
    stations: pd.DataFrame,
    places: Sequence[tuple[str, float, float]],
) -> Path:
    """Asks the Journey Planner for the quickest journey from each station (`stop`, `Latitude`,
    `Longitude`) to each place (name, latitude, longitude) and keeps the minutes, in
    `data/raw/tfl/journeys-<region>-<date>-<time>.csv`. A pair with no journey is kept with no
    minutes. Pairs already kept are not asked again, and one that TfL refuses is asked once more
    after the others, since a build of hours must not end on one of 3,000 answers.
    The day is `tfl_api.journey_date`."""
    day = tfl_api.journey_date(DATE)
    target = data_dir / "raw" / "tfl" / f"journeys-{region_id}-{day}-{TIME}.csv"
    target.parent.mkdir(parents=True, exist_ok=True)
    done: set[tuple[str, str]] = set()
    if target.exists():
        kept = pd.read_csv(target, dtype={"stop": str, "place": str})
        done = set(zip(kept["stop"], kept["place"], strict=True))
    else:
        target.write_text("stop,place,minutes\n", encoding="utf-8", newline="\n")
    pairs = [
        (str(stop), f"{latitude},{longitude}", name, lat, lng)
        for stop, latitude, longitude in stations[["stop", "Latitude", "Longitude"]].to_numpy()
        for name, lat, lng in places
        if (str(stop), name) not in done
    ]

    def ask(pair: tuple[str, str, str, float, float]) -> tuple[str, str, float | None]:
        stop, origin, name, lat, lng = pair
        time.sleep(tfl_api.pace(PAUSE))
        answer = _get(
            f"Journey/JourneyResults/{origin}/to/{lat},{lng}"
            f"?date={day}&time={TIME}&timeIs=Departing&journeyPreference=LeastTime",
            missing=True,
        )
        return stop, name, _quickest(answer)

    with target.open("a", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        pool = ThreadPoolExecutor(tfl_api.workers(WORKERS))
        empty: list[tuple[str, str]] = []

        def run(asked: Sequence[tuple[str, str, str, float, float]], allowed: int) -> list:
            """Asks for each pair and keeps the answers. Gives the refused, up to `allowed`."""
            refused = []
            futures = {pool.submit(ask, pair): pair for pair in asked}
            for future in as_completed(futures):
                try:
                    stop, name, minutes = future.result()
                except tfl_api.RefusedError:
                    refused.append(futures[future])
                    if len(refused) > allowed:
                        raise
                    continue
                if minutes is None:
                    empty.append((stop, name))
                else:
                    writer.writerow([stop, name, minutes])
                    file.flush()
            return refused

        try:
            run(run(pairs, allowed=REFUSED), allowed=0)
        except BaseException:
            pool.shutdown(wait=True, cancel_futures=True)  # no request still flying once we stop
            raise
        pool.shutdown()
        # A pair with no journey is kept only once the fetch has ended, and only if most pairs
        # had one: otherwise the day has passed, and nothing untrue is kept.
        check_answered(len(pairs), len(empty))
        for stop, name in sorted(empty):
            writer.writerow([stop, name, ""])
    return target


def read_times(path: Path) -> pd.DataFrame:
    """The journey minutes, a row for each `stop` and `place`, with NaN where there is none."""
    return pd.read_csv(path, dtype={"stop": str, "place": str})
