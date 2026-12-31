"""C5 exact plugin locks, embedding and official references."""

import json
import shutil
import zipfile
from pathlib import Path

import pytest

from smanp.cli.main import main
from smanp.library import DecisionAPI
from smanp.plugins.build import build_plugin
from smanp.plugins.store import PluginStore
from smanp.storage.gate import GateError
from smanp.storage.inspection import inspect_package
from smanp.storage.package import PLUGIN_VERSION, load_package, save_package

FIXTURES = Path(__file__).resolve().parent / "plugin_packages"
METHOD = "acme.awesome:score"


@pytest.fixture(autouse=True)
def profile(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "smanp.storage.approvals.approval_path", lambda: tmp_path / "grants.db"
    )
    official = tmp_path / "official"
    official.mkdir()
    monkeypatch.setattr("smanp.plugins.store.official_root", lambda: official)
    monkeypatch.setenv("SMANP_IPC_DIR", str(tmp_path / "ipc"))
    return official


def built(tmp_path, version="1.4"):
    return build_plugin(FIXTURES / f"awesome-{version}", tmp_path / f"awesome-{version}.smanpplugin")


def install(tmp_path, archive):
    from smanp.storage.inspection import inspect_artifact

    store = PluginStore()
    artifact = inspect_artifact(archive)
    store.install(archive, digest=artifact.digest)
    return artifact


def new_model():
    api = DecisionAPI()
    goal = api.add_node(api.add_cluster("Goal").id, "Goal")
    a, b = [api.add_alternative(label) for label in ("A", "B")]
    for node in (a, b):
        api.connect(goal.id, node.id)
    key = api.decision.root.comparison_key_node_cluster(
        goal.id, api.decision.root.alternatives_cluster().id
    )
    return api, key, a.id, b.id


def approve_open(path):
    snapshot = inspect_package(path)
    api = DecisionAPI()
    for block in snapshot.code:
        api.approvals.approve(block, digest=block.digest, decision=path)
    for plugin in snapshot.plugins:
        if plugin.artifact is not None:
            api.approvals.approve(
                plugin.artifact, digest=plugin.artifact.digest, decision=path
            )
    api.open(path)
    return api


def test_legacy_models_still_write_v2_or_v3(tmp_path):
    api, _key, _a, _b = new_model()
    path = tmp_path / "plain.smanp"
    api.save(path)
    with zipfile.ZipFile(path) as archive:
        model = json.loads(archive.read("model.json"))
    assert model["version"] in (2, 3)
    assert "plugins" not in model


def test_independent_save_embeds_and_round_trips(tmp_path):
    artifact = install(tmp_path, built(tmp_path))
    api, key, a, b = new_model()
    api.set_comparison_method(key, METHOD)
    vp = api.decision.view_points[0].id
    api.set_judgment(key, vp, {a: 2, b: 1})
    path = tmp_path / "plugin.smanp"
    api.save(path)
    snapshot = inspect_package(path)
    assert snapshot.model["version"] == PLUGIN_VERSION
    (lock,) = snapshot.model["plugins"]
    assert lock["digest"] == artifact.digest
    assert lock["embedded"].startswith("plugins/")
    assert "runtime" in lock
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
    assert any(name.endswith(".smanpplugin") for name in names)

    other = tmp_path / "copy.smanp"
    opened = approve_open(path)
    opened.save(other)
    again = approve_open(other)
    assert again.local_priority(key, vp)[a] == pytest.approx(2 / 3)


def test_save_as_keeps_embedded_release_after_promotion(tmp_path, profile):
    artifact = install(tmp_path, built(tmp_path, "1.4"))
    api, key, a, b = new_model()
    api.set_comparison_method(key, METHOD)
    path = tmp_path / "old.smanp"
    api.save(path)
    promoted = built(tmp_path, "2.0")
    shutil.copyfile(promoted, profile / "awesome-2.0.smanpplugin")
    opened = approve_open(path)
    copy = tmp_path / "saved-as.smanp"
    opened.save(copy)
    snapshot = inspect_package(copy)
    assert snapshot.plugins[0].lock["version"] == "1.4.0"
    assert snapshot.plugins[0].lock["digest"] == artifact.digest
    assert snapshot.plugins[0].artifact is not None


def test_official_save_stores_reference_only(tmp_path, profile):
    archive = built(tmp_path, "2.0")
    shutil.copyfile(archive, profile / "awesome-2.0.smanpplugin")
    api, key, a, b = new_model()
    api.set_comparison_method(key, METHOD)
    path = tmp_path / "official.smanp"
    api.save(path)
    snapshot = inspect_package(path)
    (requirement,) = snapshot.plugins
    assert requirement.lock["source"] == "official"
    assert "embedded" not in requirement.lock
    with zipfile.ZipFile(path) as archive_file:
        assert not any(
            name.startswith("plugins/") and name.endswith(".smanpplugin")
            for name in archive_file.namelist()
        )
        blob = archive_file.read("model.json")
    assert b"awesome/method.py" not in blob
    assert b"def prioritize" not in blob


def test_missing_official_asks_to_update(tmp_path, profile, capsys):
    archive = built(tmp_path, "2.0")
    shutil.copyfile(archive, profile / "awesome-2.0.smanpplugin")
    api, key, _a, _b = new_model()
    api.set_comparison_method(key, METHOD)
    path = tmp_path / "need-update.smanp"
    api.save(path)
    (profile / "awesome-2.0.smanpplugin").unlink()
    with pytest.raises(GateError) as caught:
        load_package(path)
    assert caught.value.payload["code"] == "smanp_update_required"
    assert main(["info", str(path)]) == 1
    err = json.loads(capsys.readouterr().err)
    assert err["code"] == "smanp_update_required"
    assert "Update SMAnp" in err["message"]


def test_inactive_network_keeps_lock_and_failed_write_preserves_original(tmp_path, monkeypatch):
    install(tmp_path, built(tmp_path))
    api, key, _a, _b = new_model()
    api.set_comparison_method(key, METHOD)
    path = tmp_path / "keep.smanp"
    api.save(path)
    original = path.read_bytes()

    def boom(*_args, **_kwargs):
        raise ValueError("disk full")

    monkeypatch.setattr("smanp.storage.package.os.replace", boom)
    api.decision.name = "Changed"
    with pytest.raises(ValueError, match="disk full"):
        api.save()
    assert path.read_bytes() == original
    monkeypatch.undo()

    opened = approve_open(path)
    from smanp.model.network import Network

    unused = Network.new_root("Unused")
    unused.comparison_methods["cmp"] = METHOD
    opened.decision.networks[unused.id] = unused
    opened.save()
    snapshot = inspect_package(path)
    assert any(use[1] == unused.id for use in snapshot.plugins[0].uses)


def test_conflict_does_not_substitute(tmp_path):
    artifact = install(tmp_path, built(tmp_path))
    api, key, a, b = new_model()
    api.set_comparison_method(key, METHOD)
    path = tmp_path / "pinned.smanp"
    api.save(path)
    store = PluginStore()
    store.remove("acme.awesome", version="1.4.0")
    project = tmp_path / "changed"
    shutil.copytree(FIXTURES / "awesome-1.4", project)
    method = project / "src" / "awesome" / "method.py"
    method.write_text(method.read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")
    other = build_plugin(project, tmp_path / "changed.smanpplugin")
    from smanp.storage.inspection import inspect_artifact

    store.install(other, digest=inspect_artifact(other).digest)
    opened = approve_open(path)
    vp = opened.decision.view_points[0].id
    opened.set_judgment(key, vp, {a: 2, b: 1})
    # Embedded copy still wins over a conflicting installed digest.
    assert opened.catalog.release("acme.awesome").digest == artifact.digest
    assert opened.local_priority(key, vp)[a] == pytest.approx(2 / 3)


def test_known_answer_drift_is_recorded(tmp_path, monkeypatch):
    install(tmp_path, built(tmp_path))
    api, key, _a, _b = new_model()
    api.set_comparison_method(key, METHOD)
    path = tmp_path / "cases.smanp"
    api.save(path)
    opened = approve_open(path)
    assert opened.decision.runtime_notes == []

    def drift(*_args, **_kwargs):
        return [
            {
                "digest": "sha256:" + "0" * 64,
                "case": "linear",
                "expected": {"a": 1},
                "actual": {"a": 0},
            }
        ]

    monkeypatch.setattr("smanp.plugins.cases.check_artifact", drift)
    again = approve_open(path)
    assert again.decision.runtime_notes
