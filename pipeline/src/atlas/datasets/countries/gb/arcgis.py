"""Areas from the ArcGIS services of the ONS, Natural England and the Forestry Commission, in
British National Grid.

They serve their outlines as feature services that answer a query for what touches a box,
a page at a time. The result is kept as a GeoJSON file named by the box, so that a build asks
once.
"""

import hashlib
import json
from pathlib import Path

from atlas.fetch import get_patiently

PAGE = 1000  # the services send at most this many features at a time

Bounds = tuple[float, float, float, float]


def fetch_features(
    data_dir: Path,
    name: str,
    service: str,
    field: str,
    bounds: Bounds,
    folder: str = "census",
    where: str = "1=1",
    decimals: int | None = None,
) -> Path:
    """Downloads the areas of a service that touch `bounds` (x min, y min, x max, y max, in metres
    of British National Grid), with their `field`, to `data/raw/<folder>/<name>-<key>.geojson`
    once, and returns the file. `where` keeps some of the areas, and `decimals` rounds their
    coordinates to that many places, which makes a large file smaller. A failed
    download leaves no file."""
    key = hashlib.sha256(json.dumps(bounds).encode("utf-8")).hexdigest()[:10]
    target = data_dir / "raw" / folder / f"{name}-{key}.geojson"
    if target.exists():
        return target
    features: list[dict] = []
    while True:
        reply = get_patiently(
            service,
            params={
                "where": where,
                "geometry": ",".join(str(round(b)) for b in bounds),
                "geometryType": "esriGeometryEnvelope",
                "inSR": 27700,
                "outSR": 27700,
                "spatialRel": "esriSpatialRelIntersects",
                "outFields": field,
                "returnGeometry": "true",
                "resultOffset": len(features),
                "resultRecordCount": PAGE,
                "f": "geojson",
            }
            | ({} if decimals is None else {"geometryPrecision": decimals}),
            timeout=120,
        )
        body = reply.json()
        if "error" in body:  # a retired or locked service answers 200 with an error inside
            raise ValueError(f"the service {service} refused the query: {body['error']}")
        batch = body["features"]
        features += batch
        if not batch or not body.get("properties", {}).get("exceededTransferLimit"):
            break
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    partial.write_text(
        json.dumps({"type": "FeatureCollection", "features": features}),
        encoding="utf-8",
        newline="\n",
    )
    partial.replace(target)
    return target
