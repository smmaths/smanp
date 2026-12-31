"""B2 — Only explicit approval or verified distribution bytes establish trust."""

import json
import sqlite3
import subprocess
import sys
import zipfile
from dataclasses import replace

import pytest

from smanp.cli.main import _api
from smanp.library import DecisionAPI, PreparedSynthesisSession
from smanp.storage import (
    ApprovalStore,
    InspectionError,
    inspect_artifact,
    inspect_package,
)


@pytest.fixture(autouse=True)
def profile(tmp_path, monkeypatch):
    # Use a private home on all three platforms.
    for key in ("HOME", "USERPROFILE", "LOCALAPPDATA", "XDG_CONFIG_HOME"):
        monkeypatch.setenv(key, str(tmp_path))


def plugin(tmp_path, version="1.4", source="class Awesome: pass"):
    path = tmp_path / "awesome.smanpplugin"
    manifest = {
        "id": "acme.awesome",
        "version": version,
        "api": "1.0",
        "name": "Awesome",
        "official": True,
        "approved": True,
        "data_versions": {"prioritizer:score": 1},
        "entry_points": {"prioritizer:score": "awesome:Awesome"},
    }
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("manifest.json", json.dumps(manifest))
        archive.writestr("awesome.py", source)
    return inspect_artifact(path)


def decision(tmp_path, interpreter="x"):
    api = DecisionAPI()
    api.new("Test")
    goal = api.add_node(api.add_cluster("Goal").id, "Goal")
    for name in ("A", "B"):
        api.connect(goal.id, api.add_alternative(name).id)
    api.decision.root.interpreter = interpreter
    from smanp.storage import save_package
    path = tmp_path / "test.smanp"
    save_package(api.decision, path)
    (item,) = inspect_package(path).code
    return path, item


def test_scope_and_save_as(tmp_path, monkeypatch):
    original, item = decision(tmp_path)
    store = ApprovalStore()
    assert store.status(item, decision=original) == "unapproved"
    assert not store.path.exists()
    store.approve(item, digest=item.digest, decision=original)
    client = _api(str(original))
    monkeypatch.chdir(tmp_path)
    other = ApprovalStore()
    assert other.status(item, decision=original.name) == "decision"
    copy = client.save(tmp_path / "copy.smanp")
    assert other.status(item, decision=copy) == "unapproved"
    assert other.status(item) == "unapproved"
    moved = original.rename(tmp_path / "moved.smanp")
    assert other.status(item, decision=moved) == "unapproved"
    with pytest.raises(TypeError):
        store.approve_installed(item, digest=item.digest)


def test_exact_role_and_live_bytes(tmp_path):
    path, item = decision(tmp_path)
    ApprovalStore().approve(item, digest=item.digest, decision=path)
    api = _api(str(path))
    api.decision.helper_code = "x"
    api.decision.root.interpreter = "x "
    with pytest.raises(PermissionError):
        api.save()
    from smanp.storage import save_package
    save_package(api.decision, path)
    code = inspect_package(path).code
    assert {block.role for block in code} == {"network interpreter", "helper"}
    assert all(
        api.approvals.status(block, decision=path) == "unapproved" for block in code
    )
    with pytest.raises(InspectionError):
        api.approvals.require(replace(item, role="helper"), decision=path)
    with pytest.raises(InspectionError):
        api.approvals.approve(code[0], digest=item.digest, decision=path)


def test_scoped_installed_and_revoked(tmp_path):
    first, second = tmp_path / "a.smanp", tmp_path / "b.smanp"
    store, reader = ApprovalStore(), ApprovalStore()
    item = plugin(tmp_path)
    store.approve(item, digest=item.digest, decision=first)
    reader.require(item, decision=first)
    with pytest.raises(PermissionError, match="unapproved"):
        reader.require(item, decision=second)
    store.approve_installed(item, digest=item.digest)
    assert reader.status(item, decision=second) == "installed"
    store.revoke(item.digest, decision=first)
    with pytest.raises(PermissionError, match="revoked"):
        reader.require(item, decision=first)
    reader.require(item, decision=second)
    store.approve(item, digest=item.digest, decision=first)
    store.revoke(item.digest)
    for scope in (first, second, None):
        assert reader.status(item, decision=scope) == "revoked"
    store.approve(item, digest=item.digest, decision=second)
    assert reader.status(item, decision=first) == "revoked"
    assert reader.status(item, decision=second) == "decision"


def test_official_requires_host_catalog_and_exact_identity(tmp_path):
    independent = plugin(tmp_path)
    official = plugin(tmp_path, "2.0")
    modified = plugin(tmp_path, "2.0", "class Awesome: version = 2")
    assert ApprovalStore().status(official) == "unapproved"
    for key in [("other.awesome", "2.0"), ("acme.awesome", "1.4")]:
        assert (
            ApprovalStore(catalog={key: official.digest}).status(official)
            == "unapproved"
        )
    store = ApprovalStore(catalog={("acme.awesome", "2.0"): official.digest})
    assert store.status(official) == "official"
    assert store.status(independent) == "unapproved"
    assert store.status(modified) == "unapproved"
    store.approve_installed(independent, digest=independent.digest)
    assert store.status(independent) == "installed"
    assert store.status(plugin(tmp_path, "1.4", "changed")) == "unapproved"
    ApprovalStore().revoke(official.digest)
    with pytest.raises(PermissionError, match="revoked"):
        store.require(official)


def test_changed_artifact_and_corrupt_store_fail_closed(tmp_path):
    store = ApprovalStore()
    item = plugin(tmp_path)
    store.approve_installed(item, digest=item.digest)
    item.files["awesome.py"] += b"\n"
    with pytest.raises(InspectionError):
        store.require(item)
    item = plugin(tmp_path)
    item.manifest["version"] = "2.0"
    with pytest.raises(InspectionError):
        store.require(item)
    store.path.write_bytes(b"not sqlite")
    with pytest.raises(sqlite3.DatabaseError):
        store.require(plugin(tmp_path))


def test_model_cannot_supply_approval(tmp_path):
    path, item = decision(tmp_path)
    with zipfile.ZipFile(path) as archive:
        files = {name: archive.read(name) for name in archive.namelist()}
    data = json.loads(files["model.json"])
    data.update(approved=True, approvals=[item.digest], catalog={"helper": item.digest})
    files["model.json"] = json.dumps(data).encode()
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    with pytest.raises(PermissionError, match="unapproved"):
        _api(str(path))


def test_desktop_and_cli_recheck_on_next_synthesis(tmp_path, qapp, qtbot):
    from smanp.ui.main_window import MainWindow

    marker = tmp_path / "ran"
    path, block = decision(
        tmp_path,
        f"def interpret(x):\n    from pathlib import Path\n    Path({str(marker)!r}).touch()\n    return x",
    )
    name = qapp.applicationName()
    try:
        qapp.setApplicationName("Temporary desktop name")
        window = MainWindow()
        qtbot.addWidget(window)
        window.api.approvals.approve(block, digest=block.digest, decision=path)
        window.api.open(path)
    finally:
        qapp.setApplicationName(name)
    api = window.api
    api.approvals.approve(block, digest=block.digest, decision=path)
    session = PreparedSynthesisSession()
    api.synthesize(session=session)
    assert marker.exists()
    marker.unlink()

    # A fresh process has a different Qt environment and no shared Python objects.
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys
from smanp.cli.main import _api
from smanp.storage import inspect_package
path = sys.argv[1]
client = _api(path)
item, = inspect_package(path).code
client.approvals.require(item, decision=path)
client.approvals.revoke(item.digest, decision=path)
""",
            str(path),
        ],
        check=True,
        timeout=30,
    )
    with pytest.raises(PermissionError, match="revoked"):
        api.synthesize_preview(session=session)
    assert not marker.exists()

    from smanp.cli.main import main

    assert main(["synthesize", str(path)]) == 1
    assert not marker.exists()
    api.approvals.approve(block, digest=block.digest, decision=path)
    assert main(["synthesize", str(path)]) == 0
    assert marker.exists()
