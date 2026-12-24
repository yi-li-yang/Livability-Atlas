from datetime import date
from pathlib import Path

import h3
import numpy as np
import pandas as pd
import pytest
import requests

from atlas.datasets.countries.gb import gias
from atlas.indicators import education
from atlas.spatial.grid import cell_centres_bng
from atlas.spatial.walking import SPEED, Network

HEADER = (
    "LA (code),EstablishmentNumber,URN,EstablishmentStatus (name),EstablishmentTypeGroup (name),"
    "TypeOfEstablishment (name),"
    "PhaseOfEducation (name),Easting,Northing\n"
)


def register(tmp_path: Path, *rows: str) -> Path:
    path = tmp_path / "edubasealldata20261028.csv"
    numbered = [f"202,{2000 + i},{row}" for i, row in enumerate(rows)]
    path.write_text(HEADER + "\n".join(numbered) + "\n", encoding="cp1252")
    return path


class TestReadSchools:
    def test_keeps_open_state_funded_mainstream_schools_of_each_phase(self, tmp_path):
        path = register(
            tmp_path,
            "1,Open,Local authority maintained schools,Community school,Primary,530000,180000",
            "2,Open,Academies,Academy converter,Secondary,531000,181000",
            "3,Open,Free Schools,Free schools,All-through,532000,182000",
            "4,Open,Academies,Academy sponsor led,Middle-deemed primary,533000,183000",
        )
        schools = gias.read_schools(path)
        assert schools[["Easting", "primary", "secondary"]].values.tolist() == [
            [530000.0, True, False],
            [531000.0, False, True],
            [532000.0, True, True],  # an all-through school is both
            [533000.0, True, False],
        ]

    @pytest.mark.parametrize(
        "row",
        [
            "1,Closed,Local authority maintained schools,Community school,Primary,530000,180000",
            "2,Open,Independent schools,Other independent school,Secondary,530000,180000",
            "3,Open,Special schools,Community special school,Primary,530000,180000",
            "4,Open,Academies,Academy special converter,Secondary,530000,180000",
            "5,Open,Local authority maintained schools,Pupil referral unit,Secondary,530000,180000",
            "6,Open,Free Schools,Free schools alternative provision,Secondary,530000,180000",
            "7,Open,Free Schools,Free schools 16 to 19,16 plus,530000,180000",
            "8,Open,Local authority maintained schools,Local authority nursery school,Nursery,1,1",
            "9,Open,Universities,Higher education institutions,Not applicable,530000,180000",
            "10,Open,Academies,Academy converter,Primary,,",
        ],
    )
    def test_leaves_out_what_a_child_would_not_walk_to_as_a_school(self, tmp_path, row):
        assert gias.read_schools(register(tmp_path, row)).empty

    def test_an_open_school_proposed_to_close_still_counts(self, tmp_path):
        row = '1,"Open, but proposed to close",Academies,Academy converter,Primary,530000,180000'
        assert len(gias.read_schools(register(tmp_path, row))) == 1

    def test_the_laestab_is_the_authority_and_the_schools_number_in_it(self, tmp_path):
        row = "1,Open,Academies,Academy converter,Primary,530000,180000"
        assert gias.read_schools(register(tmp_path, row))["LAESTAB"].tolist() == [2022000]


class TestReadDetails:
    HEADER = (
        "URN,EstablishmentName,StatutoryLowAge,StatutoryHighAge,Gender (name),"
        "ReligiousCharacter (name),AdmissionsPolicy (name),OpenDate,"
        "EstablishmentStatus (name),CloseDate\n"
    )

    def details(self, tmp_path, *rows):
        path = tmp_path / "register.csv"
        path.write_text(self.HEADER + "\n".join(rows) + "\n", encoding="cp1252")
        return gias.read_details(path)

    def test_says_whom_a_school_is_for(self, tmp_path):
        row = "101,St Mary’s Grammar ,11,18,Girls,Roman Catholic,Selective,01-09-2024,Open,"
        assert self.details(tmp_path, row).loc[101].to_dict() == {
            "name": "St Mary’s Grammar",
            "low_age": 11,
            "high_age": 18,
            "sex": "girls",
            "faith": "Roman Catholic",
            "selective": True,
            "since": "2024-09",
            "closes": None,
        }

    @pytest.mark.parametrize("faith", ["Does not apply", "None", ""])
    def test_says_nothing_where_a_school_is_for_anyone_or_the_register_is_silent(
        self, tmp_path, faith
    ):
        found = self.details(
            tmp_path, f"101,Park Primary,,,Mixed,{faith},Not applicable,,Open,"
        ).loc[101]
        assert (found["sex"], found["faith"], found["since"]) == (None, None, None)
        assert not found["selective"] and np.isnan(found["high_age"])

    def test_gives_the_day_that_a_school_is_proposed_to_close(self, tmp_path):
        row = '101,Park Juniors,7,11,Mixed,,,,"Open, but proposed to close",31-12-2026'
        assert self.details(tmp_path, row).loc[101, "closes"] == "2026-12-31"


class TestMatched:
    """The results of the schools of the register, whose numbers may be newer than the results'."""

    results = pd.DataFrame(
        {"LAESTAB": [2022001.0, 2022002.0, np.nan], "score": [60.0, 70.0, 80.0]},
        index=pd.Index([101, 102, 103], name="URN"),
    )

    def matched(self, urns, numbers):
        schools = pd.DataFrame({"URN": urns, "LAESTAB": numbers}, index=range(5, 5 + len(urns)))
        found = gias.matched(schools, self.results)
        assert found.index.tolist() == schools.index.tolist()
        return found["score"].tolist()

    def test_a_school_takes_the_row_of_its_urn(self):
        assert self.matched([102, 101], [2022002, 2022001]) == [70.0, 60.0]

    def test_a_school_with_a_new_urn_takes_the_row_of_its_laestab(self):
        assert self.matched([900], [2022001]) == [60.0]

    def test_its_own_urn_goes_before_its_laestab(self):
        assert self.matched([102], [2022001]) == [70.0]

    def test_a_school_that_the_results_do_not_know_has_none(self):
        assert np.isnan(self.matched([900, 901], [2029999, 0])).all()

    def test_a_laestab_that_two_schools_share_matches_neither(self):
        twice = pd.DataFrame(
            {"LAESTAB": [2022001.0, 2022001.0], "score": [60.0, 70.0]},
            index=pd.Index([101, 102], name="URN"),
        )
        schools = pd.DataFrame({"URN": [900], "LAESTAB": [2022001]})
        assert np.isnan(gias.matched(schools, twice)["score"].iloc[0])


class TestFetch:
    def test_uses_the_register_already_kept(self, tmp_path):
        folder = tmp_path / "raw" / "gias"
        folder.mkdir(parents=True)
        (folder / "edubasealldata20260101.csv").write_text("x", encoding="utf-8")
        (folder / "edubasealldata20260301.csv").write_text("x", encoding="utf-8")
        assert gias.fetch(tmp_path).name == "edubasealldata20260301.csv"

    def test_goes_back_a_day_when_todays_file_is_not_made_yet(self, tmp_path, monkeypatch):
        asked = []

        def fake_download(url, target):
            asked.append(target.name)
            if "20261028" in url:
                raise requests.HTTPError("404")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("x", encoding="utf-8")
            return "digest"

        monkeypatch.setattr(gias, "download", fake_download)
        path = gias.fetch(tmp_path, today=date(2026, 10, 28))
        assert path.name == "edubasealldata20261027.csv"
        assert asked == ["edubasealldata20261028.csv", "edubasealldata20261027.csv"]


class TestSchoolMinutes:
    def test_the_minutes_to_the_nearest_school_of_each_phase_follow_the_street(self):
        soho = h3.latlng_to_cell(51.5136, -0.1337, 9)
        x, y = cell_centres_bng([soho])[0]
        street = [(i, x - 400 + 80.0 * i, y) for i in range(11)]  # 80 m a node, so a minute a step
        schools = pd.DataFrame(
            {
                "Easting": [x + 160, x + 400],  # 2 minutes east, 5 minutes east
                "Northing": [y, y],
                "primary": [True, False],
                "secondary": [False, True],
            }
        )
        result = education.school_minutes(Network.from_ways([street]), schools, [soho])
        assert result["primary-schools"][soho] == pytest.approx(160 / SPEED, abs=0.2)
        assert result["secondary-schools"][soho] == pytest.approx(400 / SPEED, abs=0.2)
        assert np.isfinite(result["primary-schools"][soho])


class TestTheSchoolsNearACell:
    soho = h3.latlng_to_cell(51.5136, -0.1337, 9)

    def test_a_primary_is_within_a_25_minute_walk_and_its_distance_is_in_steps_of_5_minutes(self):
        x, y = cell_centres_bng([self.soho])[0]
        street = [(i, x - 400 + 80.0 * i, y) for i in range(41)]
        schools = pd.DataFrame({"Easting": [x + 800, x + 2400], "Northing": [y, y]})
        network = Network.from_ways([street])
        ((which, distance),) = education.primaries_near(network, schools, [self.soho])
        assert which.tolist() == [0]  # the second is a 30-minute walk
        assert distance == pytest.approx([2.0], abs=0.05)  # 10 minutes

    def test_a_secondary_is_within_5_km_in_a_straight_line_in_steps_of_1_km(self):
        x, y = cell_centres_bng([self.soho])[0]
        schools = pd.DataFrame({"Easting": [x + 3000, x + 5100], "Northing": [y + 4000, y]})
        schools.loc[0, "Northing"] = y
        ((which, distance),) = education.secondaries_near(schools, [self.soho])
        assert which.tolist() == [0]
        assert distance == pytest.approx([3.0])


class TestLikelyMean:
    def mean(self, distances, values, pupils):
        near = [(np.arange(len(values)), np.array(distances, dtype=float))]
        return education.likely_mean(near, np.array(values), np.array(pupils))[0]

    def test_a_school_one_step_further_counts_about_a_third_as_much(self):
        weight = np.exp(-1)
        expected = (60 + 80 * weight) / (1 + weight)
        assert self.mean([0, 1], [60.0, 80.0], [30.0, 30.0]) == pytest.approx(expected)

    def test_a_school_with_more_pupils_counts_more(self):
        assert self.mean([1, 1], [60.0, 80.0], [90.0, 30.0]) == pytest.approx(65.0)

    def test_a_school_with_no_value_is_left_out(self):
        assert self.mean([0, 2], [np.nan, 80.0], [30.0, 30.0]) == pytest.approx(80.0)

    def test_a_school_with_no_count_of_pupils_weighs_as_the_mean_of_the_others(self):
        mean = self.mean([1, 1, 1], [60.0, 80.0, 100.0], [20.0, 40.0, np.nan])
        assert mean == pytest.approx((60 * 20 + 80 * 40 + 100 * 30) / 90)

    def test_a_far_school_alone_still_gives_its_value(self):
        assert self.mean([900.0], [70.0], [30.0]) == pytest.approx(70.0)

    def test_a_cell_with_no_school_with_a_value_has_none(self):
        assert np.isnan(self.mean([], [], []))
        assert np.isnan(self.mean([0], [np.nan], [30.0]))


def test_each_phase_counts_for_half_and_one_phase_alone_stands():
    primary, secondary = (
        np.array([40.0, np.nan, 70.0, np.nan]),
        np.array([80.0, 50.0, np.nan] + [np.nan]),
    )
    found = education.both_phases(primary, secondary)
    assert found[:3].tolist() == [60.0, 50.0, 70.0]
    assert np.isnan(found[3])


class TestNearestSchools:
    """Schools along one straight street through the cell's centre, 80 metres to a minute."""

    CELL = h3.latlng_to_cell(51.5136, -0.1337, 9)

    def named(self, *metres_east, **reach):
        x, y = cell_centres_bng([self.CELL])[0]
        street = [(i, x - 400 + SPEED * i, y) for i in range(101)]
        schools = pd.DataFrame(
            {"Easting": [x + m for m in metres_east], "Northing": [y] * len(metres_east)}
        )
        network = Network.from_ways([street])
        found = education.nearest_schools(network, schools, [self.CELL], **reach)
        assert {cell for cell, _, _ in found} <= {0}
        return [(school, round(minutes)) for _, school, minutes in found]

    def test_the_nearest_come_first_with_their_walks(self):
        assert self.named(800, 80, 400) == [(1, 1), (2, 5), (0, 10)]

    def test_no_more_than_six_are_named(self):
        assert [s for s, _ in self.named(*(80 * i for i in range(8)))] == [0, 1, 2, 3, 4, 5]

    def test_only_those_that_the_measures_read(self):
        assert self.named(400, 2400, walk=25) == [(0, 5)]
        assert self.named(400, 2400, line=2000) == [(0, 5)]

    def test_the_nearest_is_named_where_none_is_that_near(self):
        assert self.named(4000, 2400, walk=25) == [(1, 30)]

    def test_a_cell_beyond_the_longest_walk_has_none(self):
        assert self.named(80 * 95) == []
