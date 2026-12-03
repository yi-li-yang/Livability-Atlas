"""Which grocery shops are supermarkets: stores of 280 m² or more, the line of the Sunday Trading
Act 1994 and the top of GEOLYTIX's smallest size band (the spec of 2026-12-03, grocery choice).

The places name no size, so a rule reads their category, name and brand. A name that marks a
small format (a Tesco Express, a Sainsbury's Local, a Co-op) is not a supermarket, whatever its
category; a name that marks a large format (a Tesco Extra, a superstore) is one; otherwise the
category decides. The lists were last checked by hand against GEOLYTIX Retail Points
(`pipeline/notebooks/grocery_check.py`, `docs/maintenance.md`).
"""

import re

import pandas as pd

CHECKED_AGAINST = "GEOLYTIX Retail Points v49 (September 2026)"

# The categories of a large grocery store: Overture's, and OpenStreetMap's `shop` values.
CANDIDATES = {"supermarket", "hypermarket", "wholesale_store", "warehouse_store"}

# Names of the small formats, as words of a name in lower case without punctuation.
CONVENIENCE = re.compile(
    r"\b("
    r"express|local|daily|metro local|little waitrose|"
    r"co op|coop|co operative|cooperative|"
    r"spar|londis|nisa|costcutter|one stop|premier|budgens|mace|best one|bestone|"
    r"simply fresh|amazon fresh|go local|day today|"
    r"convenience|mini market|minimarket|food and wine|off licence"
    r")\b"
)
# Names of the large formats.
FULL_SIZE = re.compile(r"\b(extra|superstore|hypermarket)\b")


def _words(text: object) -> str:
    if not isinstance(text, str):
        return ""
    return " ".join(re.findall(r"[a-z0-9]+", text.lower().replace("'", "")))


def is_supermarket(category: str | None, name: str | None, brand: str | None) -> bool:
    """Whether a grocery shop is a supermarket of 280 m² or more, by its name, brand and
    category."""
    words = f"{_words(name)} | {_words(brand)}"
    if CONVENIENCE.search(words):
        return False
    if FULL_SIZE.search(words):
        return True
    return category in CANDIDATES


def supermarkets(groceries: pd.DataFrame) -> pd.DataFrame:
    """The rows of a table of grocery shops (with `category`, `name` and `brand`) that are
    supermarkets."""
    keep = [
        is_supermarket(c if isinstance(c, str) else None, n, b)
        for c, n, b in zip(groceries["category"], groceries["name"], groceries["brand"], strict=True)
    ]
    return groceries.loc[keep].reset_index(drop=True)
