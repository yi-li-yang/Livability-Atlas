"""Which grocery shops are supermarkets: stores of 280 m² or more, the line of the Sunday Trading
Act 1994 and the top of GEOLYTIX's smallest size band (the spec of 2026-12-03, grocery choice).

The places name no size, so a rule reads their name, brand and category, in this order: a name
that marks a large format (a Tesco Extra, a superstore, an M&S Foodhall) is a supermarket; a name
that marks a small format (a Tesco Express, a Sainsbury's Local, a Co-op) is not; a chain whose
other stores are large (Lidl, Sainsbury's, Iceland) is; otherwise the category decides. Overture
files most chains' stores as `grocery_store`, whatever their size, so the category alone says
little. The lists were last checked by hand against GEOLYTIX Retail Points
(`pipeline/notebooks/grocery_check.py`, `docs/maintenance.md`).
"""

import re

import pandas as pd

CHECKED_AGAINST = "GEOLYTIX Retail Points v49 (September 2026)"

# The categories of a large grocery store: Overture's, and OpenStreetMap's `shop` values.
CANDIDATES = {"supermarket", "hypermarket", "wholesale_store", "warehouse_store"}

# Names of the large formats, which beat everything else.
LARGE_FORMATS = re.compile(r"\b(extra|superstore|hypermarket|foodhall|aldi local)\b")
# Names of the small formats, as words of a name in lower case without punctuation.
CONVENIENCE = re.compile(
    r"\b("
    r"express|local|daily|little waitrose|"
    r"co op|coop|co operative|cooperative|"
    r"spar|londis|nisa|costcutter|one stop|premier|budgens|mace|best one|bestone|"
    r"simply fresh|go local|day today|"
    r"convenience|mini market|minimarket|food and wine|off licence|"
    # M&S Simply Food is mostly a petrol station's or a railway station's shop in the sources,
    # and the bigger high-street ones are named M&S or M&S Foodhall.
    r"simply food|to go|"
    # not a shop at all
    r"atm|cash machine"
    r")\b"
)
# The chains whose other stores are 280 m² or more. Overture files most of them as
# `grocery_store`, so the name decides and not the category.
LARGE_CHAINS = re.compile(
    r"\b("
    r"lidl|aldi|iceland|sainsburys|sainsbury|waitrose|tesco|asda|morrisons|"
    r"m s|marks and spencer|marks spencer|farmfoods|food warehouse|costco|booths|"
    r"whole foods|whole foods market|makro|amazon fresh"
    r")\b"
)


def _words(text: object) -> str:
    if not isinstance(text, str):
        return ""
    return " ".join(re.findall(r"[a-z0-9]+", text.lower().replace("'", "").replace("’", "")))


def is_supermarket(category: str | None, name: str | None, brand: str | None) -> bool:
    """Whether a grocery shop is a supermarket of 280 m² or more, by its name, brand and
    category."""
    words = f"{_words(name)} | {_words(brand)}"
    if LARGE_FORMATS.search(words):
        return True
    if CONVENIENCE.search(words):
        return False
    if LARGE_CHAINS.search(words):
        return True
    return category in CANDIDATES


def supermarkets(groceries: pd.DataFrame) -> pd.DataFrame:
    """The rows of a table of grocery shops (with `category`, `name` and `brand`) that are
    supermarkets."""
    keep = [
        is_supermarket(c if isinstance(c, str) else None, n, b)
        for c, n, b in zip(
            groceries["category"], groceries["name"], groceries["brand"], strict=True
        )
    ]
    return groceries.loc[keep].reset_index(drop=True)
