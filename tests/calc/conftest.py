"""Helpers for the calculation verification suite."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest
import yaml

GOLDENS = Path(__file__).parent / "goldens"


def load_golden(name: str) -> dict[str, Any]:
    path = GOLDENS / name
    if not path.suffix:
        path = path.with_suffix(".yaml")
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def assert_vec_close(
    actual,
    expected,
    *,
    atol: float | None = None,
    rtol: float = 0.0,
    decimals: int | None = None,
    reason: str = "",
) -> None:
    """Tolerance policy: exact 1e-12, iterative 1e-9, published half ULP of last digit."""
    a = np.asarray(actual, dtype=float)
    e = np.asarray(expected, dtype=float)
    if decimals is not None:
        # Half a unit in the last published decimal place
        atol = 0.5 * 10 ** (-decimals)
    if atol is None:
        atol = 1e-9
    msg = reason or "vector mismatch"
    np.testing.assert_allclose(a, e, rtol=rtol, atol=atol, err_msg=msg)


def assert_mat_close(actual, expected, *, atol: float = 1e-9, reason: str = "") -> None:
    assert_vec_close(actual, expected, atol=atol, reason=reason or "matrix mismatch")


@pytest.fixture
def goldens_dir() -> Path:
    return GOLDENS
