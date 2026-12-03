import pandas as pd
import pytest

from atlas.indicators import supermarkets


@pytest.mark.parametrize(
    ("category", "name", "brand", "expected"),
    [
        ("supermarket", "Lidl", None, True),
        ("supermarket", "Tesco Superstore", None, True),
        ("supermarket", None, None, True),
        ("convenience_store", "Tesco Extra", None, True),
        ("supermarket", "Tesco Express", None, False),
        ("supermarket", "TESCO EXPRESS", None, False),
        ("supermarket", "Sainsbury's Local", None, False),
        ("supermarket", "X", "Co-op", False),
        ("supermarket", "Co-op Food", None, False),
        ("convenience_store", "Londis", None, False),
        ("greengrocer", "Fresh Fruit", None, False),
        (None, None, None, False),
    ],
)
def test_is_supermarket(category, name, brand, expected):
    assert supermarkets.is_supermarket(category, name, brand) is expected


def test_supermarkets_keeps_the_rows_that_are_supermarkets():
    groceries = pd.DataFrame(
        {
            "Easting": [1.0, 2.0, 3.0],
            "Northing": [1.0, 2.0, 3.0],
            "name": ["Lidl", "Tesco Express", None],
            "cuisine": [None, None, None],
            "category": ["supermarket", "supermarket", "convenience_store"],
            "brand": [None, None, None],
        }
    )
    found = supermarkets.supermarkets(groceries)
    assert found["name"].tolist() == ["Lidl"]
    assert list(found.columns) == list(groceries.columns)
