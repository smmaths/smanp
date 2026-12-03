"""Influence plugin wrappers including kind=limit."""

from __future__ import annotations

import pytest

from smanp.analysis.plugins.influence import InfluenceAnalysis
from smanp.library import DecisionAPI

pytestmark = pytest.mark.calc


def _tiny_api() -> DecisionAPI:
    api = DecisionAPI()
    api.new("Inf")
    c = api.add_cluster("C")
    n = api.add_node(c.id, "N")
    a = api.add_alternative("A")
    b = api.add_alternative("B")
    api.connect(n.id, a.id)
    api.connect(n.id, b.id)
    key = api.decision.root.comparison_key_node_cluster(
        n.id, api.decision.root.alternatives_cluster().id
    )
    api.set_comparison_method(key, "direct")
    vp = api.decision.view_points[0]
    api.set_judgment(key, vp.id, {a.id: 0.7, b.id: 0.3})
    return api


def test_influence_kinds_smoke() -> None:
    api = _tiny_api()
    plugin = InfluenceAnalysis()
    for kind in ("fixed", "rank", "marginal", "limit"):
        out = plugin.run(api, synthesizer_id=None, options={"kind": kind})
        assert out["kind"] == kind
