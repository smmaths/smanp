"""Run with python -I -B against a wheel, without an editable checkout."""

import math
import os
from pathlib import Path
import platform
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4
from zipfile import ZipFile


def profile(root):
    root.mkdir()
    for name in (
        "HOME",
        "USERPROFILE",
        "LOCALAPPDATA",
        "XDG_CONFIG_HOME",
        "MPLCONFIGDIR",
    ):
        os.environ[name] = str(root)


def verify(work, *, desktop=False):
    profile(work / "author")
    import smanp
    from smanp.agent_skills.catalog import install_skill
    from smanp.cli.main import _plugin_examples
    from smanp.library import DecisionAPI
    from smanp.plugins.build import build_plugin
    from smanp.plugins.store import PluginStore
    from smanp.storage.gate import GateError
    from smanp.storage.inspection import inspect_artifact
    from smanp.storage.review import trust_digest

    assert Path(smanp.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
    if os.environ.get("SMANP_VERIFY_READ_ONLY") == "1":
        package = Path(smanp.__file__).resolve().parent
        probe = package / f".write-check-{uuid4().hex}"
        try:
            probe.touch(exist_ok=False)
        except PermissionError:
            print("Verified read-only installation")
        else:
            probe.unlink()
            raise AssertionError("Installed package is writable")
    print(platform.platform(), sys.version, smanp.__file__)
    for target in ("generic", "cursor", "claude", "chatgpt"):
        written = install_skill(
            "build-smanp-plugin", target=target, directory=work / target
        )
        assert len(written) >= 2
    examples = _plugin_examples()["examples"]
    assert set(examples) == {"roc", "simos", "macbeth", "ai_markdown", "leave_one_out"}
    for name in examples:
        _plugin_examples(name, work / name)
        package = build_plugin(work / name)
        artifact = inspect_artifact(package)
        if name == "roc":
            digest = artifact.digest
            PluginStore().install(package, digest=digest)
    api = DecisionAPI()
    goal = api.add_node(api.add_cluster("Goal").id, "Choice")
    nodes = [api.add_alternative(label) for label in ("A", "B")]
    for node in nodes:
        api.connect(goal.id, node.id)
    net = api.decision.root
    key = net.comparison_key_node_cluster(goal.id, net.alternatives_cluster().id)
    vp = api.decision.view_points[0].id
    api.set_comparison_method(key, "examples.roc:roc")
    api.set_judgment(key, vp, [node.id for node in nodes])
    item = api.add_analysis("structure_summary")
    path = api.save(work / "trial.smanp")
    with ZipFile(path) as archive:
        assert sum(name.endswith(".smanpplugin") for name in archive.namelist()) == 1
    if desktop:
        profile(work / "desktop")
        verify_desktop(path, digest, key, vp, nodes[0].id, item.id)
        return
    profile(work / "reader")
    reader = DecisionAPI()
    try:
        reader.open(path)
    except GateError as exc:
        assert exc.payload["code"] == "plugin_untrusted"
    else:
        raise AssertionError("New profile bypassed review")
    trust_digest(path, digest)
    reader.open(path)
    assert math.isclose(reader.local_priority(key, vp)[nodes[0].id], 0.75)
    assert reader.run_analysis(item.id)
    print("Installed plugin round trip passed")


def verify_desktop(path, digest, key, vp, first, analysis_id):
    """Drive the installed main window and real nested Qt review dialogs."""
    os.environ["SMANP_IPC_DIR"] = str(path.parent / "ipc")
    from PySide6.QtCore import QModelIndex, QTimer, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QLabel, QMessageBox
    from smanp.ui.main_window import MainWindow
    from smanp.ui.preferences import apply_appearance

    app = QApplication(["smanp-ui"])
    apply_appearance(app=app)
    window = MainWindow()
    window.show()
    print("Desktop platform", app.platformName(), flush=True)
    pending = ["cancel", "approve"]
    errors = []

    def record_exception(kind, value, traceback):
        # Qt callbacks may report failures without making the process fail.
        errors.append(str(value))
        previous_hook(kind, value, traceback)

    def review_dialog():
        dialog = app.activeModalWidget()
        if not isinstance(dialog, QMessageBox):
            return
        # macOS can suppress the QMessageBox title. Verify the review controls
        # and the exact generated release before interacting with this dialog.
        cancel = dialog.button(QMessageBox.StandardButton.Cancel)
        approve = next(
            (b for b in dialog.buttons() if b.text() == "Approve all"), None
        )
        if (
            not pending
            or cancel is None
            or dialog.defaultButton() != cancel
            or approve is None
            or dialog.buttonRole(approve) != QMessageBox.ButtonRole.AcceptRole
            or digest not in dialog.detailedText().splitlines()
            or "class RankOrderCentroid" not in dialog.detailedText()
        ):
            errors.append((dialog.windowTitle(), dialog.text()))
            dialog.reject()
            return
        button = cancel if pending.pop(0) == "cancel" else approve
        button.click()

    timer = QTimer()
    timer.timeout.connect(review_dialog)
    previous_hook = sys.excepthook
    sys.excepthook = record_exception
    timer.start(100)
    try:
        QTest.qWait(200)
        original = window.api.decision
        window.open_path(str(path))
        assert not errors and pending == ["approve"], errors
        assert window.api.decision is original and window.api.path is None
        window.open_path(str(path))
        assert not errors and not pending and window.api.path == path, errors
        print("Cancel and approval passed", flush=True)

        window.show_stage("data")
        panel = window.data_panel
        panel.select_comparison(key)
        QTest.qWait(150)
        editor = panel.editor_host.itemAt(0).widget()
        assert type(editor).__name__ == "RocEditor" and editor.isVisible()
        assert math.isclose(window.api.local_priority(key, vp)[first], 0.75)
        model = editor.list.model()
        assert model.moveRow(QModelIndex(), 0, QModelIndex(), 2)
        assert math.isclose(window.api.local_priority(key, vp)[first], 0.25)
        assert window._dirty
        print("ROC editor updated priorities", flush=True)

        window.show_stage("analysis")
        panel = window.analysis_panel
        panel._select(analysis_id)
        QTest.mouseClick(panel.refresh_btn, Qt.MouseButton.LeftButton)
        assert panel._last_result == window.api.run_analysis(analysis_id)
        for expanded in (True, False):
            QTest.mouseClick(panel.expand_btn, Qt.MouseButton.LeftButton)
            QTest.qWait(100)
            assert panel._expanded == expanded
            view = panel.result_host.itemAt(0).widget()
            assert view.isVisible() and view.findChildren(QLabel)
        print("Analysis refresh and expand/collapse passed", flush=True)
        window._save()
        assert not window._dirty and not errors, errors
        previous = window.api.decision
        window.open_path(str(path))
        assert not errors and window.api.decision is not previous, errors
        assert math.isclose(window.api.local_priority(key, vp)[first], 0.25)
        assert window.api.run_analysis(analysis_id)
        print("Qt save and reopen passed", flush=True)
    finally:
        sys.excepthook = previous_hook
        timer.stop()
        window.hide()
        window.deleteLater()
        app.processEvents()


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        verify(Path(directory).resolve(), desktop="--qt" in sys.argv)
