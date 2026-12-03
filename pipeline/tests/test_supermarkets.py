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
        ("grocery_store", "Lidl", None, True),
        ("grocery_store", "Sainsbury's", None, True),
        ("grocery_store", "ALDI", None, True),
        ("grocery_store", "Aldi Local", None, True),
        ("grocery_store", "Iceland Foods", None, True),
        ("grocery_store", "M&S Simply Food", None, False),
        ("grocery_store", "M&S Food To Go", None, False),
        ("grocery_store", "Tesco Bank ATM", None, False),
        ("grocery_store", "Amazon Fresh", None, True),
        ("grocery_store", "M&S Foodhall", None, True),
        ("grocery_store", "Tesco Metro", None, True),
        ("convenience", None, "Waitrose", True),
        ("supermarket", "Little Waitrose", None, False),
        ("grocery_store", "Morrisons Daily", None, False),
        ("grocery_store", "Asda Express", None, False),
        ("grocery_store", "Abc Food and Wine", None, False),
        ("supermarket", "Siragro Food & Wine", None, False),
        ("grocery_store", "Bob's Grocers", None, False),
        ("grocery_store", "Sarin Superstore", None, False),
        ("grocery_store", "Kourosh London Hypermarket", None, False),
        ("supermarket", "Nisa Extra", None, False),
        ("supermarket", "Express Superstore", None, False),
        ("supermarket", "Londis Shepperton Superstore", None, False),
        ("grocery_store", "Asda Superstore", None, True),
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


def test_a_place_both_sources_list_is_judged_by_both_names():
    groceries = pd.DataFrame(
        {
            "Easting": [1.0, 2.0, 3.0],
            "Northing": [1.0, 2.0, 3.0],
            "name": ["M&S Simply Food", "Sainsbury's", "Lidl"],
            "cuisine": [None, None, None],
            "category": ["convenience_store", "grocery_store", "grocery_store"],
            "brand": [None, None, None],
            "twin_name": ["M&S Foodhall", "Sainsbury's Local", None],
            "twin_category": ["supermarket", "convenience", None],
            "twin_brand": ["Marks & Spencer", "Sainsbury's", None],
        }
    )
    assert supermarkets.supermarkets(groceries)["name"].tolist() == ["M&S Simply Food", "Lidl"]
