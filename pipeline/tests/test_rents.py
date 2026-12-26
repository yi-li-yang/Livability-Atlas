"""The rent estimate for each hex cell: the borough's average, moved by the prices and the rents
of the area (`atlas.indicators.rents`), and the ONS's rents by postcode district it reads."""

from collections.abc import Sequence

import h3
import pandas as pd
import pytest
from openpyxl import Workbook

from atlas.datasets.cities.london import ons_london_rents
from atlas.indicators import pooling, rents

ONE, TWO = "One Bedroom", "Two Bedrooms"


def sample(rows: Sequence[tuple[str, str, float, float]]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=["area", "bedrooms", "count", "median"])


def homes(rows: list[tuple[str, str, int, int]]) -> pd.DataFrame:
    """One row for each home: of (cell, district, private homes, other homes)."""
    out = []
    for cell, district, private, other in rows:
        out += [(cell, district, True)] * private + [(cell, district, False)] * other
    return pd.DataFrame(out, columns=["cell", "district", "private"])


class TestLocalRents:
    owner = {"a": "B1", "b": "B1", "c": "B2"}

    def test_with_no_prices_and_no_district_rents_a_cell_takes_its_boroughs_average(self):
        found = rents.local_rents(
            {"B1": 2000.0, "B2": 3000.0},
            sample([("B1", ONE, 100, 1500), ("B2", ONE, 100, 2200)]),
            sample([]),
            homes([("a", "D1", 5, 5), ("b", "D1", 5, 0), ("c", "D2", 5, 0)]),
            pd.Series(dtype=float),
            self.owner,
            ["a", "b", "c"],
        )
        assert found.to_list() == pytest.approx([2000, 2000, 3000])

    def test_a_cell_with_dearer_homes_has_a_dearer_rent_and_the_borough_keeps_its_average(self):
        found = rents.local_rents(
            {"B1": 2000.0},
            sample([("B1", ONE, 100, 1500)]),
            sample([]),
            homes([("a", "D1", 30, 0), ("b", "D1", 10, 0)]),
            pd.Series({"a": 5000.0, "b": 10000.0}),
            {"a": "B1", "b": "B1"},
            ["a", "b"],
        )
        assert found["b"] / found["a"] == pytest.approx(2**rents.PRICE_SLOPE)
        assert (30 * found["a"] + 10 * found["b"]) / 40 == pytest.approx(2000)

    def test_a_districts_own_rents_move_its_cells_and_count_more_the_more_there_are(self):
        def ratio(count: float) -> float:
            found = rents.local_rents(
                {"B1": 2000.0},
                sample([("B1", ONE, 1000, 1500)]),
                sample([("D1", ONE, count, 1800), ("D2", ONE, count, 1500)]),
                homes([("a", "D1", 10, 0), ("b", "D2", 10, 0)]),
                pd.Series(dtype=float),
                {"a": "B1", "b": "B1"},
                ["a", "b"],
            )
            assert found.mean() == pytest.approx(2000)
            return float(found["a"] / found["b"])

        few, many = ratio(10), ratio(100000)
        assert 1 < few < many
        assert many == pytest.approx(1800 / 1500, rel=0.001)
        assert few == pytest.approx((1800 / 1500) ** (10 / (10 + rents.PRIOR_RENTS)))

    def test_what_the_prices_already_explain_is_not_counted_again(self):
        # D2's rents are dearer by just what its prices say, so its own rents add nothing.
        prices = pd.Series({"a": 5000.0, "b": 10000.0})
        low = 1500 * 0.5 ** (rents.PRICE_SLOPE / 2)  # the borough's middle is between the two
        rows = [("D1", ONE, 500, low), ("D2", ONE, 500, low * 2**rents.PRICE_SLOPE)]
        found = rents.local_rents(
            {"B1": 2000.0},
            sample([("B1", ONE, 1000, 1500)]),
            sample(rows),
            homes([("a", "D1", 10, 0), ("b", "D2", 10, 0)]),
            prices,
            {"a": "B1", "b": "B1"},
            ["a", "b"],
        )
        assert found["b"] / found["a"] == pytest.approx(2**rents.PRICE_SLOPE)

    def test_a_district_across_a_border_is_set_against_both_boroughs(self):
        # D1 lies half in each borough, and its rent is the geometric mean of theirs: no move.
        found = rents.local_rents(
            {"B1": 2000.0, "B2": 3000.0},
            sample([("B1", ONE, 100, 1000), ("B2", ONE, 100, 4000)]),
            sample([("D1", ONE, 500, 2000)]),
            homes([("a", "D1", 10, 0), ("c", "D1", 10, 0), ("b", "D9", 10, 0)]),
            pd.Series(dtype=float),
            self.owner,
            ["a", "b", "c"],
        )
        assert found.to_list() == pytest.approx([2000, 2000, 3000])

    def test_a_gap_in_the_prices_takes_the_price_of_the_nearest_cells_not_the_boroughs(self):
        middle = h3.latlng_to_cell(51.5, -0.1, 9)
        beside, far = h3.grid_ring(middle, 1)[0], h3.grid_ring(middle, rents.REACH + 3)[0]
        cells = [middle, beside, far]
        found = rents.local_rents(
            {"B1": 2000.0},
            sample([("B1", ONE, 100, 1500)]),
            sample([]),
            homes([(c, "D1", 10, 0) for c in cells]),
            pd.Series({beside: 5000.0, far: 10000.0}),
            dict.fromkeys(cells, "B1"),
            cells,
        )
        assert found[middle] == pytest.approx(found[beside]) and found[far] > found[beside]

    def test_a_cell_without_homes_takes_the_rent_beside_it_or_else_the_boroughs_average(self):
        middle = h3.latlng_to_cell(51.5, -0.1, 9)
        beside, far = h3.grid_ring(middle, 1)[0], h3.grid_ring(middle, rents.REACH + 3)[0]
        dear = h3.grid_ring(middle, 2)[0]
        cells = [middle, beside, dear, far]
        found = rents.local_rents(
            {"B1": 2000.0},
            sample([("B1", ONE, 100, 1500)]),
            sample([]),
            homes([(beside, "D1", 10, 0), (dear, "D1", 10, 0)]),
            pd.Series({beside: 5000.0, dear: 10000.0}),
            dict.fromkeys(cells, "B1"),
            cells,
        )
        assert found[middle] == pytest.approx(found[beside]) and found[beside] < 1900
        assert found[far] == pytest.approx(2000)

    def test_a_borough_without_private_homes_is_averaged_over_all_its_homes(self):
        found = rents.local_rents(
            {"B1": 2000.0},
            sample([("B1", ONE, 100, 1500)]),
            sample([]),
            homes([("a", "D1", 0, 10), ("b", "D1", 0, 10)]),
            pd.Series({"a": 5000.0, "b": 10000.0}),
            {"a": "B1", "b": "B1"},
            ["a", "b"],
        )
        assert found.mean() == pytest.approx(2000) and found["b"] > found["a"]


class TestBySize:
    def test_a_size_starts_from_its_own_average_and_moves_as_the_rent_of_all_homes(self):
        estimate = pd.Series({"a": 2200.0, "b": 1800.0, "c": 3000.0})
        owner = {"a": "B1", "b": "B1", "c": "B2"}
        found = rents.by_size(estimate, {"B1": 2000.0, "B2": 3000.0}, {"B1": 1500.0}, owner)
        assert found[["a", "b"]].to_list() == pytest.approx([1650, 1350])
        assert found["c"] == pytest.approx(2250)  # no average for the size: the middle step, 0.75


class TestNearest:
    middle = h3.latlng_to_cell(51.5, -0.1, 9)

    def test_a_cell_with_a_value_keeps_it_and_a_gap_takes_the_mean_of_the_nearest_ring(self):
        ring, further = h3.grid_ring(self.middle, 2), h3.grid_ring(self.middle, 3)
        values = pd.Series({ring[0]: 10.0, ring[1]: 20.0, further[0]: 90.0})
        found = pooling.nearest(values, [self.middle, ring[0]], 10)
        assert found.to_dict() == {self.middle: 15.0, ring[0]: 10.0}

    def test_a_gap_beyond_the_reach_stays_a_gap(self):
        values = pd.Series({h3.grid_ring(self.middle, 4)[0]: 10.0})
        assert pooling.nearest(values, [self.middle], 3).isna().all()


class TestAverages:
    release = sample(
        [
            ("B1", ONE, 100, 1000),
            ("B1", TWO, 100, 1300),
            ("B2", ONE, 100, 1000),
            ("B2", TWO, 100, 1300),
            ("B3", ONE, 100, 1500),
            ("B3", TWO, 50, 1950),
        ]
    )

    def test_a_borough_with_no_average_is_placed_by_its_rents_against_the_others(self):
        found = rents.complete_averages({"B1": 2000.0, "B2": 2000.0}, self.release)
        assert found["B3"] == pytest.approx(3000)
        assert found["B1"] == 2000 and found["B2"] == 2000

    def test_a_borough_with_an_average_keeps_it_and_one_with_no_rents_gets_none(self):
        found = rents.complete_averages({"B1": 2000.0, "B2": 2000.0, "B3": 2500.0}, self.release)
        assert found["B3"] == 2500
        assert "B4" not in rents.complete_averages({"B1": 2000.0}, self.release)
        assert rents.complete_averages({}, self.release) == {}


class TestRelease:
    def workbook(self, tmp_path):
        book = Workbook()
        for title, head, rows in (
            ("2", "Borough", [("Camden", ONE, 520, 1996, 1647, 1925, 2253)]),
            (
                "3",
                "Postcode District",
                [
                    ("BR1", "Room", 20, 756, 703, 773, 848),
                    ("BR1", ONE, 170, 1369, 1300, 1400, 1450),
                    ("BR1", TWO, "..", "..", "..", "..", ".."),
                    ("EC2M", ONE, "-", "-", "-", "-", "-"),
                    ("BR2", "Four or More Bedrooms", 30, 3123, 2500, 2850, 3500),
                ],
            ),
        ):
            sheet = book.create_sheet(title)
            sheet.append(["Summary of monthly rents"])
            sheet.append(["This worksheet contains one table."])
            sheet.append([head, "Bedroom Category", "Count of rents", "Mean", "Lower", "Median"])
            for row in rows:
                sheet.append(list(row))
        path = tmp_path / "rents.xlsx"
        book.save(path)
        return path

    def test_reads_the_count_and_median_of_homes_of_one_to_three_bedrooms(self, tmp_path):
        boroughs, districts = ons_london_rents.read_rents(self.workbook(tmp_path))
        assert boroughs.to_dict("records") == [
            {"area": "Camden", "bedrooms": ONE, "count": 520, "median": 1925}
        ]
        assert districts.to_dict("records") == [
            {"area": "BR1", "bedrooms": ONE, "count": 170, "median": 1400}
        ]

    def test_the_file_is_fetched_once(self, tmp_path, monkeypatch):
        asked = []
        monkeypatch.setattr(
            ons_london_rents, "download", lambda url, target: asked.append((url, target.name))
        )
        ons_london_rents.fetch(tmp_path)
        assert "privaterentalmarketinlondon" in asked[0][0]
        assert asked[0][1].endswith(".xlsx")
