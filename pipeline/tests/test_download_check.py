import datetime
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from atlas import cli
from atlas.datasets.countries.gb import ofcom
from atlas.download_check import Finding, Source, check_server, servers, sources
from atlas.source_check import behind

STATUS: dict[str, int] = {}  # path -> the status a GET answers with; 200 if absent


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(STATUS.get(self.path, 200))
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def server():
    STATUS.clear()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()
    httpd.server_close()


def test_a_server_that_answers_has_nothing_to_say(server):
    assert check_server(server, [f"{server}/file.zip"]) == []


def test_a_server_that_refuses_the_address_and_its_front_page_stops_the_build(server):
    STATUS.update({"/file.zip": 403, "/": 403})
    [finding] = check_server(server, [f"{server}/file.zip"])
    assert finding.stops
    assert finding.reason == "HTTP 403, and its front page: HTTP 403"


def test_a_refusal_of_one_address_alone_is_a_warning(server):
    STATUS["/api/files"] = 403
    [finding] = check_server(server, [f"{server}/api/files"])
    assert not finding.stops
    assert "front page answers" in finding.reason


def test_a_server_with_no_address_is_asked_for_its_front_page(server):
    STATUS["/"] = 403
    [finding] = check_server(server, [])
    assert finding.address == f"{server}/"
    assert not finding.stops


def test_a_busy_server_is_a_warning(server):
    STATUS["/file.zip"] = 503
    [finding] = check_server(server, [f"{server}/file.zip"])
    assert finding == Finding(server, f"{server}/file.zip", "busy (HTTP 503)", stops=False)


def test_a_server_that_cannot_be_reached_stops_the_build():
    with socket.socket() as closed:
        closed.bind(("127.0.0.1", 0))
        port = closed.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    [finding] = check_server(origin, [f"{origin}/file.zip"], tries=1)
    assert finding.stops
    assert finding.reason.startswith("could not be reached")


def test_servers_group_complete_addresses_and_skip_sources_whose_files_are_here(tmp_path):
    (tmp_path / "ofcom").mkdir()
    (tmp_path / "ofcom" / "fixed.zip").write_bytes(b"zip")
    (tmp_path / "osm").mkdir()  # an empty folder holds no files
    found = [
        Source("gb.ofcom", ("ofcom",), frozenset({"https://www.ofcom.org.uk/a.zip"})),
        Source("world.openstreetmap", ("osm",), frozenset({"https://geofabrik.de/l.osm.pbf"})),
        Source("gb.fsa", ("fsa",), frozenset({"https://api.ratings.food.gov.uk"})),
        Source("gb.nomis", (), frozenset({"https://nomis.uk/{table}.csv"})),
        Source("gb.epc", ("epc",), frozenset({"https://epc.uk/api/files"}), keyed=True),
    ]
    asked, skipped = servers(found, tmp_path)
    assert skipped == ["gb.ofcom"]
    assert asked == {
        "https://geofabrik.de": {"https://geofabrik.de/l.osm.pbf"},
        "https://api.ratings.food.gov.uk": set(),
        "https://nomis.uk": set(),
        "https://epc.uk": set(),
    }


def test_the_dataset_modules_name_their_folders_and_addresses():
    found = {s.module: s for s in sources()}["countries.gb.ofcom"]
    assert found.folders == ("ofcom",)
    assert {ofcom.FIXED_URL, ofcom.MOBILE_URL} <= found.addresses
    assert not found.keyed
    assert {s.module: s for s in sources()}["countries.gb.epc"].keyed


def test_only_editions_that_are_due_are_behind():
    datasets = [
        SimpleNamespace(id="old", name="Old", url="u", next_edition=datetime.date(2026, 12, 1)),
        SimpleNamespace(id="new", name="New", url="u", next_edition=datetime.date(2029, 1, 1)),
        SimpleNamespace(id="none", name="None", url="u", next_edition=None),
    ]
    [problem] = behind(datasets, datetime.date(2026, 12, 12))  # type: ignore[arg-type]
    assert problem.what == "Old (`old`)"
    assert "01 December 2026" in problem.reason


runner = CliRunner()


def test_the_command_fails_only_when_a_server_would_stop_the_build(monkeypatch, tmp_path):
    warning = Finding("https://a", "https://a/x", "busy (HTTP 503)", stops=False)
    monkeypatch.setattr(cli, "check_downloads", lambda raw: ([warning], 3, ["gb.ofcom"]))
    result = runner.invoke(cli.app, ["check-downloads", "--data-dir", str(tmp_path)])
    assert result.exit_code == 0
    assert "::warning::https://a (https://a/x): busy (HTTP 503)." in result.output

    refusal = Finding("https://b", "https://b/y", "HTTP 403, and its front page: HTTP 403", True)
    monkeypatch.setattr(cli, "check_downloads", lambda raw: ([warning, refusal], 3, []))
    result = runner.invoke(cli.app, ["check-downloads", "--data-dir", str(tmp_path)])
    assert result.exit_code == 1
    assert "::error::https://b (https://b/y)" in result.output
