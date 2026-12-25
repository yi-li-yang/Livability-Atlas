"""Works out each published layer again from its source and compares it with the bundle.

A layer is worked out for every hex cell where that is cheap, and for the sample otherwise. A
difference beyond the tolerance is a mismatch: it says that the two calculations differ, and not
yet which one is wrong. README.md says how to read the results.
"""

import json
import re
import sys
import time
import traceback
import zipfile
from collections import defaultdict

import h3
import numpy as np
import pandas as pd
import shapely
from scipy.spatial import KDTree

import walk
from common import BOX, FROM_BNG, OUT, RAW, ROOT, TO_BNG, load_bundle, sample, say

RES = 9
AREA = {}
results: list[dict] = []
rows: list[dict] = []
notes: list[str] = []


def raw(name: str) -> pd.DataFrame:
    return pd.read_parquet(RAW / f"{name}.parquet")


def note(*words) -> None:
    notes.append(" ".join(str(w) for w in words))
    say("NOTE", *words)


class Bundle:
    def __init__(self):
        self.manifest, self.cells = load_bundle()
        self.ids = list(self.cells.index)
        self.position = {c: i for i, c in enumerate(self.ids)}
        self.sample = sample(self.cells)
        self.at = np.array([self.position[c] for c in self.sample])
        self.xy = self.cells[["x", "y"]].to_numpy()
        self.layers = {i["id"]: i for i in self.manifest["indicators"]}
        self.used = {i["id"]: set(i["datasets"]) for i in self.manifest["indicators"]}
        self.rings = {k: self._ring(k) for k in (1, 2, 3)}

    def _ring(self, k):
        """For each hex cell, the positions of the region's cells within k steps, as (row, column)."""
        from scipy.sparse import csr_matrix
        r, c = [], []
        for i, cell in enumerate(self.ids):
            for n in h3.grid_disk(cell, k):
                j = self.position.get(n)
                if j is not None:
                    r.append(i); c.append(j)
        return csr_matrix((np.ones(len(r)), (r, c)), shape=(len(self.ids),) * 2)

    def locate(self, lng, lat):
        """The position of the hex cell that holds each point, -1 where the region has none."""
        return np.array([self.position.get(h3.latlng_to_cell(a, b, RES), -1) if a == a and b == b else -1 for a, b in zip(lat, lng)])

    def near(self, k):
        """As `rings`, but with the hex cells outside the region too: their positions follow the
        region's own. A median over the homes around a cell at the edge takes in the homes across
        the border."""
        if not hasattr(self, "beyond"):
            outside = sorted({n for cell in self.ids for n in h3.grid_disk(cell, 2)} - set(self.ids))
            self.beyond = self.position | {c: len(self.ids) + i for i, c in enumerate(outside)}
        from scipy.sparse import csr_matrix
        pairs = [(i, self.beyond[n]) for i, cell in enumerate(self.ids) for n in h3.grid_disk(cell, k)]
        r, c = np.array(pairs).T
        return csr_matrix((np.ones(len(r)), (r, c)), shape=(len(self.ids), len(self.beyond)))

    def locate_near(self, lng, lat):
        self.near(1)
        return np.array([self.beyond.get(h3.latlng_to_cell(a, b, RES), -1) if a == a and b == b else -1 for a, b in zip(lat, lng)])

    def count(self, at, weights=None):
        at = np.asarray(at)
        ok = at >= 0
        return np.bincount(at[ok], weights=None if weights is None else np.asarray(weights, float)[ok], minlength=len(self.ids)).astype(float)[: len(self.ids)]


def compare(b: Bundle, layer: str, expected, how: str, *, absolute=0.0, relative=0.0, column=None, only=None, expect_missing=True, name=None, skip=None):
    """Compares a column with the audit's own values (one for each hex cell, or for the positions `only`)."""
    column = column or (b.layers[layer]["column"] if layer in b.layers else layer)
    name = name or layer
    if column not in b.cells.columns:
        results.append({"layer": name, "how": how, "compared": 0, "mismatches": 0, "status": "not in this bundle"})
        return
    where = np.arange(len(b.ids)) if only is None else np.asarray(only)
    published = pd.to_numeric(b.cells[column], errors="coerce").to_numpy(float)[where]
    expected = np.asarray(expected, float)
    if only is not None and len(expected) == len(b.ids) != len(where):
        expected = expected[where]
    if skip is not None:  # hex cells that no fair comparison can be made for
        expected = np.where(np.asarray(skip)[where], published, expected)
    both = np.isfinite(published) & np.isfinite(expected)
    gap = np.abs(published - expected)
    allowed = np.maximum(absolute, relative * np.abs(expected))
    bad = both & (gap > allowed + 1e-9)
    lost = np.isnan(published) & np.isfinite(expected)
    extra = np.isfinite(published) & np.isnan(expected)
    in_sample = np.isin(where, b.at)
    results.append({
        "layer": name, "how": how, "compared": int(both.sum()), "in sample": int((both & in_sample).sum()),
        "boroughs": int(b.cells["area"].iloc[where[both]].nunique()),
        "mismatches": int(bad.sum()), "sample mismatches": int((bad & in_sample).sum()),
        "tolerance": f"±{absolute:g}" + (f" or {relative:.0%}" if relative else ""),
        "median gap": round(float(np.median(gap[both])), 4) if both.any() else None,
        "95% gap": round(float(np.percentile(gap[both], 95)), 4) if both.any() else None,
        "median signed": round(float(np.median((published - expected)[both])), 4) if both.any() else None,
        "only source": int(lost.sum()) if expect_missing else None, "only bundle": int(extra.sum()) if expect_missing else None,
        "correlation": round(float(np.corrcoef(published[both], expected[both])[0, 1]), 4) if both.sum() > 2 and np.ptp(published[both]) > 0 and np.ptp(expected[both]) > 0 else None,
        "status": "ok" if both.any() and not bad.any() and not (expect_missing and (lost.any() or extra.any())) else ("differs" if both.any() else "nothing compared"),
    })
    worst = np.argsort(-np.where(both, gap - allowed, -np.inf))[:15]
    chosen = sorted(set(np.flatnonzero(in_sample)) | {int(i) for i in worst if bad[i]} | set(np.flatnonzero(lost)[:5]) | set(np.flatnonzero(extra)[:5]))
    for i in chosen:
        cell = b.ids[where[i]]
        rows.append({"layer": name, "cell": cell, "borough": b.cells.at[cell, "area"], "sampled": bool(in_sample[i]),
                     "homes": b.cells.at[cell, "homes"], "published": published[i], "source": expected[i], "gap": published[i] - expected[i],
                     "mismatch": bool(bad[i]) or bool(lost[i]) or bool(extra[i])})
    r = results[-1]
    say(f"{name}: {r['compared']} compared, {r['mismatches']} differ ({r['tolerance']}), median gap {r['median gap']}, 95% {r['95% gap']}, signed {r['median signed']}, only source {r['only source']}, only bundle {r['only bundle']}, r {r['correlation']}")


# ---------------------------------------------------------------- areas shared between hex cells

def polygons(b: Bundle):
    if "polys" not in AREA:
        out = []
        for c in b.ids:
            ring = np.array(h3.cell_to_boundary(c))
            x, y = TO_BNG.transform(ring[:, 1], ring[:, 0])
            out.append(shapely.Polygon(np.column_stack([x, y])))
        AREA["polys"] = np.array(out)
    return AREA["polys"]


def geo(name: str):
    import geopandas as gpd
    return gpd.read_file(RAW / f"{name}.geojson").set_crs("EPSG:27700", allow_override=True)


def shares(b: Bundle, key: str):
    """How much of each output area (or LSOA) lies in each hex cell, by area: a sparse matrix
    hex cell by area, and the areas' codes."""
    if key in AREA:
        return AREA[key]
    from scipy.sparse import csr_matrix
    oa = geo("oa")
    if key == "LSOA21CD":
        oa = oa[["LSOA21CD", "geometry"]].dissolve(by="LSOA21CD", as_index=False)
    shapes = shapely.make_valid(np.asarray(oa.geometry))
    polys = polygons(b)
    tree = shapely.STRtree(polys)
    a, c = tree.query(shapes, predicate="intersects")
    part = shapely.area(shapely.intersection(shapes[a], polys[c])) / shapely.area(shapes[a])
    AREA[key] = csr_matrix((part, (c, a)), shape=(len(b.ids), len(shapes))), oa[key].to_numpy()
    return AREA[key]


def people(b: Bundle):
    m, codes = shares(b, "OA21CD")
    t = raw("ts001")
    total = next(c for c in t.columns if "Total" in c)
    residents = t.set_index("geography code")[total].reindex(codes).fillna(0).to_numpy(float)
    return m @ residents


def jobs(b: Bundle, letter="total"):
    m, codes = shares(b, "LSOA21CD")
    t = raw(f"bres-{letter}").dropna(subset=["OBS_VALUE"])
    return m @ t.groupby("GEOGRAPHY_CODE")["OBS_VALUE"].sum().reindex(codes).fillna(0).to_numpy(float)


def pooled_rate(b, events, base, years=1.0, floor=3000.0):
    ring = b.rings[2]
    overall = events.sum() / base.sum()
    return 1000.0 * (ring @ events + floor * overall) / (ring @ base + floor) / years


# ---------------------------------------------------------------- the layers

def service_level(b):
    g = raw("ptal")
    lng, lat = FROM_BNG.transform(g["x"].to_numpy(), g["y"].to_numpy())
    order = ["0", "1a", "1b", "2", "3", "4", "5", "6a", "6b"]
    at = b.locate(lng, lat)
    tally = np.zeros((len(b.ids), 9))
    band = g["band"].map(order.index).to_numpy()
    np.add.at(tally, (at[at >= 0], band[at >= 0]), 1)
    expected = np.where(tally.sum(1) > 0, tally.argmax(1), np.nan)  # argmax takes the lower on a tie
    b.cells["_ptal"] = [order.index(str(v)) if v is not None and v == v else np.nan for v in b.cells["service_level"]]
    compare(b, "service-level", expected, "TfL's 100 m grid, the commonest band", column="_ptal")


def crime(b):
    p = raw("police")
    residents, work = people(b), jobs(b)
    p["at"] = b.locate(p["lng"], p["lat"])
    months = sorted(p["month"].unique())
    say("months", months[-1], "back to", months[0], p.groupby("force").size().to_dict())
    kinds = {"burglary": (["Burglary"], False), "violence-and-sexual-offences": (["Violence and sexual offences"], True),
             "robbery-and-theft-from-the-person": (["Robbery", "Theft from the person"], True), "vehicle-crime": (["Vehicle crime"], False),
             "anti-social-behaviour": (["Anti-social behaviour"], True)}
    best = None
    for end in (months[-1], months[-2], months[-3]):
        window = months[: months.index(end) + 1][-12:]
        q = p[p["month"].isin(window) & (p["force"] != "btp")]
        e = pooled_rate(b, b.count(q.loc[q["kind"] == "Burglary", "at"]), residents)
        gap = np.nanmedian(np.abs(e - b.cells["burglary"].to_numpy(float)))
        say("window ending", end, "median gap in burglary", gap)
        if best is None or gap < best[0]:
            best = (gap, window)
    window = best[1]
    note(f"Crime: the bundle fits the 12 months to {window[-1]}; police.uk now has data to {months[-1]}.")
    q = p[p["month"].isin(window)]
    for layer, (names, with_work) in kinds.items():
        base = residents + work if with_work else residents
        two = q[q["kind"].isin(names) & (q["force"] != "btp")]
        compare(b, layer, pooled_rate(b, b.count(two["at"]), base), f"police.uk, Met and City, 12 months to {window[-1]}", absolute=0.05, relative=0.02)
        if with_work and "jobs moved" in AREA:
            again = pooled_rate(b, b.count(two["at"]), residents + AREA["jobs moved"])
            note(f"{layer}: with the bundle's own jobs, {int((np.abs(again - b.cells[b.layers[layer]['column']].to_numpy(float)) > np.maximum(0.05, 0.02 * again)).sum())} hex cells differ.")
        rail = q[q["kind"].isin(names) & (q["force"] == "btp") & (q["at"] >= 0)]
        inside = int((two["at"] >= 0).sum())
        note(f"{layer}: British Transport Police records in London's hex cells, which the bundle does not count: {len(rail):,} beside {inside:,} ({len(rail) / max(inside, 1):.1%}).")


def collisions(b):
    f = pd.concat([raw(f"collisions-{y}") for y in (2022, 2023, 2024)])
    f = f[pd.to_numeric(f["collision_severity"]).isin([1, 2])]
    at = b.locate(pd.to_numeric(f["longitude"], errors="coerce"), pd.to_numeric(f["latitude"], errors="coerce"))
    compare(b, "road-collisions", pooled_rate(b, b.count(at), people(b) + jobs(b), 3.0), "STATS19 2022-2024, fatal and serious", absolute=0.005, relative=0.02)
    if "jobs moved" in AREA:
        again = pooled_rate(b, b.count(at), people(b) + AREA["jobs moved"], 3.0)
        note(f"road-collisions: with the bundle's own jobs, {int((np.abs(again - b.cells['road_collisions'].to_numpy(float)) > np.maximum(0.005, 0.02 * again)).sum())} hex cells differ.")


def census(b):
    m, codes = shares(b, "OA21CD")
    km2 = np.array([h3.cell_area(c, "km^2") for c in b.ids])
    residents = people(b)
    ring = b.rings[2]
    count = np.asarray(ring.sum(1)).ravel()
    compare(b, "density", (ring @ (residents / km2)) / count, "Census TS001 by output area, mean over two steps", absolute=5, relative=0.01)

    def table(name):
        t = raw(name).set_index("geography code").reindex(codes)
        t.columns = [re.sub(r";.*$", "", c).strip() for c in t.columns]
        return t.select_dtypes("number").fillna(0)

    def slug(text):
        return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")

    t = table("ts021")
    detail = [c for c in t.columns if c.count(":") == 2 and "Total" not in c]  # not the row of all residents
    note("Ethnic groups in the table:", len(detail))
    counts = {c: m @ t[c].to_numpy(float) for c in detail}
    total = sum(counts.values())
    with np.errstate(invalid="ignore", divide="ignore"):
        simpson = 1 - sum((v / total) ** 2 for v in counts.values())
    compare(b, "diversity", np.where(total >= 1, simpson, np.nan), "Census TS021, 1 - sum of squared shares", absolute=0.002)
    expected = {f"your_community__ethnic_{slug(c.split(':')[-1])}": (v, total) for c, v in counts.items()}
    r = table("ts030")
    religions = [c for c in r.columns if ":" in c and "Total" not in c]
    rtotal = m @ r[next(c for c in r.columns if "Total" in c)].to_numpy(float)
    expected |= {f"your_community__religion_{slug(c.split(':')[-1])}": (m @ r[c].to_numpy(float), rtotal) for c in religions}
    born = table("ts004")
    btotal = m @ born[next(c for c in born.columns if "Total" in c)].to_numpy(float)
    expected |= {f"your_community__born_{slug(' '.join(c.split(':')[1:]))}": (m @ born[c].to_numpy(float), btotal) for c in born.columns if "Total" not in c}
    expected |= {f"your_community__born_{slug(c.split(':')[-1])}": (m @ born[c].to_numpy(float), btotal) for c in born.columns if "Total" not in c}
    age = table("ts007a")
    five = [c for c in age.columns if re.search(r"\d", c) and "Total" not in c]
    def low(c):
        return int(re.search(r"\d+", c).group()) if "under" not in c.lower() else 0
    atotal = m @ age[next(c for c in age.columns if "Total" in c)].to_numpy(float)
    for name, (a, z) in {"children_under_15": (0, 15), "aged_15_to_24": (15, 25), "aged_25_to_34": (25, 35), "aged_35_to_49": (35, 50), "aged_50_to_64": (50, 65), "aged_65_and_over": (65, 200)}.items():
        expected[f"your_community__age_{name}"] = (sum(m @ age[c].to_numpy(float) for c in five if a <= low(c) < z), atotal)
    published = [c for c in b.cells.columns if c.startswith("your_community__")]
    missing = [c for c in published if c not in expected]
    if missing:
        note("Community groups the audit could not name in the census tables:", ", ".join(missing), "| table columns:", ", ".join(list(born.columns)))
    for c in published:
        if c in expected:
            v, tot = expected[c]
            with np.errstate(invalid="ignore", divide="ignore"):
                compare(b, "your-community", np.where(tot >= 1, 100 * v / tot, np.nan), "Census topic summaries by output area", absolute=0.2, column=c, name=f"your-community: {c[16:]}")
    move = table("ts019")
    same = next(c for c in move.columns if "same as" in c.lower())
    mtotal = m @ move[next(c for c in move.columns if "Total" in c)].to_numpy(float)
    stay = m @ move[same].to_numpy(float)
    options = {k: 100 * (stay if k == 0 else b.rings[k] @ stay) / np.maximum(mtotal if k == 0 else b.rings[k] @ mtotal, 1e-9) for k in (0, 1, 2)}
    if "residents_stay" in b.cells:
        published = b.cells["residents_stay"].to_numpy(float)
        k = min(options, key=lambda k: np.nanmedian(np.abs(options[k] - published)))
        note(f"residents-stay: the bundle fits a pool of {k} steps (the method says only 'in and around').")
        compare(b, "residents-stay", options[k], f"Census TS019, pooled over {k} steps", absolute=0.3)


def work(b):
    km2 = np.array([h3.cell_area(c, "km^2") for c in b.ids])
    ring = b.rings[2]
    count = np.asarray(ring.sum(1)).ravel()
    compare(b, "job-density", (ring @ (jobs(b) / km2)) / count, "Nomis BRES 2024 by LSOA, mean over two steps", absolute=5, relative=0.02)
    revised(b)
    for c in [c for c in b.cells.columns if c.startswith("your_industry__")]:
        letter = c[-1].upper()
        compare(b, "your-industry", (ring @ (jobs(b, letter) / km2)) / count, "Nomis BRES 2024 by LSOA and section", absolute=5, relative=0.02, column=c, name=f"your-industry: {letter}")


def revised(b):
    """The areas whose number of jobs the bundle and today's file do not share, found from the
    bundle's job density alone: the few areas that explain the gaps, one after the other, the best
    first. If they explain every gap, the two calculations are the same and the file has changed."""
    if (RAW / "bres-date.json").exists():
        note("Nomis on the jobs table:", (RAW / "bres-date.json").read_text()[:700])
    m, codes = shares(b, "LSOA21CD")
    ring = b.rings[2]
    km2 = np.array([h3.cell_area(c, "km^2") for c in b.ids])
    published = pd.to_numeric(b.cells["job_density"], errors="coerce").to_numpy(float)
    area = ring @ km2
    base = jobs(b)
    gap = np.nan_to_num(published * area - ring @ base)
    a = (ring @ m).tocsc()
    size = np.sqrt(np.asarray(a.multiply(a).sum(0)).ravel())
    t = raw("bres-total").groupby("GEOGRAPHY_CODE")["OBS_VALUE"].sum()
    names = dict(zip(codes, codes))
    chosen: list[int] = []
    left = gap.copy()
    for _ in range(60):
        if np.abs(left).max() < 60:
            break
        score = np.abs(a.T @ left) / np.maximum(size, 1e-9)
        score[chosen] = 0
        chosen.append(int(score.argmax()))
        part = a[:, chosen].toarray()
        found, *_ = np.linalg.lstsq(part, gap, rcond=None)
        left = gap - part @ found
    if chosen:
        out = sorted(zip(chosen, found), key=lambda q: -abs(q[1]))
        out = [q for q in out if abs(q[1]) > 12]
        note(f"Jobs: {len(out)} areas explain the gaps in job density, with {np.abs(left / area).max():.1f} a km2 left at most; "
             + "; ".join(f"{names[codes[k]]} {d:+.0f} jobs in the bundle beside {t.get(codes[k], 0):.0f} today" for k, d in out[:40]))
        AREA["jobs moved"] = base + m[:, [k for k, _ in out]] @ np.array([d for _, d in out])
        dens = (ring @ AREA["jobs moved"]) / area
        note(f"Jobs: with those areas' figures put back, {int((np.abs(dens - published) > np.maximum(5, 0.02 * dens)).sum())} hex cells differ in job density.")


def broadband(b):
    m, codes = shares(b, "OA21CD")
    f = raw("ofcom-fixed").set_index("output_area").reindex(codes).fillna(0)
    homes, giga = m @ f.iloc[:, 0].to_numpy(float), m @ f.iloc[:, 1].to_numpy(float)
    compare(b, "gigabit-broadband", np.where(homes >= 0.5, 100 * giga / np.maximum(homes, 1e-9), np.nan), "Ofcom Connected Nations, output areas by homes", absolute=0.5)


def borough_codes(b):
    if "lad" not in AREA:
        lads = geo("lads")
        lads = lads[lads["LAD25CD"].str.startswith("E09")]
        owner = np.full(len(b.ids), None, dtype=object)
        for code, shape in zip(lads["LAD25CD"], lads.geometry):
            owner[shapely.contains_xy(shape, b.xy[:, 0], b.xy[:, 1])] = code
        AREA["lad"] = owner
        AREA["lad names"] = dict(zip(lads["LAD25CD"], lads["LAD25NM"]))
        note(f"Hex cells whose centre is in no borough by the ONS boundary: {sum(o is None for o in owner)}.")
    return AREA["lad"]


def on_the_border(b, name, metres=2.0):
    """Which hex cells' centres are on the border of two areas, where the outlines' rounding decides."""
    edges = shapely.union_all(shapely.boundary(np.asarray(geo(name).geometry)))
    return shapely.distance(shapely.points(b.xy), edges) <= metres


def by_borough(b):
    owner = borough_codes(b)
    edge = on_the_border(b, "lads")
    note(f"Hex cells within 2 m of a borough's border, left out of the layers by borough: {[(b.ids[i], b.cells['area'].iloc[i]) for i in np.flatnonzero(edge)]}")

    look = lambda d: np.array([d.get(o, np.nan) for o in owner], float)
    f = raw("ofcom-mobile")
    compare(b, "5g-coverage", look(dict(zip(f["laua"], f["5G_high_confidence_prem_out_4"].fillna(0)))), "Ofcom mobile, premises outdoors, all four networks", absolute=0.01, skip=edge)

    w = pd.read_csv(RAW / "wellbeing.csv", dtype=str, keep_default_na=False)
    say("wellbeing", list(w.columns), w.iloc[0].to_dict())
    geoc = next(c for c in w.columns if c.lower() in ("administrative-geography", "geography_code"))
    q = w[(w["MeasureOfWellbeing"].str.lower() == "life satisfaction") & w["Estimate"].str.lower().str.contains("mean")]
    value = next(c for c in w.columns if c.startswith("v4"))
    years = sorted(q["yyyy-yy"].unique())[-3:]
    q = q[q["yyyy-yy"].isin(years)].assign(v=pd.to_numeric(q[value], errors="coerce"))
    say("wellbeing years", years)
    compare(b, "life-satisfaction", look(q.groupby(geoc)["v"].mean().to_dict()), f"ONS well-being, mean of {years}", absolute=0.006, skip=edge)

    tax = band_d()
    note("Council tax: sheets and Band D columns read:", str({k: v[1] for k, v in tax.items()})[:600])
    published = b.cells["council_tax"].to_numpy(float)
    options = {k: look(v[0]) for k, v in tax.items()}
    k = min(options, key=lambda k: np.nanmedian(np.abs(options[k] - published)) if np.isfinite(options[k]).any() else np.inf)
    compare(b, "council-tax", options[k], f"MHCLG council tax levels, sheet and column {k}", absolute=0.51, skip=edge)


def ods_sheets(path):
    """The rows of each sheet of an OpenDocument spreadsheet, as text or numbers."""
    import xml.etree.ElementTree as ET
    ns = {"t": "urn:oasis:names:tc:opendocument:xmlns:table:1.0", "o": "urn:oasis:names:tc:opendocument:xmlns:office:1.0", "x": "urn:oasis:names:tc:opendocument:xmlns:text:1.0"}
    T, O = "{%s}" % ns["t"], "{%s}" % ns["o"]
    root = ET.fromstring(zipfile.ZipFile(path).read("content.xml"))
    for sheet in root.iter(T + "table"):
        out = []
        for row in sheet.iter(T + "table-row"):
            cells = []
            for cell in row:
                if not cell.tag.endswith("table-cell"):
                    continue
                n = int(cell.get(T + "number-columns-repeated", 1))
                v = cell.get(O + "value")
                v = float(v) if v is not None else "".join(cell.itertext()).strip()
                cells += [v] * min(n, 60)
            if any(c != "" for c in cells):
                out.append(cells)
        yield sheet.get(T + "name"), out


def band_d():
    found = {}
    for name, table in ods_sheets(RAW / "council-tax.ods"):
        london = [r for r in table if any(isinstance(c, str) and re.fullmatch(r"E09\d{6}", c) for c in r)]
        if len(london) < 30:
            continue
        head = next((r for r in table if any("code" in str(c).lower() for c in r)), [])
        code_at = next(i for i, c in enumerate(london[0]) if isinstance(c, str) and re.fullmatch(r"E09\d{6}", c))
        for i in range(code_at + 1, max(map(len, london))):
            v = {r[code_at]: r[i] for r in london if i < len(r) and isinstance(r[i], float)}
            if len(v) >= 32 and 500 < np.median(list(v.values())) < 5000:
                found[f"{name} / {i}"] = (v, str(head[i])[:80] if i < len(head) else "")
    return found


def life_expectancy(b):
    from openpyxl import load_workbook
    book = load_workbook(RAW / "hsle.xlsx", read_only=True, data_only=True)
    head, values = None, defaultdict(list)
    for r in book["2"].iter_rows(values_only=True):
        if head is None:
            if r and r[0] == "Period":
                head = list(r)
            continue
        d = dict(zip(head, r))
        if d.get("Area type") == "MSOA" and isinstance(d.get("HLE"), (int, float)):
            values[d["Area code"]].append((d.get("Sex"), d["HLE"], d.get("Period")))
    m = geo("msoa")
    owner = np.full(len(b.ids), None, dtype=object)
    tree = shapely.STRtree(np.asarray(m.geometry))
    p, a = tree.query(shapely.points(b.xy), predicate="within")
    owner[p] = m["MSOA21CD"].to_numpy()[a]
    note("Healthy life expectancy: sexes and periods in the sheet:", {(s, q) for v in values.values() for s, _, q in v})
    compare(b, "life-expectancy", [np.mean([x[1] for x in values[o]]) if o in values else np.nan for o in owner], "ONS HLE at birth by MSOA, mean of the sexes", absolute=0.01)


def turnout(b):
    from pypdf import PdfReader
    import geopandas  # noqa: F401
    text = [p.extract_text(extraction_mode="layout") for p in PdfReader(RAW / "elections.pdf").pages]
    start = next(i for i, t in enumerate(text) if "Turnout Summary Tables" in t and i > 5)
    wards = geo("wards")
    norm = lambda s: re.sub(r"[^a-z]+", "", re.sub(r"\bst\.?\s", "saint ", s.lower().replace("&", " and ").replace("’", "").replace("'", "")))
    boroughs = {norm(n): n for n in wards["LAD22NM"].unique()}
    borough, table = None, []
    pattern = re.compile(r"^\s*(\S.*?)\s{2,}([123])\s+([\d,]+)\s+([\d,]+)\s+([\d.]+)%\s+([\d,]+)\s+([\d,]+)")
    number = lambda v: int(v.replace(",", ""))
    for page in text[start:]:
        open_row = False
        for ln in page.splitlines():
            f = pattern.match(ln)
            if norm(ln) in boroughs and not re.search(r"\d", ln):  # not a page's number beside a name
                borough, open_row = boroughs[norm(ln)], False
            elif f and borough:
                table.append([borough, f.group(1).strip(), *(number(f.group(k)) for k in (3, 4, 6, 7)), float(f.group(5))])
                open_row = True
            else:
                if open_row and ln.strip() and not re.search(r"\d", ln):  # the end of a long name
                    table[-1][1] += " " + ln.strip()
                open_row = False
    t = pd.DataFrame(table, columns=["borough", "ward", "electors", "ballots", "polling", "post", "said"])
    t["share"] = 100 * t["ballots"] / t["electors"]
    note("Turnout: the report's names in Havering:", sorted(t.loc[t["borough"] == "Havering", "ward"]))
    note("Turnout: lines near Upminster:", [ln.strip() for page in text[start:] for ln in page.splitlines() if "pminster" in ln][:4])
    off = t[(t["share"] - t["said"]).abs() > 0.1]
    note(f"Turnout: {len(t)} rows; the report's own percentage is another than ballots over electors in {len(off)}: {off[['borough', 'ward', 'share', 'said']].head(8).to_dict('records')}")
    twice = t.duplicated(["borough", "ballots", "polling", "post"], keep=False)
    note("Turnout: wards of one borough with the same counts, left out as the method says:", t.loc[twice, ["borough", "ward", "electors", "ballots", "said"]].to_dict("records"))
    t = t[~twice]
    got = {(b_, norm(w)): v for b_, w, v in zip(t["borough"], t["ward"], t["share"])}
    owner = np.full(len(b.ids), -1)
    tree = shapely.STRtree(np.asarray(wards.geometry))
    p, a = tree.query(shapely.points(b.xy), predicate="within")
    owner[p] = a
    keys = [(bo, norm(w)) for bo, w in zip(wards["LAD22NM"], wards["WD22NM"])]
    expected = np.array([got.get(keys[o], np.nan) if o >= 0 else np.nan for o in owner])
    edge = on_the_border(b, "wards", 0.5)
    note(f"Turnout: {int(edge.sum())} hex cells whose centre is within half a metre of a ward's border are not compared.")
    unmatched = sorted({keys[o] for o in set(owner) if o >= 0 and keys[o] not in got and keys[o][0] != "City of London"})
    note(f"Turnout: {len(got)} ward names read; wards on the map with no row found: {unmatched[:12]}")
    compare(b, "election-turnout", expected, "GLA report 2022, ballots over electorate, by ward", absolute=0.01, skip=edge)


def cover(b, tables, reach=None):
    """The share of trees and of water in each hex cell, from grids of the land cover's classes
    (data, latitude and longitude of the rows and columns). A pixel is the nearest hex cell's, and
    the hex cells just outside the region take their own. With a `reach` (degrees) there are only
    the region's, as in the pipeline: one at the edge then takes pixels a little beyond it."""
    centres = b.cells[["lat", "lng"]].to_numpy()
    if reach is None:
        b.near(1)
        centres = np.array([h3.cell_to_latlng(c) for c in b.beyond])
    shrink = np.cos(np.radians(centres[:, 0].mean()))
    tree = KDTree(np.column_stack([centres[:, 0], centres[:, 1] * shrink]))
    size = len(centres)
    n, trees, water = (np.zeros(size) for _ in range(3))
    for data, lat, lng in tables:
        for i in range(0, len(lat), 200):
            gy, gx = np.meshgrid(lat[i:i + 200], lng, indexing="ij")
            d, at = tree.query(np.column_stack([gy.ravel(), gx.ravel() * shrink]), distance_upper_bound=reach or 0.0021, workers=-1)
            ok = at < size
            v = data[i:i + 200].ravel()
            n += np.bincount(at[ok], minlength=size)
            trees += np.bincount(at[ok], weights=v[ok] == 10, minlength=size)
            water += np.bincount(at[ok], weights=v[ok] == 80, minlength=size)
    return tuple((100 * x / np.maximum(n, 1))[: len(b.ids)] for x in (trees, water))


def landcover(b):
    if (RAW / "worldcover-date.json").exists():
        note("ESA WorldCover's files on the server:", (RAW / "worldcover-date.json").read_text())
    whole, third, small = [], [], []
    for tile in ("N51W003", "N51E000"):
        z = np.load(RAW / f"worldcover-{tile}.npz")
        data, step = z["data"], float(z["step"])
        lat, lng = float(z["north"]) - (np.arange(data.shape[0]) + 0.5) * step, float(z["west"]) + (np.arange(data.shape[1]) + 0.5) * step
        whole.append((data, lat, lng))
        third.append((data[1::3, 1::3], lat[1::3], lng[1::3]))
        z = np.load(RAW / f"worldcover-third-{tile}.npz")
        small.append((z["data"], float(z["north"]) - (np.arange(z["data"].shape[0]) + 0.5) * float(z["step_y"]), float(z["west"]) + (np.arange(z["data"].shape[1]) + 0.5) * float(z["step_x"])))
    full, every, asked = cover(b, whole), cover(b, third), cover(b, small, h3.average_hexagon_edge_length(RES, unit="m") / 111_320.0)
    for layer, k, j in (("tree-canopy", 1, 0), ("water-nearby", 3, 1)):
        ring = b.rings[k]
        pool = lambda v: (ring @ v) / np.asarray(ring.sum(1)).ravel()
        true, plain, again = pool(full[j]), pool(every[j]), pool(asked[j])
        compare(b, layer, true, f"ESA WorldCover 2021, every pixel, {k} steps", absolute=1.0)
        pub = b.cells[b.layers[layer]["column"]].to_numpy(float)
        off = lambda v, w: f"mean {np.mean(v - w):+.3f}, mean absolute {np.abs(v - w).mean():.3f}, over 1 point {int((np.abs(v - w) > 1).sum()):,}, over 2 {int((np.abs(v - w) > 2).sum()):,}, over 3 {int((np.abs(v - w) > 3).sum()):,}, largest {np.abs(v - w).max():.2f}"
        note(f"{layer}: published less every pixel: {off(pub, true)}.")
        note(f"{layer}: one pixel in three of the map itself, less every pixel: {off(plain, true)}.")
        note(f"{layer}: published less the pipeline's own request, made again: {off(pub, again)}; the same to 0.01 in {int((np.abs(pub - again) < 0.01).sum()):,}, to 0.1 in {int((np.abs(pub - again) < 0.1).sum()):,}.")
        off_ = np.flatnonzero(np.abs(pub - again) > 1)
        if len(off_):
            from scipy.sparse.linalg import lsqr
            one = lsqr(ring, (pub - again) * np.asarray(ring.sum(1)).ravel(), iter_lim=3000)[0]
            worst = np.argsort(-np.abs(one))[:14]
            place = b.cells[["lat", "lng"]].to_numpy()
            note(f"{layer}: where the request made again does not give the published share: longitude {np.percentile(place[off_, 1], [0, 5, 50, 95, 100]).round(3).tolist()}, latitude {np.percentile(place[off_, 0], [0, 50, 100]).round(3).tolist()}; hex cells' own shares that would explain it (published less again):", [(b.ids[i], place[i].round(4).tolist(), round(float(one[i]), 1), f"again {asked[j][i]:.1f}, every pixel {full[j][i]:.1f}") for i in worst])
        cut = [(a, z_) for a, z_ in ((0, 5), (5, 10), (10, 20), (20, 30), (30, 50), (50, 101)) if ((true >= a) & (true < z_)).any()]
        note(f"{layer}: published less every pixel, by the true share:", {f"{a}-{z_}%": f"{(pub - true)[(true >= a) & (true < z_)].mean():+.2f} ({int(((true >= a) & (true < z_)).sum())} cells)" for a, z_ in cut})


def noise(b):
    import rasterio
    cp = raw("codepoint")
    cp = cp[cp["quality"] < 90]
    lng, lat = FROM_BNG.transform(cp["x"].to_numpy(float), cp["y"].to_numpy(float))
    at = b.locate(lng, lat)
    polys = polygons(b)
    for kind, layer in (("road", "road-noise"), ("rail", "rail-noise"), ("aircraft", "aircraft-noise")):
        tiles = [rasterio.open(p) for p in sorted((RAW / "noise").glob(f"**/{kind}-*.tif"))]
        def level(x, y):
            out = np.full(len(x), 40.0)
            for t in tiles:
                bb = t.bounds
                ok = (x >= bb.left) & (x < bb.right) & (y > bb.bottom) & (y <= bb.top)
                if ok.any():
                    a = t.read(1).astype(float)
                    r, c = np.floor((bb.top - y[ok]) / t.res[1]).astype(int), np.floor((x[ok] - bb.left) / t.res[0]).astype(int)
                    v = a[np.clip(r, 0, a.shape[0] - 1), np.clip(c, 0, a.shape[1] - 1)]
                    out[ok] = np.where(np.isfinite(v) & (v >= 40) & (v < 200), v, 40.0)
            return out
        v = level(cp["x"].to_numpy(float), cp["y"].to_numpy(float))
        n, s = b.count(at), b.count(at, v)
        expected = np.where(n > 0, s / np.maximum(n, 1), np.nan)
        compare(b, layer, expected, "Defra Round 4 grid at the postcodes' centres", absolute=0.05, only=np.flatnonzero(n > 0))
        empty = np.flatnonzero(n == 0)
        pick = empty[:: max(1, len(empty) // 300)]
        e = []
        for i in pick:
            x0, y0, x1, y1 = polys[i].bounds
            gx, gy = np.meshgrid(np.arange(x0 // 10 * 10 + 5, x1, 10), np.arange(y0 // 10 * 10 + 5, y1, 10))
            ok = shapely.contains_xy(polys[i], gx.ravel(), gy.ravel())
            e.append((gx.ravel()[ok], gy.ravel()[ok]))
        flat = level(np.concatenate([a for a, _ in e]), np.concatenate([c for _, c in e]))
        cut = np.cumsum([len(a) for a, _ in e])[:-1]
        compare(b, layer, [p.mean() for p in np.split(flat, cut)], "Defra Round 4 grid, mean over the hex cell (no postcode in it)", absolute=1.0, only=pick, name=f"{layer} (cells with no address)")


def flood(b):
    """The share at risk from the map drawn at its own 2 m a pixel, and beside it the product's
    method again (49 points of a map at 10 m a pixel), to tell the source from the method."""
    z = np.load(RAW / "flood-fine.npz")
    polys = polygons(b)
    bands = {"high": (85, 91, 157), "medium": (154, 159, 222), "low": (195, 224, 255), "very low": (200, 247, 255)}

    def classes(img):
        img = img.astype(int)
        out = np.full(img.shape[:2], -1)  # an outline or a soft edge: no band
        out[img[..., 3] == 0] = 0
        for i, colour in enumerate(bands.values()):
            out[(np.abs(img[..., :3] - colour).max(-1) <= 3) & (img[..., 3] == 255)] = 4 - i
        return out

    for layer, kind in (("river-and-sea-flooding", "rofrs_4band"), ("surface-water-flooding", "rofsw")):
        fine, again, lost, blind, spots = [], [], [], [], []
        for i in b.at:
            x, y, step = z[f"{b.ids[i]}|{kind}|2|box"]
            c = classes(z[f"{b.ids[i]}|{kind}|2"])
            gx, gy = np.meshgrid(x + (np.arange(c.shape[1]) + 0.5) * step, y - (np.arange(c.shape[0]) + 0.5) * step)
            v = c.ravel()[shapely.contains_xy(polys[i], gx.ravel(), gy.ravel())]
            blind.append((v < 0).mean())
            fine.append(100 * (v >= 3).sum() / max((v >= 0).sum(), 1))
            q = np.array([h3.cell_to_latlng(k) for k in h3.cell_to_children(b.ids[i], RES + 2)])
            px, py = TO_BNG.transform(q[:, 1], q[:, 0])
            col, row = np.floor((px - x) / step).astype(int), np.floor((y - py) / step).astype(int)
            v = c[np.clip(row, 0, c.shape[0] - 1), np.clip(col, 0, c.shape[1] - 1)]
            spots.append(100 * (v >= 3).sum() / max((v >= 0).sum(), 1))
            x, y, step = z[f"{b.ids[i]}|{kind}|10|box"]
            c = classes(z[f"{b.ids[i]}|{kind}|10"])
            col, row = np.floor((px - x) / step).astype(int), np.floor((y - py) / step).astype(int)
            v = c[np.clip(row, 0, c.shape[0] - 1), np.clip(col, 0, c.shape[1] - 1)]
            lost.append((v < 0).mean())
            again.append(100 * (v >= 3).sum() / max((v >= 0).sum(), 1))
        fine, again, lost, blind, spots = (np.array(v) for v in (fine, again, lost, blind, spots))
        pub = b.cells[b.layers[layer]["column"]].to_numpy(float)[b.at]
        compare(b, layer, fine, "Environment Agency map at 2 m a pixel, medium and high bands", absolute=5.0, only=b.at)
        gap = pub - fine
        note(f"{layer}: the product's method again gives the published share within 1 point in {int((np.abs(again - pub) <= 1).sum())} of {len(pub)}; pixels of no band at 2 m {blind.mean():.1%} (most {blind.max():.0%}), points of no band at 10 m {lost.mean():.1%} (most {lost.max():.0%}).")
        note(f"{layer}: published less the 2 m map: mean {gap.mean():+.2f}, mean absolute {np.abs(gap).mean():.2f}, over 5 points {int((np.abs(gap) > 5).sum())}, over 10 {int((np.abs(gap) > 10).sum())}; where the 2 m map has 2% or more: published 0 in {int(((pub == 0) & (fine >= 2)).sum())} of {int((fine >= 2).sum())}; means {pub.mean():.2f} published, {fine.mean():.2f} at 2 m.")
        note(f"{layer}: the same 49 points on the 2 m map, less the whole 2 m map: mean {(spots - fine).mean():+.2f}, mean absolute {np.abs(spots - fine).mean():.2f}, over 5 points {int((np.abs(spots - fine) > 5).sum())}, 0 in {int(((spots == 0) & (fine >= 2)).sum())} of the {int((fine >= 2).sum())}.")
        for k in np.argsort(-np.abs(gap))[:8]:
            note(f"{layer} {b.ids[b.at[k]]} {b.cells['area'].iloc[b.at[k]]}: published {pub[k]:.1f}, the method again {again[k]:.1f} ({lost[k]:.0%} of points of no band), the 2 m map {fine[k]:.1f} ({blind[k]:.0%} of no band)")


# ---------------------------------------------------------------- walks

def network(b):
    if "net" not in AREA:
        start = time.time()
        reader = walk.Reader()
        reader.apply_file(str(RAW / "london.osm.pbf"), locations=True)
        AREA["osm"] = pd.DataFrame(reader.places, columns=["key", "value", "lng", "lat", "name", "extra"])
        o = AREA["osm"]
        o["x"], o["y"] = TO_BNG.transform(o["lng"].to_numpy(), o["lat"].to_numpy())
        AREA["tracks"] = np.array(reader.tracks)
        AREA["net"] = walk.Walks(reader)
        AREA["reach"] = {}
        say(f"network: {len(AREA['net'].xy):,} nodes in {time.time() - start:.0f}s")
    return AREA["net"]


def around(b, i, limit=2000.0):
    net = network(b)
    if i not in AREA["reach"]:
        full = net.around(b.xy[i], limit)
        near = np.flatnonzero(np.isfinite(full))
        AREA["reach"][i] = (near, full[near])
    return AREA["reach"][i]


def metres_to(b, places):
    """For each sampled hex cell, the metres on foot to each place (infinite beyond 2 km)."""
    net = network(b)
    gap, node = net.snap(places)
    out = np.full((len(b.at), len(gap)), np.inf)
    for k, i in enumerate(b.at):
        near, d = around(b, i)
        j = np.clip(np.searchsorted(near, node), 0, len(near) - 1)
        hit = near[j] == node
        out[k, hit] = d[j[hit]] + gap[hit]
    return out


def overture():
    o = raw("overture")
    o = o[o["status"].fillna("open") != "permanently_closed"].copy()
    o["x"], o["y"] = TO_BNG.transform(o["lng"].to_numpy(), o["lat"].to_numpy())
    return o


def nearest_layer(b, layer, xy, how, column=None, name=None, absolute=1.0, relative=0.10):
    v = network(b).nearest(np.asarray(xy, float), b.xy)
    compare(b, layer, v, how, absolute=absolute, relative=relative, column=column, name=name)
    return v


def rail_stops():
    s = raw("tfl-stops")
    lines = raw("tfl-lines")
    s = s[s["line"].isin(lines["line"])].copy()
    s["x"], s["y"] = TO_BNG.transform(s["lng"].to_numpy(), s["lat"].to_numpy())
    return s


def bng_of(postcodes):
    cp = raw("codepoint")
    cp = cp[cp["quality"] < 90].assign(k=lambda f: f["postcode"].str.replace(" ", "")).set_index("k")[["x", "y"]]
    return cp.reindex(pd.Series(postcodes).str.upper().str.replace(" ", "")).to_numpy(float)


def stations(b):
    s = rail_stops()
    new = "naptan" in b.used["station-proximity"] and "tfl-station-topology" in b.used["station-proximity"]
    table = s[["stop", "x", "y"]].rename(columns={"stop": "place"})
    if new:
        table = pd.concat([table, entrances(s)], ignore_index=True)
    how = "TfL's stations" + (", with NaPTAN's entrances and TfL's step-free doors" if new else " (their points)")
    nearest_layer(b, "station-proximity", table[["x", "y"]], how)
    m = metres_to(b, table[["x", "y"]].to_numpy())
    of = s.groupby("stop")["line"].apply(set).to_dict()
    e = [len(set().union(*(of[p] for p in table["place"].to_numpy()[r <= 960]))) if (r <= 960).any() else 0 for r in m]
    compare(b, "rail-lines-nearby", e, "TfL's lines at the stations within 960 m on foot", only=b.at)
    # The fare zone of the nearest station in a straight line that has one.
    z = s[s["zone"].str.contains(r"\d")].copy()
    z["low"] = z["zone"].str.findall(r"\d+").map(lambda v: min(map(int, v)))
    _, at = KDTree(z[["x", "y"]]).query(b.xy)
    compare(b, "travel-cost", z["low"].to_numpy()[at], "TfL's zone of the nearest station in a straight line")
    AREA["stations"] = table, m, s
    p = b.cells["travel_cost"].astype(str)
    d2, at2 = KDTree(z[["x", "y"]]).query(b.xy, k=6)
    off = np.flatnonzero(pd.to_numeric(p, errors="coerce").to_numpy(float) != z["low"].to_numpy()[at])
    for i in off[:8]:
        note(f"travel-cost {b.ids[i]} {b.cells['area'].iloc[i]}: bundle {p.iloc[i]}; nearest", [(z["name"].iloc[k], z["zone"].iloc[k], z["stop"].iloc[k], int(q)) for q, k in zip(d2[i], at2[i])])
    raw("tfl-lines").set_index("line")["mode"]
    for k, i in enumerate(b.at):
        if e[k] != b.cells["rail_lines_nearby"].iloc[i]:
            near = [(s[s["stop"] == q]["name"].iloc[0], int(r), sorted(of[q])) for q, r in zip(table["place"], m[k]) if r <= 1200]
            note(f"rail-lines-nearby {b.ids[i]} {b.cells['area'].iloc[i]}: bundle {b.cells['rail_lines_nearby'].iloc[i]}, audit {e[k]}:", near[:8])


def entrances(s):
    """The active entrances in NaPTAN and TfL's step-free doors, for the stations where a line stops."""
    n = raw("naptan")
    n = n[n["StopType"].isin(["TMU", "RSE"]) & (n["Status"].str.lower() != "inactive")]
    n = n.assign(x=pd.to_numeric(n["Easting"]), y=pd.to_numeric(n["Northing"]))
    # An entrance's code holds its station's: 4900ZZLUBNK1 for 940GZZLUBNK, 4900EUSTON0 for 910GEUSTON.
    code = {st[4:]: st for st in s["stop"].unique()}
    keys = sorted(code, key=len, reverse=True)
    rows = []
    for a, x, y in n[["ATCOCode", "x", "y"]].itertuples(index=False):
        tail = a[4:]
        own = next((k for k in keys if tail.startswith(k) and len(k) >= 3), None)
        if own:
            rows.append((code[own], x, y))
    e = pd.DataFrame(rows, columns=["place", "x", "y"])
    # A code that matches a far station by chance is not its entrance.
    centre = s.groupby("stop")[["x", "y"]].mean()
    d = np.hypot(e["x"].to_numpy() - centre["x"].reindex(e["place"]).to_numpy(), e["y"].to_numpy() - centre["y"].reindex(e["place"]).to_numpy())
    note(f"Station entrances: {len(n)} in NaPTAN, {len(e)} matched to {e['place'].nunique()} of {s['stop'].nunique()} stops, {(d > 600).sum()} left out as too far.")
    return e[d <= 600]


def buses(b):
    f, asked = raw("tfl-bus-near"), set(raw("tfl-bus-asked")["cell"])
    kinds = raw("tfl-buses").set_index("line")["services"].to_dict()
    points = f.drop_duplicates("stop").reset_index(drop=True)
    points["x"], points["y"] = TO_BNG.transform(points["lng"].to_numpy(), points["lat"].to_numpy())
    m = metres_to(b, points[["x", "y"]].to_numpy())
    lines = f.groupby("stop")["line"].apply(set).to_dict()
    day, night = [], []
    for k, i in enumerate(b.at):
        got = set().union(*[lines[s] for s in points["stop"].to_numpy()[m[k] <= 640]]) if (m[k] <= 640).any() else set()
        got = {g.lower() for g in got}
        is_night = {g for g in got if re.fullmatch(r"n\d+", g)}
        day.append(len({g for g in got - is_night if "Regular" in kinds.get(g, "")}))
        night.append(is_night)
    ok = np.array([b.ids[i] in asked for i in b.at])
    if (RAW / "tfl-bus-lines.parquet").exists():
        q = raw("tfl-bus-lines")
        at_ = q.drop_duplicates("stop").reset_index(drop=True)
        x, y = TO_BNG.transform(at_["lng"].to_numpy(), at_["lat"].to_numpy())
        mm = metres_to(b, np.column_stack([x, y]))
        own_ = q.groupby("stop")["line"].apply(set).to_dict()
        by_line = [set().union(*[own_[t] for t in at_["stop"].to_numpy()[r <= 640]]) if (r <= 640).any() else set() for r in mm]
        by_line = [{g for g in v if not re.fullmatch(r"n\d+", g) and kinds.get(g, "Regular") != "Night"} for v in by_line]
        full, busiest = set(q["line"]), json.loads((RAW / "tfl-bus-busiest.json").read_text())
        for k, i in enumerate(b.at):
            want = b.cells["bus_routes_nearby"].iloc[i]
            if b.ids[i] in busiest:
                note(f"bus routes {b.ids[i]} {b.cells['area'].iloc[i]}: bundle {want}, the search round the hex cell {day[k]}, the lines' own lists of stops {len(by_line[k])} (over {len(full)} lines asked)")
                day[k] = max(day[k], len(by_line[k]))
    pub = b.cells["bus_routes_nearby"].to_numpy(float)[b.at]
    with_night = np.array([d + len(n) for d, n in zip(day, night)])
    some = np.array([len(n) > 0 for n in night])
    note(f"bus-routes-nearby: TfL's kinds of service of the N routes: {pd.Series({k: v for k, v in kinds.items() if re.fullmatch(r'n[0-9]+', k.lower())}).value_counts().to_dict()}. "
         f"Of {int((ok & some).sum())} sampled hex cells with an N route in reach, the bundle equals the day routes in {int((pub == day)[ok & some].sum())} and the day and N routes together in {int((pub == with_night)[ok & some].sum())} (within 1: {int((np.abs(pub - with_night) <= 1)[ok & some].sum())}); "
         f"of {int((ok & ~some).sum())} with none, it equals the day routes in {int((pub == day)[ok & ~some].sum())}.")
    compare(b, "bus-routes-nearby", np.where(ok, day, np.nan), "TfL's stops within 640 m on foot, day routes", only=b.at, absolute=1.0)
    table, mm, s = AREA["stations"]
    named = raw("tfl-lines")
    late = set(named.loc[named["services"].str.contains("Night"), "line"])
    note("Lines with a night service in TfL's data:", sorted(late))
    own = s.groupby("stop")["line"].apply(set).to_dict()
    e = [len(night[k]) + len(set().union(*[own[p] & late for p in table["place"].to_numpy()[mm[k] <= 960]]) if (mm[k] <= 960).any() else set()) for k in range(len(b.at))]
    compare(b, "night-services", np.where(ok, e, np.nan), "TfL's N routes within 640 m and night lines within 960 m", only=b.at, absolute=1.0)


def docks(b):
    d = raw("tfl-docks")
    x, y = TO_BNG.transform(d["lng"].to_numpy(), d["lat"].to_numpy())
    m = metres_to(b, np.column_stack([x, y]))
    compare(b, "cycle-hire", (m <= 800).sum(1), "TfL's docking stations within 800 m on foot", only=b.at, absolute=1.0)


def tracks(b):
    t = AREA["tracks"]
    x1, y1 = TO_BNG.transform(t[:, 0], t[:, 1])
    x2, y2 = TO_BNG.transform(t[:, 2], t[:, 3])
    long = np.hypot(x1 - x2, y1 - y2)
    tree = KDTree(np.column_stack([(x1 + x2) / 2, (y1 + y2) / 2]))
    e = [long[hit].sum() / 1000 if len(hit) else 0.0 for hit in tree.query_ball_point(b.xy, 1000)]
    compare(b, "cycle-tracks", e, "OpenStreetMap's cycle tracks, middle within 1 km", absolute=0.1, relative=0.05)


def step_free(b):
    with zipfile.ZipFile(RAW / "stationdata-gtfs.zip") as z:
        stops = pd.read_csv(z.open("stops.txt"), dtype=str, keep_default_na=False)
        ways = pd.read_csv(z.open("pathways.txt"), dtype=str, keep_default_na=False)
    links = defaultdict(set)
    for r in ways.itertuples():
        links[r.from_stop_id].add(r.to_stop_id)
        if r.is_bidirectional.strip() == "1":
            links[r.to_stop_id].add(r.from_stop_id)
    kind = stops["location_type"].astype(int)
    good = []
    for st, g in stops[kind == 0].groupby("parent_station"):
        seen = set(stops.loc[(kind == 3) & (stops["parent_station"] == st), "stop_id"])
        todo = list(seen)
        while todo:
            for n in links[todo.pop()]:
                if n not in seen:
                    seen.add(n); todo.append(n)
        if set(g["stop_id"]) <= seen:
            good.append(st)
    s = rail_stops()
    note(f"Step-free: {len(good)} stations by TfL's data, of {stops.loc[kind == 0, 'parent_station'].nunique()}.")
    s[s["hub"] != ""]
    own = {st: st for st in good}
    table = AREA["stations"][0]
    new = "naptan" in b.used["step-free-access"]
    known = {*stops.loc[kind == 1, "stop_id"]}
    tfl_xy = s.loc[s["stop"].isin(known) | s["hub"].isin(known), ["x", "y"]].drop_duplicates().to_numpy()
    place = stops.set_index("stop_id")
    doors = set()
    for r in ways.itertuples():
        for a, c, ok in ((r.from_stop_id, r.to_stop_id, True), (r.to_stop_id, r.from_stop_id, r.is_bidirectional.strip() == "1")):
            if ok and a.endswith("-Outside") and a.removesuffix("-Outside") in own and place.at[c, "stop_lat"]:
                doors.add(c)
    with_door = {place.at[d, "parent_station"] for d in doors}
    if new:  # a station with no door on record is entered by any way in
        hub_of = s.drop_duplicates("stop").set_index("stop")["hub"]
        open_ = [p in own and p not in with_door or hub_of.get(p, "") in own and hub_of.get(p, "") not in with_door for p in table["place"]]
        points = table.loc[open_, ["x", "y"]].to_numpy(float)
    else:  # the older method: the station's own place
        points = s.loc[s["stop"].isin(own) | s["hub"].isin(own), ["x", "y"]].drop_duplicates().to_numpy(float)
        doors = set()
    if doors:
        lat, lng = place.loc[list(doors), "stop_lat"].astype(float), place.loc[list(doors), "stop_lon"].astype(float)
        x, y = TO_BNG.transform(lng.to_numpy(), lat.to_numpy())
        door_xy = np.column_stack([x, y])
    else:
        door_xy = np.empty((0, 2))
    o = AREA["osm"]
    rail = o[(o["key"] == "railway") & (o["value"] == "station") & (o["extra"] == "yes")]
    d, _ = KDTree(tfl_xy).query(rail[["x", "y"]])
    extra = rail.loc[d > 300, ["x", "y"]].to_numpy()
    if new:  # OpenStreetMap says which station; the walk ends at any way into it
        one = s.drop_duplicates("stop")
        gap, k = KDTree(one[["x", "y"]]).query(extra)
        extra = table.loc[table["place"].isin(one["stop"].to_numpy()[k[gap <= 300]]), ["x", "y"]].to_numpy()
    note(f"Step-free: {len(points)} stop points, {len(door_xy)} doors, {len(extra)} National Rail stations by OpenStreetMap.")
    nearest_layer(b, "step-free-access", np.vstack([np.array(points), door_xy, extra]), "TfL's topology, all platforms, and OpenStreetMap's wheelchair=yes", absolute=2.0, relative=0.15)


FOOD = {"cafes": (["cafe", "coffee_shop", "tea_room"], ["cafe"]), "restaurant-choice": (None, ["restaurant"])}


def merged(a, c, metres=50.0):
    """Places of two sources. One of the second within 50 m of one of the first that shares at least
    half of the shorter name's words is the same place: it counts once, as the first, which takes
    the second's cuisine where it has none, and its name and brand beside its own."""
    a, c = a.reset_index(drop=True), c.reset_index(drop=True)
    idle = {"the", "and", "ltd", "limited", "restaurant", "cafe", "bar", "pub", "london", "uk", "co", "of"}
    split = lambda v: {w for w in re.findall(r"[a-z0-9]+", str(v).lower()) if w not in idle} if isinstance(v, str) else set()
    one, two = [split(v) for v in a["name"]], [split(v) for v in c["name"]]
    keep, other, taken = np.ones(len(c), bool), [""] * len(a), {}
    for j, hits in enumerate(KDTree(a[["x", "y"]]).query_ball_point(c[["x", "y"]], metres)):
        same = [h for h in hits if one[h] and two[j] and len(one[h] & two[j]) * 2 >= min(len(one[h]), len(two[j]))]
        if same:
            keep[j] = False
            h = min(same)
            other[h] = f"{c.at[j, 'name']} {c.at[j, 'brand'] if 'brand' in c else ''}"
            taken[h] = c.at[j, "cuisine"] if "cuisine" in c else None
    a = a.assign(other=other)
    if "cuisine" in a:
        a["cuisine"] = [v if isinstance(v, str) else taken.get(i) for i, v in enumerate(a["cuisine"])]
    cols = [k for k in ("x", "y", "name", "kind", "brand", "cuisine", "other") if k in a]
    return pd.concat([a[cols], c.loc[keep].reindex(columns=cols)], ignore_index=True)


def amenities(b):
    network(b)
    o, osm = overture(), AREA["osm"]
    cat = o["category"].fillna("")
    tag = lambda key, *v: osm[(osm["key"] == key) & osm["value"].isin(v)]
    say("overture categories", {k: int(v) for k, v in cat[cat.str.contains("supermarket|grocer|convenience|pharm|gym|fitness|library|cafe|coffee|veter|pet_|cowork|office_space|community_c|gay|lgbt|museum|theat|gallery|cinema|music_v|comedy|opera|planet|cultural|perform|pub|bar|club|lounge|karaoke|beer|night")].value_counts().head(150).items()})
    sets = {
        "pharmacies": (o[cat.isin(["pharmacy", "drugstore"])], tag("amenity", "pharmacy")),
        "gyms": (o[cat.isin(["gym", "boxing_gym", "rock_climbing_gym"])], tag("leisure", "fitness_centre")),
        "libraries": (o[cat == "library"], tag("amenity", "library")),
    }
    for layer, (x, y) in sets.items():
        note(f"{layer}: Overture {len(x)}, OpenStreetMap {len(y)}")
        nearest_layer(b, layer, np.vstack([x[["x", "y"]], y[["x", "y"]]]), "Overture and OpenStreetMap, nearest on foot", absolute=2.0, relative=0.15)
    for layer, cats in {"community-spaces": ["community_center"], "vets": ["veterinarian", "veterinary_care"], "pet-shops": ["pet_store", "aquatic_pet_store"]}.items():
        x = o[cat.isin(cats)]
        note(f"{layer}: Overture {len(x)}")
        nearest_layer(b, layer, x[["x", "y"]], f"Overture {', '.join(cats)}")
    shops = o[cat.isin(["supermarket", "grocery_store", "convenience_store", "greengrocer"]) | cat.str.endswith("_grocery_store")].assign(kind=cat, brand="")
    ours = tag("shop", "supermarket", "convenience", "greengrocer").assign(kind=lambda f: f["value"], brand=lambda f: f["extra"])
    grocer = merged(shops, ours)
    plain = lambda *v: " ".join(re.findall(r"[a-z0-9]+", " ".join(str(x) for x in v if isinstance(x, str)).lower().replace("'", "").replace("’", "")))
    words = [plain(*v) for v in grocer[["name", "brand", "other"]].itertuples(index=False)]
    big = re.compile(r"\b(lidl|aldi|iceland|sainsburys?|waitrose|tesco|asda|morrisons|m s|marks (and )?spencer|farmfoods|food warehouse|costco|booths|whole foods|makro|amazon fresh)\b")
    small = re.compile(r"\b(express|local|daily|little waitrose|co ?op|co ?operative|spar|londis|nisa|costcutter|one stop|premier|budgens|mace|best ?one|simply fresh|go local|day today|convenience|mini ?market|food (and )?wine|off licence|simply food|to go|atm|cash machine)\b")
    wide = re.compile(r"\b(extra|superstore|supercentre|hypermarket|foodhall|aldi local)\b")
    is_big = [bool(big.search(w)) and (bool(wide.search(w)) or not small.search(w)) or (k == "supermarket" and not small.search(w)) for w, k in zip(words, grocer["kind"])]
    note(f"supermarkets: {sum(is_big)} of {len(grocer)} grocery shops")
    nearest_layer(b, "supermarket-walk", grocer.loc[is_big, ["x", "y"]], "large grocery shops of both sources by category, chain and format", absolute=2.0, relative=0.15)

    def counts(layer, places, metres, how, **kw):
        m = metres_to(b, places[["x", "y"]].to_numpy())
        compare(b, layer, (m <= metres).sum(1), how, only=b.at, **kw)

    culture = r"^(art_gallery|.*museum.*|theat(er|re)|performing_arts_venue|music_venue|jazz_and_blues_venue|comedy_club|opera_and_ballet|cinema|movie_theater|planetarium|cultural_center|theatre_venue|dinner_theater)$"
    counts("cultural-venues-nearby", o[cat.str.contains(culture)], 1200, "Overture's venue categories within 1,200 m on foot", absolute=1.0, relative=0.05)
    counts("nightlife", o[cat.str.contains(r"^(pub|bar|.*_bar|lounge|dance_club|nightclub|karaoke_venue|karaoke|beer_garden|nightlife_venue|bar_and_nightlife)$") & ~cat.str.contains(r"^(juice_bar|smoothie_juice_bar|sushi_bar|salad_bar|snack_bar|coffee_bar|tapas_bar|milk_bar|oxygen_bar|brow_bar|blow_dry.*)$")], 800, "Overture's pubs, bars and clubs within 800 m on foot", absolute=1.0, relative=0.10)
    counts("coworking", o[cat.isin(["coworking_space", "shared_office_space"])], 1200, "Overture within 1,200 m on foot", absolute=1.0)
    gay = o[cat.isin(["gay_bar", "gay_and_lesbian_services_organization"])]
    note(f"LGBTQ+ venues in Overture's box: {len(gay)}")
    net = network(b)
    gap, node = net.snap(gay[["x", "y"]].to_numpy())
    e = []
    for i in b.at:
        full = net.around(b.xy[i], 2400.0)
        e.append(int((full[node] + gap <= 2400).sum()))
    compare(b, "lgbtq-friendly-venues", e, "Overture's two categories within 2,400 m on foot", only=b.at, absolute=1.0)
    counts("grocery-choice", grocer, 800, "grocery categories of both sources within 800 m, pairs once", absolute=3.0, relative=0.20)
    cafe = merged(o[cat.isin(["cafe", "coffee_shop", "tea_room", "bubble_tea_shop"])], tag("amenity", "cafe"))
    counts("cafes", cafe, 800, "cafés of both sources within 800 m, pairs once", absolute=3.0, relative=0.20)
    meals = o[(cat == "restaurant") | cat.str.endswith("_restaurant")].assign(kind=cat)
    meals["cuisine"] = [None if k in ("restaurant", "fast_food_restaurant") else k.removesuffix("_restaurant") for k in meals["kind"]]
    theirs = tag("amenity", "restaurant", "fast_food").assign(kind=lambda f: f["value"])
    theirs["cuisine"] = [str(v).split(";")[0].strip().lower().replace(" ", "_") or None for v in theirs["extra"]]
    eat = merged(meals, theirs)
    counts("restaurant-choice", eat, 800, "restaurants and takeaways of both sources within 800 m, pairs once", absolute=3.0, relative=0.20)
    sit = metres_to(b, eat.loc[~eat["kind"].isin(["fast_food", "fast_food_restaurant"]), ["x", "y"]].to_numpy()) <= 800
    pub = b.cells["restaurant_choice"].to_numpy(float)[b.at]
    note(f"restaurant-choice: without the places that the sources call fast food, the audit counts {sit.sum(1).sum() / pub.sum():.0%} of what the bundle does over the sample.")
    near = metres_to(b, eat[["x", "y"]].to_numpy()) <= 800
    kinds = [len({k for k in eat["cuisine"].to_numpy()[r] if isinstance(k, str)}) for r in near]
    compare(b, "cuisine-variety", kinds, "cuisines of both sources within 800 m", only=b.at, absolute=3.0, relative=0.20)
    told = theirs[theirs["extra"].str.contains("portuguese")]
    note(f"portuguese: {int((meals['cuisine'] == 'portuguese').sum())} by Overture; {len(told)} in OpenStreetMap, {int(told['cuisine'].eq('portuguese').sum())} with it first; the commonest tags and names:", told["extra"].value_counts().head(5).to_dict(), told["name"].value_counts().head(5).to_dict())
    note("portuguese after the pairs are joined:", int((eat["cuisine"] == "portuguese").sum()), "; Overture's kinds of the same names:", meals.loc[meals["name"].isin(told["name"].value_counts().head(2).index), "kind"].value_counts().head(6).to_dict())
    for col in [c for c in b.cells.columns if c.startswith("your_cuisines__")]:
        c = col.removeprefix("your_cuisines__")
        p = eat[eat["cuisine"] == c]
        if len(p):
            nearest_layer(b, "your-cuisines", p[["x", "y"]], f"both sources' places by their first cuisine, {len(p)}", column=col, name=f"your-cuisines: {c}", absolute=2.0, relative=0.15)
        else:
            note("your-cuisines: no place of", c)
    faith = osm[(osm["key"] == "amenity") & (osm["value"] == "place_of_worship")]
    for c in [c for c in b.cells.columns if c.startswith("faith__")]:
        p = faith[faith["extra"].str.contains(rf"(?:^|;)\s*{c[7:]}")]
        nearest_layer(b, "faith", p[["x", "y"]], f"OpenStreetMap, {len(p)} places", column=c, name=f"faith: {c[7:]}")


def hygiene(b):
    f = raw("fsa").dropna(subset=["lng", "lat"])
    f = f[f["rating"].isin(list("012345"))]
    x, y = TO_BNG.transform(f["lng"].to_numpy(), f["lat"].to_numpy())
    good = f["rating"].astype(int).to_numpy() >= 4
    m = metres_to(b, np.column_stack([x, y])) <= 800
    n = m.sum(1)
    compare(b, "food-hygiene", np.where(n >= 5, 100 * (m & good).sum(1) / np.maximum(n, 1), np.nan), "FSA ratings within 800 m on foot, share of 4 and 5", only=b.at, absolute=3.0)


def health(b):
    col = lambda p: pd.read_csv(RAW / f"{p}.csv", header=None, dtype=str, keep_default_na=False, encoding="utf-8")
    prac, bran, dent = col("epraccur"), col("ebranchs"), col("egdpprac")
    main = prac[(prac[12] == "ACTIVE") & (prac[25] == "RO76")]
    extra = bran[(bran[11] == "") & bran[14].isin(main[0]) & ~bran[1].str.upper().str.contains("COVID|VACC")]
    xy = bng_of(pd.concat([main[9], extra[9]]))
    nearest_layer(b, "gp-walk", xy[np.isfinite(xy[:, 0])], "NHS ODS practices and branches")
    d = dent[dent[12] == "ACTIVE"]
    xy = bng_of(d[9])
    nearest_layer(b, "dentists", xy[np.isfinite(xy[:, 0])], "NHS ODS dental practices")

    p = raw("gp-patients").set_index("CODE")
    w = raw("gp-workforce")
    say("workforce roles", sorted(w["DETAILED_STAFF_ROLE"].unique()))
    w = w[~w["DETAILED_STAFF_ROLE"].str.contains("Total|Training", case=False)]
    gps = w.assign(v=pd.to_numeric(w["VALUE"], errors="coerce")).groupby("PRAC_CODE")["v"].sum()
    xy = bng_of(p["POSTCODE"])
    ok = np.isfinite(xy[:, 0])
    p, xy = p[ok], xy[ok]
    n = pd.to_numeric(p["NUMBER_OF_PATIENTS"]).to_numpy(float)
    g = gps.reindex(p.index).fillna(0).to_numpy(float)
    m = metres_to(b, xy) <= 1200
    with np.errstate(invalid="ignore", divide="ignore"):
        total, doctors = m @ n, m @ g
        compare(b, "gp-list-size", np.where(doctors > 0, total / doctors, np.nan), "NHS patients over full-time GPs within 1,200 m", only=b.at, absolute=5, relative=0.03)
        s = raw("gpps").set_index("ad_practicecode")["overallexp.pcteval"]
        good = pd.to_numeric(s, errors="coerce").reindex(p.index).to_numpy(float)
        good = np.where((good >= 0) & (good <= 1), good, np.nan)
        known = np.isfinite(good)
        e = 100 * (m[:, known] @ (good[known] * n[known])) / (m[:, known] @ n[known])
        compare(b, "gp-experience", e, "GP Patient Survey 2026 by patients within 1,200 m", only=b.at, absolute=1.0)
    emergency(b)


def emergency(b):
    import html
    pages = json.loads((RAW / "ae-pages.json").read_text(encoding="utf-8"))
    sites = {}
    strip = lambda s: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()
    for page in pages.values():
        for item in re.split(r'id="result_item_\d+"', page)[1:]:
            code = re.search(r'id="item_id_\d+"[^>]*>([^<]+)<', item)
            text = strip(item)
            post = re.search(r"\b[A-Z]{1,2}\d[A-Z\d]? ?\d[A-Z]{2}\b", strip((re.search(r'id="address_\d+"[^>]*>(.*?)</p>', item, re.S) or [None, ""])[1]).upper())
            name = strip((re.search(r'id="orgname_\d+"[^>]*>(.*?)</h3>', item, re.S) or [None, ""])[1])
            if code and post:
                sites[code.group(1).strip()] = (name, post.group(0), "open 24 hours" in text.lower())
    f = pd.DataFrame([(k, *v) for k, v in sites.items()], columns=["code", "name", "postcode", "always"])
    xy = bng_of(f["postcode"])
    f["x"], f["y"] = xy[:, 0], xy[:, 1]
    note(f"A&E: {len(f)} departments listed, {int(f['always'].sum())} open 24 hours, {int((f['always'] & f['x'].isna()).sum())} of them outside the box or with no postcode found.")
    # A department beyond the audit's box has no place here: near the box's edge the bundle may know a nearer one.
    f = f[f["always"] & f["x"].notna()].reset_index(drop=True)
    d, at = KDTree(f[["x", "y"]]).query(b.xy)
    far = np.flatnonzero(np.abs(d / 1000 - b.cells["ae_distance"].to_numpy(float)) > 0.1)
    note("A&E: the audit's nearest department in the hex cells that differ:", pd.Series([f"{f['name'].iloc[k]} {f['postcode'].iloc[k]} {f['code'].iloc[k]}" for k in at[far]]).value_counts().to_dict())
    for word in ("Watford General",):
        for page in pages.values():
            item = next((i for i in re.split(r'id="result_item_\d+"', page)[1:] if word in i), None)
            if item:
                hours = re.search(r'id="opening_times_list_\d+_\d+"[^>]*>(.*?)</ul>', item, re.S)
                note(f"A&E page on {word}: code {(re.search(r'id=.item_id_[0-9]+.[^>]*>([^<]+)<', item) or [0, None])[1]}, hours {strip(hours.group(1)) if hours else None!r}, the item in full {strip(item)[:900]!r}, address {strip((re.search(r'id=.address_[0-9]+.[^>]*>(.*?)</p>', item, re.S) or [0, ''])[1])!r}")
                break
    less = b.cells["ae_distance"].to_numpy(float)[far] < d[far] / 1000
    note(f"A&E: the bundle is nearer in {int(less.sum())} of the {len(far)} hex cells that differ and further in {int((~less).sum())}; by borough", b.cells["area"].iloc[far].value_counts().head(5).to_dict())
    note("A&E: departments in the box:", sorted(f"{r.name} {r.postcode} {r.code}" for r in f.itertuples(index=False)))
    edge = d > np.min([b.xy[:, 0] - BOX[0], BOX[2] - b.xy[:, 0], b.xy[:, 1] - BOX[1], BOX[3] - b.xy[:, 1]], axis=0)
    note(f"A&E: {int(edge.sum())} hex cells are nearer to the edge of the audit's box than to a department in it, and are not compared.")
    compare(b, "ae-distance", d / 1000, "NHS website's 24-hour departments, straight line", absolute=0.1, skip=edge)
    t = pd.concat([pd.read_csv(p, dtype=str, keep_default_na=False) for p in sorted(RAW.glob("aewaits-*.csv"))])
    num = lambda c: pd.to_numeric(t[c].str.replace(",", ""), errors="coerce").fillna(0)
    s = pd.DataFrame({"code": t["Org Code"], "n": num("A&E attendances Type 1"), "over": num("Attendances over 4hrs Type 1")}).groupby("code").sum()
    within = (100 * (1 - s["over"] / s["n"].where(s["n"] > 0))).dropna()
    trust = f["code"].str[:3].replace("AXA", "R1H")  # the Royal London, run by Barts Health
    has = trust.isin(within.index).to_numpy()
    note("A&E departments whose trust has no type 1 figures:", list(f.loc[~has, "name"]))
    g = f[has]
    _, at = KDTree(g[["x", "y"]]).query(b.xy)
    compare(b, "ae-waiting", within.reindex(trust[has]).to_numpy()[at], "NHS England by provider, April to October 2026", absolute=0.05, skip=edge)


def open_schools():
    g = raw("gias")
    kind = g["TypeOfEstablishment (name)"].str.lower()
    ok = g["EstablishmentStatus (name)"].isin(["Open", "Open, but proposed to close"]) & g["EstablishmentTypeGroup (name)"].isin(["Local authority maintained schools", "Academies", "Free Schools"]) \
        & ~kind.str.contains("special|alternative provision|pupil referral|16 to 19|post 16|16-19")
    g = g[ok].copy()
    g["x"], g["y"] = pd.to_numeric(g["Easting"]), pd.to_numeric(g["Northing"])
    phase = g["PhaseOfEducation (name)"]
    g["primary"] = phase.isin(["Primary", "Middle deemed primary", "Middle-deemed primary", "All-through"])
    g["secondary"] = phase.isin(["Secondary", "Middle deemed secondary", "Middle-deemed secondary", "All-through"])
    g["laestab"] = g["LA (code)"].str.zfill(3) + g["EstablishmentNumber"].str.zfill(4)
    return g


def results_of(g):
    """Each school's own results: key stage 2 over three years, Attainment 8 in the last final year."""
    num = lambda s: pd.to_numeric(s, errors="coerce")
    k2, info = raw("ks2"), raw("ks2-schools")
    value = "expected_standard_pupil_percent"
    years = sorted(k2["time_period"].unique())[-3:][::-1]
    info = info.drop_duplicates("school_urn").set_index("school_urn")
    top, bottom = pd.Series(0.0, index=info.index), pd.Series(0.0, index=info.index)
    for y, c in zip(years, ("published_eligible_pupil_number", "eligible_pupil_count_minus1year", "eligible_pupil_count_minus2years")):
        v = num(k2[k2["time_period"] == y].drop_duplicates("school_urn").set_index("school_urn")[value]).reindex(info.index)
        n = num(info[c])
        ok = v.notna() & (n > 0)
        top[ok] += (v * n)[ok]; bottom[ok] += n[ok]
    ks2 = pd.DataFrame({"v": top / bottom.where(bottom > 0), "n": bottom, "laestab": info["school_laestab"]})
    k4 = raw("ks4")
    final = k4[k4["version"] == "Final"]
    year = final["time_period"].max()
    final = final[final["time_period"] == year].drop_duplicates("school_urn").set_index("school_urn")
    ks4 = pd.DataFrame({"v": num(final["attainment8_average"]), "n": num(final["pupil_count"]), "laestab": final["school_laestab"]})
    ks4 = ks4[ks4["v"].notna()]
    note(f"Key stage 2 years {years}; key stage 4 final year {year}.")
    out = []
    for t in (ks2, ks4):
        by_urn = g["URN"].map(t["v"]), g["URN"].map(t["n"])
        lone = t[~t["laestab"].duplicated(keep=False)].set_index("laestab")
        in_table = g["URN"].isin(t.index)
        out += [by_urn[0].where(in_table, g["laestab"].map(lone["v"])), by_urn[1].where(in_table, g["laestab"].map(lone["n"]))]
    return out


def schools(b):
    network(b)
    g = open_schools()
    note(f"Schools: {int(g['primary'].sum())} primary and {int(g['secondary'].sum())} secondary in the box, register of {g['register'].iloc[0]}.")
    nearest_layer(b, "primary-schools", g.loc[g["primary"], ["x", "y"]], "GIAS, open state-funded primary")
    nearest_layer(b, "secondary-schools", g.loc[g["secondary"], ["x", "y"]], "GIAS, open state-funded secondary")
    for phase, col in (("primary", "primary_schools"), ("secondary", "secondary_schools")):
        q = g[g[phase]]
        v = network(b).nearest(q[["x", "y"]].to_numpy(float), b.xy)
        off = np.flatnonzero(np.abs(v - b.cells[col].to_numpy(float)) > np.maximum(1, 0.1 * v))
        _, k = KDTree(q[["x", "y"]]).query(b.xy[off])
        note(f"{phase} schools nearest to the {len(off)} hex cells that differ:", {f"{n} ({u}, opened {o or '?'})": int(c) for (n, u, o), c in q.iloc[k][["EstablishmentName", "URN", "OpenDate"]].value_counts().head(6).items()})
    g["ks2"], g["n2"], g["ks4"], g["n4"] = results_of(g)
    AREA["schools"] = g
    pri, sec = g[g["primary"]].reset_index(drop=True), g[g["secondary"]].reset_index(drop=True)
    walk_min = metres_to(b, pri[["x", "y"]].to_numpy()) / 80
    line_km = np.hypot(b.xy[b.at][:, None, 0] - sec["x"].to_numpy(), b.xy[b.at][:, None, 1] - sec["y"].to_numpy()) / 1000

    def mean(value, pupils, weight):
        ok = np.isfinite(value) & np.isfinite(pupils) & (pupils > 0)
        w = weight[:, ok] * pupils[ok]
        with np.errstate(invalid="ignore", divide="ignore"):
            return (w @ value[ok]) / w.sum(1)

    w1 = np.where(walk_min <= 25, np.exp(-walk_min / 5), 0)
    w2 = np.where(line_km <= 5, np.exp(-line_km), 0)
    compare(b, "primary-school-results", mean(pri["ks2"].to_numpy(float), pri["n2"].to_numpy(float), w1), "DfE key stage 2, three years, weighted by pupils and the walk", only=b.at, absolute=1.0)
    sec_v = sec["ks4"].to_numpy(float)
    if "gla-schools-atlas" in b.used["school-league-tables"]:
        compare(b, "school-league-tables", mean(sec_v, sec["n4"].to_numpy(float), w2), "DfE key stage 4, Attainment 8, weighted by pupils and distance", only=b.at, absolute=0.3)
    else:
        w = np.where(line_km <= 3, 1.0, 0.0)
        e = np.where((np.isfinite(sec_v) & (line_km <= 3)).sum(1) >= 3, mean(sec_v, sec["n4"].to_numpy(float), w), np.nan)
        compare(b, "school-league-tables", e, "the older method: DfE key stage 4, mean by pupils of the schools within 3 km", only=b.at, absolute=1.0)
    level = inspection()
    pl, sl = (x["URN"].map(level).to_numpy(float) for x in (pri, sec))
    if "inspection-levels" in b.layers:
        a, c = mean(pl, pri["n2"].to_numpy(float), w1), mean(sl, sec["n4"].to_numpy(float), w2)
        compare(b, "inspection-levels", (a + c) / 2, "Ofsted, 0, 50 or 100 for each school, both phases", only=b.at, absolute=3.0)
        AREA["insp"] = a, c
    listed_schools(b, g)


def inspection():
    f = pd.read_csv(RAW / "ofsted.csv", dtype=str, keep_default_na=False, encoding="latin-1")
    f.columns = [c.replace("\ufeff", "").replace("ï»¿", "") for c in f.columns]
    areas = [c for c in ("Inclusion", "Curriculum and teaching", "Achievement", "Attendance and behaviour", "Personal development and wellbeing", "Leadership and governance", "Early years (where applicable)", "Post-16 provision (where applicable)") if c in f]
    keys = ["Latest OEIF quality of education", "Latest OEIF behaviour and attitudes", "Latest OEIF personal development", "Latest OEIF effectiveness of leadership and management"]
    day = lambda c: pd.to_datetime(f[c], dayfirst=True, errors="coerce")
    graded_on, visited_on = day("Inspection start date of latest OEIF graded inspection"), day("Date of latest ungraded inspection")
    out = {}
    for i, r in f.iterrows():
        a = {c: r[c].strip().lower() for c in areas}
        if any(v in ("exceptional", "strong standard", "expected standard", "needs attention", "urgent improvement") for v in a.values()):
            if "not met" in r["Safeguarding standards"].lower() or any("attention" in v or "urgent" in v for v in a.values()):
                out[r["URN"]] = 0.0
            elif all("strong" in a[c] or "exceptional" in a[c] for c in ("Curriculum and teaching", "Achievement")):
                out[r["URN"]] = 100.0
            else:
                out[r["URN"]] = 50.0
            continue
        k = [re.sub(r"\D", "", r[c]) for c in keys]
        graded = None
        if any(k):
            graded = 0.0 if any(v in ("3", "4") for v in k) else (100.0 if k[0] == "1" else 50.0)
        o = r["Ungraded inspection overall outcome"].lower()
        visit = None
        if o and o != "null":
            if o.startswith("school remains outstanding") and "concerns" in o:
                visit = 50.0  # might no longer be outstanding: it meets the standard
            elif "improving" in o or "outstanding" in o and ("remains" in o or "might now" in o or "could be" in o) or "improved significantly" in o:
                visit = 100.0
            elif "not as strong" in o or "might not be good" in o or "no longer be good" in o or "may not be good" in o or "requires improvement" in o or "concerns" in o:
                visit = 0.0
            elif "good" in o or "outstanding" in o:
                visit = 50.0
            elif "maintained" in o or "effective action" in o:
                visit = graded if graded is not None else 50.0
        if visit is not None and (graded is None or (pd.notna(visited_on[i]) and (pd.isna(graded_on[i]) or visited_on[i] > graded_on[i]))):
            out[r["URN"]] = visit
        elif graded is not None:
            out[r["URN"]] = graded
    note("Ungraded outcomes in Ofsted's file:", f["Ungraded inspection overall outcome"].value_counts().to_dict())
    say("report card grades", {c: f[c].value_counts().to_dict() for c in areas[:2]})
    return out


def listed_schools(b, g):
    """The schools by name (schools.parquet and cell-schools.parquet), where the bundle has them."""
    listed = b.manifest.get("schools")
    if not listed:
        note("This bundle has no list of schools: its checks wait for the new one.")
        return
    from common import bundle_dir
    s = pd.read_parquet(bundle_dir() / listed["file"])
    l = pd.read_parquet(bundle_dir() / listed["nearest"])
    say(s.dtypes.to_dict(), len(s), len(l))
    s.to_csv(OUT / "listed-schools.csv", index=False)
    k4, k2 = raw("ks4"), raw("ks2")
    by = g.set_index(g["URN"].astype(int))
    # (0) what the register says of each: its name, ages, whom it is for, and whether it is open
    words = lambda v: None if v is None or v != v or v in ("", "Does not apply", "None", "Not applicable") else str(v).strip()
    day = lambda v: None if not v else "-".join(reversed(v.split("-")))
    said = by.reindex(s["urn"])
    checks = {
        "name": (s["name"].tolist(), [words(v) for v in said["EstablishmentName"]]),
        "youngest age": (s["low_age"].tolist(), pd.to_numeric(said["StatutoryLowAge"], errors="coerce").tolist()),
        "oldest age": (s["high_age"].tolist(), pd.to_numeric(said["StatutoryHighAge"], errors="coerce").tolist()),
        "one sex": (s["sex"].tolist(), [{"Girls": "girls", "Boys": "boys"}.get(v) for v in said["Gender (name)"]]),
        "faith": (s["faith"].tolist(), [words(v) for v in said["ReligiousCharacter (name)"]]),
        "selective": (s["selective"].tolist(), (said["AdmissionsPolicy (name)"] == "Selective").tolist()),
        "proposed to close": (s["closes"].tolist(), [day(v) if st == "Open, but proposed to close" else None for v, st in zip(said["CloseDate"], said["EstablishmentStatus (name)"])]),
        "open since": ([v if r != r or r is None else None for v, r in zip(s["since"], s["result"])], [day(v)[:7] if v and v == v and (r != r or r is None) else None for v, r in zip(said["OpenDate"], s["result"])]),
        "open, state-funded and mainstream": ([True] * len(s), s["urn"].isin(by.index).tolist()),
    }
    empty = lambda v: v is None or v != v
    for what, (a, c) in checks.items():
        off = [k for k, (x, y) in enumerate(zip(a, c)) if not (empty(x) and empty(y)) and x != y]
        results.append({"layer": f"schools by name: {what}", "how": "the register of schools", "compared": len(s), "mismatches": len(off), "status": "differs" if off else "ok"})
        for k in off[:8]:
            note(f"school {s['urn'].iloc[k]} {s['name'].iloc[k]}: {what} {a[k]!r} in the bundle, {c[k]!r} in the register")
    # what the app says of a result: the years it names, and the latest year's own figure
    k2years = sorted(k2["time_period"].unique())[-3:]
    text = lambda y: f"{y[:4]}/{y[4:]}"
    figure = {(u, text(y)): v for u, y, v in zip(k2["school_urn"], k2["time_period"], pd.to_numeric(k2["expected_standard_pupil_percent"], errors="coerce")) if y in k2years}
    odd = []
    for r in s[(s["phase"] == "primary") & s["result"].notna()].itertuples():
        have = [text(y) for y in k2years if figure.get((str(r.urn), text(y)), np.nan) == figure.get((str(r.urn), text(y)), np.nan)]
        if have and (list(r.years) != have or (len(have) > 1 and abs(r.latest - figure[(str(r.urn), have[-1])]) > 0.01)):
            odd.append((r.urn, r.name, list(r.years), have, r.latest))
    results.append({"layer": "schools by name: the years named and the latest figure", "how": "DfE's key stage 2 table", "compared": int(((s["phase"] == "primary") & s["result"].notna()).sum()), "mismatches": len(odd), "status": "differs" if odd else "ok"})
    note("schools by name: years that differ (a year with a figure but no count of pupils is left out by the method):", odd[:6])
    note("Key stage 2 and 4 tables, kinds of figures:", {c: k2[c].value_counts().head(4).to_dict() for c in k2.columns if "version" in c or "status" in c}, k4.groupby(["time_period", "version"]).size().to_dict())
    later = k4[(k4["version"] != "Final") & pd.to_numeric(k4["attainment8_average"], errors="coerce").notna()].drop_duplicates("school_urn", keep="last").set_index("school_urn")
    bare = s[(s["phase"] == "secondary") & s["result"].isna()]
    note("Secondary schools with no result in the list, and the figure not yet final that the Department has:", {f"{r.urn} {r.name}": (later["time_period"].get(str(r.urn)), later["attainment8_average"].get(str(r.urn)), list(r.years), r.since) for r in bare.itertuples()})
    # (1) every published result against the Department's tables
    for phase, col, tol in (("primary", "ks2", 0.06), ("secondary", "ks4", 0.06)):
        q = s[s["phase"] == phase]
        mine = by[col].reindex(q["urn"]).to_numpy(float)
        theirs = q["result"].to_numpy(float)
        both = np.isfinite(mine) & np.isfinite(theirs)
        bad = both & (np.abs(mine - theirs) > tol)
        results.append({"layer": f"schools by name: {phase} result", "how": "DfE's table, each school", "compared": int(both.sum()), "mismatches": int(bad.sum()), "tolerance": f"±{tol}",
                        "only source": int((np.isfinite(mine) & ~np.isfinite(theirs)).sum()), "only bundle": int((~np.isfinite(mine) & np.isfinite(theirs)).sum()), "status": "ok" if not bad.any() else "differs"})
        for r, a in zip(q[bad | (np.isfinite(mine) != np.isfinite(theirs))].itertuples(), mine[bad | (np.isfinite(mine) != np.isfinite(theirs))]):
            note(f"school {r.urn} {r.name} ({phase}): bundle {r.result}, audit {a}")
    # (2) the schools with no result: what the Department's tables hold for each
    none = s[s["result"].isna()]
    for r in none.itertuples():
        t = k4 if r.phase == "secondary" else k2
        c = "attainment8_average" if r.phase == "secondary" else "expected_standard_pupil_percent"
        own = t[t["school_urn"] == str(r.urn)]
        said = {f"{y} {v}": x for y, v, x in zip(own["time_period"], own["version"] if "version" in own else [""] * len(own), own[c])}
        if r.phase == "secondary" or not (r.high_age and r.high_age < 11):
            rows.append({"layer": "schools by name: no result", "cell": r.urn, "borough": r.name, "published": "none for " + "/".join(r.years) + f"; since {r.since}; ages {r.low_age}-{r.high_age}", "source": json.dumps(said), "mismatch": any("Final" in k and re.fullmatch(r"[\d.]+", str(v)) and k.startswith("202425") for k, v in said.items()) if r.phase == "secondary" else any(re.fullmatch(r"[\d.]+", str(v)) for v in list(said.values())[-3:])})
    # (3) the walks, and the marks on those that are estimates
    net = network(b)
    at = by.reindex(s["urn"])[["x", "y"]].to_numpy(float)
    gap, _ = net.snap(np.nan_to_num(at))
    lads = geo("lads")
    london = shapely.union_all(np.asarray(lads[lads["LAD25CD"].str.startswith("E09")].geometry))
    outside = ~shapely.contains_xy(london, at[:, 0], at[:, 1])
    mark = s["walk_estimated"].to_numpy(bool)
    note(f"Listed schools: {len(s)}, outside London {int(outside.sum())}, marked 'about' {int(mark.sum())}; marked but in London {int((mark & ~outside).sum())}; not marked though over 150 m from the audit's streets {int((~mark & (gap > 150)).sum())}; outside and not marked {int((outside & ~mark).sum())}.")
    AREA["listed"] = s, l, gap, outside
    pos = l["cell"].to_numpy()
    for phase, col in (("primary", "primary_schools"), ("secondary", "secondary_schools")):
        ok = s["phase"].to_numpy()[l["school"]] == phase
        first = pd.Series(l["minutes"].to_numpy()[ok].astype(float)).groupby(pos[ok]).min()
        e = np.full(len(b.ids), np.nan)
        e[first.index] = first.to_numpy()
        w = b.cells[col].to_numpy(float)
        compare(b, col, e, "the nearest school named against the walk column", absolute=0.51, column=col, skip=~(w < 90), name=f"schools by name: first {phase} walk")
    known = np.isfinite(at).all(1)  # two listed schools stand past the edge of the audit's box
    m = np.full((len(b.at), len(at)), np.nan)
    m[:, known] = metres_to(b, at[known]) / 80
    got, want = [], []
    where = {int(i): k for k, i in enumerate(b.at)}
    for c, sc, mi in l[l["cell"].isin(b.at)].itertuples(index=False):
        if np.isfinite(m[where[c], sc]) and m[where[c], sc] <= 25:
            got.append(mi); want.append(m[where[c], sc])
    got, want = np.array(got, float), np.array(want)
    bad = np.abs(got - want) > np.maximum(1.5, 0.1 * want)
    results.append({"layer": "schools by name: each walk", "how": "the audit's own network, sampled cells, walks to 25 min", "compared": len(got), "mismatches": int(bad.sum()), "tolerance": "±1.5 or 10%", "median gap": float(np.median(np.abs(got - want))) if len(got) else None, "status": "ok" if not bad.any() else "differs"})


def walks_outside(b):
    """Walks to schools outside London against another router (OpenStreetMap's public foot routing,
    which has the streets beyond the border), for the schools the list marks and for those it does
    not: an unmarked walk that is far too short is the fault this looks for."""
    from common import get
    net, g = network(b), AREA["schools"]
    lads = geo("lads")
    london = shapely.union_all(np.asarray(lads[lads["LAD25CD"].str.startswith("E09")].geometry))
    if "listed" in AREA:
        s, l, gap, outside = AREA["listed"]
        at = g.set_index(g["URN"].astype(int)).reindex(s["urn"])[["x", "y"]].to_numpy(float)
        mark = s["walk_estimated"].to_numpy(bool)
        # Each school's nearest hex cell with homes, and one of its links in the middle.
        q = l.assign(outside=outside[l["school"]], mark=mark[l["school"]], homes=b.cells["homes"].to_numpy()[l["cell"]])
        q = q[q["outside"] & (q["homes"] >= 10)]
        first = q.sort_values("minutes").drop_duplicates("school")
        links = [(int(r.cell), at[int(r.school)], float(r.minutes), bool(r.mark), int(s["urn"].iloc[int(r.school)])) for r in first.itertuples()]
        how = "the bundle's list"
    else:
        out = g[~shapely.contains_xy(london, g["x"], g["y"])].reset_index(drop=True)
        at = out[["x", "y"]].to_numpy(float)
        gap, _ = net.snap(at)
        near = KDTree(b.xy[b.cells["homes"].to_numpy() >= 10])
        d, i = near.query(at)
        ids = np.flatnonzero(b.cells["homes"].to_numpy() >= 10)[i]
        keep = d < 3500
        links = [(int(c), at[k], float(net.nearest(at[k:k + 1], b.xy[c:c + 1])[0]), bool(gap[k] > 150), int(out["URN"].iloc[k])) for k, c in enumerate(ids) if keep[k]]
        how = "the audit's own network and the rule of 150 m"
    order = np.argsort([pd.util.hash_array(np.array([str(x[4])]))[0] for x in links])
    links = [links[k] for k in order]
    chosen = [x for x in links if not x[3]][:30] + [x for x in links if x[3]][:20]
    note(f"Walks to schools outside London ({how}): {len(links)} schools, {sum(x[3] for x in links)} marked; {len(chosen)} asked of the public foot router.")
    ratios = {True: [], False: []}
    for cell, xy, minutes, marked, urn in chosen:
        lng, lat = FROM_BNG.transform(*xy)
        try:
            r = get(f"https://routing.openstreetmap.de/routed-foot/route/v1/foot/{b.cells['lng'].iloc[cell]:.6f},{b.cells['lat'].iloc[cell]:.6f};{lng:.6f},{lat:.6f}?overview=false", tries=2).json()["routes"][0]
        except Exception as error:
            note("router:", error); break
        real = r["distance"] / 80
        ratios[marked].append(real / max(minutes, 1))
        rows.append({"layer": "walks to schools outside London", "cell": b.ids[cell], "borough": b.cells["area"].iloc[cell], "published": minutes, "source": real, "gap": minutes - real, "mismatch": (not marked) and real > 1.25 * minutes + 2, "correlation": urn})
        time.sleep(1.1)
    for marked, v in ratios.items():
        if v:
            v = np.array(v)
            wrong = sum(1 for r in rows if r["layer"] == "walks to schools outside London" and r["mismatch"]) if not marked else 0
            results.append({"layer": f"walks to schools outside London, {'marked about' if marked else 'not marked'}", "how": "public foot router over our minutes", "compared": len(v), "mismatches": wrong, "tolerance": "not over 1.25 times + 2 min", "median gap": round(float(np.median(v)), 2), "95% gap": round(float(v.max()), 2), "status": "ok" if not wrong else "differs"})


def nurseries(b):
    f = raw("childcare")
    f = f[(f["Provider Type"] == "Childcare on non-domestic premises") & f["Provider Subtype"].isin(["Full day care", "Sessional day care"])]
    xy = bng_of(f["Provider Postcode"])
    nearest_layer(b, "nurseries", xy[np.isfinite(xy[:, 0])], "Ofsted's register, full and sessional day care")


def shapes_of(name):
    f = raw(f"plan-{name}")
    f = f[(f["end-date"].str.strip() == "") & (f["geometry"] != "")]
    import geopandas as gpd
    g = gpd.GeoSeries(shapely.from_wkt(f["geometry"].to_numpy(), on_invalid="ignore"), crs="EPSG:4326").to_crs("EPSG:27700")
    return shapely.make_valid(np.asarray(g))


def planning(b):
    f = raw("plan-listed-building")
    f = f[f["end-date"].str.strip() == ""]
    xy = f["point"].str.extract(r"POINT \(\s*(-?[\d.]+)\s+(-?[\d.]+)\s*\)").astype(float).dropna()
    x, y = TO_BNG.transform(xy[0].to_numpy(), xy[1].to_numpy())
    m = metres_to(b, np.column_stack([x, y]))
    compare(b, "local-character", (m <= 800).sum(1), "National Heritage List, listed buildings within 800 m on foot", only=b.at, absolute=2.0, relative=0.03)
    polys = polygons(b)
    areas = shapes_of("conservation-area")
    tree = shapely.STRtree(areas)
    e = []
    for i in b.at:
        hit = areas[tree.query(polys[i], predicate="intersects")]
        e.append(100 * shapely.area(shapely.intersection(shapely.union_all(hit), polys[i])) / polys[i].area if len(hit) else 0.0)
    compare(b, "conservation-areas", e, "planning.data.gov.uk outlines over the hex cell", only=b.at, absolute=2.0)
    parts = np.concatenate([shapes_of(n) for n in ("local-nature-reserve", "national-nature-reserve", "site-of-special-scientific-interest", "ancient-woodland")])
    tree = shapely.STRtree(parts)
    e = []
    for i in b.at:
        disc = shapely.buffer(polys[i], 800, quad_segs=32)
        hit = parts[tree.query(disc, predicate="intersects")]
        e.append(100 * shapely.area(shapely.intersection(shapely.union_all(hit), disc)) / disc.area if len(hit) else 0.0)
    compare(b, "nature-sites", e, "four kinds of protected site within 800 m of the hex cell", only=b.at, absolute=2.0)


def green(b):
    """An outside check: parks of OS Open Greenspace and OpenStreetMap, entered where a path is."""
    import geopandas as gpd
    net = network(b)
    files = sorted(RAW.glob("green-*.parquet"))
    site = next(gpd.read_parquet(p) for p in files if "site" in p.name)
    points = next(gpd.read_parquet(p) for p in files if "access" in p.name)
    layer = "nearest-green-space" if "nearest-green-space" in b.layers else "walk-to-green-space"
    old = layer == "walk-to-green-space"
    # The older method took parks and playing fields, by their mapped gates alone.
    parks = site[site["function"].isin(["Public Park Or Garden", "Playing Field"] if old else ["Public Park Or Garden"]) & (site.geometry.area >= 20_000)]
    ids = next(c for c in points.columns if "site" in c.lower() and "ref" in c.lower())
    own = next(c for c in site.columns if c.lower() == "id")
    kind = next((c for c in points.columns if "access" in c.lower() and "type" in c.lower()), None)
    if kind:
        points = points[points[kind].str.contains("Pedestrian", na=False)]
    gates = points[points[ids].isin(parks[own])]
    shapes = np.asarray(parks.geometry)
    tree = shapely.STRtree(shapes)
    node, _ = tree.query(shapely.points(net.xy), predicate="within")
    xy = np.column_stack([gates.geometry.x, gates.geometry.y])
    if not old:
        xy = np.vstack([xy, net.xy[np.unique(node)]])
    v = net.nearest(xy, b.xy)
    if old:
        compare(b, layer, v, "the older method: gates of OS parks and playing fields of 2 ha", absolute=1.0, relative=0.10)
    else:
        p = b.cells[b.layers[layer]["column"]].to_numpy(float)
        note(f"{layer}: the bundle's walk is shorter than to an OS park of 2 ha by over 1 minute in {int((p < v - 1).sum()):,} hex cells (its other sources), longer in {int((p > v + 1).sum()):,}.")
    col = b.layers[layer]["column"]
    pub = b.cells[col].to_numpy(float)
    far = np.isfinite(pub) & (pub > v + 2) & (pub > 1.15 * v)
    results.append({"layer": f"{layer}: never further than an OS park of 2 ha", "how": "one-sided", "compared": int(np.isfinite(pub).sum()), "mismatches": int(far.sum()), "sample mismatches": int(far[b.at].sum()), "tolerance": "+2 min or 15%", "status": "ok" if not far.any() else "differs"})
    for i in np.flatnonzero(far)[:12]:
        note(f"green space further than an OS park: {b.ids[i]} {b.cells['area'].iloc[i]} bundle {pub[i]:.1f}, OS park {v[i]:.1f}")
    if "large-park-walk" in b.layers:
        big = gates[gates[ids].isin(parks.loc[parks.geometry.area >= 20 * 10_000, own])]
        shapes = np.asarray(parks.loc[parks.geometry.area >= 20 * 10_000].geometry)
        node, _ = shapely.STRtree(shapes).query(shapely.points(net.xy), predicate="within")
        v = net.nearest(np.vstack([np.column_stack([big.geometry.x, big.geometry.y]), net.xy[np.unique(node)]]), b.xy)
        pub = b.cells[b.layers["large-park-walk"]["column"]].to_numpy(float)
        far = np.isfinite(pub) & (pub > v + 2) & (pub > 1.15 * v)
        results.append({"layer": "large-park-walk: never further than an OS park of 20 ha", "how": "one-sided", "compared": int(np.isfinite(pub).sum()), "mismatches": int(far.sum()), "tolerance": "+2 min or 15%", "status": "ok" if not far.any() else "differs"})
        for i in np.flatnonzero(far)[:12]:
            note(f"large park further than an OS park of 20 ha: {b.ids[i]} {b.cells['area'].iloc[i]} bundle {pub[i]:.1f}, OS park {v[i]:.1f}")


# ---------------------------------------------------------------- prices, rent and travel

def ppd(full=False):
    folder = ROOT / "tmp" if full else RAW
    name = "pp-full-" if full else "pp-"
    f = pd.concat([pd.read_parquet(folder / f"{name}{y}.parquet") for y in (2018, 2019, 2020, 2021, 2024, 2025, 2026)])
    f = f[(f["category"] == "A") & f["type"].isin(list("DSTF")) & (f["status"] != "D")].copy()
    f["price"], f["date"] = f["price"].astype(float), pd.to_datetime(f["date"].str[:10])
    return f


def pooled_median(b, at, value, minimum, steps=2):
    order = np.argsort(at, kind="stable")
    at, value = np.asarray(at)[order], np.asarray(value, float)[order]
    ring = b.near(steps)
    lo, hi = np.searchsorted(at, np.arange(ring.shape[1])), np.searchsorted(at, np.arange(ring.shape[1]), side="right")
    out = np.full(len(b.ids), np.nan)
    for i in range(len(b.ids)):
        v = [value[lo[j]:hi[j]] for j in ring.indices[ring.indptr[i]:ring.indptr[i + 1]]]
        v = np.concatenate(v)
        if len(v) >= minimum:
            out[i] = np.median(v)
    return out


def sales(b, f=None):
    f = ppd() if f is None else f
    cp = raw("codepoint")
    cp = cp[cp["quality"] < 90]
    lng, lat = FROM_BNG.transform(cp["x"].to_numpy(float), cp["y"].to_numpy(float))
    cell = dict(zip(cp["postcode"].str.replace(" ", ""), b.locate_near(lng, lat)))
    f["at"] = f["postcode"].str.replace(" ", "").map(cell).fillna(-1).astype(int)
    last = f["date"].max()
    residents = people(b)
    published = b.cells["sales_volume"].to_numpy(float)
    best = None
    for back in range(0, 4):  # the file grows each month: find the window that the bundle used
        end = (last.to_period("M") - back).end_time.normalize()
        w = f[(f["date"] <= end) & (f["date"] > end - pd.DateOffset(months=24))]
        e = pooled_rate(b, b.count(w["at"]), residents, 2.0)
        gap = float(np.nanmedian(np.abs(e - published)))
        say("sales window to", end.date(), len(w), gap)
        if best is None or gap < best[0]:
            best = (gap, end, w, e)
    _, end, w, e = best
    AREA["sales"] = f, end
    note(f"Sales: the file's last sale is {last.date()}; the bundle fits 24 months to {end.date()} best.")
    compare(b, "sales-volume", e, f"Price Paid Data, standard sales, 24 months to {end.date()}", absolute=0.3, relative=0.03)
    for layer, kinds in (("flat-price", ["F"]), ("house-price", ["D", "S", "T"])):
        q = w[w["type"].isin(kinds) & (w["at"] >= 0)]
        compare(b, layer, pooled_median(b, q["at"].to_numpy(), q["price"], 10), "Price Paid Data, median within two steps, 10 sales", relative=0.03)


def rent(b):
    from openpyxl import load_workbook
    book = load_workbook(RAW / "pipr.xlsx", read_only=True, data_only=True)
    head, latest = None, {}
    for r in book["Table 1"].iter_rows(values_only=True):
        if head is None:
            if r[0] == "Time period":
                head = [str(h) for h in r]
                at = next(i for i, h in enumerate(head) if h.lower().startswith("rental price") and "£" in h or h.lower() == "rental price")
            continue
        if isinstance(r[1], str) and r[1].startswith("E09") and isinstance(r[at], (int, float)):
            if r[1] not in latest or r[0] > latest[r[1]][0]:
                latest[r[1]] = (r[0], float(r[at]))
    note("ONS rents: column", head[at], "month", {v[0].strftime("%Y-%m") for v in latest.values()}, "boroughs", len(latest))
    owner = borough_codes(b)
    homes = b.cells["homes"].to_numpy(float)
    rent = b.cells["renting_cost"].to_numpy(float)
    if "epc-domestic" not in b.used["renting-cost"]:
        note("renting-cost: this bundle has the older method (the ONS's borough and district figures); the new one is compared when the bundle has it.")
    for code, (_, price) in sorted(latest.items()):
        own = np.array([o == code for o in owner]) & np.isfinite(rent) & (homes > 0)
        mean = float(np.average(rent[own], weights=homes[own]))
        rows.append({"layer": "renting-cost: borough mean", "cell": code, "borough": AREA["lad names"][code], "published": mean, "source": price, "gap": mean - price, "mismatch": abs(mean / price - 1) > 0.08})
    q = [r for r in rows if r["layer"] == "renting-cost: borough mean"]
    results.append({"layer": "renting-cost: borough mean", "how": "ONS average by borough against the mean of our cells by homes (all homes, not the rented ones)", "compared": len(q), "boroughs": len(q), "mismatches": sum(r["mismatch"] for r in q), "tolerance": "8%", "median gap": round(float(np.median([abs(r["gap"]) for r in q])), 1), "status": "ok" if not any(r["mismatch"] for r in q) else "differs"})


def reach(b):
    """Journeys through the bundle's own station tables: the arithmetic of jobs and culture within
    reach, and the four journeys of the default places against TfL's Journey Planner."""
    from common import bundle_dir
    t = b.manifest["travel"]
    links = pd.read_parquet(bundle_dir() / t["cell_stations"])
    n = t["station_count"]
    m = pd.read_parquet(bundle_dir() / t["matrix"])["minutes"].to_numpy(float).reshape(n, n)
    m[m >= t["unreachable"]] = np.inf
    cell, st, mi = links["cell"].to_numpy(int), links["station"].to_numpy(int), links["minutes"].to_numpy(float)
    order = np.lexsort((mi, cell))
    cell, st, mi = cell[order], st[order], mi[order]
    rank = pd.Series(cell).groupby(cell).cumcount().to_numpy()
    say("stations a cell:", np.bincount(cell).max(), "matrix symmetric:", np.allclose(np.where(np.isfinite(m), m, -1), np.where(np.isfinite(m.T), m.T, -1)))
    o = overture()
    culture = r"^(art_gallery|.*museum.*|theat(er|re)|performing_arts_venue|music_venue|jazz_and_blues_venue|comedy_club|opera_and_ballet|cinema|movie_theater|planetarium|cultural_center)$"
    v = o[o["category"].fillna("").str.contains(culture)]
    venues = b.count(b.locate(v["lng"], v["lat"]))
    work = jobs(b)
    a, c, times = [], [], {}
    for i in b.at:
        own = (cell == i) & (rank < 8)
        best = np.full(n, np.inf)
        for s, q in zip(st[own], mi[own]):
            best = np.minimum(best, q + m[s])
        total = np.full(len(b.ids), np.inf)
        ok = rank < 8
        np.minimum.at(total, cell[ok], best[st[ok]] + mi[ok])
        on_foot = np.hypot(*(b.xy - b.xy[i]).T) * t["street_factor"] / t["walk_metres_a_minute"]
        total = np.minimum(total, np.where(on_foot <= t["reach_minutes"], on_foot, np.inf))
        times[i] = total
        a.append(work[total <= 45].sum()); c.append(venues[total <= 30].sum())
    compare(b, "jobs-within-reach", a, "BRES jobs through the bundle's own station tables, 45 min", only=b.at, absolute=500, relative=0.05)
    if "jobs moved" in AREA:
        again = np.array([AREA["jobs moved"][times[i] <= 45].sum() for i in b.at])
        p = b.cells["jobs_within_reach"].to_numpy(float)[b.at]
        note(f"jobs-within-reach: with the bundle's own jobs, {int((np.abs(again - p) > np.maximum(500, 0.05 * again)).sum())} of the sample differ.")
    compare(b, "cultural-venues-in-reach", c, "Overture's venues through the bundle's own station tables, 30 min", only=b.at, absolute=3, relative=0.10)
    j = raw("tfl-journeys")
    j = j.pivot(index="cell", columns="place", values="minutes").dropna()
    at = np.array([b.position[c] for c in j.index if c in b.position])
    note(f"Journey Planner: {len(at)} cells with all four answers, for the day {raw('tfl-journeys')['day'].iloc[0]} at 08:30.")
    compare(b, "travel-time-to-places", j.mean(1).to_numpy(float), "TfL's Journey Planner, door to door, mean of the four places", only=at, absolute=6.0, relative=0.15)


def regeneration(b):
    f = pd.read_parquet(ROOT / "tmp" / "completions.parquet").dropna()
    f = f[f["gained"] > 0]
    n = f["gained"].to_numpy(float)
    e = [n[hit].sum() for hit in KDTree(f[["x", "y"]]).query_ball_point(b.xy, 1000)]
    compare(b, "regeneration", e, "Planning London Datahub, homes gained within 1 km, April 2020 to March 2025", absolute=5, relative=0.03)


def planned(b):
    """A rough outside estimate of the homes to come: permissions for 10 or more homes since 2014
    that are neither finished nor replaced nor lapsed, the largest of those within 100 m of each
    other. It knows nothing of finished homes in a part-built scheme, so it runs high."""
    if "planned-homes" not in b.layers:
        note("planned-homes: not in this bundle.")
        return
    f = pd.read_parquet(ROOT / "tmp" / "schemes.parquet")
    f["x"], f["y"] = pd.to_numeric(f["centroid_easting"], errors="coerce"), pd.to_numeric(f["centroid_northing"], errors="coerce")
    said = f["status"].str.strip().str.lower()
    ruled = f["decision"].str.strip().str.lower()
    live = said.isin(["commenced", "approved", "allowed"]) | (said.isin(["", "unknown"]) & ruled.isin(["approved", "allowed"]))
    started = said.eq("commenced") | (f["actual_commencement_date"] != "")
    decided = pd.to_datetime(f["decision_date"], format="%d/%m/%Y", errors="coerce")
    fresh = started | (decided > pd.Timestamp("2023-06-01"))
    minor = f["application_type_full"].str.lower().str.contains("reserved|lawful|discharge|condition")
    g = f[live & fresh & ~minor & (f["actual_completion_date"] == "") & f["x"].notna()].sort_values("homes", ascending=False).reset_index(drop=True)
    near = KDTree(g[["x", "y"]]).query_ball_point(g[["x", "y"]], 100)
    gone = np.zeros(len(g), bool)
    for i, hits in enumerate(near):
        if not gone[i]:
            for h in hits:
                gone[h] |= h > i
    g = g[~gone]
    n = g["homes"].to_numpy(float)
    e = np.array([n[hit].sum() for hit in KDTree(g[["x", "y"]]).query_ball_point(b.xy, 500)])
    compare(b, "planned-homes", e, "rough: live permissions in the Planning London Datahub within 500 m", absolute=50, relative=0.5)
    p = b.cells["planned_homes"].to_numpy(float)
    ok = np.isfinite(p)
    note(f"planned-homes: rank correlation with the rough estimate {pd.Series(p[ok]).corr(pd.Series(e[ok]), method='spearman'):.2f}; both zero {((p == 0) & (e == 0)).sum():,}, bundle zero but permissions near {((p == 0) & (e > 0)).sum():,}, bundle more than zero but none near {((p > 0) & (e == 0)).sum():,}; no value {(~ok).sum():,}.")


def small_tables(b):
    from common import bundle_dir
    t = b.manifest["travel"]
    p = pd.read_parquet(bundle_dir() / t["postcodes"])
    cp = raw("codepoint")
    lng, lat = FROM_BNG.transform(cp["x"].to_numpy(float), cp["y"].to_numpy(float))
    mine = pd.DataFrame({"lat": lat, "lng": lng}, index=cp["postcode"].str.replace(" ", ""))
    q = mine.reindex(p["postcode"].str.replace(" ", ""))
    metres = np.hypot((q["lat"].to_numpy() - p["lat"].to_numpy()) * 111_320, (q["lng"].to_numpy() - p["lng"].to_numpy()) * 69_300)
    both = np.isfinite(metres)
    results.append({"layer": "postcodes", "how": "Code-Point Open, the place of each postcode", "compared": int(both.sum()), "mismatches": int((metres[both] > 5).sum()), "tolerance": "5 m", "median gap": round(float(np.median(metres[both])), 2), "only bundle": int((~both).sum()), "status": "ok" if (metres[both] <= 5).all() else "differs"})
    s = pd.read_parquet(bundle_dir() / t["stations"])
    r = rail_stops().drop_duplicates("stop").set_index("stop").reindex(s["stop"])
    metres = np.hypot((r["lat"].to_numpy() - s["lat"].to_numpy()) * 111_320, (r["lng"].to_numpy() - s["lng"].to_numpy()) * 69_300)
    both = np.isfinite(metres)
    for k in np.flatnonzero(both & (metres > 20))[:12]:
        note(f"station {s['stop'].iloc[k]} {r['name'].iloc[k]}: {metres[k]:.0f} m apart; TfL's places for it:", rail_stops()[lambda f: f["stop"] == s["stop"].iloc[k]][["line", "lat", "lng"]].drop_duplicates(["lat", "lng"]).values.tolist())
    results.append({"layer": "stations", "how": "TfL's place of each station", "compared": int(both.sum()), "mismatches": int((metres[both] > 20).sum()), "tolerance": "20 m", "only bundle": int((~both).sum()), "status": "ok" if (metres[both] <= 20).all() else "differs"})
    [n["area"] for n in b.manifest["neighbourhoods"]]
    owner = borough_codes(b)
    same = [AREA["lad names"].get(o) == a for o, a in zip(owner, b.cells["area"]) if o and a]
    note(f"The borough of each cell's neighbourhood is the borough of its centre in {sum(same):,} of {len(same):,} cells.")


LAYERS = [service_level, census, work, crime, collisions, broadband, by_borough, life_expectancy, turnout, landcover, noise, flood,
          stations, buses, docks, tracks, step_free, amenities, hygiene, health, schools, walks_outside, nurseries, planning, green, sales, rent, reach, regeneration, planned, small_tables]


def write():
    OUT.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(results).to_csv(OUT / "layers.csv", index=False)
    pd.DataFrame(rows).to_csv(OUT / "values.csv", index=False)


def run(b, tasks):
    for task in tasks:
        start = time.time()
        try:
            task(b)
        except Exception as error:
            results.append({"layer": task.__name__, "status": f"not checked: {type(error).__name__}: {str(error)[:200]}"})
            say(f"{task.__name__} FAILED", traceback.format_exc()[-1500:])
        say(f"[{task.__name__}] {time.time() - start:.0f}s")
        write()


def summary(b, name="summary.md"):
    status = json.loads((RAW / "status.json").read_text()) if (RAW / "status.json").exists() else {}
    if (RAW / "overture.json").exists():
        note("Overture:", (RAW / "overture.json").read_text())
    known = {r["layer"].split(":")[0].split(" (")[0] for r in results}
    lines = [f"# Audit of bundle {b.manifest['version']}", "", f"{len(b.sample)} sampled hex cells in {b.cells.loc[b.sample, 'area'].nunique()} areas; layers worked out for every cell where that is cheap.", "",
             "| Layer | Source and method | Compared | Mismatches | In sample | Tolerance | Median gap | 95% gap | Only source | Only bundle | Status |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    f = lambda v: "" if v is None or v != v else str(v)
    lines += ["| " + " | ".join(f(r.get(k)) for k in ("layer", "how", "compared", "mismatches", "sample mismatches", "tolerance", "median gap", "95% gap", "only source", "only bundle", "status")) + " |" for r in results]
    lines += ["", "Layers in the bundle that this run did not reach: " + ", ".join(sorted(set(b.layers) - known)), "", "## Notes", ""] + [f"- {n}" for n in notes]
    lines += ["", "## Downloads", ""] + [f"- {k}: {v}" for k, v in status.items() if v != "ok" and k not in ("sample", "bundle")]
    (OUT / name).write_text("\n".join(lines) + "\n", encoding="utf-8")
    for line in lines:
        print(line)
    print("VALUES that differ, the largest first")
    v = pd.DataFrame(rows)
    v = v[v["mismatch"].astype(bool)]
    for layer, g in v.groupby("layer", sort=False):
        g = g.reindex(g["gap"].abs().sort_values(ascending=False).index) if "gap" in g else g
        for r in g.head(9).itertuples():
            f = lambda x: f"{x:.3f}" if isinstance(x, float) else str(x)[:150]
            print("V|", layer, "|", r.cell, "|", r.borough, "|", f(r.published), "|", f(r.source))


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    chosen = [t for t in LAYERS if not sys.argv[1:] or t.__name__ in sys.argv[1:]]
    b = Bundle()
    run(b, chosen)
    summary(b)
