"""Rank-Order Centroid example and plugin editor hosting."""

from pathlib import Path

import pytest

from smanp.library import DecisionAPI
from smanp.plugin import calculate
from smanp.plugin.testing import assert_priorities, comparison
from smanp.plugins.build import build_plugin
from smanp.plugins.loader import resolve_release
from smanp.plugins.store import PluginStore
from smanp.storage.inspection import inspect_artifact

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "roc"


@pytest.fixture(autouse=True)
def profile(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "smanp.storage.approvals.approval_path", lambda: tmp_path / "grants.db"
    )
    monkeypatch.setattr(
        "smanp.plugins.store.official_root", lambda: tmp_path / "official"
    )
    (tmp_path / "official").mkdir()


def test_roc_three_option_weights(tmp_path):
    archive = build_plugin(PROJECT, tmp_path / "roc.smanpplugin")
    artifact = inspect_artifact(archive)
    method = resolve_release(artifact)[0]["roc"]()
    result = calculate(
        method,
        ["a", "b", "c"],
        comparison({"a": "A", "b": "B", "c": "C"}),
        capability_id="examples.roc:roc",
    )
    assert_priorities(result, {"a": 11 / 18, "b": 5 / 18, "c": 2 / 18})


def test_installed_roc_can_be_selected_and_saved(tmp_path):
    archive = build_plugin(PROJECT, tmp_path / "roc.smanpplugin")
    artifact = inspect_artifact(archive)
    PluginStore().install(archive, digest=artifact.digest)
    api = DecisionAPI()
    api.new()
    assert "examples.roc:roc" in {method.id for method in api.catalog.methods()}
    goal = api.add_node(api.add_cluster("Goal").id, "Goal")
    a, b, c = [api.add_alternative(label) for label in ("A", "B", "C")]
    for node in (a, b, c):
        api.connect(goal.id, node.id)
    key = api.decision.root.comparison_key_node_cluster(
        goal.id, api.decision.root.alternatives_cluster().id
    )
    api.set_comparison_method(key, "examples.roc:roc")
    vp = api.decision.view_points[0].id
    api.set_judgment(key, vp, [a.id, b.id, c.id])
    weights = api.local_priority(key, vp)
    assert weights[a.id] == pytest.approx(11 / 18)
    path = tmp_path / "roc.smanp"
    api.save(path)
    opened = DecisionAPI()
    opened.open(path)
    assert opened.local_priority(key, vp)[a.id] == pytest.approx(11 / 18)
