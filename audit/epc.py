"""The layers that need the register of energy certificates: prices per square metre, energy
efficiency, building age, houses and flats, and rent.

The register names addresses, so nothing read from it is saved, printed or uploaded: only the
comparisons by hex cell leave this script. Run after `fetch.py codepoint boundaries census prices
rents voa`.
"""

import io
import os
import re
import time
import zipfile

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pacsv
import requests

import compare as c
from common import FROM_BNG, OUT, RAW, ROOT, save, say

URL = "https://api.get-energy-performance-data.communities.gov.uk/api/files/domestic/csv"
COLUMNS = ["address1", "address2", "address3", "postcode", "current_energy_efficiency", "construction_age_band",
           "tenure", "property_type", "lodgement_date", "uprn", "total_floor_area"]
SAME = {"ST": "STREET", "RD": "ROAD", "AVE": "AVENUE", "LN": "LANE", "CT": "COURT", "DR": "DRIVE", "GDNS": "GARDENS", "PL": "PLACE",
        "SQ": "SQUARE", "CRES": "CRESCENT", "TER": "TERRACE", "GRN": "GREEN", "PK": "PARK", "HSE": "HOUSE", "CL": "CLOSE", "BLDGS": "BUILDINGS"}
IDLE = {"FLAT", "APARTMENT", "APT", "UNIT", "THE", "LONDON", ""}


def ordered(text):
    return tuple(w for w in (SAME.get(x, x) for x in re.split(r"[^A-Z0-9]+", text.upper())) if w not in IDLE)


def words(text):
    return frozenset(ordered(text))


def register() -> pd.DataFrame:
    target = ROOT / "tmp" / "epc.zip"
    if not target.exists():
        reply = requests.get(URL, headers={"Authorization": f"Bearer {os.environ['EPC_TOKEN']}", "Accept": "application/json"}, allow_redirects=False, timeout=60)
        if reply.status_code != 302:
            raise RuntimeError(f"the certificate service answered {reply.status_code}")
        save(reply.headers["location"], target, timeout=900)
    say("register", round(target.stat().st_size / 1e9, 1), "GB")
    cp = set(c.raw("codepoint")["postcode"].str.replace(" ", ""))
    known = pa.array(sorted(cp))
    frames = []
    with zipfile.ZipFile(target) as z:
        for name in sorted(n for n in z.namelist() if n.startswith("certificates-")):
            start, kept = time.time(), 0
            with z.open(name) as file:
                reader = pacsv.open_csv(
                    io.BufferedReader(file, 1 << 24), read_options=pacsv.ReadOptions(block_size=1 << 25), parse_options=pacsv.ParseOptions(newlines_in_values=True),
                    convert_options=pacsv.ConvertOptions(include_columns=COLUMNS, column_types={k: pa.string() for k in COLUMNS}))
                for batch in reader:
                    t = pa.Table.from_batches([batch])
                    post = pc.replace_substring(pc.utf8_upper(pc.fill_null(t["postcode"], "")), " ", "")
                    t = t.set_column(t.schema.get_field_index("postcode"), "postcode", post).filter(pc.is_in(post, known))
                    if len(t):
                        frames.append(t); kept += len(t)
            say(name, kept, f"{time.time() - start:.0f}s")
    f = pa.concat_tables(frames).to_pandas().fillna("")
    f["text"] = f["address1"] + " " + f["address2"] + " " + f["address3"]
    f["home"] = np.where(f["uprn"].str.strip() != "", f["uprn"], f["postcode"] + "|" + f["text"].str.upper().str.replace(r"[^A-Z0-9]+", " ", regex=True).str.strip())
    return f.drop(columns=["address1", "address2", "address3"])


def year(text):
    t = str(text).split(":")[-1].strip().lower()
    n = [int(x) for x in re.findall(r"\d{4}", t)]
    if not n:
        return np.nan
    if "before" in t or t.startswith("pre-"):
        return n[0] - 20.0
    if "onward" in t or t.startswith("post-"):
        return n[0] + 3.0
    return float(np.mean(n[:2]))


def cells_of(b, postcodes):
    cp = c.raw("codepoint")
    cp = cp[cp["quality"] < 90]
    lng, lat = FROM_BNG.transform(cp["x"].to_numpy(float), cp["y"].to_numpy(float))
    look = pd.Series(b.locate_near(lng, lat), index=cp["postcode"].str.replace(" ", ""))
    return pd.Series(postcodes).map(look).fillna(-1).astype(int).to_numpy()


def matched_prices(f, sales):
    """The price per square metre of each sale: the certificate at its postcode whose words hold
    all of the sale's words, the closest one where several do."""
    f = f[["postcode", "text", "home", "total_floor_area"]].assign(area=pd.to_numeric(f["total_floor_area"], errors="coerce"))
    f = f[f["postcode"].isin(set(sales["postcode"])) & (f["area"] > 0)]
    f = f.groupby(["postcode", "home"], sort=False).agg(text=("text", "last"), area=("area", "median")).reset_index()
    groups = {p: [(words(t), a, ordered(t)) for t, a in zip(g["text"], g["area"])] for p, g in f.groupby("postcode", sort=False)}
    out = np.full(len(sales), np.nan)
    for i, (p, saon, paon, street) in enumerate(sales[["postcode", "saon", "paon", "street"]].itertuples(index=False)):
        w = words(f"{saon} {paon} {street}")
        line = ordered(f"{saon} {paon} {street}")
        # "Flat 1, 12 High Street" and "Flat 12, 1 High Street" have the same words: the order tells.
        near = [(len(v - w) + (0 if o[: len(line)] == line else 0.5), a) for v, a, o in groups.get(p, []) if w <= v]
        if not near:
            short = words(f"{saon} {paon}")
            near = [(len(v - short), a) for v, a, _ in groups.get(p, []) if short <= v and any(x.isdigit() for x in short)]
        if near:
            best = min(n for n, _ in near)
            tied = [a for n, a in near if n == best]
            if best <= 4 and max(tied) <= 1.2 * min(tied):
                out[i] = np.median(tied)
    out[(out < 10) | (out > 500)] = np.nan
    return sales["price"].to_numpy(float) / out


def layers(b):
    f = register()
    f["at"] = cells_of(b, f["postcode"])
    latest = f.sort_values("lodgement_date", kind="stable").drop_duplicates("home", keep="last")
    latest = latest[latest["at"] >= 0]
    c.compare(b, "homes", b.count(latest["at"]), "homes with a certificate, at their postcode's centre", column="homes", absolute=3, relative=0.03)
    sap = pd.to_numeric(latest["current_energy_efficiency"], errors="coerce").to_numpy(float)
    ok = sap > 0
    c.compare(b, "energy-efficiency", c.pooled_median(b, latest["at"].to_numpy()[ok], sap[ok], 30, 1), "energy certificates, median SAP within one step", absolute=1.0)
    built = np.array([year(t) for t in latest["construction_age_band"]])
    ok = np.isfinite(built)
    # The bands in words, with no address: how many homes each has, and the year it stands for here.
    bands = latest["construction_age_band"].str.split(":").str[-1].str.strip()
    c.note("Age bands of the homes and their years here:", {k: (int(n), year(k)) for k, n in bands.value_counts().head(45).items()})
    c.compare(b, "building-age", c.pooled_median(b, latest["at"].to_numpy()[ok], built[ok], 30, 1), "energy certificates, median year within one step", absolute=2.0)
    mine = c.pooled_median(b, latest["at"].to_numpy()[ok], built[ok], 30, 1)
    gap = b.cells["building_age"].to_numpy(float) - mine
    odd = bands.str.lower().str.match(r"(pre|post)-").to_numpy()
    less = c.pooled_median(b, latest["at"].to_numpy()[ok & ~odd], built[ok & ~odd], 30, 1)
    p = b.cells["building_age"].to_numpy(float)
    c.note(f"building-age: {int((ok & odd).sum())} homes have the band 'Pre-1900' or 'Post-2006'. With them {int((np.abs(p - mine) > 2).sum())} hex cells differ and {int((np.isfinite(mine) & ~np.isfinite(p)).sum())} have a value only here; without them {int((np.abs(p - less) > 2).sum())} and {int((np.isfinite(less) & ~np.isfinite(p)).sum())}.")
    c.note("building-age: gaps of the hex cells that differ, bundle less audit:", pd.Series(gap[np.abs(gap) > 2]).round(1).value_counts().head(8).to_dict())
    c.write()

    c.sales(b, c.ppd(full=True))
    sales, end = c.AREA["sales"]
    sales["postcode"] = sales["postcode"].str.replace(" ", "")
    now = sales[(sales["date"] <= end) & (sales["date"] > end - pd.DateOffset(months=24)) & (sales["at"] >= 0)].copy()
    old_end = end - pd.DateOffset(years=5)
    old = sales[(sales["date"] <= old_end) & (sales["date"] > old_end - pd.DateOffset(months=24)) & (sales["at"] >= 0)].copy()
    for t in (now, old):
        t["m2"] = matched_prices(f, t)
    c.note(f"Sales matched to a certificate by the audit's own rule: {now['m2'].notna().mean():.1%} of {len(now):,}, and {old['m2'].notna().mean():.1%} of the older {len(old):,}.")
    price, before = (c.pooled_median(b, t.loc[t["m2"].notna(), "at"].to_numpy(), t.loc[t["m2"].notna(), "m2"], 20) for t in (now, old))
    c.compare(b, "buying-cost", price, "Price Paid Data over certificates' floor areas, two steps, 20 sales", relative=0.04)
    c.compare(b, "price-trend", 100 * (price / before - 1), "the same, against five years before", absolute=5.0)
    c.write()

    kind = latest["property_type"].str.lower()
    house = kind.str.contains("house|bungalow").to_numpy()
    if "houses" in b.layers:
        houses(b, latest, house)
    rent(b, latest, price)


def houses(b, latest, house):
    with zipfile.ZipFile(RAW / "voa.zip") as z:
        t = pd.read_csv(z.open(next(n for n in z.namelist() if n.endswith(".csv"))), dtype=str, encoding="utf-8-sig")
    t = t[(t["geography"] == "LSOA") & (t["band"] == "All")].set_index("ecode")
    num = lambda k: t[k].map(lambda v: 2.0 if v == "[c]" else float(v))
    whole = pd.DataFrame({"h": num("bungalow_total") + num("house_terraced_total") + num("house_semi_total") + num("house_detached_total"), "f": num("flat_mais_total")})
    import shapely
    oa = c.geo("oa")[["LSOA21CD", "geometry"]].dissolve(by="LSOA21CD", as_index=False)
    cp = c.raw("codepoint"); cp = cp[cp["quality"] < 90]
    tree = shapely.STRtree(np.asarray(oa.geometry))
    p, a = tree.query(shapely.points(cp[["x", "y"]].to_numpy(float)), predicate="within")
    area = pd.Series(oa["LSOA21CD"].to_numpy()[a], index=cp["postcode"].str.replace(" ", "").to_numpy()[p])
    area = area[~area.index.duplicated()]
    q = pd.DataFrame({"at": latest["at"].to_numpy(), "lsoa": latest["postcode"].map(area).to_numpy(), "house": house})
    q = q[q["lsoa"].notna()]
    n = q.groupby(["lsoa", "house"]).size().unstack(fill_value=0).reindex(columns=[False, True], fill_value=0)
    each_h, each_f = whole["h"].reindex(n.index) / n[True].where(n[True] > 0), whole["f"].reindex(n.index) / n[False].where(n[False] > 0)
    w = np.where(q["house"], q["lsoa"].map(each_h), q["lsoa"].map(each_f)).astype(float)
    w = np.nan_to_num(w)
    h, total = b.count(q["at"], w * q["house"]), b.count(q["at"], w)
    c.compare(b, "houses", np.where(total > 0, 100 * h / np.maximum(total, 1e-9), np.nan), "VOA by LSOA, shared by certificates", absolute=3.0)


def rent(b, latest, price):
    """The published rent averaged over the privately rented homes of each borough against the ONS's
    average for it, and the rent's order within a borough against the price of homes."""
    from openpyxl import load_workbook
    private = latest["tenure"].str.lower().str.contains("private").to_numpy()
    n = b.count(latest["at"].to_numpy()[private])
    book = load_workbook(RAW / "pipr.xlsx", read_only=True, data_only=True)
    found = {}
    for r in book["Table 1"].iter_rows(values_only=True):
        if isinstance(r[1], str) and r[1].startswith("E09") and isinstance(r[7], (int, float)) and (r[1] not in found or r[0] > found[r[1]][0]):
            found[r[1]] = (r[0], float(r[7]))
    owner = c.borough_codes(b)
    rents = b.cells["renting_cost"].to_numpy(float)
    bad = []
    for code, (_, ons) in found.items():
        own = np.array([o == code for o in owner]) & np.isfinite(rents) & (n > 0)
        mean = float(np.average(rents[own], weights=n[own]))
        k = own & np.isfinite(price)
        r = float(np.corrcoef(np.log(rents[k]), np.log(price[k]))[0, 1]) if np.ptp(rents[k]) > 0 else np.nan
        c.rows.append({"layer": "renting-cost: borough mean over rented homes", "cell": code, "borough": c.AREA["lad names"][code], "published": mean, "source": ons, "gap": mean - ons, "correlation": r, "mismatch": abs(mean / ons - 1) > 0.02})
        bad.append(abs(mean / ons - 1))
    c.results.append({"layer": "renting-cost: borough mean over rented homes", "how": "ONS average rent by borough", "compared": len(bad), "boroughs": len(bad), "mismatches": int(sum(x > 0.02 for x in bad)), "tolerance": "2%", "median gap": round(float(np.median(bad)), 4), "status": "ok" if max(bad) <= 0.02 else "differs"})


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    b = c.Bundle()
    c.run(b, [layers])
    c.summary(b, "summary-epc.md")
    for name in ("layers", "values"):
        (OUT / f"{name}.csv").rename(OUT / f"{name}-epc.csv")
