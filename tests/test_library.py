from __future__ import annotations

from pathlib import Path

import pytest

from smanp.library import DecisionAPI
from smanp.methods import registry


def test_zip_round_trip(tmp_path: Path) -> None:
    api = DecisionAPI()
    api.new("Fleet")
    api.set_context_markdown("# Hello\n\nWorld")
    alt = api.add_alternative("Electric", "Battery vans")
    api.add_attachment("notes.txt", b"hello", owner=f"alt:{alt.id}")
    path = tmp_path / "fleet.smanp"
    api.save(path)

    api2 = DecisionAPI()
    api2.open(path)
    assert api2.decision.name == "Fleet"
    assert api2.get_context_markdown().startswith("# Hello")
    alts = api2.decision.root.alternatives_cluster().nodes
    assert len(alts) == 1
    assert alts[0].name == "Electric"
    assert len(api2.decision.attachments) == 1


def test_manifest_drops_unlisted_bodies(tmp_path: Path) -> None:
    api = DecisionAPI()
    api.new("X")
    doc = api.add_document("Extra", "body")
    orphan_id = doc.id
    api.decision.documents = [d for d in api.decision.documents if d.id != orphan_id]
    path = tmp_path / "x.smanp"
    api.save(path)
    api2 = DecisionAPI()
    api2.open(path)
    assert orphan_id not in api2.decision.document_bodies


def test_unique_names() -> None:
    api = DecisionAPI()
    api.new("X")
    api.add_view_point("Ops")
    with pytest.raises(ValueError):
        api.add_view_point("Ops")
    api.add_alternative("A")
    with pytest.raises(ValueError):
        api.add_alternative("A")


def test_view_point_description_reorder_and_attachments() -> None:
    api = DecisionAPI()
    api.new("X")
    # Decision.new seeds a Default view point.
    default = api.decision.view_points[0]
    ops = api.add_view_point("Operations", "Fleet **ops** lens.")
    finance = api.add_view_point("Finance")
    api.update_view_point(finance.id, description="Budget focus.")
    api.add_attachment("notes.txt", b"n", owner=f"vp:{ops.id}")
    api.reorder_view_points([finance.id, ops.id, default.id])
    names = [vp.name for vp in api.decision.view_points]
    assert names == ["Finance", "Operations", "Default"]
    assert api.decision.view_point(ops.id).description.startswith("Fleet")
    assert len(api.viewpoint_attachments(ops.id)) == 1
    api.remove_view_point(ops.id)
    assert api.viewpoint_attachments(ops.id) == []
    assert [vp.name for vp in api.decision.view_points] == ["Finance", "Default"]


def test_reorder_and_remove_alternative_attachments() -> None:
    api = DecisionAPI()
    api.new("X")
    a = api.add_alternative("Electric")
    b = api.add_alternative("Hybrid")
    c = api.add_alternative("Diesel")
    api.add_attachment("notes.txt", b"n", owner=f"alt:{a.id}")
    api.reorder_alternatives([c.id, a.id, b.id])
    names = [n.name for n in api.decision.root.alternatives_cluster().nodes]
    assert names == ["Diesel", "Electric", "Hybrid"]
    assert len(api.alternative_attachments(a.id)) == 1
    api.remove_alternative(a.id)
    assert api.alternative_attachments(a.id) == []
    assert all(att.owner != f"alt:{a.id}" for att in api.decision.attachments)
    assert [n.name for n in api.decision.root.alternatives_cluster().nodes] == [
        "Diesel",
        "Hybrid",
    ]


def test_subnetwork_indexes() -> None:
    api = DecisionAPI()
    api.new("X")
    api.set_subnetwork_mode("v2")
    costs = api.add_cluster("Costs")
    price = api.add_node(costs.id, "Price")
    alt = api.add_alternative("Electric")
    conn = api.connect(price.id, alt.id)
    child = api.create_subnetwork(connection_id=conn.id)
    assert api.decision.v2_subnetworks[conn.id] == child.id
    assert not api.decision.v1_subnetworks


def test_missing_viewpoint_equal_weights() -> None:
    api = DecisionAPI()
    api.new("X")
    costs = api.add_cluster("Costs")
    price = api.add_node(costs.id, "Price")
    a = api.add_alternative("Electric")
    b = api.add_alternative("Hybrid")
    api.connect(price.id, a.id)
    api.connect(price.id, b.id)
    key = api.decision.root.list_comparisons()[0]["key"]
    # No judgment stored for this view point
    vp = api.add_view_point("Finance")
    result = api.local_priority(key, vp.id)
    assert abs(result[a.id] - 0.5) < 1e-9
    assert abs(result[b.id] - 0.5) < 1e-9


@pytest.mark.parametrize(
    "method_id,payload_builder",
    [
        (
            "pairwise",
            lambda a, b: {f"{a}|{b}": 3.0},
        ),
        (
            "simplified",
            lambda a, b: {f"{a}|{b}": 1},
        ),
        (
            "direct",
            lambda a, b: {a: 0.7, b: 0.3},
        ),
        (
            "ranking",
            lambda a, b: [a, b],
        ),
        (
            "ranking-ties",
            lambda a, b: {a: 1, b: 2},
        ),
        (
            "ratings",
            lambda a, b: {a: "high", b: "low"},
        ),
    ],
)
def test_local_priority_methods(method_id, payload_builder) -> None:
    api = DecisionAPI()
    api.new("X")
    api.add_rating_scale("Default", {"low": 0.2, "high": 0.8})
    costs = api.add_cluster("Costs")
    price = api.add_node(costs.id, "Price")
    a = api.add_alternative("Electric")
    b = api.add_alternative("Hybrid")
    api.connect(price.id, a.id)
    api.connect(price.id, b.id)
    key = api.decision.root.list_comparisons()[0]["key"]
    api.set_comparison_method(key, method_id)
    vp = api.decision.view_points[0].id
    payload = payload_builder(a.id, b.id)
    api.set_judgment(key, vp, payload)
    result = api.local_priority(key, vp)
    assert set(result) == {a.id, b.id}
    assert abs(sum(result.values()) - 1.0) < 1e-8
    assert all(v >= 0 for v in result.values())
    assert method_id in {m.id for m in registry.list_methods()}


def test_cluster_comparisons_are_with_respect_to_a_source_cluster() -> None:
    api = DecisionAPI()
    api.new("X")
    costs = api.add_cluster("Costs")
    benefits = api.add_cluster("Benefits")
    price = api.add_node(costs.id, "Price")
    upkeep = api.add_node(costs.id, "Upkeep")
    quality = api.add_node(benefits.id, "Quality")
    a = api.add_alternative("Electric")
    b = api.add_alternative("Hybrid")
    # Costs nodes link into Alternatives and Benefits (Upkeep only into Alternatives):
    # one cluster comparison w.r.t. Costs over the union {Alternatives, Benefits}.
    api.connect(price.id, a.id)
    api.connect(price.id, b.id)
    api.connect(price.id, quality.id)
    api.connect(upkeep.id, a.id)
    api.connect(quality.id, a.id)

    root = api.decision.root
    cluster_comps = [c for c in root.list_comparisons() if c["kind"] == "clusters"]
    # Only Costs has 2+ destination clusters; Benefits feeds Alternatives only.
    assert [c["source_cluster_id"] for c in cluster_comps] == [costs.id]
    assert cluster_comps[0]["label"] == "Clusters w.r.t. Costs"

    costs_key = root.comparison_key_clusters(costs.id)
    assert costs_key == f"clusters:{root.id}:{costs.id}"
    assert set(api.comparison_options(root.id, costs_key)) == {
        root.alternatives_cluster().id,
        benefits.id,
    }

    api.set_comparison_method(costs_key, "simplified")
    assert root.comparison_methods[costs_key] == "simplified"

    with pytest.raises(KeyError):
        api.comparison_options(root.id, f"clusters:{root.id}")
    with pytest.raises(KeyError):
        api.comparison_options(root.id, f"clusters:{root.id}:{price.id}")  # a node, not a cluster


def test_cluster_weights_renormalize_for_nodes_with_fewer_links() -> None:
    from smanp.synthesis.engine import _column_cluster_weights, _scale_supermatrix, _build_unscaled, node_order

    api = DecisionAPI()
    api.new("X")
    costs = api.add_cluster("Costs")
    benefits = api.add_cluster("Benefits")
    price = api.add_node(costs.id, "Price")
    upkeep = api.add_node(costs.id, "Upkeep")
    quality = api.add_node(benefits.id, "Quality")
    a = api.add_alternative("Electric")
    b = api.add_alternative("Hybrid")
    for src in (price.id, upkeep.id):
        api.connect(src, a.id)
        api.connect(src, b.id)
    api.connect(price.id, quality.id)  # Upkeep does not link into Benefits
    api.connect(quality.id, a.id)
    api.connect(quality.id, b.id)
    root = api.decision.root
    alts = root.alternatives_cluster().id
    vp = api.decision.view_points[0].id
    key = root.comparison_key_clusters(costs.id)
    api.set_comparison_method(key, "direct")
    api.set_judgment(key, vp, {alts: 0.75, benefits.id: 0.25})

    lp = lambda k, v: api.local_priority(k, v)  # noqa: E731
    cols = _column_cluster_weights(root, lp, vp)
    order = [n.id for _, n in node_order(root)]
    assert cols[order.index(price.id)] == cols[order.index(upkeep.id)]  # one vector per cluster

    scaled = _scale_supermatrix(root, _build_unscaled(root, lp, vp), lp, vp)
    alt_rows = [order.index(a.id), order.index(b.id)]
    benefit_rows = [order.index(quality.id)]
    price_col, upkeep_col = order.index(price.id), order.index(upkeep.id)
    assert scaled[alt_rows, price_col].sum() == pytest.approx(0.75)
    assert scaled[benefit_rows, price_col].sum() == pytest.approx(0.25)
    # Upkeep only reaches Alternatives: the vector renormalizes to 1 there.
    assert scaled[alt_rows, upkeep_col].sum() == pytest.approx(1.0)
    assert scaled[benefit_rows, upkeep_col].sum() == pytest.approx(0.0)



def test_rating_scale_api() -> None:
    api = DecisionAPI()
    api.new("X")
    scale = api.add_rating_scale("Verbal", {"poor": 0.1, "good": 0.8})
    assert scale in api.decision.rating_scales
    api.update_rating_scale(scale.id, name="Verbal 2", words={"poor": 0.2, "excellent": 1.0})
    updated = api.decision.rating_scale(scale.id)
    assert updated.name == "Verbal 2"
    assert updated.words == {"poor": 0.2, "excellent": 1.0}
    other = api.add_rating_scale("Other")
    api.delete_rating_scale(scale.id)
    assert scale.id not in {s.id for s in api.decision.rating_scales}
    assert api.decision.rating_scale(other.id).id == other.id


def test_v2_child_feeds_connection_priorities() -> None:
    """A v2 child on Price→Alternatives replaces that connection's local priorities."""
    api = DecisionAPI()
    api.new("V2Feed")
    api.set_subnetwork_mode("v2")
    costs = api.add_cluster("Costs")
    price = api.add_node(costs.id, "Price")
    a = api.add_alternative("Electric")
    b = api.add_alternative("Hybrid")
    conn = api.connect(price.id, a.id)
    api.connect(price.id, b.id)
    # Parent judgment would prefer Electric.
    vp = api.decision.view_points[0].id
    key = api.decision.root.comparison_key_node_cluster(
        price.id, api.decision.root.alternatives_cluster().id
    )
    api.set_comparison_method(key, "direct")
    api.set_judgment(key, vp, {a.id: 0.9, b.id: 0.1})

    child = api.create_subnetwork(connection_id=conn.id)
    # Child: Goal → Alternatives preferring Hybrid.
    gcl = api.add_cluster("Goal", network_id=child.id)
    goal = api.add_node(gcl.id, "Goal", network_id=child.id)
    ca = api.add_alternative("Electric", network_id=child.id)
    cb = api.add_alternative("Hybrid", network_id=child.id)
    api.connect(goal.id, ca.id, network_id=child.id)
    api.connect(goal.id, cb.id, network_id=child.id)
    ckey = child.comparison_key_node_cluster(goal.id, child.alternatives_cluster().id)
    api.set_comparison_method(ckey, "direct", network_id=child.id)
    api.set_judgment(ckey, vp, {ca.id: 0.2, cb.id: 0.8}, network_id=child.id)

    result = api.synthesize()
    assert result["scores"]["Hybrid"] > result["scores"]["Electric"]


@pytest.mark.usefixtures("review_example_code")
def test_node_inverted_api_round_trip(tmp_path) -> None:
    from pathlib import Path

    api = DecisionAPI()
    api.new("Inv")
    cl = api.add_cluster("C")
    node = api.add_node(cl.id, "Risk")
    api.set_node_inverted(node.id, True)
    api.set_node_interpreter(node.id, "np.where(x >= 0.1, x, 0)")
    api.set_node_combiner(node.id, "custom", expr="sum(inputs.values())")
    api.set_network_interpreter("x")
    path = Path(tmp_path) / "inv.smanp"
    api.save(path)
    api2 = DecisionAPI()
    api2.open(path)
    _, n2 = api2.decision.root.find_node(node.id)
    assert n2.is_inverted is True
    assert "np.where" in n2.interpreter
    assert n2.combiner == "custom"
    assert api2.decision.root.interpreter == "x"
