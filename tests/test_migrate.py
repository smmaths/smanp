from __future__ import annotations

import pytest

from smanp.library import DecisionAPI
from smanp.model.decision import Decision


def _legacy_model():
    """Costs nodes link into different subsets of {Alternatives, Benefits, Risks}."""
    api = DecisionAPI()
    api.new("X")
    costs = api.add_cluster("Costs")
    benefits = api.add_cluster("Benefits")
    risks = api.add_cluster("Risks")
    price = api.add_node(costs.id, "Price")
    upkeep = api.add_node(costs.id, "Upkeep")
    quality = api.add_node(benefits.id, "Quality")
    delay = api.add_node(risks.id, "Delay")
    a = api.add_alternative("Electric")
    b = api.add_alternative("Hybrid")
    for src in (price.id, upkeep.id):
        api.connect(src, a.id)
        api.connect(src, b.id)
        api.connect(src, quality.id)
    api.connect(price.id, delay.id)  # Upkeep does not link into Risks
    for src in (quality.id, delay.id):
        api.connect(src, a.id)
        api.connect(src, b.id)
    root = api.decision.root
    ids = {
        "alts": root.alternatives_cluster().id,
        "benefits": benefits.id,
        "risks": risks.id,
        "costs": costs.id,
        "price": price.id,
        "upkeep": upkeep.id,
    }
    return api, ids


def _with_legacy_judgments(api, ids, price_payload, upkeep_payload):
    data = api.decision.to_dict()
    net = next(iter(data["networks"].values()))
    vp = api.decision.view_points[0].id
    p_key = f"clusters:{net['id']}:{ids['price']}"
    u_key = f"clusters:{net['id']}:{ids['upkeep']}"
    net["judgments"] = {p_key: {vp: price_payload}, u_key: {vp: upkeep_payload}}
    net["comparison_methods"] = {p_key: "pairwise", u_key: "direct"}
    return data, net["id"], vp


def test_consistent_per_node_cluster_weights_migrate_losslessly() -> None:
    api, ids = _legacy_model()
    alts, ben, risk = ids["alts"], ids["benefits"], ids["risks"]
    # Price: Alternatives 4x Benefits, 8x Risks (Benefits 2x Risks). Upkeep: the
    # same vector restricted to {Alternatives, Benefits} -> 0.8 / 0.2.
    price = {f"{alts}|{ben}": 4.0, f"{alts}|{risk}": 8.0, f"{ben}|{risk}": 2.0}
    data, net_id, vp = _with_legacy_judgments(api, ids, price, {alts: 0.8, ben: 0.2})

    decision = Decision.from_dict(data)
    net = decision.root
    new_key = f"clusters:{net_id}:{ids['costs']}"
    assert decision.migration_notes == []
    assert set(k for k in net.judgments if k.startswith("clusters:")) == {new_key}
    assert net.comparison_methods[new_key] == "pairwise"
    assert net.judgments[new_key][vp] == price


def test_disagreeing_per_node_cluster_weights_merge_with_a_note() -> None:
    api, ids = _legacy_model()
    alts, ben, risk = ids["alts"], ids["benefits"], ids["risks"]
    price = {f"{alts}|{ben}": 4.0, f"{alts}|{risk}": 8.0, f"{ben}|{risk}": 2.0}
    # Upkeep says Alternatives 1x Benefits; Price says 4x.
    data, net_id, vp = _with_legacy_judgments(api, ids, price, {alts: 0.5, ben: 0.5})

    decision = Decision.from_dict(data)
    net = decision.root
    new_key = f"clusters:{net_id}:{ids['costs']}"
    assert len(decision.migration_notes) == 1
    assert "Costs" in decision.migration_notes[0]
    assert "300%" in decision.migration_notes[0]
    assert net.comparison_methods[new_key] == "direct"
    merged = net.judgments[new_key][vp]
    assert sum(merged.values()) == pytest.approx(1.0)
    assert 1.0 < merged[alts] / merged[ben] < 4.0
    assert merged[alts] > merged[ben] > merged[risk]
