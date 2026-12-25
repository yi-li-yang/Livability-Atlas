"""Spike S3, reopened: can a hex cell have a better rent than its borough's average?

Throwaway code, never imported by `atlas`. It predicts the ONS's median rent of each postcode
district with 30 or more rents (April 2025 to March 2026), size of home by size of home, always
against the medians of its boroughs, in the ways that docs/spikes/S3-sales-and-rents.md compares:
- methods that do not see the district (it, or its whole borough, is held out);
- the build's own formula (`atlas.indicators.rents`), with last year's district rents;
- the choice of its two constants, each borough predicted with the constants the others choose;
- pairs of neighbouring districts, to see if the slope on prices holds at short distances.
Needs the downloads of a London build, and a built bundle for each cell's price per square metre.
Run from `pipeline/` with `uv run python notebooks/s3_local_rents.py <bundle folder>`.
"""

import datetime
import sys
from pathlib import Path

import h3
import numpy as np
import pandas as pd
from openpyxl import load_workbook

from atlas.catalogue.load import load_catalogue
from atlas.datasets.cities.london import ons_london_rents
from atlas.datasets.countries.gb import code_point, epc, ons_local_authorities, ons_rents
from atlas.fetch import download
from atlas.indicators import rents
from atlas.paths import CATALOGUE_DIR, data_dir
from atlas.spatial.grid import cells_at_bng

ADHOCS = "https://www.ons.gov.uk/file?uri=/economy/inflationandpriceindices/adhocs/"
YEARS = {
    2024: "2052privaterentalmarketinlondonapril2023tomarch2024/londonrentalstatsaccessibleq12024",
    2025: "2759privaterentalmarketinlondonapril2024tomarch2025/londonrentalstatsaccessibleq12025",
    2026: ons_london_rents.RELEASE,
}
FEWEST = 30
RAW = data_dir() / "raw"


def releases(codes: dict[str, str]) -> dict[int, tuple[pd.DataFrame, pd.DataFrame]]:
    out = {}
    for year, name in YEARS.items():
        path = RAW / "ons-rents" / f"london-{year}-03.xlsx"
        download(f"{ADHOCS}{name}.xlsx", path)
        boroughs, districts = ons_london_rents.read_rents(path)
        out[year] = (boroughs.assign(area=boroughs["area"].map(codes)), districts)
    return out


def homes_of(cells: list[str]) -> pd.DataFrame:
    places = code_point.read_postcodes(code_point.fetch(data_dir()))
    stock = epc.stock(data_dir(), "london", set())
    at = places.reindex(pd.Index(stock["postcode"]))
    stock["cell"] = cells_at_bng(at["Easting"].to_numpy(float), at["Northing"].to_numpy(float), 9)
    stock["district"] = stock["postcode"].str[:-3]
    stock["private"] = stock["tenure"] == "private"
    stock["flat"] = stock["property_type"].isin(["Flat", "Maisonette"])
    return stock[stock["cell"].isin(cells)]


def index_by_size() -> pd.DataFrame:
    """The index's mean price from April 2025 to March 2026, by borough and size of home."""
    book = load_workbook(ons_rents.fetch(data_dir()), read_only=True, data_only=True)
    rows = [
        (row[1], *(row[column] for column in (11, 15, 19)))  # the prices for 1, 2 and 3 bedrooms
        for row in book[ons_rents.SHEET].iter_rows(min_row=4, values_only=True)
        if isinstance(row[0], datetime.datetime)
        and datetime.datetime(2025, 4, 1) <= row[0] < datetime.datetime(2026, 4, 1)
        and str(row[1]).startswith("E09")
    ]
    book.close()
    table = pd.DataFrame(rows, columns=["area", *ons_london_rents.SIZES]).set_index("area")
    return table.apply(pd.to_numeric, errors="coerce").groupby(level=0).mean()


def errors(name: str, off: pd.Series, apart: pd.Series, borough: pd.Series) -> None:
    """`off` is the log error by district, and `apart` how far each is from its boroughs."""
    size = np.expm1(off).abs()
    low, high = apart <= apart.quantile(0.1), apart >= apart.quantile(0.9)
    ranks, counts = [], []
    for _, group in pd.DataFrame({"p": off + apart, "a": apart}).groupby(borough):
        if len(group) >= 5 and group["p"].std() > 1e-9:
            ranks.append(group["p"].corr(group["a"], method="spearman"))
            counts.append(len(group))
    rank = f"{np.average(ranks, weights=counts):.2f}" if ranks else "-"
    print(
        f"  {name:34s} error {size.mean():.3f}, within 10% {(size < 0.1).mean():.2f}, cheapest "
        f"tenth {off[low].mean():+.3f}, dearest {off[high].mean():+.3f}, rank {rank}"
    )


def main(bundle: Path) -> None:
    table = pd.read_parquet(bundle / "cells.parquet").set_index("cell")
    cells = list(table.index)
    boundaries = ons_local_authorities.fetch(data_dir(), "london")
    codes = ons_local_authorities.codes(boundaries)
    owner = ons_local_authorities.borough_of(boundaries, cells)
    assert load_catalogue(CATALOGUE_DIR).regions["london"].grid.resolution == 9
    release = releases(codes)
    homes = homes_of(cells)
    price = table["buying_cost"].astype(float)

    print("The boroughs' medians against the ONS's price index for the same size of home")
    index = index_by_size()
    for size, rows in release[2026][0].groupby("bedrooms"):
        both = rows.set_index("area")["median"].astype(float).to_frame("sample")
        both["index"] = index[str(size)]
        logs = np.log(both.dropna())
        print(
            f"  {size}: {len(logs)} boroughs, r {logs['sample'].corr(logs['index']):.3f}, spread "
            f"of the ratio {(logs['sample'] - logs['index']).std():.3f}"
        )

    parts = homes[homes["private"]].groupby(["district", "cell"]).size().rename("n").reset_index()
    parts["borough"] = parts["cell"].map(owner)
    main_borough = (
        parts.groupby(["district", "borough"])["n"].sum().reset_index().sort_values("n")
    ).drop_duplicates("district", keep="last")
    borough_of = main_borough.set_index("district")["borough"]

    traits = homes.groupby("cell").agg(flat=("flat", "mean"), private=("private", "mean"))
    traits = traits.reindex(cells)
    traits["price"] = np.log(price)
    centre = np.array([h3.cell_to_latlng(c) for c in cells])
    km = np.hypot((centre[:, 1] + 0.1276) * 69.2, (centre[:, 0] - 51.5074) * 111.2)
    traits["centre"] = np.log1p(km)
    parts = parts.join(traits, on="cell")
    for trait in traits.columns:
        there = parts[trait].notna()
        mass = parts["n"].where(there, 0)
        sums = (parts[trait].fillna(0) * mass).groupby(parts["borough"]).sum()
        middle = sums / mass.groupby(parts["borough"]).sum()
        parts[trait + "_apart"] = (parts[trait] - parts["borough"].map(middle)).fillna(0)

    def by_district(values: pd.Series) -> pd.Series:
        return (values * parts["n"]).groupby(parts["district"]).sum() / parts.groupby("district")[
            "n"
        ].sum()

    seen = pd.DataFrame({t: by_district(parts[t + "_apart"]) for t in traits.columns})
    level = {b: 1.0 for b in set(owner.values()) if b}

    def formula(year: int, with_districts: bool, with_prices: bool = True) -> pd.Series:
        boroughs, districts = release[year]
        found = rents.local_rents(
            level,
            boroughs,
            districts if with_districts else districts[:0],
            homes[["cell", "district", "private"]],
            price if with_prices else pd.Series(dtype=float),
            owner,
            cells,
        )
        return by_district(np.log(parts["cell"].map(found)))

    ways = {
        "the build's, no district rents": formula(2025, with_districts=False),
        "the build's, no prices": formula(2025, with_districts=True, with_prices=False),
        "the build's, last year's districts": formula(2025, with_districts=True),
    }
    aparts: dict[tuple[int, str], pd.Series] = {}
    for year, (boroughs, districts) in release.items():
        for size, rows in districts[districts["count"] >= FEWEST].groupby("bedrooms"):
            median = boroughs[boroughs["bedrooms"] == size].set_index("area")["median"]
            known = parts["borough"].map(np.log(median))
            found = np.log(rows.set_index("area")["median"].astype(float))
            aparts[year, str(size)] = (found - by_district(known)).dropna()

    for size in ons_london_rents.SIZES:
        apart = aparts[2026, size]
        borough = borough_of.reindex(apart.index)
        print(f"\n{size}: {len(apart)} districts")
        errors("the borough's median", -apart, apart, borough)
        x = seen.loc[apart.index]
        for name, traits_used in (
            ("price", ["price"]),
            ("centre", ["centre"]),
            ("price, flats, renting, centre", ["price", "flat", "private", "centre"]),
        ):
            for held, group in (("district", pd.Series(apart.index, apart.index)), ("b.", borough)):
                guess = pd.Series(0.0, index=apart.index)
                for one in group.unique():
                    out = group == one
                    fit = np.linalg.lstsq(
                        np.column_stack([np.ones((~out).sum()), x.loc[~out, traits_used]]),
                        apart[~out],
                        rcond=None,
                    )[0]
                    guess[out] = fit[0] + x.loc[out, traits_used].to_numpy() @ fit[1:]
                errors(f"{name} (held out: {held})", guess - apart, apart, borough)
        for name, way in ways.items():
            errors(name, way.reindex(apart.index) - apart, apart, borough)
        again = pd.concat([aparts[y, size] for y in YEARS], axis=1).corr().to_numpy()
        print(f"  the difference from the borough, year to year: r {again[0, 1]:.2f}, ", end="")
        print(f"{again[1, 2]:.2f}; two years apart {again[0, 2]:.2f}")

    def misses(way: pd.Series) -> pd.DataFrame:
        """How far `way` is off each district's rents, for every size of home, with its borough."""
        off = [
            np.expm1(way.reindex(apart.index) - apart).abs().rename("miss").to_frame()
            for apart in (aparts[2026, size] for size in ons_london_rents.SIZES)
        ]
        table = pd.concat(off, keys=ons_london_rents.SIZES, names=["size"]).dropna()
        return table.assign(borough=borough_of.reindex(table.index.get_level_values(1)).to_numpy())

    def choose(name: str, tried: dict[str, dict[float, pd.DataFrame]]) -> dict[str, float]:
        """For each borough, the value with the least error over the others. `tried` holds, for
        each borough, the misses of every value; the error printed is of the boroughs left out."""
        picks, kept = {}, []
        for one, values in tried.items():
            others = {v: t.loc[t["borough"] != one, "miss"].mean() for v, t in values.items()}
            picks[one] = min(others, key=others.__getitem__)
            best = values[picks[one]]
            kept.append(best.loc[best["borough"] == one])
        held_out = pd.concat(kept)["miss"].groupby(level="size").mean()
        counts = pd.Series(picks).value_counts().to_dict()
        print(f"  {name}: {counts}; {held_out.round(3).to_dict()}")
        return picks

    print("\nThe constants that the other boroughs choose, with how often, and the error held out")
    built = rents.PRICE_SLOPE, rents.PRIOR_RENTS
    slopes = {}
    for rents.PRICE_SLOPE in (0.3, 0.4, 0.45, 0.5, 0.55, 0.6, 0.65, 0.7, 0.8):
        slopes[rents.PRICE_SLOPE] = misses(formula(2025, with_districts=False))
    names = sorted(set(borough_of))
    chosen = choose("the slope, no district rents", dict.fromkeys(names, slopes))
    # A borough's weight for few rents is chosen at the slope that the others chose for it.
    priors: dict[float, dict[float, pd.DataFrame]] = {}
    for rents.PRICE_SLOPE in sorted(set(chosen.values())):
        priors[rents.PRICE_SLOPE] = {}
        for rents.PRIOR_RENTS in (0, 10, 25, 50, 100, 200):
            priors[rents.PRICE_SLOPE][rents.PRIOR_RENTS] = misses(formula(2025, True))
    rents.PRICE_SLOPE, rents.PRIOR_RENTS = built
    choose("the rents that count for half", {one: priors[chosen[one]] for one in names})

    print("\nWhat prices leave unexplained, from one size of home to another")
    without = formula(2026, with_districts=False)
    left = pd.DataFrame({size: aparts[2026, size] for size in ons_london_rents.SIZES})
    print(left.sub(without.reindex(left.index), axis=0).corr().round(2).to_string())

    print("\nPairs of districts under 2 km apart: the slope of rent on price")
    east, north = (
        parts["cell"].map(dict(zip(cells, (centre[:, 1]) * 69.2, strict=True))),
        parts["cell"].map(dict(zip(cells, centre[:, 0] * 111.2, strict=True))),
    )
    where = pd.DataFrame({"e": by_district(east), "n": by_district(north)})
    dear = by_district(parts["price"].fillna(parts["price"].mean()))
    for size, rows in release[2026][1][lambda d: d["count"] >= FEWEST].groupby("bedrooms"):
        rent = np.log(rows.set_index("area")["median"].astype(float))
        rent = rent[rent.index.isin(where.index)]
        spot = where.loc[rent.index].to_numpy()
        far = np.hypot(*(spot[:, None, :] - spot[None, :, :]).transpose(2, 0, 1))
        i, j = np.where(np.triu(far < 2, 1))
        dy = rent.to_numpy()[i] - rent.to_numpy()[j]
        dx = dear.loc[rent.index].to_numpy()[i] - dear.loc[rent.index].to_numpy()[j]
        kept = np.abs(dy - rents.PRICE_SLOPE * dx).mean() / np.abs(dy).mean()
        print(
            f"  {size}: {len(i)} pairs, slope {(dx * dy).sum() / (dx**2).sum():.2f}; prices leave "
            f"{kept:.0%} of the difference"
        )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
