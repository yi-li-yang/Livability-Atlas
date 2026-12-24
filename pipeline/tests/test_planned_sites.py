from dataclasses import replace
from datetime import date

import pandas as pd
from shapely.geometry import box

from atlas.datasets.cities.london.planning_schemes import Scheme, reference_key
from atlas.indicators.planned_sites import group, sites

TODAY = date(2026, 12, 23)
NONE = pd.DataFrame({"x": [], "y": [], "month": [], "homes": []})


def scheme(ref: str = "24/00001/FUL", **changes) -> Scheme:
    given = {
        "id": f"Borough-{ref}",
        "ref": ref,
        "borough": "Borough",
        "kind": "permission",
        "state": "permitted",
        "x": 530000.0,
        "y": 180000.0,
        "homes": 100,
        "floorspace": 0.0,
        "area": 0.5,
        "storeys": None,
        "received": date(2023, 6, 1),
        "decided": date(2024, 6, 1),
        "lapses": date(2027, 6, 1),
        "started": None,
        "completed": None,
        "name": "",
        "postcode": "",
        "names": frozenset(),
        **changes,
    }
    return Scheme(**given)


def named(*refs: str) -> frozenset[str]:
    return frozenset(map(reference_key, refs))


def certified(*rows: tuple[float, float, str, int]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=["x", "y", "month", "homes"])


def only(schemes, certificates=NONE):
    found = sites(schemes, certificates, TODAY)
    assert len(found) == 1, found
    return found[0]


class TestGroup:
    def test_one_place_is_one_site_and_another_is_not(self):
        near, far = scheme("24/00002/FUL", x=530015.0), scheme("24/00003/FUL", x=530090.0)
        assert [len(g) for g in group([scheme(), near, far])] == [2, 1]

    def test_neighbours_of_one_name_and_size_are_one_site(self):
        one = scheme(name="Gas Works, Mill Lane")
        two = scheme("24/00002/FUL", x=530080.0, name="Former Gas Works", homes=90)
        assert len(group([one, two])) == 1
        assert (
            len(group([one, scheme("24/00002/FUL", x=530080.0, name="Gas Works", homes=20)])) == 2
        )

    def test_a_street_in_common_is_no_name(self):
        one, two = scheme(name="12 High Road"), scheme("24/00002/FUL", x=530080.0, name="High Road")
        assert len(group([one, two])) == 2

    def test_two_house_numbers_on_one_street_are_two_places(self):
        one = scheme(name="99-113 Broadway, West Ealing")
        next_door = scheme("24/00002/FUL", x=530050.0, name="114 Broadway, West Ealing")
        part = scheme("24/00003/FUL", x=529950.0, name="105, 113 Broadway, West Ealing")
        assert len(group([one, next_door])) == 2
        assert len(group([one, part])) == 1

    def test_a_scheme_joins_the_permission_it_names_across_a_large_estate(self):
        plot = scheme("25/00009/REM", kind="detail", x=530600.0, names=named("24/00001/FUL"))
        assert len(group([scheme(), plot])) == 1

    def test_plots_of_a_permission_that_is_not_here_are_together(self):
        plots = [
            scheme(
                f"25/0000{i}/REM",
                kind="detail",
                x=530000.0 + 300 * i,
                names=named("12/00336/OUT"),
            )
            for i in range(3)
        ]
        assert len(group(plots)) == 1

    def test_a_name_in_another_borough_is_another_scheme(self):
        far = scheme("25/00009/REM", x=545000.0, names=named("24/00001/FUL"))
        assert len(group([scheme(), far])) == 2


class TestHomes:
    def test_an_outline_and_its_details_are_counted_once(self):
        plot = scheme("25/00002/REM", kind="detail", homes=60, names=named("24/00001/FUL"))
        assert only([scheme(), plot]).left == 100

    def test_plots_without_their_outline_are_added_up(self):
        plots = [
            scheme(
                f"25/0000{i}/REM",
                kind="detail",
                x=530000.0 + 300 * i,
                homes=50 + i,
                names=named("12/00336/OUT"),
            )
            for i in range(3)
        ]
        again = scheme("25/00008/REM", kind="detail", homes=50, names=named("12/00336/OUT"))
        assert only([*plots, again]).homes == 153

    def test_a_replaced_or_refused_scheme_adds_nothing(self):
        assert only([scheme(), scheme("20/00002/FUL", homes=400, state="replaced")]).homes == 100
        assert sites([scheme(state="gone")], NONE, TODAY) == []


class TestPhases:
    """A large estate is built in parts, some finished and some not."""

    def test_two_permissions_on_two_pieces_of_land_are_two_sites_though_one_names_the_other(self):
        second = scheme("25/00002/FUL", x=530400.0, names=named("24/00001/FUL"))
        assert len(sites([scheme(), second], NONE, TODAY)) == 2
        # Of one land, drawn at another point of it, they are one.
        assert len(sites([scheme(), replace(second, x=530080.0)], NONE, TODAY)) == 1

    def test_a_finished_phase_keeps_its_own_certificates(self):
        done = scheme(
            "20/00001/FUL",
            state="completed",
            decided=date(2020, 1, 1),
            completed=date(2024, 5, 1),
        )
        phase = scheme(x=530080.0, names=named("20/00001/FUL"))
        found = only([done, phase], certified((530000, 180000, "2024-07", 100)))
        assert (found.left, found.stage) == (100, "permission")

    def test_an_outline_marked_lapsed_or_completed_still_holds_while_its_plots_are_built(self):
        for state in ("lapsed", "completed"):
            outline = scheme(
                "15/00001/OUT",
                state=state,
                homes=1000,
                decided=date(2016, 1, 1),
                completed=date(2020, 1, 1) if state == "completed" else None,
            )
            plots = [
                scheme(
                    f"25/0000{i}/REM",
                    kind="detail",
                    x=530000.0 + 200 * i,
                    homes=150,
                    decided=date(2025, 1, 1),
                    names=named("15/00001/OUT"),
                    **changes,
                )
                for i, changes in enumerate(
                    [{"state": "started"}, {"state": "completed", "completed": date(2026, 1, 1)}]
                )
            ]
            found = only([outline, *plots])
            assert (found.ref, found.homes, found.left) == ("15/00001/OUT", 1000, 850), state
            assert found.stage == "building"

    def test_finished_plots_are_not_taken_off_the_ones_to_come(self):
        def plot(n, **changes):
            return scheme(
                f"25/0000{n}/REM",
                kind="detail",
                x=530000.0 + 300 * n,
                names=named("12/00336/OUT"),
                **changes,
            )

        done = {"state": "completed", "completed": date(2026, 1, 1)}
        found = only([plot(0, **done), plot(1, homes=140, **done), plot(2, homes=120)])
        assert (found.homes, found.left) == (360, 120)

    def test_a_plot_begun_late_is_still_to_come_on_an_estate_that_is_mostly_built(self):
        outline = scheme("15/00001/OUT", state="started", homes=1000, decided=date(2016, 1, 1))
        plot = scheme(
            "25/00001/REM",
            kind="detail",
            state="started",
            homes=150,
            decided=date(2025, 1, 1),
            names=named("15/00001/OUT"),
        )
        homes = certified(
            (530000, 180000, "2021-05", 850),
            (530000, 180000, "2025-05", 50),
            (530000, 180000, "2026-05", 20),
        )
        found = only([outline, plot], homes)
        assert (found.homes, found.left, found.stage) == (1000, 130, "building")
        assert sites([outline], homes, TODAY) == []

    def test_two_plots_drawn_at_one_point_are_two_unless_their_homes_are_the_same(self):
        parent = named("12/00336/OUT")
        one = scheme("20/00001/REM", kind="detail", state="started", homes=645, names=parent)
        two = scheme(
            "16/00001/REM",
            kind="detail",
            state="completed",
            homes=618,
            decided=date(2020, 8, 4),
            completed=date(2025, 8, 1),
            names=parent,
        )
        found = only([one, two])
        assert (found.homes, found.left) == (1263, 645)
        assert only([one, replace(one, id="again", ref="21/00001/REM")]).homes == 645

    def test_plots_add_no_homes_to_the_permission_that_holds_them(self):
        whole = scheme(state="started", homes=1950)
        plots = [
            scheme(
                f"25/0000{i}/REM",
                kind="detail",
                state="started",
                homes=homes,
                names=named("24/00001/FUL"),
            )
            for i, homes in enumerate([1912, 459, 262])
        ]
        assert only([whole, *plots]).homes == 1950

    def test_a_new_permission_beside_finished_plots_is_not_finished(self):
        done = [
            scheme(
                f"18/0000{i}/REM",
                kind="detail",
                x=530000.0 + 300 * i,
                homes=200,
                state="completed",
                decided=date(2018, 1, 1),
                completed=date(2021, 1, 1),
                names=named("12/00336/OUT"),
            )
            for i in range(3)
        ]
        new = scheme(names=named("12/00336/OUT"))
        assert only([*done, new]).left == 100


class TestCertificates:
    def test_the_homes_certified_since_the_permission_are_taken_off(self):
        found = only(
            [scheme()], certified((530010, 180000, "2026-05", 30), (530010, 180000, "2020-05", 50))
        )
        assert (found.left, found.stage) == (70, "building")

    def test_a_site_with_most_of_its_homes_is_finished(self):
        assert sites([scheme()], certified((530010, 180000, "2026-05", 80)), TODAY) == []

    def test_a_certificate_counts_for_one_site_the_nearest(self):
        other = scheme("24/00002/FUL", x=530060.0, homes=30)
        left = {
            s.ref: s.left
            for s in sites([scheme(), other], certified((530050, 180000, "2026-05", 20)), TODAY)
        }
        assert left == {"24/00001/FUL": 100, "24/00002/FUL": 10}

    def test_a_full_neighbour_passes_the_rest_on(self):
        done = scheme(
            "23/00002/FUL",
            x=530060.0,
            homes=20,
            state="completed",
            completed=date(2026, 6, 1),
            decided=date(2023, 1, 1),
        )
        found = only([scheme(), done], certified((530050, 180000, "2026-05", 35)))
        assert found.left == 85

    def test_a_few_new_homes_nearby_are_not_a_start(self):
        found = only([scheme()], certified((530010, 180000, "2026-05", 4)))
        assert found.stage == "permission"

    def test_homes_older_than_a_new_permission_are_not_its_own(self):
        old = scheme("16/00001/FUL", state="replaced", decided=date(2016, 7, 1))
        homes = certified((530010, 180000, "2021-12", 100))
        assert only([old, scheme()], homes).left == 100
        # A variation is the same building, so what stands of it counts.
        changed = scheme("24/00002/VAR", kind="variation", homes=130)
        assert only([old, changed], homes).left == 30

    def test_a_site_that_stopped_certifying_long_ago_is_finished(self):
        old = scheme(decided=date(2016, 1, 1), state="started")
        assert sites([old], certified((530010, 180000, "2019-05", 60)), TODAY) == []


class TestStages:
    def test_a_start_a_permission_and_an_application(self):
        assert only([scheme(state="started")]).stage == "building"
        assert only([scheme()]).stage == "permission"
        assert (
            only([scheme(state="waiting", decided=None, received=date(2026, 1, 1))]).stage
            == "waiting"
        )

    def test_a_start_on_the_permission_before_is_not_a_start_on_the_new_one(self):
        old = scheme("16/00001/FUL", homes=70, state="started", decided=date(2016, 8, 4))
        new = scheme("23/00001/FUL", decided=date(2025, 2, 7))
        found = only([old, new])
        assert (found.stage, found.ref, found.since) == (
            "permission",
            "23/00001/FUL",
            date(2025, 2, 7),
        )
        changed = scheme("25/00001/VAR", kind="variation", decided=date(2025, 2, 7))
        assert only([old, changed]).stage == "building"

    def test_an_old_application_waits_for_nothing(self):
        assert (
            sites([scheme(state="waiting", decided=None, received=date(2022, 1, 1))], NONE, TODAY)
            == []
        )

    def test_a_permission_past_its_date_is_lapsed_unless_homes_stand_there(self):
        late = scheme(lapses=date(2026, 6, 1))
        assert only([late]).stage == "lapsed"
        assert only([late], certified((530010, 180000, "2026-05", 30))).stage == "building"
        # A borough that saw no start marks it lapsed itself.
        marked = scheme(state="lapsed", decided=date(2021, 1, 1), lapses=date(2024, 1, 1))
        assert only([marked], certified((530010, 180000, "2026-05", 40))).left == 60
        # A few homes may be a neighbour's, and say too little against the record.
        assert sites([marked], certified((530010, 180000, "2026-05", 15)), TODAY) == []

    def test_a_completed_scheme_is_absent_with_the_records_that_repeat_it(self):
        done = scheme(state="completed", completed=date(2026, 1, 1))
        stale = scheme("22/00002/FUL", state="started", decided=date(2022, 1, 1))
        assert sites([done, stale], NONE, TODAY) == []

    def test_a_new_permission_after_a_completed_scheme_stands(self):
        done = scheme(
            "15/00002/FUL", state="completed", decided=date(2015, 1, 1), completed=date(2018, 1, 1)
        )
        assert only([done, scheme(homes=30)]).homes == 30

    def test_details_that_wait_on_a_finished_site_are_no_new_building(self):
        done = scheme(state="completed", completed=date(2026, 1, 1))
        paper = scheme(
            "26/00003/NMA",
            kind="variation",
            state="waiting",
            decided=None,
            received=date(2026, 5, 1),
        )
        assert sites([done, paper], NONE, TODAY) == []

    def test_an_old_start_without_a_home_to_show_is_dropped(self):
        assert (
            sites([scheme(state="started", homes=20, decided=date(2017, 1, 1))], NONE, TODAY) == []
        )
        assert only([scheme(state="started", homes=900, decided=date(2017, 1, 1))]).homes == 900


def test_a_scheme_without_a_place_takes_its_sites_or_is_left_out():
    lost = scheme("25/00002/FUL", x=None, y=None, homes=300, names=named("24/00001/FUL"))
    found = only([scheme(), lost])
    assert (found.homes, found.x) == (300, 530000.0)
    assert sites([scheme(x=None, y=None)], NONE, TODAY) == []


def test_a_scheme_without_a_place_is_put_where_its_council_has_others_of_its_name():
    old = scheme("12/00002/FUL", state="replaced", x=530010.0, name="Kodak Works, Headstone Drive")
    new = scheme(x=None, y=None, name="Former Kodak Site, Headstone Drive")
    assert only([old, new]).x == 530010.0
    # One word in common is not a name, and two places of one name say nothing.
    assert sites([old, replace(new, name="Kodak House, Mill Lane")], NONE, TODAY) == []
    twin = replace(old, id="twin", ref="13/00003/FUL", x=533000.0)
    assert sites([old, twin, new], NONE, TODAY) == []
    assert sites([replace(old, borough="Another"), new], NONE, TODAY) == []


def test_a_site_without_homes_keeps_its_floorspace():
    found = only([scheme(homes=0, floorspace=12000.0)])
    assert (found.homes, found.left, found.floorspace) == (0, 0, 12000.0)


def test_the_order_of_the_records_does_not_matter():
    schemes = [scheme(f"24/0000{i}/FUL", x=530000.0 + 45 * i, homes=30 + i) for i in range(6)]
    homes = certified(*[(530020.0 + 40 * i, 180000.0, "2026-05", 9) for i in range(6)])
    forward = sites(schemes, homes, TODAY)
    assert forward == sites(schemes[::-1], homes.iloc[::-1], TODAY)


class TestLand:
    """Two schemes that draw their land."""

    def test_the_same_land_is_one_site_whatever_the_names_and_the_points(self):
        # As 1-5 Lansdowne Road: 794 and 806 homes, drawn from points 124 m apart.
        old = scheme(homes=794, outline=box(530000, 180000, 530100, 180100))
        new = scheme(
            "25/00001/FUL", x=530124.0, homes=806, outline=box(530000, 180000, 530100, 180110)
        )
        assert only([old, new]).homes == 806

    def test_two_started_buildings_of_two_sizes_are_two(self):
        land = box(530000, 180000, 530100, 180100)
        one = scheme(state="started", homes=398, outline=land)
        two = scheme("24/00002/FUL", x=530080.0, state="started", homes=177, outline=land)
        assert len(sites([one, two], NONE, TODAY)) == 2

    def test_plots_of_an_old_permission_that_share_no_land_are_sites_of_their_own(self):
        def plot(n: int, homes: int, **where):
            return scheme(
                f"25/0000{n}/REM",
                kind="detail",
                homes=homes,
                names=named("12/00336/OUT"),
                **where,
            )

        one = plot(1, 666, outline=box(530000, 180000, 530100, 180100))
        two = plot(2, 352, x=530300.0, outline=box(530300, 180000, 530400, 180100))
        assert sorted(s.homes for s in sites([one, two], NONE, TODAY)) == [352, 666]

    def test_a_finished_scheme_does_not_hide_one_on_other_land(self):
        done = scheme(
            state="completed",
            completed=date(2026, 1, 1),
            outline=box(530000, 180000, 530100, 180100),
        )
        beside = scheme(
            "24/00002/FUL", x=530010.0, outline=box(530100, 180000, 530200, 180100), homes=90
        )
        assert only([done, beside]).homes == 90


def test_an_estates_old_homes_do_not_fill_its_newest_permission():
    # As Kidbrooke Village: most of the estate stands, and a phase was agreed last year.
    estate = scheme("15/00001/OUT", state="started", homes=1000, decided=date(2015, 1, 1))
    phase = scheme("25/00001/FUL", homes=300, decided=date(2025, 6, 1), names=named("15/00001/OUT"))
    homes = certified((530000, 180000, "2021-05", 900), (530000, 180000, "2026-05", 20))
    found = only([estate, phase], homes)
    assert found.left == 280


def test_an_older_permissions_finished_plots_do_not_fill_a_new_one():
    # As Springfield Hospital: 505 homes of its older phases stand, and 449 more were agreed.
    land = box(530000, 180000, 530200, 180200)
    old = named("14/00001/OUT")
    new = scheme(
        "24/00001/FUL", state="started", homes=449, decided=date(2024, 11, 19), names=old, area=4
    )
    phase = scheme(
        "20/00002/REM",
        kind="detail",
        state="completed",
        homes=505,
        finished=505,
        decided=date(2020, 10, 23),
        completed=date(2024, 3, 31),
        names=old,
        area=4,
    )
    assert only([replace(new, outline=land), replace(phase, outline=land)]).left == 449
    # A plot agreed after it, or one that names it, is a part of it.
    later = replace(phase, homes=300, finished=300, decided=date(2025, 1, 1))
    assert only([new, later]).left == 149
    by_name = replace(phase, homes=300, finished=300, names=named("24/00001/FUL"))
    assert only([new, by_name]).left == 149
    # One still being built on land of its own is a site of its own.
    beside = replace(
        phase,
        state="started",
        homes=253,
        finished=119,
        completed=None,
        x=530300.0,
        outline=box(530300, 180000, 530400, 180100),
    )
    found = sites([replace(new, outline=land), beside], NONE, TODAY)
    assert sorted((s.homes, s.left) for s in found) == [(253, 134), (449, 449)]


def test_homes_that_the_record_says_are_finished_are_taken_off():
    assert only([scheme(state="started", finished=60)]).left == 40


class TestRooms:
    def test_rooms_are_apart_and_count_as_the_london_plan_counts_them(self):
        found = only([scheme(homes=460, student_rooms=250, shared_rooms=180)])
        assert (found.homes, found.left, found.rooms, found.rooms_left) == (30, 30, 430, 430)
        assert found.counted == 30 + 250 / 2.5 + 180 / 1.8

    def test_what_stands_is_taken_off_homes_and_rooms_alike(self):
        found = only([scheme(homes=100, student_rooms=50, state="started", finished=40)])
        assert (found.left, found.rooms_left, found.counted) == (30, 30, 42.0)


def test_homes_without_a_number_are_not_none():
    found = only([scheme(homes=0, floorspace=9000.0, unrecorded=True)])
    assert found.homes == 0 and found.unrecorded
    assert not only([scheme(homes=0, floorspace=9000.0)]).unrecorded
    # A number on any record of the site is a number.
    details = scheme("25/00001/REM", kind="detail", homes=40)
    assert not only([scheme(homes=0, floorspace=9000.0, unrecorded=True), details]).unrecorded


def test_a_permission_that_ran_out_in_the_last_year_is_not_dropped_in_silence():
    late = scheme(lapses=date(2026, 12, 11), homes=1677)
    found = only([late])
    assert (found.stage, found.homes, found.since) == ("lapsed", 1677, date(2026, 12, 11))
    assert sites([replace(late, lapses=date(2025, 11, 1))], NONE, TODAY) == []
    assert sites([replace(late, state="lapsed")], NONE, TODAY) == []  # its council says so
    # What waits for a decision there now says more.
    new = scheme("26/00009/FUL", state="waiting", decided=None, received=date(2026, 5, 1))
    assert only([late, new]).stage == "waiting"


def test_a_newer_plan_for_land_with_permission_is_listed_as_waiting():
    # As 5 St George's House: 532 homes are asked for where 120 have permission.
    now = scheme(homes=120)
    asked = scheme(
        "26/01099/FUL", state="waiting", homes=532, decided=None, received=date(2026, 5, 1)
    )
    found = sites([now, asked], NONE, TODAY)
    assert [(s.stage, s.homes) for s in found] == [("permission", 120), ("waiting", 532)]
    # The same homes asked for again, an older plan, or the details of a permission say no more.
    for other in (
        replace(asked, homes=120),
        replace(asked, received=date(2024, 1, 1)),
        replace(asked, kind="detail"),
    ):
        assert only([now, other]).stage == "permission"


def test_a_building_that_opened_unreported_gives_way_to_the_next_one_there():
    college = scheme(
        "17/06064/FUL", state="started", homes=0, floorspace=15880.0, decided=date(2018, 3, 26)
    )
    care = scheme("25/03651/FUL", homes=0, floorspace=13734.0, decided=date(2026, 6, 12))
    found = only([college, care])
    assert (found.ref, found.stage) == ("25/03651/FUL", "permission")
    # An outline is as old, and lives while its plots are built.
    outline = scheme("12/00001/OUT", state="started", homes=900, decided=date(2012, 1, 1))
    plot = scheme(
        "25/00001/REM",
        kind="detail",
        homes=150,
        decided=date(2025, 1, 1),
        names=named("12/00001/OUT"),
    )
    assert only([outline, plot]).ref == "12/00001/OUT"


class TestInForce:
    def test_a_permission_that_ran_out_gives_way_to_its_successor(self):
        old = scheme(homes=291, decided=date(2021, 5, 1), lapses=date(2024, 5, 1))
        new = scheme("24/00184/A1", homes=274, state="started", decided=date(2025, 1, 23))
        site = only([old, new])
        assert (site.ref, site.homes, site.stage) == ("24/00184/A1", 274, "building")

    def test_a_newer_permission_for_a_part_leaves_the_whole(self):
        whole = scheme(homes=882, decided=date(2023, 3, 23), lapses=date(2026, 3, 23))
        part = scheme("24/2412/S73", homes=32, decided=date(2024, 12, 4))
        offices = scheme("25/1765/OUT", homes=0, floorspace=900.0, decided=date(2026, 5, 8))
        assert only([whole, part, offices]).homes == 882
