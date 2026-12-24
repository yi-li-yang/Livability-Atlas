"""Checks a written bundle, writes its QA report beside it, and publishes it unless a check failed.

Publishing is moving `latest.json`, which the web app follows. A bundle that fails stays on disk
with its report, so that the report can be read, and is not published.
"""

import json
from pathlib import Path

from atlas.catalogue.load import Catalogue
from atlas.publish.bundle import previous_version, publish_latest, published_version
from atlas.publish.listings import PLANNED_SITES_FILE
from atlas.qa.regional import Regional
from atlas.qa.report import Report, check_bundle, write_report


def check(
    bundle: Path,
    catalogue: Catalogue,
    *,
    regional: Regional | None = None,
    accept_changes: bool = False,
) -> Report:
    """Checks a written bundle against the one that publishing it would replace, and writes the
    report beside it. It does not publish. A large move from that bundle fails, unless
    `accept_changes` says that it is meant."""
    region_dir = bundle.parent
    replaced = previous_version(region_dir, bundle.name)
    report = check_bundle(
        bundle,
        catalogue,
        previous=region_dir / replaced if replaced is not None else None,
        published=published_version(region_dir) == bundle.name,
        regional=regional,
        accept_changes=accept_changes,
    )
    write_report(bundle, report)
    return report


def not_public(bundle: Path, catalogue: Catalogue) -> list[str]:
    """The datasets of a bundle that may not go into the public build, such as those of a build
    made with `--local-only`. The dataset of the planned sites counts wherever the bundle holds
    their file, whether or not the manifest lists it, and a file that no manifest entry explains
    may not be published either."""
    manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    closed = {d.id for d in catalogue.datasets.datasets if not d.public}
    held = {d["id"] for d in manifest["datasets"]}
    planned = manifest.get("planned_sites")
    if planned is not None:
        held.add(planned["dataset"])
    elif (bundle / PLANNED_SITES_FILE).exists():
        return sorted(held & closed) + [PLANNED_SITES_FILE]
    return sorted(held & closed)


def release(
    bundle: Path,
    catalogue: Catalogue,
    *,
    regional: Regional | None = None,
    accept_changes: bool = False,
) -> Report:
    """Checks a written bundle, and publishes it if no check failed. A bundle that holds a dataset
    that may not be published is refused (ValueError) before it is checked."""
    closed = not_public(bundle, catalogue)
    if closed:
        raise ValueError(
            f"{bundle.name} holds {', '.join(closed)}, which may not be published "
            "(public: false in the catalogue)"
        )
    report = check(bundle, catalogue, regional=regional, accept_changes=accept_changes)
    if not report.failed:
        publish_latest(bundle.parent, bundle.name)
    return report
