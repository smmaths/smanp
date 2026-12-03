"""Patent row-sensitivity, influence, and Definition-5 properties."""

from __future__ import annotations

import numpy as np
import pytest
from pyanp.limitmatrix import calculus, priority_from_limit
from pyanp.rowsens import calcp0, influence_marginal, row_adjust

from tests.calc.conftest import assert_mat_close, assert_vec_close, load_golden
from tests.calc.oracles import reference as ref

pytestmark = pytest.mark.calc


def test_patent_2node_limit_priorities() -> None:
    g = load_golden("patent_rowsens_2node.yaml")
    W = np.asarray(g["inputs"]["W"], dtype=float)
    for p, key in ((0.1, "limit_priority_p0_1"), (0.9, "limit_priority_p0_9")):
        adj = row_adjust(W, 0, p, None, p0mode=0.5)
        assert_mat_close(adj, ref.row_adjust_F(W, 0, p, p0=0.5), atol=1e-12)
        pri = priority_from_limit(calculus(adj))
        assert_vec_close(pri, g["expected"][key], atol=1e-9)


def test_patent_4node_original_and_computed() -> None:
    g = load_golden("patent_rowsens_4node.yaml")
    W = np.asarray(g["inputs"]["W"], dtype=float)
    alts = g["inputs"]["alt_nodes"]
    pri = priority_from_limit(calculus(W))
    alt = pri[alts] / pri[alts].sum()
    assert_vec_close(alt, g["expected"]["original_alt_scores"], atol=5e-6)
    for p, key in ((0.1, "computed_A_p0_1_alt_scores"), (0.9, "computed_A_p0_9_alt_scores")):
        adj = row_adjust(W, 0, p, cluster_nodes=[0, 1], p0mode=0.5)
        pri = priority_from_limit(calculus(adj))
        alt = pri[alts] / pri[alts].sum()
        assert_vec_close(alt, g["expected"][key], atol=5e-6)


def test_definition5_properties() -> None:
    rng = np.random.default_rng(0)
    for _ in range(8):
        n = 4
        mat = rng.random((n, n))
        mat = mat / mat.sum(axis=0, keepdims=True)
        # Force a trivial column (unit entry)
        mat[:, 0] = 0.0
        mat[1, 0] = 1.0
        row = 2
        p0 = 0.5
        # W(p0) == W
        assert_mat_close(ref.row_adjust_F(mat, row, p0, p0=p0), mat, atol=1e-12)
        # Trivial columns unchanged
        adj = ref.row_adjust_F(mat, row, 0.9, p0=p0)
        assert_vec_close(adj[:, 0], mat[:, 0], atol=1e-12)
        # Zeros stay zeros
        mat2 = mat.copy()
        mat2[row, 2] = 0.0
        # renormalize col 2 among non-row? keep as structural zero on row
        adj0 = ref.row_adjust_F(mat2, row, 0.2, p0=p0)
        assert adj0[row, 2] == 0.0
        # Row entries nondecreasing in p for non-trivial columns
        low = ref.row_adjust_F(mat, row, 0.2, p0=p0)
        high = ref.row_adjust_F(mat, row, 0.8, p0=p0)
        for c in range(n):
            if mat[row, c] not in (0.0, 1.0):
                assert high[row, c] >= low[row, c] - 1e-12


def test_smart_p0_equal_derivatives() -> None:
    from pyanp.exmats import supermatrix_ex
    from pyanp.limitmatrix import normalize

    mat = normalize(supermatrix_ex("4x4ex1"))
    row, alt = 0, 2
    p0 = float(calcp0(mat, row, None, mat[row, 0], p0mode=alt))
    left = influence_marginal(mat, row, left_or_right=-1, p0mode=p0)
    right = influence_marginal(mat, row, left_or_right=+1, p0mode=p0)
    assert left[alt] == pytest.approx(right[alt], rel=1e-3, abs=1e-4)
