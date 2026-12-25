"""Facts about London that the built data must agree with: the QA report's known-fact assertions
and relations (docs/methodology/validation.md).

A fact is a statement that anyone can check against a map or a news story, and it fails the build
when the data contradict it. A relation names two columns from independent datasets that should
rise and fall together. Thresholds come from the sources in the comments, or are set well short of
what the data show, so that only a broken input trips them.
"""

import h3
import numpy as np
import pyarrow.parquet as pq
from numpy.typing import NDArray
from scipy.stats import rankdata

from atlas.catalogue.load import load_catalogue
from atlas.qa.cells import Cells, OutsideBundle
from atlas.qa.facts import Facts, expect
from atlas.qa.format import number, share
from atlas.qa.relations import Relation
from atlas.scoring.travel import region_minutes

# Named places, as latitude and longitude. Each is the cell that contains the point.
PLACES = {
    "Soho": (51.5136, -0.1337),
    "Wimbledon village": (51.4214, -0.2056),
    "Bank": (51.5133, -0.0890),
    "City Road": (51.5290, -0.0930),
    "Monken Hadley Common": (51.6615, -0.1790),  # a wood open to all
    "Ruxley Gravel Pits": (51.4115, 0.1165),  # a reserve that is not open to the public
    "Hackney Marshes": (51.5530, -0.0290),  # the Lea valley floodplain
    "Crystal Palace hill": (51.4190, -0.0750),
    "Chingford": (51.6330, -0.0100),
    "Hyde Park": (51.5073, -0.1657),
    "Richmond Park": (51.4440, -0.2740),
    "Richmond Park (west)": (51.4440, -0.2750),
    "Marylebone Road": (51.5232, -0.1560),
    "Waterloo": (51.5033, -0.1145),
    "Heathrow approach": (51.4850, -0.4150),
    "East Ham": (51.5390, 0.0550),
    "Biggin Hill": (51.3080, 0.0330),
    "Southall": (51.5113, -0.3784),
    "Knightsbridge": (51.5010, -0.1600),
    "Barking": (51.5397, 0.0810),
    "Croydon": (51.3762, -0.0982),
    "Canary Wharf": (51.5054, -0.0235),
    "Hampstead": (51.5560, -0.1780),
    "Brixton": (51.4613, -0.1156),
    "Hampstead Heath": (51.5608, -0.1650),
    "Walthamstow reservoirs": (51.5870, -0.0400),
    "Heathrow": (51.4700, -0.4543),
    "Richmond": (51.4613, -0.3037),
    "Stratford": (51.5416, -0.0034),
    "Barking Riverside": (51.5192, 0.1163),
    "Chiswick": (51.4930, -0.2600),
    "Hounslow West": (51.4730, -0.3860),
    "Nine Elms": (51.4820, -0.1330),
    "Tooting": (51.4300, -0.1670),
    "Mitcham": (51.4030, -0.1660),
    "Barbican": (51.5202, -0.0950),
    "Upminster": (51.5590, 0.2560),
    "Becontree": (51.5480, 0.1290),  # the council's estate of cottages from the 1920s
    "Greenwich Peninsula": (51.4995, 0.0049),
    "Convoys Wharf": (51.4868, -0.0283),
    "Northwood": (51.6110, -0.4240),
}

FACTS = Facts()

# The estimate for a user's places against the Journey Planner. The London build of 2026-11-22
# showed 92% of cells with both, a rank correlation of +0.95 and a median ratio of 0.99; these
# are well short of that, so that only a broken matrix or a broken fetch trips them.
MATRIX_COVERAGE = 0.85
MATRIX_RHO = 0.85
MATRIX_RATIO = (0.85, 1.15)

CRIMES = (
    "burglary",
    "violence_and_sexual_offences",
    "robbery_and_theft_from_the_person",
    "anti_social_behaviour",
)
ALL_CRIMES = (*CRIMES, "vehicle_crime")
FLOODS = ("river_and_sea_flooding", "surface_water_flooding")
RENTS_BY_SIZE = ("rent_one_bedroom", "rent_two_bedroom", "rent_three_bedroom")
NOISES = ("road_noise", "rail_noise", "aircraft_noise")
AMENITIES = ("supermarket_walk", "pharmacies", "gyms", "libraries")
FOOD = ("cafes", "restaurant_choice", "cuisine_variety")


def present(cells: Cells, column: str) -> NDArray[np.float64]:
    """The values of a column, without the cells that have none."""
    values = cells.numbers(column)
    return values[~np.isnan(values)]


def median(cells: Cells, column: str) -> float:
    return float(np.median(present(cells, column)))


def covered(cells: Cells, column: str) -> float:
    """The share of cells that have a value in a column."""
    return float(cells.valued(column).mean())


def distinct(cells: Cells, column: str) -> int:
    return len(np.unique(present(cells, column)))


def everywhere(cells: Cells, *columns: str) -> None:
    """Every cell has a value in each of these columns."""
    lacking = [c for c in columns if not cells.valued(c).all()]
    expect(not lacking, f"some cells have no value in {', '.join(lacking)}")


# --- Safety ---


@FACTS.add(
    "Soho has more than three times Wimbledon village's rate of burglary and of robbery and "
    "theft, and a higher rate of violence and of anti-social behaviour",
    needs=ALL_CRIMES,
)
def soho_crime(cells: Cells) -> str:
    # Violence and anti-social behaviour are per resident and worker, and Soho has many workers,
    # so its lead there is small: 1.9 times with the 2011 LSOAs, about 1.5 since the jobs of the
    # 2021-only LSOAs are counted (2026-12-11). The fact asks only that the lead is there.
    ratios = {c: cells.at("Soho", c) / cells.at("Wimbledon village", c) for c in ALL_CRIMES}
    for column in ("burglary", "robbery_and_theft_from_the_person"):
        expect(ratios[column] > 3, f"{column}: Soho's rate is only {ratios[column]:.1f} times")
    for column in ("violence_and_sexual_offences", "anti_social_behaviour"):
        expect(ratios[column] > 1.2, f"{column}: Soho's rate is only {ratios[column]:.2f} times")
    return ", ".join(f"{c.split('_')[0]} {r:.1f}" for c, r in ratios.items()) + " times"


@FACTS.add("Every cell has a rate for each of the five crimes", needs=ALL_CRIMES)
def crime_everywhere(cells: Cells) -> str:
    everywhere(cells, *ALL_CRIMES)
    return f"{cells.count:,} cells"


@FACTS.add(
    "A year's burglaries are a few for every 1,000 residents, and violence a few tens",
    needs=("burglary", "violence_and_sexual_offences"),
)
def crime_scale(cells: Cells) -> str:
    # London records about 1 burglary for every 200 residents a year: a median near 5 per 1,000.
    burglary, violence = median(cells, "burglary"), median(cells, "violence_and_sexual_offences")
    expect(2 < burglary < 12, f"median burglary rate {burglary:.1f} per 1,000")
    expect(10 < violence < 60, f"median violence rate {violence:.1f} per 1,000")
    return f"medians {burglary:.1f} and {violence:.1f} per 1,000 residents"


@FACTS.add(
    "The City of London is among the highest for burglary, because its workers and visitors are "
    "counted and its few residents are not",
    needs=("burglary",),
)
def city_of_london_crime(cells: Cells) -> str:
    """Spike S2's known limit."""
    bank = cells.at("Bank", "burglary")
    top = float(np.quantile(present(cells, "burglary"), 0.99))
    expect(bank > top, f"Bank {bank:.1f} against {top:.1f} at the 99th percentile")
    return f"Bank {bank:.1f}, above the 99th percentile {top:.1f}"


@FACTS.add(
    "Counted per resident and worker, the City of London is below the median for violence, theft "
    "and anti-social behaviour, which a count per resident put at the top",
    needs=(
        "violence_and_sexual_offences",
        "robbery_and_theft_from_the_person",
        "anti_social_behaviour",
    ),
)
def city_of_london_people(cells: Cells) -> str:
    """Spike S2's known limit, lifted for the three crimes that follow people."""
    out = []
    for column in (
        "violence_and_sexual_offences",
        "robbery_and_theft_from_the_person",
        "anti_social_behaviour",
    ):
        bank, middle = cells.at("Bank", column), median(cells, column)
        expect(bank < middle, f"Bank {bank:.1f} against a median of {middle:.1f} for {column}")
        out.append(f"{bank:.1f} against {middle:.1f}")
    return "Bank " + ", ".join(out)


@FACTS.add(
    "Every cell has a road collision rate, and Canary Wharf's traffic-free estate is below the "
    "median",
    needs=("road_collisions",),
)
def road_collisions(cells: Cells) -> str:
    # The rate is per resident and worker. Croydon's centre was twice the median only while the
    # jobs of its 2021-only LSOAs were missing (0.63 against 0.25); with them it is near the median
    # (0.26 against 0.24, 2026-12-12), so a busy centre is no test of this rate.
    everywhere(cells, "road_collisions")
    middle = median(cells, "road_collisions")
    expect(0.1 < middle < 0.6, f"the median is {middle:.2f} a year per 1,000 people")
    wharf = cells.at("Canary Wharf", "road_collisions")
    expect(wharf < middle, f"Canary Wharf {wharf:.2f} against a median of {middle:.2f}")
    return f"median {middle:.2f}, Canary Wharf {wharf:.2f}"


# --- Natural hazards ---


@FACTS.add("Flood risk is a share of the area, and small for most of London", needs=FLOODS)
def flood_shares(cells: Cells) -> str:
    everywhere(cells, *FLOODS)
    for column in FLOODS:
        values = present(cells, column)
        expect(bool(((values >= 0) & (values <= 100)).all()), f"{column} is outside 0 to 100")
    rivers, surface = (median(cells, column) for column in FLOODS)
    expect(rivers == 0, f"rivers and the sea have a median of {rivers:.1f}%")
    # Rain ponds in roads and gardens a few metres wide, so most areas hold a little. A median of 0
    # was the fault of a map drawn at 10 m a pixel, which leaves such pools out (2026-12-25).
    expect(0 < surface < 10, f"surface water has a median of {surface:.1f}%")
    return f"every cell has both, median {rivers:.0f}% from rivers and {surface:.1f}% from rain"


@FACTS.add(
    "The Lea valley floodplain is at more risk from rivers than a hilltop",
    needs=("river_and_sea_flooding",),
)
def lea_valley(cells: Cells) -> str:
    marshes = cells.at("Hackney Marshes", "river_and_sea_flooding")
    hill = cells.at("Crystal Palace hill", "river_and_sea_flooding")
    expect(marshes > 20, f"Hackney Marshes {marshes:.0f}% of the area")
    expect(hill == 0, f"Crystal Palace hill {hill:.0f}% of the area")
    return f"Hackney Marshes {marshes:.0f}% of the area, Crystal Palace hill {hill:.0f}%"


# --- Transport ---


@FACTS.add(
    "Every cell has a walk to a station, and the centre is better served than the edge",
    needs=("station_proximity",),
)
def station_walk(cells: Cells) -> str:
    everywhere(cells, "station_proximity")
    walk = {p: cells.at(p, "station_proximity") for p in ("Bank", "Soho", "Chingford")}
    expect(float(present(cells, "station_proximity").min()) >= 0, "a walk is below zero")
    expect(walk["Bank"] < 6 < walk["Chingford"], f"walks {walk}")
    expect(walk["Soho"] < 8, f"Soho is {walk['Soho']:.1f} minutes from a station")
    return ", ".join(f"{p} {number(m)} minutes" for p, m in walk.items())


@FACTS.add(
    "Barking Riverside, while its line runs, is a short walk from its own station",
    needs=("station_proximity", "rail_lines_nearby"),
)
def barking_riverside(cells: Cells) -> str:
    # NaPTAN has no longitude or latitude for the station, so the bundles before its
    # easting and northing were read gave its cell a walk of 39 minutes to another one.
    walk = cells.at("Barking Riverside", "station_proximity")
    lines = cells.at("Barking Riverside", "rail_lines_nearby")
    if lines == 0 and walk > 12:  # a long closure is no fault of the data
        return f"closed: no line is near, and the walk is {number(walk)} minutes"
    expect(walk < 8, f"its cell is {walk:.1f} minutes from a station")
    expect(lines >= 1, "no line is near its cell")
    return f"{number(walk)} minutes, {lines:.0f} line"


@FACTS.add("Most of London is within a 30-minute walk of a station", needs=("station_proximity",))
def station_walk_scale(cells: Cells) -> str:
    walks = present(cells, "station_proximity")
    middle, near = float(np.median(walks)), float((walks <= 30).mean())
    expect(8 < middle < 25, f"the median walk is {middle:.1f} minutes")
    expect(near > 0.75, f"{share(near)} of cells are within 30 minutes")
    return f"median {middle:.1f} minutes, {share(near)} within 30"


@FACTS.add(
    "Primary schools are nearer than secondary schools, and every cell has both",
    needs=("primary_schools", "secondary_schools"),
)
def school_walks(cells: Cells) -> str:
    everywhere(cells, "primary_schools", "secondary_schools")
    primary, secondary = median(cells, "primary_schools"), median(cells, "secondary_schools")
    expect(primary < secondary, "there are far more primary schools")
    expect(4 < primary < 20, f"median primary walk {primary:.1f} minutes")
    expect(8 < secondary < 30, f"median secondary walk {secondary:.1f} minutes")
    return f"median walks {primary:.1f} and {secondary:.1f} minutes"


@FACTS.add(
    "The nearest state secondary school is Charles Darwin School in Biggin Hill and Christ's "
    "School in Richmond",
    needs=("secondary_schools",),
)
def nearest_schools(cells: Cells) -> str:
    listed = cells.manifest.schools
    if listed is None:
        raise OutsideBundle("the bundle names no schools")
    schools = pq.read_table(cells.folder / listed.file).to_pylist()
    links = pq.read_table(cells.folder / listed.nearest).to_pydict()
    ids = cells.table["cell"].to_pylist()
    nearest: dict[str, str] = {}
    for place in ("Biggin Hill", "Richmond"):
        cell = ids.index(cells.cell_of(place))
        near = [
            schools[s] for c, s in zip(links["cell"], links["school"], strict=True) if c == cell
        ]
        nearest[place] = next(s["name"] for s in near if s["phase"] == "secondary")
    expect("Charles Darwin" in nearest["Biggin Hill"], f"Biggin Hill has {nearest['Biggin Hill']}")
    expect("Christ's" in nearest["Richmond"], f"Richmond has {nearest['Richmond']}")
    return "; ".join(f"{place}: {name}" for place, name in nearest.items())


@FACTS.add(
    "Every cell has a walk to a GP practice, and most are within 15 minutes",
    needs=("gp_walk",),
)
def gp_walk(cells: Cells) -> str:
    everywhere(cells, "gp_walk")
    walks = present(cells, "gp_walk")
    middle, near = float(np.median(walks)), float((walks <= 15).mean())
    expect(5 < middle < 20, f"the median walk is {middle:.1f} minutes")
    expect(near > 0.5, f"{share(near)} of cells are within 15 minutes")
    expect(cells.at("Soho", "gp_walk") < 5, "Soho is not within 5 minutes of a practice")
    return f"median {middle:.1f} minutes, {share(near)} within 15"


@FACTS.add(
    "Rail and bus services are many in the centre and none in the park",
    needs=("rail_lines_nearby", "bus_routes_nearby"),
)
def lines_and_routes(cells: Cells) -> str:
    everywhere(cells, "rail_lines_nearby", "bus_routes_nearby")
    rail, bus = "rail_lines_nearby", "bus_routes_nearby"
    expect(cells.at("Bank", rail) >= 10, f"Bank has {cells.at('Bank', rail):.0f} rail lines")
    # The day's routes only: with the night's routes counted in, Soho had 47 (2026-12-25).
    expect(15 <= cells.at("Soho", bus) <= 30, f"Soho has {cells.at('Soho', bus):.0f} bus routes")
    expect(cells.at("Soho", rail) >= 4, f"Soho has {cells.at('Soho', rail):.0f} rail lines")
    park = (cells.at("Richmond Park (west)", rail), cells.at("Richmond Park (west)", bus))
    expect(park == (0, 0), f"Richmond Park has {park[0]:.0f} rail lines and {park[1]:.0f} routes")
    expect(median(cells, rail) < 2, f"median rail lines {median(cells, rail):.0f}")
    expect(2 <= median(cells, bus) <= 5, f"median bus routes {median(cells, bus):.0f}")
    return (
        f"Bank {cells.at('Bank', rail):.0f} rail lines, Soho {cells.at('Soho', bus):.0f} routes, "
        "none in Richmond Park"
    )


@FACTS.add("The fare zone follows the distance from the centre", needs=("travel_cost",))
def fare_zones(cells: Cells) -> str:
    zones = cells.text("travel_cost")
    expect(all(z is not None for z in zones), "some cells have no fare zone")
    expect(set(zones) <= {str(n) for n in range(1, 10)}, f"zones {sorted(set(zones), key=str)}")
    expected = {
        "Soho": "1",
        "Bank": "1",
        "Wimbledon village": "3",  # Wimbledon station
        "Chingford": "5",
        "Croydon": "5",  # East Croydon
    }
    found = {place: cells.text_at(place, "travel_cost") for place in expected}
    expect(found == expected, f"zones {found}")
    return ", ".join(f"{p} {z}" for p, z in found.items())


@FACTS.add(
    "A step-free station is a longer walk than any station, and short in the new centres",
    needs=("step_free_access", "station_proximity"),
)
def step_free_access(cells: Cells) -> str:
    column = "step_free_access"
    everywhere(cells, column)
    middle = median(cells, column)
    # The build of 2026-11-25 gave a median of 20.7 minutes, against 14.6 to any station.
    expect(middle > median(cells, "station_proximity"), f"the median is {middle:.1f} minutes")
    expect(12 < middle < 30, f"the median is {middle:.1f} minutes")
    stratford, croydon = cells.at("Stratford", column), cells.at("Croydon", column)
    expect(stratford < 10 and croydon < 10, f"Stratford {stratford:.1f}, Croydon {croydon:.1f}")
    return f"median {middle:.1f} minutes; Stratford {stratford:.1f}, Croydon {croydon:.1f}"


@FACTS.add(
    "Cycle hire is an inner London scheme, and cycle tracks reach most of London",
    needs=("cycle_hire", "cycle_tracks"),
)
def cycling(cells: Cells) -> str:
    hire, tracks = cells.numbers("cycle_hire"), cells.numbers("cycle_tracks")
    everywhere(cells, "cycle_hire", "cycle_tracks")
    some = float(np.mean(hire > 0))
    # The build of 2026-11-25 gave docks within a walk of 7.8% of cells.
    expect(0.04 < some < 0.2, f"{share(some)} of cells have a dock within a walk")
    soho, croydon = cells.at("Soho", "cycle_hire"), cells.at("Croydon", "cycle_hire")
    expect(soho >= 5 and croydon == 0, f"Soho {soho:.0f} docks, Croydon {croydon:.0f}")
    with_track = float(np.mean(tracks > 0))
    expect(with_track > 0.7, f"{share(with_track)} of cells have a track within 1 km")
    stratford = cells.at("Stratford", "cycle_tracks")
    expect(stratford > 5, f"Stratford has {stratford:.1f} km of track within 1 km")
    return f"docks near {share(some)} of cells (Soho {soho:.0f}); track near {share(with_track)}"


@FACTS.add(
    "New homes cluster in the regeneration areas, and few are built in the parks",
    needs=("regeneration",),
)
def regeneration(cells: Cells) -> str:
    column = "regeneration"
    everywhere(cells, column)
    middle = median(cells, column)
    stratford, hampstead = cells.at("Stratford", column), cells.at("Hampstead", column)
    park = cells.at("Richmond Park", column)
    # The build of 2026-11-25 gave Stratford 7,570, Hampstead 200 and a median of 102.
    expect(stratford > 10 * hampstead, f"Stratford {stratford:,.0f}, Hampstead {hampstead:,.0f}")
    expect(park < 50, f"Richmond Park {park:,.0f}")
    expect(30 < middle < 500, f"the median is {middle:,.0f} homes")
    return f"median {middle:,.0f}; Stratford {stratford:,.0f}, Hampstead {hampstead:,.0f}"


@FACTS.add(
    "Travel to the four job centres is short in the centre and long at the edge",
    needs=("travel_time_to_places",),
)
def travel_time(cells: Cells) -> str:
    column = "travel_time_to_places"
    minutes = present(cells, column)
    reach = covered(cells, column)
    expect(0.85 < reach < 0.97, f"{share(reach)} of cells are within a 40-minute walk of a station")
    expect(55 < float(np.median(minutes)) < 72, f"the median is {np.median(minutes):.0f} minutes")
    expect(float(minutes.min()) > 15, f"the shortest is {minutes.min():.0f} minutes")
    at = {p: cells.at(p, column) for p in ("Bank", "Soho", "Canary Wharf", "East Ham", "Chingford")}
    expect(at["Bank"] < 30 and at["Soho"] < 35 and at["Canary Wharf"] < 35, f"centre {at}")
    expect(at["Chingford"] > 55, f"Chingford is {at['Chingford']:.0f} minutes")
    expect(at["East Ham"] < at["Chingford"], f"East Ham {at['East Ham']:.0f} minutes")
    return ", ".join(f"{p} {number(m)}" for p, m in at.items()) + " minutes"


def _travel_estimates(cells: Cells) -> NDArray[np.float64]:
    """The estimate that the web app makes for a user's places, cell by cell, made for the four
    default places from the bundle's travel files and averaged as the indicator is."""
    travel = cells.manifest.travel
    expect(travel is not None, "the bundle has no travel files")
    assert travel is not None
    stations = pq.read_table(cells.folder / travel.stations).to_pydict()
    links = pq.read_table(cells.folder / travel.cell_stations).to_pydict()
    flat = pq.read_table(cells.folder / travel.matrix).column("minutes").to_numpy()
    n = travel.station_count
    matrix = flat.reshape(n, n)
    ids = cells.table["cell"].to_pylist()
    centres = np.array([h3.cell_to_latlng(c) for c in ids])
    position = {cell: i for i, cell in enumerate(ids)}
    resolution = cells.manifest.grid.resolution
    constants = {
        "reach_minutes": travel.reach_minutes,
        "walk_metres_a_minute": travel.walk_metres_a_minute,
        "street_factor": travel.street_factor,
        "unreachable": travel.unreachable,
    }
    per_place = [
        region_minutes(
            np.column_stack([stations["lat"], stations["lng"]]),
            matrix,
            np.column_stack([links["cell"], links["station"], links["minutes"]]).astype(float),
            centres,
            (place.lat, place.lng),
            constants,
            place_cell=position.get(h3.latlng_to_cell(place.lat, place.lng, resolution)),
        )
        for place in load_catalogue().regions["london"].default_places
    ]
    return np.mean(per_place, axis=0)


@FACTS.add(
    "The estimate for a user's places agrees with the Journey Planner's times to the job centres",
    needs=("travel_time_to_places",),
)
def station_matrix(cells: Cells) -> str:
    journey = cells.numbers("travel_time_to_places")
    estimate = _travel_estimates(cells)
    both = np.isfinite(journey) & np.isfinite(estimate)
    expect(float(both.mean()) > MATRIX_COVERAGE, f"{share(both.mean())} of cells have both")
    rho = float(np.corrcoef(rankdata(journey[both]), rankdata(estimate[both]))[0, 1])
    ratio = float(np.median(estimate[both] / journey[both]))
    within = float(np.mean(np.abs(estimate[both] / journey[both] - 1) <= 0.2))
    expect(rho > MATRIX_RHO, f"rank correlation {rho:+.2f}")
    expect(MATRIX_RATIO[0] < ratio < MATRIX_RATIO[1], f"median ratio {ratio:.2f}")
    return (
        f"rank correlation {rho:+.2f} over {int(both.sum()):,} cells; the estimate is a median "
        f"{ratio:.2f} of the Journey Planner's time, and within 20% in {share(within)} of cells"
    )


# --- Environment ---


@FACTS.add(
    "Nobody lives in Richmond Park, on Hampstead Heath, on Hackney Marshes or at Heathrow, many "
    "live in Soho, Brixton, Croydon and Southall, and about a quarter of the cells have no homes",
    needs=("homes",),
)
def homes(cells: Cells) -> str:
    # The London build of 2026-11-23 counted 0 homes in each of the four places without, 248 to
    # 783 in the four with, and 26% of cells under the minimum of 10.
    minimum = cells.manifest.homes.minimum if cells.manifest.homes else 0
    empty = ("Richmond Park", "Hampstead Heath", "Hackney Marshes", "Heathrow")
    lived = ("Soho", "Brixton", "Croydon", "Southall")
    for place in empty:
        expect(cells.homes_at(place) < minimum, f"{place} has {cells.homes_at(place):.0f} homes")
    for place in lived:
        expect(cells.homes_at(place) >= 100, f"{place} has only {cells.homes_at(place):.0f} homes")
    without = float((cells.home_counts() < minimum).mean())
    expect(0.15 < without < 0.35, f"{share(without)} of cells have no homes")
    return f"{share(without)} of cells have no homes; Soho {cells.homes_at('Soho'):.0f} homes"


@FACTS.add(
    "Hyde Park, Epping Forest and Monken Hadley Common are large parks on the doorstep, the City "
    "has no park near, a closed reserve is no park, and a large park is never nearer than any "
    "green space",
    needs=("nearest_green_space", "large_park_walk"),
)
def parks(cells: Cells) -> str:
    # The first walks on five sources (2026-12-24): Bank 29 minutes from any green space of 2 ha,
    # City Road 11 and 39, Chingford 4 and 4, medians 6 and 12. OS Open Greenspace alone leaves
    # out Epping Forest, which put parts of Chingford 17 minutes from a green space.
    near, large = "nearest_green_space", "large_park_walk"
    everywhere(cells, near, large)
    parks = ("Hyde Park", "Chingford", "Hampstead Heath", "Richmond Park", "Monken Hadley Common")
    for place in parks:
        walk = cells.at(place, large)
        expect(walk < 8, f"{place} is {walk:.1f} minutes from a large park")
    closed = cells.at("Ruxley Gravel Pits", large)  # 14 minutes, and 3 if the reserve counted
    expect(closed > 8, f"Ruxley Gravel Pits is {closed:.1f} minutes from a large park")
    city = cells.at("Bank", near)
    expect(city > 12, f"the City is {city:.1f} minutes from a green space")  # only small gardens
    road = cells.at("City Road", near), cells.at("City Road", large)
    expect(road[0] < 15 and road[1] > 25, f"City Road: {road[0]:.1f} and {road[1]:.1f} minutes")
    walks = cells.numbers(near), cells.numbers(large)
    expect(bool(np.all(walks[0] <= walks[1] + 1e-6)), "a large park is nearer than any green space")
    middle = median(cells, near), median(cells, large)
    expect(3 < middle[0] < 10, f"the median walk to a green space is {middle[0]:.1f} minutes")
    expect(8 < middle[1] < 18, f"the median walk to a large park is {middle[1]:.1f} minutes")
    return (
        f"the City {city:.1f} minutes from a green space; City Road {road[0]:.1f}, and "
        f"{road[1]:.1f} from a large park; medians {middle[0]:.1f} and {middle[1]:.1f}"
    )


@FACTS.add("The air is dirtier in the West End than in Richmond Park", needs=("no2", "pm25"))
def air(cells: Cells) -> str:
    everywhere(cells, "no2", "pm25")
    no2 = cells.at("Soho", "no2"), cells.at("Richmond Park", "no2")
    pm25 = cells.at("Soho", "pm25"), cells.at("Richmond Park", "pm25")
    expect(no2[0] > no2[1] + 5, f"NO₂ in Soho {no2[0]:.1f}, in the park {no2[1]:.1f}")
    expect(pm25[0] > pm25[1], f"PM2.5 in Soho {pm25[0]:.1f}, in the park {pm25[1]:.1f}")
    # The 2022 model: µg/m³.
    expect(10 < median(cells, "no2") < 35, f"median NO₂ {median(cells, 'no2'):.1f}")
    expect(5 < median(cells, "pm25") < 15, f"median PM2.5 {median(cells, 'pm25'):.1f}")
    return (
        f"NO₂ {no2[0]:.1f} in Soho and {no2[1]:.1f} in the park; "
        f"PM2.5 {pm25[0]:.1f} and {pm25[1]:.1f}"
    )


@FACTS.add(
    "Noise is loud beside main roads and railways and under the flight path",
    needs=NOISES,
)
def noise(cells: Cells) -> str:
    everywhere(cells, *NOISES)
    road = cells.at("Marylebone Road", "road_noise")
    quiet = cells.at("Richmond Park", "road_noise")
    rail = cells.at("Waterloo", "rail_noise")
    air = cells.at("Heathrow approach", "aircraft_noise")
    expect(road > 62, f"Marylebone Road {road:.0f} dB")
    expect(quiet < 45, f"Richmond Park {quiet:.0f} dB")
    expect(rail > 58, f"Waterloo {rail:.0f} dB")
    expect(air > 50, f"under Heathrow's approach {air:.0f} dB")
    expect(median(cells, "aircraft_noise") == 40, "most of London is beyond the airports' maps")
    return f"Marylebone Road {road:.0f}, Waterloo {rail:.0f}, Heathrow approach {air:.0f} dB"


# --- Daily amenities ---


@FACTS.add(
    "Central London is near everything and the edge is not",
    needs=AMENITIES,
)
def near_everything(cells: Cells) -> str:
    everywhere(cells, *AMENITIES)
    soho = [cells.at("Soho", c) for c in AMENITIES]
    park = [cells.at("Richmond Park", c) for c in AMENITIES]
    expect(all(m < 6 for m in soho), f"Soho's walks are {soho}")
    expect(all(m > 15 for m in park), f"Richmond Park's walks are {park}")
    order = [median(cells, c) for c in ("pharmacies", "libraries")]
    expect(order == sorted(order), f"median walks to pharmacies and libraries: {order}")
    return f"Soho within {max(soho):.1f} minutes of all four, Richmond Park beyond {min(park):.0f}"


@FACTS.add(
    "Soho has a choice of grocery shops and a supermarket close by, and one small shop is not a "
    "choice",
    needs=("grocery_choice", "supermarket_walk"),
)
def grocery_choice(cells: Cells) -> str:
    everywhere(cells, "grocery_choice")
    counts = present(cells, "grocery_choice")
    soho = cells.at("Soho", "grocery_choice")
    top = float(np.percentile(counts, 90))
    expect(soho >= top, f"Soho has {soho:.0f} grocery shops; the top tenth of cells has {top:.0f}")
    walk = cells.at("Soho", "supermarket_walk")
    expect(walk < 6, f"Soho is {walk:.1f} minutes from a supermarket")
    few = float(np.mean(counts <= 1))
    expect(0.01 < few < 0.5, f"{share(few)} of cells have one grocery shop or none in reach")
    return (
        f"Soho has {soho:.0f} grocery shops and a supermarket {walk:.1f} minutes away; "
        f"{share(few)} of cells have one or none"
    )


@FACTS.add(
    "The food scene is dense in Soho and thin in Chingford, and most food businesses are "
    "rated 4 or 5",
    needs=(*FOOD, "food_hygiene"),
)
def food(cells: Cells) -> str:
    everywhere(cells, *FOOD)
    for column in FOOD:
        soho, chingford = cells.at("Soho", column), cells.at("Chingford", column)
        expect(
            soho > 10 * chingford or soho > 50,
            f"{column}: Soho {soho:.0f}, Chingford {chingford:.0f}",
        )
    expect(cells.at("Soho", "restaurant_choice") > 500, "Soho has fewer than 500 restaurants")
    rated = median(cells, "food_hygiene")
    expect(70 < rated < 95, f"the median share rated 4 or 5 is {rated:.0f}%")  # S8 found 87
    reach = covered(cells, "food_hygiene")
    expect(reach > 0.6, f"{share(reach)} of cells have 5 or more rated businesses")
    soho = cells.at("Soho", "restaurant_choice")
    return f"Soho has {soho:,.0f} restaurants; {rated:.0f}% of businesses are rated 4 or 5"


# --- Housing and cost ---


@FACTS.add("Council tax follows the borough, and Westminster's is low", needs=("council_tax",))
def council_tax(cells: Cells) -> str:
    everywhere(cells, "council_tax")
    tax = {p: cells.at(p, "council_tax") for p in ("Soho", "Wimbledon village")}
    expect(tax["Soho"] < 1200 < tax["Wimbledon village"], f"council tax {tax}")
    expect(
        distinct(cells, "council_tax") <= 33, "council tax has more than one value for a borough"
    )
    return f"£{tax['Soho']:,.0f} in Soho, £{tax['Wimbledon village']:,.0f} in Wimbledon village"


@FACTS.add(
    "Rent differs inside a borough: Chiswick is dearer than Hounslow West, Nine Elms than Tooting "
    "and Wimbledon than Mitcham, and the Barbican is among the dearest places",
    needs=("renting_cost", "homes"),
)
def rents(cells: Cells) -> str:
    # The ONS's median two-bed rents in the districts, in the year to March 2026: W4 against TW4,
    # SW8 against SW17, SW19 against CR4.
    column = "renting_cost"
    homes = cells.home_counts() > 0
    expect(bool(cells.valued(column)[homes].all()), "some cells with homes have no rent")
    pairs = (("Chiswick", "Hounslow West"), ("Nine Elms", "Tooting"))
    for dear, cheap in (*pairs, ("Wimbledon village", "Mitcham")):
        a, b = cells.at(dear, column), cells.at(cheap, column)
        expect(a > 1.15 * b, f"{dear} £{a:,.0f}, {cheap} £{b:,.0f}")
    barbican = cells.at("Barbican", column)  # the City has no average of the ONS's own
    top = float(np.percentile(present(cells, column), 90))
    expect(barbican > top, f"the Barbican is £{barbican:,.0f}, and a tenth pay £{top:,.0f}")
    expect(1500 < median(cells, column) < 2300, f"the median is £{median(cells, column):,.0f}")
    return ", ".join(f"{p} £{cells.at(p, column):,.0f}" for pair in pairs for p in pair)


@FACTS.add(
    "A larger home costs more to rent everywhere, and the rent for all homes lies between",
    needs=(*RENTS_BY_SIZE, "renting_cost"),
)
def rents_by_size(cells: Cells) -> str:
    homes = cells.home_counts() > 0
    one, two, three = (cells.numbers(column)[homes] for column in RENTS_BY_SIZE)
    whole = cells.numbers("renting_cost")[homes]
    lacking = float(np.isnan(np.stack([one, two, three])).any(axis=0).mean())
    expect(lacking == 0, f"{share(lacking)} of the cells with homes lack a rent of some size")
    expect(bool(((one < two) & (two < three)).all()), "a larger home is cheaper somewhere")
    expect(bool(((one < whole) & (whole < three)).all()), "all homes are not between somewhere")
    return ", ".join(
        f"{n} £{np.median(v):,.0f}" for n, v in zip("123", (one, two, three), strict=True)
    )


@FACTS.add(
    "A square metre costs most in the West End and least in the outer east",
    needs=("buying_cost",),
)
def price_per_square_metre(cells: Cells) -> str:
    column = "buying_cost"
    reach = covered(cells, column)
    expect(0.75 < reach < 0.95, f"{share(reach)} of cells have 20 or more sales around them")
    middle = median(cells, column)
    expect(5000 < middle < 8000, f"the median is £{middle:,.0f}")
    price = {p: cells.at(p, column) for p in ("Soho", "Knightsbridge", "Barking", "Croydon")}
    expect(price["Soho"] > 10000 and price["Knightsbridge"] > 15000, f"West End {price}")
    expect(price["Barking"] < 6000 and price["Croydon"] < 6000, f"outer east {price}")
    expect(bool(np.isnan(cells.at("Richmond Park (west)", column))), "the park has sales")
    return ", ".join(f"{p} £{v:,.0f}" for p, v in price.items()) + " a m²"


@FACTS.add(
    "The Barbican and Canary Wharf are flats, and Upminster and the Becontree estate are houses",
    needs=("houses",),
)
def houses(cells: Cells) -> str:
    column = "houses"
    # The council tax list of March 2026 has 42% of London's homes as houses. The middle cell has
    # more, because houses fill more land.
    middle = median(cells, column)
    expect(45 < middle < 75, f"the median cell has {middle:.0f}% houses")
    of = {p: cells.at(p, column) for p in ("Barbican", "Canary Wharf", "Upminster", "Becontree")}
    expect(of["Barbican"] < 10 and of["Canary Wharf"] < 10, f"towers {of}")
    expect(of["Upminster"] > 80 and of["Becontree"] > 75, f"houses {of}")
    return ", ".join(f"{p} {v:.0f}%" for p, v in of.items())


@FACTS.add(
    "A house costs far more than a flat, and both cost most in Hampstead and least in Dagenham",
    needs=("flat_price", "house_price"),
)
def price_of_a_home(cells: Cells) -> str:
    flat, house = (
        {p: cells.at(p, column) for p in ("Hampstead", "Croydon", "Becontree")}
        for column in ("flat_price", "house_price")
    )
    expect(all(house[p] > 1.2 * flat[p] for p in flat), f"flats {flat}, houses {house}")
    expect(flat["Hampstead"] > 2 * flat["Becontree"], f"flats {flat}")
    expect(house["Hampstead"] > 4 * house["Becontree"], f"houses {house}")
    expect(bool(np.isnan(cells.at("Barbican", "house_price"))), "the Barbican has sold houses")
    middle = median(cells, "flat_price"), median(cells, "house_price")
    expect(250_000 < middle[0] < 500_000, f"the median flat is £{middle[0]:,.0f}")
    expect(450_000 < middle[1] < 950_000, f"the median house is £{middle[1]:,.0f}")
    return ", ".join(f"{p} £{flat[p]:,.0f} and £{house[p]:,.0f}" for p in flat)


@FACTS.add(
    "A typical home keeps heat in at band D or C, and new buildings beat Victorian streets",
    needs=("energy_efficiency",),
)
def energy_efficiency(cells: Cells) -> str:
    column = "energy_efficiency"
    reach = covered(cells, column)
    expect(0.75 < reach < 0.97, f"{share(reach)} of cells have 30 or more homes around them")
    middle = median(cells, column)
    expect(60 < middle < 75, f"the median is {middle:.0f} points")  # bands D to C
    new, old = cells.at("Canary Wharf", column), cells.at("Hampstead", column)
    expect(new > old + 8, f"Canary Wharf {new:.0f} points against Hampstead {old:.0f}")
    expect(bool(np.isnan(cells.at("Richmond Park (west)", column))), "the park has homes")
    return f"median {middle:.0f}, Canary Wharf {new:.0f}, Hampstead {old:.0f} points"


@FACTS.add(
    "Prices per square metre rose in outer London in five years, and fell in the central flats",
    needs=("price_trend",),
)
def price_trend(cells: Cells) -> str:
    column = "price_trend"
    reach = covered(cells, column)
    expect(0.70 < reach < 0.95, f"{share(reach)} of cells have a trend")
    middle = median(cells, column)
    expect(0 < middle < 20, f"the median is {middle:.1f}%")
    outer, central = cells.at("Barking", column), cells.at("Soho", column)
    expect(outer > 5 and central < 0, f"Barking {outer:.1f}% and Soho {central:.1f}%")
    return f"median {middle:.1f}%, Barking {outer:.1f}%, Soho {central:.1f}%"


@FACTS.add(
    "Every cell has a sales rate, and a town like Richmond sells more than Stratford",
    needs=("sales_volume",),
)
def sales_volume(cells: Cells) -> str:
    column = "sales_volume"
    everywhere(cells, column)
    middle = median(cells, column)
    expect(5 < middle < 12, f"the median is {middle:.1f} sales a year per 1,000 residents")
    richmond, stratford = cells.at("Richmond", column), cells.at("Stratford", column)
    expect(richmond > stratford + 3, f"Richmond {richmond:.1f} and Stratford {stratford:.1f}")
    return f"median {middle:.1f}, Richmond {richmond:.1f}, Stratford {stratford:.1f}"


# --- Animal friendliness, Culture and leisure, Community and people, Work and economy ---


@FACTS.add(
    "A vet and a pet shop are a short walk in the centre, and a long one in the parks",
    needs=("vets", "pet_shops"),
)
def pets(cells: Cells) -> str:
    for column in ("vets", "pet_shops"):
        everywhere(cells, column)
    shop, park = cells.at("Soho", "pet_shops"), cells.at("Richmond Park", "pet_shops")
    expect(shop < 6 and park > 15, f"pet shops: Soho {shop:.1f} and Richmond Park {park:.1f}")
    vet, middle = cells.at("Hampstead", "vets"), median(cells, "vets")
    expect(vet < 6 and 8 < middle < 25, f"vets: Hampstead {vet:.1f}, median {middle:.1f}")
    return f"pet shops Soho {shop:.1f}, Richmond Park {park:.1f}; vets Hampstead {vet:.1f} minutes"


@FACTS.add(
    "Soho has hundreds of cultural venues and bars in reach, and Chingford almost none",
    needs=("cultural_venues_nearby", "nightlife"),
)
def culture(cells: Cells) -> str:
    soho_culture = cells.at("Soho", "cultural_venues_nearby")
    soho_night = cells.at("Soho", "nightlife")
    far_culture = cells.at("Chingford", "cultural_venues_nearby")
    far_night = cells.at("Chingford", "nightlife")
    expect(soho_culture > 200 and soho_night > 200, f"Soho {soho_culture:.0f} and {soho_night:.0f}")
    expect(far_culture < 5 and far_night < 10, f"Chingford {far_culture:.0f} and {far_night:.0f}")
    middle = median(cells, "cultural_venues_nearby")
    expect(middle < 10, f"the median cell has {middle:.0f} venues in reach")
    return (
        f"Soho {soho_culture:.0f} venues and {soho_night:.0f} bars; "
        f"Chingford {far_culture:.0f} and {far_night:.0f}"
    )


@FACTS.add(
    "Hampstead Heath is mostly trees, the City has almost none, and the reservoirs show as water",
    needs=("tree_canopy", "water_nearby"),
)
def land_cover(cells: Cells) -> str:
    for column in ("tree_canopy", "water_nearby"):
        everywhere(cells, column)
    heath, city = cells.at("Hampstead Heath", "tree_canopy"), cells.at("Bank", "tree_canopy")
    expect(heath > 50 and city < 5, f"Hampstead Heath {heath:.0f}% and Bank {city:.0f}% trees")
    reservoirs = cells.at("Walthamstow reservoirs", "water_nearby")
    inland = cells.at("Brixton", "water_nearby")
    expect(
        reservoirs > 10 and inland < 1, f"reservoirs {reservoirs:.0f}%, Brixton {inland:.1f}% water"
    )
    expect(10 < median(cells, "tree_canopy") < 50, "the median tree cover is out of range")
    return f"trees: Heath {heath:.0f}%, Bank {city:.0f}%; water: reservoirs {reservoirs:.0f}%"


@FACTS.add(
    "Cuisines follow where people are: Indian is everywhere in reach, Greek is rarer and clusters",
    needs=("your_cuisines__indian", "your_cuisines__greek"),
)
def cuisines(cells: Cells) -> str:
    options = [c for c in cells.columns if c.startswith("your_cuisines__")]
    expect(30 <= len(options) <= 70, f"{len(options)} cuisines are offered")
    offered = {c.partition("__")[2] for c in options}
    expect("bar_and_grill" not in offered, "bar and grill is offered as a cuisine")
    indian, greek = "your_cuisines__indian", "your_cuisines__greek"
    soho, southall = cells.at("Soho", indian), cells.at("Southall", indian)
    expect(
        soho < 3 and southall < 4, f"Indian: Soho {soho:.1f} and Southall {southall:.1f} minutes"
    )
    expect(
        median(cells, indian) < median(cells, greek),
        "Greek restaurants are no rarer than Indian ones",
    )
    expect(
        cells.at("Soho", greek) < 6, f"Soho is {cells.at('Soho', greek):.1f} minutes from a Greek"
    )
    return f"{len(options)} cuisines; Indian median {median(cells, indian):.1f} minutes"


@FACTS.add(
    "Finance crowds into the City and Canary Wharf, and Heathrow is where transport jobs are",
    needs=("your_industry__k", "your_industry__h", "your_industry__j"),
)
def your_industry(cells: Cells) -> str:
    options = [c for c in cells.columns if c.startswith("your_industry__")]
    expect(10 <= len(options) <= 20, f"{len(options)} industries are offered")
    finance, transport = "your_industry__k", "your_industry__h"
    bank, wharf = cells.at("Bank", finance), cells.at("Canary Wharf", finance)
    expect(bank > 30000 and wharf > 10000, f"finance: Bank {bank:.0f}, Canary Wharf {wharf:.0f}")
    expect(bank > 100 * median(cells, finance), "finance is not much denser in the City")
    airport, suburb = cells.at("Heathrow", transport), cells.at("Chingford", transport)
    expect(airport > 10 * suburb, f"transport: Heathrow {airport:.0f}, Chingford {suburb:.0f}")
    return f"finance Bank {bank:.0f}; transport Heathrow {airport:.0f} jobs a km²"


@FACTS.add(
    "Boroughs rate their lives near 7 out of 10, a point apart at most; the City has none",
    needs=("life_satisfaction",),
)
def life_satisfaction(cells: Cells) -> str:
    column = "life_satisfaction"
    reach = covered(cells, column)
    expect(0.95 < reach < 1.0, f"{share(reach)} of cells have a borough estimate")
    values = present(cells, column)
    low, high = float(values.min()), float(values.max())
    expect(low > 6.8 and high < 8.0, f"the boroughs range from {low:.2f} to {high:.2f}")
    expect(high - low < 1.0, f"the spread is {high - low:.2f} points")
    expect(bool(np.isnan(cells.at("Bank", column))), "the City of London has an estimate")
    return f"boroughs from {low:.2f} to {high:.2f}"


@FACTS.add(
    "No London A&E meets the 95% standard, and the trusts differ by 20 points or more",
    needs=("ae_waiting",),
)
def ae_waiting(cells: Cells) -> str:
    column = "ae_waiting"
    everywhere(cells, column)
    values = present(cells, column)
    low, high = float(values.min()), float(values.max())
    expect(high < 95, f"the best nearest A&E has {high:.0f}% within four hours")
    expect(high - low > 20, f"the trusts differ by {high - low:.0f} points")
    middle = median(cells, column)
    expect(50 < middle < 75, f"the median is {middle:.0f}%")
    return f"median {middle:.0f}%, lowest {low:.0f}%, highest {high:.0f}%"


@FACTS.add(
    "Night buses and the night Tube crowd into Soho and the City, and most of London has none near",
    needs=("night_services",),
)
def night_services(cells: Cells) -> str:
    column = "night_services"
    everywhere(cells, column)
    soho, bank = cells.at("Soho", column), cells.at("Bank", column)
    park = cells.at("Richmond Park", column)
    expect(soho >= 15 and bank >= 8 and park == 0, f"Soho {soho:.0f}, Bank {bank:.0f}, {park:.0f}")
    middle = median(cells, column)
    expect(middle <= 2, f"the median cell has {middle:.0f} night routes or lines in reach")
    return f"median {middle:.0f}, Soho {soho:.0f}, Bank {bank:.0f}, Richmond Park {park:.0f}"


@FACTS.add(
    "A baby in Hampstead or Richmond can expect over ten more years of good health than in Barking",
    needs=("life_expectancy",),
)
def life_expectancy(cells: Cells) -> str:
    column = "life_expectancy"
    everywhere(cells, column)
    rich, poor = cells.at("Hampstead", column), cells.at("Barking", column)
    other = cells.at("Richmond", column)
    expect(rich > poor + 10 and other > poor + 10, f"{rich:.0f}, {other:.0f} and {poor:.0f} years")
    middle = median(cells, column)
    expect(62 < middle < 72, f"the median is {middle:.1f} years")
    return f"median {middle:.1f}, Hampstead {rich:.1f}, Richmond {other:.1f}, Barking {poor:.1f}"


@FACTS.add(
    "Protected nature fills Richmond Park and reaches Chingford, and the centre has none",
    needs=("nature_sites",),
)
def nature_sites(cells: Cells) -> str:
    column = "nature_sites"
    everywhere(cells, column)
    park, forest = cells.at("Richmond Park", column), cells.at("Chingford", column)
    centre = cells.at("Soho", column)
    expect(park > 90 and forest > 10 and centre == 0, f"{park:.0f}%, {forest:.0f}%, {centre:.0f}%")
    middle = median(cells, column)
    expect(middle < 5, f"the median cell has {middle:.1f}% of nature sites in reach")
    return f"Richmond Park {park:.0f}%, Chingford {forest:.0f}%, Soho {centre:.0f}%"


@FACTS.add(
    "Soho and Hampstead are full of listed buildings and conservation areas, Canary Wharf is not",
    needs=("local_character", "conservation_areas"),
)
def heritage(cells: Cells) -> str:
    for column in ("local_character", "conservation_areas"):
        everywhere(cells, column)
    soho, hampstead = cells.at("Soho", "local_character"), cells.at("Hampstead", "local_character")
    far = cells.at("Chingford", "local_character")
    expect(soho > 100 and hampstead > 100 and far < 20, f"{soho:.0f}, {hampstead:.0f}, {far:.0f}")
    old, new = (
        cells.at("Hampstead", "conservation_areas"),
        cells.at("Canary Wharf", "conservation_areas"),
    )
    expect(old > 80 and new < 10, f"Hampstead {old:.0f}% and Canary Wharf {new:.0f}% in an area")
    expect(median(cells, "local_character") < 10, "most cells have few listed buildings in reach")
    return f"listed: Soho {soho:.0f}, Hampstead {hampstead:.0f}; conservation: Hampstead {old:.0f}%"


@FACTS.add(
    "LGBTQ+ venues and coworking spaces gather in the centre, and most cells have none",
    needs=("lgbtq_friendly_venues", "coworking", "community_spaces"),
)
def community_and_work_places(cells: Cells) -> str:
    gay, cowork = cells.at("Soho", "lgbtq_friendly_venues"), cells.at("Soho", "coworking")
    expect(gay >= 10 and cowork >= 10, f"Soho has {gay:.0f} LGBTQ+ venues and {cowork:.0f} spaces")
    expect(median(cells, "lgbtq_friendly_venues") <= 1, "most cells have no LGBTQ+ venue in reach")
    expect(median(cells, "coworking") <= 1, "most cells have no coworking space in reach")
    centre, park = (
        cells.at("Brixton", "community_spaces"),
        cells.at("Richmond Park", "community_spaces"),
    )
    expect(centre < 8 and park > 15, f"community spaces: Brixton {centre:.1f}, park {park:.1f}")
    return (
        f"Soho {gay:.0f} LGBTQ+ venues and {cowork:.0f} coworking spaces; Brixton {centre:.1f} min"
    )


@FACTS.add(
    "Most residents stayed put in the year before the census, most of all in the suburbs",
    needs=("residents_stay",),
)
def residents_stay(cells: Cells) -> str:
    column = "residents_stay"
    everywhere(cells, column)
    middle = median(cells, column)
    expect(85 < middle < 96, f"the median is {middle:.0f}%")
    suburb, centre = cells.at("Chingford", column), cells.at("Stratford", column)
    expect(suburb > centre + 15, f"Chingford {suburb:.0f}% and Stratford {centre:.0f}%")
    return f"median {middle:.0f}%, Chingford {suburb:.0f}%, Stratford {centre:.0f}%"


@FACTS.add(
    "Brixton and Barking are crowded, a business district has few residents, and the park none",
    needs=("density",),
)
def density(cells: Cells) -> str:
    column = "density"
    everywhere(cells, column)
    brixton, bank = cells.at("Brixton", column), cells.at("Bank", column)
    barking, park = cells.at("Barking", column), cells.at("Richmond Park", column)
    expect(brixton > 10000 and barking > 8000, f"Brixton {brixton:.0f}, Barking {barking:.0f}")
    expect(bank < brixton / 4, f"Bank {bank:.0f} residents a km² (jobs are not counted)")
    expect(park < 500, f"Richmond Park {park:.0f} residents a km²")
    middle = median(cells, column)
    expect(3000 < middle < 8000, f"the median is {middle:.0f} residents a km²")
    return f"median {middle:.0f}, Brixton {brixton:.0f}, Bank {bank:.0f}, Park {park:.0f}"


@FACTS.add(
    "Hampstead's homes are Edwardian and Canary Wharf's are new",
    needs=("building_age",),
)
def building_age(cells: Cells) -> str:
    column = "building_age"
    reach = covered(cells, column)
    expect(0.75 < reach < 0.97, f"{share(reach)} of cells have 30 or more dated homes around them")
    old, new = cells.at("Hampstead", column), cells.at("Canary Wharf", column)
    expect(old < 1930 and new > 2000, f"Hampstead {old:.0f} and Canary Wharf {new:.0f}")
    middle = median(cells, column)
    expect(1930 < middle < 1990, f"the median home was built around {middle:.0f}")
    return f"median {middle:.0f}, Hampstead {old:.0f}, Canary Wharf {new:.0f}"


@FACTS.add(
    "Jobs crowd the City and are sparse in the parks and the suburbs",
    needs=("job_density",),
)
def job_density(cells: Cells) -> str:
    column = "job_density"
    everywhere(cells, column)
    bank, barking = cells.at("Bank", column), cells.at("Barking", column)
    park = cells.at("Richmond Park", column)
    expect(bank > 20 * barking, f"Bank {bank:.0f} and Barking {barking:.0f} jobs a km²")
    expect(park < 1000, f"Richmond Park has {park:.0f} jobs a km²")
    middle = median(cells, column)
    expect(500 < middle < 5000, f"the median is {middle:.0f} jobs a km²")
    return f"median {middle:.0f}, Bank {bank:.0f}, Barking {barking:.0f}, Richmond Park {park:.0f}"


@FACTS.add(
    "Millions of jobs are within 45 minutes of the centre, and few of the edge",
    needs=("jobs_within_reach",),
)
def jobs_within_reach(cells: Cells) -> str:
    column = "jobs_within_reach"
    everywhere(cells, column)
    at = {p: cells.at(p, column) for p in ("Bank", "Stratford", "Croydon", "Biggin Hill")}
    # The build of 2026-11-25 gave Bank 3.2 million, Stratford 2.6 million, Croydon 380,000 and
    # Biggin Hill 4,000: these bounds catch a broken matrix or a broken share of jobs, not a drift.
    expect(at["Bank"] > 2_000_000, f"Bank reaches {number(at['Bank'])} jobs")
    expect(at["Stratford"] > 1_000_000, f"Stratford reaches {number(at['Stratford'])} jobs")
    expect(100_000 < at["Croydon"] < at["Bank"], f"Croydon reaches {number(at['Croydon'])} jobs")
    expect(at["Biggin Hill"] < 100_000, f"Biggin Hill reaches {number(at['Biggin Hill'])} jobs")
    middle = median(cells, column)
    expect(20_000 < middle < 500_000, f"the median is {number(middle)} jobs")
    return ", ".join(f"{p} {number(v)}" for p, v in at.items()) + f"; median {number(middle)}"


@FACTS.add(
    "Thousands of cultural venues are within 30 minutes of the West End, and a few of the edge",
    needs=("cultural_venues_in_reach", "cultural_venues_nearby"),
)
def cultural_venues_in_reach(cells: Cells) -> str:
    column = "cultural_venues_in_reach"
    everywhere(cells, column)
    soho, edge = cells.at("Soho", column), cells.at("Biggin Hill", column)
    near = cells.at("Soho", "cultural_venues_nearby")
    expect(soho > 1000, f"Soho reaches {number(soho)} venues")
    expect(soho >= near, f"Soho reaches {number(soho)} by transport, {number(near)} on foot")
    expect(edge < 50, f"Biggin Hill reaches {number(edge)} venues")
    return f"Soho {number(soho)} (on foot {number(near)}), Biggin Hill {number(edge)}"


@FACTS.add(
    "A nursery is a short walk in most of London, and a long one in the parks",
    needs=("nurseries",),
)
def nurseries(cells: Cells) -> str:
    everywhere(cells, "nurseries")
    middle = median(cells, "nurseries")
    expect(4 < middle < 14, f"the median is {middle:.1f} minutes")
    town, park = cells.at("Hampstead", "nurseries"), cells.at("Richmond Park", "nurseries")
    expect(town < 8 and park > 15, f"Hampstead {town:.1f} and Richmond Park {park:.1f} minutes")
    return f"median {middle:.1f}, Hampstead {town:.1f}, Richmond Park {park:.1f} minutes"


# --- Digital connectivity ---


@FACTS.add(
    "Most London homes can get gigabit broadband and 5G", needs=("gigabit_broadband", "5g_coverage")
)
def connectivity(cells: Cells) -> str:
    everywhere(cells, "gigabit_broadband", "5g_coverage")
    for column in ("gigabit_broadband", "5g_coverage"):
        values = present(cells, column)
        expect(bool(((values >= 0) & (values <= 100)).all()), f"{column} is outside 0 to 100")
    gigabit, five_g = median(cells, "gigabit_broadband"), median(cells, "5g_coverage")
    expect(
        85 < gigabit <= 100, f"median gigabit coverage {gigabit:.0f}%"
    )  # Ofcom: about nine in ten
    expect(five_g > 85, f"median 5G coverage {five_g:.0f}%")
    expect(distinct(cells, "5g_coverage") <= 33, "5G has more than one value for a borough")
    return f"medians {gigabit:.0f}% and {five_g:.0f}%"


# --- Health care ---


@FACTS.add(
    "A GP serves a few thousand patients where a practice is within a walk",
    needs=("gp_list_size",),
)
def patients_per_gp(cells: Cells) -> str:
    column = "gp_list_size"
    reach, middle = covered(cells, column), median(cells, column)
    values = present(cells, column)
    expect(0.55 < reach < 0.75, f"{share(reach)} of cells have a practice with a GP in reach")
    expect(2000 < middle < 3000, f"the median is {middle:,.0f} patients")  # England: 1,357 to 5,559
    low, high = float(np.quantile(values, 0.05)), float(np.quantile(values, 0.95))
    expect(low > 1000 and high < 6000, f"the 5th to 95th percentile is {low:,.0f} to {high:,.0f}")
    soho, east_ham = cells.at("Soho", column), cells.at("East Ham", column)
    expect(
        soho < 2500 < east_ham, f"Soho {soho:,.0f}, East Ham {east_ham:,.0f}"
    )  # East Ham is stretched
    return f"median {middle:,.0f}; Soho {soho:,.0f}, East Ham {east_ham:,.0f}"


@FACTS.add(
    "Most patients rate their GP practice good, and fewer where each GP has more patients",
    needs=("gp_experience", "gp_list_size"),
)
def gp_experience(cells: Cells) -> str:
    column = "gp_experience"
    rating, load = cells.numbers(column), cells.numbers("gp_list_size")
    # The same practices in reach as patients per GP: a cell with one has the other.
    reach, middle = covered(cells, column), median(cells, column)
    expect(abs(reach - covered(cells, "gp_list_size")) < 0.02, f"{share(reach)} of cells rated")
    expect(65 < middle < 85, f"the median is {middle:.0f}%")  # England's practices: 79%
    both = ~np.isnan(rating) & ~np.isnan(load)
    rho = float(np.corrcoef(rankdata(rating[both]), rankdata(load[both]))[0, 1])
    # The build of 2026-11-25 gave -0.28: patients rate a stretched practice lower.
    expect(rho < -0.1, f"the rank correlation with patients per GP is {rho:+.2f}")
    return f"median {middle:.0f}%, {share(reach)} of cells rated; with patients per GP {rho:+.2f}"


@FACTS.add(
    "About a third of electors voted in 2022, more in the outer west than the east",
    needs=("election_turnout",),
)
def election_turnout(cells: Cells) -> str:
    column = "election_turnout"
    reach, middle = covered(cells, column), median(cells, column)
    # The City of London votes apart, and two Hounslow wards have no reliable count.
    expect(reach > 0.98, f"{share(reach)} of cells have a turnout")
    expect(30 < middle < 42, f"the median is {middle:.1f}%")  # London as a whole: 35.5%
    richmond, barking = cells.at("Richmond", column), cells.at("Barking", column)
    expect(richmond > barking + 10, f"Richmond {richmond:.1f}%, Barking {barking:.1f}%")
    expect(np.isnan(cells.at("Bank", column)), "the City of London has a turnout")
    return f"median {middle:.1f}%; Richmond {richmond:.1f}%, Barking {barking:.1f}%"


@FACTS.add("An A&E department is a few kilometres from anywhere in London", needs=("ae_distance",))
def accident_and_emergency(cells: Cells) -> str:
    column = "ae_distance"
    everywhere(cells, column)
    km = present(cells, column)
    middle = float(np.median(km))
    expect(bool((km > 0).all()), "a department is at no distance")
    expect(2.5 < middle < 5.0, f"the median is {middle:.1f} km")
    expect(float(km.max()) < 20, f"the furthest is {km.max():.1f} km")
    expect(cells.at("Soho", column) < 2.0, f"Soho is {cells.at('Soho', column):.1f} km away")
    expect(cells.at("Wimbledon village", column) < 3.0, "Wimbledon village is 3 km or more away")
    expect(
        cells.at("Biggin Hill", column) > 5.0, "Biggin Hill is 5 km or less away"
    )  # the green edge
    # Watford General, 4.5 km away and outside London. It went missing when its hours came in a new
    # form (2026-12-25), and the next department is 9.8 km away.
    expect(cells.at("Northwood", column) < 6.0, "Northwood is 6 km or more away")
    soho, edge = cells.at("Soho", column), cells.at("Biggin Hill", column)
    return f"median {middle:.1f} km, Soho {soho:.1f}, Biggin Hill {edge:.1f}"


@FACTS.add(
    "Every cell has a walk to a dentist, short in the centre and long in the parks",
    needs=("dentists",),
)
def dentists(cells: Cells) -> str:
    everywhere(cells, "dentists")
    middle = median(cells, "dentists")
    expect(4 < middle < 20, f"the median is {middle:.1f} minutes")
    soho, park = cells.at("Soho", "dentists"), cells.at("Richmond Park", "dentists")
    expect(soho < 6 and park > 12, f"Soho {soho:.1f} and Richmond Park {park:.1f} minutes")
    return f"median {middle:.1f}, Soho {soho:.1f}, Richmond Park {park:.1f} minutes"


# --- Education ---


@FACTS.add(
    "Secondary schools around Richmond reach higher GCSE scores than those around Brixton",
    needs=("school_league_tables",),
)
def school_league_tables(cells: Cells) -> str:
    column = "school_league_tables"
    everywhere(cells, column)
    values = present(cells, column)
    expect(bool(((values > 20) & (values < 90)).all()), "an Attainment 8 score is out of range")
    richmond, brixton = cells.at("Richmond", column), cells.at("Brixton", column)
    expect(richmond > brixton + 5, f"Richmond {richmond:.1f} and Brixton {brixton:.1f} points")
    middle = median(cells, column)
    expect(46 < middle < 56, f"the median is {middle:.1f} points")
    return f"median {middle:.1f}, Richmond {richmond:.1f}, Brixton {brixton:.1f} points"


@FACTS.add(
    "Primary pupils around Richmond and Hampstead do better at age 11 than those around Biggin "
    "Hill, and London's average is the Department for Education's 71%",
    needs=("primary_school_results",),
)
def primary_school_results(cells: Cells) -> str:
    column = "primary_school_results"
    reach, values = covered(cells, column), present(cells, column)
    expect(0.85 < reach < 0.98, f"{share(reach)} of cells have a primary school within the walk")
    expect(bool(((values >= 0) & (values <= 100)).all()), "a share is outside 0 to 100")
    middle = median(cells, column)
    expect(66 < middle < 76, f"the median is {middle:.0f}%")  # London had 71% in 2026
    named = {p: cells.at(p, column) for p in ("Richmond", "Hampstead", "Biggin Hill")}
    low = named["Biggin Hill"]
    expect(min(named["Richmond"], named["Hampstead"]) > low + 15, f"shares {named}")
    return f"median {middle:.0f}%, " + ", ".join(f"{p} {v:.0f}%" for p, v in named.items())


@FACTS.add(
    "Most schools near a home meet Ofsted's standard, and enough are above it to tell areas apart",
    needs=("inspection_levels",),
)
def inspection_levels(cells: Cells) -> str:
    column = "inspection_levels"
    everywhere(cells, column)
    values = present(cells, column)
    expect(bool(((values >= 0) & (values <= 100)).all()), "a level is outside 0 to 100")
    low, middle, high = (float(np.quantile(values, q)) for q in (0.05, 0.5, 0.95))
    expect(50 < middle < 75, f"the median is {middle:.0f}, and 50 is meeting the standard")
    expect(high - low > 20, f"nine cells in ten are between {low:.0f} and {high:.0f}")
    return f"median {middle:.0f}, 5th percentile {low:.0f}, 95th {high:.0f}"


@FACTS.add(
    "Thousands of homes are still to be built at Greenwich Peninsula and Convoys Wharf, and none "
    "in Richmond Park. A cell has no value only where its council's records are old",
    needs=("planned_homes",),
)
def planned_homes(cells: Cells) -> str:
    # No total where a council's records are old: Bromley, a tenth of London, in December 2026.
    reach = covered(cells, "planned_homes")
    expect(reach > 0.75, f"only {share(reach)} of cells have a value")
    peninsula = cells.at("Greenwich Peninsula", "planned_homes")
    wharf = cells.at("Convoys Wharf", "planned_homes")
    park = cells.at("Richmond Park", "planned_homes")
    middle = float(np.median(present(cells, "planned_homes")))
    # Permissions of 12,898 and 3,500 homes, both recorded as under way and far from finished.
    expect(peninsula > 5000, f"Greenwich Peninsula {number(peninsula)}")
    expect(wharf > 1500, f"Convoys Wharf {number(wharf)}")
    expect(park == 0, f"Richmond Park {number(park)}")
    # Few homes have a large site near: more would mean that outlines and their parts are summed.
    expect(middle < 300, f"the middle hex cell has {number(middle)}")
    return (
        f"{share(reach)} of cells, Greenwich Peninsula {number(peninsula)}, "
        f"Convoys Wharf {number(wharf)}, "
        f"Richmond Park {number(park)}, the middle hex cell {number(middle)}"
    )


# --- Community and people ---


@FACTS.add(
    "Diversity is high in east London and low on the green edge",
    needs=("diversity",),
)
def diversity(cells: Cells) -> str:
    everywhere(cells, "diversity")
    values = present(cells, "diversity")
    expect(bool(((values >= 0) & (values <= 1)).all()), "an index is outside 0 to 1")
    east_ham, biggin_hill = cells.at("East Ham", "diversity"), cells.at("Biggin Hill", "diversity")
    expect(east_ham > 0.75, f"East Ham {east_ham:.2f}")  # Newham is among England's most mixed
    expect(biggin_hill < 0.4, f"Biggin Hill {biggin_hill:.2f}")  # mostly one group
    return f"East Ham {east_ham:.2f}, Biggin Hill {biggin_hill:.2f}"


@FACTS.add(
    "Faith and community options follow where people and places are",
    needs=(
        "faith__sikh",
        "faith__hindu",
        "your_community__ethnic_indian",
        "your_community__religion_muslim",
        "your_community__born_united_kingdom",
        "your_community__age_children_under_15",
    ),
)
def faith_and_community(cells: Cells) -> str:
    sikh, hindu = "faith__sikh", "faith__hindu"
    expect(
        cells.at("Southall", sikh) < 10,
        f"Southall is {cells.at('Southall', sikh):.0f} minutes from a gurdwara",
    )
    expect(
        cells.at("Soho", sikh) > 30, f"Soho is {cells.at('Soho', sikh):.0f} minutes from a gurdwara"
    )
    expect(cells.at("East Ham", hindu) < median(cells, hindu), "East Ham is far from a mandir")
    indian, muslim = "your_community__ethnic_indian", "your_community__religion_muslim"
    expect(
        cells.at("Southall", indian) > 40, f"Southall is {cells.at('Southall', indian):.0f}% Indian"
    )
    expect(cells.at("Soho", indian) < 5, f"Soho is {cells.at('Soho', indian):.0f}% Indian")
    expect(
        cells.at("East Ham", muslim) > 30, f"East Ham is {cells.at('East Ham', muslim):.0f}% Muslim"
    )
    options = [c for c in cells.columns if c.startswith("your_community__")]
    expect(len(options) == 42, f"{len(options)} options of Your community")
    faiths = {c.partition("__")[2] for c in cells.columns if c.startswith("faith__")}
    expect("multifaith" not in faiths, "multifaith is offered")
    for kind in ("ethnic", "born", "age"):  # each table's groups cover nearly everyone
        group = [c for c in options if c.startswith(f"your_community__{kind}_")]
        total = np.sum([cells.numbers(c) for c in group], axis=0)
        expect(
            bool(((total >= 90) & (total <= 100.1)).all()),
            f"the {kind} groups do not add up to 100%",
        )
        # British Overseas births (under 8%) are left out of the places of birth.
        expect(
            float(np.median(total)) > 99.9,
            f"the {kind} groups add up to {np.median(total):.1f}% at the median",
        )
    born = "your_community__born_united_kingdom"
    expect(
        cells.at("Soho", born) < 50, f"Soho is {cells.at('Soho', born):.0f}% born in the UK"
    )  # newcomers
    expect(
        median(cells, born) > 55, f"the median cell is {median(cells, born):.0f}% born in the UK"
    )
    expect(median(cells, "your_community__age_children_under_15") > 12, "few children")
    return "Southall is Indian and has a gurdwara; East Ham is Muslim; the groups add up to 100%"


# --- Neighbourhoods ---


@FACTS.add(
    "Every cell is in a named neighbourhood, and the names are the ones people use",
    needs=("neighbourhood",),
)
def neighbourhood_names(cells: Cells) -> str:
    listing = cells.manifest.neighbourhoods
    expect(listing is not None and 950 < len(listing) < 1100, "London has about a thousand MSOAs")
    expect(bool(cells.table["neighbourhood"].null_count == 0), "some cells have no neighbourhood")
    soho, hampstead = cells.neighbourhood_at("Soho"), cells.neighbourhood_at("Hampstead")
    canary, brixton = cells.neighbourhood_at("Canary Wharf"), cells.neighbourhood_at("Brixton")
    expect(soho is not None and "Soho" in soho[0], f"Soho is in {soho}")
    expect(
        hampstead is not None and hampstead[0] == "Hampstead Town", f"Hampstead is in {hampstead}"
    )
    expect(canary is not None and canary[0] == "Canary Wharf", f"Canary Wharf is in {canary}")
    expect(brixton is not None and brixton[1] == "Lambeth", f"Brixton is in {brixton}")
    return f"Soho is in {soho[0] if soho else None}, Brixton in {brixton[1] if brixton else None}"


# --- Relations ---

RELATIONS = [
    Relation(
        "station_proximity",
        "service_level",
        -1,
        0.5,
        "PTAL counts the stations within a walk, so a shorter walk goes with a higher band",
    ),
    Relation(
        "station_proximity",
        "rail_lines_nearby",
        -1,
        0.5,
        "the nearer a station, the more lines are within a walk",
    ),
    Relation(
        "service_level",
        "bus_routes_nearby",
        1,
        0.5,
        "PTAL counts bus services as well as trains",
    ),
    Relation(
        "large_park_walk",
        "tree_canopy",
        -1,
        0.15,
        "the nearer a large park, the more trees a satellite sees (against ESA WorldCover)",
    ),
    Relation(
        "no2",
        "road_noise",
        1,
        0.3,
        "the air model (LAEI) and the noise maps (Defra) both follow road traffic",
    ),
    Relation(
        "houses",
        "density",
        -1,
        0.3,
        "houses take more land than flats (council tax list and EPC, against the census)",
    ),
    Relation(
        "travel_time_to_places",
        "service_level",
        -1,
        0.4,
        "journey times (TfL's Journey Planner) are shorter where PTAL is high",
    ),
    Relation(
        "ae_distance",
        "travel_time_to_places",
        1,
        0.3,
        "hospitals and the four job centres are both in the centre",
    ),
    Relation(
        "cafes",
        "station_proximity",
        -1,
        0.4,
        "cafés (Overture and OpenStreetMap) cluster at stations",
    ),
    Relation(
        "gp_walk",
        "pharmacies",
        1,
        0.5,
        "practices (NHS) and pharmacies (Overture and OpenStreetMap) are both in town centres",
    ),
    Relation(
        "diversity",
        "your_community__born_united_kingdom",
        -1,
        0.6,
        "two census tables: the more mixed an area's ethnic groups, the fewer residents born here",
    ),
    Relation(
        "faith__muslim",
        "your_community__religion_muslim",
        -1,
        0.3,
        "mosques (OpenStreetMap) are near where the census finds Muslim residents",
    ),
    Relation(
        "faith__jewish",
        "your_community__religion_jewish",
        -1,
        0.3,
        "synagogues (OpenStreetMap) are near where the census finds Jewish residents",
    ),
]
