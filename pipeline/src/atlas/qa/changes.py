"""Changes since the previous build: what moved enough to need a look, and what moved so far
that the build should not be published unattended."""

from dataclasses import dataclass

from atlas.publish.manifest import ManifestDataset
from atlas.qa.cells import Cells
from atlas.qa.format import number, share
from atlas.qa.results import SHOWN, Result, Status
from atlas.qa.stats import ColumnStats, column_stats

COVERAGE_MOVE = 0.01  # a point of the share of cells with a value
MEDIAN_MOVE = 0.05  # five per cent of the median
# A build that moves this far from the previous one is not published until someone looks:
# a source that changed its format, lost its rows or changed its unit shows up this way.
COVERAGE_LOSS = 0.05  # five points of the share of cells with a value
MEDIAN_JUMP = 0.25  # a quarter of the median


@dataclass(frozen=True)
class Snapshot:
    """What a build is compared by."""

    cells: int
    stats: list[ColumnStats]
    datasets: list[ManifestDataset]


def snapshot(cells: Cells) -> Snapshot:
    return Snapshot(cells.count, column_stats(cells), cells.manifest.datasets)


def compare(now: Snapshot, before: Snapshot) -> list[str]:
    """One plain sentence for each change, or none when the two builds agree."""
    lines: list[str] = []
    if now.cells != before.cells:
        lines.append(f"Cells: {before.cells:,} before, {now.cells:,} now.")
    old = {s.column: s for s in before.stats}
    new = {s.column: s for s in now.stats}
    added = [s.label for s in now.stats if s.column not in old]
    removed = [s.label for s in before.stats if s.column not in new]
    if added:
        lines.append(f"Added: {', '.join(added)}.")
    if removed:
        lines.append(f"Removed: {', '.join(removed)}.")
    for stat in now.stats:
        previous = old.get(stat.column)
        if previous is None:
            continue
        if abs(stat.valued - previous.valued) >= COVERAGE_MOVE - 1e-9:
            lines.append(
                f"{stat.label}: the share of cells with a value moved from "
                f"{share(previous.valued)} to {share(stat.valued)}."
            )
        if (
            stat.median is not None
            and previous.median is not None
            and abs(stat.median - previous.median) >= MEDIAN_MOVE * abs(previous.median) - 1e-12
            and stat.median != previous.median
        ):
            lines.append(
                f"{stat.label}: the median moved from {number(previous.median)} to "
                f"{number(stat.median)} ({stat.unit})."
            )
    lines += _dataset_changes(now.datasets, before.datasets)
    return lines


def _dataset_changes(now: list[ManifestDataset], before: list[ManifestDataset]) -> list[str]:
    old = {d.id: d for d in before}
    new = {d.id: d for d in now}
    lines = [f"Added dataset: {i}." for i in sorted(new.keys() - old.keys())]
    lines += [f"Removed dataset: {i}." for i in sorted(old.keys() - new.keys())]
    for dataset_id in sorted(new.keys() & old.keys()):
        for field in ("date", "licence"):
            a, b = getattr(old[dataset_id], field), getattr(new[dataset_id], field)
            if a != b:
                lines.append(f"Dataset {dataset_id}: the {field} moved from {a} to {b}.")
    return lines


def anomalies(now: Snapshot, before: Snapshot, *, accepted: bool = False) -> list[Result]:
    """The checks that a build has not moved too far from the previous one. A change that is
    meant (a new method, or a dataset left out) is `accepted`, and is then only a warning."""
    bad: Status = "warn" if accepted else "fail"
    old = {s.column: s for s in before.stats}
    new = {s.column: s for s in now.stats}
    lost = [
        f"{s.label}: {share(old[s.column].valued)} before, {share(s.valued)} now."
        for s in now.stats
        if s.column in old and old[s.column].valued - s.valued >= COVERAGE_LOSS - 1e-9
    ]
    jumped = [
        f"{s.label}: {number(was)} before, {number(median)} now."
        for s in now.stats
        if s.column in old
        and _jumped(old[s.column], s)
        and (was := old[s.column].median) is not None
        and (median := s.median) is not None
    ]
    gone = [f"{s.label}." for s in before.stats if s.column not in new]
    cells = [] if now.cells == before.cells else [f"{before.cells:,} before, {now.cells:,} now."]
    return [
        _result("The region has as many cells as the previous build", cells, bad),
        _result(
            f"No measured indicator lost {COVERAGE_LOSS:.0%} or more of the cells with a value",
            lost,
            bad,
        ),
        _result(f"No measured indicator's median moved by {MEDIAN_JUMP:.0%} or more", jumped, bad),
        _result("No measured indicator is gone since the previous build", gone, "warn"),
    ]


def _jumped(before: ColumnStats, now: ColumnStats) -> bool:
    """Whether the median moved by `MEDIAN_JUMP` or more of what it is measured against: the median
    itself for values of one sign, and their spread (p5 to p95) for values that cross zero, such
    as a price trend, whose median can be near zero."""
    if before.median is None or now.median is None:
        return False
    if before.p5 is not None and before.p95 is not None and before.p5 < 0 < before.p95:
        scale = before.p95 - before.p5
    else:
        scale = abs(before.median)
    return scale > 0 and abs(now.median - before.median) >= MEDIAN_JUMP * scale - 1e-12


def _result(name: str, offenders: list[str], status: Status) -> Result:
    """A check that passes with no offenders, and names the first few of them otherwise."""
    if not offenders:
        return Result("Changes", name, "pass")
    more = len(offenders) - SHOWN
    detail = " ".join(offenders[:SHOWN]) + (f" And {more} more." if more > 0 else "")
    return Result("Changes", name, status, detail)
