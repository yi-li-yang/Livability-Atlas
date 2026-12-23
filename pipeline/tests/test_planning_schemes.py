import json
from datetime import date

import pandas as pd
import pytest

from atlas.datasets.cities.london import planning_schemes
from atlas.datasets.cities.london.planning_schemes import (
    day,
    hectares,
    kind_of,
    place_name,
    reference_key,
    references,
    scheme,
    state_of,
    storeys,
)

TODAY = date(2026, 12, 23)
PLACES = pd.DataFrame({"Easting": [531000], "Northing": [181000]}, index=pd.Index(["E11AA"]))


def record(**changes) -> dict:
    details = {
        "residential_details": {"total_no_proposed_residential_units": changes.pop("homes", 40)},
        "total_gia_gained": changes.pop("gained", None),
        "total_gia_lost": changes.pop("lost", None),
        "building_details": [{"no_storeys": n} for n in changes.pop("storeys", [])],
        "superseding_details": [{"lpa_app_no": r} for r in changes.pop("earlier", [])],
        "site_area": changes.pop("area", 0.5),
    }
    return {
        "id": "Borough-20_0001_FUL",
        "lpa_app_no": "20/0001/FUL",
        "lpa_name": "Borough",
        "status": "Approved",
        "decision": "Approved",
        "application_type_full": "Full planning permission",
        "valid_date": "01/02/2023",
        "decision_date": "01/02/2024",
        "centroid_easting": 530000,
        "centroid_northing": 180000,
        "site_name": "1 Test Road",
        "postcode": "E1 1AA",
        "description": "Demolition and erection of a building of 40 homes",
        "application_details": details,
        **changes,
    }


def read(**changes):
    return scheme(record(**changes), PLACES, TODAY)


class TestScheme:
    def test_it_reads_what_a_record_says(self):
        found = read(storeys=[4, 9], earlier=["18/0009/OUT and 19/0010/NMA"])
        assert found is not None
        assert (found.homes, found.storeys, found.state) == (40, 9, "permitted")
        assert (found.x, found.y, found.decided) == (530000, 180000, date(2024, 2, 1))
        assert found.names == {"18.9.OUT", "19.10.NMA"}

    def test_a_householders_or_a_small_scheme_is_left_out(self):
        assert read(application_type_full="Householder planning permission") is None
        assert read(homes=9) is None

    def test_a_scheme_without_a_point_takes_its_postcodes_centre(self):
        found = read(centroid_easting=None, centroid_northing=None)
        assert found is not None and (found.x, found.y) == (531000, 181000)

    def test_the_postcode_may_be_only_in_the_address(self):
        found = read(centroid_easting=None, postcode=None, site_name="1 Test Road\nLondon\nE1 1AA")
        assert found is not None and (found.x, found.name) == (531000, "1 Test Road")

    def test_a_point_outside_london_is_not_believed(self):
        found = read(centroid_easting=1130000, postcode="ZZ1 1ZZ")
        assert found is not None and found.x is None

    def test_a_new_use_for_an_old_building_builds_nothing(self):
        same = {"homes": 0, "gained": 3000, "lost": 3000}
        assert read(**same, description="Change of use from offices to a school") is None
        rebuilt = read(**same, description="Demolition and erection of a school")
        assert rebuilt is not None and rebuilt.floorspace == 3000
        for_now = "Temporary change of use for 2 years, in connection with construction"
        assert read(**same, description=for_now) is None
        footway = "Erection of offices, with temporary works to the footway"
        assert read(**same, description=footway) is not None

    def test_works_to_a_building_build_nothing_whatever_floorspace_the_record_holds(self):
        plant = "Installation of 3no. condensers at Level 4, with associated screening"
        assert read(homes=0, gained=4000, description=plant) is None
        porta = "Replacement of a single-storey building with a temporary three-storey building"
        assert read(homes=0, gained=1300, description=porta) is None

    def test_what_is_asked_for_afterwards_stands_already(self):
        found = read(status="Approved", description="Retrospective application for 13 homes")
        assert found is not None and found.state == "completed" and found.completed is not None

    def test_a_completion_date_finishes_a_scheme_that_still_says_commenced(self):
        found = read(status="Commenced", actual_completion_date="01/05/2025")
        assert found is not None and found.state == "completed"


@pytest.mark.parametrize(
    ("status", "decision", "decided", "state"),
    [
        ("Approved", "Approved", date(2024, 1, 1), "permitted"),
        ("Commenced", "Refused", date(2024, 1, 1), "started"),  # allowed on appeal
        ("LAPSED", "Approved", date(2020, 1, 1), "lapsed"),
        ("\xa0", "Approved", date(2024, 1, 1), "permitted"),
        ("", None, None, "waiting"),
        ("Unknown", "Refused", date(2024, 1, 1), "gone"),
        ("Application Under Consideration", None, None, "waiting"),
        ("Application Under Consideration", "Approved", None, "waiting"),  # resolved to grant
        ("Application Under Consideration", "Approved", date(2025, 1, 1), "permitted"),
        ("Application Received", "Withdrawn", date(2025, 1, 1), "gone"),
        ("Appeal In Progress", "Refused", date(2025, 1, 1), "waiting"),
        ("COR3IT", "COR3IT", date(2025, 1, 1), "gone"),  # a code nobody explains
    ],
)
def test_the_state_of_a_scheme(status, decision, decided, state):
    assert state_of(status, decision, decided) == state


@pytest.mark.parametrize(
    ("full_type", "description", "kind"),
    [
        ("Full planning permission", "Erection of 40 homes", "permission"),
        ("Approval of reserved matters", "Plot 3", "detail"),
        (None, "Application for approval of reserved matters pursuant to 12/00336", "detail"),
        (None, "Outline application with all matters reserved for 900 homes", "permission"),
        ("S73 Minor Material Amendment", "", "variation"),
        ("Full planning permission", "Section 73 application to vary conditions", "variation"),
        ("Lawful development: Existing use", "Use as 12 flats", "lawful"),
        (None, "Confirmation that the development has been lawfully implemented", "lawful"),
        ("Lawful development: Proposed use", "Hip to gable loft conversion", "lawful"),
        ("Outline planning permission: All matters reserved", "Reserved matters", "permission"),
    ],
)
def test_the_kind_of_a_scheme(full_type, description, kind):
    assert kind_of(full_type, description) == kind


def test_a_date_that_cannot_be_true_is_none():
    assert day("01/02/2024") == date(2024, 2, 1)
    assert day("01/02/3006", TODAY) is None
    assert day("24/10/0024") is None
    assert day("soon") is None


def test_an_area_in_square_metres_is_turned_into_hectares():
    assert hectares(1.5) == 1.5
    assert hectares(5200) == 0.52
    assert hectares(0) is None


class TestStoreys:
    def test_the_tallest_building_counts(self):
        assert storeys([3, 12], "") == 12

    def test_what_the_description_contradicts_is_not_believed(self):
        assert storeys([5], "Buildings of up to 21 storeys") is None
        assert storeys([4], "a part nine/ part twelve-storey building") is None

    def test_a_smaller_number_may_be_an_extension(self):
        assert storeys([6], "Erection of a two storey roof extension") == 6

    def test_a_number_out_of_range_is_not_believed(self):
        assert storeys([210], "") is None
        assert storeys([0], "") is None
        assert storeys([], "") is None


@pytest.mark.parametrize(
    ("site", "number", "street", "name"),
    [
        ("Plot MU4\nSugar House Lane\nLondon\nE15 2RB", None, None, "Plot MU4, Sugar House Lane"),
        ("            Street Record", "12", "High Road", "12 High Road"),
        ("ABBEY RETAIL PARK", None, None, "Abbey Retail Park"),
        ("Land adjacent 132", 132, "Mill Lane", "Land adjacent 132, Mill Lane"),
        ("54", None, "Mill Lane", "54 Mill Lane"),
        ("KING'S PLACE AND THE YARD", None, None, "King's Place and the Yard"),
        ("", None, None, ""),
    ],
)
def test_the_name_of_a_place(site, number, street, name):
    assert place_name(site, number, street) == name


def test_the_references_in_a_text():
    text = (
        "Details of 12/00336/LTGOUT dated 27/09/2012, ref. 221164FUL, for Class B1/A1/A2/A3/A4 "
        "use, open 24/7"
    )
    assert references(text) == {"12.336.LTGOUT", "221164.FUL"}


def test_the_day_of_the_records_is_read_from_them(tmp_path):
    path = tmp_path / "schemes.json"
    records = [record(last_updated="2026-12-01T10:00:00Z"), record(last_updated=None)]
    path.write_text(json.dumps(records), encoding="utf-8")
    found, today = planning_schemes.read_schemes(path, PLACES)
    assert (len(found), today) == (2, date(2026, 12, 1))


def test_two_spellings_of_one_reference_have_one_key():
    assert reference_key("DC/13/83358") == reference_key("dc13/083358") == "DC.13.83358"
    assert reference_key("24/1/FUL") != reference_key("2/41/FUL")
