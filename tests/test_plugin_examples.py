"""Teaching package, scenarios, surveys, upgrades and first-party closeout."""

from pathlib import Path
import json
import shutil
import zipfile

import pytest

from smanp.cli.main import main
from smanp.library import DecisionAPI
from smanp.resources import RESOURCES_DIR
from smanp.plugin import Invalid
from smanp.plugins.build import build_plugin
from smanp.plugins.check import check_target
from smanp.plugins.store import PluginStore
from smanp.plugins.upgrade import apply_upgrade, preview_upgrade
from smanp.storage.inspection import inspect_artifact, inspect_package
from smanp.storage.package import PLUGIN_VERSION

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


def test_cli_describe_and_static_check(tmp_path, capsys):
    assert (
        main(
            [
                "plugin",
                "check",
                str(RESOURCES_DIR / "examples/inverse_cost"),
                "--static",
            ]
        )
        == 0
    )
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    dest = tmp_path / "fresh-method"
    assert main(["plugin", "new", str(dest)]) == 0
    capsys.readouterr()
    assert check_target(dest)["ok"] is True
    assert main(["describe", "pairwise"]) == 0
    described = json.loads(capsys.readouterr().out)
    assert described["id"] == "pairwise"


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
    v14 = build_plugin(
        ROOT / "tests" / "fixtures" / "awesome" / "v14", tmp_path / "a14.smanpplugin"
    )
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
    v20 = build_plugin(
        ROOT / "tests" / "fixtures" / "awesome" / "v20",
        official / "awesome-2.smanpplugin",
    )
    info20 = inspect_artifact(v20)
    preview = preview_upgrade(path, "examples.awesome", "2.0.0", digest=info20.digest)
    assert preview["changed"] is True
    copy = tmp_path / "awesome-upgraded.smanp"
    apply_upgrade(
        path,
        "examples.awesome",
        "2.0.0",
        digest=info20.digest,
        expected_revision=preview["revision"],
        out=copy,
    )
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
            assert session.synthesize()["scores"] == pytest.approx(
                api.synthesize()["scores"]
            )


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
    v14 = build_plugin(
        ROOT / "tests" / "fixtures" / "awesome" / "v14", tmp_path / "a14.smanpplugin"
    )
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
    v20 = build_plugin(
        ROOT / "tests" / "fixtures" / "awesome" / "v20",
        official / "awesome-2.smanpplugin",
    )
    info20 = inspect_artifact(v20)
    preview = preview_upgrade(path, "examples.awesome", "2.0.0", digest=info20.digest)
    copy = tmp_path / "awesome-upgraded.smanp"
    apply_upgrade(
        path,
        "examples.awesome",
        "2.0.0",
        digest=info20.digest,
        expected_revision=preview["revision"],
        out=copy,
    )
    other = tmp_path / "profile-b"
    other.mkdir()
    monkeypatch.setattr(
        "smanp.storage.approvals.approval_path", lambda: other / "grants.db"
    )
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
            reopened.approvals.approve(
                plugin.artifact, digest=plugin.artifact.digest, decision=copy
            )
    reopened.open(copy)
    assert reopened.local_priority(key, vp)[ids[0]] == pytest.approx(0.4)
