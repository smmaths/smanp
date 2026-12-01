from __future__ import annotations

from typing import Any

import numpy as np
from pyanp.limitmatrix import normalize, priority_from_limit
from pyanp.rowsens import row_adjust_priority

from smanp.model.decision import Synthesizer
from smanp.model.network import Network, Node
from smanp.synthesis.engine import (
    group_average_supermatrix,
    node_order,
    resolve_limit_fn,
)


def local_priority_fn(api: Any):
    root_id = api.decision.root.id

    def _fn(comparison_key: str, view_point_id: str | None) -> dict[str, float]:
        return api.local_priority(comparison_key, view_point_id, network_id=root_id)

    return _fn


def resolve_synthesizer(api: Any, synthesizer_id: str | None) -> Synthesizer:
    return api._resolve_synthesizer(synthesizer_id)


def scaled_supermatrix(api: Any, synthesizer_id: str | None) -> np.ndarray:
    syn = resolve_synthesizer(api, synthesizer_id)
    vp_ids = [vp.id for vp in api.decision.view_points]
    return group_average_supermatrix(
        net=api.decision.root,
        synthesizer=syn,
        view_point_ids=vp_ids,
        local_priority=local_priority_fn(api),
    )


def node_index_map(net: Network) -> list[tuple[str, Node]]:
    return node_order(net)


def alternative_indices(net: Network) -> list[int]:
    ordered = node_order(net)
    alt_ids = {n.id for n in net.alternatives_cluster().nodes}
    return [i for i, (_, node) in enumerate(ordered) if node.id in alt_ids]


def alternative_names(net: Network) -> list[str]:
    return [n.name for n in net.alternatives_cluster().nodes]


def scores_from_priority(net: Network, global_priority: np.ndarray) -> dict[str, float]:
    ordered = node_order(net)
    alt_ids = {n.id for n in net.alternatives_cluster().nodes}
    scores: dict[str, float] = {}
    for i, (_, node) in enumerate(ordered):
        if node.id in alt_ids:
            scores[node.name] = float(global_priority[i])
    total = sum(scores.values())
    if total > 0:
        scores = {k: v / total for k, v in scores.items()}
    return scores


def limit_alt_scores(
    api: Any,
    synthesizer_id: str | None,
    mat: np.ndarray | None = None,
) -> dict[str, float]:
    syn = resolve_synthesizer(api, synthesizer_id)
    if mat is None:
        mat = scaled_supermatrix(api, synthesizer_id)
    limit_fn = resolve_limit_fn(syn.limit_method)
    limit = limit_fn(mat)
    pri = priority_from_limit(limit)
    return scores_from_priority(api.decision.root, pri)


def ranks_from_scores(scores: dict[str, float]) -> dict[str, int]:
    ordered = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    return {name: i + 1 for i, (name, _) in enumerate(ordered)}


def find_node_index(net: Network, node_name: str) -> int:
    for i, (_, node) in enumerate(node_order(net)):
        if node.name == node_name:
            return i
    raise KeyError(f"Unknown node: {node_name}")


def non_alternative_nodes(net: Network) -> list[Node]:
    alt_ids = {n.id for n in net.alternatives_cluster().nodes}
    return [node for _, node in node_order(net) if node.id not in alt_ids]


def cluster_mates(net: Network, node_id: str) -> list[int]:
    ordered = node_order(net)
    cluster_id = None
    for cid, node in ordered:
        if node.id == node_id:
            cluster_id = cid
            break
    if cluster_id is None:
        return []
    return [i for i, (cid, _) in enumerate(ordered) if cid == cluster_id]


def alt_scores_at_p(
    mat: np.ndarray,
    row: int,
    p: float,
    *,
    cluster_nodes: list[int],
    limit_fn,
    net: Network,
    p0mode: float = 0.5,
) -> dict[str, float]:
    pri = row_adjust_priority(
        mat,
        row,
        p,
        cluster_nodes=cluster_nodes,
        p0mode=p0mode,
        limit_matrix_calc=limit_fn,
    )
    return scores_from_priority(net, np.asarray(pri, dtype=float))


def max_alt_score_change(
    mat: np.ndarray,
    row: int,
    *,
    cluster_nodes: list[int],
    limit_fn,
    net: Network,
    p_low: float = 0.25,
    p_high: float = 0.75,
    p0mode: float = 0.5,
) -> float:
    base = alt_scores_at_p(
        mat, row, 0.5, cluster_nodes=cluster_nodes, limit_fn=limit_fn, net=net, p0mode=p0mode
    )
    low = alt_scores_at_p(
        mat, row, p_low, cluster_nodes=cluster_nodes, limit_fn=limit_fn, net=net, p0mode=p0mode
    )
    high = alt_scores_at_p(
        mat, row, p_high, cluster_nodes=cluster_nodes, limit_fn=limit_fn, net=net, p0mode=p0mode
    )
    names = set(base) | set(low) | set(high)
    return max(
        max(abs(low.get(n, 0.0) - base.get(n, 0.0)), abs(high.get(n, 0.0) - base.get(n, 0.0)))
        for n in names
    ) if names else 0.0


def renormalize_columns(mat: np.ndarray) -> np.ndarray:
    out = mat.copy()
    normalize(out, inplace=True)
    return out


def nilpotency_index(mat: np.ndarray, *, tol: float = 1e-12) -> int | None:
    """Smallest k with W^k ≈ 0, or None if not nilpotent within n steps."""
    n = mat.shape[0]
    if n == 0:
        return 0
    power = np.eye(n, dtype=float)
    for k in range(1, n + 1):
        power = power @ mat
        if np.all(np.abs(power) <= tol):
            return k
    return None


def connectivity_pct(mat: np.ndarray, *, tol: float = 1e-15) -> float:
    n = mat.shape[0]
    if n == 0:
        return 0.0
    nonzero = int(np.count_nonzero(np.abs(mat) > tol))
    return 100.0 * nonzero / (n * n)
