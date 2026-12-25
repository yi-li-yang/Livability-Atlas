"""England's register of schools, Get Information About Schools (dataset `dfe-gias`), from the
Department for Education. Open Government Licence v3.0.

The register is one file of every school ever recorded, named by the day it was made. The first file
downloaded is kept, so a build reads the same one until it is deleted.
"""

from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from atlas.fetch import download

URL = (
    "https://ea-edubase-api-prod.azurewebsites.net/edubase/downloads/public/edubasealldata{day}.csv"
)
DAYS_BACK = 7  # today's file may not be made yet

CLOSING = "Open, but proposed to close"
OPEN = {"Open", CLOSING}
# The groups of state-funded schools. Independent schools, universities and colleges are not.
STATE_FUNDED = {"Local authority maintained schools", "Academies", "Free Schools"}
# Types of state-funded establishment that are not mainstream schools for a child to walk to.
NOT_MAINSTREAM = ("special", "alternative provision", "pupil referral", "16 to 19", "post 16")
PRIMARY = {"Primary", "Middle-deemed primary", "All-through"}
SECONDARY = {"Secondary", "Middle-deemed secondary", "All-through"}
COLUMNS = [
    "URN",
    "LA (code)",
    "EstablishmentNumber",
    "EstablishmentStatus (name)",
    "EstablishmentTypeGroup (name)",
    "TypeOfEstablishment (name)",
    "PhaseOfEducation (name)",
    "Easting",
    "Northing",
]

# What the register says of a school and of whom it is for (`read_details`).
DETAILS = [
    "EstablishmentName",
    "StatutoryLowAge",
    "StatutoryHighAge",
    "Gender (name)",
    "ReligiousCharacter (name)",
    "AdmissionsPolicy (name)",
    "OpenDate",
    "EstablishmentStatus (name)",
    "CloseDate",
]
ONE_SEX = {"Girls": "girls", "Boys": "boys"}
NO_FAITH = {"Does not apply", "None", "Not applicable"}


def fetch(data_dir: Path, today: date | None = None) -> Path:
    """The newest register in `data/raw/gias/`, or the newest that can be downloaded."""
    folder = data_dir / "raw" / "gias"
    kept = sorted(folder.glob("edubasealldata*.csv"))
    if kept:
        return kept[-1]
    day = today or date.today()
    for back in range(DAYS_BACK + 1):
        stamp = (day - timedelta(days=back)).strftime("%Y%m%d")
        target = folder / f"edubasealldata{stamp}.csv"
        try:
            download(URL.format(day=stamp), target)
        except requests.HTTPError:
            continue
        return target
    raise RuntimeError(f"the register of schools has no file for the last {DAYS_BACK} days")


def read_schools(path: Path) -> pd.DataFrame:
    """The open, state-funded, mainstream schools with a location, as a table with the columns
    `URN`, `LAESTAB`, `Easting`, `Northing` (metres of British National Grid), `primary` and
    `secondary`. An all-through school is both. `LAESTAB` is the number of the
    school's authority and of the school in it, which stays when a school becomes an academy and
    gets a new URN (0 where unknown)."""
    frame = pd.read_csv(path, encoding="cp1252", usecols=COLUMNS, low_memory=False)
    kind = frame["TypeOfEstablishment (name)"].fillna("").str.lower()
    mainstream = ~kind.str.contains("|".join(NOT_MAINSTREAM), regex=True)
    wanted = (
        frame["EstablishmentStatus (name)"].isin(list(OPEN))
        & frame["EstablishmentTypeGroup (name)"].isin(list(STATE_FUNDED))
        & mainstream
        & frame["Easting"].notna()
        & frame["Northing"].notna()
    )
    schools = frame.loc[wanted].copy()
    phase = schools["PhaseOfEducation (name)"]
    authority, number = (
        np.asarray(pd.to_numeric(schools[c], errors="coerce"), dtype=float)
        for c in ("LA (code)", "EstablishmentNumber")
    )
    schools["LAESTAB"] = np.nan_to_num(authority * 10000 + number).astype("int64")
    schools["primary"] = phase.isin(list(PRIMARY))
    schools["secondary"] = phase.isin(list(SECONDARY))
    return schools.loc[schools["primary"] | schools["secondary"]].reset_index(drop=True)[
        ["URN", "LAESTAB", "Easting", "Northing", "primary", "secondary"]
    ]


def read_details(path: Path) -> pd.DataFrame:
    """Each school's `name`, its `low_age` and `high_age` (NaN where not given), its `sex` ("girls"
    or "boys", None where mixed or not given), its `faith` as the register calls it (None where it
    has none), whether it is `selective` (it chooses its pupils by ability), `since` when it is open
    in its present form ("2024-09", None where not given): a school that became an academy opened
    again then, and the day it is proposed to close (`closes`, "2026-12-31", None where there is no
    such proposal). Indexed by URN."""
    frame = pd.read_csv(path, encoding="cp1252", usecols=["URN", *DETAILS], low_memory=False)
    opened = pd.to_datetime(frame["OpenDate"], format="%d-%m-%Y", errors="coerce")
    closing = pd.to_datetime(frame["CloseDate"], format="%d-%m-%Y", errors="coerce").where(
        frame["EstablishmentStatus (name)"] == CLOSING
    )
    faiths = [
        None if pd.isna(f) or f in NO_FAITH else f for f in frame["ReligiousCharacter (name)"]
    ]
    return pd.DataFrame(
        {
            "name": [str(name).strip() for name in frame["EstablishmentName"]],
            "low_age": frame["StatutoryLowAge"].to_numpy(dtype=float),
            "high_age": frame["StatutoryHighAge"].to_numpy(dtype=float),
            "sex": pd.Series([ONE_SEX.get(s) for s in frame["Gender (name)"]], dtype=object),
            "faith": pd.Series(faiths, dtype=object),
            "selective": (frame["AdmissionsPolicy (name)"] == "Selective").to_numpy(),
            "since": pd.Series(
                [None if pd.isna(d) else f"{d:%Y-%m}" for d in opened], dtype=object
            ),
            "closes": pd.Series(
                [None if pd.isna(d) else f"{d:%Y-%m-%d}" for d in closing], dtype=object
            ),
        }
    ).set_index(pd.Index(frame["URN"], name="URN"))


def matched(schools: pd.DataFrame, results: pd.DataFrame) -> pd.DataFrame:
    """The rows of `results` (indexed by URN, with a `LAESTAB` column) for each of `schools`, in the
    schools' order and with their index. A school that has a new URN since the results were
    published, as when it became an academy, takes the row of its LAESTAB. NaN where neither is
    known."""
    by_urn = results.loc[~results.index.duplicated()]
    known = results.loc[results["LAESTAB"] > 0]
    by_number = known.loc[~known["LAESTAB"].duplicated(keep=False)].reset_index()
    by_number = by_number.set_index("LAESTAB")
    urn = pd.Series(schools["URN"].to_numpy(), index=schools.index)
    earlier = schools["LAESTAB"].map(by_number["URN"])
    urn = urn.where(urn.isin(by_urn.index), earlier)
    return by_urn.reindex(pd.Index(urn)).set_axis(schools.index)
