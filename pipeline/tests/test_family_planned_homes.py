from datetime import date

import h3
import pandas as pd
from pyproj import Transformer

from atlas.catalogue.load import load_catalogue
from atlas.datasets.cities.london import planning_schemes
from atlas.datasets.countries.gb import epc, ons_local_authorities
from atlas.families import Context, planned_homes
from atlas.indicators.planned_sites import Site
from atlas.paths import CATALOGUE_DIR

TO_BNG = Transformer.from_crs("EPSG:4326", "EPSG:27700", always_xy=True)
CELL = h3.latlng_to_cell(51.5133, -0.0886, 9)
X, Y = TO_BNG.transform(*h3.cell_to_latlng(CELL)[::-1])


def site(**changes) -> Site:
    fields = {
        "id": "1",
        "name": "Gas Works",
        "borough": "Camden",
        "ref": "24/1",
        "stage": "permission",
        "x": X + 100,
        "y": Y,
        "homes": 100,
        "left": 100,
        "rooms": 0,
        "rooms_left": 0,
        "counted": 100.0,
        "unrecorded": False,
        "floorspace": 0.0,
        "storeys": 12,
        "since": date(2024, 6, 3),
    }
    return Site(**{**fields, **changes})


def use(monkeypatch, tmp_path, found, old=None) -> Context:
    region = load_catalogue(CATALOGUE_DIR).regions["london"]
    postcodes = pd.DataFrame({"Easting": [X], "Northing": [Y]}, index=["EC3V3ND"])
    new = pd.DataFrame({"postcode": ["EC3V3ND"], "month": ["2025-01"], "homes": [4]})
    monkeypatch.setattr(planning_schemes, "fetch", lambda data_dir: tmp_path)
    monkeypatch.setattr(planning_schemes, "read_schemes", lambda p, c: ([], date(2026, 12, 23)))
    monkeypatch.setattr(epc, "new_dwellings", lambda *a: new)

    monkeypatch.setattr(planning_schemes, "old_records", lambda schemes, today: old or {})
    monkeypatch.setattr(ons_local_authorities, "fetch", lambda *a: tmp_path)
    monkeypatch.setattr(ons_local_authorities, "names", lambda p: {"E1": "Hammersmith and Fulham"})
    monkeypatch.setattr(
        ons_local_authorities,
        "near",
        lambda p, cells, codes, metres: [codes == {"E1"} and metres == 500] * len(cells),
    )

    def fake(schemes, certificates, today):
        assert certificates[["x", "y", "homes"]].to_numpy().tolist() == [[X, Y, 4]]
        return found

    monkeypatch.setattr(planned_homes.planned_sites, "sites", fake)
    return Context("london", region, [CELL], tmp_path, postcodes, network=None)  # type: ignore[arg-type]


def test_a_cell_counts_the_homes_left_on_sites_with_permission_within_500_m(tmp_path, monkeypatch):
    found = [
        site(counted=40.0),
        site(stage="building", counted=7.4),  # 18.5 student rooms, at 2.5 a home
        site(stage="waiting"),  # only asked for
        site(stage="lapsed"),
        site(x=X + 600),  # too far
    ]
    out = planned_homes.columns(use(monkeypatch, tmp_path, found))
    assert out == {"planned-homes": [47.0]}


def test_a_region_without_a_site_counts_none(tmp_path, monkeypatch):
    assert planned_homes.columns(use(monkeypatch, tmp_path, [])) == {"planned-homes": [0.0]}


def test_a_cell_has_no_total_where_its_councils_records_are_old(tmp_path, monkeypatch):
    old = {"Hammersmith & Fulham": date(2025, 7, 3), "OPDC": date(2025, 12, 4)}
    ctx = use(monkeypatch, tmp_path, [site()], old)
    assert planned_homes.columns(ctx) == {"planned-homes": [None]}
    assert planned_homes.planned(ctx).old_records == {"Hammersmith and Fulham": "2025-07"}


def test_homes_that_nobody_counted_are_not_none(tmp_path, monkeypatch):
    found = [site(homes=0, left=0, counted=0.0, unrecorded=True, floorspace=41000.0)]
    (only,) = planned_homes.planned(use(monkeypatch, tmp_path, found)).sites
    assert only.homes is None and only.left is None


def test_the_list_of_sites_gives_places_and_the_month_of_permission(tmp_path, monkeypatch):
    found = [site(), site(homes=0, left=0, floorspace=2500.4, storeys=None, since=None)]
    planned = planned_homes.planned(use(monkeypatch, tmp_path, found))
    assert planned.as_of == "2026-12-23" and planned.dataset == "gla-planning-schemes"
    homes, offices = planned.sites
    assert homes.since == "2024-06" and homes.floorspace is None
    assert abs(homes.lat - 51.513) < 0.001 and abs(homes.lng + 0.087) < 0.002
    assert offices.floorspace == 2500 and offices.since is None
