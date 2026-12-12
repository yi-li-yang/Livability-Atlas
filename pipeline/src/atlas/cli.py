"""The `atlas` command line."""

import datetime
from pathlib import Path
from typing import Annotated

import pyarrow.parquet as pq
import typer

from atlas.build import build_region
from atlas.catalogue.load import load_catalogue, validate_catalogue
from atlas.catalogue.schema import write_schemas
from atlas.download_check import check_downloads
from atlas.paths import CATALOGUE_DIR, SCHEMAS_DIR
from atlas.paths import data_dir as default_data_dir
from atlas.publish.bundle import published_version
from atlas.qa.release import check, release
from atlas.qa.report import Report, describe
from atlas.source_check import behind, check_sources
from atlas.source_check import report as source_report

app = typer.Typer(help="Livability Atlas data pipeline.", no_args_is_help=True)

DataDir = Annotated[
    Path | None,
    typer.Option("--data-dir", help="Where raw and published data live (default: ATLAS_DATA_DIR)."),
]
AcceptChanges = Annotated[
    bool,
    typer.Option(
        "--accept-changes",
        help="A large move from the previous build is meant: warn instead of failing.",
    ),
]


@app.callback()
def main() -> None:
    """Livability Atlas data pipeline."""


@app.command()
def validate(
    catalogue_dir: Annotated[
        Path, typer.Option(help="The folder holding factors.yaml and datasets.yaml.")
    ] = CATALOGUE_DIR,
) -> None:
    """Check the factor catalogue against its rules."""
    problems = validate_catalogue(catalogue_dir)
    if not problems:
        typer.echo("The catalogue passes.")
        return
    for problem in problems:
        typer.echo(problem, err=True)
    noun = "problem" if len(problems) == 1 else "problems"
    typer.echo(f"{len(problems)} {noun} in {catalogue_dir}.", err=True)
    raise typer.Exit(code=1)


@app.command()
def schemas(
    output_dir: Annotated[
        Path, typer.Option(help="Where to write the JSON Schema files.")
    ] = SCHEMAS_DIR,
) -> None:
    """Export the catalogue models to JSON Schema, for the web app's types."""
    for path in write_schemas(output_dir):
        typer.echo(f"wrote {path}")


@app.command()
def build(
    region: Annotated[str, typer.Argument(help="The region to build, such as london.")],
    data_dir_option: DataDir = None,
    commercial: Annotated[
        bool,
        typer.Option(
            "--commercial",
            help="Leave out indicators from datasets without a licence for commercial use (D07).",
        ),
    ] = False,
    local_only: Annotated[
        bool,
        typer.Option(
            "--local-only",
            help="Keep the indicators from datasets that may not be published, and never publish.",
        ),
    ] = False,
    accept_changes: AcceptChanges = False,
) -> None:
    """Build a region's data bundle from raw downloads, fetching what is missing.

    The bundle is checked and its QA report written beside it. It is published only if no check
    failed, and never with `--local-only`, which keeps the datasets that may not be published.
    """
    try:
        bundle = build_region(
            region,
            data_dir=data_dir_option,
            commercial=commercial,
            public=not local_only,
            publish=False,
        )
    except (KeyError, ValueError) as error:
        typer.echo(f"Cannot build {region}: {error}", err=True)
        raise typer.Exit(code=1) from error
    cells = len(pq.read_table(bundle / "cells.parquet"))
    typer.echo(f"Built {cells} cells into {bundle}")
    catalogue = load_catalogue(CATALOGUE_DIR)
    if local_only:
        _say(check(bundle, catalogue, accept_changes=accept_changes), bundle, publishing=False)
        typer.echo("A local-only bundle is not published: it holds datasets that may not be.")
        return
    try:
        report = release(bundle, catalogue, accept_changes=accept_changes)
    except ValueError as error:
        typer.echo(f"Cannot publish {region}: {error}", err=True)
        raise typer.Exit(code=1) from error
    _say(report, bundle, publishing=True)


@app.command()
def qa(
    region: Annotated[str, typer.Argument(help="The region whose bundle to check.")],
    version: Annotated[
        str | None,
        typer.Option("--version", help="The version to check (default: the published one)."),
    ] = None,
    publish: Annotated[
        bool,
        typer.Option("--publish", help="Publish the version if no check fails."),
    ] = False,
    data_dir_option: DataDir = None,
    accept_changes: AcceptChanges = False,
) -> None:
    """Check a built bundle and write its QA report beside it."""
    region_dir = (data_dir_option or default_data_dir()) / "published" / region
    if version is None:
        version = published_version(region_dir)
        if version is None:
            typer.echo(
                f"Cannot check {region}: no published bundle of {region} in {region_dir}", err=True
            )
            raise typer.Exit(code=1)
    bundle = region_dir / version
    if not (bundle / "manifest.json").exists():
        typer.echo(f"Cannot check {region}: no bundle {version} in {region_dir}", err=True)
        raise typer.Exit(code=1)
    catalogue = load_catalogue(CATALOGUE_DIR)
    try:
        report = (release if publish else check)(bundle, catalogue, accept_changes=accept_changes)
    except ValueError as error:
        typer.echo(f"Cannot publish {region}: {error}", err=True)
        raise typer.Exit(code=1) from error
    _say(report, bundle, publishing=publish)


@app.command("travel-check")
def travel_check(
    region: Annotated[str, typer.Argument(help="The region whose estimate to check.")],
    sample: Annotated[int, typer.Option("--sample", help="How many journeys to ask.")] = 300,
    data_dir_option: DataDir = None,
) -> None:
    """Compare the travel estimate for a user's places with TfL's Journey Planner."""
    from atlas.travel_check import check as check_travel

    data_dir = data_dir_option or default_data_dir()
    region_dir = data_dir / "published" / region
    version = published_version(region_dir)
    if version is None:
        typer.echo(f"No published bundle of {region} in {region_dir}", err=True)
        raise typer.Exit(code=1)
    typer.echo(check_travel(region_dir / version, data_dir, region, sample))


@app.command("travel-date")
def travel_date() -> None:
    """Print a Wednesday at least a week ahead, for ATLAS_TRAVEL_DATE in a fresh data refresh."""
    from datetime import date

    from atlas.datasets.cities.london.tfl_api import coming_wednesday

    typer.echo(coming_wednesday(date.today()))


@app.command("noise-snapshot")
def noise_snapshot(
    region: Annotated[str, typer.Argument(help="The region whose noise tiles to pack.")],
    out: Annotated[Path, typer.Option("--out", help="The file to write, a .tar.gz.")],
    data_dir_option: DataDir = None,
) -> None:
    """Download a region's noise tiles from Defra and pack them into one file.

    Defra's service refuses GitHub's runners, so run this on a computer it answers and upload the
    file as the release asset the data refresh restores the tiles from (D28).
    """
    from atlas.build import noise_tiles
    from atlas.datasets.countries.gb import defra_noise

    tiles = noise_tiles(region, data_dir=data_dir_option)
    defra_noise.pack(tiles, out)
    typer.echo(f"Packed {len(tiles)} tiles into {out}")


@app.command("check-sources")
def check_sources_command(
    site: Annotated[
        str, typer.Option("--site", help="The live site's address, such as https://x.github.io/y/.")
    ],
    region: Annotated[str, typer.Option("--region", help="The region whose bundle to check.")] = (
        "london"
    ),
    report_path: Annotated[
        Path | None,
        typer.Option("--report", help="Where to write the list of what did not answer."),
    ] = None,
) -> None:
    """Check that the live site and every dataset's page answer.

    It fails, and writes the list to --report, if something did not answer.
    """
    problems = check_sources(site, region)
    if not problems:
        typer.echo("Everything answers.")
        return
    text = source_report(problems)
    if report_path is not None:
        report_path.write_text(text, encoding="utf-8", newline="\n")
    typer.echo(text, err=True)
    raise typer.Exit(code=1)


@app.command("check-downloads")
def check_downloads_command(data_dir: DataDir = None) -> None:
    """Ask each server a build downloads from for one reply, before the build.

    It fails if a server cannot be reached or refuses this machine, and warns about the rest, and
    about every dataset whose next edition is due. Modules whose files are in raw/ are not asked.
    """
    raw_dir = (data_dir or default_data_dir()) / "raw"
    findings, asked, skipped = check_downloads(raw_dir)
    typer.echo(f"Asked {_plural(asked, 'server', 'servers')}.")
    if skipped:
        typer.echo(f"Not asked, as their files are in {raw_dir}: {', '.join(skipped)}")
    for problem in behind(load_catalogue().datasets.datasets, datetime.date.today()):
        typer.echo(f"::warning::{problem.what}: {problem.reason}.")
    for finding in findings:
        level = "error" if finding.stops else "warning"
        typer.echo(f"::{level}::{finding.server} ({finding.address}): {finding.reason}.")
    stopping = [finding for finding in findings if finding.stops]
    if stopping:
        servers = _plural(len(stopping), "server", "servers")
        typer.echo(f"{servers} would stop the build: it was not started.", err=True)
        raise typer.Exit(code=1)


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def _say(report: Report, bundle: Path, *, publishing: bool) -> None:
    """Tells the outcome of the QA report, and exits with an error if a check failed."""
    region, version = bundle.parent.name, bundle.name
    failed = report.count("fail")
    listed = [r for r in report.results if r.status in ("fail", "warn")]
    if report.failed:
        outcome = f"QA failed: {failed} of {len(report.results)} checks failed"
        outcome += f", so {region} {version} is not published." if publishing else "."
    else:
        outcome = (
            f"QA passed: {_plural(report.count('pass'), 'check', 'checks')}, "
            f"{_plural(report.count('warn'), 'warning', 'warnings')}, "
            f"{report.count('skipped')} skipped."
        )
    typer.echo(f"{outcome} Report: {bundle / 'qa.md'}", err=report.failed)
    for result in listed:
        typer.echo(f"- {describe(result)}", err=report.failed)
    if report.failed:
        if any(r.group == "Changes" and r.status == "fail" for r in report.results):
            typer.echo(
                "It moved far from the previous build. If that is meant, run it again with "
                "`--accept-changes`.",
                err=True,
            )
        if publishing:
            typer.echo(
                f"After a correction, `atlas qa {region} --version {version} --publish` checks it "
                "again and publishes it.",
                err=True,
            )
        raise typer.Exit(code=1)
    if publishing:
        typer.echo(f"Published {region} {version}.")
