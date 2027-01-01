"""Official first-party prioritizers bound through the public plugin path."""

import pytest

from smanp.catalog import LocalMethod
from smanp.library import DecisionAPI
from smanp.storage.package import PLUGIN_VERSION
from smanp.ui.data_panel import DataPanel


PRIORITIZERS = (
    "pairwise",
    "simplified",
    "direct",
    "ratings",
    "ranking",
    "ranking-ties",
)


def model():
    api = DecisionAPI()
    api.new("Fleet")
    api.add_rating_scale("Verbal", {"poor": 0.1, "fair": 0.4, "good": 0.8})
    goal = api.add_node(api.add_cluster("Goal").id, "Goal")
    alts = [api.add_alternative(name) for name in ("A", "B", "C")]
    for alt in alts:
        api.connect(goal.id, alt.id)
    key = api.decision.root.comparison_key_node_cluster(
        goal.id, api.decision.root.alternatives_cluster().id
    )
    return api, key, [alt.id for alt in alts]


def test_legacy_ids_resolve_to_official_plugins():
    api, _key, _ids = model()
    release = api.catalog.release("smmaths.methods")
    assert release.version == "1.0.0"
    for method_id in PRIORITIZERS:
        method = api.catalog.method(method_id)
        assert isinstance(method, LocalMethod)
        assert method.id == method_id
        assert api.catalog.qualified(method_id).startswith("smmaths.methods:")
    listed = {method.id for method in api.catalog.methods()}
    assert set(PRIORITIZERS) <= listed
    assert "smmaths.methods:pairwise" not in listed


@pytest.mark.parametrize(
    "method_id, payload, expected",
    [
        ("pairwise", lambda ids: {f"{ids[0]}|{ids[1]}": 3, f"{ids[0]}|{ids[2]}": 3, f"{ids[1]}|{ids[2]}": 1}, (3, 1, 1)),
        ("simplified", lambda ids: {f"{ids[0]}|{ids[1]}": 1, f"{ids[0]}|{ids[2]}": 1, f"{ids[1]}|{ids[2]}": 0}, (3, 1, 1)),
        ("direct", lambda ids: {ids[0]: 2, ids[1]: 3, ids[2]: 5}, (2, 3, 5)),
        ("ratings", lambda ids: {ids[0]: "poor", ids[1]: "fair", ids[2]: "good"}, (1, 4, 8)),
        ("ranking", lambda ids: [ids[2], ids[0], ids[1]], (2, 1, 3)),
        ("ranking-ties", lambda ids: {ids[0]: 1, ids[1]: 2, ids[2]: 1}, (2, 1, 2)),
    ],
)
def test_runtime_matches_baseline(method_id, payload, expected):
    api, key, ids = model()
    api.set_comparison_method(key, method_id)
    vp = api.decision.view_points[0].id
    api.set_judgment(key, vp, payload(ids))
    weights = api.local_priority(key, vp)
    total = sum(expected)
    assert [weights[item] for item in ids] == pytest.approx([value / total for value in expected])


def test_official_only_save_stores_reference(tmp_path):
    api, key, ids = model()
    api.set_comparison_method(key, "pairwise")
    vp = api.decision.view_points[0].id
    api.set_judgment(key, vp, {f"{ids[0]}|{ids[1]}": 3, f"{ids[0]}|{ids[2]}": 3, f"{ids[1]}|{ids[2]}": 1})
    path = tmp_path / "official.smanp"
    api.save(path)
    from smanp.storage.inspection import inspect_package
    import zipfile

    snapshot = inspect_package(path)
    assert snapshot.model["version"] == PLUGIN_VERSION
    (lock,) = snapshot.model["plugins"]
    assert lock["id"] == "smmaths.methods"
    assert lock["source"] == "official"
    with zipfile.ZipFile(path) as archive:
        assert not any(name.endswith(".smanpplugin") for name in archive.namelist())
        blob = archive.read("model.json")
    assert b"def prioritize" not in blob


def test_plugin_editor_hosts_pairwise(qtbot):
    api, key, ids = model()
    panel = DataPanel(api)
    qtbot.addWidget(panel)
    panel.comparison_key = key
    panel.view_point_id = api.decision.view_points[0].id
    panel.network_id = api.decision.root.id
    panel._load_current_comparison()
    editor = panel.editor_host.itemAt(0).widget()
    assert editor.__class__.__name__ == "PairwiseEditor"
    editor.combos[(ids[0], ids[1])].setCurrentIndex(editor.combos[(ids[0], ids[1])].findData(3.0))
    payload = api.decision.root.judgments[key][panel.view_point_id]
    assert payload[f"{ids[0]}|{ids[1]}"] == 3.0


def test_plugin_draft_survives_selection_change(qtbot):
    api, key, ids = model()
    panel = DataPanel(api)
    qtbot.addWidget(panel)
    panel.comparison_key = key
    panel.view_point_id = api.decision.view_points[0].id
    panel.network_id = api.decision.root.id
    panel._store_draft({"partial": True})
    panel._load_current_comparison()
    assert panel._drafts[panel._draft_key()] == {"partial": True}


@pytest.mark.parametrize("name", [
    "node_sensitivity", "influence", "rank_stability_alt", "monte_carlo",
    "structure_summary", "cohort_perspectives",
])
def test_official_analysis_presentation(qtbot, name):
    api, _, _ = model()
    analysis = api.catalog.analysis("smmaths.analyses:" + name)
    assert analysis.plugin.presentation
    options = analysis.options_widget(api, analysis.default_options(), on_change=lambda *_: None)
    qtbot.addWidget(options)
    result = analysis.result_widget(api, None, expanded=False)
    qtbot.addWidget(result)
