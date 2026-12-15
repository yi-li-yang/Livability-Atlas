import h3
import pytest

from atlas.catalogue.models import KnownPlace
from atlas.qa.cells import read_cells
from atlas.qa.known_places import known_place_checks
from tests.qa_sample import CELLS, SOHO, write_sample


@pytest.fixture(scope="module")
def cells(tmp_path_factory):
    return read_cells(write_sample(tmp_path_factory.mktemp("bundle")))


def place(name: str, cell: str, area: str) -> KnownPlace:
    lat, lng = h3.cell_to_latlng(cell)
    return KnownPlace(name=name, lat=lat, lng=lng, area=area)


def test_a_place_in_a_scored_cell_of_its_borough_and_neighbourhood_passes(cells):
    [result] = known_place_checks(cells, [place("Soho", SOHO, "Westminster")])
    assert result.status == "pass"
    assert result.detail == "1 place"


def test_no_known_places_means_no_check(cells):
    assert known_place_checks(cells, []) == []


def test_a_place_outside_the_bundle_is_worth_a_look(cells):
    far = KnownPlace(name="Barking", lat=51.5397, lng=0.0810, area="Barking and Dagenham")
    [result] = known_place_checks(cells, [place("Soho", SOHO, "Westminster"), far])
    assert result.status == "warn"
    assert "Barking: not in the bundle" in result.detail


def test_a_place_in_another_borough_is_worth_a_look(cells):
    # A slip in a coordinate, such as a lost minus sign, lands a point in the wrong borough.
    [result] = known_place_checks(cells, [place("Soho", SOHO, "Camden")])
    assert result.status == "warn"
    assert "Soho: in Westminster, not Camden" in result.detail


def test_a_place_in_a_neighbourhood_of_another_name_is_worth_a_look(cells):
    [result] = known_place_checks(cells, [place("Mayfair", SOHO, "Westminster")])
    assert result.status == "warn"
    assert "Mayfair: in the neighbourhood Soho" in result.detail


def test_a_place_with_too_few_homes_for_a_score_is_worth_a_look(cells):
    # The sample's sixth cell has three homes, under the minimum of ten; it is in Fitzrovia.
    [result] = known_place_checks(cells, [place("Fitzrovia", CELLS[5], "Camden")])
    assert result.status == "warn"
    assert "Fitzrovia: 3 homes" in result.detail
