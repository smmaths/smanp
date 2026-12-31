"""B3. Exercise the real package boundary with harmless execution markers."""

import io
import json
import zipfile

import pytest

from smanp.cli.main import main
from smanp.library import DecisionAPI
from smanp.model.decision import Decision
from smanp.storage import ApprovalStore, inspect_package, load_package
from smanp.storage.gate import GateError
from smanp.storage.inspection import artifact_digest


@pytest.fixture(autouse=True)
def profile(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "smanp.storage.approvals.approval_path", lambda: tmp_path / "grants.db"
    )
    monkeypatch.setenv("SMANP_IPC_DIR", str(tmp_path))


def zip_bytes(files):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return stream.getvalue()


def package(tmp_path, *, official=False, changed=""):
    api = DecisionAPI()
    goal = api.add_node(api.add_cluster("Goal").id, "Goal")
    for name in ("A", "B"):
        api.connect(goal.id, api.add_alternative(name).id)
    model = api.decision.to_dict()
    model["documents"] = []
    marker = tmp_path / "ran"
    source = f"from pathlib import Path\nPath({str(marker)!r}).touch()\n"
    model.update(version=1, helper_code=source + changed)
    model["networks"][model["root_id"]]["interpreter"] = "x"
    manifest = dict(
        id="org.awesome",
        version="1.4",
        api="1.0",
        data_versions={"analysis:test": 1},
        entry_points={"analysis:test": "example:Test"},
    )
    plugin = {
        "manifest.json": json.dumps(manifest).encode(),
        "example.py": source.encode(),
    }
    lock = dict(manifest, digest=artifact_digest(plugin))
    model["analyses"] = [dict(id="a", name="Test", type_id="org.awesome:test")]
    files = {}
    if official:
        model["plugins"] = [
            dict(lock, source="official", min_smanp="3.0"),
            dict(lock, id="org.second", source="official", digest="sha256:" + "2" * 64),
        ]
        files["plugins/saved-priorities.json"] = "{}"
    else:
        member = "plugins/example.smanpplugin"
        model["plugins"] = [dict(lock, embedded=member)]
        files[member] = zip_bytes(plugin)
    path = tmp_path / "model.smanp"
    path.write_bytes(zip_bytes({"model.json": json.dumps(model), **files}))
    return path, marker, model


def test_mixed_legacy_and_changed(tmp_path, monkeypatch, capsys):
    path, marker, model = package(tmp_path)
    snapshot = inspect_package(path)
    store = ApprovalStore()
    for block in snapshot.code:
        store.approve(block, digest=block.digest, decision=path)
    with monkeypatch.context() as patch:
        patch.setattr(
            Decision,
            "_from_inspected_dict",
            lambda *_: pytest.fail("premature migration"),
        )
        with pytest.raises(GateError):
            load_package(path)
        assert main(["synthesize", str(path)]) == 1
        error = json.loads(capsys.readouterr().err)
        assert error["code"] == "plugin_untrusted"
        assert error["items"][0]["id"] == "org.awesome"
        assert "touch" not in str(error)
        model.pop("plugins")
        model["analyses"] = []
        with pytest.raises(GateError):
            Decision.from_dict(model)
    api = DecisionAPI()
    api.review = lambda items: True
    api.open(path)
    # Approval authorizes import. This fixture is not a loadable analysis, so
    # the decision opens with the capability unavailable.
    assert marker.exists()
    with pytest.raises(KeyError, match="Unknown analysis"):
        api.run_analysis("a")
    api.save()
    saved = inspect_package(path)
    assert saved.model["version"] == 4
    assert saved.plugins[0].lock["digest"] == snapshot.plugins[0].lock["digest"]
    marker.unlink()
    package(tmp_path, changed="\n")
    with pytest.raises(GateError) as exc:
        load_package(path)
    assert [i["role"] for i in exc.value.payload["items"]] == ["helper"]
    assert not marker.exists()


def test_official_update(tmp_path, qtbot, monkeypatch, capsys):
    from smanp.ui.main_window import MainWindow, QMessageBox

    path, marker, _ = package(tmp_path)
    item = inspect_package(path).plugins[0].artifact
    store = ApprovalStore()
    store.approve(item, digest=item.digest, decision=path)
    path, marker, model = package(tmp_path, official=True)
    for block in inspect_package(path).code:
        store.approve(block, digest=block.digest, decision=path)
    assert main(["synthesize", str(path)]) == 1
    error = json.loads(capsys.readouterr().err)
    assert error["code"] == "smanp_update_required"
    assert [i["id"] for i in error["missing"]] == ["org.awesome", "org.second"]
    assert "Update SMAnp" in error["message"] and "3.0" in error["message"]
    messages = []
    monkeypatch.setattr(
        QMessageBox, "critical", lambda parent, title, msg: messages.append(msg)
    )
    window = MainWindow()
    qtbot.addWidget(window)
    old = window.api.decision
    window.api.review = lambda items: pytest.fail("approval cannot replace an update")
    window.open_path(str(path))
    assert window.api.decision is old and messages == [error["message"]]
    assert not marker.exists()
    catalog = {(p["id"], p["version"]): p["digest"] for p in model["plugins"]}
    window.api.approvals = ApprovalStore(catalog=catalog)
    window.api.open(path)
    assert window.api.path == path and not marker.exists()


def test_startup_review_and_cancel(tmp_path, qtbot, monkeypatch):
    from smanp.ui.file_open import FileOpenRouter
    from smanp.ui.main_window import MainWindow, QMessageBox

    path, marker, _ = package(tmp_path)
    window = MainWindow()
    qtbot.addWidget(window)
    original = window.api.decision

    def cancel(dialog):
        assert dialog.defaultButton() == dialog.button(
            QMessageBox.StandardButton.Cancel
        )
        assert (
            "example.py" in dialog.detailedText() and "touch()" in dialog.detailedText()
        )
        dialog.defaultButton().click()

    monkeypatch.setattr(QMessageBox, "exec", cancel)
    router = FileOpenRouter()
    router.request(str(path))
    router.bind(window.open_path)
    assert window.api.decision is original and window.api.path is None
    assert not ApprovalStore().path.exists() and not marker.exists()


def test_live_edits_import_refresh_and_ipc(tmp_path, qtbot, monkeypatch):
    from smanp.ui.main_window import MainWindow
    from smanp.sdmod_import import SdmodImportResult
    from smanp.ipc.client import call_open_window
    from smanp.ipc.server import IpcServer

    path, marker, model = package(tmp_path)
    window = MainWindow()
    qtbot.addWidget(window)
    api = window.api
    node = api.add_node(api.add_cluster("Test").id, "Node")
    api.review = lambda items: False
    previous = api.decision.to_dict()
    with pytest.raises(GateError):
        api.set_node_combiner(
            node.id, node.combiner, interpreter="x", expr=model["helper_code"]
        )
    assert api.decision.to_dict() == previous
    imported = Decision.new()
    imported.helper_code = model["helper_code"]
    monkeypatch.setattr(
        "smanp.sdmod_import.import_sdmod_file", lambda path: SdmodImportResult(imported)
    )
    with pytest.raises(GateError):
        api.import_sdmod(path)
    assert api.decision.to_dict() == previous
    api.decision.helper_code = model["helper_code"]
    api.decision.root.interpreter = "x"
    for operation in [
        api.synthesize_preview,
        lambda: api.add_analysis("missing"),
        lambda: api.set_comparison_method("key", "pairwise"),
        api.build_survey,
        lambda: api.import_survey_response({}, dry_run=True),
    ]:
        with pytest.raises(GateError):
            operation()
    window.data_panel.refresh()
    window.analysis_panel.refresh()
    window.synthesis_panel.refresh()
    server = IpcServer(str(path), window._ipc._handle)
    server.start()
    try:
        with pytest.raises(GateError) as exc:
            call_open_window(str(path), {"op": "list-reports"})
        assert exc.value.payload["code"] == "plugin_untrusted"
    finally:
        server.stop()
    assert not marker.exists()


def test_replacement_during_review(tmp_path):
    path, marker, _ = package(tmp_path)
    api = DecisionAPI()
    previous = api.decision

    def replace_during_review(items):
        package(tmp_path, changed="# new revision")
        return True

    api.review = replace_during_review
    with pytest.raises(GateError) as exc:
        api.open(path)
    assert exc.value.payload["code"] == "decision_changed"
    assert api.decision is previous
    assert not api.approvals.path.exists() and not marker.exists()


def test_desktop_approval_and_unavailable_analysis(tmp_path, qtbot, monkeypatch):
    from smanp.ui.main_window import MainWindow, QMessageBox

    path, marker, _ = package(tmp_path)
    window = MainWindow()
    qtbot.addWidget(window)

    def approve(dialog):
        assert "Used by analysis:test / a" in dialog.detailedText()
        next(b for b in dialog.buttons() if b.text() == "Approve all").click()

    monkeypatch.setattr(QMessageBox, "exec", approve)
    monkeypatch.setattr(QMessageBox, "critical", lambda *args: pytest.fail(str(args)))
    window.open_path(str(path))
    assert window.api.path == path
    assert "Unavailable analysis" in window.analysis_panel.type_pill.text()
    window._ipc.stop()
    assert load_package(path).analyses[0].id == "a"
