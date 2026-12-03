"""Supermatrix construction and limit-matrix verification."""

from __future__ import annotations

import warnings

import numpy as np
import pytest
from pyanp.limitmatrix import (
    CalculusConvergenceWarning,
    calculus,
    cesaro,
    hiearhcy_formula,
    limit_newhierarchy,
    limit_sinks,
)

from tests.calc.conftest import assert_mat_close, assert_vec_close, load_golden
from tests.calc.oracles import reference as ref

pytestmark = pytest.mark.calc


def test_port_pyanp_calculus_3x3() -> None:
    mat = np.array([[0.3, 0.2, 0.4], [0.1, 0.5, 0.5], [0.6, 0.3, 0.1]])
    expected = np.array(
        [
            [0.29411765, 0.29411765, 0.29411765],
            [0.38235294, 0.38235294, 0.38235294],
            [0.32352941, 0.32352941, 0.32352941],
        ]
    )
    assert_mat_close(calculus(mat), expected, atol=1e-7)
    assert_mat_close(ref.calculus_limit(mat), expected, atol=1e-5)


def test_hierarchy_formula_and_agreement() -> None:
    mat = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
    expected = np.array([[0.0, 0.0, 0.0], [0.5, 0.0, 0.0], [0.5, 1.0, 0.0]])
    assert_mat_close(hiearhcy_formula(mat), expected, atol=1e-12)
    assert_mat_close(ref.hierarchy_formula(mat), expected, atol=1e-12)


def test_limit_sinks_and_newhierarchy_ports() -> None:
    mat = np.array([[0.3, 0.2, 0.4], [0.1, 0.5, 0.5], [0.6, 0.3, 0.1]])
    expected = np.array(
        [
            [0.29411765, 0.29411765, 0.29411765],
            [0.38235294, 0.38235294, 0.38235294],
            [0.32352941, 0.32352941, 0.32352941],
        ]
    )
    assert_mat_close(limit_sinks(mat), expected, atol=1e-7)
    assert_mat_close(limit_newhierarchy(mat), expected, atol=1e-7)


def test_cesaro_cycle_and_calculus_fallback_warning() -> None:
    mat = np.array([[0.0, 1.0], [1.0, 0.0]])
    expected = np.full((2, 2), 0.5)
    assert_mat_close(cesaro(mat), expected, atol=1e-10)
    assert_mat_close(ref.cesaro_limit(mat), expected, atol=1e-8)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        result = calculus(mat, max_iters=50)
        assert any(issubclass(w.category, CalculusConvergenceWarning) for w in caught)
    assert_mat_close(result, expected, atol=1e-8)


def test_hamburger_weighted_limit_priorities() -> None:
    g = load_golden("superdecisions_hamburger_tables_1_5.yaml")
    W = np.asarray(g["inputs"]["weighted_supermatrix"], dtype=float)
    lim = calculus(W)
    from pyanp.limitmatrix import priority_from_limit

    pri = priority_from_limit(lim)
    assert_vec_close(
        pri,
        g["expected"]["limiting_priorities"],
        atol=g["tolerance"]["limiting_priorities"],
    )
    alt = pri[:3] / pri[:3].sum()
    assert_vec_close(alt, g["expected"]["alt_normalized"], atol=g["tolerance"]["alt_normalized"])
    # Reference oracle agrees within iterative tolerance
    assert_vec_close(ref.priority_from_limit_ref(ref.calculus_limit(W))[:3], pri[:3], atol=5e-4)
