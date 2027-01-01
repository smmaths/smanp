"""Optional prioritizer, analysis and host integration trials."""

from pathlib import Path
import json
from types import SimpleNamespace
from smanp.plugins.markdown_prompt import judgment, prioritizer_prompt

import pytest

from smanp.cli.main import main
from smanp.library import DecisionAPI
from smanp.plugin import calculate
from smanp.plugin.testing import comparison
from smanp.plugins.build import build_plugin
from smanp.plugins.loader import resolve_release
from smanp.plugins.store import PluginStore
from smanp.storage.inspection import inspect_artifact
from smanp.survey.html import render_html
from smanp.survey.spec import build_survey

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def profile(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "smanp.storage.approvals.approval_path", lambda: tmp_path / "grants.db"
    )


def _install(project, tmp_path, monkeypatch):
    archive = build_plugin(project, tmp_path / f"{project.name}.smanpplugin")
    artifact = inspect_artifact(archive)
    PluginStore().install(archive, digest=artifact.digest)
    return artifact


def _hierarchy(api, names=("X", "Y", "Z")):
    goal = api.add_node(api.add_cluster("Goal").id, "Goal")
    alts = [api.add_alternative(name) for name in names]
    for alt in alts:
        api.connect(goal.id, alt.id)
    key = api.decision.root.comparison_key_node_cluster(
        goal.id, api.decision.root.alternatives_cluster().id
    )
    return key, [alt.id for alt in alts]


def test_simos_known_answers(tmp_path):
    method = resolve_release(
        inspect_artifact(
            build_plugin(
                ROOT / "simos", tmp_path / "simos-test.smanpplugin"
            )
        )
    )[0]["simos"]()
    payload = {"ranks": [["a"], ["b", "c"], ["d"]], "white_cards": [1, 0], "z": 4}
    result = calculate(
        method, payload, comparison({"a": "A", "b": "B", "c": "C", "d": "D"})
    )
    assert result.priorities["a"] == pytest.approx(4 / 9)
    assert result.priorities["d"] == pytest.approx(1 / 9)


def test_simos_rejects_bad_gaps(tmp_path):
    method = resolve_release(
        inspect_artifact(
            build_plugin(ROOT / "simos", tmp_path / "simos-bad.smanpplugin")
        )
    )[0]["simos"]()
    with pytest.raises(Exception):
        calculate(
            method,
            {"ranks": [["a"], ["b"]], "white_cards": [-1], "z": 4},
            comparison({"a": "A", "b": "B"}),
        )


def test_macbeth_constraints_and_conflict(tmp_path):
    method = resolve_release(
        inspect_artifact(
            build_plugin(
                ROOT / "macbeth", tmp_path / "macbeth-test.smanpplugin"
            )
        )
    )[0]["macbeth"]()
    ctx = comparison({"a": "A", "b": "B", "c": "C"})
    payload = {
        "pairs": {
            "a|b": {"better": "a", "categories": ["weak"]},
            "b|c": {"better": "b", "categories": ["weak"]},
            "a|c": {"better": "a", "categories": ["strong"]},
        }
    }
    result = calculate(method, payload, ctx)
    assert result.priorities["a"] == pytest.approx(2 / 3)
    assert result.priorities["b"] == pytest.approx(1 / 3)
    assert result.priorities["c"] == pytest.approx(0.0)
    conflict = {
        "pairs": {
            "a|b": {"better": "a", "categories": ["extreme"]},
            "b|c": {"better": "b", "categories": ["weak"]},
            "a|c": {"better": "a", "categories": ["weak"]},
        }
    }
    with pytest.raises(Exception):
        calculate(method, conflict, ctx)


def test_ai_markdown_equal_cached_and_stale(tmp_path):
    method = resolve_release(
        inspect_artifact(
            build_plugin(
                ROOT / "ai-markdown", tmp_path / "md-test.smanpplugin"
            )
        )
    )[0]["markdown"]()
    ctx = comparison({"a": "A", "b": "B"})
    equal = calculate(method, {"markdown": "Price matters."}, ctx)
    assert equal.priorities["a"] == pytest.approx(0.5)
    import hashlib

    def markdown_hash(text):
        return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()

    cached = calculate(
        method,
        {
            "markdown": "Price matters.",
            "scores": {"a": 0.2, "b": 0.8},
            "scores_for": markdown_hash("Price matters."),
        },
        ctx,
    )
    assert cached.priorities["b"] == pytest.approx(0.8)
    stale = calculate(
        method,
        {
            "markdown": "Quality matters.",
            "scores": {"a": 0.2, "b": 0.8},
            "scores_for": markdown_hash("Price matters."),
        },
        ctx,
    )
    assert stale.priorities["b"] == pytest.approx(0.8)


def test_leave_one_out_ann_changes_winner(tmp_path, qtbot):
    _install(ROOT / "leave-one-out", tmp_path, None)
    api = DecisionAPI()
    api.new("Cars")
    default = api.decision.view_points[0].id
    api.remove_view_point(default)
    ann = api.add_view_point("Ann").id
    ben = api.add_view_point("Ben").id
    cy = api.add_view_point("Cy").id
    key, ids = _hierarchy(api)
    api.set_comparison_method(key, "direct")
    api.set_judgment(key, ann, {ids[0]: 0.60, ids[1]: 0.25, ids[2]: 0.15})
    api.set_judgment(key, ben, {ids[0]: 0.30, ids[1]: 0.40, ids[2]: 0.30})
    api.set_judgment(key, cy, {ids[0]: 0.25, ids[1]: 0.40, ids[2]: 0.35})
    syn = api.decision.standard_synthesizer()
    syn.view_point_weights = {ann: 1.0, ben: 1.0, cy: 1.0}
    item = api.add_analysis("examples.leave-one-out:leave_one_out", "LOO")
    result = api.run_analysis(item.id)
    assert result["winners"] == ["X"]
    ann_row = next(row for row in result["rows"] if row["view_point"] == "Ann")
    assert ann_row["winners"] == ["Y"]
    assert ann_row["max_change"] == pytest.approx(13 / 120)
    assert ann_row["kendall_tau_b"] == pytest.approx(-1 / 3)
    analysis = api.catalog.analysis(item.type_id)
    for expanded in (False, True):
        view = analysis.result_widget(api, result, expanded=expanded)
        qtbot.addWidget(view)
        view.canvas.draw()
        assert view.figure.axes[0].images[0].get_array().shape == (3, 3)


def test_plugin_survey_module_is_embedded(tmp_path):
    _install(ROOT / "simos", tmp_path, None)
    api = DecisionAPI()
    api.new("Cards")
    key, ids = _hierarchy(api, ("A", "B", "C"))
    api.set_comparison_method(key, "examples.simos:simos")
    spec = build_survey(api, title="Cards")
    item = spec["items"][0]
    assert item["input"]["type"] == "module"
    assert "evaluate" in item["input"]["module_source"]
    html = render_html(spec)
    assert "module_source" in html
    assert "http://" not in html


def test_roc_cli_round_trip(tmp_path, monkeypatch, qtbot):
    monkeypatch.setattr(
        "smanp.plugins.store.official_root", lambda: tmp_path / "official"
    )
    (tmp_path / "official").mkdir()
    artifact = _install(ROOT / "roc", tmp_path, monkeypatch)
    path = tmp_path / "roc.smanp"
    api = DecisionAPI()
    api.new("ROC")
    key, ids = _hierarchy(api, ("A", "B", "C"))
    api.set_comparison_method(key, "examples.roc:roc")
    vp = api.decision.view_points[0].id
    from smanp.plugin import Invalid
    from smanp.ui.data_panel import DataPanel

    with pytest.raises(Invalid):
        api.set_judgment(key, vp, [ids[0], ids[0], ids[2]])
    api.set_judgment(key, vp, ids[:2])
    api.save(path)
    api.open(path)
    assert api.decision.root.judgments[key][vp] == ids[:2]
    panel = DataPanel(api)
    qtbot.addWidget(panel)
    panel.comparison_key = key
    panel.view_point_id = vp
    panel.network_id = api.decision.root.id
    panel._load_current_comparison()
    editor = panel.editor_host.itemAt(0).widget()
    from PySide6.QtCore import QModelIndex
    assert editor.list.model().moveRow(QModelIndex(), 2, QModelIndex(), 0)
    assert api.local_priority(key, vp)[ids[2]] == pytest.approx(11 / 18)
    api.save()
    assert main(["set-judgment", str(path), key, vp, json.dumps(ids)]) == 0
    monkeypatch.setattr("smanp.storage.approvals.approval_path", lambda: tmp_path / "reader/db")
    opened = DecisionAPI()
    opened.approvals.approve(artifact, digest=artifact.digest, decision=path)
    opened.open(path)
    assert opened.local_priority(key, vp)[ids[0]] == pytest.approx(11 / 18)
    assert opened.synthesize()["scores"]["A"] == pytest.approx(11 / 18)


def test_simos_winner_changes_with_z(tmp_path):
    _install(ROOT / "simos", tmp_path, None)
    expected = {
        2: (6 / 17, 11 / 17, ["Y"]),
        4: (12 / 27, 15 / 27, ["Y"]),
        6: (18 / 37, 19 / 37, ["Y"]),
        7: (21 / 42, 21 / 42, ["X", "Y"]),
        8: (24 / 47, 23 / 47, ["X"]),
    }
    for z, (x_score, y_score, winners) in expected.items():
        api = DecisionAPI()
        api.new(f"Simos {z}")
        goal = api.add_node(api.add_cluster("Goal").id, "Goal")
        cluster = api.add_cluster("Criteria")
        criteria = [api.add_node(cluster.id, name) for name in ("A", "B", "C", "D")]
        x = api.add_alternative("X")
        y = api.add_alternative("Y")
        for node in criteria:
            api.connect(goal.id, node.id)
            api.connect(node.id, x.id)
            api.connect(node.id, y.id)
        vp = api.decision.view_points[0].id
        goal_key = api.decision.root.comparison_key_node_cluster(goal.id, cluster.id)
        api.set_comparison_method(goal_key, "examples.simos:simos")
        api.set_judgment(
            goal_key,
            vp,
            {
                "ranks": [
                    [criteria[0].id],
                    [criteria[1].id, criteria[2].id],
                    [criteria[3].id],
                ],
                "white_cards": [1, 0],
                "z": z,
            },
        )
        for index, node in enumerate(criteria):
            key = api.decision.root.comparison_key_node_cluster(
                node.id, api.decision.root.alternatives_cluster().id
            )
            api.set_comparison_method(key, "direct")
            scores = {x.id: 1.0, y.id: 0.0} if index == 0 else {x.id: 0.0, y.id: 1.0}
            api.set_judgment(key, vp, scores)
        api.update_synthesizer(
            api.decision.standard_synthesizer().id, limit_method="limit_sinks"
        )
        result = api.synthesize()
        assert result["scores"]["X"] == pytest.approx(x_score)
        assert result["scores"]["Y"] == pytest.approx(y_score)
        best = max(result["scores"].values())
        got = sorted(
            name
            for name, value in result["scores"].items()
            if abs(value - best) <= 1e-12
        )
        assert got == winners
        if z == 4:
            item = api.add_analysis("examples.simos:ratio", "Ratio")
            rows = api.run_analysis(item.id)["rows"]
            assert [row["z"] for row in rows] == list(expected)
            for row in rows:
                x_value, y_value, names = expected[row["z"]]
                assert row["scores"] == pytest.approx({"X": x_value, "Y": y_value})
                assert row["local"][criteria[0].id] == pytest.approx(x_value)
                assert row["winners"] == names
            assert api.decision.root.judgments[goal_key][vp]["z"] == 4


def test_leave_one_out_skips_zero_weight(tmp_path):
    _install(ROOT / "leave-one-out", tmp_path, None)
    api = DecisionAPI()
    api.new("Cars")
    default = api.decision.view_points[0].id
    api.remove_view_point(default)
    ann = api.add_view_point("Ann").id
    ben = api.add_view_point("Ben").id
    ignored = api.add_view_point("Zero").id
    key, ids = _hierarchy(api)
    api.set_comparison_method(key, "direct")
    api.set_judgment(key, ann, {ids[0]: 0.60, ids[1]: 0.25, ids[2]: 0.15})
    api.set_judgment(key, ben, {ids[0]: 0.30, ids[1]: 0.40, ids[2]: 0.30})
    api.set_judgment(key, ignored, {ids[0]: 0.10, ids[1]: 0.10, ids[2]: 0.80})
    syn = api.decision.standard_synthesizer()
    syn.view_point_weights = {ann: 1.0, ben: 1.0, ignored: 0.0}
    item = api.add_analysis("examples.leave-one-out:leave_one_out", "LOO")
    result = api.run_analysis(item.id)
    assert {row["view_point"] for row in result["rows"]} == {"Ann", "Ben"}


def test_ai_markdown_survey_and_stale_write(tmp_path):
    _install(ROOT / "ai-markdown", tmp_path, None)
    api = DecisionAPI()
    api.new("Prompts")
    key, ids = _hierarchy(api, ("A", "B"))
    api.set_comparison_method(key, "examples.ai-markdown:markdown")
    spec = build_survey(api, title="Prompts")
    assert spec["items"][0]["input"]["type"] == "module"
    vp = api.decision.view_points[0].id
    api.set_judgment(key, vp, {"markdown": "Price matters."})
    equal = api.local_priority(key, vp)
    assert equal[ids[0]] == pytest.approx(0.5)
    from smanp.plugins.markdown_prompt import markdown_hash

    api.set_judgment(
        key,
        vp,
        {
            "markdown": "Price matters.",
            "scores": {ids[0]: 0.2, ids[1]: 0.8},
            "scores_for": markdown_hash("Price matters."),
        },
    )
    api.set_judgment(
        key,
        vp,
        {
            "markdown": "Quality matters.",
            "scores": {ids[0]: 0.2, ids[1]: 0.8},
            "scores_for": markdown_hash("Price matters."),
        },
    )
    stale = api.local_priority(key, vp)
    assert stale[ids[1]] == pytest.approx(0.8)
    path = tmp_path / "md.smanp"
    api.save(path)
    from smanp.plugins.markdown_prompt import prioritizer_prompt

    text = prioritizer_prompt(path, comparison=key, view_point=vp)
    assert markdown_hash("Quality matters.") in text
    assert (
        main(
            [
                "set-judgment",
                str(path),
                key,
                vp,
                "--file",
                str(tmp_path / "missing.json"),
                "--expect-markdown-hash",
                "sha256:dead",
            ]
        )
        != 0
    )


def test_markdown_live_and_disk_updates(tmp_path, monkeypatch, capsys):
    from smanp.ui.ipc_bridge import IpcBridge

    _install(ROOT / "ai-markdown", tmp_path, None)
    api = DecisionAPI()
    key, ids = _hierarchy(api, ("A", "B"))
    vp = api.decision.view_points[0].id
    api.set_comparison_method(key, "examples.ai-markdown:markdown")
    text = "  Preserve exactly.\n\n"
    api.set_judgment(key, vp, {"markdown": text})
    path = api.save(tmp_path / "research")
    net = api.decision.root.id
    row = judgment(api, key, vp, net)
    scores = {ids[0]: 1, ids[1]: 3}
    args = [
        "set-judgment",
        str(path),
        key,
        vp,
        json.dumps(scores),
        "--network",
        net,
        "--expect-markdown-hash",
        row["markdown_hash"],
        "--expect-option-revision",
    ]
    assert main(args + ["bad"]) == 1
    assert main(args + [row["option_revision"]]) == 0
    api.open(path)
    stored = judgment(api, key, vp, net)["payload"]
    assert (
        stored["markdown"] == text
        and stored["scores_for"] == row["markdown_hash"]
        and stored["generated_at"]
    )
    assert "set-judgment" not in prioritizer_prompt(path, api=api, all_stale=True)
    original = path.read_bytes()
    api.set_judgment(key, vp, {**stored, "markdown": "new"})
    owner = SimpleNamespace(api=api, _window=SimpleNamespace(_dirty=True))

    def live(path, op, **params):
        return IpcBridge._handle(owner, dict(op=op, **params))

    monkeypatch.setattr("smanp.cli.main._live_or_file", live)
    assert main(args + [row["option_revision"]]) == 1
    row = judgment(api, key, vp, net)
    args[args.index("--expect-markdown-hash") + 1] = row["markdown_hash"]
    api.decision.root.find_node(ids[0])[1].name = "Renamed"
    assert main(args + [row["option_revision"]]) == 1
    updated = judgment(api, key, vp, net)
    assert main(args + [updated["option_revision"]]) == 0
    assert judgment(api, key, vp, net)["payload"]["markdown"] == "new"
    assert path.read_bytes() == original


def test_simos_one_rank_and_independent_sweeps(tmp_path):
    _install(ROOT / "simos", tmp_path, None)
    api = DecisionAPI()
    key, ids = _hierarchy(api)
    api.set_comparison_method(key, "examples.simos:simos")
    one = api.decision.view_points[0].id
    two = api.add_view_point("Second").id
    api.decision.standard_synthesizer().view_point_weights = {one: 1, two: 1}
    item = api.add_analysis("examples.simos:ratio", "Ratio")
    for vp, z in ((one, 9), (two, 10)):
        api.set_judgment(key, vp, {"ranks": [[ids[0]], ids[1:]], "white_cards": [0], "z": z})
    rows = api.run_analysis(item.id)["rows"]
    assert len(rows) == 12
    api.set_judgment(key, one, {"ranks": [ids], "white_cards": [], "z": 4})
    assert api.local_priority(key, one) == pytest.approx(dict.fromkeys(ids, 1/3))
    rows = api.run_analysis(item.id)["rows"]
    assert len(rows) == 6
    assert all(row["view_point"] == "Second" for row in rows)


def test_macbeth_raw_conflict_and_equalities(tmp_path, capsys):
    _install(ROOT / "macbeth", tmp_path, None)
    api = DecisionAPI()
    key, ids = _hierarchy(api)
    a, b, c = ids
    api.set_comparison_method(key, "examples.macbeth:macbeth")
    vp = api.decision.view_points[0].id
    item = api.add_analysis("examples.macbeth:consistency", "Consistency")
    pairs = {pair: {"equal": True} for pair in (f"{a}|{b}", f"{a}|{c}", f"{b}|{c}")}
    api.set_judgment(key, vp, {"pairs": pairs})
    assert api.local_priority(key, vp) == pytest.approx(dict.fromkeys(ids, 1/3))
    assert api.run_analysis(item.id)["winner"] == ["X", "Y", "Z"]
    pairs[f"{a}|{b}"] = {"better": a, "categories": ["weak", "moderate"]}
    path = api.save(tmp_path / "conflict")
    assert main(["set-judgment", str(path), key, vp, json.dumps({"pairs": pairs})]) == 0
    assert "Saved for repair" in capsys.readouterr().err
    api.open(path)
    from smanp.plugin import JudgmentConflict
    with pytest.raises(JudgmentConflict):
        api.synthesize()
    result = api.run_analysis(item.id)
    assert result["inconsistent"] and not result["changes"] and not result["winner"]
    pairs[f"{a}|{c}"] = {"better": a, "categories": ["weak"]}
    api.set_judgment(key, vp, {"pairs": pairs})
    changes = api.run_analysis(item.id)["changes"]
    assert any(row["to"] == ["moderate", "strong"] and row["status"] == "infeasible"
               for row in changes)


def test_simos_editor_requires_new_gap(tmp_path, qtbot):
    from importlib import import_module
    from smanp.plugin.ui import EditorActions

    artifact = _install(ROOT / "simos", tmp_path, None)
    method = resolve_release(artifact)[0]["simos"]
    editor_type = import_module(method.__module__.rsplit(".", 1)[0] + ".ui").SimosEditor
    commits = []
    actions = EditorActions(commits.append, None, None, None, None)
    editor = editor_type(comparison({"a": "A", "c": "C", "d": "D"}), actions)
    qtbot.addWidget(editor)
    editor.display({"ranks": [["a"], ["b"], ["c"], ["d"]], "white_cards": [1, 2, 3], "z": 8})
    assert [gap.value() for gap in editor.gaps] == [-1, 3]
    editor.ratio.setValue(6)
    assert not commits
    editor.gaps[0].setValue(0)
    assert commits[-1]["white_cards"] == [0, 3]
    editor.display({"ranks": [["a", "c", "d"]], "white_cards": [], "z": 4})
    assert not editor.ratio.isEnabled()


def test_original_adams_trial_remains_pinned(tmp_path):
    from smanp.storage.inspection import inspect_package

    _install(ROOT / "adams-discussion", tmp_path, None)
    trial = ROOT / "adams-discussion/trial"
    path = trial / "Morning commute.smanp"
    api = DecisionAPI()
    artifact = inspect_artifact(trial / "local.adams-discussion-0.1.0.smanpplugin")
    api.approvals.approve(artifact, digest=artifact.digest, decision=path)
    api.open(path)
    net = api.decision.root
    key = next(iter(net.judgments))
    assert len(api.decision.view_points) == 5
    for i, vp in enumerate(api.decision.view_points, 1):
        scores = json.loads((trial / f"reply-{i}.json").read_text())["scores"]
        expected = {key: value / sum(scores.values()) for key, value in scores.items()}
        assert api.local_priority(key, vp.id) == pytest.approx(expected)
    saved = inspect_package(api.save(tmp_path / "copy"))
    lock = next(row for row in saved.model["plugins"] if row["id"] == "local.adams-discussion")
    assert lock["version"] == "0.1.0" and lock["digest"] == artifact.digest
