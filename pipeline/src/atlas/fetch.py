"""Downloads raw data into `data/raw`, caching each file with its checksum beside it."""

import hashlib
import time
from pathlib import Path
from typing import Any

import requests

CHUNK = 1 << 20
RETRIES = 8  # tries of one request when the service asks us to slow down or fails at its end
WAIT = 30.0  # seconds before the first try again, longer each time after


def get_patiently(url: str, **kwargs: Any) -> requests.Response:
    """`requests.get`, waiting and trying again when the service asks us to slow down (429), fails
    at its end (500 and above) or cannot be reached. The wait is the one the service names in
    Retry-After, or else grows with each try. What still fails after the last try is raised."""
    attempt = 0
    while True:
        last = attempt == RETRIES - 1
        try:
            reply = requests.get(url, **kwargs)
        except (requests.ConnectionError, requests.Timeout):
            if last:
                raise
            named = ""
        else:
            if not (reply.status_code == 429 or reply.status_code >= 500) or last:
                reply.raise_for_status()
                return reply
            named = reply.headers.get("Retry-After", "")
        attempt += 1
        time.sleep(float(named) if named.isdigit() else WAIT * attempt)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while chunk := file.read(CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def download(url: str, target: Path) -> str:
    """Saves `url` to `target` unless it is already there and matches its recorded checksum.

    Returns the file's SHA-256, which is also written to `<target>.sha256`. The file is written to
    a temporary name first, so a failed download leaves no partial file.
    """
    checksum_file = target.with_name(target.name + ".sha256")
    if target.exists() and checksum_file.exists():
        recorded = checksum_file.read_text(encoding="utf-8").strip()
        if _sha256(target) == recorded:
            return recorded
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    try:
        with get_patiently(url, stream=True, timeout=120) as reply, partial.open("wb") as file:
            for chunk in reply.iter_content(CHUNK):
                file.write(chunk)
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)
    digest = _sha256(target)
    checksum_file.write_text(digest + "\n", encoding="utf-8", newline="\n")
    return digest
