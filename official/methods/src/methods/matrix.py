"""Shared pairwise matrix construction. Uses the host numerical libraries."""

import numpy as np
from pyanp.priority import pri_eigen

from smanp.plugin import Invalid


def pairwise_weights(pairs, option_ids):
    index = {oid: i for i, oid in enumerate(option_ids)}
    size = len(option_ids)
    mat = np.zeros((size, size), dtype=float)
    np.fill_diagonal(mat, 1.0)
    for (left, right), ratio in pairs.items():
        i, j = index[left], index[right]
        if ratio <= 0:
            raise Invalid("Pairwise ratios must be positive")
        mat[i, j] = ratio
        mat[j, i] = 1.0 / ratio
    vec = np.asarray(pri_eigen(mat, use_harker=True), dtype=float)
    return {oid: float(vec[i]) for i, oid in enumerate(option_ids)}
