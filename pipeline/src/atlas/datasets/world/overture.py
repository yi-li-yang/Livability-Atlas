"""Overture Maps' places (dataset `overture-places`): shops, cafés, pharmacies and other businesses
from several sources, with a category for each. Licences are by source: CDLA-Permissive-2.0,
Apache-2.0 and CC0-1.0.

A release is a set of Parquet files on Amazon S3, which DuckDB reads in place and filters to the
region's box. Overture keeps only its last releases, about two months of them, so a release named
here would be gone by the next quarterly refresh: a fetch takes the newest. The result is kept in
`data/raw/overture/`, so later builds read the same places until that file is deleted.
"""

import re
from pathlib import Path

import duckdb
import pandas as pd

from atlas.fetch import get_patiently

# The bucket's own list of the releases that it holds.
RELEASES = "https://overturemaps-us-west-2.s3.us-west-2.amazonaws.com/?list-type=2&delimiter=%2F&prefix=release%2F"
NAMED = re.compile(r"<Prefix>release/(\d{4}-\d{2}-\d{2})\.(\d+)/</Prefix>")
NOT_OPEN = "permanently_closed"


def newest_release() -> str:
    """The newest release that Overture still holds, such as `2026-12-16.0`."""
    found = NAMED.findall(get_patiently(RELEASES, timeout=60).text)
    if not found:
        raise RuntimeError(f"Overture's bucket lists no release: {RELEASES}")
    day, number = max(found, key=lambda release: (release[0], int(release[1])))
    return f"{day}.{number}"


def source(release: str) -> str:
    return f"s3://overturemaps-us-west-2/release/{release}/theme=places/type=place/*"


def fetch(data_dir: Path, region_id: str, box: tuple[float, float, float, float]) -> Path:
    """The region's places in `box` (west, south, east, north, in degrees), saved once as Parquet
    without those that Overture marks permanently closed. The file's name has its release."""
    folder = data_dir / "raw" / "overture"
    kept = sorted(folder.glob(f"places-{region_id}-*.parquet"))
    if kept:
        return kept[-1]
    release = newest_release()
    path = folder / f"places-{region_id}-{release}.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    where = source(release)
    connection = duckdb.connect()
    connection.sql("SET enable_progress_bar=false;")
    if where.startswith("s3://"):
        connection.sql("INSTALL httpfs; LOAD httpfs; SET s3_region='us-west-2';")
    west, south, east, north = box
    partial = path.with_name(path.name + ".part")
    try:
        connection.sql(f"""
            COPY (
              SELECT id, bbox.xmin AS lng, bbox.ymin AS lat, names.primary AS name,
                     taxonomy.primary AS category
              FROM read_parquet('{where}', hive_partitioning=1)
              WHERE bbox.xmin BETWEEN {west} AND {east}
                AND bbox.ymin BETWEEN {south} AND {north}
                AND coalesce(operating_status, 'open') <> '{NOT_OPEN}'
            ) TO '{partial.as_posix()}' (FORMAT parquet)
        """)
        partial.replace(path)
    finally:
        partial.unlink(missing_ok=True)
    return path


def read_places(path: Path) -> pd.DataFrame:
    """The places, with `id`, `lng`, `lat`, `name` (or None) and `category`."""
    return pd.read_parquet(path)
