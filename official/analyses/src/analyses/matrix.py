"""Shared matrix helpers. Calculations stay readable without the desktop."""

import numpy as np
from pyanp.limitmatrix import normalize


def ranks_from_scores(scores):
    ordered = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    return {name: i + 1 for i, (name, _) in enumerate(ordered)}


def nilpotency_index(mat, *, tol=1e-12):
    n = mat.shape[0]
    if n == 0:
        return 0
    power = np.eye(n, dtype=float)
    for k in range(1, n + 1):
        power = power @ mat
        if np.all(np.abs(power) <= tol):
            return k
    return None


def connectivity_pct(mat, *, tol=1e-15):
    n = mat.shape[0]
    if n == 0:
        return 0.0
    nonzero = int(np.count_nonzero(np.abs(mat) > tol))
    return 100.0 * nonzero / (n * n)


def renormalize_columns(mat):
    out = np.array(mat, dtype=float, copy=True)
    normalize(out, inplace=True)
    return out


def max_alt_score_change(
    ctx, row, cluster_nodes, *, p_low=0.25, p_high=0.75, p0mode=0.5
):
    base = ctx.scores_at_p(row, 0.5, cluster_nodes=cluster_nodes, p0mode=p0mode)
    low = ctx.scores_at_p(row, p_low, cluster_nodes=cluster_nodes, p0mode=p0mode)
    high = ctx.scores_at_p(row, p_high, cluster_nodes=cluster_nodes, p0mode=p0mode)
    names = set(base) | set(low) | set(high)
    if not names:
        return 0.0
    return max(
        max(
            abs(low.get(n, 0.0) - base.get(n, 0.0)),
            abs(high.get(n, 0.0) - base.get(n, 0.0)),
        )
        for n in names
    )


def find_node_index(order, node_name):
    for index, row in enumerate(order):
        if row["name"] == node_name:
            return index
    raise KeyError(f"Unknown node: {node_name}")
