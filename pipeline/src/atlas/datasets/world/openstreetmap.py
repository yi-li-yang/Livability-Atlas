"""OpenStreetMap's streets, paths and places (dataset `openstreetmap`).

Geofabrik's extract of Greater London, refreshed daily. The first download is kept, so a build
reads the same file until it is deleted. Open Database Licence 1.0, with attribution.
"""

from pathlib import Path

import geopandas as gpd
import osmium
import pandas as pd
import shapely
from osmium.geom import WKBFactory

from atlas.fetch import download

# One extract per region: the region's id picks it.
EXTRACTS = {
    "london": "https://download.geofabrik.de/europe/united-kingdom/england/greater-london-latest.osm.pbf",
}


def fetch(data_dir: Path, region_id: str) -> Path:
    """Downloads the region's extract to `data/raw/osm/` once, and returns it."""
    target = data_dir / "raw" / "osm" / f"{region_id.replace('london', 'greater-london')}.osm.pbf"
    download(EXTRACTS[region_id], target)
    return target


# The tags that mark the places we count, and the tag keys we keep for them.
PLACE_KEYS = ("amenity", "shop", "leisure")
KEPT_TAGS = ("name", "brand", "cuisine", "religion", *PLACE_KEYS)
# What the places of each key are, among the tags of OpenStreetMap.
PLACE_VALUES = {
    "amenity": {
        "restaurant",
        "cafe",
        "fast_food",
        "pub",
        "bar",
        "pharmacy",
        "library",
        "place_of_worship",
    },
    "shop": {"supermarket", "convenience", "greengrocer", "bakery", "butcher"},
    "leisure": {"fitness_centre"},
}


class _Places(osmium.SimpleHandler):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[dict[str, object]] = []

    def _keep(self, tags, lng: float, lat: float) -> None:
        wanted = {key: tags.get(key) for key in KEPT_TAGS}
        if not any(wanted[key] in values for key, values in PLACE_VALUES.items()):
            return
        self.rows.append({"lng": lng, "lat": lat, **wanted})

    def node(self, n) -> None:
        if len(n.tags) and n.location.valid():
            self._keep(n.tags, n.location.lon, n.location.lat)

    def way(self, w) -> None:
        if not len(w.tags):
            return
        nodes = [n for n in w.nodes if n.location.valid()]
        if len(nodes) > 1 and nodes[0].ref == nodes[-1].ref:
            nodes = nodes[:-1]  # a closed outline names its first node twice
        if nodes:
            lng = sum(n.lon for n in nodes) / len(nodes)
            lat = sum(n.lat for n in nodes) / len(nodes)
            self._keep(w.tags, lng, lat)


def read_places(path: Path) -> pd.DataFrame:
    """The places of the kinds we count in an OpenStreetMap file (`.osm.pbf` or `.osm`), as a
    table with `lng`, `lat`, `name`, `brand`, `cuisine`, `religion`, `amenity`, `shop` and
    `leisure`. A building's place is the middle of its outline."""
    handler = _Places()
    handler.apply_file(str(path), locations=True)
    return pd.DataFrame(handler.rows, columns=["lng", "lat", *KEPT_TAGS])


class _Stations(osmium.SimpleHandler):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[dict[str, object]] = []

    def _keep(self, tags, lng: float, lat: float) -> None:
        if tags.get("railway") == "station":
            self.rows.append(
                {
                    "lng": lng,
                    "lat": lat,
                    "name": tags.get("name"),
                    "wheelchair": tags.get("wheelchair"),
                }
            )

    def node(self, n) -> None:
        if len(n.tags) and n.location.valid():
            self._keep(n.tags, n.location.lon, n.location.lat)

    def way(self, w) -> None:
        if not len(w.tags) or w.tags.get("railway") != "station":
            return
        nodes = [n for n in w.nodes if n.location.valid()]
        if len(nodes) > 1 and nodes[0].ref == nodes[-1].ref:
            nodes = nodes[:-1]  # a closed outline names its first node twice
        if nodes:
            lng = sum(n.lon for n in nodes) / len(nodes)
            lat = sum(n.lat for n in nodes) / len(nodes)
            self._keep(w.tags, lng, lat)


def read_stations(path: Path) -> pd.DataFrame:
    """The railway stations in an OpenStreetMap file, at their point or the middle of their
    outline, as a table with `lng`,
    `lat`, `name` and `wheelchair` (`yes`, `limited`, `no`, or missing): whether a wheelchair user
    can reach the trains, as mappers have tagged it."""
    handler = _Stations()
    handler.apply_file(str(path), locations=True)
    return pd.DataFrame(handler.rows, columns=["lng", "lat", "name", "wheelchair"])


# The keys that say a road has a cycle track beside it, kept apart from motor traffic.
TRACK_KEYS = ("cycleway", "cycleway:left", "cycleway:right", "cycleway:both")


class _Tracks(osmium.SimpleHandler):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[tuple[float, float, float, float]] = []

    def way(self, w) -> None:
        tags = w.tags
        if tags.get("highway") != "cycleway" and not any(
            tags.get(key) == "track" for key in TRACK_KEYS
        ):
            return
        nodes = [n for n in w.nodes if n.location.valid()]
        for a, b in zip(nodes, nodes[1:], strict=False):
            self.rows.append((a.lon, a.lat, b.lon, b.lat))


def read_cycle_tracks(path: Path) -> pd.DataFrame:
    """The cycle tracks in an OpenStreetMap file, one row for each segment between two nodes
    (`lng0`, `lat0`, `lng1`, `lat1`): the ways tagged `highway=cycleway`, and the roads tagged with
    a `track` beside them. Painted lanes (`cycleway=lane`) and paths where cycling is only allowed
    are not tracks."""
    handler = _Tracks()
    handler.apply_file(str(path), locations=True)
    return pd.DataFrame(handler.rows, columns=["lng0", "lat0", "lng1", "lat1"])


def cycle_tracks(data_dir: Path, region_id: str) -> pd.DataFrame:
    """The region's cycle track segments (`read_cycle_tracks`), read from its extract once and kept
    beside it, as `places` keeps its places."""
    extract = fetch(data_dir, region_id)
    checksum = extract.with_name(extract.name + ".sha256").read_text(encoding="utf-8").strip()
    kept = extract.with_name(f"cycle-tracks-v1-{region_id}-{checksum[:12]}.parquet")
    if kept.exists():
        return pd.read_parquet(kept)
    table = read_cycle_tracks(extract)
    table.to_parquet(kept)
    return table


def stations(data_dir: Path, region_id: str) -> pd.DataFrame:
    """The region's railway stations (`read_stations`), read from its extract once and kept beside
    it, as `places` keeps its places."""
    extract = fetch(data_dir, region_id)
    checksum = extract.with_name(extract.name + ".sha256").read_text(encoding="utf-8").strip()
    kept = extract.with_name(f"stations-v2-{region_id}-{checksum[:12]}.parquet")
    if kept.exists():
        return pd.read_parquet(kept)
    table = read_stations(extract)
    table.to_parquet(kept)
    return table


def places(data_dir: Path, region_id: str) -> pd.DataFrame:
    """The region's places, read from its extract once. Reading takes about a minute, so the table
    is kept beside the extract, named by the first characters of the extract's checksum: a new
    extract has new places."""
    extract = fetch(data_dir, region_id)
    checksum = extract.with_name(extract.name + ".sha256").read_text(encoding="utf-8").strip()
    kept = extract.with_name(f"places-v2-{region_id}-{checksum[:12]}.parquet")
    if kept.exists():
        return pd.read_parquet(kept)
    table = read_places(extract)
    table.to_parquet(kept)
    return table


# The tags of the areas that can be a green space, open or closed.
GREEN_VALUES = {
    "leisure": {"park", "nature_reserve", "common", "garden", "golf_course"},
    "landuse": {"village_green", "recreation_ground"},
}
GREEN_FIELDS = ["kind", "name", "closed"]
# What `access` says of an area that is not open to anyone who walks up to it.
NOT_PUBLIC = {"private", "no", "customers", "members", "permit", "appointment"}


class _GreenAreas(osmium.SimpleHandler):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[tuple[str, str | None, bool]] = []
        self.shapes: list[str] = []
        self._outline = WKBFactory()

    def area(self, a) -> None:
        tags = a.tags
        kind = next(
            (tags[key] for key, values in GREEN_VALUES.items() if tags.get(key) in values), None
        )
        if kind is None or tags.get("landuse") == "cemetery":
            return
        try:
            shape = self._outline.create_multipolygon(a)
        except RuntimeError:  # an outline that crosses itself has no area
            return
        closed = (
            kind == "golf_course"
            or tags.get("access") in NOT_PUBLIC
            or tags.get("fee", "no") != "no"
        )
        self.rows.append((kind, tags.get("name"), closed))
        self.shapes.append(shape)


def read_green_areas(path: Path) -> gpd.GeoDataFrame:
    """The parks, reserves, commons, greens, recreation grounds, gardens and golf courses in an
    OpenStreetMap file, in British National Grid, with their `kind` (the tag's value), `name`, and
    whether they are `closed` to someone who walks up to them: private, for customers, charging a
    fee, or a golf course."""
    handler = _GreenAreas()
    handler.apply_file(str(path), locations=True)
    return gpd.GeoDataFrame(
        pd.DataFrame(handler.rows, columns=GREEN_FIELDS),
        geometry=shapely.from_wkb(handler.shapes),
        crs="EPSG:4326",
    ).to_crs("EPSG:27700")
