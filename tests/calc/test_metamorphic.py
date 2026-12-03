"""Hypothesis metamorphic / invariance properties."""

from __future__ import annotations

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from smanp.methods.builtins import DirectMethod, PairwiseMethod
from tests.calc.conftest import assert_vec_close
from tests.calc.oracles import reference as ref

pytestmark = pytest.mark.calc


@given(st.floats(min_value=1.0, max_value=9.0, allow_nan=False, allow_infinity=False))
@settings(max_examples=40, deadline=None)
def test_pairwise_reciprocal_inversion(a: float) -> None:
    ids = ["A", "B"]
    p_ab = PairwiseMethod().local_priority({"A|B": a}, ids)
    p_ba = PairwiseMethod().local_priority({"A|B": 1.0 / a}, ids)
    assert_vec_close([p_ab["A"], p_ab["B"]], [p_ba["B"], p_ba["A"]], atol=1e-10)


@given(
    st.lists(
        st.floats(min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False),
        min_size=2,
        max_size=6,
    )
)
@settings(max_examples=40, deadline=None)
def test_direct_scale_invariance(scores: list[float]) -> None:
    if sum(scores) <= 0:
        return
    ids = [f"o{i}" for i in range(len(scores))]
    payload = {i: s for i, s in zip(ids, scores)}
    base = DirectMethod().local_priority(payload, ids)
    scaled = DirectMethod().local_priority({k: 3.0 * v for k, v in payload.items()}, ids)
    assert_vec_close(list(base.values()), list(scaled.values()), atol=1e-12)


@given(st.integers(min_value=2, max_value=5), st.integers(min_value=0, max_value=10))
@settings(max_examples=30, deadline=None)
def test_relabel_permutation_direct(n: int, seed: int) -> None:
    rng = np.random.default_rng(seed)
    scores = rng.random(n) + 0.01
    ids = [f"n{i}" for i in range(n)]
    payload = {i: float(s) for i, s in zip(ids, scores)}
    base = DirectMethod().local_priority(payload, ids)
    perm = rng.permutation(n)
    ids_p = [ids[i] for i in perm]
    payload_p = {ids_p[j]: payload[ids[perm[j]]] for j in range(n)}
    # After permute of labels keeping values, priorities follow labels
    got = DirectMethod().local_priority(payload_p, ids_p)
    for i, oid in enumerate(ids):
        assert got[oid] == pytest.approx(base[oid], abs=1e-12)


def test_ahp_tree_closed_form_matches_reference() -> None:
    crit = np.array([0.5, 0.3, 0.2])
    # columns = criteria, rows = alts
    alt_local = np.array(
        [
            [0.7, 0.2, 0.6],
            [0.3, 0.8, 0.4],
        ],
        dtype=float,
    )
    # Wait: ahp_tree_global expects alt_local [n_alts, n_criteria]
    g = ref.ahp_tree_global(crit, alt_local)
    hand = alt_local @ (crit / crit.sum())
    hand = hand / hand.sum()
    assert_vec_close(g, hand, atol=1e-12)
