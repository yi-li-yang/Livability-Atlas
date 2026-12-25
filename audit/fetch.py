"""Downloads what the audit compares with, each source once, and keeps only London's part.

A source that fails is recorded in raw/status.json and does not stop the others.
"""

import io
import json
import os
import re
import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import duckdb
import h3
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.csv as pacsv

from common import BOX, DEGREES, RAW, get, load_bundle, sample, save, say

TMP = RAW.parent / "tmp"
NOMIS = "https://www.nomisweb.co.uk"
ARC = "https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/"


def in_box(x, y):
    return (x >= BOX[0]) & (x <= BOX[2]) & (y >= BOX[1]) & (y <= BOX[3])


def keep(frame: pd.DataFrame, name: str) -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(RAW / f"{name}.parquet")


def arcgis(service: str, fields: str, name: str, where: str = "1=1", base: str = ARC, extra: dict | None = None):
    features: list = []
    while True:
        body = get(
            base + service,
            params={
                "where": where, "geometry": ",".join(str(int(b)) for b in BOX),
                "geometryType": "esriGeometryEnvelope", "inSR": 27700, "outSR": 27700,
                "spatialRel": "esriSpatialRelIntersects", "outFields": fields,
                "returnGeometry": "true", "resultOffset": len(features),
                "resultRecordCount": 1000, "f": "geojson",
            } | (extra or {}),
        ).json()
        if "error" in body:
            raise ValueError(str(body["error"]))
        features += body["features"]
        if not body["features"] or not body.get("properties", {}).get("exceededTransferLimit"):
            break
    (RAW / f"{name}.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": features}))


def codepoint():
    path = save("https://api.os.uk/downloads/v1/products/CodePointOpen/downloads?area=GB&format=CSV&redirect", TMP / "codepoint.zip")
    frames = []
    with zipfile.ZipFile(path) as z:
        for n in z.namelist():
            if re.search(r"Data/CSV/[a-z]+\.csv$", n, re.I):
                f = pd.read_csv(z.open(n), header=None, usecols=[0, 1, 2, 3], names=["postcode", "quality", "x", "y"], dtype={0: str})
                frames.append(f[in_box(f["x"], f["y"])])
    keep(pd.concat(frames, ignore_index=True), "codepoint")


def boundaries():
    arcgis("OA_2021_EW_BGC_V2_RUC/FeatureServer/0/query", "OA21CD,LSOA21CD", "oa")
    arcgis("Wards_December_2022_Boundaries_UK_BGC/FeatureServer/0/query", "WD22CD,WD22NM,LAD22NM", "wards")
    arcgis("Local_Authority_Districts_DEC_2025_Boundaries_UK_BGC/FeatureServer/0/query", "LAD25CD,LAD25NM", "lads")
    arcgis("MSOA_2021_EW_BFE_V8_RUC/FeatureServer/3/query", "MSOA21CD", "msoa", extra={"geometryPrecision": 1})


def census():
    for table in ("001", "007a", "004", "019", "021", "030"):
        path = save(f"{NOMIS}/output/census/2021/census2021-ts{table}.zip", TMP / f"ts{table}.zip")
        with zipfile.ZipFile(path) as z:
            name = next(n for n in z.namelist() if n.lower().endswith("-oa.csv"))
            f = pd.read_csv(z.open(name))
        keep(f, f"ts{table}")


def bres():
    for letter in ["total", *"CDEFGHIJKLMNOPQRS"]:
        code = 37748736 if letter == "total" else 150994945 + ord(letter) - ord("A")
        pages = []
        for offset in (0, 25000):
            url = (f"{NOMIS}/api/v01/dataset/NM_189_1.data.csv?geography=TYPE151&date=2024&industry={code}"
                   f"&employment_status=1&measure=1&measures=20100&select=geography_code,obs_value&recordoffset={offset}")
            text = get(url).text
            if text.strip():
                pages.append(pd.read_csv(io.StringIO(text)))
        keep(pd.concat(pages, ignore_index=True), f"bres-{letter}")


def ptal():
    path = save("https://data.london.gov.uk/download/24rz6/514d2847-94a8-4b9d-8a70-fdded01719a0/2015%20%20PTALs%20Grid%20Values.zip", TMP / "ptal.zip")
    with zipfile.ZipFile(path) as z:
        name = next(n for n in z.namelist() if "Grid Values" in n and n.endswith(".xlsx"))
        f = pd.read_excel(io.BytesIO(z.read(name)), sheet_name="Query1", dtype=object)
    f = f[["X", "Y", "PTAL2015"]]
    f = pd.DataFrame({"x": f["X"].astype(float), "y": f["Y"].astype(float), "band": f["PTAL2015"].map(str)})
    keep(f, "ptal")


def council_tax():
    path = save("https://assets.publishing.service.gov.uk/media/69de1fa63e81003ae0422508/Tables_1-9_2026-27.ods", RAW / "council-tax.ods")
    say("council tax file", path.stat().st_size)


def prices():
    for year in (2018, 2019, 2020, 2021, 2024, 2025, 2026):
        path = save(f"https://price-paid-data.publicdata.landregistry.gov.uk/pp-{year}.csv", TMP / f"pp-{year}.csv", timeout=600)
        names = ["id", "price", "date", "postcode", "type", "new", "tenure", "paon", "saon", "street", "locality", "town", "district", "county", "category", "status"]
        f = pd.read_csv(path, header=None, names=names, dtype=str, keep_default_na=False)
        cp = set(pd.read_parquet(RAW / "codepoint.parquet")["postcode"].str.replace(" ", ""))
        f = f[f["postcode"].str.replace(" ", "").isin(cp)]
        # The addresses stay in tmp/, which is never uploaded: only the match to certificates needs them.
        f.to_parquet(TMP / f"pp-full-{year}.parquet")
        keep(f[["price", "date", "postcode", "type", "category", "status"]], f"pp-{year}")
        path.unlink()


def rents():
    base = "https://www.ons.gov.uk/file?uri=/economy/inflationandpriceindices/"
    name = "priceindexofprivaterentsukmonthlypricestatistics"
    save(f"{base}datasets/{name}/21october2026/{name}.xlsx", RAW / "pipr.xlsx", timeout=600)


def ons_small():
    name = "healthstatelifeexpectancyestimatesformiddlelayersuperoutputareasenglandandwales"
    save("https://www.ons.gov.uk/file?uri=/peoplepopulationandcommunity/healthandsocialcare/healthandlifeexpectancies/"
         f"datasets/{name}/2019to2023/hslemsoa.xlsx", RAW / "hsle.xlsx")
    save("https://download.ons.gov.uk/downloads/datasets/wellbeing-local-authority/editions/time-series/versions/4.csv", RAW / "wellbeing.csv")


def voa():
    save("https://assets.publishing.service.gov.uk/media/6ab2566afe72ed1e2b02ee4c/CTSOP_3_1__1_.zip", RAW / "voa.zip")


def schools():
    for back in range(8):
        stamp = (date.today() - timedelta(days=back)).strftime("%Y%m%d")
        try:
            path = save(f"https://ea-edubase-api-prod.azurewebsites.net/edubase/downloads/public/edubasealldata{stamp}.csv", TMP / "gias.csv", tries=1)
            break
        except Exception:
            continue
    f = pd.read_csv(path, encoding="cp1252", dtype=str, keep_default_na=False)
    x, y = pd.to_numeric(f["Easting"], errors="coerce"), pd.to_numeric(f["Northing"], errors="coerce")
    f = f[in_box(x, y)]
    cols = [c for c in f.columns if c in {
        "URN", "LA (code)", "LA (name)", "EstablishmentNumber", "EstablishmentName", "EstablishmentStatus (name)",
        "EstablishmentTypeGroup (name)", "TypeOfEstablishment (name)", "PhaseOfEducation (name)", "Easting", "Northing",
        "StatutoryLowAge", "StatutoryHighAge", "Gender (name)", "ReligiousCharacter (name)", "AdmissionsPolicy (name)",
        "OpenDate", "CloseDate", "Postcode"}]
    keep(f[cols].assign(register=stamp), "gias")
    api = "https://api.education.gov.uk/statistics/v1/data-sets/{}/csv"
    ks4 = save(api.format("19e39901-a96c-be76-b9c2-6af54ae076d2"), TMP / "ks4.csv", timeout=600)
    t = pd.read_csv(ks4, dtype=str, keep_default_na=False, compression="gzip" if ks4.read_bytes()[:2] == b"\x1f\x8b" else None)
    say("ks4", list(t.columns)[:40])
    keep(t[t["breakdown"] == "Total"], "ks4")
    ks2 = save(api.format("019afee4-e5d0-72f9-9a8f-d7a1a56eac1d"), TMP / "ks2.csv", timeout=900)
    zipped = ks2.open("rb").read(2) == b"\x1f\x8b"
    parts = [c[(c["breakdown"] == "Total") & (c["subject"] == "Reading, writing and maths")]
             for c in pd.read_csv(ks2, dtype=str, keep_default_na=False, chunksize=500_000, compression="gzip" if zipped else None)]
    keep(pd.concat(parts), "ks2")
    info = save(api.format("019afee4-ba17-73cb-85e0-f88c101bb734"), TMP / "ks2i.csv")
    t = pd.read_csv(info, dtype=str, keep_default_na=False, compression="gzip" if info.read_bytes()[:2] == b"\x1f\x8b" else None)
    keep(t, "ks2-schools")


def ofsted():
    save("https://assets.publishing.service.gov.uk/media/6ad095a72de3184ccf8b818d/Management_information_-_state-funded_schools_-_latest_inspections_as_at_30_Sep_2026.csv", RAW / "ofsted.csv")
    path = save("https://assets.publishing.service.gov.uk/media/6973934c67ae94b3280137b4/Management_information_-_childcare_providers_and_inspections_-_most_recent_inspections_data_as_at_31_December_2025.csv", TMP / "childcare.csv")
    f = pd.read_csv(path, skiprows=2, encoding="latin-1", dtype=str, keep_default_na=False)
    keep(f[["Provider Type", "Provider Subtype", "Provider Postcode"]], "childcare")


def nhs():
    for name in ("epraccur", "ebranchs", "egdpprac"):
        save(f"https://www.odsdatasearchandexport.nhs.uk/api/getReport?report={name}", RAW / f"{name}.csv")
    p = save("https://files.digital.nhs.uk/2F/09F237/gp-reg-pat-prac-all.zip", TMP / "patients.zip")
    with zipfile.ZipFile(p) as z:
        f = pd.read_csv(z.open(next(n for n in z.namelist() if n.endswith(".csv"))), dtype=str, keep_default_na=False)
    keep(f[(f["TYPE"] == "GP") & (f["SEX"] == "ALL") & (f["AGE"] == "ALL")], "gp-patients")
    p = save("https://files.digital.nhs.uk/78/760FF2/GPWPracticeCSV.092026.zip", TMP / "workforce.zip")
    with zipfile.ZipFile(p) as z:
        f = pd.read_csv(z.open(next(n for n in z.namelist() if n.endswith("High level.csv"))), dtype=str, encoding="utf-8-sig", keep_default_na=False)
    keep(f[(f["STAFF_GROUP"] == "GP") & (f["MEASURE"] == "FTE")], "gp-workforce")
    p = save("https://www.gp-patient.co.uk/FileDownload/Download?fileRedirect=2026%2Fsurvey-results%2Fpractice-results%2Fpractice-data-csv%2FGPPS_2026_Practice_data_(weighted)_(csv)_PUBLIC.csv", TMP / "gpps.csv", timeout=600)
    keep(pd.read_csv(p, usecols=["ad_practicecode", "overallexp.pcteval", "overallexp.baseevaluw"], dtype=str), "gpps")


def ae():
    pages = {}
    for seed in ("SW1A 1AA", "RM1 3BD", "CR0 1NX", "HA1 1BA", "EN1 3ES", "KT1 1EU", "DA1 1DR", "WD17 1NA", "SL1 1XY", "TN13 1HU", "RH1 1HA"):
        time.sleep(1.5)
        pages[seed] = get(f"https://www.nhs.uk/service-search/find-an-accident-and-emergency-service/results?location={seed.replace(' ', '%20')}").text
    (RAW / "ae-pages.json").write_text(json.dumps(pages), encoding="utf-8")


def ae_waits():
    base = "https://www.england.nhs.uk/statistics/wp-content/uploads/sites/2/"
    for i, name in enumerate(["2026/11/April-2026-Revised-12.11.26-CSV-28KB-aW27FD.csv", "2026/11/May-2026-Revised-12.11.26-CSV-28KB-Ea65dF.csv",
                 "2026/11/June-2026-Revised-12.11.26-CSV-28KB-Re79AS.csv", "2026/11/July-2026-Revised-12.11.26-CSV-28KB-ws81YT.csv",
                 "2026/11/August-2026-Revised-12.11.26-CSV-28KB-Pq49Sq.csv", "2026/10/September-2026-CSV-Re72Eh.csv", "2026/11/October-2026-CSV-WD35qg.csv"]):
        save(base + name, RAW / f"aewaits-{i + 4:02d}.csv")


def collisions():
    for year in (2022, 2023, 2024):
        p = save(f"https://data.dft.gov.uk/road-accidents-safety-data/dft-road-casualty-statistics-collision-{year}.csv", TMP / f"col-{year}.csv")
        f = pd.read_csv(p, usecols=lambda c: c in {"longitude", "latitude", "collision_severity", "local_authority_ons_district"}, dtype=str)
        keep(f, f"collisions-{year}")


def elections():
    save("https://data.london.gov.uk/download/e16o8/a797f5c7-02a3-4a76-9629-b96b132a0b21/Local%20Elections%20Report.pdf", RAW / "elections.pdf")


def planning():
    for name in ("listed-building", "conservation-area", "local-nature-reserve", "national-nature-reserve", "site-of-special-scientific-interest", "ancient-woodland"):
        p = save(f"https://files.planning.data.gov.uk/dataset/{name}.csv", TMP / f"{name}.csv", timeout=900)
        t = pacsv.read_csv(p, read_options=pacsv.ReadOptions(block_size=1 << 28), parse_options=pacsv.ParseOptions(newlines_in_values=True),
                           convert_options=pacsv.ConvertOptions(include_columns=["entity", "name", "geometry", "point", "end-date"],
                                                                column_types={c: pa.string() for c in ("entity", "name", "geometry", "point", "end-date")}))
        f = t.to_pandas().fillna("")
        xy = f["point"].str.extract(r"POINT \(\s*(-?[\d.]+)\s+(-?[\d.]+)\s*\)").astype(float)
        near = (xy[0] > DEGREES[0] - 0.1) & (xy[0] < DEGREES[2] + 0.1) & (xy[1] > DEGREES[1] - 0.1) & (xy[1] < DEGREES[3] + 0.1)
        blank = xy[0].isna()
        say(name, len(f), "rows,", int(near.sum()), "near,", int(blank.sum()), "without a point")
        keep(f[near | (blank & (f["geometry"] != ""))].reset_index(drop=True), f"plan-{name}")
        p.unlink()


def worldcover():
    import rasterio
    from rasterio.windows import from_bounds
    for tile in ("N51W003", "N51E000"):
        url = f"https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_{tile}_Map.tif"
        with rasterio.open(url) as src:
            west, east = max(DEGREES[0], src.bounds.left), min(DEGREES[2], src.bounds.right)
            w = from_bounds(west, DEGREES[1], east, DEGREES[3], src.transform).round_offsets().round_lengths()
            data = src.read(1, window=w)
            t = src.window_transform(w)
        np.savez_compressed(RAW / f"worldcover-{tile}.npz", data=data, west=t.c, north=t.f, step=t.a)


def worldcover_date():
    out = {}
    for tile in ("N51W003", "N51E000"):
        r = get(f"https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_{tile}_Map.tif", headers={"Range": "bytes=0-0"})
        out[tile] = {k: r.headers.get(k) for k in ("Last-Modified", "ETag", "Content-Range")}
    (RAW / "worldcover-date.json").write_text(json.dumps(out))


def worldcover_third():
    """The same map as the pipeline asks for it: a third of the pixels each way, in one read. The
    file holds smaller copies of itself, and a library may answer from one of those."""
    import rasterio
    from rasterio.windows import from_bounds
    _, cells = load_bundle()
    edge = 2 * h3.average_hexagon_edge_length(9, unit="m") / 111_320.0
    area = cells["lng"].min() - edge, cells["lat"].min() - edge, cells["lng"].max() + edge, cells["lat"].max() + edge
    for tile in ("N51W003", "N51E000"):
        with rasterio.open(f"https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_{tile}_Map.tif") as src:
            box = max(area[0], src.bounds.left), max(area[1], src.bounds.bottom), min(area[2], src.bounds.right), min(area[3], src.bounds.top)
            w = from_bounds(*box, transform=src.transform).round_offsets().round_lengths()
            rows, cols = int(w.height) // 3, int(w.width) // 3
            data = src.read(1, window=w, out_shape=(rows, cols))
            t = src.window_transform(w)
            say("worldcover", tile, "smaller copies", src.overviews(1), src.tags(ns="IMAGE_STRUCTURE"), src.tags(1), src.tags(ns="COG") if "COG" in src.tag_namespaces() else "")
            np.savez_compressed(RAW / f"worldcover-third-{tile}.npz", data=data, west=t.c, north=t.f, step_x=t.a * w.width / cols, step_y=-t.e * w.height / rows)


def pinned_release() -> str:
    """The release of Overture that the pipeline on main reads, or this branch's copy of it."""
    path = "pipeline/src/atlas/datasets/world/overture.py"
    try:
        text = get(f"https://raw.githubusercontent.com/yi-li-yang/livability-atlas/main/{path}", tries=2).text
    except Exception:
        text = (Path(__file__).parents[1] / path).read_text(encoding="utf-8")
    named = re.search(r'^RELEASE = "([^"]+)"', text, re.M)
    return named.group(1) if named else "newest"  # since pull request 183 it takes the newest


def overture():
    """The pinned release, or the first later one that Overture still serves: it removes a release
    after about two months."""
    pinned = pinned_release()
    listing = get("https://overturemaps-us-west-2.s3.us-west-2.amazonaws.com/?list-type=2&prefix=release/&delimiter=/").text
    releases = sorted(re.findall(r"<Prefix>release/([^/<]+)/</Prefix>", listing))
    release = pinned if pinned in releases else next(iter([r for r in releases if r > pinned] or releases[-1:]))  # "newest" sorts after every date
    say("overture: pinned", pinned, "served now", releases, "read", release)
    (RAW / "overture.json").write_text(json.dumps({"pinned": pinned, "served": releases, "read": release}))
    con = duckdb.connect()
    con.sql("SET enable_progress_bar=false; INSTALL httpfs; LOAD httpfs; SET s3_region='us-west-2';")
    con.sql(f"""COPY (SELECT id, bbox.xmin AS lng, bbox.ymin AS lat, names.primary AS name, taxonomy.primary AS category,
        operating_status AS status, confidence FROM read_parquet('s3://overturemaps-us-west-2/release/{release}/theme=places/type=place/*', hive_partitioning=1)
        WHERE bbox.xmin BETWEEN {DEGREES[0]} AND {DEGREES[2]} AND bbox.ymin BETWEEN {DEGREES[1]} AND {DEGREES[3]})
        TO '{(RAW / 'overture.parquet').as_posix()}' (FORMAT parquet)""")


def osm():
    save("https://download.geofabrik.de/europe/united-kingdom/england/greater-london-latest.osm.pbf", RAW / "london.osm.pbf", timeout=900)


def greenspace():
    import geopandas as gpd
    p = save("https://api.os.uk/downloads/v1/products/OpenGreenspace/downloads?area=GB&format=GeoPackage&redirect", TMP / "greenspace.zip", timeout=600)
    with zipfile.ZipFile(p) as z:
        name = next(n for n in z.namelist() if n.endswith(".gpkg"))
        z.extract(name, TMP)
    import pyogrio
    for layer in pyogrio.list_layers(TMP / name)[:, 0]:
        f = gpd.read_file(TMP / name, layer=layer, bbox=BOX)
        say("greenspace", layer, len(f), list(f.columns))
        f.to_parquet(RAW / f"green-{re.sub('[^a-z]+', '-', layer.lower())}.parquet")


def fsa():
    head = {"x-api-version": "2", "accept": "application/json"}
    rows = []
    for a in get("https://api.ratings.food.gov.uk/Authorities", headers=head).json()["authorities"]:
        if a.get("RegionName") != "London":
            continue
        for e in get("https://api.ratings.food.gov.uk/Establishments", headers=head, params={"localAuthorityId": a["LocalAuthorityId"], "pageSize": 0}, timeout=300).json()["establishments"]:
            g = e.get("geocode") or {}
            rows.append((a["Name"], e.get("BusinessType"), g.get("longitude"), g.get("latitude"), e.get("RatingValue"), e["BusinessName"]))
        time.sleep(0.5)
    f = pd.DataFrame(rows, columns=["authority", "type", "lng", "lat", "rating", "name"])
    f["lng"], f["lat"] = pd.to_numeric(f["lng"], errors="coerce"), pd.to_numeric(f["lat"], errors="coerce")
    keep(f, "fsa")


def tfl(path: str, tries: int = 5):
    key = os.environ.get("TFL_APP_KEY", "")
    time.sleep(0.25 if key else 1.3)
    return get("https://api.tfl.gov.uk/" + path + (("&" if "?" in path else "?") + f"app_key={key}" if key else ""), tries=tries).json()


def tfl_rail():
    lines = tfl("Line/Mode/tube,dlr,overground,elizabeth-line,tram,national-rail")
    keep(pd.DataFrame([(l["id"], l["name"], l["modeName"], ",".join(s["name"] for s in l["serviceTypes"])) for l in lines], columns=["line", "name", "mode", "services"]), "tfl-lines")
    rows = []
    for l in lines:
        for p in tfl(f"Line/{l['id']}/StopPoints"):
            zone = next((a["value"] for a in p.get("additionalProperties", []) if a.get("key") == "Zone"), "")
            rows.append((l["id"], l["modeName"], p["id"], p["commonName"], p["lat"], p["lon"], zone, p.get("hubNaptanCode") or ""))
    keep(pd.DataFrame(rows, columns=["line", "mode", "stop", "name", "lat", "lng", "zone", "hub"]), "tfl-stops")
    docks = tfl("BikePoint")
    keep(pd.DataFrame([(d["id"], d["commonName"], d["lat"], d["lon"]) for d in docks], columns=["id", "name", "lat", "lng"]), "tfl-docks")
    buses = tfl("Line/Mode/bus")
    keep(pd.DataFrame([(l["id"], ",".join(s["name"] for s in l["serviceTypes"])) for l in buses], columns=["line", "services"]), "tfl-buses")


def tfl_sample():
    """The bus stops around each sampled hex cell, and four journeys from each."""
    _, cells = load_bundle()
    chosen = sample(cells)
    rows, asked = [], []
    for c in chosen:
        lat, lng = cells.at[c, "lat"], cells.at[c, "lng"]
        body = tfl(f"StopPoint?lat={lat:.6f}&lon={lng:.6f}&radius=700&stopTypes=NaptanPublicBusCoachTram")
        asked.append(c)
        for p in body.get("stopPoints", []):
            for l in p.get("lines", []):
                rows.append((c, p["id"], p["lat"], p["lon"], p["distance"], l["id"], ",".join(p.get("modes", []))))
    keep(pd.DataFrame(rows, columns=["cell", "stop", "lat", "lng", "metres", "line", "modes"]), "tfl-bus-near")
    keep(pd.DataFrame({"cell": asked}), "tfl-bus-asked")


def journeys():
    _, cells = load_bundle()
    column = "travel_time_to_places"
    have = [c for c in sample(cells) if cells.at[c, column] == cells.at[c, column]]
    day = date.today() + timedelta(days=(2 - date.today().weekday()) % 7 + 14)  # a Wednesday after the holidays
    places = {"bank": (51.5133, -0.0886), "oxford-circus": (51.5152, -0.1419), "canary-wharf": (51.5035, -0.0187), "kings-cross": (51.5308, -0.1238)}
    rows = []
    for c in have[::2]:
        for name, (lat, lng) in places.items():
            a = f"{cells.at[c, 'lat']:.6f},{cells.at[c, 'lng']:.6f}"
            try:
                body = tfl(f"Journey/JourneyResults/{a}/to/{lat},{lng}?date={day:%Y%m%d}&time=0830&timeIs=Departing&journeyPreference=LeastTime", tries=3)
                best = min((j["duration"] for j in body.get("journeys", [])), default=None)
            except Exception as error:
                say("journey", c, name, error)
                best = None
            rows.append((c, name, best, f"{day:%Y%m%d}"))
    keep(pd.DataFrame(rows, columns=["cell", "place", "minutes", "day"]), "tfl-journeys")


def stationdata():
    save("https://api.tfl.gov.uk/stationdata/tfl-stationdata-gtfs.zip", RAW / "stationdata-gtfs.zip")
    p = save("https://naptan.api.dft.gov.uk/v1/access-nodes?dataFormat=csv", TMP / "naptan.csv", timeout=900)
    f = pd.read_csv(p, dtype=str, keep_default_na=False)
    x, y = pd.to_numeric(f["Easting"], errors="coerce"), pd.to_numeric(f["Northing"], errors="coerce")
    f = f[in_box(x, y) & f["StopType"].isin(["TMU", "MET", "PLT", "RSE", "RLY", "RPL"])]
    keep(f[["ATCOCode", "CommonName", "StopType", "Easting", "Northing", "Status"]], "naptan")


def flood_fine():
    """Each sampled hex cell's box from the Environment Agency's map, at the map's own 2 m a pixel,
    and at the 10 m a pixel (on the same grid) that the pipeline draws."""
    _, cells = load_bundle()
    out = {}
    from PIL import Image
    west, north = cells["x"].min() - 500, cells["y"].max() + 500
    for c in sample(cells):
        x, y = cells.at[c, "x"], cells.at[c, "y"]
        x0, y1 = west + 10 * np.floor((x - 250 - west) / 10), north - 10 * np.floor((north - y - 250) / 10)
        for service, layer in (("nafra2-risk-of-flooding-from-rivers-and-sea", "rofrs_4band"), ("nafra2-risk-of-flooding-from-surface-water", "rofsw")):
            for step in (2, 10):
                n = 500 // step
                box = (x0, y1 - 500, x0 + 500, y1)
                r = get(f"https://environment.data.gov.uk/spatialdata/{service}/wms", params={
                    "service": "WMS", "version": "1.3.0", "request": "GetMap", "layers": layer, "styles": "", "crs": "EPSG:27700",
                    "bbox": ",".join(str(round(v, 3)) for v in box), "width": n, "height": n, "format": "image/png", "transparent": "true"})
                out[f"{c}|{layer}|{step}"] = np.asarray(Image.open(io.BytesIO(r.content)).convert("RGBA"))
                out[f"{c}|{layer}|{step}|box"] = np.array([x0, y1, step])
                time.sleep(0.1)
    np.savez_compressed(RAW / "flood-fine.npz", **out)


def bres_date():
    """When Nomis last changed the jobs table."""
    d = get(f"{NOMIS}/api/v01/dataset/NM_189_1.overview.json").json().get("overview", {})
    keep_ = {k: v for k, v in d.items() if re.search("date|updat|release|status|name|revis|notice", k, re.I)}
    (RAW / "bres-date.json").write_text(json.dumps(keep_ or d)[:3000])


def tfl_bus_lines():
    """For the ten sampled hex cells with the most bus routes, the lines found in a wider search,
    and each of those lines' own list of stops, which is what the pipeline reads: the search round
    a place may leave out the stops that belong to a larger interchange."""
    _, cells = load_bundle()
    busiest = cells.loc[sample(cells), "bus_routes_nearby"].sort_values(ascending=False).index[:10]
    lines, rows = set(), []
    for c in busiest:
        body = tfl(f"StopPoint?lat={cells.at[c, 'lat']:.6f}&lon={cells.at[c, 'lng']:.6f}&radius=1200&stopTypes=NaptanPublicBusCoachTram")
        lines |= {l["id"] for p in body.get("stopPoints", []) if "bus" in p.get("modes", []) for l in p.get("lines", [])}
    known = set(pd.read_parquet(RAW / "tfl-buses.parquet")["line"])
    for l in sorted(lines & known):
        if not re.fullmatch(r"n\d+", l.lower()):
            rows += [(l.lower(), p["id"], p["lat"], p["lon"]) for p in tfl(f"Line/{l}/StopPoints")]
    keep(pd.DataFrame(rows, columns=["line", "stop", "lat", "lng"]), "tfl-bus-lines")
    (RAW / "tfl-bus-busiest.json").write_text(json.dumps(list(busiest)))


class Ranged(io.RawIOBase):
    """A file read over HTTP in ranges, so that only London's part of the 1.7 GB archive is read."""

    def __init__(self, url: str):
        r = get(url, headers={"Range": "bytes=0-0"}, allow_redirects=True)
        self.url, self.at = r.url, 0
        self.size = int(r.headers["Content-Range"].split("/")[1])
        self.cache: tuple[int, bytes] = (0, b"")

    def seekable(self): return True
    def readable(self): return True
    def tell(self): return self.at

    def seek(self, offset, whence=0):
        self.at = offset if whence == 0 else (self.at + offset if whence == 1 else self.size + offset)
        return self.at

    def read(self, n=-1):
        n = self.size - self.at if n < 0 else min(n, self.size - self.at)
        if n <= 0:
            return b""
        start, block = self.cache
        if not (start <= self.at and self.at + n <= start + len(block)):
            size = max(n, 1 << 21)
            end = min(self.at + size, self.size) - 1
            block = get(self.url, headers={"Range": f"bytes={self.at}-{end}"}).content
            start = self.at
            self.cache = (start, block)
        piece = block[self.at - start : self.at - start + n]
        self.at += len(piece)
        return piece


def police():
    latest = get("https://data.police.uk/api/crime-last-updated").json()["date"][:7]
    say("police, latest month", latest)
    frames = []
    with zipfile.ZipFile(Ranged(f"https://data.police.uk/data/archive/{latest}.zip")) as z:
        months = sorted({n[:7] for n in z.namelist()})[-15:]
        for n in z.namelist():
            if n[:7] in months and re.search(r"(metropolitan|city-of-london|btp)-street\.csv$", n):
                f = pd.read_csv(io.BytesIO(z.read(n)), usecols=["Month", "Longitude", "Latitude", "Crime type"])
                frames.append(f.assign(force=re.search(r"(metropolitan|city-of-london|btp)", n).group(1)))
    f = pd.concat(frames, ignore_index=True)
    f.columns = ["month", "lng", "lat", "kind", "force"]
    keep(f, "police")


def completions():
    """The homes completed in London from April 2020 to March 2025. The Datahub's licence is not
    stated, so the records stay in tmp/, which is never uploaded."""
    import requests
    base = "https://planningdata.london.gov.uk/api-guest/"
    head = {"X-API-AllowRequest": "be2rmRnt&", "Content-Type": "application/json"}  # from the public API guide
    unit = "application_details.residential_details.residential_units"
    window = {"gte": "01/04/2020", "lte": "31/03/2025", "format": "dd/MM/yyyy"}
    query = {"size": 2000, "sort": ["_doc"], "_source": ["id", "actual_completion_date", "centroid_easting", "centroid_northing", f"{unit}.change_type", f"{unit}.actual_completion_date"],
             "query": {"bool": {"minimum_should_match": 1, "should": [{"range": {"actual_completion_date": window}}, {"nested": {"path": unit, "query": {"range": {f"{unit}.actual_completion_date": window}}}}]}}}
    r = requests.post(base + "applications/_search", params={"scroll": "2m"}, headers=head, data=json.dumps(query), timeout=180)
    r.raise_for_status()
    body, rows = r.json(), []
    start, end = pd.Timestamp("2020-04-01"), pd.Timestamp("2025-03-31")
    day = lambda t: pd.to_datetime(t, format="%d/%m/%Y", errors="coerce") if t else pd.NaT
    while body["hits"]["hits"]:
        for h in body["hits"]["hits"]:
            s = h["_source"]
            own = day(s.get("actual_completion_date"))
            units = ((s.get("application_details") or {}).get("residential_details") or {}).get("residential_units") or []
            gained = 0
            for u in units:
                when = day(u.get("actual_completion_date"))
                when = own if pd.isna(when) else when
                gained += str(u.get("change_type")).strip().lower() == "gain" and pd.notna(when) and start <= when <= end
            rows.append((s.get("centroid_easting"), s.get("centroid_northing"), gained))
        r = requests.post(base + "_search/scroll", headers=head, data=json.dumps({"scroll": "2m", "scroll_id": body["_scroll_id"]}), timeout=180)
        r.raise_for_status()
        body = r.json()
    f = pd.DataFrame(rows, columns=["x", "y", "gained"])
    say("completions", len(f), "schemes,", int(f["gained"].sum()), "homes gained,", int(pd.to_numeric(f["x"], errors="coerce").isna().sum()), "without a place")
    f.astype({"x": float, "y": float}).to_parquet(TMP / "completions.parquet")


def schemes():
    """The larger applications for homes with permission that are not finished. Kept in tmp/ only,
    as the completions are."""
    import requests
    base = "https://planningdata.london.gov.uk/api-guest/"
    head = {"X-API-AllowRequest": "be2rmRnt&", "Content-Type": "application/json"}
    homes = "application_details.residential_details.total_no_proposed_residential_units"
    query = {"size": 1000, "sort": ["_doc"], "_source": ["lpa_name", "lpa_app_no", "status", "decision", "application_type", "application_type_full", "decision_date", "lapsed_date", "actual_commencement_date", "actual_completion_date", "centroid_easting", "centroid_northing", homes],
             "query": {"bool": {"filter": [{"range": {homes: {"gte": 10}}}, {"range": {"decision_date": {"gte": "01/01/2014", "format": "dd/MM/yyyy"}}}]}}}
    r = requests.post(base + "applications/_search", params={"scroll": "2m"}, headers=head, data=json.dumps(query), timeout=180)
    r.raise_for_status()
    body, rows = r.json(), []
    while body["hits"]["hits"]:
        for h in body["hits"]["hits"]:
            s = h["_source"]
            n = ((s.get("application_details") or {}).get("residential_details") or {}).get("total_no_proposed_residential_units")
            rows.append({k: str(s.get(k) or "") for k in query["_source"][:-1]} | {"homes": float(n or 0)})
        time.sleep(0.3)
        r = requests.post(base + "_search/scroll", headers=head, data=json.dumps({"scroll": "2m", "scroll_id": body["_scroll_id"]}), timeout=180)
        r.raise_for_status()
        body = r.json()
    f = pd.DataFrame(rows)
    say("schemes", len(f), f["status"].value_counts().head(12).to_dict())
    f.to_parquet(TMP / "schemes.parquet")


def ofcom():
    folder = RAW / "ofcom"  # restored from the repository's release by the workflow
    with zipfile.ZipFile(folder / "fixed.zip") as z:
        name = next(n for n in z.namelist() if "fixed_oa_res_coverage" in n)
        f = pd.read_csv(z.open(name), encoding="latin-1")
    f = f[["output_area", "All Premises", "Number of premises with Gigabit availability"]]
    keep(f, "ofcom-fixed")
    with zipfile.ZipFile(folder / "mobile.zip") as z:
        name = next(n for n in z.namelist() if "mobile_coverage_laua" in n)
        keep(pd.read_csv(z.open(name), encoding="latin-1"), "ofcom-mobile")


FIRST = [codepoint]
TASKS = [boundaries, census, bres, ptal, council_tax, prices, rents, ons_small, voa, schools, ofsted, nhs, ae, ae_waits, collisions,
         elections, planning, worldcover, worldcover_third, worldcover_date, overture, osm, greenspace, fsa, tfl_rail, stationdata, flood_fine, bres_date, police, ofcom, completions, schemes]
AFTER = [tfl_sample, tfl_bus_lines, journeys]


# The sources that change by the day, and the files that a task would otherwise find and keep.
DAILY = {
    "osm": ["london.osm.pbf"], "overture": [], "tfl_rail": [], "tfl_sample": [], "tfl_bus_lines": [], "journeys": [], "stationdata": ["stationdata-gtfs.zip"],
    "schools": [], "ae": [], "nhs": ["epraccur.csv", "ebranchs.csv", "egdpprac.csv"], "fsa": [], "planning": [], "completions": [], "schemes": [], "greenspace": [],
    "bres": [], "bres_date": [], "police": [], "prices": [], "flood_fine": [],
}


def sampled() -> str:
    return ",".join(sample(load_bundle()[1]))


def before() -> dict[str, str]:
    """What an earlier run kept: its sources are not downloaded again, except the answers for a
    sample of hex cells that has changed."""
    path = RAW / "status.json"
    old = json.loads(path.read_text()) if path.exists() else {}
    if old.pop("bundle", "") not in ("", load_bundle()[0]["version"]):
        # A new bundle was built from newer files: read again the sources that change by the day.
        for name, files in DAILY.items():
            old.pop(name, None)
            for pattern in files:
                for path_ in RAW.glob(pattern):
                    path_.unlink()
    if (RAW / "overture.json").exists() and json.loads((RAW / "overture.json").read_text())["pinned"] != pinned_release():
        old.pop("overture", None)
    if old.pop("sample", "") != sampled():
        for name in ("flood_fine", "tfl_sample", "tfl_bus_lines", "journeys"):
            old.pop(name, None)
    return {k: v for k, v in old.items() if v == "ok"}


DONE: dict[str, str] = {}


def run(task) -> tuple[str, str]:
    start = time.time()
    if DONE.get(task.__name__) == "ok":
        return task.__name__, "ok"
    try:
        task()
        result = "ok"
    except Exception as error:
        result = f"{type(error).__name__}: {error}"
    say(f"[{task.__name__}] {time.time() - start:.0f}s", result)
    return task.__name__, result


if __name__ == "__main__":
    RAW.mkdir(parents=True, exist_ok=True)
    TMP.mkdir(parents=True, exist_ok=True)
    only = set(sys.argv[1:])
    DONE.update(before())
    say("kept from an earlier run:", sorted(DONE))
    status: dict[str, str] = dict(DONE)
    for task in FIRST:
        if not only or task.__name__ in only:
            status.update([run(task)])
    with ThreadPoolExecutor(8) as pool:
        status.update(pool.map(run, [t for t in TASKS if not only or t.__name__ in only]))
    for task in AFTER:
        if not only or task.__name__ in only:
            status.update([run(task)])
    from common import clean
    (RAW / "status.json").write_text(json.dumps({k: clean(v) for k, v in status.items()} | {"sample": sampled(), "bundle": load_bundle()[0]["version"]}, indent=1))
