from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np
from pyanp.limitmatrix import (
    calculus,
    hiearhcy_formula,
    limit_newhierarchy,
    limit_sinks,
    normalize,
    priority_from_limit,
)

from smanp.model.decision import (
    COMBINE_AVERAGE_THEN_LIMIT,
    COMBINE_LIMIT_THEN_AVERAGE,
    LIMIT_CALCULUS,
    LIMIT_HIERARCHY,
    LIMIT_NEW_HIERARCHY,
    LIMIT_SINKS,
    Synthesizer,
)
from smanp.model.network import Network, Node

LocalPriorityFn = Callable[[str, str | None], dict[str, float]]

LIMIT_METHOD_LABELS: dict[str, str] = {
    LIMIT_CALCULUS: "Calculus (pyanp default)",
    LIMIT_HIERARCHY: "Hierarchy formula",
    LIMIT_SINKS: "Limit sinks",
    LIMIT_NEW_HIERARCHY: "New hierarchy",
}


def resolve_limit_fn(method: str) -> Callable[[np.ndarray], np.ndarray]:
    """Map synthesizer limit_method id to a pyanp limit-matrix callable."""

    def _hierarchy(mat: np.ndarray) -> np.ndarray:
        result = hiearhcy_formula(mat)
        if result is None:
            return calculus(mat)
        return result

    mapping: dict[str, Callable[[np.ndarray], np.ndarray]] = {
        LIMIT_CALCULUS: calculus,
        LIMIT_HIERARCHY: _hierarchy,
        LIMIT_SINKS: limit_sinks,
        LIMIT_NEW_HIERARCHY: limit_newhierarchy,
    }
    return mapping.get(method, calculus)


def _average_priority_dicts(
    dicts: list[dict[str, float]],
    weights: list[float] | None = None,
) -> dict[str, float]:
    if not dicts:
        return {}
    if weights is None:
        weights = [1.0] * len(dicts)
    if len(weights) != len(dicts):
        raise ValueError("weights length must match dicts")
    wsum = float(sum(max(0.0, float(w)) for w in weights))
    if wsum <= 0:
        weights_n = [1.0 / len(dicts)] * len(dicts)
    else:
        weights_n = [max(0.0, float(w)) / wsum for w in weights]
    keys: set[str] = set()
    for d in dicts:
        keys.update(d)
    out = {
        k: sum(float(d.get(k, 0.0)) * w for d, w in zip(dicts, weights_n, strict=True))
        for k in keys
    }
    total = sum(out.values())
    if total > 0:
        out = {k: v / total for k, v in out.items()}
    return out


def node_order(net: Network) -> list[tuple[str, Node]]:
    """Stable (cluster_id, node) order used for matrix rows/columns."""
    ordered: list[tuple[str, Node]] = []
    for cluster in net.clusters:
        for node in cluster.nodes:
            ordered.append((cluster.id, node))
    return ordered


# Back-compat alias used inside this module
_node_order = node_order


def _build_unscaled(
    net: Network,
    local_priority: LocalPriorityFn,
    view_point_id: str | None,
) -> np.ndarray:
    ordered = _node_order(net)
    n = len(ordered)
    mat = np.zeros((n, n), dtype=float)
    index = {node.id: i for i, (_, node) in enumerate(ordered)}

    for col, (_, source) in enumerate(ordered):
        for conn in net.connections:
            if conn.source_node_id != source.id or not conn.dest_node_ids:
                continue
            key = net.comparison_key_node_cluster(source.id, conn.dest_cluster_id)
            pris = local_priority(key, view_point_id)
            for dest_id, weight in pris.items():
                row = index.get(dest_id)
                if row is not None:
                    mat[row, col] = float(weight)
    return mat


def _cluster_weights(
    net: Network,
    source_node_id: str,
    local_priority: LocalPriorityFn,
    view_point_id: str | None,
) -> dict[str, float]:
    dests = net.node_cluster_destinations(source_node_id)
    if not dests:
        return {c.id: 1.0 for c in net.clusters}
    if len(dests) == 1:
        return {dests[0]: 1.0}
    key = net.comparison_key_clusters(source_node_id)
    return {str(k): float(v) for k, v in local_priority(key, view_point_id).items()}


def _scale_supermatrix(
    net: Network,
    unscaled: np.ndarray,
    local_priority: LocalPriorityFn,
    view_point_id: str | None,
) -> np.ndarray:
    ordered = _node_order(net)
    scaled = unscaled.copy()
    cluster_row_ranges: dict[str, range] = {}
    offset = 0
    for cluster in net.clusters:
        n_nodes = len(cluster.nodes)
        cluster_row_ranges[cluster.id] = range(offset, offset + n_nodes)
        offset += n_nodes

    for col, (_source_cluster_id, source_node) in enumerate(ordered):
        weights = _cluster_weights(net, source_node.id, local_priority, view_point_id)
        for dest_cluster_id, rows in cluster_row_ranges.items():
            w = float(weights.get(dest_cluster_id, 0.0))
            if w == 1.0:
                continue
            for row in rows:
                scaled[row, col] *= w

    normalize(scaled, inplace=True)
    return scaled


def _alt_scores_from_global(
    net: Network,
    global_priority: np.ndarray,
) -> dict[str, float]:
    ordered = _node_order(net)
    alts = net.alternatives_cluster()
    alt_ids = {n.id for n in alts.nodes}
    scores: dict[str, float] = {}
    for i, (_, node) in enumerate(ordered):
        if node.id in alt_ids:
            scores[node.name] = float(global_priority[i])
    total = sum(scores.values())
    if total > 0:
        scores = {k: v / total for k, v in scores.items()}
    return scores


def synthesize_once(
    net: Network,
    local_priority: LocalPriorityFn,
    view_point_id: str | None,
    limit_method: str,
) -> dict[str, float]:
    """Build scaled SM for one (or averaged) perspective and extract alt scores."""
    unscaled = _build_unscaled(net, local_priority, view_point_id)
    scaled = _scale_supermatrix(net, unscaled, local_priority, view_point_id)
    limit_fn = resolve_limit_fn(limit_method)
    limit = limit_fn(scaled)
    global_pri = priority_from_limit(limit)
    return _alt_scores_from_global(net, global_pri)


def _averaged_local_priority(
    base: LocalPriorityFn,
    view_point_ids: list[str],
    weights: list[float] | None = None,
) -> LocalPriorityFn:
    def _fn(comparison_key: str, _vp: str | None) -> dict[str, float]:
        return _average_priority_dicts(
            [base(comparison_key, vp) for vp in view_point_ids],
            weights=weights,
        )

    return _fn


def _ranked_rows(scores: dict[str, float]) -> list[dict[str, Any]]:
    ordered = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    return [
        {"rank": i + 1, "name": name, "score": score}
        for i, (name, score) in enumerate(ordered)
    ]


def resolve_view_point_ids(synthesizer: Synthesizer, all_vp_ids: list[str]) -> list[str]:
    if synthesizer.locked or not synthesizer.view_point_ids:
        return list(all_vp_ids)
    known = set(all_vp_ids)
    selected = [vp for vp in synthesizer.view_point_ids if vp in known]
    return selected or list(all_vp_ids)


def resolve_view_point_weights(
    synthesizer: Synthesizer,
    all_vp_ids: list[str],
) -> dict[str, float]:
    """Normalized nonnegative weights for the synthesizer's selected view points."""
    vps = resolve_view_point_ids(synthesizer, all_vp_ids)
    if not vps:
        return {}
    raw = synthesizer.view_point_weights or {}
    weights = {vp: max(0.0, float(raw.get(vp, 1.0))) for vp in vps}
    total = sum(weights.values())
    if total <= 0:
        equal = 1.0 / len(vps)
        return {vp: equal for vp in vps}
    return {vp: w / total for vp, w in weights.items()}


def group_average_supermatrix(
    *,
    net: Network,
    synthesizer: Synthesizer,
    view_point_ids: list[str],
    local_priority: LocalPriorityFn,
) -> np.ndarray:
    """
    Scaled group-average supermatrix for the synthesizer.

    Always averages (with weights) local priorities of the synthesizer's view points
    into one matrix — even when the synthesizer's combine order is limit-then-average.
    """
    pack = compute_synthesis_matrices(
        net=net,
        synthesizer=synthesizer,
        view_point_ids=view_point_ids,
        local_priority=local_priority,
    )
    return np.asarray(pack["scaled"], dtype=float)


def compute_synthesis_matrices(
    *,
    net: Network,
    synthesizer: Synthesizer,
    view_point_ids: list[str],
    local_priority: LocalPriorityFn,
) -> dict[str, Any]:
    """
    Unscaled / scaled / limit matrices for display (group-average locals path).

    Even when the synthesizer combines as limit-then-average, the matrices shown
    here use weighted-averaged locals → one scaled SM → one limit (same path as
    ``group_average_supermatrix``). Alternative scores may still come from the
    synthesizer's combine order.
    """
    ordered = _node_order(net)
    labels = [node.name for _, node in ordered]
    n = len(ordered)
    empty = {
        "network_id": net.id,
        "network_name": net.name,
        "labels": labels,
        "unscaled": np.zeros((n, n), dtype=float).tolist(),
        "scaled": np.zeros((n, n), dtype=float).tolist(),
        "limit": np.zeros((n, n), dtype=float).tolist(),
    }
    vps = resolve_view_point_ids(synthesizer, view_point_ids)
    if not vps or n == 0:
        return empty
    weight_map = resolve_view_point_weights(synthesizer, view_point_ids)
    weight_list = [weight_map[vp] for vp in vps]
    averaged = _averaged_local_priority(local_priority, vps, weights=weight_list)
    unscaled = _build_unscaled(net, averaged, None)
    scaled = _scale_supermatrix(net, unscaled, averaged, None)
    limit = resolve_limit_fn(synthesizer.limit_method)(scaled)
    return {
        "network_id": net.id,
        "network_name": net.name,
        "labels": labels,
        "unscaled": np.asarray(unscaled, dtype=float).tolist(),
        "scaled": np.asarray(scaled, dtype=float).tolist(),
        "limit": np.asarray(limit, dtype=float).tolist(),
    }


def run_synthesizer(
    *,
    net: Network,
    synthesizer: Synthesizer,
    view_point_ids: list[str],
    local_priority: LocalPriorityFn,
) -> dict[str, Any]:
    """
    Run one synthesizer on ``net`` (typically the root).

    ``local_priority(comparison_key, view_point_id)`` must return a weight dict.
    """
    vps = resolve_view_point_ids(synthesizer, view_point_ids)
    weight_map = resolve_view_point_weights(synthesizer, view_point_ids)
    matrices = compute_synthesis_matrices(
        net=net,
        synthesizer=synthesizer,
        view_point_ids=view_point_ids,
        local_priority=local_priority,
    )
    if not vps:
        alts = {n.name: 0.0 for n in net.alternatives_cluster().nodes}
        return {
            "synthesizer_id": synthesizer.id,
            "synthesizer_name": synthesizer.name,
            "combine": synthesizer.combine,
            "limit_method": synthesizer.limit_method,
            "view_point_ids": [],
            "view_point_weights": {},
            "scores": alts,
            "ranks": _ranked_rows(alts),
            "networks": [matrices],
        }

    weight_list = [weight_map[vp] for vp in vps]
    if synthesizer.combine == COMBINE_LIMIT_THEN_AVERAGE:
        per_vp = [
            synthesize_once(net, local_priority, vp, synthesizer.limit_method) for vp in vps
        ]
        names = set()
        for row in per_vp:
            names.update(row)
        scores = _average_priority_dicts(
            [{n: row.get(n, 0.0) for n in names} for row in per_vp],
            weights=weight_list,
        )
    else:
        # Default: average_then_limit (weighted)
        averaged = _averaged_local_priority(local_priority, vps, weights=weight_list)
        scores = synthesize_once(net, averaged, None, synthesizer.limit_method)

    return {
        "synthesizer_id": synthesizer.id,
        "synthesizer_name": synthesizer.name,
        "combine": synthesizer.combine
        if synthesizer.combine in (COMBINE_AVERAGE_THEN_LIMIT, COMBINE_LIMIT_THEN_AVERAGE)
        else COMBINE_AVERAGE_THEN_LIMIT,
        "limit_method": synthesizer.limit_method,
        "view_point_ids": list(vps),
        "view_point_weights": dict(weight_map),
        "scores": scores,
        "ranks": _ranked_rows(scores),
        "networks": [matrices],
    }


def compare_synthesizers(
    results: list[dict[str, Any]],
    *,
    mode: str = "scores",
    top_n: int = 3,
    baseline_id: str | None = None,
) -> dict[str, Any]:
    """
    Shape synthesizer results for Compare UI/CLI.

    ``mode``: scores | ranks | top
    Rank deltas are vs the baseline synthesizer (Standard by default).
    """
    if not results:
        return {"mode": mode, "top_n": top_n, "columns": []}

    baseline = None
    if baseline_id:
        baseline = next((r for r in results if r["synthesizer_id"] == baseline_id), None)
    if baseline is None:
        baseline = results[0]
    base_rank = {row["name"]: row["rank"] for row in baseline["ranks"]}

    columns: list[dict[str, Any]] = []
    for result in results:
        rows: list[dict[str, Any]] = []
        for row in result["ranks"]:
            name = row["name"]
            entry: dict[str, Any] = {
                "name": name,
                "score": row["score"],
                "rank": row["rank"],
                "delta_rank": base_rank.get(name, row["rank"]) - row["rank"],
            }
            rows.append(entry)
        if mode == "top":
            rows = rows[: max(1, int(top_n))]
        elif mode == "ranks":
            rows = sorted(rows, key=lambda r: r["rank"])
        columns.append(
            {
                "synthesizer_id": result["synthesizer_id"],
                "synthesizer_name": result["synthesizer_name"],
                "combine": result["combine"],
                "limit_method": result["limit_method"],
                "rows": rows,
            }
        )
    return {"mode": mode, "top_n": int(top_n), "baseline_id": baseline["synthesizer_id"], "columns": columns}
