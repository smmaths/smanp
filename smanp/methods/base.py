from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Callable

import numpy as np


class JudgmentMethod(ABC):
    id: str
    label: str

    @abstractmethod
    def validate(self, payload: Any, option_ids: list[str]) -> None:
        ...

    @abstractmethod
    def local_priority(
        self,
        payload: Any | None,
        option_ids: list[str],
        *,
        prefer: float = 3.0,
        strongly_prefer: float = 7.0,
        rating_scale: dict[str, float] | None = None,
    ) -> dict[str, float]:
        ...

    def widget_factory(self) -> Callable | None:
        return None


def normalize(scores: dict[str, float]) -> dict[str, float]:
    total = float(sum(max(0.0, v) for v in scores.values()))
    if total <= 0:
        n = len(scores) or 1
        return {k: 1.0 / n for k in scores}
    return {k: max(0.0, v) / total for k, v in scores.items()}


def equal_weights(option_ids: list[str]) -> dict[str, float]:
    if not option_ids:
        return {}
    w = 1.0 / len(option_ids)
    return {oid: w for oid in option_ids}


def saaty_matrix_from_upper(
    pairs: dict[tuple[str, str], float],
    option_ids: list[str],
    *,
    missing: float = 0.0,
) -> np.ndarray:
    """Build a reciprocal Saaty matrix from upper-triangle judgments.

    Missing pairs are filled with ``missing`` (default 0), which marks an
    incomplete comparison for Harker's method / incomplete LLSM. The old
    fill-with-1 convention treated missing judgments as indifference.
    """
    n = len(option_ids)
    mat = np.full((n, n), float(missing), dtype=float)
    np.fill_diagonal(mat, 1.0)
    index = {oid: i for i, oid in enumerate(option_ids)}
    for (a, b), value in pairs.items():
        i, j = index[a], index[b]
        val = float(value)
        if val == 0:
            raise ValueError("Pairwise value cannot be zero")
        mat[i, j] = val
        mat[j, i] = 1.0 / val
    return mat


def pairwise_has_missing(mat: np.ndarray) -> bool:
    """True if any off-diagonal entry is zero (incomplete judgment)."""
    off = np.asarray(mat, dtype=float).copy()
    np.fill_diagonal(off, 1.0)
    return bool(np.any(off == 0.0))
