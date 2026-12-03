"""Local priority goldens and engine consistency checks."""

from __future__ import annotations

import numpy as np
import pytest
from pyanp.priority import pri_eigen, pri_llsm

from smanp.methods.aggregation import geometric_mean_pairwise_matrices
from smanp.methods.base import saaty_matrix_from_upper
from smanp.methods.builtins import (
    DirectMethod,
    PairwiseMethod,
    RankingMethod,
    RankingWithTiesMethod,
    RatingsMethod,
    pairwise_consistency,
    pairwise_priority_vector,
)
from tests.calc.conftest import assert_vec_close, load_golden
from tests.calc.oracles import reference as ref

pytestmark = pytest.mark.calc


def test_closed_form_2x2_pairwise() -> None:
    for a in (2.0, 3.0, 5.0, 9.0):
        mat = np.array([[1.0, a], [1.0 / a, 1.0]])
        expected = ref.closed_form_2x2(a)
        got = PairwiseMethod().local_priority({"A|B": a}, ["A", "B"])
        assert_vec_close([got["A"], got["B"]], expected, atol=1e-12)
        assert_vec_close(ref.pri_eigen_ref(mat), expected, atol=1e-12)


def test_consistent_matrix_recovers_generator() -> None:
    w = np.array([0.6, 0.3, 0.1])
    mat = np.outer(w, 1.0 / w)
    got = pairwise_priority_vector(mat)
    assert_vec_close(got, w, atol=1e-12)
    assert_vec_close(ref.pri_llsm_ref(mat), w, atol=1e-12)


def test_pyanp_llsm_port_decimals() -> None:
    # Port of pyanp test_pri_llsm expected vectors (7 decimals)
    from pyanp.priority import utmrowlist_to_npmatrix

    mat = utmrowlist_to_npmatrix([2, 4, 3])
    assert_vec_close(pri_llsm(mat), [0.5584245, 0.3196183, 0.1219572], atol=5e-8)
    assert_vec_close(ref.pri_llsm_ref(mat), pri_llsm(mat), atol=1e-9)


def test_incomplete_harker_and_bozoki() -> None:
    from pyanp.priority import utmrowlist_to_npmatrix

    mat = utmrowlist_to_npmatrix([2, 6, 0])
    # Built via SMAnp matrix helper (zeros for missing)
    pairs = {("A", "B"): 2.0, ("A", "C"): 6.0}
    sm = saaty_matrix_from_upper(pairs, ["A", "B", "C"])
    assert sm[1, 2] == 0.0 and sm[2, 1] == 0.0
    assert_vec_close(pairwise_priority_vector(sm, method="eigen"), [0.6, 0.3, 0.1], atol=1e-9)
    assert_vec_close(pairwise_priority_vector(sm, method="llsm"), [0.6, 0.3, 0.1], atol=1e-9)
    assert_vec_close(ref.pri_llsm_incomplete_ref(mat), [0.6, 0.3, 0.1], atol=1e-9)


def test_consistency_ratio_wealth_of_nations() -> None:
    g = load_golden("saaty2008_wealth_of_nations.yaml")
    mat = np.asarray(g["inputs"]["pairwise"], dtype=float)
    cons = pairwise_consistency(mat)
    assert_vec_close([cons["CR"]], [g["expected"]["CR"]], atol=g["tolerance"]["CR"])
    vec = pri_eigen(mat)
    assert_vec_close(vec, g["expected"]["eigenvector"], atol=g["tolerance"]["eigenvector"])


def test_direct_ranking_ratings_formulas() -> None:
    ids = ["a", "b", "c"]
    assert_vec_close(
        list(DirectMethod().local_priority({"a": 2, "b": 1, "c": 1}, ids).values()),
        [0.5, 0.25, 0.25],
        atol=1e-12,
    )
    ranking = RankingMethod().local_priority(["a", "b", "c"], ids)
    assert ranking["a"] > ranking["b"] > ranking["c"]
    ties = RankingWithTiesMethod().local_priority({"a": 1, "b": 1, "c": 2}, ids)
    assert ties["a"] == pytest.approx(ties["b"])
    assert ties["a"] > ties["c"]
    ratings = RatingsMethod().local_priority(
        {"a": "good", "b": "fair", "c": "poor"},
        ids,
        rating_scale={"good": 1.0, "fair": 0.5, "poor": 0.0},
    )
    assert ratings["a"] > ratings["b"] > ratings["c"]


def test_aczel_saaty_geom_mean_reciprocity() -> None:
    m1 = np.array([[1.0, 2.0, 4.0], [0.5, 1.0, 2.0], [0.25, 0.5, 1.0]])
    m2 = np.array([[1.0, 3.0, 5.0], [1 / 3, 1.0, 2.0], [0.2, 0.5, 1.0]])
    g = geometric_mean_pairwise_matrices([m1, m2])
    # Reciprocity
    for i in range(3):
        for j in range(3):
            if g[i, j] != 0:
                assert g[i, j] * g[j, i] == pytest.approx(1.0, abs=1e-12)
    # Unanimity
    assert_vec_close(geometric_mean_pairwise_matrices([m1, m1]), m1, atol=1e-12)
    # Matches reference oracle
    assert_vec_close(g, ref.geom_mean_pairwise([m1, m2]), atol=1e-12)
