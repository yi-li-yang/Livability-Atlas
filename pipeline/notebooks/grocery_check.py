"""Check the rule that tells a supermarket from a convenience shop against GEOLYTIX Retail Points.

Run by hand at the first build and at every manual update (docs/maintenance.md), from the repo
root: `just grocery-check <path to GEOLYTIX's zip or csv>`. It reads London's pooled places
from the data folder (fetching Overture's and OpenStreetMap's if they are missing), matches each
GEOLYTIX store in Greater London to a pooled grocery of the same chain within 100 m, and reports:

- coverage: the share of GEOLYTIX's stores that the pooled places hold, as a grocery of the same
  chain within 100 m (a gap in the sources, not in the rule; spike S6 found about 76%);
- found: among matched stores of 280 m² or more, the share the rule calls a supermarket;
- right: among matched groceries the rule calls a supermarket, the share GEOLYTIX puts at 280 m²
  or more.

The aims are 85% found and 90% right (docs/specs/2026-12-03-grocery-choice.md). The
fascias behind each kind of miss are listed, so the lists in `atlas.indicators.supermarkets` can
be fixed. Never imported by `atlas`.
"""

import re
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial import KDTree

from atlas.datasets.world import openstreetmap, overture
from atlas.indicators import places as place_pool
from atlas.indicators import supermarkets
from atlas.paths import data_dir as default_data_dir

RADIUS = 100.0  # metres
SMALL = "< 3,013 ft2 (280m2)"
# The aims: found at least 85%, right at least 90%. The first run (v49, 2026-12-03) set "found"
# at 85%, not 90%: what it misses are the larger stores among small-format names (a Tesco
# Express, a Co-op, a Sainsbury's Local), which no name can tell from the rest of their format.
AIM_FOUND = 0.85
AIM_RIGHT = 0.90
BOX = (-0.62, 51.22, 0.42, 51.75)  # Greater London and a margin, in degrees


def read_geolytix(path: Path) -> pd.DataFrame:
    """GEOLYTIX's stores in Greater London, with `fascia`, `retailer`, `bng_e`, `bng_n` and
    `large` (280 m² or more)."""
    if path.suffix == ".zip":
        with zipfile.ZipFile(path) as archive:
            name = next(n for n in archive.namelist() if n.endswith(".csv"))
            with archive.open(name) as file:
                table = pd.read_csv(file, encoding="utf-8")
    else:
        table = pd.read_csv(path, encoding="utf-8")
    london = table.loc[table["county"] == "Greater London"].reset_index(drop=True)
    return london.assign(large=london["size_band"] != SMALL)


def words(text: object) -> set[str]:
    if not isinstance(text, str):
        return set()
    return set(re.findall(r"[a-z0-9]+", text.lower().replace("'", "")))


# The words a pooled name may use for a retailer whose own name says them differently.
ALIASES = {
    "Marks and Spencer": {"marks", "spencer", "m"},
    "The Co-operative Group": {"co", "op", "coop", "cooperative"},
}
OTHER_WORDS = {"the", "and", "group", "society", "stores", "market"}


def retailer_words(retailer: str) -> set[str]:
    if retailer in ALIASES:
        return ALIASES[retailer]
    if "co-operative" in retailer.lower():
        return ALIASES["The Co-operative Group"]
    return words(retailer) - OTHER_WORDS


def match(stores: pd.DataFrame, groceries: pd.DataFrame) -> np.ndarray:
    """For each store, the index of the pooled grocery that is the same shop, or -1: the nearest
    within 100 m whose name or brand shares a word with the retailer's. A store with none is a gap
    in the sources' coverage, not a test of the rule."""
    xy = np.column_stack([groceries["Easting"], groceries["Northing"]])
    tree = KDTree(xy)
    names = [
        words(n) | words(b) for n, b in zip(groceries["name"], groceries["brand"], strict=True)
    ]
    found = np.full(len(stores), -1)
    for i, (x, y, retailer) in enumerate(
        zip(stores["bng_e"], stores["bng_n"], stores["retailer"], strict=True)
    ):
        key = retailer_words(retailer)
        near = [j for j in tree.query_ball_point([x, y], RADIUS) if names[j] & key]
        if near:
            found[i] = min(near, key=lambda j: np.hypot(xy[j, 0] - x, xy[j, 1] - y))
    return found


def main(path: Path, data_dir: Path) -> int:
    stores = read_geolytix(path)
    found = place_pool.pool(
        overture.read_places(overture.fetch(data_dir, "london", BOX)),
        openstreetmap.places(data_dir, "london"),
    )
    groceries = found["grocery"]
    rule = np.array(supermarkets.supermarket_mask(groceries))
    twin = match(stores, groceries)
    matched = twin >= 0
    print(f"GEOLYTIX stores in Greater London: {len(stores)}; pooled groceries: {len(groceries)}")
    print(
        f"coverage: {matched.mean():.1%} of the stores have a pooled grocery "
        "of their chain within 100 m"
    )

    called = np.zeros(len(stores), dtype=bool)
    called[matched] = rule[twin[matched]]
    large = stores["large"].to_numpy()
    found_share = called[matched & large].mean()
    print(f"found: {found_share:.1%} of {int((matched & large).sum())} matched large stores")
    missed = stores.loc[matched & large & ~called]
    print("  missed, by fascia:", missed["fascia"].value_counts().head(15).to_dict())

    # Each pooled supermarket that matched a store, judged by that store's size band.
    judged = pd.DataFrame({"grocery": twin[matched], "large": large[matched]})
    judged = judged.loc[rule[judged["grocery"].to_numpy()]].drop_duplicates("grocery")
    right_share = judged["large"].mean()
    print(
        f"right: {right_share:.1%} of {len(judged)} matched groceries the rule calls supermarkets"
    )
    wrong = stores.loc[matched & ~large & called]
    print("  wrongly counted, by fascia:", wrong["fascia"].value_counts().head(15).to_dict())
    names = groceries.loc[judged.loc[~judged["large"], "grocery"], "name"]
    print("  their pooled names:", names.value_counts().head(15).to_dict())

    chains = np.array(
        [
            bool(
                supermarkets.LARGE_CHAINS.search(
                    f"{supermarkets._words(n)} {supermarkets._words(b)}"
                )
            )
            for n, b in zip(groceries["name"], groceries["brand"], strict=True)
        ]
    )
    independent = rule & ~chains
    print(
        f"independents: {int(independent.sum())} of the rule's {int(rule.sum())} supermarkets are "
        "not a large chain (GEOLYTIX cannot check them); the commonest names:",
        groceries.loc[independent, "name"].value_counts().head(15).to_dict(),
    )
    print(f"the rule's lists were last checked against {supermarkets.CHECKED_AGAINST}")
    passed = found_share >= AIM_FOUND and right_share >= AIM_RIGHT
    print(
        "PASS" if passed else f"FAIL: the aims are {AIM_FOUND:.0%} found and {AIM_RIGHT:.0%} right"
    )
    return 0 if passed else 1


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: grocery_check.py <GEOLYTIX zip or csv> [data dir]")
    data = Path(sys.argv[2]) if len(sys.argv) > 2 else default_data_dir()
    sys.exit(main(Path(sys.argv[1]), data))
