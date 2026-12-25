"""What is going to be built: planning schemes joined into sites, and the homes each still has to
build.

A planning register repeats itself. One place can have an outline permission, the details of each
of its plots, and several variations, and each of them states the same homes again. Boroughs also
report starts and completions late or never. So the schemes about the same land are joined into one
site, whose homes are the largest permission's and never their sum, and the certificates of new
dwellings (`epc.new_dwellings`) say how many of those homes exist already.

Every distance and age below was chosen by measurement on London's schemes of December 2026: see
docs/specs/2026-12-23-planned-sites.md.
"""

import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from itertools import combinations
from typing import Literal

import numpy as np
import pandas as pd
from scipy.spatial import KDTree
from shapely import STRtree

from atlas.datasets.cities.london.planning_schemes import MINIMUM_HOMES, Scheme, reference_key

# "lapsed" is a permission that ran out in the last year with no start on record.
Stage = Literal["building", "permission", "waiting", "lapsed"]

# The London Plan (2021, 4.1.9) counts this many rooms as one home, about as many people as a home
# holds: https://www.london.gov.uk/programmes-strategies/planning/london-plan/london-plan-2021/chapter-4-housing
STUDENT_ROOMS_A_HOME = 2.5
SHARED_ROOMS_A_HOME = 1.8

SAME_PLACE = 20.0  # metres between two schemes that are one place, whatever they are called
SAME_NAME = 100.0  # metres between two of one name or postcode and about as many homes
LINKED = 1000.0  # metres between a permission and its plots or variations: a large estate
ALIKE = 0.7  # the smaller number of homes over the larger, for "about as many"
SAME_PLOT = 0.98  # the same for two plots of an estate, which are often drawn at one point
SAME_LAND = 0.5  # the share of their land that two schemes about one site have in common
RARE = 60  # a word in more names than this says little about a place
ONE_NAME = 200.0  # metres within which all schemes of a name must lie for the name to be a place

# A plot's first homes: 75 of 100 finished schemes of 50 or more homes took 18 months or longer from
# the decision to a tenth of their certificates.
PLOT_YEARS = 1

MARGIN = 60.0  # metres from the edge of a site to the centre of its homes' postcode
FINISHED = 0.8  # the share of a site's homes that exist when it is finished
BEGUN = 0.1  # the share whose certificates show that building has begun
REVIVED = 0.3  # the share that shows it of a permission recorded as lapsed, against its record
FEWEST_BEGUN = 5  # and the fewest, so that a neighbour's new house is not a start
WAITING_YEARS = 3.0  # an application older than this is not waiting for anything
QUIET_YEARS = 3.0  # a site with homes certified, and none since this long, has stopped

# The years from its decision within which 99 of 100 finished schemes were finished, by homes.
# A scheme that is older, and shows no home, is finished and unreported, or will not be built.
LONGEST = ((50, 8.0), (150, 9.0), (500, 9.0), (float("inf"), 12.0))
# Certificates cannot show that a scheme without homes is finished, so its limit is where 95 of 100
# were finished.
LONGEST_WITHOUT_HOMES = 4.5
# A council may report a start late. For this long after its last day, a permission that its council
# still records as approved is said to have run out, and is not dropped in silence.
LAPSED_YEARS = 1.0


@dataclass(frozen=True)
class Site:
    id: str  # the id of the scheme that says what will be built
    ref: str  # its council's reference
    borough: str
    name: str
    stage: Stage
    x: float  # metres of British National Grid
    y: float
    homes: int  # the homes permitted, or asked for
    left: int  # the homes still to be built
    rooms: int  # the rooms for students or for shared living, which are not among the homes
    rooms_left: int
    counted: float  # what is still to be built as homes, with the London Plan's rooms to a home
    unrecorded: bool  # it speaks of homes, and the record holds no number of them
    floorspace: float  # square metres gained, where there are fewer than 10 homes and rooms
    storeys: int | None
    since: date | None  # when it was permitted; received, if it waits; ran out, if it lapsed
    schemes: tuple[str, ...] = ()  # every scheme joined into it


class _Groups:
    """Which schemes are one site: a union-find over their positions."""

    def __init__(self, n: int) -> None:
        self.parent = list(range(n))

    def of(self, i: int) -> int:
        while self.parent[i] != i:
            self.parent[i] = self.parent[self.parent[i]]
            i = self.parent[i]
        return i

    def join(self, i: int, j: int) -> None:
        a, b = self.of(i), self.of(j)
        self.parent[max(a, b)] = min(a, b)


# Words that many addresses share, and so say nothing about whether two are one place.
_COMMON = frozenset(
    [
        "road",
        "street",
        "lane",
        "avenue",
        "high",
        "london",
        "site",
        "land",
        "the",
        "and",
        "of",
        "at",
        "to",
        "in",
        "on",
        "by",
        "for",
        "former",
        "development",
        "house",
        "block",
        "plot",
        "phase",
        "estate",
        "court",
        "park",
        "way",
        "close",
        "place",
        "square",
        "centre",
        "west",
        "east",
        "north",
        "south",
        "adjacent",
        "rear",
        "building",
        "buildings",
        "adj",
    ]
)


def _words(name: str) -> frozenset[str]:
    """What a site is called: its words, and its house numbers, but for the common words."""
    return frozenset(re.findall(r"[a-z0-9]+", name.lower())) - _COMMON


def _next_door(a: str, b: str) -> bool:
    """Whether two names hold house numbers of which none is the other's: "99-113 Broadway" is not
    "114 Broadway", though they share a street."""
    one, two = ([int(n) for n in re.findall(r"\b\d{1,4}", name)] for name in (a, b))
    return bool(one and two) and (max(one) < min(two) or max(two) < min(one))


def _alike(a: Scheme, b: Scheme, share: float = ALIKE) -> bool:
    """Whether two schemes are about as large."""
    one, two = (a.homes, b.homes) if a.homes and b.homes else (a.floorspace, b.floorspace)
    return min(one, two) >= share * max(one, two) > 0


def _named_places(schemes: Sequence[Scheme]) -> list[Scheme]:
    """The schemes, with one that has no place put where its council has others of its name: they
    share two words that few names hold, and lie close together. Tried on schemes whose place is
    known, 86 of 100 came within 100 m of it, and 93 within 250 m."""
    names = [_words(s.name) for s in schemes]
    often = Counter(word for name in names for word in name)
    placed: dict[tuple[str, str], set[int]] = defaultdict(set)
    for i, s in enumerate(schemes):
        if s.x is not None:
            for word in names[i]:
                if often[word] <= RARE:
                    placed[(s.borough, word)].add(i)
    found = []
    for i, s in enumerate(schemes):
        if s.x is None:
            shared = Counter(j for word in names[i] for j in placed.get((s.borough, word), ()))
            others = [(schemes[j].x, schemes[j].y) for j, words in shared.items() if words >= 2]
            if others:
                points = np.array(others, dtype=float)
                x, y = np.median(points, axis=0)
                if np.hypot(points[:, 0] - x, points[:, 1] - y).max() <= ONE_NAME:
                    s = replace(s, x=float(x), y=float(y))
        found.append(s)
    return found


def _distance(a: Scheme, b: Scheme) -> float | None:
    if a.x is None or a.y is None or b.x is None or b.y is None:
        return None
    return float(np.hypot(a.x - b.x, a.y - b.y))


def reach(area: float | None) -> float:
    """How far from a scheme's point its land and its new homes' postcodes may lie, in metres: the
    radius of a circle of its area, and a margin for where the postcode's own centre falls. On
    1,803 finished schemes this finds 80% of the homes in about four of five, and as many around a
    point 500 m away, where there was no such scheme, in one of twenty."""
    return float(np.clip(_radius(area) + MARGIN, 70.0, 700.0))


def _radius(area: float | None) -> float:
    """The radius of a circle of so many hectares, in metres; 0.3 is the middle area of all."""
    return float(np.sqrt((area or 0.3) * 10_000 / np.pi))


def _overlap(a: Scheme, b: Scheme) -> float | None:
    """The land that two schemes share, over the land of the smaller; None where one draws none."""
    if a.outline is None or b.outline is None:
        return None
    return a.outline.intersection(b.outline).area / min(a.outline.area, b.outline.area)


def _apart(a: Scheme, b: Scheme) -> bool:
    """Whether both draw their land, and it is not the same."""
    shared = _overlap(a, b)
    return shared is not None and shared < SAME_LAND


def _one_land(a: Scheme, b: Scheme) -> bool:
    """Whether two schemes, of which one names the other, are about the same land. The details and
    the variations of a permission always are. Two permissions are where they share land, or, if
    one draws none, where the land of one has room for the other's, even if it is twice as long as
    a circle of its area; if not, they are two phases, each with homes of its own."""
    far = _distance(a, b)
    if far is None:
        return a.borough == b.borough
    if a.kind == b.kind == "permission" and (shared := _overlap(a, b)) is not None:
        return shared >= SAME_LAND
    large = 2 * max(_radius(a.area), _radius(b.area)) + MARGIN
    return far <= (large if a.kind == b.kind == "permission" else max(large, LINKED))


def _same_land(schemes: Sequence[Scheme]) -> list[tuple[int, int]]:
    """The pairs of schemes whose drawn land is mostly the same. Two that both started and differ in
    size are two buildings, drawn with one edge."""
    drawn = [(i, s.outline) for i, s in enumerate(schemes) if s.outline is not None]
    if not drawn:
        return []
    lands = [land for _, land in drawn]
    pairs = []
    for m, n in STRtree(lands).query(lands, predicate="intersects").T:
        if m < n:
            i, j = drawn[m][0], drawn[n][0]
            both = lands[m].intersection(lands[n]).area
            shared = both / (lands[m].area + lands[n].area - both)
            apart = schemes[i].state == schemes[j].state == "started"
            if shared >= SAME_LAND and (not apart or _alike(schemes[i], schemes[j])):
                pairs.append((i, j))
    return sorted(pairs)


def _one_plot_of(schemes: Sequence[Scheme], naming: Sequence[int]) -> Iterator[tuple[int, int]]:
    """The pairs, of the schemes that name one permission too old to be here, that are one plot of
    its estate. Those that share no land are plots apart. One that has no place goes with the
    largest that has, because it would be nowhere without it."""
    placed = [i for i in naming if schemes[i].x is not None]
    for i, j in combinations(placed, 2):
        a, b = schemes[i], schemes[j]
        shared = _overlap(a, b)
        if shared is None:
            if _alike(a, b) and _one_land(a, b):
                yield i, j
        elif shared >= SAME_LAND:
            yield i, j
    if placed:
        largest = max(placed, key=lambda i: (schemes[i].homes, schemes[i].floorspace, -i))
        yield from ((i, largest) for i in naming if schemes[i].x is None)


def group(schemes: Sequence[Scheme]) -> list[list[Scheme]]:
    """The schemes that are about the same land, together: one names the other (`_one_land`), or
    both name one earlier permission (`_one_plot_of`); or they are drawn on one land; or they are at
    one place; or they are near, of one name or postcode, and about as large. A scheme without a
    place joins only through a name."""
    groups = _Groups(len(schemes))
    by_ref: dict[str, list[int]] = defaultdict(list)
    for i, s in enumerate(schemes):
        by_ref[reference_key(s.ref)].append(i)
    namers: dict[str, list[int]] = defaultdict(list)
    for i, s in enumerate(schemes):
        for ref in sorted(s.names):
            namers[ref].append(i)
    for ref, naming in sorted(namers.items()):
        for i in naming:
            for j in by_ref.get(ref, ()):
                if i != j and _one_land(schemes[i], schemes[j]):
                    groups.join(i, j)
        if ref not in by_ref:
            for i, j in _one_plot_of(schemes, naming):
                groups.join(i, j)

    for i, j in _same_land(schemes):
        groups.join(i, j)

    placed = [i for i, s in enumerate(schemes) if s.x is not None]
    if placed:
        points = np.array([(schemes[i].x, schemes[i].y) for i in placed], dtype=float)
        for m, n in sorted(KDTree(points).query_pairs(SAME_NAME)):
            i, j = placed[m], placed[n]
            a, b = schemes[i], schemes[j]
            near = float(np.hypot(*(points[m] - points[n]))) <= SAME_PLACE
            called = (a.postcode and a.postcode == b.postcode) or _words(a.name) & _words(b.name)
            if near or (called and _alike(a, b) and not _next_door(a.name, b.name)):
                groups.join(i, j)
    found: dict[int, list[Scheme]] = defaultdict(list)
    for i, s in enumerate(schemes):
        found[groups.of(i)].append(s)
    return [found[k] for k in sorted(found)]


def _with_places(members: list[Scheme]) -> list[Scheme]:
    """The schemes of one site, with one that has no place at the place of the largest that has."""
    placed = [s for s in members if s.x is not None]
    if not placed:
        return []
    known = max(placed, key=lambda s: (s.homes, s.floorspace, s.id))
    return [s if s.x is not None else replace(s, x=known.x, y=known.y) for s in members]


def _years(since: date, until: date) -> float:
    return (until - since).days / 365.25


def _one_plot(a: Scheme, b: Scheme) -> bool:
    return _alike(a, b, SAME_PLOT) and (_distance(a, b) or 0.0) <= SAME_PLACE


def _distinct(schemes: Iterable[Scheme]) -> list[Scheme]:
    """An estate's plots, each once. Two of as many homes at one place are one plot, submitted
    again."""
    plots: list[Scheme] = []
    for s in schemes:
        again = any(_one_plot(s, p) for p in plots)
        if s.homes and not again:
            plots.append(s)
    return plots


def _plots(schemes: Iterable[Scheme]) -> int:
    return sum(p.homes for p in _distinct(schemes))


def _total(schemes: Sequence[Scheme]) -> int:
    """The homes of schemes about one land: the largest permission's, which its plots repeat, or
    the sum of the plots where no permission holds the largest of them, as when the outline is too
    old to be here."""
    whole = max((s.homes for s in schemes if s.kind != "detail"), default=0)
    plots = [s for s in schemes if s.kind == "detail"]
    return whole if whole >= max((p.homes for p in plots), default=0) else _plots(plots)


@dataclass
class _Candidate:
    """A site that certificates may belong to, before it is known how many do."""

    members: list[Scheme]
    live: list[Scheme]  # the permissions that can still be built
    outlines: list[Scheme]  # what the live plots are the details of, whatever its record says
    homes: int
    finished: int  # the homes that are recorded as finished
    first: date | None  # its first permission: an older certificate is another building's
    main: Scheme | None = None  # the scheme that says what will be built
    months: dict[str, int] = field(default_factory=dict)  # its homes' certificates, by month

    @property
    def certified(self) -> int:
        return sum(self.months.values())


def _live(members: Sequence[Scheme]) -> list[Scheme]:
    """The permissions of a site that can still be built. One that was finished since it was
    decided is not among them, nor is another record of the same homes."""
    done = [s for s in members if s.state == "completed" and s.completed is not None]

    def built(s: Scheme) -> bool:
        return any(
            d.completed is not None
            and s.decided is not None
            and d.completed >= s.decided
            and d.homes >= FINISHED * s.homes
            and not _apart(d, s)
            and (d.homes > 0 or d.floorspace >= FINISHED * s.floorspace)
            # A finished plot is not the plot beside it.
            and (d.kind != "detail" or _one_plot(d, s))
            for d in done
        )

    live = [s for s in members if s.state in ("permitted", "started") and not built(s)]
    if not live:
        # A borough that saw no start marks a permission lapsed. Certificates may say otherwise.
        live = [s for s in members if s.state == "lapsed" and s.homes and not built(s)]
    return live


def _is_part(plot: Scheme, whole: Scheme) -> bool:
    """Whether a plot's homes are among those of the permission that says most of its site. A
    permission that stands by itself has the plots agreed after it or that name it. The others are
    of an older permission, and stand beside its homes: Springfield Hospital's finished phases do
    not fill the 449 homes agreed there in 2024."""
    if whole.kind != "permission" or reference_key(whole.ref) in plot.names:
        return True
    return plot.decided is not None and (whole.decided is None or plot.decided >= whole.decided)


def _candidates(members: list[Scheme]) -> list[_Candidate]:
    """What the schemes of one land come to: the site that is still to be built, if any, and apart
    from it the permissions that are finished, so that their homes' certificates stay theirs."""
    live = _live(members)
    done = [s for s in members if s.state == "completed"]
    if not live:
        return [_Candidate(members, [], [], _total(done), 0, _first(done))]
    plots = [s for s in live if s.kind == "detail"]
    # An outline whose plots are still being built holds, though its record says that it lapsed, or
    # that it was completed with its first plot.
    outlines = [
        s
        for s in members
        if plots
        and s.kind != "detail"
        and s.state in ("completed", "lapsed")
        and s.homes >= max(p.homes for p in plots)
        and s.decided is not None
        and any(p.decided is not None and p.decided >= s.decided for p in plots)
    ]
    main = _main([*live, *outlines])
    beside = [p for p in plots if not _is_part(p, main) and _apart(p, main)]
    if beside:  # another permission's plots, on land of their own
        rest = [s for s in members if s not in beside]
        return [*_candidates(rest), *_candidates(beside)]
    whole = max((s.homes for s in [*live, *outlines] if s.kind != "detail"), default=0)
    finished = [s for s in done if s.kind == "detail" and _is_part(s, main)]
    if not plots and _plots(finished) > whole:
        finished = []  # the plots of another permission, which is not here
    apart = [s for s in done if s not in outlines and s not in finished]
    here = [s for s in members if s not in apart]
    if main.kind == "permission" and main not in outlines:
        first = main.decided  # what was built here before is another building
    else:
        # A permission that a live one replaced let the building start too. It is about as large:
        # an older one of another size was for another part of the estate.
        building = [*live, *outlines]
        before = [s for s in members if s.state == "replaced"]
        first = _first(
            [
                *building,
                *(s for s in before if any(_alike(s, b) and not _apart(s, b) for b in building)),
            ]
        )
    found = _Candidate(
        members=here,
        live=live,
        outlines=outlines,
        homes=_total([*live, *outlines, *finished]),
        finished=max(
            main.finished,
            _plots(finished) + sum(p.finished for p in _distinct(plots) if _is_part(p, main)),
        ),
        first=first,
        main=main,
    )
    if not apart:
        return [found]
    return [found, _Candidate(apart, [], [], _total(apart), 0, _first(apart))]


def _is_new(main: Scheme) -> bool:
    """Whether a permission stands by itself and no start is recorded: not the variation of one
    that may be half built."""
    return main.kind == "permission" and main.state == "permitted"


def _own_left(candidate: _Candidate, schemes: Iterable[Scheme], years: int) -> int:
    """The homes still to be built of schemes that each have homes of their own, the newest first.
    Those certified before a scheme was agreed, or in its first `years`, are not its own: they are
    the estate's older ones."""
    months = dict(candidate.months)
    left = 0
    for scheme in sorted(schemes, key=lambda s: (s.decided or date.min, s.id), reverse=True):
        wanted = scheme.homes - scheme.finished
        for month in sorted(months):
            if (
                scheme.decided is None
                or month >= f"{scheme.decided.year + years}-{scheme.decided:%m}"
            ):
                taken = min(months[month], wanted)
                months[month] -= taken
                wanted -= taken
        left += wanted
    return left


def _newest_left(candidate: _Candidate) -> int:
    """The homes still to be built of a site's newest permission, where it stands by itself: the
    certificates of an estate's older homes do not fill it."""
    alone = [s for s in candidate.live if _is_new(s) and s.decided is not None]
    newest = max(alone, key=lambda s: (s.decided or date.min, s.id), default=None)
    return _own_left(candidate, [newest], 0) if newest is not None else 0


def _first(schemes: Iterable[Scheme]) -> date | None:
    return min((s.decided for s in schemes if s.decided is not None), default=None)


def certify(candidates: Sequence[_Candidate], certificates: pd.DataFrame) -> None:
    """Gives each certified home (`x`, `y`, `month`, `homes`) to one site: the nearest whose first
    permission is older and that has a home left to fill."""
    if certificates.empty:
        return
    table = certificates.sort_values(["x", "y", "month"]).reset_index(drop=True)
    points = table[["x", "y"]].to_numpy(dtype=float)
    months = table["month"].to_numpy()
    waiting = table["homes"].to_numpy(dtype=int).copy()
    tree = KDTree(points)
    pairs: dict[tuple[int, int], float] = {}
    for c, site in enumerate(candidates):
        if not site.homes or site.first is None:
            continue
        for s in site.members:
            if s.x is None or s.y is None or s.state == "gone":
                continue
            for row in tree.query_ball_point((s.x, s.y), reach(s.area)):
                if months[row] >= f"{site.first:%Y-%m}":
                    far = float(np.hypot(points[row, 0] - s.x, points[row, 1] - s.y))
                    pairs[(row, c)] = min(far, pairs.get((row, c), far))
    # Nearest first, and the older certificate first at one postcode, so the order of the input
    # does not matter.
    for (row, c), _ in sorted(pairs.items(), key=lambda p: (p[1], p[0])):
        site = candidates[c]
        taken = min(int(waiting[row]), site.homes - site.certified)
        if taken > 0:
            waiting[row] -= taken
            month = str(months[row])
            site.months[month] = site.months.get(month, 0) + taken


def _too_old(homes: int, decided: date, today: date) -> bool:
    """Whether a permission that shows no home was finished unreported, or will not be built."""
    longest = next(years for most, years in LONGEST if homes < most)
    return _years(decided, today) > (longest if homes else LONGEST_WITHOUT_HOMES)


def _up_to_date(candidate: _Candidate, today: date) -> _Candidate:
    """The site without the permissions that are too old, where a newer one stands by itself on the
    land: else the building that opened years ago is said to be under way until the next is."""
    alone = [s for s in candidate.live if s.kind == "permission" and s.decided is not None]
    old = [s for s in alone if s.decided and _too_old(s.homes, s.decided, today)]
    if candidate.certified or not old or len(old) == len(alone):
        return candidate
    return _candidates([s for s in candidate.members if s not in old])[0]


def _site(candidate: _Candidate, today: date) -> Site | None:
    """The site as it stands on `today`, or None where nothing more is to be built there."""
    members, live, main = candidate.members, candidate.live, candidate.main
    if not live or main is None:
        return _waiting(members, today)
    homes = candidate.homes
    built = min(max(candidate.certified, candidate.finished), homes)
    lapsed = all(
        s.state == "lapsed" or (s.lapses is not None and s.lapses < today and s.state != "started")
        for s in live
    )
    share = REVIVED if lapsed else BEGUN
    begun = homes > 0 and candidate.certified >= max(share * homes, FEWEST_BEGUN)
    decided = max((s.decided for s in live if s.decided is not None), default=None)
    details = _distinct(s for s in live if s.kind == "detail")
    on_plots = _own_left(candidate, details, PLOT_YEARS)
    on_newest = _newest_left(candidate)
    plots = sum(p.homes for p in details)
    left = max(homes - built, min(max(on_plots, on_newest), homes))
    finished = (
        built >= FINISHED * homes
        and plots - on_plots >= FINISHED * plots
        and homes - on_newest >= FINISHED * homes
    )
    if decided is None or (homes and finished):
        return _waiting(members, today)
    if begun:
        newest = max(candidate.months)
        last = date(int(newest[:4]), int(newest[5:7]), 1)
        over = min(_years(last, today), _years(decided, today)) > QUIET_YEARS
    else:
        over = _too_old(homes, decided, today)
    if over or (lapsed and not begun):
        return _waiting(members, today) or _lapsed(live, today)
    # A start on an earlier permission is no start on the one that took its place.
    started = any(
        s.state == "started"
        and not (
            _is_new(main)
            and s.kind == "permission"
            and (s.decided or today) < (main.decided or today)
        )
        for s in live
    )
    stage = "building" if started or begun else "permission"
    return _made(main, [*live, *candidate.outlines], stage, homes, left)


def _waiting(members: Sequence[Scheme], today: date) -> Site | None:
    """The application a site waits for, where nothing else is to be built there. The details or a
    variation of a finished permission are not a new building."""
    open_ = [
        s
        for s in members
        if s.state == "waiting"
        and s.received is not None
        and _years(s.received, today) <= WAITING_YEARS
    ]
    if any(s.state == "completed" for s in members):
        open_ = [s for s in open_ if s.kind == "permission"]
    if not open_:
        return None
    homes = _total(open_)
    return _made(_main(open_), open_, "waiting", homes, homes)


def _asked_since(site: Site, members: Sequence[Scheme], today: date) -> Site | None:
    """The newer application of another size for land that has a permission already, as where 532
    homes are asked for in place of 120. It is listed beside the permission, and waits."""
    asked = _waiting([s for s in members if s.kind == "permission"], today)
    if site.stage not in ("building", "permission") or asked is None:
        return None
    new, old = asked.homes + asked.rooms, site.homes + site.rooms
    newer = asked.since is not None and site.since is not None and asked.since > site.since
    same = min(new, old) >= SAME_PLOT * max(new, old)
    return asked if newer and new >= MINIMUM_HOMES and not same else None


def _lapsed(live: Sequence[Scheme], today: date) -> Site | None:
    """The permission that ran out in the last year, though its council still records it as
    approved: it may have been started and not reported, or be renewed."""
    recent = [
        s
        for s in live
        if s.state == "permitted"
        and s.kind == "permission"
        and s.lapses is not None
        and s.lapses < today
        and _years(s.lapses, today) <= LAPSED_YEARS
    ]
    if not recent:
        return None
    main = _main(recent)
    return _made(main, recent, "lapsed", main.homes, main.homes)


def _main(schemes: Sequence[Scheme]) -> Scheme:
    """The scheme that says most: the largest, a whole permission before a plot, then the newest."""
    return max(
        schemes,
        key=lambda s: (
            s.homes,
            s.floorspace,
            s.kind == "permission",
            s.decided or s.received or date.min,
            s.id,
        ),
    )


def _made(main: Scheme, schemes: Sequence[Scheme], stage: Stage, homes: int, left: int) -> Site:
    """The site of `schemes`, with `homes` in all and `left` of them to be built, rooms included."""
    assert main.x is not None and main.y is not None
    # Rooms and homes are finished alike, as far as the records say.
    said = [main] if main.homes >= homes else _distinct(schemes)
    every = sum(s.homes for s in said) or 1
    students = sum(s.student_rooms for s in said) / every
    shared = sum(s.shared_rooms for s in said) / every
    rooms, rooms_left = round(homes * (students + shared)), round(left * (students + shared))
    since = {"waiting": main.received, "lapsed": main.lapses}.get(stage, main.decided)
    return Site(
        id=main.id,
        ref=main.ref,
        borough=main.borough,
        name=main.name or next((s.name for s in schemes if s.name), ""),
        stage=stage,
        x=main.x,
        y=main.y,
        homes=homes - rooms,
        left=left - rooms_left,
        rooms=rooms,
        rooms_left=rooms_left,
        counted=round(
            left * (1 - students - shared)
            + left * students / STUDENT_ROOMS_A_HOME
            + left * shared / SHARED_ROOMS_A_HOME,
            1,
        ),
        unrecorded=homes == 0 and any(s.unrecorded for s in schemes),
        floorspace=0.0 if homes >= MINIMUM_HOMES else max(s.floorspace for s in schemes),
        storeys=main.storeys,
        since=since,
        schemes=tuple(sorted(s.id for s in schemes)),
    )


def _in_force(members: list[Scheme], today: date) -> list[Scheme]:
    """The schemes of one land without the permissions that ran out before a start, where a newer
    one of about the same size still stands: the larger of the two is not what will be built. A
    newer one of another size may be for a part of the land, and says nothing of the rest."""
    whole = [s for s in members if s.kind == "permission" and s.decided is not None]
    out = [s for s in whole if s.state == "permitted" and s.lapses and s.lapses < today]
    standing = [s for s in whole if s.state in ("permitted", "started") and s not in out]
    over = [
        s
        for s in out
        if any(
            (n.decided or today) > (s.decided or today)
            and min(n.homes, s.homes) >= ALIKE * max(n.homes, s.homes, 1)
            and not _apart(n, s)
            for n in standing
        )
    ]
    return [s for s in members if s not in over]


def sites(schemes: Sequence[Scheme], certificates: pd.DataFrame, today: date) -> list[Site]:
    """The sites where something is still to be built on `today`, in the order of their ids.
    `certificates` holds the homes with a new-dwelling certificate: `x`, `y`, `month`, `homes`."""
    ordered = sorted((s for s in schemes if s.kind != "lawful"), key=lambda s: s.id)
    ordered = _named_places(ordered)
    joined = [placed for members in group(ordered) if (placed := _with_places(members))]
    candidates = [c for members in joined for c in _candidates(_in_force(members, today))]
    certify(candidates, certificates)
    found: dict[str, Site] = {}
    for c in candidates:
        site = _site(_up_to_date(c, today), today)
        if site is not None:
            found[site.id] = site
            if (asked := _asked_since(site, c.members, today)) is not None:
                found.setdefault(asked.id, asked)
    return [found[k] for k in sorted(found)]
