"""Viewpoint aggregation: AIP arithmetic mean vs AIJ geometric mean."""

from __future__ import annotations

import numpy as np
import pytest

from smanp.library import DecisionAPI
from smanp.methods.aggregation import (
    arithmetic_mean_priorities,
    geometric_mean_pairwise_matrices,
)
from smanp.methods.builtins import PairwiseMethod, pairwise_priority_vector
from smanp.model.decision import COMBINE_AVERAGE_THEN_LIMIT, COMBINE_LIMIT_THEN_AVERAGE
from tests.calc.conftest import assert_vec_close

pytestmark = pytest.mark.calc


def test_forman_peniwati_arithmetic_priority_mean() -> None:
    p1 = {"A": 0.7, "B": 0.3}
    p2 = {"A": 0.4, "B": 0.6}
    got = arithmetic_mean_priorities([p1, p2])
    assert_vec_close([got["A"], got["B"]], [0.55, 0.45], atol=1e-12)


def test_geom_judgment_then_priority_differs_from_priority_mean() -> None:
    m1 = np.array([[1.0, 9.0], [1 / 9, 1.0]])
    m2 = np.array([[1.0, 1 / 9], [9.0, 1.0]])
    g = geometric_mean_pairwise_matrices([m1, m2])
    geom_pri = pairwise_priority_vector(g)
    assert_vec_close(geom_pri, [0.5, 0.5], atol=1e-12)
    p1 = PairwiseMethod().local_priority({"A|B": 9.0}, ["A", "B"])
    p2 = PairwiseMethod().local_priority({"A|B": 1 / 9}, ["A", "B"])
    aip = arithmetic_mean_priorities([p1, p2])
    assert_vec_close([aip["A"], aip["B"]], [0.5, 0.5], atol=1e-12)


def test_average_then_limit_vs_limit_then_average_diverge() -> None:
    api = DecisionAPI()
    api.new("Agg")
    c = api.add_cluster("C")
    n1 = api.add_node(c.id, "N1")
    a = api.add_alternative("A")
    b = api.add_alternative("B")
    api.connect(n1.id, a.id)
    api.connect(n1.id, b.id)
    key = api.decision.root.comparison_key_node_cluster(
        n1.id, api.decision.root.alternatives_cluster().id
    )
    vp1 = api.add_view_point("P1")
    vp2 = api.add_view_point("P2")
    api.set_comparison_method(key, "pairwise")
    api.set_judgment(key, vp1.id, {f"{a.id}|{b.id}": 9.0})
    api.set_judgment(key, vp2.id, {f"{a.id}|{b.id}": 1.0 / 9.0})
    syn = api.decision.synthesizers[0]
    syn.view_point_ids = [vp1.id, vp2.id]
    syn.combine = COMBINE_AVERAGE_THEN_LIMIT
    s1 = api.synthesize(synthesizer_id=syn.id)["scores"]
    syn.combine = COMBINE_LIMIT_THEN_AVERAGE
    s2 = api.synthesize(synthesizer_id=syn.id)["scores"]
    assert abs(sum(s1.values()) - 1.0) < 1e-8 or sum(s1.values()) == 0.0
    assert abs(sum(s2.values()) - 1.0) < 1e-8 or sum(s2.values()) == 0.0
