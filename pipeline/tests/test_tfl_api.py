import traceback
from datetime import date

import pytest
import requests

from atlas.datasets.cities.london import tfl_api


class Reply:
    def __init__(self, status: int, body=None):
        self.status_code = status
        self._body = body if body is not None else {"ok": True}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} Error", response=self)  # type: ignore[arg-type]

    def json(self):
        return self._body


def replies(monkeypatch, *statuses: int) -> list[str]:
    asked: list[str] = []
    queue = list(statuses)

    def fake_get(url, timeout):
        asked.append(url)
        return Reply(queue.pop(0))

    monkeypatch.setattr(tfl_api.requests, "get", fake_get)
    monkeypatch.setattr(tfl_api.time, "sleep", lambda seconds: None)
    return asked


def test_an_answer_is_its_json(monkeypatch):
    asked = replies(monkeypatch, 200)
    assert tfl_api.get("Line/Mode/bus") == {"ok": True}
    assert asked == ["https://api.tfl.gov.uk/Line/Mode/bus"]


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
def test_a_request_that_is_refused_or_fails_at_the_server_is_tried_again(monkeypatch, status):
    asked = replies(monkeypatch, status, status, 200)
    assert tfl_api.get("Line/x") == {"ok": True}
    assert len(asked) == 3


def test_it_gives_up_after_the_retries_with_a_message_that_names_the_request(monkeypatch):
    replies(monkeypatch, *[504] * tfl_api.RETRIES)
    with pytest.raises(tfl_api.RefusedError, match="Line/x .HTTP 504"):
        tfl_api.get("Line/x")


@pytest.mark.parametrize("dropped", [requests.exceptions.SSLError, requests.Timeout])
def test_a_dropped_connection_is_tried_again_and_never_shows_the_key(monkeypatch, dropped):
    monkeypatch.setattr(tfl_api, "app_key", lambda: "k3y")
    monkeypatch.setattr(tfl_api.time, "sleep", lambda seconds: None)
    asked = []

    def drops(times):
        def fake_get(url, timeout):
            asked.append(url)
            if len(asked) <= times:
                raise dropped(f"Max retries exceeded with url: {url}")
            return Reply(200)

        return fake_get

    monkeypatch.setattr(tfl_api.requests, "get", drops(2))
    assert tfl_api.get("Line/x") == {"ok": True}
    assert len(asked) == 3
    asked.clear()
    monkeypatch.setattr(tfl_api.requests, "get", drops(tfl_api.RETRIES))
    with pytest.raises(RuntimeError, match="Line/x") as error:
        tfl_api.get("Line/x")
    assert "k3y" not in "".join(traceback.format_exception(error.value))


def test_nothing_found_is_none_when_that_is_expected_and_an_error_otherwise(monkeypatch):
    replies(monkeypatch, 404)
    assert tfl_api.get("Journey/x", missing=True) is None
    replies(monkeypatch, 404)
    with pytest.raises(requests.HTTPError):
        tfl_api.get("Line/x")


def test_a_client_error_that_is_not_about_a_missing_answer_is_raised_at_once(monkeypatch):
    asked = replies(monkeypatch, 401)
    with pytest.raises(requests.HTTPError):
        tfl_api.get("Line/x", missing=True)
    assert len(asked) == 1


class TestJourneyDate:
    def test_without_the_variable_it_is_the_day_the_answers_were_kept(self, monkeypatch):
        monkeypatch.delenv(tfl_api.TRAVEL_DATE, raising=False)
        assert tfl_api.journey_date("20261104") == "20261104"

    def test_the_variable_gives_the_day(self, monkeypatch):
        monkeypatch.setenv(tfl_api.TRAVEL_DATE, "20270113")
        assert tfl_api.journey_date("20261104") == "20270113"

    def test_an_empty_variable_is_not_set(self, monkeypatch):
        monkeypatch.setenv(tfl_api.TRAVEL_DATE, " ")
        assert tfl_api.journey_date("20261104") == "20261104"

    @pytest.mark.parametrize("value", ["2027-01-13", "20271340", "next week"])
    def test_a_day_that_is_not_a_date_is_refused(self, monkeypatch, value):
        monkeypatch.setenv(tfl_api.TRAVEL_DATE, value)
        with pytest.raises(ValueError, match=tfl_api.TRAVEL_DATE):
            tfl_api.journey_date("20261104")

    def test_a_weekend_is_refused(self, monkeypatch):
        monkeypatch.setenv(tfl_api.TRAVEL_DATE, "20270116")  # a Saturday
        with pytest.raises(ValueError, match="weekday"):
            tfl_api.journey_date("20261104")


class TestComingWednesday:
    @pytest.mark.parametrize(
        ("today", "wednesday"),
        [
            (date(2027, 1, 1), "20270113"),  # a Friday: the Wednesday after the next 7 days
            (date(2027, 1, 6), "20270113"),  # a Wednesday: the one a week on
            (date(2027, 1, 7), "20270120"),  # a Thursday
        ],
    )
    def test_it_is_a_wednesday_at_least_a_week_ahead(self, today, wednesday):
        assert tfl_api.coming_wednesday(today) == wednesday


def test_an_unpadded_day_is_refused_as_a_format(monkeypatch):
    monkeypatch.setenv(tfl_api.TRAVEL_DATE, "2027113")
    with pytest.raises(ValueError, match="a day as YYYYMMDD"):
        tfl_api.journey_date("20261104")


@pytest.mark.parametrize(
    ("today", "wednesday"),
    [
        (date(2026, 12, 16), "20261223"),
        (date(2026, 12, 17), "20270106"),
        (date(2026, 12, 25), "20270106"),
        (date(2027, 12, 22), "20280105"),
    ],
)
def test_the_coming_wednesday_skips_christmas_and_new_year(today, wednesday):
    assert tfl_api.coming_wednesday(today) == wednesday


class TestAppKey:
    def test_with_a_key_every_request_carries_it(self, monkeypatch):
        monkeypatch.setenv(tfl_api.APP_KEY, "k3y")
        asked = replies(monkeypatch, 200, 200)
        tfl_api.get("Line/Mode/bus")
        tfl_api.get("Journey/JourneyResults/a/to/b?date=20270113")
        assert asked == [
            "https://api.tfl.gov.uk/Line/Mode/bus?app_key=k3y",
            "https://api.tfl.gov.uk/Journey/JourneyResults/a/to/b?date=20270113&app_key=k3y",
        ]

    def test_an_error_never_shows_the_key(self, monkeypatch):
        monkeypatch.setenv(tfl_api.APP_KEY, "k3y")
        replies(monkeypatch, 403)
        with pytest.raises(requests.HTTPError) as error:
            tfl_api.get("Line/x")
        assert "k3y" not in str(error.value) and "Line/x" in str(error.value)

    def test_with_a_key_the_pace_is_quicker(self, monkeypatch):
        assert tfl_api.pace(1.3) == 1.3 and tfl_api.workers(3) == 3
        monkeypatch.setenv(tfl_api.APP_KEY, "k3y")
        assert tfl_api.pace(1.3) < 1.3 and tfl_api.workers(3) > 3
