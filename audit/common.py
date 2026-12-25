"""Shared pieces of the audit: the bundle, the sample of hex cells and the download helpers.

The audit is independent of the pipeline: it imports nothing from `atlas`. The addresses of the
sources and the names of their columns are those the pipeline's dataset modules record; every
calculation is written afresh from catalogue/factors.yaml.
"""

import json
import os
import re
import sys
import time
from pathlib import Path

import h3
import numpy as np
import pandas as pd
import requests
from pyproj import Transformer

ROOT = Path(os.environ.get("AUDIT_DIR", "audit-data"))
RAW = ROOT / "raw"
OUT = ROOT / "out"
TO_BNG = Transformer.from_crs("EPSG:4326", "EPSG:27700", always_xy=True)
FROM_BNG = Transformer.from_crs("EPSG:27700", "EPSG:4326", always_xy=True)
BOX = (500_000.0, 152_000.0, 565_000.0, 204_000.0)  # Greater London and a margin, metres
DEGREES = (-0.56, 51.24, 0.38, 51.74)  # the same, west south east north
AGENT = {"User-Agent": "livability-atlas-audit (github actions; small samples)"}


def bundle_dir() -> Path:
    base = Path(os.environ["AUDIT_BUNDLES"])
    version = json.loads((base / "latest.json").read_text(encoding="utf-8"))["version"]
    return base / version


def load_bundle() -> tuple[dict, pd.DataFrame]:
    folder = bundle_dir()
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    cells = pd.read_parquet(folder / "cells.parquet").set_index("cell")
    centres = np.array([h3.cell_to_latlng(c) for c in cells.index])
    cells["lat"], cells["lng"] = centres[:, 0], centres[:, 1]
    cells["x"], cells["y"] = TO_BNG.transform(centres[:, 1], centres[:, 0])
    areas = [n["area"] for n in manifest["neighbourhoods"]]
    cells["area"] = [
        areas[int(i)] if i == i and i is not None and 0 <= i < len(areas) else ""
        for i in cells["neighbourhood"]
    ]
    return manifest, cells


def sample(cells: pd.DataFrame) -> list[str]:
    """Two hex cells with homes in each borough, spread by a fixed hash of the cell's name, one
    cell at the region's edge in each borough that has one, two more in the City, and five with
    no homes. The same bundle always gives the same sample."""
    order = pd.Series([pd.util.hash_array(np.array([c]))[0] for c in cells.index], cells.index)
    inside = set(cells.index)
    edge = pd.Series([len(inside & set(h3.grid_disk(c, 1))) < 7 for c in cells.index], cells.index)
    homes = cells["homes"] >= 10
    picked: list[str] = []
    for area in sorted(set(cells["area"]) - {""}):
        own = cells["area"] == area
        picked += list(order[own & homes & ~edge].sort_values().index[:2])
        picked += list(order[own & homes & edge].sort_values().index[:1])
    picked += list(order[(cells["area"] == "City of London")].sort_values().index[:4])
    picked += list(order[cells["homes"] == 0].sort_values().index[:5])
    return list(dict.fromkeys(picked))


def clean(text: object) -> str:
    """An error's words without any key or token."""
    words = str(text)
    for name in ("TFL_APP_KEY", "EPC_TOKEN"):
        value = os.environ.get(name, "")
        if value:
            words = words.replace(value, "***")
    words = re.sub(r"(app_key|Signature|X-Amz-[A-Za-z-]+|Expires|Key-Pair-Id)=[^&\s'\"]+", r"\1=***", words)
    return words[:2500]


def get(url: str, tries: int = 4, **kw) -> requests.Response:
    kw.setdefault("timeout", 180)
    headers = AGENT | kw.pop("headers", {})
    for attempt in range(tries):
        try:
            reply = requests.get(url, headers=headers, **kw)
            if reply.status_code != 429 and reply.status_code < 500:
                reply.raise_for_status()
                return reply
            why = f"HTTP {reply.status_code}"
        except (requests.ConnectionError, requests.Timeout) as error:
            why = type(error).__name__
        if attempt < tries - 1:
            time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"no answer after {tries} tries: {why}")


def save(url: str, target: Path, **kw) -> Path:
    if target.exists():
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    with get(url, stream=True, **kw) as reply, partial.open("wb") as file:
        for chunk in reply.iter_content(1 << 20):
            file.write(chunk)
    partial.replace(target)
    return target


def say(*words: object) -> None:
    print(*(clean(w) for w in words), flush=True)
    sys.stdout.flush()
