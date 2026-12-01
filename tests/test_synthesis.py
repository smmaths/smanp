from __future__ import annotations

from pathlib import Path

import pytest

from smanp.cli.main import main
from smanp.library import DecisionAPI
from smanp.model.decision import COMBINE_LIMIT_THEN_AVERAGE, STANDARD_SYNTHESIZER_NAME


def _tiny_hierarchy(api: DecisionAPI) -> tuple[str, str, str]:
    """Criteria → two alts, with pairwise favoring Electric over Hybrid."""
    costs = api.add_cluster("Costs")
    price = api.add_node(costs.id, "Price")
    a = api.add_alternative("Electric")
    b = api.add_alternative("Hybrid")
    api.connect(price.id, a.id)
    api.connect(price.id, b.id)
    vp = api.decision.view_points[0].id
    key = api.decision.root.comparison_key_node_cluster(price.id, api.decision.root.alternatives_cluster().id)
    api.set_judgment(key, vp, {f"{a.id}|{b.id}": 5.0})
    return vp, a.id, b.id


def test_standard_synthesizer_always_present() -> None:
    api = DecisionAPI()
    api.new("X")
    synths = api.list_synthesizers()
    assert len(synths) == 1
    assert synths[0].name == STANDARD_SYNTHESIZER_NAME
    assert synths[0].locked
    with pytest.raises(ValueError):
        api.remove_synthesizer(synths[0].id)


def test_synthesizer_round_trip(tmp_path: Path) -> None:
    api = DecisionAPI()
    api.new("X")
    vp = api.add_view_point("Finance")
    syn = api.add_synthesizer(
        "Finance only",
        view_point_ids=[vp.id],
        combine=COMBINE_LIMIT_THEN_AVERAGE,
        limit_method="limit_sinks",
    )
    path = tmp_path / "syn.smanp"
    api.save(path)
    api2 = DecisionAPI()
    api2.open(path)
    names = {s.name for s in api2.list_synthesizers()}
    assert STANDARD_SYNTHESIZER_NAME in names
    loaded = api2.decision.synthesizer(syn.id)
    assert loaded.view_point_ids == [vp.id]
    assert loaded.combine == COMBINE_LIMIT_THEN_AVERAGE
    assert loaded.limit_method == "limit_sinks"


def test_synthesize_sums_to_one() -> None:
    api = DecisionAPI()
    api.new("Fleet")
    _tiny_hierarchy(api)
    result = api.synthesize()
    scores = result["scores"]
    assert set(scores) == {"Electric", "Hybrid"}
    assert abs(sum(scores.values()) - 1.0) < 1e-8
    assert scores["Electric"] > scores["Hybrid"]
    assert result["ranks"][0]["name"] == "Electric"


def test_synthesize_includes_matrices() -> None:
    api = DecisionAPI()
    api.new("Fleet")
    _tiny_hierarchy(api)
    result = api.synthesize()
    nets = result["networks"]
    assert len(nets) == 1
    pack = nets[0]
    labels = pack["labels"]
    assert "Electric" in labels
    assert "Price" in labels
    n = len(labels)
    for key in ("unscaled", "scaled", "limit"):
        mat = pack[key]
        assert len(mat) == n
        assert all(len(row) == n for row in mat)
    # Unscaled should place Price → Electric preference in the alts block
    i_price = labels.index("Price")
    i_electric = labels.index("Electric")
    i_hybrid = labels.index("Hybrid")
    assert pack["unscaled"][i_electric][i_price] > pack["unscaled"][i_hybrid][i_price]


def test_weighted_view_points_change_scores() -> None:
    api = DecisionAPI()
    api.new("Fleet")
    vp0, a_id, b_id = _tiny_hierarchy(api)
    vp1 = api.add_view_point("Finance")
    key = [
        c["key"]
        for c in api.decision.root.list_comparisons()
        if c["kind"] == "node_cluster"
    ][0]
    api.set_judgment(key, vp1.id, {f"{a_id}|{b_id}": 1 / 5.0})

    equal = api.add_synthesizer(
        "Equal",
        view_point_ids=[vp0, vp1.id],
        view_point_weights={vp0: 1.0, vp1.id: 1.0},
    )
    heavy_default = api.add_synthesizer(
        "Heavy Default",
        view_point_ids=[vp0, vp1.id],
        view_point_weights={vp0: 9.0, vp1.id: 1.0},
    )
    eq_scores = api.synthesize(equal.id)["scores"]
    heavy_scores = api.synthesize(heavy_default.id)["scores"]
    # Default perspective prefers Electric; heavier weight should raise Electric vs equal blend.
    assert heavy_scores["Electric"] > eq_scores["Electric"]


def test_synthesizer_weights_round_trip(tmp_path: Path) -> None:
    api = DecisionAPI()
    api.new("X")
    vp = api.add_view_point("Finance")
    default = api.decision.view_points[0]
    syn = api.add_synthesizer(
        "Weighted",
        view_point_ids=[default.id, vp.id],
        view_point_weights={default.id: 70.0, vp.id: 30.0},
    )
    path = tmp_path / "w.smanp"
    api.save(path)
    api2 = DecisionAPI()
    api2.open(path)
    loaded = api2.decision.synthesizer(syn.id)
    assert loaded.view_point_weights[default.id] == 70.0
    assert loaded.view_point_weights[vp.id] == 30.0


def test_both_combine_orders() -> None:
    api = DecisionAPI()
    api.new("Fleet")
    vp0, a_id, b_id = _tiny_hierarchy(api)
    vp1 = api.add_view_point("Finance")
    key = [
        c["key"]
        for c in api.decision.root.list_comparisons()
        if c["kind"] == "node_cluster"
    ][0]
    # Finance prefers Hybrid
    api.set_judgment(key, vp1.id, {f"{a_id}|{b_id}": 1 / 5.0})

    std = api.decision.standard_synthesizer()
    api.update_synthesizer(std.id, combine="average_then_limit")
    avg_first = api.synthesize(std.id)

    lim_syn = api.add_synthesizer(
        "Per VP",
        view_point_ids=[vp0, vp1.id],
        combine=COMBINE_LIMIT_THEN_AVERAGE,
    )
    lim_first = api.synthesize(lim_syn.id)

    assert abs(sum(avg_first["scores"].values()) - 1.0) < 1e-8
    assert abs(sum(lim_first["scores"].values()) - 1.0) < 1e-8
    # Orders can differ numerically; both should still rank with positive scores.
    assert all(v > 0 for v in avg_first["scores"].values())
    assert all(v > 0 for v in lim_first["scores"].values())


def test_compare_synthesizers() -> None:
    api = DecisionAPI()
    api.new("Fleet")
    _tiny_hierarchy(api)
    api.add_synthesizer("Copy")
    compared = api.compare_synthesizers(mode="scores")
    assert len(compared["columns"]) == 2
    assert compared["baseline_id"] == api.decision.standard_synthesizer().id


def test_cli_synthesize(tmp_path: Path, capsys) -> None:
    path = tmp_path / "demo.smanp"
    assert main(["init", str(path), "--name", "Demo"]) == 0
    api = DecisionAPI()
    api.open(path)
    _tiny_hierarchy(api)
    api.save()
    assert main(["list-synthesizers", str(path)]) == 0
    assert main(["synthesize", str(path)]) == 0
    out = capsys.readouterr().out
    assert "Electric" in out
    assert "scores" in out
    assert main(["compare-synthesizers", str(path), "--mode", "ranks"]) == 0
