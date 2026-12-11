import hashlib
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
import requests

from atlas import fetch
from atlas.fetch import download

BODY = b"a grid of points"


class Handler(BaseHTTPRequestHandler):
    requests = 0

    def do_GET(self):
        Handler.requests += 1
        if self.path == "/missing":
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(BODY)))
        self.end_headers()
        self.wfile.write(BODY)

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def server():
    Handler.requests = 0
    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()


def test_a_download_is_saved_with_its_checksum(server, tmp_path):
    target = tmp_path / "raw" / "ptal.zip"
    digest = download(f"{server}/ptal.zip", target)
    assert target.read_bytes() == BODY
    assert digest == hashlib.sha256(BODY).hexdigest()
    assert (tmp_path / "raw" / "ptal.zip.sha256").read_text(encoding="utf-8").strip() == digest


def test_a_file_that_is_already_there_is_not_fetched_again(server, tmp_path):
    target = tmp_path / "ptal.zip"
    download(f"{server}/ptal.zip", target)
    again = download(f"{server}/ptal.zip", target)
    assert Handler.requests == 1
    assert again == hashlib.sha256(BODY).hexdigest()


def test_a_file_that_no_longer_matches_its_checksum_is_fetched_again(server, tmp_path):
    target = tmp_path / "ptal.zip"
    download(f"{server}/ptal.zip", target)
    target.write_bytes(b"damaged")
    download(f"{server}/ptal.zip", target)
    assert target.read_bytes() == BODY
    assert Handler.requests == 2


def test_a_failed_download_leaves_nothing_behind(server, tmp_path):
    target = tmp_path / "gone.zip"
    with pytest.raises(Exception, match="404"):
        download(f"{server}/missing", target)
    assert not target.exists()
    assert list(tmp_path.iterdir()) == []


def test_a_request_is_tried_again_when_the_service_is_out_of_reach_or_busy(monkeypatch):
    statuses = iter([0, 429, 502, 200])  # 0: the network is unreachable
    named = iter([{"Retry-After": "7"}, {}, {}])
    waits = []

    def fake_get(url, **kwargs):
        status = next(statuses)
        if status == 0:
            raise requests.ConnectionError("Network is unreachable")
        reply = requests.Response()
        reply.status_code, reply._content = status, b"ok"
        reply.headers.update(next(named))
        return reply

    monkeypatch.setattr(fetch.requests, "get", fake_get)
    monkeypatch.setattr(fetch.time, "sleep", waits.append)
    assert fetch.get_patiently("https://example/").content == b"ok"
    assert waits == [fetch.WAIT, 7.0, 3 * fetch.WAIT]


def test_a_service_that_keeps_refusing_is_named(monkeypatch):
    def fake_get(url, **kwargs):
        reply = requests.Response()
        reply.status_code, reply.url = 429, url
        return reply

    monkeypatch.setattr(fetch.requests, "get", fake_get)
    monkeypatch.setattr(fetch.time, "sleep", lambda seconds: None)
    with pytest.raises(requests.HTTPError, match="https://example/"):
        fetch.get_patiently("https://example/")


def test_a_missing_page_is_not_asked_again(monkeypatch):
    asked = []

    def fake_get(url, **kwargs):
        asked.append(url)
        reply = requests.Response()
        reply.status_code, reply.url = 404, url
        return reply

    monkeypatch.setattr(fetch.requests, "get", fake_get)
    with pytest.raises(requests.HTTPError):
        fetch.get_patiently("https://example/")
    assert len(asked) == 1
