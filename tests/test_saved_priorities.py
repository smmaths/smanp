"""C6 unavailable plugin data and saved priorities."""

import json
import zipfile
from pathlib import Path

import pytest

from smanp.cli.main import main
from smanp.library import DecisionAPI
from smanp.plugins.build import build_plugin
from smanp.plugins.store import PluginStore
from smanp.storage.gate import GateError
from smanp.storage.inspection import inspect_artifact, inspect_package
from smanp.storage.priorities import MEMBER

FIXTURES = Path(__file__).resolve().parent / "plugin_packages"
METHOD = "acme.awesome:score"


@pytest.fixture(autouse=True)
def profile(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "smanp.storage.approvals.approval_path", lambda: tmp_path / "grants.db"
    )
    monkeypatch.setattr("smanp.plugins.store.official_root", lambda: tmp_path / "official")
    (tmp_path / "official").mkdir()
    monkeypatch.setenv("SMANP_IPC_DIR", str(tmp_path / "ipc"))


def built(tmp_path):
    return build_plugin(FIXTURES / "awesome-1.4", tmp_path / "awesome.smanpplugin")


def prepared(tmp_path):
    archive = built(tmp_path)
    artifact = inspect_artifact(archive)
    PluginStore().install(archive, digest=artifact.digest)
    api = DecisionAPI()
    goal = api.add_node(api.add_cluster("Goal").id, "Goal")
    a, b = [api.add_alternative(label) for label in ("A", "B")]
    for node in (a, b):
        api.connect(goal.id, node.id)
    key = api.decision.root.comparison_key_node_cluster(
        goal.id, api.decision.root.alternatives_cluster().id
    )
    api.set_comparison_method(key, METHOD)
    vp = api.decision.view_points[0].id
    api.set_judgment(key, vp, {a.id: 2, b.id: 1})
    api.local_priority(key, vp)
    path = tmp_path / "saved.smanp"
    api.save(path)
    return path, key, a.id, b.id, vp, artifact


def rewrite(path, dest, *, drop_embedded=False, official=False):
    snapshot = inspect_package(path)
    model = json.loads(json.dumps(snapshot.model))
    if drop_embedded:
        model["plugins"][0].pop("embedded", None)
    if official:
        model["plugins"][0]["source"] = "official"
        model["plugins"][0].pop("embedded", None)
    with zipfile.ZipFile(dest, "w") as archive:
        archive.writestr("model.json", json.dumps(model))
        for name, data in snapshot.files.items():
            if name == "model.json":
                continue
            if drop_embedded or official:
                if name.endswith(".smanpplugin"):
                    continue
            archive.writestr(name, data)
    return dest


def reopen(path):
    snapshot = inspect_package(path)
    api = DecisionAPI()
    for plugin in snapshot.plugins:
        if plugin.artifact is not None:
            api.approvals.approve(
                plugin.artifact, digest=plugin.artifact.digest, decision=path
            )
    api.open(path)
    return api


def test_save_writes_fingerprinted_rows(tmp_path):
    path, key, a, _b, vp, artifact = prepared(tmp_path)
    with zipfile.ZipFile(path) as archive:
        rows = json.loads(archive.read(MEMBER))["rows"]
    (row,) = rows.values()
    assert row["capability"] == METHOD
    assert row["digest"] == artifact.digest
    assert row["comparison"] == key
    assert row["view_point"] == vp
    assert row["priorities"][a] == pytest.approx(2 / 3)
    assert row["fingerprint"].startswith("sha256:")


def test_unavailable_requires_opt_in_and_matching_row(tmp_path):
    path, key, a, b, vp, _artifact = prepared(tmp_path)
    PluginStore().remove("acme.awesome", version="1.4.0")
    missing = rewrite(path, tmp_path / "missing.smanp", drop_embedded=True)
    api = DecisionAPI()
    api.open(missing)
    with pytest.raises(KeyError, match="Unavailable"):
        api.local_priority(key, vp)
    assert api.local_priority(key, vp, use_saved_priorities=True)[a] == pytest.approx(2 / 3)
    result = api.synthesize(use_saved_priorities=True)
    assert result["saved_priorities"]
    api.decision.root.judgments[key][vp] = {a: 3, b: 1}
    api._touch_model()
    with pytest.raises((KeyError, ValueError)):
        api.local_priority(key, vp, use_saved_priorities=True)


def test_save_as_keeps_opaque_payload_and_rows(tmp_path):
    path, key, a, b, vp, _artifact = prepared(tmp_path)
    PluginStore().remove("acme.awesome", version="1.4.0")
    missing = rewrite(path, tmp_path / "missing.smanp", drop_embedded=True)
    api = DecisionAPI()
    api.open(missing)
    copy = tmp_path / "copy.smanp"
    api.save(copy)
    saved = inspect_package(copy)
    judgments = saved.model["networks"][saved.model["root_id"]]["judgments"]
    assert judgments[key][vp][a] == 2
    assert MEMBER in saved.files
    again = DecisionAPI()
    again.open(copy)
    assert again.decision.root.judgments[key][vp][b] == 1


def test_saved_priorities_do_not_bypass_approval_or_missing_official(tmp_path):
    path, _key, _a, _b, _vp, artifact = prepared(tmp_path)
    PluginStore().remove("acme.awesome", version="1.4.0")
    official = rewrite(path, tmp_path / "official-missing.smanp", official=True)
    with pytest.raises(GateError) as caught:
        DecisionAPI().open(official)
    assert caught.value.payload["code"] == "smanp_update_required"

    from smanp.storage.approvals import ApprovalStore

    ApprovalStore().revoke(artifact.digest)
    api = DecisionAPI()
    with pytest.raises(GateError):
        api.open(path)


def test_cli_and_analysis_do_not_treat_saved_rows_as_answers(tmp_path, capsys):
    path, key, a, _b, vp, _artifact = prepared(tmp_path)
    PluginStore().remove("acme.awesome", version="1.4.0")
    missing = rewrite(path, tmp_path / "missing.smanp", drop_embedded=True)
    assert main(["priority", str(missing), key, "--view-point", vp]) == 1
    capsys.readouterr()
    assert (
        main(
            [
                "priority",
                str(missing),
                key,
                "--view-point",
                vp,
                "--use-saved-priorities",
            ]
        )
        == 0
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["provenance"] == "saved"
    assert payload["priorities"][a] == pytest.approx(2 / 3)
    api = DecisionAPI()
    api.open(missing)
    api.decision.analyses.append(
        __import__("smanp.model.decision", fromlist=["AnalysisInstance"]).AnalysisInstance(
            id="an_saved",
            name="Saved",
            type_id="node_sensitivity",
        )
    )
    with pytest.raises(Exception):
        api.run_analysis("an_saved")
