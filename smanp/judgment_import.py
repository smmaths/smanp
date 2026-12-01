"""Import helpers: recover pairwise judgments from a (scaled or unscaled) supermatrix."""

from __future__ import annotations

from typing import Any

import numpy as np


def pairwise_payload_from_weights(option_ids: list[str], weights: dict[str, float]) -> dict[str, float]:
    """
    Build a consistent pairwise payload from a priority vector.

    For options a, b with weights wa, wb > 0, stores ``a|b = wa/wb``.
    Pairs involving a zero weight are omitted (treated as missing → 1 in the Saaty matrix).
    """
    payload: dict[str, float] = {}
    for i, a in enumerate(option_ids):
        wa = float(weights.get(a, 0.0))
        for b in option_ids[i + 1 :]:
            wb = float(weights.get(b, 0.0))
            if wa <= 0.0 or wb <= 0.0:
                continue
            payload[f"{a}|{b}"] = wa / wb
    return payload


def _normalize_positive(weights: dict[str, float]) -> dict[str, float]:
    total = sum(max(0.0, float(v)) for v in weights.values())
    if total <= 0:
        return {}
    return {k: max(0.0, float(v)) / total for k, v in weights.items()}


def cluster_row_ranges(cluster_sizes: list[int]) -> list[range]:
    ranges: list[range] = []
    offset = 0
    for size in cluster_sizes:
        ranges.append(range(offset, offset + size))
        offset += size
    return ranges


def local_priorities_from_column(
    column: np.ndarray,
    dest_indices: list[int],
) -> dict[int, float]:
    """Normalize the absolute values of ``column[dest_indices]`` to a priority dict keyed by matrix row."""
    raw = {i: abs(float(column[i])) for i in dest_indices}
    return {i: w for i, w in _normalize_positive(raw).items()}


def cluster_priorities_from_supermatrix(
    mat: np.ndarray,
    source_cols: range,
    cluster_ranges: list[range],
) -> dict[int, float]:
    """
    Recover one cluster-weight vector for a source cluster (pyanp-style).

    Average the source-cluster columns, then sum each destination-cluster block.
    """
    cols = np.asarray(mat[:, list(source_cols)], dtype=float)
    if cols.size == 0:
        return {}
    avg = cols.mean(axis=1)
    raw = {ci: float(abs(avg[list(rows)].sum())) for ci, rows in enumerate(cluster_ranges)}
    return _normalize_positive(raw)


def extract_comparison_weights_from_supermatrix(
    mat: np.ndarray,
    *,
    cluster_sizes: list[int],
    node_ids: list[str],
    cluster_ids: list[str],
    comparisons: list[dict[str, Any]],
    connection_dests: dict[tuple[str, str], list[str]],
) -> dict[str, dict[str, float]]:
    """
    Map each comparison key to a weight dict derived from ``mat``.

    ``node_ids`` / ``cluster_ids`` must be in the same order as the matrix rows/columns
    and cluster blocks. ``connection_dests[(source_node_id, dest_cluster_id)]`` lists
    destination node ids for that node→cluster comparison.
    """
    n = len(node_ids)
    if mat.shape != (n, n):
        raise ValueError(f"Supermatrix shape {mat.shape} does not match {n} nodes")
    if sum(cluster_sizes) != n:
        raise ValueError("cluster_sizes do not sum to node count")
    if len(cluster_ids) != len(cluster_sizes):
        raise ValueError("cluster_ids length must match cluster_sizes")

    index = {nid: i for i, nid in enumerate(node_ids)}
    cluster_index = {cid: i for i, cid in enumerate(cluster_ids)}
    ranges = cluster_row_ranges(cluster_sizes)
    node_cluster_pos = []
    for ci, rows in enumerate(ranges):
        for row in rows:
            node_cluster_pos.append(ci)

    out: dict[str, dict[str, float]] = {}
    for cmp_ in comparisons:
        key = cmp_["key"]
        kind = cmp_["kind"]
        if kind == "node_cluster":
            source_id = cmp_["source_node_id"]
            dest_cluster_id = cmp_["dest_cluster_id"]
            dest_ids = connection_dests.get((source_id, dest_cluster_id), [])
            if not dest_ids:
                continue
            col = index[source_id]
            dest_rows = [index[d] for d in dest_ids]
            by_row = local_priorities_from_column(mat[:, col], dest_rows)
            weights = {node_ids[row]: by_row.get(row, 0.0) for row in dest_rows}
            # Keep only positive mass; if everything zero, skip (leave equal default)
            if sum(weights.values()) <= 0:
                continue
            out[key] = _normalize_positive(weights)
        elif kind == "clusters":
            source_node_id = cmp_["source_node_id"]
            col = index[source_node_id]
            # Per-node cluster weights = column block sums (scaled SM) / local masses.
            dest_cluster_ids = cmp_.get("dest_cluster_ids") or []
            raw: dict[str, float] = {}
            for cid in dest_cluster_ids:
                ci = cluster_index.get(cid)
                if ci is None:
                    continue
                raw[cid] = float(abs(mat[list(ranges[ci]), col].sum()))
            if sum(raw.values()) <= 0:
                continue
            out[key] = _normalize_positive(raw)
    return out
