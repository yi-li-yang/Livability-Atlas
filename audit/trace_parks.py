"""Where the map's walk to a park is longer than the audit's: what stands at the audit's way in."""

import hashlib
import os
import shutil
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from scipy.spatial import KDTree

import compare as c
from atlas.datasets.world import openstreetmap
from atlas.families import green_space as family
from atlas.indicators import green_space as gs
from atlas.spatial import walking
from common import RAW

data = Path(os.environ["RUNNER_TEMP"]) / "data"
b = c.Bundle()
kept = data / "raw" / "osm" / "greater-london.osm.pbf"  # the audit's own copy of the extract
kept.parent.mkdir(parents=True, exist_ok=True)
shutil.copy(RAW / "london.osm.pbf", kept)
kept.with_name(kept.name + ".sha256").write_text(hashlib.sha256(kept.read_bytes()).hexdigest(), encoding="utf-8")
osm = openstreetmap.fetch(data, "london")
net = walking.Network.from_ways(walking.read_ways(osm))
ctx = SimpleNamespace(cells=b.ids, data_dir=data, region_id="london", network=net)
found = family._grounds(ctx)
areas = openstreetmap.read_green_areas(osm)
shut = np.array(list(areas["closed"]), dtype=bool) | areas["name"].isin(list(family.CLOSED_GROUNDS)).to_numpy()
shut = areas[shut].reset_index(drop=True)
files = sorted(RAW.glob("green-*.parquet"))
site = next(gpd.read_parquet(p) for p in files if "site" in p.name)
points = next(gpd.read_parquet(p) for p in files if "access" in p.name)
points = points[points["access_type"].str.contains("Pedestrian", na=False)]
for layer, size in (("nearest_green_space", 2), ("large_park_walk", 20)):
    parks = site[(site["function"] == "Public Park Or Garden") & (site.geometry.area >= size * 10_000)].reset_index(drop=True)
    gates = points[points["ref_to_greenspace_site"].isin(parks["id"])]
    shapes = np.asarray(parks.geometry)
    node = np.unique(shapely.STRtree(shapes).query(shapely.points(net.nodes), predicate="within")[0])
    G = np.column_stack([gates.geometry.x, gates.geometry.y])
    way_in = np.vstack([G, net.nodes[node]]); is_gate = np.arange(len(way_in)) < len(G)
    pub = b.cells[layer].to_numpy(float)
    v = net.minutes_to_nearest(way_in, b.xy)
    far = np.flatnonzero(np.isfinite(pub) & (pub > v + 2) & (pub > 1.15 * v))
    again = gs.minutes(net, found, G, b.ids, size).to_numpy()
    print(f"\n== {layer}: {len(far)} cells longer; the pipeline's own code again differs from the published value by over 1 minute in {int((np.abs(again - pub) > 1).sum())} cells")
    causes, seen = Counter(), {}
    ptree, stree, gtree = shapely.STRtree(shapes), shapely.STRtree(np.asarray(shut.geometry)), shapely.STRtree(found.pieces)
    for i, times in zip(far, net.times_within(way_in, b.xy[far], 45)):
        k = times[0][np.argmin(times[1])]
        p = shapely.points(way_in[k])
        park = ptree.nearest(p)
        name = parks["distinctive_name_1"].iloc[park] or "no name"
        inside = shapes[park]
        lost = 0.0
        hit = stree.query(inside, predicate="intersects")
        names = []
        if len(hit):
            lost = shapely.area(shapely.intersection(shapely.union_all(shapely.make_valid(np.asarray(shut.geometry)[hit])), inside)) / shapely.area(inside)
            names = [f"{shut['kind'].iloc[h]} {shut['name'].iloc[h]}" for h in hit]
        in_shut = bool(len(stree.query(shapely.buffer(p, 5), predicate="intersects")))
        near = gtree.query(shapely.buffer(p, 5), predicate="intersects")
        most = found.hectares[near].max() if len(near) else 0
        if in_shut and most < size:
            why = "closed, fee or golf land"
        elif most == 0:
            why = "no open ground there"
        elif most < size:
            why = f"the open ground there is under {size} ha"
        else:
            why = "a street point within 5 m of the edge" if not is_gate[k] else "a gate of a ground that counts"
        causes[why] += 1
        seen.setdefault((why, name), []).append((b.ids[i], round(pub[i], 1), round(v[i], 1), "gate" if is_gate[k] else "street point", f"open ground {most:.0f} ha", f"park {shapely.area(inside)/1e4:.0f} ha, {lost:.0%} shut", names[:3]))
    print(causes)
    for k, rows in sorted(seen.items(), key=lambda x: -len(x[1]))[:28]:
        print(len(rows), k, rows[0])
