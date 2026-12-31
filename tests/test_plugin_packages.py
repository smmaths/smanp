"""C3 deterministic builds and digest-private loading."""

import io
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from smanp.catalog import Catalog
from smanp.library import DecisionAPI
from smanp.plugins.build import build_plugin
from smanp.plugins.loader import bind_artifact, namespace_for, resolve_release, unload
from smanp.storage import ApprovalStore, inspect_package, load_package
from smanp.storage.gate import GateError
from smanp.storage.inspection import inspect_artifact
from smanp.storage.review import export_review

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "plugin_packages"
METHOD = "acme.awesome:score"


@pytest.fixture(autouse=True)
def profile(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "smanp.storage.approvals.approval_path", lambda: tmp_path / "grants.db"
    )


def built(tmp_path, version):
    dest = tmp_path / f"awesome-{version}.smanpplugin"
    return build_plugin(FIXTURES / f"awesome-{version}", dest)


def zip_bytes(files, compression=zipfile.ZIP_DEFLATED, date_time=(2020, 1, 2, 3, 4, 6)):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=compression) as archive:
        for name, data in files.items():
            info = zipfile.ZipInfo(name, date_time=date_time)
            info.compress_type = compression
            archive.writestr(info, data)
    return stream.getvalue()


def decision_with(tmp_path, artifact_path, *, name="model.smanp"):
    api = DecisionAPI()
    goal = api.add_node(api.add_cluster("Goal").id, "Goal")
    a, b = [api.add_alternative(label) for label in ("A", "B")]
    for node in (a, b):
        api.connect(goal.id, node.id)
    model = api.decision.to_dict()
    model["documents"] = []
    model["version"] = 1
    artifact = inspect_artifact(artifact_path)
    key = api.decision.root.comparison_key_node_cluster(
        goal.id, api.decision.root.alternatives_cluster().id
    )
    model["networks"][model["root_id"]]["comparison_methods"] = {key: METHOD}
    member = "plugins/awesome.smanpplugin"
    model["plugins"] = [
        {
            "id": artifact.manifest["id"],
            "version": artifact.manifest["version"],
            "api": artifact.manifest["api"],
            "digest": artifact.digest,
            "data_versions": artifact.manifest["data_versions"],
            "embedded": member,
        }
    ]
    path = tmp_path / name
    path.write_bytes(
        zip_bytes({"model.json": json.dumps(model), member: artifact_path.read_bytes()})
    )
    return path, key, a.id, b.id, artifact


def approve_all(path):
    snapshot = inspect_package(path)
    store = ApprovalStore()
    for block in snapshot.code:
        store.approve(block, digest=block.digest, decision=path)
    for plugin in snapshot.plugins:
        if plugin.artifact is not None:
            store.approve(plugin.artifact, digest=plugin.artifact.digest, decision=path)
    return store


def test_build_is_deterministic_and_inspectable(tmp_path):
    first = built(tmp_path, "1.4")
    second = build_plugin(FIXTURES / "awesome-1.4", tmp_path / "again.smanpplugin")
    assert first.read_bytes() == second.read_bytes()
    artifact = inspect_artifact(first)
    assert artifact.manifest["id"] == "acme.awesome"
    assert "awesome/method.py" in artifact.files
    assert "LICENSE" in artifact.files
    assert "README.md" in artifact.files
    assert "docs/math.md" in artifact.files
    assert "cases.json" in artifact.files
    assert "awesome/title.txt" in artifact.files
    assert artifact.browser_modules == ("awesome/survey.js",)
    rebuilt = zip_bytes(artifact.files, compression=zipfile.ZIP_STORED)
    other = tmp_path / "stored.smanpplugin"
    other.write_bytes(rebuilt)
    assert inspect_artifact(other).digest == artifact.digest
    changed = dict(artifact.files)
    changed["README.md"] = b"changed"
    mutated = tmp_path / "changed.smanpplugin"
    mutated.write_bytes(zip_bytes(changed))
    assert inspect_artifact(mutated).digest != artifact.digest


def test_review_round_trips_built_source(tmp_path):
    archive = built(tmp_path, "1.4")
    path, _key, _a, _b, artifact = decision_with(tmp_path, archive)
    folder = export_review(path, tmp_path / "review")
    inventory = json.loads((folder / "inventory.json").read_text())
    (plugin,) = inventory["plugins"]
    copied = {
        name: (folder / relative).read_bytes()
        for name, relative in plugin["files"].items()
    }
    assert copied == artifact.files
    assert plugin["digest"] == artifact.digest


def test_unapproved_open_does_not_import(tmp_path):
    archive = built(tmp_path, "1.4")
    path, _key, _a, _b, artifact = decision_with(tmp_path, archive)
    unload(namespace_for(artifact.digest))
    with pytest.raises(GateError):
        load_package(path)
    assert namespace_for(artifact.digest) not in sys.modules
    assert "awesome" not in sys.modules


def test_approved_decision_loads_exact_release(tmp_path):
    archive = built(tmp_path, "1.4")
    path, key, a, b, artifact = decision_with(tmp_path, archive)
    store = approve_all(path)
    api = DecisionAPI()
    api.approvals = store
    api.open(path)
    vp = api.decision.view_points[0].id
    api.set_judgment(key, vp, {a: 2, b: 1})
    assert api.local_priority(key, vp)[a] == pytest.approx(2 / 3)
    assert api.catalog.release("acme.awesome").digest == artifact.digest
    assert "awesome" not in sys.modules


def test_two_releases_keep_independent_answers(tmp_path):
    old = decision_with(tmp_path, built(tmp_path, "1.4"), name="old.smanp")
    new = decision_with(tmp_path, built(tmp_path, "2.0"), name="new.smanp")
    old_api, new_api = DecisionAPI(), DecisionAPI()
    old_api.approvals = approve_all(old[0])
    new_api.approvals = approve_all(new[0])
    old_api.open(old[0])
    new_api.open(new[0])
    for api, record, expected in (
        (old_api, old, 2 / 3),
        (new_api, new, 4 / 5),
        (old_api, old, 2 / 3),
    ):
        _path, key, a, b, _artifact = record
        vp = api.decision.view_points[0].id
        api.set_judgment(key, vp, {a: 2, b: 1})
        assert api.local_priority(key, vp)[a] == pytest.approx(expected)
    old, new = old[4], new[4]
    assert old.digest != new.digest
    assert namespace_for(old.digest) in sys.modules
    assert namespace_for(new.digest) in sys.modules


@pytest.mark.parametrize("first", ["1.4", "2.0"])
def test_awesome_trial_both_orders(tmp_path, first):
    archives = {version: built(tmp_path, version) for version in ("1.4", "2.0")}
    script = FIXTURES / "trial.py"
    subprocess.run(
        [
            sys.executable,
            "-B",
            str(script),
            first,
            str(archives["1.4"]),
            str(archives["2.0"]),
        ],
        cwd=ROOT,
        env={
            **os.environ,
            "QT_QPA_PLATFORM": "offscreen",
            "QT_QPA_PLATFORMTHEME": "generic",
            "QT_STYLE_OVERRIDE": "Fusion",
            "XDG_CURRENT_DESKTOP": "generic",
        },
        check=True,
        timeout=30,
    )


def test_failed_import_cleans_namespace(tmp_path):
    project = tmp_path / "broken"
    (project / "src" / "broken").mkdir(parents=True)
    (project / "pyproject.toml").write_text(
        "\n".join(
            [
                "[project]",
                'name = "broken"',
                'version = "1.0.0"',
                '[project.entry-points."smanp.prioritizers"]',
                'score = "broken.method:Broken"',
                "[tool.smanp]",
                'id = "acme.broken"',
                'api = "1.0"',
            ]
        ),
        encoding="utf-8",
    )
    (project / "src" / "broken" / "__init__.py").write_text("", encoding="utf-8")
    (project / "src" / "broken" / "method.py").write_text(
        "raise RuntimeError('boom')\n", encoding="utf-8"
    )
    archive = build_plugin(project, tmp_path / "broken.smanpplugin")
    artifact = inspect_artifact(archive)
    namespace = namespace_for(artifact.digest)
    with pytest.raises(Exception, match="boom"):
        resolve_release(artifact)
    assert namespace not in sys.modules
    assert not any(name.startswith(namespace + ".") for name in sys.modules)


def test_revocation_and_changed_bytes_do_not_substitute(tmp_path):
    archive = built(tmp_path, "1.4")
    path, key, a, b, artifact = decision_with(tmp_path, archive)
    store = approve_all(path)
    api = DecisionAPI()
    api.approvals = store
    api.open(path)
    vp = api.decision.view_points[0].id
    api.set_judgment(key, vp, {a: 2, b: 1})
    store.revoke(artifact.digest, decision=path)
    with pytest.raises(GateError):
        api.local_priority(key, vp)
    other = built(tmp_path, "2.0")
    changed, *_rest = decision_with(tmp_path, other, name="changed.smanp")
    with pytest.raises(GateError):
        load_package(changed, approvals=store)
    catalog = Catalog()
    bind_artifact(catalog, artifact)
    with pytest.raises(KeyError):
        catalog.method("acme.awesome:other")
    unload(namespace_for(artifact.digest))
