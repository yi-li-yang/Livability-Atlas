"""Which grocery shops are supermarkets: stores of 280 m² or more, the line of the Sunday Trading
Act 1994 and the top of GEOLYTIX's smallest size band (the spec of 2026-12-03, grocery choice).

The places name no size, so a rule reads their name, brand and category, in this order: a large
chain's large format (a Tesco Extra, an Asda Superstore, an M&S Foodhall) is a supermarket; a name
that marks a small format (a Tesco Express, a Sainsbury's Local, a Co-op) is not; a chain whose
other stores are large (Lidl, Sainsbury's, Iceland) is; otherwise the category decides. Overture
files most chains' stores as `grocery_store`, whatever their size, so the category alone says
little. The lists were last checked by hand against GEOLYTIX Retail Points
(`pipeline/notebooks/grocery_check.py`, `docs/maintenance.md`).
"""

import re

import pandas as pd

CHECKED_AGAINST = "GEOLYTIX Retail Points v49 (September 2026)"

# The category of a large grocery store, in Overture and in OpenStreetMap's `shop` tag.
CANDIDATES = {"supermarket"}

# Words of a large format. They count only with a large chain's name ("Tesco Extra", "Aldi
# Local"), as independent shops call themselves a superstore too, and a Nisa Extra is small.
LARGE_FORMATS = re.compile(r"\b(extra|superstore|supercentre|hypermarket|foodhall|aldi local)\b")
# Names of the small formats, as words of a name in lower case without punctuation.
CONVENIENCE = re.compile(
    r"\b("
    r"express|local|daily|little waitrose|"
    r"co op|coop|co operative|cooperative|"
    r"spar|londis|nisa|costcutter|one stop|premier|budgens|mace|best one|bestone|"
    r"simply fresh|go local|day today|"
    r"convenience|mini market|minimarket|food and wine|food wine|off licence|"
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
    chain = LARGE_CHAINS.search(words) is not None
    if chain and LARGE_FORMATS.search(words):
        return True
    if CONVENIENCE.search(words):
        return False
    return chain or category in CANDIDATES


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def supermarket_mask(groceries: pd.DataFrame) -> list[bool]:
    """For each row of a table of grocery shops (with `category`, `name` and `brand`), whether it
    is a supermarket. A place that both sources list is judged by both names and brands together
    (`twin_name`, `twin_brand`, from `places.pool`), with its own category or else its twin's:
    against GEOLYTIX this was right for 95% where Overture's row alone was right for 93%."""
    none: list[object] = [None] * len(groceries)
    twin = {
        c: groceries[f"twin_{c}"].tolist() if f"twin_{c}" in groceries else none
        for c in ("name", "brand", "category")
    }
    keep = [
        is_supermarket(
            category if isinstance(category, str) else (other if isinstance(other, str) else None),
            f"{_text(name)} {_text(other_name)}",
            f"{_text(brand)} {_text(other_brand)}",
        )
        for category, name, brand, other, other_name, other_brand in zip(
            groceries["category"],
            groceries["name"],
            groceries["brand"],
            twin["category"],
            twin["name"],
            twin["brand"],
            strict=True,
        )
    ]
    return keep


def supermarkets(groceries: pd.DataFrame) -> pd.DataFrame:
    """The rows of a table of grocery shops that are supermarkets (`supermarket_mask`)."""
    return groceries.loc[supermarket_mask(groceries)].reset_index(drop=True)
