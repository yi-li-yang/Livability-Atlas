"""Asks each server that a build downloads from for one reply, before the build.

`atlas check-downloads` runs it in the data refresh, before `atlas build`.

Some services refuse GitHub's runners (D28, D29), and a refresh found that out only when its build
reached them, an hour or more in. A server that refuses a machine refuses whatever it asks, so one
request to each server, a few minutes before the build, finds such a refusal while it costs little.
The addresses are the `https` strings in each dataset module. A module whose folders under `raw/`
already hold files, for example from a release, is not asked, because its build reads those files.

The check stops the refresh only where the build would fail for certain: a server that cannot be
reached, or one that refuses a download address and its front page too. A refusal of one address
alone can be a key that the check does not send, a missing file can be a page that is not a
download, and the build waits for a busy server itself, so those are warnings. A module that reads
a secret sends a key that the check does not have, and its server refuses a request without it, so
only that server's front page is asked, and a refusal is a warning.
"""

import importlib
import inspect
import pkgutil
import re
import time
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, fields, is_dataclass
from pathlib import Path
from urllib.parse import urlsplit

import requests

import atlas.datasets
from atlas import fetch

TIMEOUT = (20.0, 60.0)  # seconds to connect, then to wait for the reply to start
# A server that cannot be reached is asked again as often, and after as long, as the build would.
TRIES = fetch.RETRIES
WAIT = fetch.WAIT
WORKERS = 8
REFUSED = {403, 451}
BUSY = {429}
MISSING = {404, 410}
_FOLDER = re.compile(r'"raw"\s*/\s*"([\w.-]+)"')


@dataclass(frozen=True)
class Source:
    """A dataset module, the folders under `raw/` that it keeps its files in, its addresses, and
    whether it sends a key from a secret."""

    module: str
    folders: tuple[str, ...]
    addresses: frozenset[str]
    keyed: bool = False


@dataclass(frozen=True)
class Finding:
    """What one server answered, if it was not a plain answer. `stops` if the build would fail."""

    server: str
    address: str
    reason: str
    stops: bool


def _strings(value: object, depth: int = 0) -> Iterable[str]:
    if depth > 4:
        return
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item, depth + 1)
    elif isinstance(value, list | tuple | set | frozenset):
        for item in value:
            yield from _strings(item, depth + 1)
    elif is_dataclass(value) and not isinstance(value, type):
        for field in fields(value):
            yield from _strings(getattr(value, field.name), depth + 1)


def sources() -> list[Source]:
    """Every dataset module that names an address or a folder under `raw/`."""
    found = []
    for info in pkgutil.walk_packages(atlas.datasets.__path__, "atlas.datasets."):
        module = importlib.import_module(info.name)
        code = inspect.getsource(module)
        folders = tuple(sorted(set(_FOLDER.findall(code))))
        addresses = frozenset(
            text
            for name, value in vars(module).items()
            if not name.startswith("__")
            for text in _strings(value)
            if text.startswith("https://")
        )
        if folders or addresses:
            name = info.name.removeprefix("atlas.datasets.")
            found.append(Source(name, folders, addresses, keyed="secret(" in code))
    return found


def _complete(address: str) -> bool:
    """An address a build asks as it stands: no field left to fill in, and not a base for a path."""
    return "{" not in address and not address.endswith("/") and urlsplit(address).path != ""


def servers(found: Iterable[Source], raw_dir: Path) -> tuple[dict[str, set[str]], list[str]]:
    """The servers to ask, each with its complete addresses, and the modules not asked because
    every folder they keep files in already holds some."""
    asked: dict[str, set[str]] = {}
    skipped = []
    for source in found:
        if source.folders and all(_holds_files(raw_dir / f) for f in source.folders):
            skipped.append(source.module)
            continue
        for address in source.addresses:
            parts = urlsplit(address)
            complete = asked.setdefault(f"{parts.scheme}://{parts.netloc}", set())
            if _complete(address) and not source.keyed:
                complete.add(address)
    return asked, skipped


def _holds_files(folder: Path) -> bool:
    return folder.is_dir() and any(path.is_file() for path in folder.rglob("*"))


def reply(url: str, *, tries: int = TRIES, wait: float = WAIT) -> int | str:
    """The status `url` answers a GET with, or the reason it could not be reached."""
    reason = "was not asked"
    for attempt in range(tries):
        try:
            with requests.get(url, stream=True, timeout=TIMEOUT, allow_redirects=True) as answer:
                return answer.status_code
        except requests.RequestException as error:
            reason = f"could not be reached ({type(error).__name__})"
            if attempt < tries - 1:
                time.sleep(wait * (attempt + 1))
    return reason


def check_server(
    server: str, addresses: Iterable[str], *, tries: int = TRIES, wait: float = WAIT
) -> list[Finding]:
    """Asks a server for its complete addresses, or for its front page when it has none, and
    for its front page again when an address is refused."""
    front = server + "/"
    findings = []
    for address in sorted(addresses) or [front]:
        status = reply(address, tries=tries, wait=wait)
        if isinstance(status, str):
            return [Finding(server, address, status, stops=True)]
        if status in REFUSED:
            if address == front:
                reason = f"its front page answered HTTP {status}, and it names no address to try"
                findings.append(Finding(server, address, reason, stops=False))
                continue
            again = reply(front, tries=tries, wait=wait)
            if isinstance(again, str) or again in REFUSED:
                answer = again if isinstance(again, str) else f"HTTP {again}"
                reason = f"HTTP {status}, and its front page: {answer}"
                return [Finding(server, address, reason, stops=True)]
            reason = f"HTTP {status}, but its front page answers: perhaps a key the check lacks"
            findings.append(Finding(server, address, reason, stops=False))
        elif status in BUSY or status >= 500:
            findings.append(Finding(server, address, f"busy (HTTP {status})", stops=False))
        elif status in MISSING and address != front:
            findings.append(Finding(server, address, f"not found (HTTP {status})", stops=False))
    return findings


def check_downloads(raw_dir: Path) -> tuple[list[Finding], int, list[str]]:
    """Asks every server a build downloads from. Returns what they answered that was not plain,
    how many servers were asked, and the modules not asked because their files are here."""
    asked, skipped = servers(sources(), raw_dir)
    with ThreadPoolExecutor(WORKERS) as pool:
        found = pool.map(lambda item: check_server(*item), sorted(asked.items()))
    return [finding for findings in found for finding in findings], len(asked), skipped
