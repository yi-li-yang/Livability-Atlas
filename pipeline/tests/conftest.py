"""Settings from the developer's shell or `.env` must not change what the tests see."""

import pytest


@pytest.fixture(autouse=True)
def no_tfl_settings(monkeypatch, tmp_path_factory):
    monkeypatch.delenv("ATLAS_TRAVEL_DATE", raising=False)
    monkeypatch.delenv("TFL_APP_KEY", raising=False)
    monkeypatch.setattr(
        "atlas.datasets.cities.london.tfl_api.SECRETS_ROOT", tmp_path_factory.mktemp("no-env")
    )
