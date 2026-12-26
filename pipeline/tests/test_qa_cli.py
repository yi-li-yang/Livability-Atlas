import json
from collections.abc import Sequence
from typing import Any

import pytest
from typer.testing import CliRunner

from atlas.cli import app
from atlas.qa.regional import Regional
from tests.qa_sample import spoil, write_sample


@pytest.fixture(autouse=True)
def no_regional_facts(monkeypatch):
    """London's facts are about London, and the sample is seven cells of it."""
    monkeypatch.setattr("atlas.qa.report.regional_of", lambda region: Regional({}, [], []))


# A second build that differs from the sample a little, as a quarterly refresh does.
NEARBY: dict[str, Sequence[Any]] = {"diversity": [0.7, 0.72, 0.65, 0.58, 0.5, 0.4, 0.3]}
# One whose diversity is a sixth of the sample's: a source that broke, or a method that changed.
FAR: dict[str, Sequence[Any]] = {"diversity": [0.1] * 6 + [0.9]}


def run(tmp_path, *args):
    return CliRunner().invoke(app, ["qa", "london", "--data-dir", str(tmp_path), *args])


def published(tmp_path):
    return tmp_path / "published"


def latest(tmp_path) -> dict:
    path = published(tmp_path) / "london" / "latest.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_the_command_checks_the_latest_bundle_and_writes_its_report(tmp_path):
    bundle = write_sample(published(tmp_path))
    result = run(tmp_path)
    assert result.exit_code == 0, result.output
    assert "QA passed: 16 checks, 0 warnings, 5 skipped" in result.output
    assert str(bundle / "qa.md") in result.output
    assert (bundle / "qa.md").exists()
    assert "Published" not in result.output


def test_a_check_that_fails_is_listed_and_the_command_fails(tmp_path):
    bundle = spoil(write_sample(published(tmp_path)), manifest=lambda m: m.update(cell_count=8))
    result = run(tmp_path)
    assert result.exit_code == 1
    assert "QA failed: 1 of 21 checks failed" in result.output
    assert "The rows match the manifest's cell count" in result.output
    assert (bundle / "qa.md").exists()


def test_a_warning_is_listed_but_the_command_passes(tmp_path):
    def unknown(manifest: dict) -> None:
        manifest["datasets"][0]["licence"] = "unknown"

    spoil(write_sample(published(tmp_path)), manifest=unknown)
    result = run(tmp_path)
    assert result.exit_code == 0, result.output
    assert "QA passed: 15 checks, 1 warning, 5 skipped" in result.output
    assert "Warning, Datasets: No dataset has an unknown licence" in result.output


def test_a_version_can_be_checked_without_being_published(tmp_path):
    old = write_sample(published(tmp_path))
    new = write_sample(published(tmp_path), columns=NEARBY, publish=False)
    result = run(tmp_path, "--version", new.name)
    assert result.exit_code == 0, result.output
    assert (new / "qa.md").exists()
    assert latest(tmp_path) == {"version": old.name}


def test_publish_publishes_a_version_that_passes(tmp_path):
    old = write_sample(published(tmp_path))
    new = write_sample(published(tmp_path), columns=NEARBY, publish=False)
    result = run(tmp_path, "--version", new.name, "--publish")
    assert result.exit_code == 0, result.output
    assert f"Published london {new.name}" in result.output
    assert latest(tmp_path) == {"version": new.name, "previous": old.name}


def test_publish_does_not_publish_a_version_that_fails(tmp_path):
    old = write_sample(published(tmp_path))
    new = spoil(
        write_sample(published(tmp_path), columns=NEARBY, publish=False),
        manifest=lambda m: m.update(cell_count=8),
    )
    result = run(tmp_path, "--version", new.name, "--publish")
    assert result.exit_code == 1
    assert f"london {new.name} is not published" in result.output
    assert latest(tmp_path) == {"version": old.name}


def test_publish_refuses_a_bundle_that_holds_a_dataset_that_may_not_be_published(tmp_path):
    old = write_sample(published(tmp_path))

    def with_defra(manifest):
        closed = {**manifest["datasets"][0], "id": "defra-background-maps"}
        manifest["datasets"] = [*manifest["datasets"], closed]

    new = spoil(
        write_sample(published(tmp_path), columns=NEARBY, publish=False),
        manifest=with_defra,
    )
    result = run(tmp_path, "--version", new.name, "--publish")
    assert result.exit_code == 1
    assert "defra-background-maps" in result.output and "may not be published" in result.output
    assert latest(tmp_path) == {"version": old.name}


def test_publish_does_not_publish_a_version_that_moved_far_from_the_one_it_replaces(tmp_path):
    old = write_sample(published(tmp_path))
    new = write_sample(published(tmp_path), columns=FAR, publish=False)
    result = run(tmp_path, "--version", new.name, "--publish")
    assert result.exit_code == 1
    assert "typical value moved" in result.output and "--accept-changes" in result.output
    assert latest(tmp_path) == {"version": old.name}


def test_accept_changes_publishes_a_version_that_moved_on_purpose(tmp_path):
    old = write_sample(published(tmp_path))
    new = write_sample(published(tmp_path), columns=FAR, publish=False)
    result = run(tmp_path, "--version", new.name, "--publish", "--accept-changes")
    assert result.exit_code == 0, result.output
    assert latest(tmp_path) == {"version": new.name, "previous": old.name}


def test_there_must_be_a_bundle_to_check(tmp_path):
    result = run(tmp_path)
    assert result.exit_code == 1
    assert "no published bundle of london" in result.output
    result = run(tmp_path, "--version", "0123456789ab")
    assert result.exit_code == 1
    assert "no bundle 0123456789ab" in result.output
