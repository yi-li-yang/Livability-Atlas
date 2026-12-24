import gzip

import h3
import numpy as np
import pandas as pd
import pytest

from atlas.catalogue.load import load_catalogue
from atlas.datasets.countries.gb import dfe_ks2, dfe_ks4, gias, ofsted
from atlas.families import Context, discover
from atlas.families import school_results as family
from atlas.indicators import education
from atlas.paths import CATALOGUE_DIR
from atlas.spatial.grid import cell_centres_bng
from atlas.spatial.walking import Network

CELL = h3.latlng_to_cell(51.5136, -0.1337, 9)
HEADER = "time_period,version,school_urn,school_laestab,breakdown,pupil_count,attainment8_average"


def write(tmp_path, rows: list[str]):
    path = tmp_path / "ks4.csv.gz"
    with gzip.open(path, "wt", encoding="utf-8") as file:
        file.write(HEADER + "\n" + "\n".join(rows) + "\n")
    return path


def test_the_results_are_the_latest_final_year_of_the_total_of_each_school(tmp_path):
    path = write(
        tmp_path,
        [
            "202425,Final,100001,2020001,Total,200,50.5",
            "202425,Final,100001,2020001,Boys,100,48.0",  # a breakdown, not the school's total
            "202324,Final,100001,2020001,Total,210,40.0",  # an earlier year
            "202526,Provisional,100001,2020001,Total,205,55.0",  # not final yet
            "202425,Final,100002,2020002,Total,150,z",  # the DfE gives no score
            "202425,Final,100003,2020003,Total,c,45.0",  # no pupil count, but it is kept
        ],
    )
    found = dfe_ks4.read_attainment(path)
    assert found.loc[100001, "attainment8"] == pytest.approx(50.5)
    assert found.loc[100001, "pupils"] == 200
    assert found.loc[100001, "LAESTAB"] == 2020001
    assert found.loc[100001, "years"] == (202425,)
    assert 100002 not in found.index
    assert np.isnan(found.loc[100003, "pupils"])


def test_the_results_are_read_whether_or_not_the_download_left_the_file_compressed(tmp_path):
    rows = ["202425,Final,100001,2020001,Total,200,50.5"]
    plain = tmp_path / "plain.csv.gz"  # the HTTP library unpacks what the API compresses
    plain.write_text("\n".join([HEADER, *rows]) + "\n", encoding="utf-8")
    packed = write(tmp_path, rows)
    assert dfe_ks4.read_attainment(plain).loc[100001, "attainment8"] == pytest.approx(50.5)
    assert dfe_ks4.read_attainment(packed).loc[100001, "attainment8"] == pytest.approx(50.5)


def test_the_file_is_fetched_once_and_kept_as_the_api_sends_it(tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(dfe_ks4, "download", lambda url, target: asked.append(url))
    path = dfe_ks4.fetch(tmp_path)
    assert path == tmp_path / "raw" / "dfe" / "ks4-schools.csv.gz"
    assert asked[0].endswith("/csv") and dfe_ks4.DATA_SET in asked[0]


KS2_HEADER = "time_period,school_urn,breakdown,subject,expected_standard_pupil_percent"
ALL_THREE = "Reading, writing and maths"
KNOWN_HEADER = (
    "time_period,school_urn,school_laestab,published_eligible_pupil_number,"
    "eligible_pupil_count_minus1year,eligible_pupil_count_minus2years"
)


def write_ks2(tmp_path, results: list[str], known: list[str]):
    paths = tmp_path / "ks2.csv.gz", tmp_path / "information.csv.gz"
    for path, header, rows in zip(paths, (KS2_HEADER, KNOWN_HEADER), (results, known), strict=True):
        path.write_text("\n".join([header, *rows]) + "\n", encoding="utf-8")
    return paths


def test_the_primary_results_are_three_years_together_each_by_its_pupils(tmp_path):
    paths = write_ks2(
        tmp_path,
        [
            f'202526,100001,Total,"{ALL_THREE}",80',
            f'202425,100001,Total,"{ALL_THREE}",60',
            f'202324,100001,Total,"{ALL_THREE}",50',
            f'202223,100001,Total,"{ALL_THREE}",0',  # a fourth year is not read
            f'202526,100001,Girls,"{ALL_THREE}",99',  # not the whole school
            "202526,100001,Total,Maths,99",  # not the three subjects together
        ],
        ["202526,100001,2020001,30,60,10"],
    )
    found = dfe_ks2.read_results(*paths)
    assert found.loc[100001, "expected"] == pytest.approx((80 * 30 + 60 * 60 + 50 * 10) / 100)
    assert found.loc[100001, "pupils"] == 100
    assert found.loc[100001, ["years", "latest"]].tolist() == [(202324, 202425, 202526), 80]
    assert found.loc[100001, "LAESTAB"] == 2020001


def test_a_year_that_is_suppressed_or_before_the_school_opened_is_left_out(tmp_path):
    paths = write_ks2(
        tmp_path,
        [
            f'202526,100001,Total,"{ALL_THREE}",80',
            f'202425,100001,Total,"{ALL_THREE}",c',
            f'202526,100002,Total,"{ALL_THREE}",c',
            f'202425,100003,Total,"{ALL_THREE}",70',
            f'202324,100003,Total,"{ALL_THREE}",70',
            f'202526,100004,Total,"{ALL_THREE}",81',
            f'202425,100004,Total,"{ALL_THREE}",c',
            f'202324,100004,Total,"{ALL_THREE}",92',
        ],
        [
            "202526,100001,2020001,30,4,z",
            "202526,100002,2020002,3,z,z",
            "202526,100003,z,z,20,20",
            "202526,100004,2020004,20,5,20",
        ],
    )
    found = dfe_ks2.read_results(*paths)
    assert found.loc[100001, ["expected", "pupils"]].tolist() == [80, 30]
    assert 100002 not in found.index
    assert found.loc[100003, "pupils"] == 40
    years = ["years", "latest"]
    assert found.loc[100001, years].tolist() == [(202526,), 80]
    assert found.loc[100003, years].tolist() == [(202324, 202425), 70]  # none for the latest year
    assert found.loc[100004, years].tolist() == [(202324, 202526), 81]  # a gap between two years


def test_the_two_primary_files_must_be_of_the_same_year(tmp_path):
    paths = write_ks2(
        tmp_path,
        [f'202627,100001,Total,"{ALL_THREE}",80'],
        ["202526,100001,2020001,30,30,30"],
    )
    with pytest.raises(ValueError, match="202627"):
        dfe_ks2.read_results(*paths)


def test_the_two_primary_files_are_fetched_once_each(tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(dfe_ks2, "download", lambda url, target: asked.append((url, target.name)))
    assert [p.name for p in dfe_ks2.fetch(tmp_path)] == [name for _, name in asked]
    assert [dfe_ks2.RESULTS in asked[0][0], dfe_ks2.SCHOOLS in asked[1][0]] == [True, True]


X, Y = cell_centres_bng([CELL])[0]
KS2_YEARS = (202324, 202425, 202526)


def built(monkeypatch, tmp_path, schools, primary, secondary, levels):
    """The family's columns for the one cell of `context`."""
    ctx = context(monkeypatch, tmp_path, schools, primary, secondary, levels)
    return {k: v[0] for k, v in family.columns(ctx).items()}


def context(monkeypatch, tmp_path, schools, primary, secondary, levels):
    """A region of one cell. Each school is (URN, metres east of the cell's centre, phase), along a
    street; the results are {URN: (value, pupils)}."""
    street = [(i, X - 400 + 80.0 * i, Y) for i in range(61)]
    register = pd.DataFrame(
        {
            "URN": [s[0] for s in schools],
            "LAESTAB": [2020000 + s[0] for s in schools],
            "Easting": [X + s[1] for s in schools],
            "Northing": [Y] * len(schools),
            "primary": [s[2] in ("primary", "both") for s in schools],
            "secondary": [s[2] in ("secondary", "both") for s in schools],
        }
    )

    def table(results, name, years, **more):
        frame = pd.DataFrame(
            {
                **{k: [v] * len(results) for k, v in more.items()},
                "LAESTAB": [2020000.0 + urn for urn in results],
                name: [v for v, _ in results.values()],
                "pupils": [n for _, n in results.values()],
            },
            index=pd.Index(list(results), name="URN", dtype="int64"),
            dtype=float,
        )
        return frame.assign(years=pd.Series([years] * len(frame), index=frame.index, dtype=object))

    nowhere = tmp_path / "x"
    at_eleven = table(primary, "expected", KS2_YEARS, latest=78.0)
    at_sixteen = table(secondary, "attainment8", (202425,))
    monkeypatch.setattr(gias, "fetch", lambda data_dir: nowhere)
    monkeypatch.setattr(gias, "read_schools", lambda path: register)
    monkeypatch.setattr(dfe_ks2, "fetch", lambda data_dir: (nowhere, nowhere))
    monkeypatch.setattr(dfe_ks2, "read_results", lambda a, b: at_eleven)
    monkeypatch.setattr(dfe_ks4, "fetch", lambda data_dir: nowhere)
    monkeypatch.setattr(dfe_ks4, "read_attainment", lambda path: at_sixteen)
    monkeypatch.setattr(ofsted, "fetch", lambda data_dir: nowhere)
    monkeypatch.setattr(ofsted, "read_judgements", lambda path: pd.DataFrame({"URN": list(levels)}))
    monkeypatch.setattr(
        education, "inspection_level", lambda judgements: pd.Series(list(levels.values()))
    )
    region = load_catalogue(CATALOGUE_DIR).regions["london"]
    return Context("london", region, [CELL], tmp_path, pd.DataFrame(), Network.from_ways([street]))


def test_the_nearer_schools_of_each_phase_count_more(tmp_path, monkeypatch):
    out = built(
        monkeypatch,
        tmp_path,
        [(1, 0, "primary"), (2, 400, "primary"), (3, 0, "secondary"), (4, 2000, "secondary")],
        primary={1: (60.0, 90.0), 2: (90.0, 90.0)},
        secondary={3: (40.0, 100.0), 4: (60.0, 100.0)},
        levels={1: 50.0, 2: 50.0, 3: 100.0, 4: 100.0},
    )
    near, far = np.exp(-1), np.exp(-2)
    assert out["primary-school-results"] == pytest.approx((60 + 90 * near) / (1 + near), abs=0.2)
    assert out["school-league-tables"] == pytest.approx((40 + 60 * far) / (1 + far), abs=0.2)
    assert out["inspection-levels"] == pytest.approx(75.0)  # each phase counts for half


def test_a_primary_beyond_the_walk_and_a_secondary_beyond_5_km_do_not_count(tmp_path, monkeypatch):
    out = built(
        monkeypatch,
        tmp_path,
        [(1, 2400, "primary"), (3, 5200, "secondary")],
        primary={1: (60.0, 90.0)},
        secondary={3: (40.0, 100.0)},
        levels={1: 50.0, 3: 100.0},
    )
    assert set(out.values()) == {None}


def test_an_infant_school_has_no_results_but_its_inspection_counts(tmp_path, monkeypatch):
    out = built(
        monkeypatch,
        tmp_path,
        [(1, 0, "primary"), (2, 0, "primary")],
        primary={2: (70.0, 90.0)},
        secondary={},
        levels={1: 100.0, 2: 50.0},
    )
    assert out["primary-school-results"] == pytest.approx(70.0)
    assert out["inspection-levels"] == pytest.approx(75.0)
    assert out["school-league-tables"] is None


def test_the_listing_names_the_schools_behind_the_means(tmp_path, monkeypatch):
    """An all-through school (2) is one of each phase, each with that phase's result."""
    ctx = context(
        monkeypatch,
        tmp_path,
        [(1, 400, "primary"), (2, 80, "both"), (3, 800, "primary"), (4, 5200, "secondary")],
        primary={1: (71.26, 90.0), 2: (60.0, 90.0)},
        secondary={2: (48.3, 180.0), 4: (50.0, 180.0)},
        levels={},
    )
    about = {"low_age": 3.0, "high_age": 11.0, "sex": None, "faith": None, "selective": False}
    about["closes"] = None
    details = pd.DataFrame(
        [{"name": f"School {urn}", "since": "2024-09", **about} for urn in (1, 2, 3, 4)],
        index=pd.Index([1, 2, 3, 4], name="URN"),
    )
    monkeypatch.setattr(gias, "read_details", lambda path: details)
    out = family.listing(ctx)
    out.tables(len(ctx.cells))  # the files fit together
    named = [(out.schools[s].phase, out.schools[s].name, round(m)) for _, s, m in out.nearest]
    assert named == [
        ("primary", "School 2", 1),
        ("primary", "School 1", 5),
        ("primary", "School 3", 10),
        ("secondary", "School 2", 1),  # and not School 4, which the mean does not read
    ]
    results = {(s.phase, s.urn): (s.result, s.years) for s in out.schools}
    assert results == {
        ("primary", 1): (71.3, ("2023/24", "2024/25", "2025/26")),
        ("primary", 2): (60.0, ("2023/24", "2024/25", "2025/26")),
        ("primary", 3): (None, ("2023/24", "2024/25", "2025/26")),  # the years it has none for
        ("secondary", 2): (48.3, ("2024/25",)),
    }
    assert not any(s.walk_estimated for s in out.schools)
    latest = {(s.phase, s.urn): (s.latest, s.since) for s in out.schools}
    assert latest[("primary", 1)] == (78.0, None)
    assert latest[("secondary", 2)] == (None, None)  # one year has no latest of its own
    assert latest[("primary", 3)] == (None, "2024-09")


def test_a_school_off_the_streets_has_an_estimated_walk(tmp_path, monkeypatch):
    """The street ends 4,400 m east, as London's streets do at its edge."""
    ctx = context(
        monkeypatch,
        tmp_path,
        [(1, 4500, "secondary"), (2, 4700, "secondary")],
        primary={},
        secondary={1: (50.0, 180.0), 2: (50.0, 180.0)},
        levels={},
    )
    about = {"low_age": 11.0, "high_age": 18.0, "sex": None, "faith": None, "selective": False}
    details = pd.DataFrame(
        [{"name": "School", "since": None, "closes": "2026-12-31", **about}] * 2,
        index=pd.Index([1, 2], name="URN"),
    )
    monkeypatch.setattr(gias, "read_details", lambda path: details)
    out = family.listing(ctx)
    assert [(s.urn, s.walk_estimated) for s in out.schools] == [(1, False), (2, True)]
    assert out.schools[0].closes == "2026-12-31"


def test_the_listing_may_go_into_every_build_and_its_factors_are_in_the_catalogue():
    catalogue = load_catalogue(CATALOGUE_DIR)
    held = {d.id: d for d in catalogue.datasets.datasets}
    assert all(held[d].public and held[d].commercial_use for d in family.LISTED_FROM)
    ids = {f.id: f for top in catalogue.factors.factors for f in top.children or []}
    inside = {p: {c.id for c in ids[f].children or []} for p, f in family.FACTORS.items()}
    assert "primary-school-results" in inside["primary"]
    assert "school-league-tables" in inside["secondary"]


def test_the_family_is_found_and_its_indicators_are_in_the_catalogue():
    assert "school_results" in {f.name for f in discover()}
    ids = {n.id for n in _leaves(load_catalogue(CATALOGUE_DIR).factors.factors)}
    assert {"primary-school-results", "school-league-tables", "inspection-levels"} <= ids
    # Its values were a share of schools before: a limit saved on that share must not read a level.
    assert "school-inspections" not in ids


def _leaves(nodes):
    for node in nodes:
        if node.children is None:
            yield node
        else:
            yield from _leaves(node.children)
