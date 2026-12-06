from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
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
    BINDING_MULTIPLY,
    COMBINE_AVERAGE_THEN_LIMIT,
    COMBINE_LIMIT_THEN_AVERAGE,
    INVERT_NORMAL,
    LIMIT_CALCULUS,
    LIMIT_HIERARCHY,
    LIMIT_NEW_HIERARCHY,
    LIMIT_SINKS,
    Synthesizer,
)
from smanp.model.network import Network, Node
from smanp.synthesis.stepwise import (
    NodeSpec,
    apply_network_interpreter,
    build_node_specs,
    needs_stepwise,
    stepwise_limit,
)

LocalPriorityFn = Callable[[str, str | None], dict[str, float]]


@dataclass
class PreparedNetwork:
    """Weight-invariant synthesis inputs for one network (reuse across weight remixes)."""

    network_id: str
    network_name: str
    labels: list[str]
    view_point_ids: list[str]
    limit_method: str
    unscaled: list[np.ndarray] = field(default_factory=list)
    structural: np.ndarray | None = None
    cluster_weights: list[list[dict[str, float]]] = field(default_factory=list)
    globals_by_name: list[dict[str, float]] = field(default_factory=list)
    alt_scores: list[dict[str, float]] = field(default_factory=list)
    cluster_row_ranges: dict[str, range] = field(default_factory=dict)
    node_names: list[str] = field(default_factory=list)
    alt_names: list[str] = field(default_factory=list)
    alt_indices: list[int] = field(default_factory=list)
    node_specs: list[NodeSpec] = field(default_factory=list)
    network_interpreter: str = ""
    helper_code: str = ""
    v2_mode: bool = False
    use_structures: bool = True
    warnings: list[str] = field(default_factory=list)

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


def _build_structural(
    net: Network,
) -> np.ndarray:
    """Boolean adjacency: 1 where a connection exists (even if the judgment is 0)."""
    ordered = _node_order(net)
    n = len(ordered)
    mat = np.zeros((n, n), dtype=float)
    index = {node.id: i for i, (_, node) in enumerate(ordered)}
    for col, (_, source) in enumerate(ordered):
        for conn in net.connections:
            if conn.source_node_id != source.id or not conn.dest_node_ids:
                continue
            for dest_id in conn.dest_node_ids:
                row = index.get(dest_id)
                if row is not None:
                    mat[row, col] = 1.0
    return mat


def _cluster_weights(
    net: Network,
    source_cluster_id: str,
    local_priority: LocalPriorityFn,
    view_point_id: str | None,
) -> dict[str, float]:
    """Cluster weights with respect to a source cluster (one vector per cluster)."""
    dests = net.cluster_destinations(source_cluster_id)
    if not dests:
        return {c.id: 1.0 for c in net.clusters}
    if len(dests) == 1:
        return {dests[0]: 1.0}
    key = net.comparison_key_clusters(source_cluster_id)
    return {str(k): float(v) for k, v in local_priority(key, view_point_id).items()}


def _cluster_row_ranges(net: Network) -> dict[str, range]:
    ranges: dict[str, range] = {}
    offset = 0
    for cluster in net.clusters:
        n_nodes = len(cluster.nodes)
        ranges[cluster.id] = range(offset, offset + n_nodes)
        offset += n_nodes
    return ranges


def _column_cluster_weights(
    net: Network,
    local_priority: LocalPriorityFn,
    view_point_id: str | None,
) -> list[dict[str, float]]:
    """Per supermatrix column, the weights of the source node's cluster.

    Columns are renormalized after scaling, so a node that links into only some of
    its cluster's destination clusters gets the cluster vector restricted to those.
    """
    by_cluster: dict[str, dict[str, float]] = {}
    out: list[dict[str, float]] = []
    for cluster_id, _ in _node_order(net):
        if cluster_id not in by_cluster:
            by_cluster[cluster_id] = _cluster_weights(net, cluster_id, local_priority, view_point_id)
        out.append(by_cluster[cluster_id])
    return out


def _scale_with_cluster_weights(
    unscaled: np.ndarray,
    col_weights: list[dict[str, float]],
    cluster_row_ranges: dict[str, range],
) -> np.ndarray:
    scaled = unscaled.copy()
    for col, weights in enumerate(col_weights):
        for dest_cluster_id, rows in cluster_row_ranges.items():
            w = float(weights.get(dest_cluster_id, 0.0))
            if w == 1.0:
                continue
            for row in rows:
                scaled[row, col] *= w
    normalize(scaled, inplace=True)
    return scaled


def _scale_supermatrix(
    net: Network,
    unscaled: np.ndarray,
    local_priority: LocalPriorityFn,
    view_point_id: str | None,
) -> np.ndarray:
    return _scale_with_cluster_weights(
        unscaled,
        _column_cluster_weights(net, local_priority, view_point_id),
        _cluster_row_ranges(net),
    )


def _blend_unscaled(mats: list[np.ndarray], weights: list[float]) -> np.ndarray:
    if not mats:
        return np.zeros((0, 0), dtype=float)
    wsum = float(sum(max(0.0, float(w)) for w in weights))
    if wsum <= 0:
        weights_n = [1.0 / len(mats)] * len(mats)
    else:
        weights_n = [max(0.0, float(w)) / wsum for w in weights]
    out = np.zeros_like(mats[0], dtype=float)
    for mat, w in zip(mats, weights_n, strict=True):
        out += float(w) * mat
    return out


def _blend_cluster_weight_columns(
    per_vp: list[list[dict[str, float]]],
    weights: list[float],
) -> list[dict[str, float]]:
    if not per_vp:
        return []
    wsum = float(sum(max(0.0, float(w)) for w in weights))
    if wsum <= 0:
        weights_n = [1.0 / len(per_vp)] * len(per_vp)
    else:
        weights_n = [max(0.0, float(w)) / wsum for w in weights]
    n_cols = len(per_vp[0])
    out: list[dict[str, float]] = []
    for col in range(n_cols):
        keys: set[str] = set()
        for cols in per_vp:
            keys.update(cols[col])
        blended = {
            k: sum(float(cols[col].get(k, 0.0)) * w for cols, w in zip(per_vp, weights_n, strict=True))
            for k in keys
        }
        total = sum(blended.values())
        if total > 0:
            blended = {k: v / total for k, v in blended.items()}
        out.append(blended)
    return out


def _weight_list_for(
    prepared: PreparedNetwork,
    weight_map: dict[str, float] | None,
) -> list[float]:
    vps = prepared.view_point_ids
    if not vps:
        return []
    if not weight_map:
        return [1.0 / len(vps)] * len(vps)
    raw = [max(0.0, float(weight_map.get(vp, 1.0))) for vp in vps]
    total = sum(raw)
    if total <= 0:
        return [1.0 / len(vps)] * len(vps)
    return [w / total for w in raw]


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


def _globals_by_name_from_priority(
    node_names: list[str],
    global_priority: np.ndarray,
) -> dict[str, float]:
    return {name: float(global_priority[i]) for i, name in enumerate(node_names)}


def _compute_limit(
    scaled: np.ndarray,
    *,
    unscaled: np.ndarray | None = None,
    limit_method: str,
    prepared: PreparedNetwork | None = None,
) -> tuple[np.ndarray, list[str]]:
    """Return ``(limit_matrix, warnings)`` using stepwise or pyanp."""
    warnings: list[str] = []
    if prepared is not None and needs_stepwise(prepared.node_specs, v2_mode=prepared.v2_mode):
        structural = prepared.structural
        if structural is None:
            structural = unscaled if unscaled is not None else scaled
        limit, warnings = stepwise_limit(
            scaled,
            prepared.node_specs,
            unscaled=unscaled if unscaled is not None else scaled,
            structural=structural,
            v2_mode=prepared.v2_mode,
            names=prepared.node_names,
            alt_indices=prepared.alt_indices,
            helper_code=prepared.helper_code,
            network_interpreter="",
        )
        return limit, warnings
    return resolve_limit_fn(limit_method)(scaled), warnings


def _globals_from_stepwise_limit(
    limit: np.ndarray,
    scaled: np.ndarray,
    structural: np.ndarray | None,
) -> np.ndarray:
    """
    Extract a global priority vector from a stepwise limit matrix.

    Prefer the average of root columns (nodes with no incoming structural edges
    that are not sinks). In a hierarchy that is the Goal column, so a Goal-level
    combiner/interpreter is not diluted by criterion columns. Fall back to
    non-sink columns, then to ``priority_from_limit``.
    """
    n = limit.shape[0]
    if n == 0:
        return np.zeros(0, dtype=float)
    sink = np.array(
        [float(np.sum(np.abs(scaled[:, j]))) <= 1e-15 for j in range(n)],
        dtype=bool,
    )
    if structural is None:
        structural = (np.abs(scaled) > 1e-15).astype(float)
    indeg = np.asarray(structural, dtype=float).sum(axis=1)
    roots = [j for j in range(n) if indeg[j] <= 1e-15 and not sink[j]]
    if roots:
        pri = np.mean(limit[:, roots], axis=1)
    else:
        nonsinks = [j for j in range(n) if not sink[j]]
        if nonsinks:
            pri = np.mean(limit[:, nonsinks], axis=1)
        else:
            pri = priority_from_limit(limit)
    total = float(np.sum(pri))
    if total > 0:
        pri = pri / total
    return np.asarray(pri, dtype=float)


def _limit_globals(
    scaled: np.ndarray,
    limit_method: str,
    *,
    unscaled: np.ndarray | None = None,
    prepared: PreparedNetwork | None = None,
) -> tuple[np.ndarray, list[str]]:
    """Return ``(global_priority_vector, warnings)``."""
    limit, warnings = _compute_limit(
        scaled,
        unscaled=unscaled,
        limit_method=limit_method,
        prepared=prepared,
    )
    if prepared is not None and needs_stepwise(prepared.node_specs, v2_mode=prepared.v2_mode):
        global_pri = _globals_from_stepwise_limit(
            limit, scaled, prepared.structural
        )
    else:
        global_pri = priority_from_limit(limit)
    if prepared is not None and prepared.use_structures and prepared.network_interpreter.strip():
        global_pri = apply_network_interpreter(
            global_pri,
            prepared.network_interpreter,
            unscaled=unscaled if unscaled is not None else scaled,
            scaled=scaled,
            limit=limit,
            names=prepared.node_names,
            alt_indices=prepared.alt_indices,
            helper_code=prepared.helper_code,
        )
    return global_pri, warnings


def synthesize_once(
    net: Network,
    local_priority: LocalPriorityFn,
    view_point_id: str | None,
    limit_method: str,
) -> dict[str, float]:
    """Build scaled SM for one (or averaged) perspective and extract alt scores."""
    unscaled = _build_unscaled(net, local_priority, view_point_id)
    scaled = _scale_supermatrix(net, unscaled, local_priority, view_point_id)
    global_pri, _ = _limit_globals(scaled, limit_method, unscaled=unscaled)
    return _alt_scores_from_global(net, global_pri)


def prepare_network_synthesis(
    *,
    net: Network,
    view_point_ids: list[str],
    local_priority: LocalPriorityFn,
    limit_method: str,
    node_specs: list[NodeSpec] | None = None,
    network_interpreter: str = "",
    helper_code: str = "",
    v2_mode: bool = False,
    use_structures: bool = True,
    default_binding: str = BINDING_MULTIPLY,
    default_invert_mode: str = INVERT_NORMAL,
) -> PreparedNetwork:
    """
    Capture weight-invariant per-perspective matrices/scores for one network.

    Call ``evaluate_alt_scores`` / ``evaluate_globals`` to remix with weights.
    """
    ordered = _node_order(net)
    labels = [node.name for _, node in ordered]
    node_names = labels
    alt_ids = {n.id for n in net.alternatives_cluster().nodes}
    alt_names = [node.name for _, node in ordered if node.id in alt_ids]
    alt_indices = [i for i, (_, node) in enumerate(ordered) if node.id in alt_ids]
    ranges = _cluster_row_ranges(net)
    specs = node_specs or build_node_specs(
        [node for _, node in ordered],
        default_binding=default_binding,
        default_invert_mode=default_invert_mode,
        use_structures=use_structures,
    )
    net_interp = network_interpreter if use_structures else ""
    prepared = PreparedNetwork(
        network_id=net.id,
        network_name=net.name,
        labels=labels,
        view_point_ids=list(view_point_ids),
        limit_method=limit_method,
        cluster_row_ranges=ranges,
        node_names=node_names,
        alt_names=alt_names,
        alt_indices=alt_indices,
        node_specs=specs,
        network_interpreter=net_interp,
        helper_code=helper_code,
        v2_mode=v2_mode,
        use_structures=use_structures,
    )
    if not view_point_ids or not ordered:
        return prepared

    prepared.structural = _build_structural(net)
    all_warnings: list[str] = []
    for vp in view_point_ids:
        unscaled = _build_unscaled(net, local_priority, vp)
        col_w = _column_cluster_weights(net, local_priority, vp)
        scaled = _scale_with_cluster_weights(unscaled, col_w, ranges)
        global_pri, warnings = _limit_globals(
            scaled,
            limit_method,
            unscaled=unscaled,
            prepared=prepared,
        )
        all_warnings.extend(warnings)
        prepared.unscaled.append(unscaled)
        prepared.cluster_weights.append(col_w)
        prepared.globals_by_name.append(
            _globals_by_name_from_priority(node_names, global_pri)
        )
        prepared.alt_scores.append(_alt_scores_from_global(net, global_pri))
    # Deduplicate warnings while preserving order.
    seen: set[str] = set()
    prepared.warnings = [w for w in all_warnings if not (w in seen or seen.add(w))]
    return prepared


def evaluate_globals(
    prepared: PreparedNetwork,
    weight_map: dict[str, float] | None,
    combine: str,
) -> dict[str, float]:
    """Node-name → global priority under the given combine order and weights."""
    vps = prepared.view_point_ids
    if not vps:
        return {name: 0.0 for name in prepared.node_names}
    weights = _weight_list_for(prepared, weight_map)
    if combine == COMBINE_LIMIT_THEN_AVERAGE:
        return _average_priority_dicts(list(prepared.globals_by_name), weights=weights)

    unscaled = _blend_unscaled(prepared.unscaled, weights)
    col_w = _blend_cluster_weight_columns(prepared.cluster_weights, weights)
    scaled = _scale_with_cluster_weights(unscaled, col_w, prepared.cluster_row_ranges)
    global_pri, warnings = _limit_globals(
        scaled, prepared.limit_method, unscaled=unscaled, prepared=prepared
    )
    for w in warnings:
        if w not in prepared.warnings:
            prepared.warnings.append(w)
    return _globals_by_name_from_priority(prepared.node_names, global_pri)


def evaluate_alt_scores(
    prepared: PreparedNetwork,
    weight_map: dict[str, float] | None,
    combine: str,
) -> dict[str, float]:
    """Alternative scores under the given combine order and weights."""
    vps = prepared.view_point_ids
    if not vps:
        return {name: 0.0 for name in prepared.alt_names}
    weights = _weight_list_for(prepared, weight_map)
    if combine == COMBINE_LIMIT_THEN_AVERAGE:
        return _average_priority_dicts(list(prepared.alt_scores), weights=weights)

    unscaled = _blend_unscaled(prepared.unscaled, weights)
    col_w = _blend_cluster_weight_columns(prepared.cluster_weights, weights)
    scaled = _scale_with_cluster_weights(unscaled, col_w, prepared.cluster_row_ranges)
    global_pri, warnings = _limit_globals(
        scaled, prepared.limit_method, unscaled=unscaled, prepared=prepared
    )
    for w in warnings:
        if w not in prepared.warnings:
            prepared.warnings.append(w)
    alt_set = set(prepared.alt_names)
    scores = {
        name: float(global_pri[i])
        for i, name in enumerate(prepared.node_names)
        if name in alt_set
    }
    total = sum(scores.values())
    if total > 0:
        scores = {k: v / total for k, v in scores.items()}
    return scores


def matrices_from_prepared(
    prepared: PreparedNetwork,
    weight_map: dict[str, float] | None,
) -> dict[str, Any]:
    """
    Display matrices via group-average locals (always ATL-style blend).

    Same convention as ``compute_synthesis_matrices``: even for limit-then-average
    synthesizers, shown matrices average locals then limit once.
    """
    n = len(prepared.labels)
    empty = {
        "network_id": prepared.network_id,
        "network_name": prepared.network_name,
        "labels": list(prepared.labels),
        "unscaled": np.zeros((n, n), dtype=float).tolist(),
        "scaled": np.zeros((n, n), dtype=float).tolist(),
        "limit": np.zeros((n, n), dtype=float).tolist(),
    }
    if not prepared.view_point_ids or n == 0:
        return empty
    weights = _weight_list_for(prepared, weight_map)
    unscaled = _blend_unscaled(prepared.unscaled, weights)
    col_w = _blend_cluster_weight_columns(prepared.cluster_weights, weights)
    scaled = _scale_with_cluster_weights(unscaled, col_w, prepared.cluster_row_ranges)
    limit, warnings = _compute_limit(
        scaled,
        unscaled=unscaled,
        limit_method=prepared.limit_method,
        prepared=prepared,
    )
    for w in warnings:
        if w not in prepared.warnings:
            prepared.warnings.append(w)
    return {
        "network_id": prepared.network_id,
        "network_name": prepared.network_name,
        "labels": list(prepared.labels),
        "unscaled": np.asarray(unscaled, dtype=float).tolist(),
        "scaled": np.asarray(scaled, dtype=float).tolist(),
        "limit": np.asarray(limit, dtype=float).tolist(),
    }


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


# Floor for selected view-point shares (avoids true zeros that kill proportionality).
WEIGHT_EPSILON = 1e-5


def normalize_selected_weights(
    raw: dict[str, float],
    selected: list[str],
) -> dict[str, float]:
    """Positive weights on ``selected`` that sum to 1 (each at least ``WEIGHT_EPSILON``)."""
    ids = [sid for sid in selected if sid]
    if not ids:
        return {}
    weights = {
        sid: max(WEIGHT_EPSILON, float(raw.get(sid, 1.0)))
        for sid in ids
    }
    total = sum(weights.values())
    return {sid: w / total for sid, w in weights.items()}


def rebalance_after_set(
    weights: dict[str, float],
    selected: list[str],
    changed_id: str,
    new_share: float,
) -> dict[str, float]:
    """Set ``changed_id`` to ``new_share`` (0..1); scale other selected shares to fill the rest.

    Sibling ratios follow ``weights`` (float), not quantized UI percents. Every selected
    share stays at least ``WEIGHT_EPSILON``.
    """
    ids = [sid for sid in selected if sid]
    if changed_id not in ids:
        return normalize_selected_weights(weights, ids)
    if len(ids) == 1:
        return {changed_id: 1.0}
    others = [sid for sid in ids if sid != changed_id]
    max_share = 1.0 - WEIGHT_EPSILON * len(others)
    share = max(WEIGHT_EPSILON, min(max_share, float(new_share)))
    remaining = 1.0 - share
    prior = {
        sid: max(WEIGHT_EPSILON, float(weights.get(sid, WEIGHT_EPSILON)))
        for sid in others
    }
    other_sum = sum(prior.values())
    out = {changed_id: share}
    for sid in others:
        out[sid] = remaining * (prior[sid] / other_sum)
    return out


def rebalance_after_remove(
    weights: dict[str, float],
    selected_before: list[str],
    removed_id: str,
) -> dict[str, float]:
    """Drop ``removed_id`` and renormalize the remaining selected shares to sum to 1."""
    remaining = [sid for sid in selected_before if sid and sid != removed_id]
    return normalize_selected_weights(weights, remaining)


def rebalance_after_add(
    weights: dict[str, float],
    selected_after: list[str],
    added_id: str,
) -> dict[str, float]:
    """Insert ``added_id`` at ``WEIGHT_EPSILON``; shrink prior selected shares proportionally."""
    ids = [sid for sid in selected_after if sid]
    if added_id not in ids:
        return normalize_selected_weights(weights, ids)
    others = [sid for sid in ids if sid != added_id]
    if not others:
        return {added_id: 1.0}
    prior = normalize_selected_weights(weights, others)
    scale = 1.0 - WEIGHT_EPSILON
    return {**{sid: prior[sid] * scale for sid in others}, added_id: WEIGHT_EPSILON}


def solo_weights(selected_id: str) -> dict[str, float]:
    return {selected_id: 1.0}


def shares_to_percents(shares: dict[str, float], selected: list[str]) -> dict[str, int]:
    """Integer percents that sum to 100 (largest-remainder method)."""
    ids = [sid for sid in selected if sid]
    if not ids:
        return {}
    if len(ids) == 1:
        return {ids[0]: 100}
    exact = [max(0.0, float(shares.get(sid, 0.0))) * 100.0 for sid in ids]
    floors = [int(x) for x in exact]
    rem = 100 - sum(floors)
    order = sorted(range(len(ids)), key=lambda i: (exact[i] - floors[i], -i), reverse=True)
    for i in order:
        if rem <= 0:
            break
        floors[i] += 1
        rem -= 1
    return {ids[i]: floors[i] for i in range(len(ids))}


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
    prepared: PreparedNetwork | None = None,
) -> dict[str, Any]:
    """
    Unscaled / scaled / limit matrices for display (group-average locals path).

    Even when the synthesizer combines as limit-then-average, the matrices shown
    here use weighted-averaged locals → one scaled SM → one limit (same path as
    ``group_average_supermatrix``). Alternative scores may still come from the
    synthesizer's combine order.
    """
    vps = resolve_view_point_ids(synthesizer, view_point_ids)
    weight_map = resolve_view_point_weights(synthesizer, view_point_ids)
    if prepared is None:
        prepared = prepare_network_synthesis(
            net=net,
            view_point_ids=vps,
            local_priority=local_priority,
            limit_method=synthesizer.limit_method,
        )
    return matrices_from_prepared(prepared, weight_map)


def run_synthesizer(
    *,
    net: Network,
    synthesizer: Synthesizer,
    view_point_ids: list[str],
    local_priority: LocalPriorityFn,
    include_networks: bool = True,
    prepared: PreparedNetwork | None = None,
) -> dict[str, Any]:
    """
    Run one synthesizer on ``net`` (typically the root).

    ``local_priority(comparison_key, view_point_id)`` must return a weight dict.
    Pass an existing ``prepared`` to remix weights without rebuilding locals.
    """
    vps = resolve_view_point_ids(synthesizer, view_point_ids)
    weight_map = resolve_view_point_weights(synthesizer, view_point_ids)
    combine = (
        synthesizer.combine
        if synthesizer.combine in (COMBINE_AVERAGE_THEN_LIMIT, COMBINE_LIMIT_THEN_AVERAGE)
        else COMBINE_AVERAGE_THEN_LIMIT
    )
    if prepared is None:
        prepared = prepare_network_synthesis(
            net=net,
            view_point_ids=vps,
            local_priority=local_priority,
            limit_method=synthesizer.limit_method,
        )
    scores = evaluate_alt_scores(prepared, weight_map, combine)
    networks = (
        [matrices_from_prepared(prepared, weight_map)] if include_networks else []
    )
    return {
        "synthesizer_id": synthesizer.id,
        "synthesizer_name": synthesizer.name,
        "combine": combine,
        "limit_method": synthesizer.limit_method,
        "view_point_ids": list(vps),
        "view_point_weights": dict(weight_map),
        "scores": scores,
        "ranks": _ranked_rows(scores),
        "networks": networks,
        "warnings": list(prepared.warnings),
        "use_structures": bool(synthesizer.use_structures),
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
