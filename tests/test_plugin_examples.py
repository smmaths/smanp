"""Example packages, scenarios, surveys, upgrades and first-party closeout."""

from pathlib import Path
import json
import shutil
import zipfile

import pytest

from smanp.cli.main import main
from smanp.library import DecisionAPI
from smanp.plugin import Invalid, calculate
from smanp.plugin.testing import comparison
from smanp.plugins.build import build_plugin
from smanp.plugins.check import check_target
from smanp.plugins.loader import resolve_release
from smanp.plugins.store import PluginStore
from smanp.plugins.upgrade import apply_upgrade, preview_upgrade
from smanp.storage.inspection import inspect_artifact, inspect_package
from smanp.storage.package import PLUGIN_VERSION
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
        inspect_artifact(build_plugin(ROOT / "examples" / "simos", tmp_path / "simos-test.smanpplugin"))
    )[0]["simos"]()
    payload = {"ranks": [["a"], ["b", "c"], ["d"]], "white_cards": [1, 0], "z": 4}
    result = calculate(method, payload, comparison({"a": "A", "b": "B", "c": "C", "d": "D"}))
    assert result.priorities["a"] == pytest.approx(4 / 9)
    assert result.priorities["d"] == pytest.approx(1 / 9)


def test_simos_rejects_bad_gaps(tmp_path):
    method = resolve_release(
        inspect_artifact(build_plugin(ROOT / "examples" / "simos", tmp_path / "simos-bad.smanpplugin"))
    )[0]["simos"]()
    with pytest.raises(Exception):
        calculate(
            method,
            {"ranks": [["a"], ["b"]], "white_cards": [-1], "z": 4},
            comparison({"a": "A", "b": "B"}),
        )


def test_macbeth_constraints_and_conflict(tmp_path):
    method = resolve_release(
        inspect_artifact(build_plugin(ROOT / "examples" / "macbeth", tmp_path / "macbeth-test.smanpplugin"))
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
        inspect_artifact(build_plugin(ROOT / "examples" / "ai_markdown", tmp_path / "md-test.smanpplugin"))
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


def test_leave_one_out_ann_changes_winner(tmp_path):
    _install(ROOT / "examples" / "leave_one_out", tmp_path, None)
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


def test_empty_scenario_rejected():
    api = DecisionAPI()
    api.new("X")
    _hierarchy(api)
    session = api.plugin_session()
    with pytest.raises(Invalid):
        session.scenario([])
    with pytest.raises(ValueError):
        api.synthesize_preview(view_point_ids=[])


def test_scenario_does_not_mutate_source():
    api = DecisionAPI()
    api.new("X")
    key, ids = _hierarchy(api, ("A", "B"))
    vp = api.decision.view_points[0].id
    api.set_judgment(key, vp, {f"{ids[0]}|{ids[1]}": 3})
    before = api.synthesize()["scores"]
    session = api.plugin_session()
    rewritten = session.with_payload(key, vp, {f"{ids[0]}|{ids[1]}": 9})
    rewritten.synthesize()
    assert api.decision.root.judgments[key][vp][f"{ids[0]}|{ids[1]}"] == 3
    assert api.synthesize()["scores"] == pytest.approx(before)


def test_plugin_survey_module_is_embedded(tmp_path):
    _install(ROOT / "examples" / "simos", tmp_path, None)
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


def test_cli_describe_and_static_check(tmp_path, capsys):
    assert main(["plugin", "check", str(ROOT / "examples" / "roc"), "--static"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    dest = tmp_path / "fresh-method"
    assert main(["plugin", "new", str(dest)]) == 0
    capsys.readouterr()
    assert check_target(dest)["ok"] is True
    assert main(["describe", "pairwise"]) == 0
    described = json.loads(capsys.readouterr().out)
    assert described["id"] == "pairwise"


def test_roc_cli_round_trip(tmp_path, monkeypatch):
    monkeypatch.setattr("smanp.plugins.store.official_root", lambda: tmp_path / "official")
    (tmp_path / "official").mkdir()
    _install(ROOT / "examples" / "roc", tmp_path, monkeypatch)
    path = tmp_path / "roc.smanp"
    api = DecisionAPI()
    api.new("ROC")
    key, ids = _hierarchy(api, ("A", "B", "C"))
    api.set_comparison_method(key, "examples.roc:roc")
    vp = api.decision.view_points[0].id
    api.set_judgment(key, vp, ids)
    api.save(path)
    opened = DecisionAPI()
    opened.open(path)
    assert opened.local_priority(key, vp)[ids[0]] == pytest.approx(11 / 18)


def test_missing_official_asks_to_update(tmp_path, monkeypatch):
    api = DecisionAPI()
    api.new("Official")
    key, ids = _hierarchy(api, ("A", "B"))
    vp = api.decision.view_points[0].id
    api.set_judgment(key, vp, {f"{ids[0]}|{ids[1]}": 3})
    path = tmp_path / "official.smanp"
    api.save(path)
    snapshot = inspect_package(path)
    assert snapshot.model["version"] == PLUGIN_VERSION
    with zipfile.ZipFile(path) as archive:
        assert not any(name.endswith(".smanpplugin") for name in archive.namelist())
    empty = tmp_path / "empty-official"
    empty.mkdir()
    monkeypatch.setattr("smanp.plugins.store.official_root", lambda: empty)
    blocked = DecisionAPI()
    with pytest.raises(Exception) as caught:
        blocked.open(path)
    text = str(caught.value).lower() + json.dumps(getattr(caught.value, "payload", {}))
    assert "update" in text or "smanp_update_required" in text or "official" in text


def _seed_official(official):
    from smanp.plugins.official import ensure_official_archives

    source = ensure_official_archives()
    for archive in source.glob("*.smanpplugin"):
        shutil.copyfile(archive, official / archive.name)


def test_awesome_upgrade_removes_embedded_code(tmp_path, monkeypatch):
    official = tmp_path / "official"
    official.mkdir()
    _seed_official(official)
    monkeypatch.setattr("smanp.plugins.store.official_root", lambda: official)
    v14 = build_plugin(ROOT / "tests" / "fixtures" / "awesome" / "v14", tmp_path / "a14.smanpplugin")
    info14 = inspect_artifact(v14)
    PluginStore().install(v14, digest=info14.digest)
    api = DecisionAPI()
    api.new("Awesome")
    key, ids = _hierarchy(api, ("A", "B"))
    api.set_comparison_method(key, "examples.awesome:score")
    vp = api.decision.view_points[0].id
    api.set_judgment(key, vp, ids)
    path = tmp_path / "awesome.smanp"
    api.save(path)
    with zipfile.ZipFile(path) as archive:
        assert any(name.endswith(".smanpplugin") for name in archive.namelist())
    v20 = build_plugin(ROOT / "tests" / "fixtures" / "awesome" / "v20", official / "awesome-2.smanpplugin")
    info20 = inspect_artifact(v20)
    preview = preview_upgrade(path, "examples.awesome", "2.0.0", digest=info20.digest)
    assert preview["changed"] is True
    copy = tmp_path / "awesome-upgraded.smanp"
    apply_upgrade(path, "examples.awesome", "2.0.0", digest=info20.digest, expected_revision=preview["revision"], out=copy)
    with zipfile.ZipFile(copy) as archive:
        assert not any(name.endswith(".smanpplugin") for name in archive.namelist())
    upgraded = DecisionAPI()
    upgraded.open(copy)
    assert upgraded.local_priority(key, vp)[ids[0]] == pytest.approx(0.4)
    original = DecisionAPI()
    original.open(path)
    assert original.local_priority(key, vp)[ids[0]] == pytest.approx(0.7)


def test_official_analyses_save_without_embedding(tmp_path):
    api = DecisionAPI()
    api.new("Analyses")
    _hierarchy(api, ("A", "B"))
    api.add_analysis("structure_summary", "Struct")
    path = tmp_path / "analyses.smanp"
    api.save(path)
    snapshot = inspect_package(path)
    ids = {lock["id"] for lock in snapshot.model.get("plugins", [])}
    assert "smmaths.analyses" in ids
    with zipfile.ZipFile(path) as archive:
        assert not any(name.endswith(".smanpplugin") for name in archive.namelist())


def test_simos_winner_changes_with_z(tmp_path):
    _install(ROOT / "examples" / "simos", tmp_path, None)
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
                "ranks": [[criteria[0].id], [criteria[1].id, criteria[2].id], [criteria[3].id]],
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
        api.update_synthesizer(api.decision.standard_synthesizer().id, limit_method="limit_sinks")
        result = api.synthesize()
        assert result["scores"]["X"] == pytest.approx(x_score)
        assert result["scores"]["Y"] == pytest.approx(y_score)
        best = max(result["scores"].values())
        got = sorted(name for name, value in result["scores"].items() if abs(value - best) <= 1e-12)
        assert got == winners


def test_leave_one_out_skips_zero_weight(tmp_path):
    _install(ROOT / "examples" / "leave_one_out", tmp_path, None)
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


def test_session_matches_synthesis_both_orders():
    for mode in ("v1", "v2"):
        for order in ("average_then_limit", "limit_then_average"):
            api = DecisionAPI()
            api.new("Modes", subnetwork_mode=mode)
            key, ids = _hierarchy(api, ("A", "B"))
            vp = api.decision.view_points[0].id
            api.set_judgment(key, vp, {f"{ids[0]}|{ids[1]}": 3})
            syn = api.decision.standard_synthesizer()
            api.update_synthesizer(syn.id, combine=order)
            session = api.plugin_session()
            assert session.synthesize()["scores"] == pytest.approx(api.synthesize()["scores"])


def test_ai_markdown_survey_and_stale_write(tmp_path):
    _install(ROOT / "examples" / "ai_markdown", tmp_path, None)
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
    assert main(["set-judgment", str(path), key, vp, "--file", str(tmp_path / "missing.json"), "--expect-markdown-hash", "sha256:dead"]) != 0


def test_cli_missing_official_names_update(tmp_path, monkeypatch, capsys):
    api = DecisionAPI()
    api.new("Official")
    key, ids = _hierarchy(api, ("A", "B"))
    vp = api.decision.view_points[0].id
    api.set_judgment(key, vp, {f"{ids[0]}|{ids[1]}": 3})
    path = tmp_path / "official.smanp"
    api.save(path)
    empty = tmp_path / "empty-official"
    empty.mkdir()
    monkeypatch.setattr("smanp.plugins.store.official_root", lambda: empty)
    assert main(["info", str(path)]) == 1
    err = capsys.readouterr().err.lower()
    assert "update" in err or "smanp_update_required" in err


def test_awesome_second_profile_and_refusal(tmp_path, monkeypatch):
    official = tmp_path / "official"
    official.mkdir()
    _seed_official(official)
    monkeypatch.setattr("smanp.plugins.store.official_root", lambda: official)
    v14 = build_plugin(ROOT / "tests" / "fixtures" / "awesome" / "v14", tmp_path / "a14.smanpplugin")
    info14 = inspect_artifact(v14)
    PluginStore().install(v14, digest=info14.digest)
    api = DecisionAPI()
    api.new("Awesome")
    key, ids = _hierarchy(api, ("A", "B"))
    api.set_comparison_method(key, "examples.awesome:score")
    vp = api.decision.view_points[0].id
    api.set_judgment(key, vp, ids)
    path = tmp_path / "awesome.smanp"
    api.save(path)
    v20 = build_plugin(ROOT / "tests" / "fixtures" / "awesome" / "v20", official / "awesome-2.smanpplugin")
    info20 = inspect_artifact(v20)
    preview = preview_upgrade(path, "examples.awesome", "2.0.0", digest=info20.digest)
    copy = tmp_path / "awesome-upgraded.smanp"
    apply_upgrade(path, "examples.awesome", "2.0.0", digest=info20.digest, expected_revision=preview["revision"], out=copy)
    other = tmp_path / "profile-b"
    other.mkdir()
    monkeypatch.setattr("smanp.storage.approvals.approval_path", lambda: other / "grants.db")
    refused = DecisionAPI()
    with pytest.raises(Exception):
        refused.open(path)
    official_only = DecisionAPI()
    official_only.new("Plain")
    _hierarchy(official_only, ("A", "B"))
    plain = tmp_path / "plain.smanp"
    official_only.save(plain)
    reopened = DecisionAPI()
    snapshot = inspect_package(copy)
    for plugin in snapshot.plugins:
        if plugin.artifact is not None:
            reopened.approvals.approve(plugin.artifact, digest=plugin.artifact.digest, decision=copy)
    reopened.open(copy)
    assert reopened.local_priority(key, vp)[ids[0]] == pytest.approx(0.4)
