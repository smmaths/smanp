import json
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QFileDialog, QMessageBox

from smanp.library import DecisionAPI
from smanp.ui.main_window import MainWindow
from smanp.ui.survey_dialogs import ExportSurveyDialog, ImportSurveyDialog


def test_export_dialog(qtbot, tmp_path, monkeypatch):
    api = DecisionAPI()
    empty = ExportSurveyDialog(api)
    qtbot.addWidget(empty)
    assert not empty.save_button.isEnabled()
    api.open("examples/CarPurchase-BCR.smanp")
    api.set_name("Unsaved example")
    dialog = ExportSurveyDialog(api)
    qtbot.addWidget(dialog)
    assert "Benefits" in dialog.summary.toPlainText()
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", lambda *args: (str(tmp_path / "new"), "")
    )
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.No)
    dialog.save()
    assert "Unsaved example" in (tmp_path / "new.html").read_text()
    assert api.path == Path("examples/CarPurchase-BCR.smanp")


def test_import_dialog(qtbot, tmp_path, monkeypatch):
    win = MainWindow()
    qtbot.addWidget(win)
    win.api.open("examples/CarPurchase-BCR.smanp")
    win._load_decision()
    spec = win.api.build_survey()
    item = spec["items"][-1]
    ids = [o["id"] for o in item["options"]]
    payload = {f"{ids[0]}|{oid}": 2 for oid in ids[1:]}
    data = {
        "format": "smanp-response",
        "version": 2,
        "model": spec["model"],
        "participant": {"name": "Alice"},
        "answers": {item["network_id"]: {item["key"]: payload}},
    }
    file = tmp_path / "a.json"
    file.write_text(json.dumps(data))
    monkeypatch.setattr(
        QFileDialog, "getOpenFileNames", lambda *args: ([str(file)], "")
    )
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: QMessageBox.Yes)
    monkeypatch.setattr(QMessageBox, "information", lambda *args: None)

    def run(dialog):
        dialog.files()
        dialog.text.setPlainText(json.dumps(data))
        dialog.paste()
        assert not dialog.rows[1].ready
        combo = dialog.table.cellWidget(1, 5)
        combo.setCurrentIndex(1)
        assert dialog.rows[1].result.view_point_name == "Alice (2)"
        combo.setCurrentIndex(2)
        assert dialog.rows[0].status == "Superseded by row 2"
        dialog.text.setPlainText("bad JSON")
        dialog.paste()
        assert not dialog.rows[2].ready
        data["model"]["fingerprint"] = "old"
        data["participant"]["name"] = "Bob"
        dialog.text.setPlainText(json.dumps(data))
        dialog.paste()
        assert not dialog.rows[3].ready
        dialog.table.cellWidget(3, 6).setChecked(True)
        assert dialog.rows[3].ready
        assert not win.api.decision.view_point_by_name("Alice")
        dialog.apply()
        assert len(dialog.results) == 2
        return dialog.result()

    monkeypatch.setattr(ImportSurveyDialog, "exec", run)
    win._import_survey()
    assert win._dirty
    assert win.stack.currentWidget() is win.data_panel
    assert win.data_panel.network_id == item["network_id"]
    assert win.data_panel.comparison_key == item["key"]
    assert (
        win.data_panel.view_point_id == win.api.decision.view_point_by_name("Alice").id
    )
    win._set_dirty(False)
