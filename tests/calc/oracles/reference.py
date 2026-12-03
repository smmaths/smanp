"""Independent reference calculations for the calc suite.

Must not import ``smanp`` or ``pyanp``. Plain NumPy + fractions only.
Formulas follow the cited published definitions.
"""

from __future__ import annotations

from fractions import Fraction
from typing import Sequence

import numpy as np

# ---------------------------------------------------------------------------
# Local priorities
# ---------------------------------------------------------------------------


def normalize_vec(v: np.ndarray) -> np.ndarray:
    v = np.asarray(v, dtype=float)
    s = float(np.sum(v))
    if s <= 0:
        n = len(v) or 1
        return np.ones(n, dtype=float) / n
    return v / s


def pri_eigen_ref(mat: np.ndarray, tol: float = 1e-14, max_iter: int = 10000) -> np.ndarray:
    """Principal right eigenvector via power iteration (Saaty 1977)."""
    mat = np.asarray(mat, dtype=float)
    n = mat.shape[0]
    v = np.ones(n, dtype=float) / n
    for _ in range(max_iter):
        w = mat @ v
        w = normalize_vec(w)
        if np.max(np.abs(w - v)) < tol:
            return w
        v = w
    return v


def pri_llsm_ref(mat: np.ndarray) -> np.ndarray:
    """Row geometric mean / LLSM (Crawford & Williams 1985)."""
    mat = np.asarray(mat, dtype=float)
    n = mat.shape[0]
    # Incomplete: Bozóki Laplacian path
    off = mat.copy()
    np.fill_diagonal(off, 0.0)
    if np.any(off == 0.0):
        return pri_llsm_incomplete_ref(mat)
    logs = np.log(np.maximum(mat, 1e-300))
    g = np.exp(logs.mean(axis=1))
    return normalize_vec(g)


def pri_llsm_incomplete_ref(mat: np.ndarray) -> np.ndarray:
    """Bozóki–Fülöp–Rónyai 2010 incomplete LLSM."""
    mat = np.asarray(mat, dtype=float)
    n = mat.shape[0]
    L = np.zeros((n, n), dtype=float)
    b = np.zeros(n, dtype=float)
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            aij = mat[i, j]
            if aij == 0:
                continue
            L[i, i] += 1.0
            L[i, j] -= 1.0
            b[i] += np.log(float(aij))
    L[0, :] = 0.0
    L[0, 0] = 1.0
    b[0] = 0.0
    v = np.linalg.solve(L, b)
    return normalize_vec(np.exp(v))


def closed_form_2x2(a: float) -> np.ndarray:
    """Pairwise [[1,a],[1/a,1]] → [a/(1+a), 1/(1+a)]."""
    a = float(a)
    return np.array([a / (1.0 + a), 1.0 / (1.0 + a)], dtype=float)


# ---------------------------------------------------------------------------
# Supermatrix / limit
# ---------------------------------------------------------------------------


def column_normalize(mat: np.ndarray) -> np.ndarray:
    mat = np.asarray(mat, dtype=float).copy()
    totals = mat.sum(axis=0)
    for j, t in enumerate(totals):
        if t != 0:
            mat[:, j] /= t
    return mat


def scale_by_cluster(
    unscaled: np.ndarray,
    cluster_matrix: np.ndarray,
    cluster_ranges: Sequence[range],
) -> np.ndarray:
    """Weight each block of ``unscaled`` by the cluster-matrix entry."""
    out = np.asarray(unscaled, dtype=float).copy()
    for ci, rows in enumerate(cluster_ranges):
        for cj, cols in enumerate(cluster_ranges):
            w = float(cluster_matrix[ci, cj])
            out[np.ix_(list(rows), list(cols))] *= w
    return column_normalize(out)


def cesaro_limit(mat: np.ndarray, max_iters: int = 20000) -> np.ndarray:
    """Cesàro mean of powers; evaluate at multiples of n."""
    mat = np.asarray(mat, dtype=float)
    n = len(mat)
    if n == 0:
        return mat.copy()
    # Stationary projector for irreducible chains
    if _is_irreducible(mat):
        proj = _stationary_projector(mat)
        if proj is not None:
            return proj
    power = np.eye(n, dtype=float)
    total = np.zeros((n, n), dtype=float)
    last = None
    for k in range(1, max_iters + 1):
        power = power @ mat
        total = total + power
        if k % n == 0:
            last = total / k
    return column_normalize(last if last is not None else total / max_iters)


def _is_irreducible(mat: np.ndarray, tol: float = 1e-15) -> bool:
    n = len(mat)
    if n <= 1:
        return True
    adj = (np.abs(mat) > tol).astype(float)
    reach = np.linalg.matrix_power(np.eye(n) + adj, n - 1)
    return bool(np.all(reach > 0))


def _stationary_projector(mat: np.ndarray) -> np.ndarray | None:
    n = len(mat)
    A = mat - np.eye(n)
    A[-1, :] = 1.0
    b = np.zeros(n)
    b[-1] = 1.0
    try:
        pi = np.linalg.solve(A, b)
    except np.linalg.LinAlgError:
        return None
    if not np.allclose(mat @ pi, pi, atol=1e-8):
        return None
    if abs(pi.sum() - 1.0) > 1e-6 or np.min(pi) < -1e-8:
        return None
    pi = np.maximum(pi, 0.0)
    pi = pi / pi.sum()
    return np.tile(pi.reshape(n, 1), (1, n))


def calculus_limit(mat: np.ndarray, error: float = 1e-10, max_iters: int = 5000) -> np.ndarray:
    """Power-method limit with Cesàro fallback (Saaty ANP / SuperDecisions calculus)."""
    mat = np.asarray(mat, dtype=float)
    n = len(mat)
    start_pow = max(20 * n * n + 10, 1)
    # Square to start_pow
    power = mat.copy()
    count = 1
    while count <= start_pow:
        power = power @ power
        mmax = np.max(np.abs(power))
        if mmax != 0:
            power = power / mmax
        count *= 2
    if np.max(np.abs(power)) == 0:
        return hierarchy_formula(mat)
    # Walk forward looking for repeated columns
    prev = column_normalize(power)
    cur = prev
    for _ in range(max_iters):
        cur = column_normalize(mat @ cur)
        if np.max(np.abs(cur - prev)) < error:
            return cur
        prev = cur
    return cesaro_limit(mat)


def hierarchy_formula(mat: np.ndarray) -> np.ndarray:
    """Sum of higher powers for a hierarchy (nilpotent after n steps)."""
    mat = np.asarray(mat, dtype=float)
    n = len(mat)
    summ = mat.copy()
    this = mat.copy()
    for _ in range(n - 2):
        this = this @ mat
        summ = summ + this
    return column_normalize(summ)


def priority_from_limit_ref(limit: np.ndarray) -> np.ndarray:
    return normalize_vec(limit.sum(axis=1))


# ---------------------------------------------------------------------------
# AHP tree closed form
# ---------------------------------------------------------------------------


def ahp_tree_global(
    criterion_weights: np.ndarray,
    alt_local: np.ndarray,
) -> np.ndarray:
    """Global alt priorities: ``alt_local @ criterion_weights`` (columns = alts per criterion).

    ``alt_local`` shape [n_alts, n_criteria]; ``criterion_weights`` length n_criteria.
    """
    criterion_weights = normalize_vec(np.asarray(criterion_weights, dtype=float))
    alt_local = np.asarray(alt_local, dtype=float)
    return normalize_vec(alt_local @ criterion_weights)


# ---------------------------------------------------------------------------
# Row sensitivity family F (US 8,423,500 Def. 5)
# ---------------------------------------------------------------------------


def row_adjust_F(
    mat: np.ndarray,
    row: int,
    p: float,
    p0: float = 0.5,
    cluster_nodes: Sequence[int] | None = None,
) -> np.ndarray:
    """Apply the patent piecewise family F to one row (cluster-normalized)."""
    mat = np.asarray(mat, dtype=float).copy()
    n = len(mat)
    if cluster_nodes is None:
        cluster_nodes = list(range(n))
    cluster_nodes = list(cluster_nodes)
    if row not in cluster_nodes:
        raise ValueError("row must be in cluster_nodes")
    for c in range(n):
        total = float(np.sum(np.abs(mat[cluster_nodes, c])))
        if total != 0:
            mat[cluster_nodes, c] /= total
        orig = mat[row, c]
        if orig == 0 or orig == 1:
            if total != 0:
                mat[cluster_nodes, c] *= total
            continue
        if p < p0:
            scalar = p / p0
            mat[row, c] *= scalar
            for r in cluster_nodes:
                if r != row:
                    mat[r, c] *= (1.0 - mat[row, c]) / (1.0 - orig)
        else:
            scalar = (1.0 - p) / (1.0 - p0)
            mat[row, c] = 1.0 - scalar * (1.0 - mat[row, c])
            for r in cluster_nodes:
                if r != row:
                    mat[r, c] *= scalar
        if total != 0:
            mat[cluster_nodes, c] *= total
    return mat


# ---------------------------------------------------------------------------
# Group aggregation (Aczél–Saaty geometric mean)
# ---------------------------------------------------------------------------


def geom_mean_pairwise(
    matrices: Sequence[np.ndarray],
    weights: Sequence[float] | None = None,
) -> np.ndarray:
    """Elementwise weighted geometric mean of reciprocal pairwise matrices."""
    mats = [np.asarray(m, dtype=float) for m in matrices]
    if not mats:
        raise ValueError("no matrices")
    n = mats[0].shape[0]
    if weights is None:
        weights = [1.0] * len(mats)
    w = np.asarray(weights, dtype=float)
    w = w / w.sum()
    out = np.ones((n, n), dtype=float)
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            vals = np.array([m[i, j] for m in mats], dtype=float)
            # Skip zeros (missing) in the product
            mask = vals > 0
            if not np.any(mask):
                out[i, j] = 0.0
                continue
            ww = w[mask]
            ww = ww / ww.sum()
            out[i, j] = float(np.exp(np.sum(ww * np.log(vals[mask]))))
    return out


def fraction_vec(values: Sequence[float | Fraction]) -> np.ndarray:
    return np.array([float(Fraction(v)) for v in values], dtype=float)
