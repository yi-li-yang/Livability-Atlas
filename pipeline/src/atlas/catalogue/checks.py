"""Catalogue rules that span several records.

models.py checks each factor and dataset alone. This module checks what only
shows across them: unique ids, scales inherited down the tree, weight reasons,
and the dataset ids that measured indicators name. Each check returns a list
of problems, each naming the factor or dataset it concerns.
"""

from collections.abc import Sequence

from atlas.catalogue.models import SCALES, DatasetsFile, Factor, FactorsFile, Preset, Region

# 3 is the engineering default. A top-level factor always gives its reason (D14),
# and any other default weight must give its reason too.
DEFAULT_WEIGHT = 3


def check_datasets(datasets: DatasetsFile) -> list[str]:
    problems: list[str] = []
    seen: set[str] = set()
    for dataset in datasets.datasets:
        if dataset.id in seen:
            problems.append(f"dataset {dataset.id}: this id is used more than once.")
        seen.add(dataset.id)
    return problems


def check_region(region: Region, datasets: DatasetsFile) -> list[str]:
    known = {dataset.id for dataset in datasets.datasets}
    if region.boundary.dataset not in known:
        return [f"{region.id}: datasets.yaml has no dataset {region.boundary.dataset}."]
    return []


def check_factors(factors: FactorsFile, datasets: DatasetsFile) -> list[str]:
    known = {dataset.id: dataset for dataset in datasets.datasets}
    problems: list[str] = []
    seen: set[str] = set()

    def walk(node: Factor, parent_scales: Sequence[str] | None) -> None:
        top_level = parent_scales is None
        if node.id in seen:
            problems.append(f"{node.id}: this id is used more than once.")
        seen.add(node.id)

        if top_level and node.weight_reason is None:
            problems.append(f"{node.id}: a top-level factor needs a weight_reason (D14).")
        elif node.default_weight != DEFAULT_WEIGHT and node.weight_reason is None:
            problems.append(
                f"{node.id}: a default_weight other than {DEFAULT_WEIGHT} needs a weight_reason."
            )
        if node.start_weight is not None:
            if not _holds_essential(node):
                problems.append(
                    f"{node.id}: it has a start_weight, but it neither is one of the essentials "
                    "that count at the start nor holds one (D14)."
                )
            elif node.start_weight == 0:
                problems.append(
                    f"{node.id}: it counts at the start, so its start_weight cannot be 0 (D14)."
                )
            if node.weight_reason is None:
                problems.append(f"{node.id}: a start_weight needs a weight_reason.")

        scales: Sequence[str] = parent_scales or SCALES
        if node.scales is None:
            if top_level:
                problems.append(f"{node.id}: a top-level factor must list its scales.")
        elif parent_scales is not None and not set(node.scales) <= set(parent_scales):
            problems.append(f"{node.id}: it lists a scale that its parent does not have.")
        else:
            scales = node.scales

        if node.children is not None:
            for child in node.children:
                walk(child, scales)
            return

        listed = node.datasets or []
        for index, dataset_id in enumerate(listed):
            if dataset_id in listed[:index]:
                problems.append(f"{node.id}: dataset {dataset_id} is listed twice.")
            elif dataset_id not in known:
                problems.append(f"{node.id}: datasets.yaml has no dataset {dataset_id}.")
            elif node.evidence_type == "ranking" and known[dataset_id].credibility is None:
                problems.append(
                    f"{node.id}: evidence type ranking needs a credibility rating "
                    f"on dataset {dataset_id}."
                )

    for factor in factors.factors:
        walk(factor, None)
    return problems


def _path_to(nodes: list[Factor], factor_id: str) -> list[Factor]:
    """The factors from the top down to the one with this id, or none."""
    for node in nodes:
        if node.id == factor_id:
            return [node]
        inside = _path_to(node.children or [], factor_id)
        if inside:
            return [node, *inside]
    return []


def _holds_essential(node: Factor) -> bool:
    return bool(node.starts_counted) or any(_holds_essential(c) for c in node.children or [])


def _start_weight(node: Factor, path: list[Factor]) -> int:
    """A factor's weight at the start (D14), on its path from the top: its own start weight where
    the catalogue gives one; its default where it holds an essential or is inside one, or where
    its parent starts at 0 (inside a branch that starts at 0, each factor keeps its default); 0 at
    the top of a branch that holds no essential."""
    if node.start_weight is not None:
        return node.start_weight
    position = path.index(node)
    above = path[:position]
    if any(f.starts_counted for f in above) or _holds_essential(node):
        return node.default_weight
    if position > 0 and not _holds_essential(above[-1]):
        return node.default_weight
    return 0


def check_preset(preset: Preset, factors: FactorsFile) -> list[str]:
    """The ids a preset names must be in the factor tree. A flipped indicator must let the user
    choose its direction, and a limit must be on a measured indicator that is built."""
    every: dict[str, Factor] = {}

    def collect(node: Factor) -> None:
        every[node.id] = node
        for child in node.children or []:
            collect(child)

    for factor in factors.factors:
        collect(factor)
    problems: list[str] = []
    for factor_id in preset.weights:
        if factor_id not in every:
            problems.append(f"{preset.id}: the weight names {factor_id}, which is not a factor.")
    for indicator in preset.flipped:
        node = every.get(indicator)
        if node is None:
            problems.append(f"{preset.id}: {indicator} is not a factor, so it cannot be flipped.")
        elif node.preference_type != "user-direction":
            problems.append(
                f"{preset.id}: {indicator} is not an indicator whose direction the user chooses, "
                "so it cannot be flipped."
            )
        elif any(_holds_essential(f) for f in factors.factors):
            # With no essential in the catalogue, everything counts at the start.
            path = _path_to(factors.factors, indicator)
            off = [f.id for f in path if preset.weights.get(f.id, _start_weight(f, path)) == 0]
            if off:
                problems.append(
                    f"{preset.id}: the flip of {indicator} counts for nothing, because "
                    f"{off[0]} is at weight 0 (D14): give it a weight."
                )
    for limit in preset.limits:
        node = every.get(limit.indicator)
        if node is None:
            problems.append(
                f"{preset.id}: the limit names {limit.indicator}, which is not a factor."
            )
        elif node.children is not None:
            problems.append(
                f"{preset.id}: the limit names {limit.indicator}, "
                "which is not a measured indicator."
            )
        elif node.status != "built":
            problems.append(
                f"{preset.id}: the limit names {limit.indicator}, which is not built "
                f"(its status is {node.status})."
            )
    return problems
