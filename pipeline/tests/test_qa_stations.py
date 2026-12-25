"""The QA report's checks that the parts of a bundle know the same stations."""

from pathlib import Path

import h3
import numpy as np
import pytest

from atlas.catalogue.load import load_catalogue
from atlas.paths import CATALOGUE_DIR
from atlas.publish.bundle import Travel, write_bundle
from atlas.qa.cells import read_cells
from atlas.qa.stations import LONG_WALK, station_checks
from tests.qa_sample import CELLS, write_sample

# The walk to a station whose own cell is the first, with the lines and the travel links to match.
WALKS = [3.0, 6.0, 8.0, 11.0, 13.0, 15.0, 20.0]
LINES = [1, 1, 1, 1, 0, 0, 0]
STEP_FREE = [3.0, 6.0, 9.0, 14.0, 20.0, 21.0, 22.0]


def bundle(tmp_path: Path, *, walks=WALKS, lines=LINES, step_free=STEP_FREE, links=WALKS) -> Path:
    lat, lng = h3.cell_to_latlng(CELLS[0])
    return write_bundle(
        load_catalogue(CATALOGUE_DIR),
        region_id="london",
        cells=CELLS,
        columns={
            "station-proximity": walks,
            "rail-lines-nearby": lines,
            "step-free-access": step_free,
        },
        travel=Travel(
            stations=[("910GBARKRIV", lat, lng)],
            cell_stations=[(c, 0, m) for c, m in enumerate(links) if m is not None],
            matrix=np.zeros((1, 1), dtype=np.uint16),
        ),
        out_dir=tmp_path,
    )


def results(folder: Path):
    return {r.name: r for r in station_checks(read_cells(folder))}


def test_a_bundle_whose_parts_know_the_same_stations_passes(tmp_path):
    found = results(bundle(tmp_path))
    assert len(found) == 4
    assert {r.status for r in found.values()} == {"pass"}, found


def one(folder: Path, part: str):
    [found] = [r for name, r in results(folder).items() if part in name]
    return found


def test_a_station_that_the_walk_does_not_know_fails(tmp_path):
    """Barking Riverside before the fix: its line and its travel link were there, and the walk
    from its own cell was to another station, 36 minutes away."""
    folder = bundle(tmp_path, walks=[35.9, *[36.5] * 6])
    lines = one(folder, "lines")
    assert lines.status == "fail" and CELLS[0] in lines.detail
    own = one(folder, "own cell")
    assert own.status == "fail" and "910GBARKRIV (35.9 minutes)" in own.detail


def test_a_station_that_the_lines_do_not_know_fails(tmp_path):
    assert one(bundle(tmp_path, lines=[1, 0, 1, 1, 0, 0, 0]), "lines").status == "fail"


@pytest.mark.parametrize("link", [None, 25.0])
def test_a_station_that_the_travel_links_do_not_know_fails(tmp_path, link):
    folder = bundle(tmp_path, links=[*WALKS[:-1], link])
    found = one(folder, "travel")
    assert found.status == "fail" and CELLS[-1] in found.detail


def test_a_bus_to_a_station_may_be_quicker_than_the_walk(tmp_path):
    assert one(bundle(tmp_path, links=[*WALKS[:-1], 9.0]), "travel").status == "pass"


def test_a_step_free_station_that_the_walk_does_not_know_fails(tmp_path):
    folder = bundle(tmp_path, step_free=[*STEP_FREE[:-1], 19.0])
    assert one(folder, "step-free").status == "fail"


def test_the_longest_walk_allowed_in_a_stations_own_cell(tmp_path):
    far = [LONG_WALK + 0.1] * 7
    assert one(bundle(tmp_path / "far", walks=far), "own cell").status == "fail"
    # The cell's centre is across a railway from the way in, and a cell beside it is not.
    beside = max(range(7), key=lambda i: h3.are_neighbor_cells(CELLS[0], CELLS[i]))
    walks = [LONG_WALK if i == beside else minutes for i, minutes in enumerate(far)]
    assert one(bundle(tmp_path / "near", walks=walks), "own cell").status == "pass"


def test_the_checks_are_skipped_where_the_bundle_lacks_what_they_read(tmp_path):
    found = results(write_sample(tmp_path))  # a walk, and no lines, step-free walk or travel files
    assert {r.status for r in found.values()} == {"skipped"}
