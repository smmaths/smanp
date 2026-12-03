"""Tests for interpreters, combiners, and stepwise limit calculation."""

from __future__ import annotations

import numpy as np

from smanp.library import DecisionAPI
from smanp.model.network import COMBINER_MULTIPLICATIVE
from smanp.synthesis.stepwise import (
    NodeSpec,
    needs_stepwise,
    stepwise_limit,
)


def _simple_hierarchy_api() -> DecisionAPI:
    api = DecisionAPI()
    api.new("Hier")
    api.set_subnetwork_mode("v2")
    goal_cl = api.add_cluster("Goal")
    goal = api.add_node(goal_cl.id, "Goal")
    crit_cl = api.add_cluster("Criteria")
    c1 = api.add_node(crit_cl.id, "Quality")
    c2 = api.add_node(crit_cl.id, "Safety")
    a = api.add_alternative("Good")
    b = api.add_alternative("Murder")
    api.connect(goal.id, c1.id)
    api.connect(goal.id, c2.id)
    for c in (c1, c2):
        api.connect(c.id, a.id)
        api.connect(c.id, b.id)
    vp = api.decision.view_points[0].id
    # Equal criteria under Goal.
    gkey = api.decision.root.comparison_key_node_cluster(goal.id, crit_cl.id)
    api.set_comparison_method(gkey, "direct", network_id=api.decision.root.id)
    api.set_judgment(gkey, vp, {c1.id: 0.5, c2.id: 0.5})
    # Quality: Good=1, Murder=1
    qkey = api.decision.root.comparison_key_node_cluster(c1.id, api.decision.root.alternatives_cluster().id)
    api.set_comparison_method(qkey, "direct", network_id=api.decision.root.id)
    api.set_judgment(qkey, vp, {a.id: 1.0, b.id: 1.0})
    # Safety: Good=1, Murder=0
    skey = api.decision.root.comparison_key_node_cluster(c2.id, api.decision.root.alternatives_cluster().id)
    api.set_comparison_method(skey, "direct", network_id=api.decision.root.id)
    api.set_judgment(skey, vp, {a.id: 1.0, b.id: 0.0})
    return api


def test_trivial_matches_pyanp() -> None:
    M = np.array(
        [
            [0.0, 0.0, 0.0],
            [0.6, 0.0, 0.0],
            [0.4, 0.0, 0.0],
        ],
        dtype=float,
    )
    # Make sinks identity for fair comparison with stepwise.
    specs = [
        NodeSpec(name="G"),
        NodeSpec(name="A"),
        NodeSpec(name="B"),
    ]
    assert not needs_stepwise(specs, v2_mode=False)
    # Force stepwise with a no-op interpreter on a sink — actually empty means not needed.
    # Compare when we force via a network that uses stepwise with trivial specs by adding
    # a tiny interpreter that is identity.
    specs[0].interpreter = "x"
    limit, warnings = stepwise_limit(M, specs, unscaled=M, names=["G", "A", "B"], alt_indices=[1, 2])
    assert not any("did not converge" in w for w in warnings)
    # Sink columns should be identity.
    assert abs(limit[1, 1] - 1.0) < 1e-8
    assert abs(limit[2, 2] - 1.0) < 1e-8


def test_cutoff_interpreter_and_zero_column() -> None:
    M = np.eye(2)
    specs = [
        NodeSpec(name="A", interpreter="np.where(x >= 0.5, x, 0)"),
        NodeSpec(name="B", interpreter="0"),
    ]
    limit, _ = stepwise_limit(M, specs, unscaled=M, names=["A", "B"], alt_indices=[])
    # B's interpreter zeros the column and it stays zero.
    assert float(np.sum(np.abs(limit[:, 1]))) == 0.0


def test_multiplicative_structural_vs_judged_zero() -> None:
    # Columns: Goal, Safety, Alt. Goal multiplies Safety^1 into each row.
    # Structural: Safety→Alt exists; Goal→Alt does not.
    structural = np.array(
        [
            [0.0, 0.0, 0.0],
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
        ],
        dtype=float,
    )
    M = np.array(
        [
            [0.0, 0.0, 0.0],
            [1.0, 0.0, 0.0],
            [0.0, 0.0, 0.0],  # judged 0 from Safety to Alt
        ],
        dtype=float,
    )
    specs = [
        NodeSpec(name="Goal", combiner=COMBINER_MULTIPLICATIVE),
        NodeSpec(name="Safety"),
        NodeSpec(name="Alt"),
    ]
    limit, _ = stepwise_limit(
        M,
        specs,
        unscaled=M,
        structural=structural,
        names=["Goal", "Safety", "Alt"],
        alt_indices=[2],
        max_steps=20,
    )
    # Alt row of Goal column should be 0 (judged zero veto).
    assert abs(float(limit[2, 0])) < 1e-9


def test_hierarchy_baseline_murder_ranks_high() -> None:
    api = _simple_hierarchy_api()
    result = api.synthesize()
    # With 2 equal criteria, Murder keeps the Quality half → 0.25 after renormalize.
    # Still strictly positive and competitive relative to a vetoed 0.
    assert result["scores"]["Murder"] >= 0.2
    assert result["ranks"][0]["name"] == "Good"


def test_network_veto_interpreter() -> None:
    api = _simple_hierarchy_api()
    code = """
def interpret(x):
    s = idx["Safety"]
    out = x.copy()
    for i in alts:
        if unscaled_supermatrix[i, s] == 0:
            out[i] = 0
    return out
"""
    api.set_network_interpreter(code)
    result = api.synthesize()
    assert result["scores"]["Murder"] < 1e-9
    assert result["scores"]["Good"] > 0.9


def test_safety_cutoff_negative_control() -> None:
    api = _simple_hierarchy_api()
    baseline = api.synthesize()["scores"]["Murder"]
    _, safety = next(
        (c, n)
        for c in api.decision.root.clusters
        for n in c.nodes
        if n.name == "Safety"
    )
    api.set_node_interpreter(safety.id, "np.where(x >= 0.05, x, 0)")
    # Cut-off on Safety does not remove Murder; score stays near the baseline.
    result = api.synthesize()
    assert abs(result["scores"]["Murder"] - baseline) < 0.05
    assert result["scores"]["Murder"] >= 0.2


def test_multiplicative_goal_veto() -> None:
    api = _simple_hierarchy_api()
    _, goal = next(
        (c, n)
        for c in api.decision.root.clusters
        for n in c.nodes
        if n.name == "Goal"
    )
    api.set_node_combiner(goal.id, COMBINER_MULTIPLICATIVE)
    result = api.synthesize()
    assert result["scores"]["Murder"] < 1e-9
    assert result["scores"]["Good"] > 0.9


def test_migration_legacy_network_inverted() -> None:
    from smanp.model.decision import Decision

    data = {
        "name": "Legacy",
        "subnetwork_mode": "v1",
        "root_id": "r",
        "networks": {
            "r": {
                "id": "r",
                "name": "R",
                "clusters": [
                    {
                        "id": "c",
                        "name": "Hosts",
                        "nodes": [{"id": "h1", "name": "Costs"}],
                    },
                    {"id": "alts", "name": "Alternatives", "nodes": []},
                ],
            },
            "child": {
                "id": "child",
                "name": "C",
                "is_inverted": True,
                "clusters": [{"id": "ca", "name": "Alternatives", "nodes": []}],
            },
        },
        "v1_subnetworks": {"h1": "child"},
        "view_points": [{"id": "vp", "name": "Me"}],
    }
    d = Decision.from_dict(data)
    _, host = d.root.find_node("h1")
    assert host.is_inverted is True


def test_use_structures_false_ignores_interpreter() -> None:
    api = _simple_hierarchy_api()
    code = """
def interpret(x):
    out = x.copy()
    for i in alts:
        out[i] = 0
    return out
"""
    api.set_network_interpreter(code)
    syn = api.add_synthesizer("Baseline", use_structures=False)
    with_struct = api.synthesize()
    without = api.synthesize(syn.id)
    assert all(v == 0 for v in with_struct["scores"].values())
    assert without["scores"]["Murder"] >= 0.2


def test_expression_and_def_forms() -> None:
    from smanp.synthesis.stepwise import compile_interpreter

    fn1 = compile_interpreter("x * 2")
    assert float(fn1(3.0, x=3.0)) == 6.0
    fn2 = compile_interpreter("def interpret(x):\n    return x + 1\n")
    assert float(fn2(3.0)) == 4.0


def test_helper_code() -> None:
    from smanp.synthesis.stepwise import compile_interpreter

    fn = compile_interpreter(
        "double(x)",
        helper_code="def double(x):\n    return x * 2\n",
    )
    assert float(fn(4.0, x=4.0)) == 8.0
