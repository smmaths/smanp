from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from smanp.analysis import get, list_types, register
from smanp.analysis.base import AnalysisType
from smanp.analysis.context import connectivity_pct, nilpotency_index
from smanp.cli.main import main
from smanp.library import DecisionAPI


def _tiny_hierarchy(api: DecisionAPI) -> tuple[str, str, str]:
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
    return vp, a.id, b.id


def test_builtin_types_registered() -> None:
    ids = {t.id for t in list_types()}
    assert {
        "node_sensitivity",
        "influence",
        "rank_stability_alt",
        "monte_carlo",
        "structure_summary",
        "cohort_perspectives",
    } <= ids


def test_analysis_round_trip(tmp_path: Path) -> None:
    api = DecisionAPI()
    api.new("X")
    item = api.add_analysis("structure_summary", "Network health")
    path = tmp_path / "a.smanp"
    api.save(path)
    api2 = DecisionAPI()
    api2.open(path)
    loaded = api2.decision.analysis(item.id)
    assert loaded.type_id == "structure_summary"
    assert loaded.name == "Network health"
    assert loaded.synthesizer_id is not None


def test_dogfood_external_plugin() -> None:
    class FakePlugin(AnalysisType):
        id = "test_fake_plugin"
        name = "Fake"
        description = "Test-only plugin"
        requires_synthesizer = False

        def run(self, api, *, synthesizer_id, options):
            return {"ok": True, "n": options.get("n", 1)}

        def default_options(self):
            return {"n": 3}

    register(FakePlugin())
    assert get("test_fake_plugin").name == "Fake"
    api = DecisionAPI()
    api.new("X")
    item = api.add_analysis("test_fake_plugin", "Fake run")
    result = api.run_analysis(item.id)
    assert result == {"ok": True, "n": 3}


def test_nilpotency_and_connectivity() -> None:
    # Strict upper-triangular 2x2 is nilpotent with index 2
    w = np.array([[0.0, 1.0], [0.0, 0.0]])
    assert nilpotency_index(w) == 2
    assert connectivity_pct(w) == pytest.approx(25.0)
    full = np.ones((2, 2))
    assert nilpotency_index(full) is None
    assert connectivity_pct(full) == pytest.approx(100.0)


def test_run_structure_and_monte_carlo() -> None:
    api = DecisionAPI()
    api.new("Fleet")
    _tiny_hierarchy(api)
    struct = api.add_analysis("structure_summary", "Struct")
    sres = api.run_analysis(struct.id)
    # One source with two sinks and a 5:1 judgment. W has two nonzeros
    # in nine entries and W squared is zero.
    expected = {"Electric": 5 / 6, "Hybrid": 1 / 6}
    assert api.synthesize()["scores"] == pytest.approx(expected)
    assert sres["kind"] == "hierarchy"
    assert sres["levels"] == 2
    assert sres["connectivity_pct"] == pytest.approx(200 / 9)
    assert sres["baseline_scores"] == pytest.approx(expected)
    assert "insensitive" in sres and "sensitive" in sres

    mc = api.add_analysis(
        "monte_carlo",
        "MC",
        options={"trials": 20, "noisePct": 5.0, "seed": 1},
    )
    mres = api.run_analysis(mc.id)
    assert mres["trials"] == 20
    assert abs(sum(mres["means"].values()) - 1.0) < 1e-6
    assert mres["baseline"] == pytest.approx(expected)
    # Independent 5% perturbations cannot reverse a 5:1 lead.
    assert mres["win_pct"] == {"Electric": 100.0, "Hybrid": 0.0}
    assert mres["rows"]
    for row in mres["rows"]:
        assert row["low"] <= row["score"] <= row["high"] or row["low"] <= row["high"]
        assert "mean" in row and "std" in row


def test_run_influence_and_sensitivity() -> None:
    api = DecisionAPI()
    api.new("Fleet")
    _tiny_hierarchy(api)
    sens = api.add_analysis(
        "node_sensitivity",
        "Sens",
        options={"node": "Price", "p0_mode": "fixed", "p0_value": 0.5, "steps": 5},
    )
    sres = api.run_analysis(sens.id)
    assert sres["node"] == "Price"
    assert len(sres["p_values"]) == 5
    assert sres["p_values"][0] == 0.0
    assert sres["p_values"][-1] < 1.0
    assert sres["p0"] == 0.5
    assert sres["p0_scores"]

    inf = api.add_analysis(
        "influence",
        "Inf",
        options={"kind": "fixed", "down_delta": 0.25, "up_delta": 0.25},
    )
    ires = api.run_analysis(inf.id)
    assert ires["kind"] == "fixed"
    assert ires["focus"] is None
    assert ires["rows"]
    assert "max_score_change_pct" in ires["rows"][0]
    assert "alternatives" in ires["rows"][0]
    sample_alt = next(iter(ires["rows"][0]["alternatives"]))
    assert {"original", "down", "up"} <= set(ires["rows"][0]["alternatives"][sample_alt])

    marg = api.add_analysis(
        "influence",
        "Marg",
        options={"kind": "marginal"},
    )
    mres = api.run_analysis(marg.id)
    assert mres["kind"] == "marginal"
    assert mres["focus"] is None
    assert mres["rows"]
    assert "marginal_influence" in mres["rows"][0]

    rank = api.add_analysis("influence", "RankAll", options={"kind": "rank"})
    rres = api.run_analysis(rank.id)
    assert rres["kind"] == "rank"
    assert rres["rows"]
    assert {
        "node",
        "rank_influence_score",
        "max_rank_change",
        "max_score_change_pct",
    } <= set(rres["rows"][0])
    assert rres["focus"] is None


def test_run_rank_stability_and_cohorts() -> None:
    api = DecisionAPI()
    api.new("Fleet")
    _tiny_hierarchy(api)
    api.add_view_point("Finance")
    rst = api.add_analysis(
        "rank_stability_alt",
        "Stab",
        options={"alternative": "Electric", "target": "any"},
    )
    rres = api.run_analysis(rst.id)
    assert 0.0 <= rres["stability_pct"] <= 100.0
    assert "nodes" in rres

    cohort = api.add_analysis("cohort_perspectives", "Cohorts")
    cres = api.run_analysis(cohort.id)
    assert cres["cohorts"]
    assert cres["points"]
    assert len(cres["explained_variance_ratio"]) == 2
    assert cres["method"] == "ward_agglomerative+pca"


def test_cli_analysis(tmp_path: Path, capsys) -> None:
    path = tmp_path / "demo.smanp"
    assert main(["init", str(path), "--name", "Demo"]) == 0
    api = DecisionAPI()
    api.open(path)
    _tiny_hierarchy(api)
    api.save()
    assert main(["list-analysis-types"]) == 0
    assert main(["add-analysis", str(path), "structure_summary", "--name", "S1"]) == 0
    out = capsys.readouterr().out
    assert "structure_summary" in out
    api.open(path)
    aid = api.list_analyses()[0].id
    assert main(["run-analysis", str(path), aid]) == 0
    assert main(["list-analyses", str(path)]) == 0
