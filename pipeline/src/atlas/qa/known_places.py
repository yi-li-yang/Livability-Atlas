"""The QA report's check of the region's known places ("Places you may know" in the app): each one
should be in the bundle, in a hex cell with enough homes to be scored, in the borough the region
file names and in a neighbourhood whose name holds its own. A miss is a warning, not a failure: the
list is a help to newcomers, and a refresh should not stop for it."""

from collections.abc import Sequence

import h3

from atlas.catalogue.models import KnownPlace
from atlas.qa.cells import Cells
from atlas.qa.results import Result, some

GROUP = "The bundle"
NAME = "The known places are in hex cells with a score, in their boroughs"


def known_place_checks(cells: Cells, places: Sequence[KnownPlace]) -> list[Result]:
    if not places:
        return []
    manifest = cells.manifest
    row = {c: i for i, c in enumerate(cells.table["cell"].to_pylist())}
    homes = (
        cells.table[manifest.homes.column].to_pylist()
        if manifest.homes is not None and manifest.homes.column in cells.table.column_names
        else None
    )
    listing = manifest.neighbourhoods
    of_cell = (
        cells.table["neighbourhood"].to_pylist()
        if listing is not None and "neighbourhood" in cells.table.column_names
        else None
    )
    problems = []
    for place in places:
        i = row.get(h3.latlng_to_cell(place.lat, place.lng, manifest.grid.resolution))
        if i is None:
            problems.append(f"{place.name}: not in the bundle")
            continue
        if homes is not None and manifest.homes is not None and homes[i] < manifest.homes.minimum:
            problems.append(f"{place.name}: {homes[i]} homes")
        position = of_cell[i] if of_cell is not None else None
        if listing is None or position is None:
            continue
        neighbourhood = listing[position]
        if neighbourhood.area != place.area:
            problems.append(f"{place.name}: in {neighbourhood.area}, not {place.area}")
        elif place.name.lower() not in neighbourhood.name.lower():
            problems.append(f"{place.name}: in the neighbourhood {neighbourhood.name}")
    if not problems:
        count = len(places)
        return [Result(GROUP, NAME, "pass", f"{count} place{'' if count == 1 else 's'}")]
    return [Result(GROUP, NAME, "warn", some(problems))]
