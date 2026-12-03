"""Group judgment / priority aggregation (Aczél–Saaty, Forman–Peniwati)."""

from __future__ import annotations

from typing import Sequence

import numpy as np

from smanp.methods.base import normalize


def geometric_mean_pairwise_matrices(
    matrices: Sequence[np.ndarray],
    weights: Sequence[float] | None = None,
) -> np.ndarray:
    """Aczél–Saaty (1983): elementwise geometric mean preserves reciprocity.

    ``matrices`` are reciprocal Saaty matrices of equal shape. Missing entries
    (zeros) are skipped in the product for that cell.
    """
    mats = [np.asarray(m, dtype=float) for m in matrices]
    if not mats:
        raise ValueError("no matrices")
    n = mats[0].shape[0]
    if weights is None:
        w = np.ones(len(mats), dtype=float)
    else:
        w = np.asarray(weights, dtype=float)
    if float(w.sum()) <= 0:
        w = np.ones(len(mats), dtype=float)
    w = w / w.sum()
    out = np.ones((n, n), dtype=float)
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            vals = np.array([m[i, j] for m in mats], dtype=float)
            mask = vals > 0
            if not np.any(mask):
                out[i, j] = 0.0
                continue
            ww = w[mask]
            ww = ww / ww.sum()
            out[i, j] = float(np.exp(np.sum(ww * np.log(vals[mask]))))
    return out


def arithmetic_mean_priorities(
    priority_dicts: Sequence[dict[str, float]],
    weights: Sequence[float] | None = None,
) -> dict[str, float]:
    """Forman–Peniwati: aggregate individual priorities by arithmetic mean."""
    if not priority_dicts:
        return {}
    if weights is None:
        w = [1.0] * len(priority_dicts)
    else:
        w = [max(0.0, float(x)) for x in weights]
    wsum = sum(w) or float(len(w))
    wn = [x / wsum for x in w]
    keys: set[str] = set()
    for d in priority_dicts:
        keys.update(d)
    out = {
        k: sum(float(d.get(k, 0.0)) * wt for d, wt in zip(priority_dicts, wn, strict=True))
        for k in keys
    }
    return normalize(out)
