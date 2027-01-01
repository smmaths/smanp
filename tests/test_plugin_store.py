"""C4 installed releases and development snapshots."""

import json
import shutil
import zipfile
from pathlib import Path

import pytest

from smanp.cli.main import main
from smanp.library import DecisionAPI
from smanp.plugins.build import build_plugin
from smanp.plugins.store import PluginStore, StoreError
from smanp.storage.inspection import inspect_artifact, inspect_package

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "plugin_packages"
METHOD = "acme.awesome:score"


@pytest.fixture(autouse=True)
def profile(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "smanp.storage.approvals.approval_path", lambda: tmp_path / "grants.db"
    )
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("SMANP_IPC_DIR", str(tmp_path / "ipc"))


def store(tmp_path, official=None):
    return PluginStore(tmp_path / "plugins", official=official or tmp_path / "official")


def built(tmp_path, version="1.4", name=None):
    dest = tmp_path / (name or f"awesome-{version}.smanpplugin")
    return build_plugin(FIXTURES / f"awesome-{version}", dest)


def project_copy(tmp_path, version="1.4"):
    dest = tmp_path / f"awesome-{version}-src"
    shutil.copytree(FIXTURES / f"awesome-{version}", dest)
    return dest


def decision_with(tmp_path, artifact, *, name="model.smanp"):
    api = DecisionAPI()
    goal = api.add_node(api.add_cluster("Goal").id, "Goal")
    a, b = [api.add_alternative(label) for label in ("A", "B")]
    for node in (a, b):
        api.connect(goal.id, node.id)
    model = api.decision.to_dict()
    model["documents"] = []
    model["version"] = 1
    key = api.decision.root.comparison_key_node_cluster(
        goal.id, api.decision.root.alternatives_cluster().id
    )
    model["networks"][model["root_id"]]["comparison_methods"] = {key: METHOD}
    model["plugins"] = [
        {
            "id": artifact.manifest["id"],
            "version": artifact.manifest["version"],
            "api": artifact.manifest["api"],
            "digest": artifact.digest,
            "data_versions": artifact.manifest["data_versions"],
        }
    ]
    path = tmp_path / name
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("model.json", json.dumps(model))
    return path, key, a.id, b.id


def test_inspect_does_not_import_or_install(tmp_path):
    archive = built(tmp_path)
    plugins = store(tmp_path)
    info = plugins.inspect(archive)
    assert info["id"] == "acme.awesome"
    assert info["digest"] == inspect_artifact(archive).digest
    assert plugins.records() == []
    project = plugins.inspect(FIXTURES / "awesome-1.4")
    assert project["digest"] == info["digest"]
    assert project["development"] is True


def test_install_requires_matching_digest_and_rejects_conflicts(tmp_path):
    archive = built(tmp_path)
    other = built(tmp_path, "2.0")
    plugins = store(tmp_path)
    digest = inspect_artifact(archive).digest
    with pytest.raises(StoreError, match="digest"):
        plugins.install(archive, digest="sha256:" + "0" * 64)
    plugins.install(archive, digest=digest)
    conflict_project = project_copy(tmp_path)
    method = conflict_project / "src" / "awesome" / "method.py"
    method.write_text(method.read_text(encoding="utf-8") + "\n# other bits\n", encoding="utf-8")
    conflict = build_plugin(conflict_project, tmp_path / "conflict.smanpplugin")
    with pytest.raises(StoreError, match="Conflicting"):
        plugins.install(conflict, digest=inspect_artifact(conflict).digest)
    # Same ID is not enough: 2.0 has a different version, so it can sit beside 1.4.
    plugins.install(other, digest=inspect_artifact(other).digest)
    listed = plugins.discovery()
    assert {row["version"] for row in listed["installed"]} == {"1.4.0", "2.0.0"}


def test_export_disable_remove_and_redistribution(tmp_path):
    archive = built(tmp_path)
    plugins = store(tmp_path)
    digest = inspect_artifact(archive).digest
    plugins.install(archive, digest=digest)
    exported = plugins.export("acme.awesome", tmp_path / "out.smanpplugin", version="1.4.0")
    assert inspect_artifact(exported).digest == digest
    plugins.disable("acme.awesome", version="1.4.0")
    assert plugins.installed_catalog() == {}
    plugins.enable("acme.awesome", version="1.4.0")
    plugins.remove("acme.awesome", version="1.4.0")
    assert plugins.records() == []

    project = project_copy(tmp_path)
    text = (project / "pyproject.toml").read_text(encoding="utf-8")
    (project / "pyproject.toml").write_text(
        text.replace('api = "1.0"', 'api = "1.0"\nredistributable = false'),
        encoding="utf-8",
    )
    restricted = build_plugin(project, tmp_path / "restricted.smanpplugin")
    plugins.install(restricted, digest=inspect_artifact(restricted).digest)
    with pytest.raises(StoreError, match="redistributed"):
        plugins.export("acme.awesome", tmp_path / "nope.smanpplugin")


def test_official_releases_are_inspectable_and_not_removable(tmp_path):
    official = tmp_path / "official"
    official.mkdir()
    archive = built(tmp_path)
    shutil.copyfile(archive, official / "awesome.smanpplugin")
    plugins = store(tmp_path, official=official)
    (row,) = plugins.records()
    assert row["source"] == "official"
    assert plugins.inspect("acme.awesome")["digest"] == row["digest"]
    with pytest.raises(StoreError, match="SMAnp updates"):
        plugins.remove("acme.awesome")
    with pytest.raises(StoreError, match="SMAnp updates"):
        plugins.install(archive, digest=row["digest"])


def test_link_edit_reload_and_unlink_keep_snapshots(tmp_path):
    project = project_copy(tmp_path)
    plugins = store(tmp_path)
    first = plugins.inspect(project)["digest"]
    linked = plugins.link(project, digest=first)
    snapshot = Path(linked["path"])
    original = snapshot.read_bytes()
    method = project / "src" / "awesome" / "method.py"
    method.write_text(method.read_text(encoding="utf-8") + "\n# edited\n", encoding="utf-8")
    assert snapshot.read_bytes() == original
    assert inspect_artifact(snapshot).digest == first
    edited = plugins.inspect(project)["digest"]
    assert edited != first
    with pytest.raises(StoreError, match="digest"):
        plugins.reload("acme.awesome", digest=first)
    reloaded = plugins.reload("acme.awesome", digest=edited)
    assert reloaded["digest"] == edited
    assert reloaded["development"] is True
    unlinked = plugins.unlink("acme.awesome")
    assert unlinked["development"] is False
    assert unlinked["digest"] == edited


def test_installed_release_opens_reference_lock_after_install(tmp_path):
    archive = built(tmp_path)
    artifact = inspect_artifact(archive)
    plugins = store(tmp_path)
    path, key, a, b = decision_with(tmp_path, artifact)
    snapshot = inspect_package(
        path, installed=plugins.installed_catalog(), sources=plugins.sources()
    )
    assert snapshot.plugins[0].status == "missing_independent"
    plugins.install(archive, digest=artifact.digest)
    api = DecisionAPI()
    api.open(path)
    vp = api.decision.view_points[0].id
    api.set_judgment(key, vp, {a: 2, b: 1})
    assert api.local_priority(key, vp)[a] == pytest.approx(2 / 3)


def test_reload_does_not_substitute_a_pinned_digest(tmp_path):
    project = project_copy(tmp_path)
    plugins = store(tmp_path)
    first = plugins.inspect(project)["digest"]
    plugins.link(project, digest=first)
    artifact = inspect_artifact(plugins.inspect("acme.awesome")["path"])
    path, key, a, b = decision_with(tmp_path, artifact)
    api = DecisionAPI()
    api.open(path)
    method = project / "src" / "awesome" / "method.py"
    method.write_text(method.read_text(encoding="utf-8") + "\n# edited\n", encoding="utf-8")
    api.open(path)
    vp = api.decision.view_points[0].id
    api.set_judgment(key, vp, {a: 2, b: 1})
    assert api.local_priority(key, vp)[a] == pytest.approx(2 / 3)
    edited = plugins.inspect(project)["digest"]
    plugins.reload("acme.awesome", digest=edited)
    snapshot = inspect_package(
        path,
        installed=plugins.installed_catalog(),
        sources=plugins.sources(),
    )
    assert snapshot.plugins[0].status == "conflict"
    api.open(path)
    with pytest.raises(Exception):
        api.catalog.method(METHOD)


def test_cli_list_inspect_and_install(tmp_path, capsys):
    archive = built(tmp_path)
    digest = inspect_artifact(archive).digest
    assert main(["plugin", "inspect", str(archive)]) == 0
    inspected = json.loads(capsys.readouterr().out)
    assert inspected["digest"] == digest
    assert main(["plugin", "install", str(archive), "--digest", digest]) == 0
    capsys.readouterr()
    assert main(["plugin", "list"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert digest in {row["digest"] for row in listed["installed"]}
    path, _key, _a, _b = decision_with(tmp_path, inspect_artifact(archive))
    assert main(["plugin", "list", "--model", str(path)]) == 0
    inventory = json.loads(capsys.readouterr().out)
    assert inventory["decision"][0]["status"] == "installed"
    assert inventory["decision"][0]["uses"]
