import json
from datetime import date

import pandas as pd
import pytest
from shapely.geometry import box

from atlas.datasets.cities.london import planning_schemes
from atlas.datasets.cities.london.planning_schemes import (
    HOMES,
    condensed,
    day,
    hectares,
    kind_of,
    listed_twice,
    old_records,
    outline_of,
    parts_of,
    place_name,
    queries,
    reference_key,
    references,
    scheme,
    speaks_of_homes,
    state_of,
    stated,
    storeys,
)

TODAY = date(2026, 12, 23)
PLACES = pd.DataFrame({"Easting": [531000], "Northing": [181000]}, index=pd.Index(["E11AA"]))


def units(n: int, unit_type: str | None = "Flat, Apartment or Maisonette", **said) -> dict:
    return {"change_type": "Gain", "unit_type": unit_type, "units": n, **said}


def drawn(a: float, b: float, c: float, d: float) -> dict:
    """A box as a record draws it."""
    rings = [[list(p) for p in box(a, b, c, d).exterior.coords]]
    return {"geometries": [{"type": "polygon", "coordinates": rings}]}


def record(**changes) -> dict:
    homes = changes.pop("homes", 40)
    details = {
        "residential_details": {
            "residential_units": changes.pop("units", [units(homes)] if homes else [])
        },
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
        ("Not Required", "Withdrawn", date(2024, 7, 10), "gone"),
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


class TestPlace:
    LAND = drawn(530000, 180000, 530100, 180050)

    def test_a_scheme_without_a_point_lies_in_the_middle_of_the_land_it_draws(self):
        found = read(centroid_easting=None, polygon=self.LAND, postcode="E1 1AA")
        assert found is not None and (found.x, found.y) == (530050, 180025)
        assert found.outline is not None and found.outline.area == 5000

    def test_an_edge_that_is_not_the_sites_size_is_not_believed(self):
        found = read(polygon=self.LAND, area=79)
        assert found is not None and found.outline is None and found.area == 79

    def test_what_draws_no_land_in_london_has_no_edge(self):
        assert outline_of(None) is None
        assert outline_of({"geometries": []}) is None
        assert outline_of(drawn(0, 0, 100, 100)) is None


class TestParts:
    def test_a_kitchen_is_no_home(self):
        # As Beckton Riverside is recorded: 2,888 flats, and a communal space beside each.
        found = read(homes=0, units=[units(2888), units(2888, "Communal Space")])
        assert found is not None and found.homes == 2888

    def test_a_kitchen_alone_is_a_home_of_the_wrong_type(self):
        assert parts_of([units(12, "Communal Space")], "12 flats") == {"home": 12}

    def test_rooms_are_apart_from_homes(self):
        found = read(
            units=[
                units(243),
                units(1000, "Student Accommodation"),
                units(300, "Cluster Flat"),
                units(74, "Co Living Unit"),
                units(9, change_type="Loss"),
            ]
        )
        assert found is not None
        assert (found.homes, found.student_rooms, found.shared_rooms) == (1617, 1300, 74)

    def test_a_unit_without_a_type_is_what_the_description_says(self):
        unknown = [units(50, "Other"), units(10, None)]
        assert parts_of(unknown, "Outline for 60 homes") == {"home": 60}
        assert parts_of(unknown, "Purpose-built student accommodation") == {"student": 60}
        assert parts_of(unknown, "A co-living scheme") == {"shared": 60}
        assert parts_of(unknown, "60 homes and some student accommodation") == {"home": 60}
        both = [units(20), *unknown]
        assert parts_of(both, "20 homes and student rooms") == {"home": 30, "student": 50}

    def test_units_with_no_type_are_homes_where_rooms_are_one_use_of_many(self):
        # As Canada Water: 3,343 units of no type, and student accommodation in a list of uses.
        uses = "Redevelopment for retail, residential (C3), student accommodation and a cinema"
        assert parts_of([units(435), units(3343, None)], uses) == {"home": 3778}
        # As 261463FUL in Ealing: "Other" is a type, and here it is not that of the flats.
        mixed = "Residential units (Use Class C3) and co-living accommodation"
        assert parts_of([units(542), units(340, "Other")], mixed) == {"home": 542, "shared": 340}

    def test_a_record_that_lists_each_home_twice_is_halved(self):
        found = read(homes=248, description="Demolition and erection of 124 dwellings")
        assert found is not None and found.homes == 124
        assert not listed_twice(24, "Two blocks of 12 flats")
        assert not listed_twice(248, "Phase 1 of 124 homes, of 248 dwellings in all")

    def test_a_scheme_whose_every_home_is_finished_is_finished(self):
        done = units(30, actual_completion_date="01/05/2025")
        found = read(status="Commenced", units=[done, units(10)])
        assert found is not None and (found.state, found.finished) == ("started", 30)
        found = read(status="Commenced", units=[done])
        assert found is not None and (found.state, found.completed) == (
            "completed",
            date(2025, 5, 1),
        )

    def test_equal_units_are_kept_once_with_their_number(self):
        flat = {"change_type": "Gain", "unit_type": "House", "actual_completion_date": None}
        kept = condensed(
            {"application_details": {"residential_details": {"residential_units": [flat] * 3}}}
        )
        assert kept["application_details"]["residential_details"]["residential_units"] == [
            {"change_type": "Gain", "unit_type": "House", "units": 3}
        ]


@pytest.mark.parametrize(
    ("description", "speaks"),
    [
        ("Outline application for residential development and shops", True),
        ("A building of purpose-built student accommodation", True),
        ("Demolition of two dwellings and erection of a warehouse", False),
        ("Erection of warehouses", False),
        ("Demolition of existing flats and erection of new homes", True),
        ("Change of use of 27 flats (Class C3) to an apartment hotel (Class C1)", False),
        ("A building of 25 short stay apartments (Use Class C1) and a restaurant", False),
        ("Conversion of offices into 20 serviced apartments", False),
    ],
)
def test_whether_a_scheme_speaks_of_new_homes(description, speaks):
    assert speaks_of_homes(description) is speaks


class TestHomesWithoutANumber:
    ESTATE = "Demolition of offices and erection of a residential development with shops"

    def test_the_number_that_the_description_gives_is_taken(self):
        said = "Redevelopment to accommodate 15 storeys with 233 residential units and shops"
        found = read(homes=0, gained=9000, description=said)
        assert found is not None and (found.homes, found.unrecorded) == (233, False)
        rooms = "Erection of a building of 650 purpose built student bed spaces and shops"
        found = read(homes=0, gained=9000, description=rooms)
        assert found is not None and (found.homes, found.student_rooms) == (650, 650)

    def test_two_numbers_are_not_chosen_between(self):
        assert stated("Phase 1 of 117 homes, in a masterplan of 850 homes") is None
        assert stated("Demolition of 40 flats and erection of 90 homes") == {"home": 90}

    def test_homes_and_rooms_each_have_a_number(self):
        said = "3,365 new homes (Use Class C3) and 463 student or co-living units"
        assert stated(said) == {"home": 3365, "student": 463}
        assert stated("25 short stay apartments (Use Class C1)") is None
        for not_new in (
            "30 serviced apartments",
            "19no hotel apartments",
            "Change of use of Arches 895 and 899 to Sui Generis (public houses, wine bars)",
            "Redevelopment of 24 James Street for flats",
            "A roof extension while retaining 12no residential units",
            "Extensions to existing detached building (comprising 12 self-contained flats)",
        ):
            assert stated(not_new) is None, not_new

    def test_a_record_with_nothing_but_a_description_is_read_from_it(self):
        # As Edgware town centre, whose record holds no homes and no floorspace.
        said = "OUTLINE APPLICATION for the redevelopment of the site: 3,365 new homes and 463 "
        said += "student or co-living units"
        found = read(homes=0, description=said)
        assert found is not None and (found.homes, found.student_rooms) == (3828, 463)
        # Two numbers of homes are none, but it is still a large site.
        found = read(homes=0, description="Erection of 383 homes, and in outline up to 687 homes")
        assert found is not None and found.homes == 0 and found.unrecorded
        for works in (
            "Replacement of windows to a block of 44 flats of three storeys",
            "Approval of details of the redevelopment for 850 homes",
            "Details of condition 7 pursuant to the re-development of the site for 54 apartments",
            "Erection of a block with nine flats",
            "Installation of a riser to a three storey block of 32 flats",
        ):
            assert read(homes=0, description=works) is None

    def test_what_is_asked_of_the_datahub_holds_both_kinds_of_record(self):
        by_number, by_words = queries()
        assert HOMES in str(by_number) and "description" not in str(by_number["query"])
        assert "outline" in str(by_words).lower() and "homes" in str(by_words)

    def test_with_no_number_anywhere_it_is_not_recorded(self):
        found = read(homes=0, gained=9000, description=self.ESTATE)
        assert found is not None and found.homes == 0 and found.unrecorded
        found = read(homes=0, gained=9000, description="Erection of a school")
        assert found is not None and not found.unrecorded

    def test_one_home_on_a_whole_estate_is_no_number(self):
        found = read(homes=1, gained=185_000, description=self.ESTATE)
        assert found is not None and found.homes == 0 and found.unrecorded

    def test_the_details_of_a_permission_do_not_give_its_number(self):
        said = "Approval of details of phase 2 of a development of 850 homes, with shops"
        found = read(homes=0, gained=9000, description=said)
        assert found is not None and found.homes == 0 and found.unrecorded


def test_a_private_house_is_left_out_however_large():
    said = "Demolition of the existing dwelling and erection of a dwelling with a basement"
    assert read(homes=1, gained=1400, description=said) is None
    assert read(homes=0, gained=1400, description=said) is None
    flat = "Erection of a place of worship with one ancillary flat"
    assert read(homes=1, gained=1400, description=flat) is not None


@pytest.mark.parametrize(
    ("text", "keys"),
    [
        ("following outline approval P0761.20", {"P.761.20"}),  # Havering
        ("details of permission 202512", {"202512"}),  # Waltham Forest
        ("at 12.50 m, or 1,000.25 m²", set()),
    ],
)
def test_references_of_each_councils_own_form(text, keys):
    assert references(text) == keys


@pytest.mark.parametrize(
    ("description", "kind"),
    [
        ("Approval of details of phase 2, 935 homes, under 17/01307/OUT", "detail"),
        ("Submission of reserved matters for plot 4", "detail"),
        ("Application to vary conditions 2 and 5 of 20/00001/FUL", "variation"),
        ("Variation of the approved drawings", "variation"),
        ("Erection of 40 homes. " + "x " * 90 + "variation of conditions", "permission"),
    ],
)
def test_details_and_variations_that_are_typed_as_a_permission(description, kind):
    assert kind_of("Full planning permission", description) == kind


def test_a_borough_with_nothing_new_in_half_a_year_has_old_records():
    new, old = read(valid_date="01/11/2026", decision_date=None), read(lpa_name="Bromley")
    assert new is not None and old is not None
    assert old_records([new, old], TODAY) == {"Bromley": date(2024, 2, 1)}
