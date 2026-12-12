"""Checks that the live site and every dataset's page still answer (`atlas check-sources`).

It also lists each dataset pinned to an edition whose `next_edition` is due.

The monthly workflow runs it, and lists what did not answer in one issue, "Data sources to check".
A dataset's `url` in `catalogue/datasets.yaml` is the page that describes it, so a page that went
away is a sign that the dataset moved or ended. The live site must answer with its page, the
region's `latest.json` and the manifest that `latest.json` names, as `web/scripts/publish-site.mjs`
lays them out on the `gh-pages` branch.
"""

import datetime
from collections.abc import Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import requests

from atlas.catalogue.load import load_catalogue
from atlas.catalogue.models import Dataset

TIMEOUT = 30.0
# Answers that show a server is there but refuses this request, for example a robot like this one.
# A dataset's page that answers so has not gone away. The live site must answer properly.
REFUSALS = {401, 403, 405, 406, 429}
HEADERS = {
    "User-Agent": "livability-atlas-source-check (+https://github.com/yi-li-yang/Livability-Atlas)"
}
WORKERS = 8


@dataclass(frozen=True)
class Problem:
    """An address that did not answer, what it is, and why."""

    what: str
    url: str
    reason: str


def answers(url: str, *, strict: bool = False, timeout: float = TIMEOUT) -> str | None:
    """Returns None if `url` answers, else the reason it did not.

    It asks with HEAD first, then with GET, because some servers refuse HEAD or answer it wrongly.
    Unless `strict`, an answer in `REFUSALS` counts as an answer.
    """
    reason = _ask("HEAD", url, strict=strict, timeout=timeout)
    if reason is None:
        return None
    return _ask("GET", url, strict=strict, timeout=timeout)


def _ask(method: str, url: str, *, strict: bool, timeout: float) -> str | None:
    try:
        with requests.request(
            method, url, headers=HEADERS, timeout=timeout, allow_redirects=True, stream=True
        ) as reply:
            status = reply.status_code
    except requests.ConnectTimeout:
        return f"could not connect within {timeout:g} seconds"
    except requests.Timeout:
        return f"no answer within {timeout:g} seconds"
    except requests.RequestException as error:
        return f"could not connect ({type(error).__name__})"
    if status < 400 or (not strict and status in REFUSALS):
        return None
    return f"HTTP {status}"


def _json(url: str, timeout: float) -> tuple[object, str | None]:
    """Fetches `url` as JSON, and returns it with None, or None with the reason it failed."""
    reason = answers(url, strict=True, timeout=timeout)
    if reason is not None:
        return None, reason
    try:
        reply = requests.get(url, headers=HEADERS, timeout=timeout)
        reply.raise_for_status()
        return reply.json(), None
    except requests.JSONDecodeError:
        return None, "not JSON"
    except requests.RequestException as error:
        return None, f"could not fetch ({type(error).__name__})"


def check_site(site: str, region: str, *, timeout: float = TIMEOUT) -> list[Problem]:
    """Checks the live site's page, the region's `latest.json` and the manifest it names."""
    base = site if site.endswith("/") else site + "/"
    page = base + "index.html"
    problems = []
    if reason := answers(page, strict=True, timeout=timeout):
        problems.append(Problem("the live site", page, reason))
    latest_url = f"{base}bundles/{region}/latest.json"
    latest, reason = _json(latest_url, timeout)
    if reason is not None:
        return [*problems, Problem(f"{region}'s latest bundle", latest_url, reason)]
    version = latest.get("version") if isinstance(latest, dict) else None
    if not isinstance(version, str) or not version:
        return [*problems, Problem(f"{region}'s latest bundle", latest_url, "names no version")]
    manifest_url = f"{base}bundles/{region}/{version}/manifest.json"
    _, reason = _json(manifest_url, timeout)
    if reason is not None:
        problems.append(Problem(f"{region}'s bundle {version}", manifest_url, reason))
    return problems


def check_datasets(datasets: Iterable[Dataset], *, timeout: float = TIMEOUT) -> list[Problem]:
    """Checks every dataset's page, a few at a time, and lists those that did not answer."""
    datasets = list(datasets)
    with ThreadPoolExecutor(WORKERS) as pool:
        reasons = list(pool.map(lambda d: answers(d.url, timeout=timeout), datasets))
    return [
        Problem(f"{dataset.name} (`{dataset.id}`)", dataset.url, reason)
        for dataset, reason in zip(datasets, reasons, strict=True)
        if reason is not None
    ]


def behind(datasets: Iterable[Dataset], today: datetime.date) -> list[Problem]:
    """The datasets pinned to an edition whose next edition was due by `today`."""
    return [
        Problem(
            f"{dataset.name} (`{dataset.id}`)",
            dataset.url,
            f"the next edition was due on {dataset.next_edition:%d %B %Y}: pin it, and remake "
            "the release that holds the files, if one does",
        )
        for dataset in datasets
        if dataset.next_edition is not None and dataset.next_edition <= today
    ]


def check_sources(site: str, region: str) -> list[Problem]:
    """Checks the live site, then every dataset in the catalogue, and lists the editions due."""
    datasets = load_catalogue().datasets.datasets
    today = datetime.date.today()
    return check_site(site, region) + check_datasets(datasets) + behind(datasets, today)


def report(problems: Sequence[Problem]) -> str:
    """The issue's text: a table of the addresses that did not answer."""
    noun = "address" if len(problems) == 1 else "addresses"
    lines = [
        f"{len(problems)} {noun} did not answer in the monthly check, or may be behind.",
        "",
        "A dataset's page that went away can mean that the dataset moved or ended: find its new",
        "address and update its `url` in `catalogue/datasets.yaml`. A server can also be down for",
        "a day. A dataset whose next edition is due needs its pinned files and `next_edition`",
        "updated. This issue closes by itself when everything answers again.",
        "",
        "| What | Address | Why |",
        "| --- | --- | --- |",
    ]
    lines += [f"| {_cell(p.what)} | {_cell(p.url)} | {_cell(p.reason)} |" for p in problems]
    return "\n".join(lines) + "\n"


def _cell(text: str) -> str:
    return text.replace("|", "\\|")
