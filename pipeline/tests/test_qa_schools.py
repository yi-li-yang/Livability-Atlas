"""The QA report's checks that the schools named for a cell are the ones behind its numbers."""

from dataclasses import replace

import pytest

from atlas.catalogue.load import load_catalogue
from atlas.paths import CATALOGUE_DIR
from atlas.publish.bundle import write_bundle
from atlas.publish.listings import School, Schools
from atlas.qa.cells import read_cells
from atlas.qa.schools import school_checks
from tests.qa_sample import CELLS

N = len(CELLS)
PARK = School(
    urn=101,
    phase="primary",
    name="Park",
    low_age=3,
    high_age=11,
    sex=None,
    faith=None,
    selective=False,
    result=60.0,
    years=("2023/24", "2024/25", "2025/26"),
    latest=62.0,
    since=None,
    closes=None,
    walk_estimated=False,
)
HILL = replace(PARK, urn=102, name="Hill", result=80.0)
HIGH = replace(PARK, urn=103, name="High", phase="secondary", result=48.0)


def statuses(tmp_path, *, walk=4.3, result=70.0, listed=True):
    links = [(c, s, m) for c in range(N) for s, m in ((0, 4.3), (1, 9.0), (2, 12.4))]
    folder = write_bundle(
        load_catalogue(CATALOGUE_DIR),
        region_id="london",
        cells=CELLS,
        columns={
            "primary-schools": [walk] * N,
            "secondary-schools": [12.4] * N,
            "primary-school-results": [result] * N,
        },
        listings=[
            Schools(
                [PARK, HILL, HIGH],
                links,
                {"primary": "primary-education", "secondary": "secondary-education"},
                ("dfe-gias",),
            )
        ]
        if listed
        else [],
        out_dir=tmp_path,
    )
    return [r.status for r in school_checks(read_cells(folder))]


def test_schools_that_agree_with_the_numbers_pass(tmp_path):
    assert statuses(tmp_path) == ["pass", "pass", "pass"]


@pytest.mark.parametrize("walk", [2.0, 7.0])
def test_a_walk_that_is_not_the_nearest_schools_fails(tmp_path, walk):
    assert statuses(tmp_path, walk=walk) == ["fail", "pass", "pass"]


@pytest.mark.parametrize("result", [55.0, 85.0])
def test_a_result_that_no_mean_of_the_schools_gives_fails(tmp_path, result):
    assert statuses(tmp_path, result=result) == ["pass", "pass", "fail"]


def test_a_bundle_without_the_schools_is_skipped(tmp_path):
    assert statuses(tmp_path, listed=False) == ["skipped"]
