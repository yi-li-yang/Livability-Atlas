"""Why a few walks differ between the map and the audit. Unlike the audit, this reads the
pipeline's own rule for a walkable way, so that the two street networks can be set side by side."""

import numpy as np
import osmium
import pandas as pd
import shapely
from scipy.sparse.csgraph import connected_components
from scipy.spatial import KDTree

import compare as c
import walk
from atlas.spatial.walking import is_walkable
from common import RAW

EXTRA = walk.NOT_FOR_WALKING


def audit_rule(t):
    foot, access = t.get("foot"), t.get("access")
    ok = foot in ("yes", "designated", "permissive", "public", "official") or (foot not in ("no", "private") and access not in ("no", "private"))
    return t["highway"] not in EXTRA and ok


class All(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.ref, self.lng, self.lat, self.way_of, self.tags, self.ids = [], [], [], [], [], []

    def way(self, w):
        if "highway" not in w.tags:
            return
        t = {k.k: k.v for k in w.tags}
        rules = (is_walkable(t), audit_rule(t))
        if not any(rules):
            return
        nodes = [(n.ref, n.lon, n.lat) for n in w.nodes if n.location.valid()]
        if len(nodes) < 2:
            return
        k = len(self.tags)
        for r, x, y in nodes:
            self.ref.append(r); self.lng.append(x); self.lat.append(y); self.way_of.append(k)
        self.tags.append({a: t[a] for a in ("highway", "foot", "access", "name", "service", "indoor", "level", "layer") if a in t} | {"rules": rules})
        self.ids.append(w.id)


class Part:
    def __init__(self, full, keep):
        way = np.array(full.way_of)
        ok = keep[way]
        for k in ("ref", "lng", "lat"):
            setattr(self, k, np.array(getattr(full, k))[ok])
        self.way_of = way[ok]


head = osmium.io.Reader(str(RAW / "london.osm.pbf")).header()
print("OpenStreetMap extract of", head.get("osmosis_replication_timestamp", "?"))
b = c.Bundle()
full = All()
full.apply_file(str(RAW / "london.osm.pbf"), locations=True)
P = np.array([t["rules"][0] for t in full.tags]); A = np.array([t["rules"][1] for t in full.tags])
odd = pd.Series([f"highway={t['highway']} foot={t.get('foot')} access={t.get('access')} pipeline={t['rules'][0]}" for t in full.tags if t["rules"][0] != t["rules"][1]])
print("ways that only one of the two rules takes:", len(odd)); print(odd.value_counts().head(25).to_string())
nets = {"pipeline": walk.Walks(Part(full, P)), "audit": walk.Walks(Part(full, A))}
high = np.array([t["highway"] for t in full.tags]); foot = np.array([t.get("foot", "") for t in full.tags])
nets["pipeline without foot=private"] = walk.Walks(Part(full, P & (foot != "private")))
nets["pipeline without elevators, platforms and the like"] = walk.Walks(Part(full, P & ~np.isin(high, list(EXTRA))))

g = c.open_schools()
for phase, col in (("primary", "primary_schools"), ("secondary", "secondary_schools")):
    q = g[g[phase]]; at = q[["x", "y"]].to_numpy(float)
    pub = b.cells[col].to_numpy(float)
    v = {k: n.nearest(at, b.xy) for k, n in nets.items()}
    off = lambda a, z: np.abs(a - z) > np.maximum(1, 0.1 * z)
    for k in v:
        print(f"{phase}: published against {k}: {int(off(pub, v[k]).sum())} cells differ")
    bad = np.flatnonzero(off(pub, v["audit"]))
    why = []
    np_, na = nets["pipeline"], nets["audit"]
    lone = {}
    for i in bad:
        (gp,), (kp,) = np_.snap(b.xy[i]); (ga,), (ka,) = na.snap(b.xy[i])
        s = KDTree(at).query(b.xy[i], k=1)[1]
        (sp,), (jp,) = np_.snap(at[s]); (sa,), (ja,) = na.snap(at[s])
        cell_moves = np.hypot(*(np_.xy[kp] - na.xy[ka])) > 1
        school_moves = np.hypot(*(np_.xy[jp] - na.xy[ja])) > 1
        why.append(("cell joins another street" if cell_moves else "") + ("school joins another street" if school_moves else "") or "same ends, another route")
        lone.setdefault((why[-1], q["EstablishmentName"].iloc[s]), []).append((b.ids[i], b.cells["area"].iloc[i], round(pub[i], 1), round(v["audit"][i], 1), "cell gap", round(gp), round(ga), "school gap", round(sp), round(sa), tuple(np_.xy[jp].round()), tuple(na.xy[ja].round()), tuple(np_.xy[kp].round()), tuple(na.xy[ka].round())))
    print(pd.Series(why).value_counts().to_string())
    for k, rows in sorted(lone.items(), key=lambda x: -len(x[1]))[:10]:
        print(" ", len(rows), k)
        for r in rows[:2]:
            print("     ", r)
    # what stands at the two street points of the commonest school
    x, y = c.TO_BNG.transform(np.array(full.lng), np.array(full.lat)); pts = KDTree(np.column_stack([x, y])); way = np.array(full.way_of)
    for k, rows in sorted(lone.items(), key=lambda x: -len(x[1]))[:4]:
        r = rows[0]
        for label, p in (("school, pipeline", r[10]), ("school, audit", r[11]), ("cell, pipeline", r[12]), ("cell, audit", r[13])):
            print("   ", k[1], "|", label, p, [(full.ids[w], full.tags[w]) for w in np.unique(way[pts.query_ball_point(p, 1.5)])][:4])

# The parks: which Ordnance Survey park the audit walks to where the map's walk is longer.
import geopandas as gpd
files = sorted(RAW.glob("green-*.parquet"))
site = next(gpd.read_parquet(p) for p in files if "site" in p.name)
points = next(gpd.read_parquet(p) for p in files if "access" in p.name)
print("site columns", list(site.columns), "access columns", list(points.columns))
ids = next(k for k in points.columns if "site" in k.lower() and "ref" in k.lower()); own = next(k for k in site.columns if k.lower() == "id")
kind = next((k for k in points.columns if "access" in k.lower() and "type" in k.lower()), None)
name = next((k for k in site.columns if "name" in k.lower() and "1" in k), None)
if kind:
    print(points[kind].value_counts().to_dict())
    points = points[points[kind].str.contains("Pedestrian", na=False)]
for layer, size in (("nearest_green_space", 2), ("large_park_walk", 20)):
    parks = site[(site["function"] == "Public Park Or Garden") & (site.geometry.area >= size * 10_000)].reset_index(drop=True)
    gates = points[points[ids].isin(parks[own])]
    shapes = np.asarray(parks.geometry)
    pub = b.cells[layer].to_numpy(float)
    for label, n in (("pipeline", nets["pipeline"]), ("audit", nets["audit"])):
        node, park = shapely.STRtree(shapes).query(shapely.points(n.xy), predicate="within")
        G = np.column_stack([gates.geometry.x, gates.geometry.y])
        for what, xy in (("gates and any street point inside", np.vstack([G, n.xy[np.unique(node)]])), ("gates alone", G), ("street points inside alone", n.xy[np.unique(node)])):
            v = n.nearest(xy, b.xy)
            far = np.isfinite(pub) & (pub > v + 2) & (pub > 1.15 * v)
            print(f"{layer}, {label} streets, {what}: {int(far.sum())} cells where the map's walk is longer")
            if label == "pipeline" and what.startswith("gates and"):
                far0, v0 = far, v
    near = shapely.STRtree(shapes)
    who = pd.Series([f"{parks[name].iloc[k] if name else ''} {parks[own].iloc[k][:8]} {parks.geometry.area.iloc[k] / 1e4:.0f} ha" for k in near.nearest(shapely.points(b.xy[far0]))])
    print("nearest OS park in a straight line:", who.value_counts().head(20).to_dict())
    where = dict(zip(parks[own], shapes))
    away = np.array([shapely.distance(q, where[r]) for q, r in zip(gates.geometry, gates[ids])])
    print("mapped gates of these parks:", len(away), "further than 5 m from their park:", int((away > 5).sum()))
    n = nets["pipeline"]
    strict = np.vstack([np.column_stack([gates.geometry.x, gates.geometry.y])[away <= 5], n.xy[np.unique(shapely.STRtree(np.asarray(shapely.buffer(shapes, -5))).query(shapely.points(n.xy), predicate="within")[0])]])
    v1 = n.nearest(strict, b.xy)
    print("with the map's own rule (gates within 5 m, street points 5 m inside):", int((np.isfinite(pub) & (pub > v1 + 2) & (pub > 1.15 * v1)).sum()), "cells where the map's walk is longer")
    print("gap, minutes:", np.percentile((pub - v0)[far0], [0, 50, 90, 100]).round(1))
