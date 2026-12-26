import dataclasses
import json

import h3
import pyarrow.parquet as pq
import pytest

from atlas.catalogue.load import load_catalogue
from atlas.catalogue.models import KnownPlace
from atlas.paths import CATALOGUE_DIR
from atlas.publish.bundle import (
    Choice,
    Homes,
    Neighbourhoods,
    previous_version,
    publish_latest,
    published_version,
    write_bundle,
)
from atlas.publish.manifest import Manifest

CELLS = ["891fa5a0003ffff", "891fa5a0007ffff", "891fa5a000bffff"]


@pytest.fixture(scope="module")
def catalogue():
    return load_catalogue(CATALOGUE_DIR)


def build(catalogue, tmp_path, bands=("6b", "2", None)):
    return write_bundle(
        catalogue,
        region_id="london",
        cells=CELLS,
        columns={"service-level": list(bands)},
        out_dir=tmp_path,
    )


def test_a_bundle_holds_a_manifest_and_a_table_of_cells(catalogue, tmp_path):
    bundle = build(catalogue, tmp_path)
    assert sorted(p.name for p in bundle.iterdir()) == ["cells.parquet", "manifest.json"]
    table = pq.read_table(bundle / "cells.parquet")
    assert table.column_names == ["cell", "service_level"]
    assert table["cell"].to_pylist() == CELLS
    assert table["service_level"].to_pylist() == ["6b", "2", None]


def test_the_manifest_describes_the_region_the_grid_and_the_indicators(catalogue, tmp_path):
    bundle = build(catalogue, tmp_path)
    manifest = Manifest.model_validate_json((bundle / "manifest.json").read_text(encoding="utf-8"))
    assert manifest.region.id == "london"
    assert manifest.grid.resolution == 9
    assert manifest.cell_count == 3
    [indicator] = manifest.indicators
    assert indicator.id == "service-level"
    assert indicator.column == "service_level"
    assert indicator.curve is not None and indicator.curve.shape == "lookup"
    assert indicator.datasets == ["tfl-ptal"]
    assert indicator.evidence_type == "direct"


def test_the_manifest_carries_the_datasets_licences_and_attribution(catalogue, tmp_path):
    bundle = build(catalogue, tmp_path)
    manifest = Manifest.model_validate_json((bundle / "manifest.json").read_text(encoding="utf-8"))
    ids = {d.id for d in manifest.datasets}
    assert {"tfl-ptal", "ons-region-boundaries"} <= ids
    ptal = next(d for d in manifest.datasets if d.id == "tfl-ptal")
    assert ptal.licence == "OGL-UK-2.0" and "Transport for London" in ptal.attribution


def test_the_factor_tree_in_the_manifest_leads_to_each_indicator(catalogue, tmp_path):
    bundle = build(catalogue, tmp_path)
    manifest = Manifest.model_validate_json((bundle / "manifest.json").read_text(encoding="utf-8"))
    [top] = manifest.factors
    assert top.id == "transport" and top.default_weight == 3
    path = [top.id]
    node = top
    while node.children:
        [node] = node.children
        path.append(node.id)
    assert path[-1] == "service-level" and node.indicator == "service-level"


def test_the_same_input_gives_the_same_bytes(catalogue, tmp_path):
    first = build(catalogue, tmp_path / "a")
    second = build(catalogue, tmp_path / "b")
    assert first.name == second.name
    for name in ("manifest.json", "cells.parquet"):
        assert (first / name).read_bytes() == (second / name).read_bytes()


def test_a_change_to_the_data_changes_the_version(catalogue, tmp_path):
    one = build(catalogue, tmp_path)
    other = build(catalogue, tmp_path, bands=("6b", "3", None))
    assert one.name != other.name
    assert len(one.name) == 12 and int(one.name, 16) >= 0


def test_a_bundle_says_when_it_was_not_built_it_does_not_say_when(catalogue, tmp_path):
    text = (build(catalogue, tmp_path) / "manifest.json").read_text(encoding="utf-8")
    assert "built_at" not in text and "2026" not in json.loads(text).get("version", "")


def test_the_latest_version_is_recorded(catalogue, tmp_path):
    bundle = build(catalogue, tmp_path)
    latest = json.loads((tmp_path / "london" / "latest.json").read_text(encoding="utf-8"))
    assert latest == {"version": bundle.name}


def test_a_bundle_can_be_written_without_being_published(catalogue, tmp_path):
    bundle = write_bundle(
        catalogue,
        region_id="london",
        cells=CELLS,
        columns={"service-level": ["6b", "2", None]},
        out_dir=tmp_path,
        publish=False,
    )
    assert (bundle / "cells.parquet").exists()
    assert not (tmp_path / "london" / "latest.json").exists()


def test_publishing_records_the_version_it_replaced(catalogue, tmp_path):
    one = build(catalogue, tmp_path)
    other = build(catalogue, tmp_path, bands=("6b", "3", None))
    latest = json.loads((tmp_path / "london" / "latest.json").read_text(encoding="utf-8"))
    assert latest == {"version": other.name, "previous": one.name}


def test_publishing_the_same_version_again_keeps_what_it_replaced(catalogue, tmp_path):
    one = build(catalogue, tmp_path)
    other = build(catalogue, tmp_path, bands=("6b", "3", None))
    again = build(catalogue, tmp_path, bands=("6b", "3", None))
    assert again.name == other.name
    latest = json.loads((tmp_path / "london" / "latest.json").read_text(encoding="utf-8"))
    assert latest == {"version": other.name, "previous": one.name}


def test_a_written_bundle_is_published_later_by_its_version(catalogue, tmp_path):
    one = build(catalogue, tmp_path)
    other = write_bundle(
        catalogue,
        region_id="london",
        cells=CELLS,
        columns={"service-level": ["6b", "3", None]},
        out_dir=tmp_path,
        publish=False,
    )
    publish_latest(tmp_path / "london", other.name)
    latest = json.loads((tmp_path / "london" / "latest.json").read_text(encoding="utf-8"))
    assert latest == {"version": other.name, "previous": one.name}


def test_nothing_is_replaced_before_anything_is_published(catalogue, tmp_path):
    bundle = write_bundle(
        catalogue,
        region_id="london",
        cells=CELLS,
        columns={"service-level": ["6b", "2", None]},
        out_dir=tmp_path,
        publish=False,
    )
    assert previous_version(tmp_path / "london", bundle.name) is None
    assert previous_version(tmp_path / "nowhere", bundle.name) is None


def test_publishing_a_new_version_replaces_the_latest_one(catalogue, tmp_path):
    one = build(catalogue, tmp_path)
    assert previous_version(tmp_path / "london", "0123456789ab") == one.name


def test_the_latest_version_replaced_the_one_before_it(catalogue, tmp_path):
    one = build(catalogue, tmp_path)
    other = build(catalogue, tmp_path, bands=("6b", "3", None))
    assert previous_version(tmp_path / "london", other.name) == one.name
    assert previous_version(tmp_path / "london", one.name) == other.name


def test_the_published_version_is_the_one_latest_names(catalogue, tmp_path):
    region = tmp_path / "london"
    assert published_version(region) is None
    one = build(catalogue, tmp_path)
    assert published_version(region) == one.name


@pytest.mark.parametrize("text", ["", "{", "[]", '{"previous": "x"}', '{"version": 3}', "null"])
def test_a_pointer_that_cannot_be_read_names_nothing(catalogue, tmp_path, text):
    one = build(catalogue, tmp_path)
    (tmp_path / "london" / "latest.json").write_text(text, encoding="utf-8")
    assert published_version(tmp_path / "london") is None
    assert previous_version(tmp_path / "london", one.name) is None
    publish_latest(tmp_path / "london", one.name)  # and publishing replaces it
    assert published_version(tmp_path / "london") == one.name


def test_the_first_version_published_replaced_nothing(catalogue, tmp_path):
    one = build(catalogue, tmp_path)
    assert previous_version(tmp_path / "london", one.name) is None


def test_only_a_written_version_can_be_published(catalogue, tmp_path):
    build(catalogue, tmp_path)
    with pytest.raises(ValueError, match="no bundle"):
        publish_latest(tmp_path / "london", "0123456789ab")


def test_cells_must_be_sorted_and_unique(catalogue, tmp_path):
    with pytest.raises(ValueError, match="sorted"):
        write_bundle(
            catalogue,
            region_id="london",
            cells=["b", "a"],
            columns={"service-level": ["1a", "1b"]},
            out_dir=tmp_path,
        )


def test_a_column_needs_a_value_for_every_cell(catalogue, tmp_path):
    with pytest.raises(ValueError, match="3 cells"):
        write_bundle(
            catalogue,
            region_id="london",
            cells=CELLS,
            columns={"service-level": ["1a"]},
            out_dir=tmp_path,
        )


def test_an_indicator_the_catalogue_does_not_have_is_an_error(catalogue, tmp_path):
    with pytest.raises(KeyError):
        write_bundle(
            catalogue,
            region_id="london",
            cells=CELLS,
            columns={"nope": [1, 2, 3]},
            out_dir=tmp_path,
        )


def choices():
    return {
        "faith": [
            Choice("hindu", "Hindu", "Religion", [4.0, None, 12.0]),
            Choice("sikh", "Sikh", "Religion", [9.0, 9.0, None]),
        ]
    }


def build_with_choices(catalogue, tmp_path):
    return write_bundle(
        catalogue,
        region_id="london",
        cells=CELLS,
        columns={"service-level": ["6b", "2", None]},
        choices=choices(),
        out_dir=tmp_path,
    )


def test_each_option_of_a_choice_has_a_column_named_by_the_indicator_and_the_option(
    catalogue, tmp_path
):
    bundle = build_with_choices(catalogue, tmp_path)
    table = pq.read_table(bundle / "cells.parquet")
    assert table.column_names == ["cell", "service_level", "faith__hindu", "faith__sikh"]
    assert table["faith__hindu"].to_pylist() == [4.0, None, 12.0]


def test_the_manifest_lists_the_options_of_a_choice_indicator(catalogue, tmp_path):
    bundle = build_with_choices(catalogue, tmp_path)
    manifest = Manifest.model_validate_json((bundle / "manifest.json").read_text(encoding="utf-8"))
    faith = next(i for i in manifest.indicators if i.id == "faith")
    assert faith.preference_type == "user-choice"
    assert faith.column == "faith"
    assert faith.options is not None
    assert [(o.id, o.name, o.group, o.column) for o in faith.options] == [
        ("hindu", "Hindu", "Religion", "faith__hindu"),
        ("sikh", "Sikh", "Religion", "faith__sikh"),
    ]
    plain = next(i for i in manifest.indicators if i.id == "service-level")
    assert plain.options is None


def test_a_choice_enters_the_factor_tree_like_any_other_indicator(catalogue, tmp_path):
    bundle = build_with_choices(catalogue, tmp_path)
    manifest = Manifest.model_validate_json((bundle / "manifest.json").read_text(encoding="utf-8"))
    ids: list[str] = []

    def walk(nodes):
        for node in nodes:
            ids.append(node.id)
            walk(node.children or [])

    walk(manifest.factors)
    assert "faith" in ids and "community-and-people" in ids


def test_an_indicator_cannot_be_both_plain_and_a_choice(catalogue, tmp_path):
    with pytest.raises(ValueError, match="faith"):
        write_bundle(
            catalogue,
            region_id="london",
            cells=CELLS,
            columns={"faith": [1.0, 2.0, 3.0]},
            choices=choices(),
            out_dir=tmp_path,
        )


def test_an_option_needs_a_value_for_every_cell(catalogue, tmp_path):
    with pytest.raises(ValueError, match="hindu"):
        write_bundle(
            catalogue,
            region_id="london",
            cells=CELLS,
            columns={},
            choices={"faith": [Choice("hindu", "Hindu", "Religion", [1.0])]},
            out_dir=tmp_path,
        )


def neighbourhoods():
    return Neighbourhoods(
        listing=[("Soho", "Westminster"), ("Fitzrovia", "Camden")],
        of_cell=[0, None, 1],
        datasets=["hoc-msoa-names", "ons-msoa-boundaries"],
    )


def test_the_neighbourhood_of_each_cell_is_a_column_that_points_into_the_manifests_list(
    catalogue, tmp_path
):
    bundle = write_bundle(
        catalogue,
        region_id="london",
        cells=CELLS,
        columns={"service-level": ["6b", "2", None]},
        neighbourhoods=neighbourhoods(),
        out_dir=tmp_path,
    )
    table = pq.read_table(bundle / "cells.parquet")
    assert table.column_names == ["cell", "neighbourhood", "service_level"]
    assert table["neighbourhood"].to_pylist() == [0, None, 1]
    manifest = Manifest.model_validate_json((bundle / "manifest.json").read_text(encoding="utf-8"))
    assert manifest.neighbourhoods is not None
    assert [(n.name, n.area) for n in manifest.neighbourhoods] == [
        ("Soho", "Westminster"),
        ("Fitzrovia", "Camden"),
    ]


def test_the_datasets_of_the_names_are_credited(catalogue, tmp_path):
    bundle = write_bundle(
        catalogue,
        region_id="london",
        cells=CELLS,
        columns={"service-level": ["6b", "2", None]},
        neighbourhoods=neighbourhoods(),
        out_dir=tmp_path,
    )
    manifest = Manifest.model_validate_json((bundle / "manifest.json").read_text(encoding="utf-8"))
    credited = {d.id for d in manifest.datasets}
    assert {"hoc-msoa-names", "ons-msoa-boundaries", "tfl-ptal"} <= credited


def test_a_bundle_without_neighbourhoods_has_no_such_column_or_list(catalogue, tmp_path):
    bundle = build(catalogue, tmp_path)
    assert "neighbourhood" not in pq.read_table(bundle / "cells.parquet").column_names
    assert "neighbourhoods" not in json.loads(
        (bundle / "manifest.json").read_text(encoding="utf-8")
    )


def test_every_cell_needs_a_neighbourhood_entry(catalogue, tmp_path):
    with pytest.raises(ValueError, match="neighbourhood"):
        write_bundle(
            catalogue,
            region_id="london",
            cells=CELLS,
            columns={"service-level": ["6b", "2", None]},
            neighbourhoods=Neighbourhoods(
                listing=[("Soho", "Westminster")], of_cell=[0], datasets=[]
            ),
            out_dir=tmp_path,
        )


def homes():
    return Homes(of_cell=[250, 0, 3], minimum=10, datasets=["epc-domestic"])


def test_the_homes_of_each_cell_are_a_column_and_the_manifest_gives_the_minimum(
    catalogue, tmp_path
):
    bundle = write_bundle(
        catalogue,
        region_id="london",
        cells=CELLS,
        columns={"service-level": ["6b", "2", None]},
        homes=homes(),
        out_dir=tmp_path,
    )
    table = pq.read_table(bundle / "cells.parquet")
    assert table.column_names == ["cell", "homes", "service_level"]
    assert table["homes"].to_pylist() == [250, 0, 3]
    manifest = Manifest.model_validate_json((bundle / "manifest.json").read_text(encoding="utf-8"))
    assert manifest.homes is not None
    assert (manifest.homes.column, manifest.homes.minimum) == ("homes", 10)
    assert "epc-domestic" in {d.id for d in manifest.datasets}


def test_a_bundle_without_homes_has_no_such_column_or_entry(catalogue, tmp_path):
    bundle = build(catalogue, tmp_path)
    assert "homes" not in pq.read_table(bundle / "cells.parquet").column_names
    assert "homes" not in json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))


def test_every_cell_needs_a_count_of_homes(catalogue, tmp_path):
    with pytest.raises(ValueError, match="homes"):
        write_bundle(
            catalogue,
            region_id="london",
            cells=CELLS,
            columns={"service-level": ["6b", "2", None]},
            homes=Homes(of_cell=[1, 2], minimum=10, datasets=[]),
            out_dir=tmp_path,
        )


def _ids(factors):
    for f in factors:
        yield f["id"]
        yield from _ids(f.get("children") or [])


def test_the_manifest_carries_the_presets_cut_to_its_factor_tree(catalogue, tmp_path):
    bundle = build(catalogue, tmp_path)
    manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    presets = {p["id"]: p for p in manifest["presets"]}
    assert sorted(presets) == sorted(catalogue.presets)
    tree = set(_ids(manifest["factors"]))
    indicators = {i["id"] for i in manifest["indicators"]}
    for preset in presets.values():
        assert preset["name"] and preset["description"]
        assert set(preset.get("weights", {})) <= tree
        assert set(preset.get("flipped", [])) <= indicators
    # the retiree's weight on Transport is kept; its nightlife, not in this bundle, is not
    assert presets["retiree"]["weights"]["transport"] == 4
    assert "flipped" not in presets["retiree"]


def test_a_manifest_limit_needs_exactly_one_bound():
    from pydantic import ValidationError

    from atlas.publish.manifest import ManifestLimit

    with pytest.raises(ValidationError):
        ManifestLimit.model_validate({"indicator": "x"})
    with pytest.raises(ValidationError):
        ManifestLimit.model_validate({"indicator": "x", "max": 1, "min": 0})
    assert ManifestLimit.model_validate({"indicator": "x", "in": ["a"]}).in_ == ["a"]


def test_a_presets_limit_is_written_as_the_web_app_reads_it():
    from atlas.catalogue.models import Limit, Preset
    from atlas.publish.bundle import manifest_presets

    preset = Preset(
        id="p",
        name="P",
        description="A preset.",
        weights={"transport": 5, "gone": 2},
        flipped=["density"],
        limits=[
            Limit.model_validate({"indicator": "service-level", "in": ["6a", "6b"]}),
            Limit(indicator="council-tax", max=2000),
            Limit(indicator="density", min=10),
        ],
    )
    [out] = manifest_presets(
        {"p": preset}, tree={"transport", "service-level"}, indicators={"service-level"}
    )
    dumped = out.model_dump(mode="json", exclude_none=True, by_alias=True)
    assert dumped == {
        "id": "p",
        "name": "P",
        "description": "A preset.",
        "weights": {"transport": 5},
        "limits": [{"indicator": "service-level", "in": ["6a", "6b"]}],
    }


def _travel(minute=7):
    import numpy as np

    from atlas.publish.bundle import Travel

    return Travel(
        stations=[("940GZZLUBXN", 51.4627, -0.1145), ("940GZZLUSKW", 51.4721, -0.1230)],
        cell_stations=[(0, 0, 3.25), (0, 1, 12.0), (2, 1, 5.5)],
        matrix=np.array([[0, minute], [minute + 1, 0]], dtype=np.uint16),
        postcodes=[("SW98HE", 51.4627, -0.1145), ("SW21AA", 51.4612, -0.1156)],
    )


def build_with_travel(catalogue, tmp_path, travel):
    return write_bundle(
        catalogue,
        region_id="london",
        cells=CELLS,
        columns={"service-level": ["6b", "2", None]},
        travel=travel,
        out_dir=tmp_path,
    )


def test_a_bundle_can_carry_the_travel_files_that_the_manifest_names(catalogue, tmp_path):
    bundle = build_with_travel(catalogue, tmp_path, _travel())
    assert sorted(p.name for p in bundle.iterdir()) == [
        "cell-stations.parquet",
        "cells.parquet",
        "manifest.json",
        "postcodes.parquet",
        "station-matrix.parquet",
        "stations.parquet",
    ]
    manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    travel = manifest["travel"]
    assert travel["indicator"] == "travel-time-to-places"
    assert travel["stations"] == "stations.parquet"
    assert travel["cell_stations"] == "cell-stations.parquet"
    assert travel["matrix"] == "station-matrix.parquet"
    assert travel["station_count"] == 2
    assert travel["unreachable"] == 65535
    stations = pq.read_table(bundle / "stations.parquet").to_pydict()
    assert stations["stop"] == ["940GZZLUBXN", "940GZZLUSKW"]
    assert "name" not in stations  # none given
    links = pq.read_table(bundle / "cell-stations.parquet").to_pydict()
    assert links == {"cell": [0, 0, 2], "station": [0, 1, 1], "minutes": [3.25, 12.0, 5.5]}
    matrix = pq.read_table(bundle / "station-matrix.parquet").to_pydict()
    assert matrix["minutes"] == [0, 7, 8, 0]  # row by row: from each station to each
    assert travel["postcodes"] == "postcodes.parquet"
    postcodes = pq.read_table(bundle / "postcodes.parquet").to_pydict()
    assert postcodes["postcode"] == ["SW21AA", "SW98HE"]  # sorted, for the lookup
    assert postcodes["lat"] == pytest.approx([51.4612, 51.4627], abs=1e-5)


def test_the_travel_files_can_name_the_stations(catalogue, tmp_path):
    named = dataclasses.replace(_travel(), station_names=["Brixton", "Stockwell"])
    bundle = build_with_travel(catalogue, tmp_path / "a", named)
    stations = pq.read_table(bundle / "stations.parquet").to_pydict()
    assert stations["name"] == ["Brixton", "Stockwell"]
    with pytest.raises(ValueError, match="1 names do not fit 2 stations"):
        build_with_travel(
            catalogue, tmp_path / "b", dataclasses.replace(_travel(), station_names=["Brixton"])
        )


def test_the_travel_files_are_part_of_the_version(catalogue, tmp_path):
    a = build_with_travel(catalogue, tmp_path / "a", _travel(7))
    b = build_with_travel(catalogue, tmp_path / "b", _travel(7))
    c = build_with_travel(catalogue, tmp_path / "c", _travel(9))
    assert a.name == b.name
    assert a.name != c.name


def test_the_travel_files_must_fit_the_cells_and_stations(catalogue, tmp_path):
    import numpy as np

    from atlas.publish.bundle import Travel

    stations = [("a", 51.0, 0.0)]
    with pytest.raises(ValueError, match="square"):
        build_with_travel(
            catalogue,
            tmp_path,
            Travel(stations, [], np.zeros((2, 2), dtype=np.uint16)),
        )
    with pytest.raises(ValueError, match="cell"):
        build_with_travel(
            catalogue,
            tmp_path,
            Travel(stations, [(9, 0, 1.0)], np.zeros((1, 1), dtype=np.uint16)),
        )
    with pytest.raises(ValueError, match="station"):
        build_with_travel(
            catalogue,
            tmp_path,
            Travel(stations, [(0, 3, 1.0)], np.zeros((1, 1), dtype=np.uint16)),
        )
    with pytest.raises(ValueError, match="order of the cells"):
        build_with_travel(
            catalogue,
            tmp_path,
            Travel(stations, [(2, 0, 1.0), (0, 0, 1.0)], np.zeros((1, 1), dtype=np.uint16)),
        )


# --- region ramps (D25) ---

FOUR_CELLS = ["891fa5a0003ffff", "891fa5a0007ffff", "891fa5a000bffff", "891fa5a000fffff"]


def test_the_manifest_is_in_format_2_since_the_percentile_went(catalogue, tmp_path):
    # D25: no percentile curve, and an option of a choice may carry its own curve.
    manifest = json.loads(
        (build(catalogue, tmp_path) / "manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["format_version"] == 2


def test_a_region_ramp_is_written_as_a_ramp_with_the_regions_ends(catalogue, tmp_path):
    # The fourth cell has too few homes to count, so its rent sets no end.
    bundle = write_bundle(
        catalogue,
        region_id="london",
        cells=FOUR_CELLS,
        columns={"renting-cost": [1540.0, 3739.0, 2000.0, 9999.0]},
        homes=Homes(of_cell=[100, 100, 100, 3], minimum=10, datasets=[]),
        out_dir=tmp_path,
    )
    manifest = Manifest.model_validate_json((bundle / "manifest.json").read_text(encoding="utf-8"))
    [rent] = manifest.indicators
    assert rent.curve is not None and rent.curve.shape == "ramp"
    assert (rent.curve.t0, rent.curve.t1, rent.curve.log, rent.curve.from_region) == (
        3739,
        1540,
        True,
        True,
    )


def test_a_region_ramp_with_one_value_has_no_curve(catalogue, tmp_path):
    bundle = write_bundle(
        catalogue,
        region_id="london",
        cells=CELLS,
        columns={"renting-cost": [2000.0, 2000.0, None]},
        out_dir=tmp_path,
    )
    manifest = Manifest.model_validate_json((bundle / "manifest.json").read_text(encoding="utf-8"))
    [rent] = manifest.indicators
    assert rent.curve is None


def test_each_option_of_a_region_ramp_choice_has_its_own_ends(catalogue, tmp_path):
    bundle = write_bundle(
        catalogue,
        region_id="london",
        cells=CELLS,
        columns={},
        choices={
            "your-community": [
                Choice("polish", "Polish", None, [0.0, 2.0, 10.0]),
                Choice("irish", "Irish", None, [1.0, 3.0, 4.0]),
            ]
        },
        out_dir=tmp_path,
    )
    manifest = Manifest.model_validate_json((bundle / "manifest.json").read_text(encoding="utf-8"))
    [community] = manifest.indicators
    assert community.curve is None
    assert community.options is not None
    ends = {
        o.id: (o.curve.t0, o.curve.t1)
        for o in community.options
        if o.curve is not None and o.curve.shape == "ramp"
    }
    assert ends == {"polish": (0, 10), "irish": (1, 4)}


def test_a_fixed_curve_is_written_as_the_catalogue_gives_it(catalogue, tmp_path):
    bundle = build_with_choices(catalogue, tmp_path)
    manifest = Manifest.model_validate_json((bundle / "manifest.json").read_text(encoding="utf-8"))
    faith = next(i for i in manifest.indicators if i.id == "faith")
    assert faith.curve is not None and faith.curve.shape == "ramp"
    assert faith.curve.from_region is None
    assert faith.options is not None and all(o.curve is None for o in faith.options)


def test_a_choice_with_a_fixed_curve_is_written_with_homes_too(catalogue, tmp_path):
    bundle = write_bundle(
        catalogue,
        region_id="london",
        cells=CELLS,
        columns={"service-level": ["6b", "2", None]},
        choices=choices(),
        homes=homes(),
        out_dir=tmp_path,
    )
    manifest = Manifest.model_validate_json((bundle / "manifest.json").read_text(encoding="utf-8"))
    faith = next(i for i in manifest.indicators if i.id == "faith")
    assert faith.curve is not None and faith.curve.shape == "ramp"


# --- the start: a few essentials (D14) ---


def _factors_by_id(manifest):
    out = {}

    def walk(nodes):
        for node in nodes:
            out[node.id] = node
            walk(node.children or [])

    walk(manifest.factors)
    return out


def test_only_the_essentials_count_at_the_start(catalogue, tmp_path):
    bundle = write_bundle(
        catalogue,
        region_id="london",
        cells=CELLS,
        columns={
            "renting-cost": [1540.0, 3739.0, 2000.0],
            "buying-cost": [5000.0, 9000.0, 7000.0],
            "burglary": [3.0, 9.0, 5.0],
            "cafes": [1.0, 30.0, 5.0],
        },
        out_dir=tmp_path,
    )
    manifest = Manifest.model_validate_json((bundle / "manifest.json").read_text(encoding="utf-8"))
    nodes = _factors_by_id(manifest)
    # Renting cost is an essential, so Housing and cost counts, with only it inside.
    assert nodes["renting-cost"].starts_counted is True
    # It starts heavier than its default, as safety does, so that the essentials move the score
    # about as much as each other.
    assert (nodes["housing-and-cost"].default_weight, nodes["housing-and-cost"].start_weight) == (
        3,
        4,
    )
    assert nodes["renting-cost"].start_weight is None
    assert nodes["buying-cost"].start_weight == 0
    # Safety is an essential as a whole: everything in it counts.
    assert nodes["safety"].starts_counted is True
    assert (nodes["safety"].default_weight, nodes["safety"].start_weight) == (3, 5)
    assert nodes["burglary"].start_weight is None
    # Without its rent, Housing and cost holds no essential: its start weight does not count it.
    without_rent = write_bundle(
        catalogue,
        region_id="london",
        cells=CELLS,
        columns={"buying-cost": [5000.0, 9000.0, 7000.0], "burglary": [3.0, 9.0, 5.0]},
        out_dir=tmp_path / "without-rent",
    )
    text = (without_rent / "manifest.json").read_text(encoding="utf-8")
    assert _factors_by_id(Manifest.model_validate_json(text))["housing-and-cost"].start_weight == 0
    # Daily amenities holds no essential in this bundle (no groceries), so it starts at 0, and
    # what is inside it keeps its own weight for when the user counts it.
    assert nodes["daily-amenities"].start_weight == 0
    assert nodes["cafes"].start_weight is None


def test_a_bundle_with_no_essential_counts_everything_at_the_start(catalogue, tmp_path):
    manifest = Manifest.model_validate_json(
        (build(catalogue, tmp_path) / "manifest.json").read_text(encoding="utf-8")
    )
    assert all(n.start_weight is None for n in _factors_by_id(manifest).values())


def with_known_places(catalogue, places):
    london = catalogue.regions["london"].model_copy(update={"known_places": places})
    return dataclasses.replace(catalogue, regions={**catalogue.regions, "london": london})


def test_the_manifest_names_the_known_places_in_the_bundle_by_their_hex_cells(catalogue, tmp_path):
    lat, lng = h3.cell_to_latlng(CELLS[1])
    places = [
        KnownPlace(name="Here", lat=lat, lng=lng, area="Westminster"),
        KnownPlace(name="Far away", lat=51.5, lng=-0.1, area="Lambeth"),  # not among the cells
    ]
    bundle = build(with_known_places(catalogue, places), tmp_path)
    manifest = Manifest.model_validate_json((bundle / "manifest.json").read_text(encoding="utf-8"))
    assert manifest.known_places is not None
    assert [(p.name, p.cell) for p in manifest.known_places] == [("Here", CELLS[1])]


def test_a_bundle_with_none_of_the_known_places_has_no_list(catalogue, tmp_path):
    places = [KnownPlace(name="Far away", lat=51.5, lng=-0.1, area="Lambeth")]
    bundle = build(with_known_places(catalogue, places), tmp_path)
    manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    assert "known_places" not in manifest


# --- the planned sites ---


def _planned(left=340):
    from atlas.publish.listings import PlannedSite, PlannedSites

    return PlannedSites(
        sites=[
            PlannedSite(
                name="Gas Works",
                borough="Camden",
                ref="24/0001/FUL",
                stage="building",
                lat=51.5,
                lng=-0.1,
                homes=900,
                left=left,
                rooms=0,
                rooms_left=0,
                counted=float(left),
                floorspace=None,
                storeys=12,
                since="2024-06",
            )
        ],
        dataset="gla-planning-schemes",
        also_from=("epc-domestic",),
        radius=500.0,
        as_of="2026-12-23",
        old_records={"Bromley": "2025-07"},
    )


def build_with(catalogue, tmp_path, listing):
    return write_bundle(
        catalogue,
        region_id="london",
        cells=CELLS,
        columns={"service-level": ["6b", "2", None]},
        listings=[listing] if listing else [],
        out_dir=tmp_path,
    )


def test_a_bundle_can_carry_the_planned_sites_that_the_manifest_names(catalogue, tmp_path):
    bundle = build_with(catalogue, tmp_path, _planned())
    manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["planned_sites"] == {
        "file": "planned-sites.parquet",
        "dataset": "gla-planning-schemes",
        "radius": 500.0,
        "as_of": "2026-12-23",
        "old_records": {"Bromley": "2025-07"},
    }
    assert {"gla-planning-schemes", "epc-domestic"} <= {d["id"] for d in manifest["datasets"]}
    (site,) = pq.read_table(bundle / "planned-sites.parquet").to_pylist()
    assert site["name"] == "Gas Works" and site["left"] == 340 and site["floorspace"] is None
    # Nothing that the spec keeps out of a bundle: no description, applicant or polygon.
    assert not {"description", "applicant", "polygon"} & set(site)


def test_a_bundle_without_planned_sites_has_no_file_and_names_none(catalogue, tmp_path):
    bundle = build_with(catalogue, tmp_path, None)
    assert not (bundle / "planned-sites.parquet").exists()
    manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    assert manifest.get("planned_sites") is None


def test_the_planned_sites_are_part_of_the_version(catalogue, tmp_path):
    a = build_with(catalogue, tmp_path / "a", _planned())
    b = build_with(catalogue, tmp_path / "b", _planned())
    c = build_with(catalogue, tmp_path / "c", _planned(left=339))
    assert a.name == b.name
    assert a.name != c.name


# --- the nearest schools ---


def _schools(nearest=((0, 1, 4.2), (0, 0, 9.8), (2, 0, 3.0))):
    from atlas.publish.listings import School, Schools

    about = {"phase": "primary", "low_age": 3, "high_age": 11, "sex": None, "faith": None}
    years = {"years": ("2023/24", "2025/26"), "latest": 80.0, "since": None}
    years |= {"closes": None, "walk_estimated": False}
    return Schools(
        schools=[
            School(urn=101, name="Park", selective=False, result=71.3, **about, **years),
            School(urn=102, name="Hill", selective=False, result=65.0, **about, **years),
        ],
        nearest=nearest,
        factors={"primary": "primary-education"},
        datasets=("dfe-gias", "dfe-ks2-performance"),
    )


def test_a_bundle_can_carry_the_nearest_schools_that_the_manifest_names(catalogue, tmp_path):
    bundle = build_with(catalogue, tmp_path, _schools())
    manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["schools"] == {
        "file": "schools.parquet",
        "nearest": "cell-schools.parquet",
        "factors": {"primary": "primary-education"},
    }
    assert {"dfe-gias", "dfe-ks2-performance"} <= {d["id"] for d in manifest["datasets"]}
    schools = pq.read_table(bundle / "schools.parquet")
    names = schools.column("name").to_pylist()
    assert schools.column("years").to_pylist() == [["2023/24", "2025/26"]] * 2
    links = pq.read_table(bundle / "cell-schools.parquet").to_pylist()
    assert [(k["cell"], names[k["school"]], k["minutes"]) for k in links] == [
        (0, "Hill", 4),
        (0, "Park", 10),
        (2, "Park", 3),
    ]


@pytest.mark.parametrize(
    ("nearest", "wrong"),
    [
        ([(3, 0, 1.0)], "cell 3"),
        ([(0, 2, 1.0)], "school 2"),
        ([(1, 0, 1.0), (0, 0, 1.0)], "order of the cells"),
        ([(0, 0, 9.0), (0, 1, 1.0)], "nearest first"),
    ],
)
def test_schools_that_do_not_fit_the_cells_are_refused(catalogue, tmp_path, nearest, wrong):
    with pytest.raises(ValueError, match=wrong):
        build_with(catalogue, tmp_path, _schools(nearest))
