from __future__ import annotations

from pathlib import Path

import pytest

from smanp.library import DecisionAPI
from smanp.model.decision import (
    BINDING_MULTIPLY,
    BINDING_POWER,
    BINDING_RAW,
    FORMULA_ADDITIVE,
    FORMULA_CUSTOM,
    FORMULA_NONE,
    INVERT_NORMAL,
    INVERT_PROBABILISTIC,
)
from smanp.synthesis.formula import (
    FormulaError,
    bind_host_value,
    combine_additive,
    combine_custom,
    eval_expression,
)


def test_mode_toggle_persists_both_indexes(tmp_path: Path) -> None:
    api = DecisionAPI()
    api.new("Mode")
    api.set_subnetwork_mode("v1")
    host_cluster = api.add_cluster("Hosts")
    host = api.add_node(host_cluster.id, "Benefits")
    api.add_alternative("A")
    child = api.create_subnetwork(parent_node_id=host.id)
    assert api.decision.v1_subnetworks[host.id] == child.id

    api.set_subnetwork_mode("v2")
    assert api.decision.subnetwork_mode == "v2"
    assert api.decision.v1_subnetworks[host.id] == child.id

    path = tmp_path / "mode.smanp"
    api.save(path)
    api2 = DecisionAPI()
    api2.open(path)
    assert api2.decision.subnetwork_mode == "v2"
    assert api2.decision.v1_subnetworks[host.id] == child.id
    api2.set_subnetwork_mode("v1")
    assert api2.decision.v1_subnetworks[host.id] == child.id


def test_v1_create_delete_and_breadcrumb() -> None:
    api = DecisionAPI()
    api.new("Nest")
    api.set_subnetwork_mode("v1")
    api.add_alternative("Car")
    outer = api.add_cluster("Outer")
    host = api.add_node(outer.id, "Benefits")
    child = api.create_subnetwork(parent_node_id=host.id, name="Benefits factors")
    crumbs = api.network_breadcrumb(child.id)
    assert crumbs[0][0] == api.decision.root.id
    assert crumbs[-1][0] == child.id
    assert any(label == "Benefits" for _, label in crumbs)

    mid = api.add_cluster("Mid", network_id=child.id)
    nested_host = api.add_node(mid.id, "Quality", network_id=child.id)
    leaf = api.create_subnetwork(
        parent_node_id=nested_host.id,
        name="Quality factors",
        network_id=child.id,
    )
    deep = api.network_breadcrumb(leaf.id)
    assert len(deep) >= 3
    assert deep[0][0] == api.decision.root.id
    assert deep[-1][0] == leaf.id

    api.delete_subnetwork(parent_node_id=nested_host.id)
    assert nested_host.id not in api.decision.v1_subnetworks


def test_leaf_alternatives_sync_across_siblings() -> None:
    api = DecisionAPI()
    api.new("LeafAlts")
    api.set_subnetwork_mode("v1")
    for name in ("American", "European"):
        api.add_alternative(name)
    merits = api.add_cluster("Merits")
    b = api.add_node(merits.id, "Benefits")
    c = api.add_node(merits.id, "Costs")
    nb = api.create_subnetwork(parent_node_id=b.id)
    nc = api.create_subnetwork(parent_node_id=c.id)
    assert not api.decision.root.alternatives_cluster().nodes
    assert api.uses_leaf_alternatives()

    names_b = [n.name for n in api.decision.network(nb.id).alternatives_cluster().nodes]
    names_c = [n.name for n in api.decision.network(nc.id).alternatives_cluster().nodes]
    assert names_b == names_c == ["American", "European"]

    api.add_alternative("Japanese")
    for leaf_id in (nb.id, nc.id):
        assert [n.name for n in api.decision.network(leaf_id).alternatives_cluster().nodes] == [
            "American",
            "European",
            "Japanese",
        ]


def test_formula_expression_edges() -> None:
    assert abs(eval_expression("Benefits - Costs", {"Benefits": 0.6, "Costs": 0.2}) - 0.4) < 1e-9
    assert abs(eval_expression("(A + B) * 2", {"A": 1.0, "B": 0.5}) - 3.0) < 1e-9
    assert abs(eval_expression("-Risks", {"Risks": 0.3}) + 0.3) < 1e-9
    assert abs(eval_expression("Host.1 + Host_2", {"Host.1": 1.0, "Host_2": 2.0}) - 3.0) < 1e-9
    with pytest.raises(FormulaError):
        eval_expression("Benefits +", {"Benefits": 1.0})


def test_binder_matrix_unit() -> None:
    assert abs(bind_host_value(0.5, 0.25, BINDING_MULTIPLY) - 0.125) < 1e-12
    assert abs(
        bind_host_value(0.5, 0.25, BINDING_MULTIPLY, inverted=True, invert_mode=INVERT_NORMAL)
        - (-0.5 * 0.25)
    ) < 1e-12
    assert abs(
        bind_host_value(
            0.5, 0.25, BINDING_MULTIPLY, inverted=True, invert_mode=INVERT_PROBABILISTIC
        )
        - (0.5 * 0.25)
    ) < 1e-12
    assert abs(
        bind_host_value(0.5, 0.25, BINDING_POWER, inverted=True, invert_mode=INVERT_NORMAL)
        - ((1.0 / 0.5) ** 0.25)
    ) < 1e-9
    assert abs(
        bind_host_value(
            0.4, 0.5, BINDING_POWER, inverted=True, invert_mode=INVERT_PROBABILISTIC
        )
        - ((0.6) ** 0.5)
    ) < 1e-9
    assert abs(
        bind_host_value(0.7, 1.0, BINDING_RAW, inverted=True, invert_mode=INVERT_NORMAL) - (-0.7)
    ) < 1e-12
    assert abs(
        bind_host_value(
            0.7, 1.0, BINDING_RAW, inverted=True, invert_mode=INVERT_PROBABILISTIC
        )
        - 0.3
    ) < 1e-12


def test_additive_matches_custom_with_inverted_flag() -> None:
    hosts = {"Benefits": 0.6, "Costs": 0.4}
    alts = {
        "Benefits": {"A": 0.7, "B": 0.3},
        "Costs": {"A": 0.2, "B": 0.8},
    }
    names = ["A", "B"]
    inverted = {"Benefits": False, "Costs": True}
    add = combine_additive(
        hosts,
        alts,
        names,
        host_inverted=inverted,
        formula_invert_mode=INVERT_NORMAL,
    )
    custom = combine_custom(
        "Benefits + Costs",
        hosts,
        alts,
        names,
        formula_binding=BINDING_MULTIPLY,
        host_inverted=inverted,
        formula_invert_mode=INVERT_NORMAL,
    )
    for name in names:
        assert abs(add[name] - custom[name]) < 1e-9
    assert add["A"] > add["B"]


def test_invert_by_flag_not_by_name() -> None:
    """Renaming a host away from Costs still inverts when the flag is set."""
    hosts = {"Alpha": 0.5, "Beta": 0.5}
    alts = {
        "Alpha": {"Good": 0.8, "Bad": 0.2},
        "Beta": {"Good": 0.1, "Bad": 0.9},
    }
    names = ["Good", "Bad"]
    add = combine_additive(
        hosts,
        alts,
        names,
        host_inverted={"Alpha": False, "Beta": True},
        formula_invert_mode=INVERT_NORMAL,
    )
    assert add["Good"] > add["Bad"]


def test_is_inverted_and_invert_mode_round_trip(tmp_path: Path) -> None:
    api = DecisionAPI()
    api.new("RT")
    api.set_subnetwork_mode("v1")
    api.add_alternative("A")
    cl = api.add_cluster("Hosts")
    host = api.add_node(cl.id, "Costs")
    child = api.create_subnetwork(parent_node_id=host.id)
    api.set_subnetwork_inverted(inverted=True, parent_node_id=host.id)
    syn = api.add_synthesizer(
        "BOCR",
        formula_kind=FORMULA_CUSTOM,
        formula_expr="Benefits + Costs",
        formula_binding=BINDING_MULTIPLY,
        formula_invert_mode=INVERT_PROBABILISTIC,
    )
    path = tmp_path / "rt.smanp"
    api.save(path)
    api2 = DecisionAPI()
    api2.open(path)
    _, loaded_host = api2.decision.root.find_node(host.id)
    assert loaded_host.is_inverted is True
    # Legacy Network.is_inverted is no longer written.
    loaded_child = api2.decision.network(child.id)
    assert loaded_child.is_inverted is False
    loaded = api2.decision.synthesizer(syn.id)
    assert loaded.formula_invert_mode == INVERT_PROBABILISTIC
    assert loaded.formula_binding == BINDING_MULTIPLY
    std = api2.decision.standard_synthesizer()
    assert std.formula_kind == FORMULA_NONE


def _assert_scores_close(a: dict[str, float], b: dict[str, float], tol: float = 1e-9) -> None:
    assert set(a) == set(b)
    for name in a:
        assert abs(a[name] - b[name]) < tol


def test_v1_prepared_session_remix_matches_synthesize() -> None:
    from smanp.library import PreparedSynthesisSession
    from smanp.model.decision import COMBINE_LIMIT_THEN_AVERAGE

    api = DecisionAPI()
    api.new("V1Hosts")
    api.set_subnetwork_mode("v1")
    a = api.add_alternative("Electric")
    b = api.add_alternative("Hybrid")
    goal_cl = api.add_cluster("Goal")
    goal = api.add_node(goal_cl.id, "Goal")
    merits = api.add_cluster("Merits")
    benefits = api.add_node(merits.id, "Benefits")
    costs = api.add_node(merits.id, "Costs")
    api.connect(goal.id, benefits.id)
    api.connect(goal.id, costs.id)
    nb = api.create_subnetwork(parent_node_id=benefits.id)
    nc = api.create_subnetwork(parent_node_id=costs.id)
    api.set_subnetwork_inverted(inverted=True, parent_node_id=costs.id)

    vp0 = api.decision.view_points[0].id
    vp1 = api.add_view_point("Finance").id
    root = api.decision.root
    host_key = root.comparison_key_node_cluster(goal.id, merits.id)
    api.set_judgment(host_key, vp0, {f"{benefits.id}|{costs.id}": 5.0})
    api.set_judgment(host_key, vp1, {f"{benefits.id}|{costs.id}": 1 / 5.0})

    for child_id, prefer_electric in ((nb.id, True), (nc.id, False)):
        child = api.decision.network(child_id)
        factors = api.add_cluster("Factors", network_id=child_id)
        factor = api.add_node(factors.id, "Factor", network_id=child_id)
        alts = child.alternatives_cluster()
        by_name = {n.name: n.id for n in alts.nodes}
        leaf_a, leaf_b = by_name["Electric"], by_name["Hybrid"]
        api.connect(factor.id, leaf_a, network_id=child_id)
        api.connect(factor.id, leaf_b, network_id=child_id)
        key = child.comparison_key_node_cluster(factor.id, alts.id)
        for vp, strength in ((vp0, 5.0), (vp1, 3.0)):
            ratio = strength if prefer_electric else 1.0 / strength
            api.set_judgment(
                key, vp, {f"{leaf_a}|{leaf_b}": ratio}, network_id=child_id
            )

    weight_sets = [
        {vp0: 50.0, vp1: 50.0},
        {vp0: 90.0, vp1: 10.0},
        {vp0: 15.0, vp1: 85.0},
    ]
    for combine in ("average_then_limit", COMBINE_LIMIT_THEN_AVERAGE):
        syn = api.add_synthesizer(
            f"V1-{combine}",
            view_point_ids=[vp0, vp1],
            view_point_weights=weight_sets[0],
            combine=combine,
            formula_kind=FORMULA_ADDITIVE,
        )
        session = PreparedSynthesisSession()
        for weights in weight_sets:
            preview = api.synthesize_preview(
                syn.id,
                view_point_ids=[vp0, vp1],
                view_point_weights=weights,
                include_networks=False,
                session=session,
            )
            assert preview["networks"] == []
            api.update_synthesizer(syn.id, view_point_weights=weights)
            expected = api.synthesize(syn.id)["scores"]
            _assert_scores_close(expected, preview["scores"])
            session.clear()

        session = PreparedSynthesisSession()
        api.synthesize_preview(
            syn.id,
            view_point_ids=[vp0, vp1],
            view_point_weights=weight_sets[0],
            session=session,
        )
        warmed = dict(session.prepared_by_net)
        assert warmed
        api.synthesize_preview(
            syn.id,
            view_point_ids=[vp0, vp1],
            view_point_weights=weight_sets[1],
            session=session,
        )
        for net_id, prepared in warmed.items():
            assert session.prepared_by_net[net_id] is prepared


def test_v2_ignores_formulas() -> None:
    api = DecisionAPI()
    api.new("V2")
    costs = api.add_cluster("Costs")
    price = api.add_node(costs.id, "Price")
    a = api.add_alternative("Electric")
    b = api.add_alternative("Hybrid")
    api.connect(price.id, a.id)
    api.connect(price.id, b.id)
    vp = api.decision.view_points[0].id
    key = api.decision.root.comparison_key_node_cluster(
        price.id, api.decision.root.alternatives_cluster().id
    )
    api.set_judgment(key, vp, {f"{a.id}|{b.id}": 5.0})

    syn = api.add_synthesizer(
        "WouldBeFormula",
        formula_kind=FORMULA_CUSTOM,
        formula_expr="Benefits + Costs",
    )
    result = api.synthesize(syn.id)
    assert set(result["scores"]) == {"Electric", "Hybrid"}
    assert result["scores"]["Electric"] > result["scores"]["Hybrid"]


def test_car_purchase_bcr_example_ranks() -> None:
    path = Path(__file__).resolve().parents[1] / "examples" / "CarPurchase-BCR.smanp"
    if not path.exists():
        pytest.skip("CarPurchase-BCR.smanp not built")
    api = DecisionAPI()
    api.open(path)
    assert api.decision.subnetwork_mode == "v1"
    syn = api.decision.synthesizer_by_name("BCR Ideal")
    assert syn is not None
    assert syn.formula_kind == FORMULA_CUSTOM
    assert syn.formula_expr.replace(" ", "") == "Benefits+Costs+Risks"
    result = api.synthesize(syn.id)
    names = [r["name"] for r in result["ranks"]]
    assert names[0] == "Japanese"
    assert names[-1] == "American"

    add = api.add_synthesizer("Additive check", formula_kind=FORMULA_ADDITIVE)
    add_res = api.synthesize(add.id)
    for name in result["scores"]:
        assert abs(result["scores"][name] - add_res["scores"][name]) < 1e-9
