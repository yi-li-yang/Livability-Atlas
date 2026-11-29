import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from atlas import cli
from atlas.source_check import Problem, answers, check_datasets, check_site, report

# path -> (status for HEAD, status for GET, body for GET)
ROUTES: dict[str, tuple[int, int, bytes]] = {}


class Handler(BaseHTTPRequestHandler):
    def _route(self) -> tuple[int, int, bytes]:
        if self.path == "/slow":
            time.sleep(1)
        return ROUTES.get(self.path, (404, 404, b""))

    def do_HEAD(self):
        status, _, _ = self._route()
        self.send_response(status)
        self.end_headers()

    def do_GET(self):
        _, status, body = self._route()
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def server():
    ROUTES.clear()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    httpd.daemon_threads = True
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()
    httpd.server_close()


def test_an_address_that_answers(server):
    ROUTES["/ok"] = (200, 200, b"hello")
    assert answers(f"{server}/ok") is None


def test_a_site_that_refuses_head_is_asked_with_get(server):
    ROUTES["/no-head"] = (405, 200, b"hello")
    assert answers(f"{server}/no-head") is None


def test_a_site_that_answers_head_wrongly_is_asked_with_get(server):
    ROUTES["/head-missing"] = (404, 200, b"hello")
    assert answers(f"{server}/head-missing") is None


def test_a_site_that_refuses_bots_still_answers(server):
    ROUTES["/bots"] = (403, 403, b"")
    assert answers(f"{server}/bots") is None


def test_a_refusal_fails_where_the_address_must_answer(server):
    ROUTES["/bots"] = (403, 403, b"")
    assert answers(f"{server}/bots", strict=True) == "HTTP 403"


def test_a_missing_page_fails(server):
    assert answers(f"{server}/gone") == "HTTP 404"


def test_a_server_error_fails(server):
    ROUTES["/broken"] = (500, 500, b"")
    assert answers(f"{server}/broken") == "HTTP 500"


def test_an_address_that_takes_too_long_fails(server):
    ROUTES["/slow"] = (200, 200, b"late")
    assert answers(f"{server}/slow", timeout=0.2) == "no answer within 0.2 seconds"


def test_an_address_with_no_server_fails():
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    # Windows retries a refused connection for about two seconds before it gives up.
    reason = answers(f"http://127.0.0.1:{port}/nothing", timeout=5)
    assert reason is not None and reason.startswith("could not connect")


def live_site(version: str = "abc123") -> None:
    ROUTES["/site/index.html"] = (200, 200, b"<!doctype html>")
    ROUTES["/site/bundles/london/latest.json"] = (
        200,
        200,
        json.dumps({"version": version}).encode(),
    )
    ROUTES[f"/site/bundles/london/{version}/manifest.json"] = (200, 200, b'{"region": "london"}')


def test_a_live_site_with_its_bundle_passes(server):
    live_site()
    assert check_site(f"{server}/site/", "london") == []


def test_a_site_without_its_page_fails(server):
    live_site()
    del ROUTES["/site/index.html"]
    [problem] = check_site(f"{server}/site/", "london")
    assert problem.url == f"{server}/site/index.html"
    assert problem.reason == "HTTP 404"


def test_a_site_without_its_latest_bundle_fails(server):
    live_site()
    del ROUTES["/site/bundles/london/latest.json"]
    [problem] = check_site(f"{server}/site/", "london")
    assert problem.url.endswith("/bundles/london/latest.json")


def test_a_site_whose_latest_is_not_json_fails(server):
    live_site()
    ROUTES["/site/bundles/london/latest.json"] = (200, 200, b"not json")
    [problem] = check_site(f"{server}/site/", "london")
    assert problem.url.endswith("/bundles/london/latest.json")
    assert problem.reason == "not JSON"


def test_a_site_whose_latest_names_no_version_fails(server):
    live_site()
    ROUTES["/site/bundles/london/latest.json"] = (200, 200, b'{"region": "london"}')
    [problem] = check_site(f"{server}/site/", "london")
    assert problem.url.endswith("/bundles/london/latest.json")
    assert problem.reason == "names no version"


def test_a_site_without_the_manifest_its_latest_names_fails(server):
    live_site()
    del ROUTES["/site/bundles/london/abc123/manifest.json"]
    [problem] = check_site(f"{server}/site", "london")
    assert problem.url == f"{server}/site/bundles/london/abc123/manifest.json"
    assert problem.reason == "HTTP 404"


def test_a_site_whose_manifest_is_not_json_fails(server):
    live_site()
    ROUTES["/site/bundles/london/abc123/manifest.json"] = (200, 200, b"<html>")
    [problem] = check_site(f"{server}/site/", "london")
    assert problem.url.endswith("/abc123/manifest.json")
    assert "JSON" in problem.reason


def test_only_the_datasets_that_do_not_answer_are_listed(server):
    ROUTES["/ptal"] = (200, 200, b"")
    datasets = [
        SimpleNamespace(id="ptal", name="PTAL", url=f"{server}/ptal"),
        SimpleNamespace(id="laei", name="LAEI", url=f"{server}/laei"),
    ]
    [problem] = check_datasets(datasets)  # type: ignore[arg-type]
    assert problem == Problem("LAEI (`laei`)", f"{server}/laei", "HTTP 404")


def test_the_report_lists_every_problem():
    text = report(
        [
            Problem("the live site", "https://example.org/", "HTTP 404"),
            Problem("LAEI (`laei`)", "https://example.org/laei", "HTTP 500"),
        ]
    )
    assert "2 addresses did not answer" in text
    assert "| the live site | https://example.org/ | HTTP 404 |" in text
    assert "| LAEI (`laei`) | https://example.org/laei | HTTP 500 |" in text


def test_the_report_keeps_a_pipe_inside_its_cell():
    text = report([Problem("A | B (`ab`)", "https://example.org/", "HTTP 404")])
    assert "| A \\| B (`ab`) | https://example.org/ | HTTP 404 |" in text


def test_the_report_says_address_in_the_singular():
    text = report([Problem("the live site", "https://example.org/", "HTTP 404")])
    assert "1 address did not answer" in text


runner = CliRunner()


def test_the_command_passes_when_everything_answers(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "check_sources", lambda site, region: [])
    target = tmp_path / "report.md"
    result = runner.invoke(
        cli.app, ["check-sources", "--site", "https://x/", "--report", str(target)]
    )
    assert result.exit_code == 0
    assert "Everything answers." in result.output
    assert not target.exists()


def test_the_command_writes_the_report_and_fails_when_something_does_not_answer(
    monkeypatch, tmp_path
):
    problems = [Problem("the live site", "https://x/", "HTTP 404")]
    monkeypatch.setattr(cli, "check_sources", lambda site, region: problems)
    target = tmp_path / "report.md"
    result = runner.invoke(
        cli.app, ["check-sources", "--site", "https://x/", "--report", str(target)]
    )
    assert result.exit_code == 1
    assert target.read_text(encoding="utf-8") == report(problems)
    assert "1 address did not answer" in result.output
