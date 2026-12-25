from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from atlas.datasets.countries.gb import gias, ofsted
from atlas.indicators import education

AREAS = [
    "Inclusion",
    "Curriculum and teaching",
    "Achievement",
    "Attendance and behaviour",
    "Personal development and wellbeing",
    "Leadership and governance",
    "Early years (where applicable)",
    "Post-16 provision (where applicable)",
]
KEY = [
    "Latest OEIF quality of education",
    "Latest OEIF behaviour and attitudes",
    "Latest OEIF personal development",
    "Latest OEIF effectiveness of leadership and management",
]
GRADED_ON = "Inspection start date of latest OEIF graded inspection"
VISITED_ON = "Date of latest ungraded inspection"
OLD = [*KEY, "Ungraded inspection overall outcome", GRADED_ON, VISITED_ON]
HEADER = ",".join(["URN", "Ofsted phase", "Safeguarding standards", *AREAS, *OLD])


def row(
    urn: int,
    safeguarding: str = "",
    area: str = "",
    grade: str = "",
    ungraded: str = "",
    phase: str = "Primary",
) -> str:
    values = [str(urn), phase, safeguarding, *[area] * len(AREAS), *[grade] * len(KEY), ungraded]
    return ",".join([*values, "", ""])


def inspections(tmp_path: Path, *rows: str) -> Path:
    path = tmp_path / "latest.csv"
    path.write_text("\n".join([HEADER, *rows]) + "\n", encoding="latin-1")
    return path


class TestReadJudgements:
    def test_it_reads_the_urn_and_the_judgements_of_primary_and_secondary_schools(self, tmp_path):
        path = inspections(
            tmp_path,
            row(1, "Met", "Expected standard"),
            row(2, grade="2", phase="Secondary"),
            row(3, phase="Special"),
            row(4, phase="Nursery"),
        )
        found = ofsted.read_judgements(path)
        assert found["URN"].tolist() == [1, 2]
        assert "Safeguarding standards" in found.columns

    def test_the_file_is_fetched_once(self, tmp_path, monkeypatch):
        asked = []
        monkeypatch.setattr(ofsted, "download", lambda url, target: asked.append(target.name))
        assert ofsted.fetch(tmp_path).name == "latest-inspections.csv"
        assert asked == ["latest-inspections.csv"]


def frame(**columns) -> pd.DataFrame:
    blank = {"Safeguarding standards": [""], **{c: [""] for c in [*AREAS, *OLD]}}
    blank.update({k.replace("_", " "): [v] for k, v in columns.items()})
    return pd.DataFrame(blank).replace("", np.nan)


class TestInspectionLevel:
    """Below the standard is 0, meeting it 50 and above it 100, whatever the kind of inspection."""

    def level(self, **columns):
        return education.inspection_level(frame(**columns)).iloc[0]

    def test_a_report_card_at_the_expected_standard_meets_it(self):
        card = {"Safeguarding_standards": "Met", **dict.fromkeys(AREAS[:6], "Expected standard")}
        assert self.level(**card) == 50

    def test_a_report_card_with_strong_teaching_and_achievement_is_above_it(self):
        card = {
            "Safeguarding_standards": "Met",
            "Curriculum_and_teaching": "Strong standard",
            "Achievement": "Exceptional",
        }
        assert self.level(**card) == 100
        assert self.level(**{**card, "Achievement": "Expected standard"}) == 50

    @pytest.mark.parametrize("grade", ["Needs attention", "Urgent improvement"])
    def test_one_area_below_expected_puts_a_report_card_below_it(self, grade):
        card = {
            "Safeguarding_standards": "Met",
            "Curriculum_and_teaching": "Strong standard",
            "Achievement": "Strong standard",
            "Attendance_and_behaviour": grade,
        }
        assert self.level(**card) == 0

    def test_safeguarding_not_met_is_below_it(self):
        assert self.level(Safeguarding_standards="Not met", Inclusion="Exceptional") == 0

    def test_the_report_card_wins_over_an_older_grade(self):
        card = {
            "Safeguarding_standards": "Met",
            "Achievement": "Needs attention",
            "Latest_OEIF_quality_of_education": "1",
        }
        assert self.level(**card) == 0

    @pytest.mark.parametrize(("grade", "level"), [("1", 100), ("2", 50), ("3", 0), ("4", 0)])
    def test_an_inspection_with_grades_follows_its_quality_of_education(self, grade, level):
        assert self.level(Latest_OEIF_quality_of_education=grade) == level

    def test_any_key_judgement_below_good_puts_it_below(self):
        grades = {
            "Latest_OEIF_quality_of_education": "1",
            "Latest_OEIF_effectiveness_of_leadership_and_management": "3",
        }
        assert self.level(**grades) == 0

    def test_the_grades_count_though_ofsted_gives_no_overall_grade_since_september_2024(self):
        since = {
            "Latest_OEIF_overall_effectiveness": "Not judged",
            "Latest_OEIF_quality_of_education": "3",
            "Ungraded_inspection_overall_outcome": "School remains Good",  # an older visit
        }
        assert self.level(**since) == 0

    @pytest.mark.parametrize(
        ("outcome", "level"),
        [
            ("School remains Good", 50),
            ("Standards maintained", 50),
            ("School remains Outstanding", 100),
            # What inspectors say a graded inspection would find now:
            ("School remains Good (Improving) - S5 Next", 100),
            ("Improved significantly", 100),
            ("School remains Outstanding (Concerns) - S5 Next", 50),
            ("School remains Good (Concerns) - S5 Next", 0),
            ("Some aspects not as strong", 0),
        ],
    )
    def test_a_school_with_no_grade_follows_its_visit_without_grades(self, outcome, level):
        assert self.level(Ungraded_inspection_overall_outcome=outcome) == level

    def after(self, grade, graded, outcome, visited):
        """The level of a school with a graded inspection and a visit without grades."""
        return self.level(
            Latest_OEIF_quality_of_education=grade,
            Inspection_start_date_of_latest_OEIF_graded_inspection=graded,
            Ungraded_inspection_overall_outcome=outcome,
            Date_of_latest_ungraded_inspection=visited,
        )

    @pytest.mark.parametrize("grade", ["1", "2"])
    def test_a_later_visit_that_finds_no_change_leaves_the_grade(self, grade):
        found = self.after(grade, "03/10/2021", "Standards maintained", "12/02/2025")
        assert found == {"1": 100, "2": 50}[grade]

    def test_a_later_visit_that_finds_a_change_goes_before_the_grade(self):
        better = self.after("2", "03/10/2021", "Improved significantly", "12/02/2025")
        worse = self.after("2", "03/10/2021", "Some aspects not as strong", "12/02/2025")
        assert (better, worse) == (100, 0)

    def test_a_grade_goes_before_an_earlier_visit(self):
        hoped = "School remains Good (Improving) - S5 Next"
        assert self.after("2", "03/10/2023", hoped, "12/02/2022") == 50

    def test_an_outcome_that_the_rule_does_not_know_leaves_the_school_unjudged(self):
        assert np.isnan(self.level(Ungraded_inspection_overall_outcome="Something new"))

    def test_a_school_never_inspected_is_unjudged(self):
        assert np.isnan(self.level())


class TestGiasKeepsTheUrn:
    def test_the_schools_have_their_urn(self, tmp_path):
        header = (
            "LA (code),EstablishmentNumber,URN,"
            "EstablishmentStatus (name),EstablishmentTypeGroup (name),"
            "TypeOfEstablishment (name),PhaseOfEducation (name),Easting,Northing\n"
        )
        path = tmp_path / "edubasealldata20261028.csv"
        path.write_text(
            header + "202,2001,100001,Open,Academies,Academy converter,Primary,530000,180000\n",
            encoding="cp1252",
        )
        assert gias.read_schools(path)["URN"].tolist() == [100001]
