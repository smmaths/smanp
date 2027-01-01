"""Shared pairwise matrix construction. Uses the host numerical libraries."""

import numpy as np

from smanp.plugin import Invalid


def pairwise_weights(pairs, option_ids):
    index = {oid: i for i, oid in enumerate(option_ids)}
    size = len(option_ids)
    mat = np.zeros((size, size), dtype=float)
    np.fill_diagonal(mat, 1.0)
    for (left, right), ratio in pairs.items():
        value = float(ratio)
        if value == 0:
            raise Invalid("Pairwise ratios must be nonzero")
        i, j = index[left], index[right]
        mat[i, j] = value
        mat[j, i] = 1.0 / value
    return _principal(mat, option_ids)


def _principal(mat, option_ids):
    """Principal eigenvector. Missing pairs stay zero so Harker can fill them."""
    work = np.array(mat, dtype=float, copy=True)
    missing = work == 0
    np.fill_diagonal(missing, False)
    for i in range(len(work)):
        work[i, i] += float(np.count_nonzero(missing[i]))
    values, vectors = np.linalg.eig(work)
    index = int(np.argmax(values.real))
    vec = np.abs(vectors[:, index].real)
    total = float(vec.sum())
    if not np.isfinite(total) or total <= 0:
        vec = np.ones(len(option_ids), dtype=float)
        total = float(len(option_ids))
    vec = vec / total
    return {oid: float(vec[i]) for i, oid in enumerate(option_ids)}
