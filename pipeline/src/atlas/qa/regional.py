"""What the QA report knows about one region: its named places, known facts and relations, and the
places most people know.

The first three live with the region's datasets, in `datasets/cities/<region>/facts.py`, which
defines `PLACES` (name to latitude and longitude), `FACTS` (a `Facts`) and `RELATIONS`. A region
without that file has none, and its report says so. The known places are in the region file of the
catalogue (`known_places`).
"""

from dataclasses import dataclass, field
from importlib import import_module

from atlas.catalogue.load import load_catalogue
from atlas.catalogue.models import KnownPlace
from atlas.qa.facts import Fact
from atlas.qa.relations import Relation


@dataclass(frozen=True)
class Regional:
    places: dict[str, tuple[float, float]]
    facts: list[Fact]
    relations: list[Relation]
    known: list[KnownPlace] = field(default_factory=list)


def regional(region_id: str) -> Regional:
    region = load_catalogue().regions.get(region_id)
    known = list(region.known_places) if region is not None else []
    module = f"atlas.datasets.cities.{region_id.replace('-', '_')}.facts"
    try:
        found = import_module(module)
    except ModuleNotFoundError as error:
        # The region's folder or its facts file is missing, which is fine. Any other missing
        # module, such as an import inside the file, is a real error.
        missing = error.name or ""
        if missing != module and not module.startswith(missing + "."):
            raise
        return Regional({}, [], [], known)
    return Regional(dict(found.PLACES), list(found.FACTS.all), list(found.RELATIONS), known)
