from __future__ import annotations

import json
import zipfile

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


@pytest.mark.parametrize("agree", [True, False])
def test_legacy_archive_upgrades_once(tmp_path, agree):
    api, ids = _legacy_model()
    a, b, r = ids["alts"], ids["benefits"], ids["risks"]
    price = {f"{a}|{b}": 4, f"{a}|{r}": 8, f"{b}|{r}": 2}
    upkeep = {a: 0.8, b: 0.2} if agree else {a: 0.5, b: 0.5}
    data, network, vp = _with_legacy_judgments(api, ids, price, upkeep)
    legacy = tmp_path / "legacy.smanp"
    with zipfile.ZipFile(legacy, "w") as archive:
        archive.writestr("model.json", json.dumps(dict(data, version=1)))
        for doc in api.decision.documents:
            archive.writestr(f"documents/{doc.id}.md", "Legacy context")
    original = legacy.read_bytes()

    loaded = DecisionAPI()
    decision = loaded.open(legacy)
    key = f"clusters:{network}:{ids['costs']}"
    assert len(decision.migration_notes) == (0 if agree else 1)
    assert decision.root.comparison_methods == {key: "pairwise" if agree else "direct"}
    before = loaded.local_priority(key, vp)
    if agree:
        assert before == pytest.approx({a: 8 / 11, b: 2 / 11, r: 1 / 11})
    else:
        # Average A/B to 2, retaining A/R = 8 and B/R = 2. For a 3x3
        # reciprocal matrix the principal vector equals normalized row means
        # (geometric), even though the three ratios are inconsistent.
        raw = {a: 16 ** (1 / 3), b: 1, r: 16 ** (-1 / 3)}
        assert before == pytest.approx({k: v / sum(raw.values()) for k, v in raw.items()})

    upgraded = tmp_path / "upgraded.smanp"
    loaded.save(upgraded)
    assert legacy.read_bytes() == original
    with zipfile.ZipFile(upgraded) as archive:
        model = json.loads(archive.read("model.json"))
    assert model["version"] == 4
    assert model["plugins"][0]["id"] == "smmaths.methods"
    assert set(model["networks"][network]["judgments"]) == {key}
    reopened = DecisionAPI()
    again = reopened.open(upgraded)
    assert again.document_bodies == {doc.id: "Legacy context" for doc in api.decision.documents}
    assert again.migration_notes == []
    assert again.root.judgments == decision.root.judgments
    assert again.root.comparison_methods == decision.root.comparison_methods
    assert reopened.local_priority(key, vp) == pytest.approx(before)


def test_migration_visits_network_outside_active_survey_tree():
    from smanp.survey import build_survey

    source, ids = _legacy_model()
    a, b, r = ids["alts"], ids["benefits"], ids["risks"]
    legacy, nid, vp = _with_legacy_judgments(
        source, ids, {f"{a}|{b}": 4, f"{a}|{r}": 8, f"{b}|{r}": 2}, {a: 4, b: 1}
    )
    host = DecisionAPI()
    host.new("Root")
    node = host.add_node(host.add_cluster("Criteria").id, "Cost")
    data = host.decision.to_dict()
    data["view_points"] = legacy["view_points"]
    data["subnetwork_mode"] = "v2"
    data["v1_subnetworks"] = {node.id: nid}
    data["networks"].update(legacy["networks"])

    host.decision = Decision.from_dict(data)
    child = host.decision.network(nid)
    key = child.comparison_key_clusters(ids["costs"])
    assert set(child.judgments) == {key}
    assert child.judgments[key][vp] == {f"{a}|{b}": 4, f"{a}|{r}": 8, f"{b}|{r}": 2}
    with pytest.raises(ValueError, match="inactive network"):
        build_survey(host, network_id=nid)
