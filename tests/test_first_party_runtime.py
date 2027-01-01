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


@pytest.mark.parametrize("method_id", PRIORITIZERS)
def test_official_editor_loads_through_data_panel(method_id, qtbot):
    api, key, _ = model()
    api.set_comparison_method(key, method_id)
    panel = DataPanel(api)
    qtbot.addWidget(panel)
    panel.comparison_key = key
    panel.view_point_id = api.decision.view_points[0].id
    panel.network_id = api.decision.root.id
    panel._load_current_comparison()
    from smanp.plugin.ui import Editor
    widgets = (panel.editor_host.itemAt(i).widget() for i in range(panel.editor_host.count()))
    editor, = [widget for widget in widgets if isinstance(widget, Editor)]
    assert editor.__class__.__name__ == method_id.title().replace("-", "") + "Editor"


def test_missing_distribution_blocks_desktop_and_cli(qtbot, tmp_path, monkeypatch, capsys):
    from smanp.cli.main import main
    from smanp.ui.main_window import MainWindow

    monkeypatch.setenv("SMANP_IPC_DIR", str(tmp_path / "ipc"))
    monkeypatch.setattr("smanp.storage.approvals.approval_path", lambda: tmp_path / "db")
    api, key, ids = model()
    api.set_comparison_method(key, "direct")
    vp = api.decision.view_points[0].id
    api.set_judgment(key, vp, dict(zip(ids, (2, 3, 5))))
    api.add_analysis("structure_summary", "Structure")
    path = api.save(tmp_path / "both")
    original = path.read_bytes()
    win = MainWindow()
    qtbot.addWidget(win)
    previous = win.api.decision
    errors = []
    with monkeypatch.context() as patch:
        patch.setattr("smanp.plugins.store.official_root", lambda: tmp_path / "missing")
        patch.setattr("smanp.ui.main_window.QMessageBox.critical",
                      lambda parent, title, message: errors.append((title, message)))
        patch.setattr("smanp.ui.approval.review_code", lambda *a, **kw: pytest.fail("premature review"))
        win.open_path(str(path))
        assert win.api.decision is previous
        assert errors[0][0] == "Update SMAnp"
        assert main(["info", str(path)]) == 1
        for message in (errors[0][1], capsys.readouterr().err):
            for requirement in ("Update SMAnp", "smmaths.methods", "smmaths.analyses", "1.0.0"):
                assert requirement in message
    assert path.read_bytes() == original
    win.open_path(str(path))
    assert win.api.local_priority(key, vp)[ids[0]] == pytest.approx(0.2)


@pytest.mark.parametrize("package", ["methods", "analyses"])
def test_distribution_matches_public_build(package, tmp_path):
    from pathlib import Path
    from smanp.plugins.build import build_plugin
    from smanp.plugins.check import check_target
    from smanp.plugins.official import official_archive_dir
    from smanp.storage.inspection import inspect_artifact

    project = Path(__file__).resolve().parents[1] / "official" / package
    built = build_plugin(project, tmp_path / "rebuilt.smanpplugin")
    shipped = official_archive_dir() / f"smmaths-{package}.smanpplugin"
    for target in (project, built, shipped):
        findings = check_target(target)
        assert findings["ok"], findings
    assert inspect_artifact(built).digest == inspect_artifact(shipped).digest
