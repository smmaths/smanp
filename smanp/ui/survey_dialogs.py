"""Desktop survey exchange. Preview never writes to the open decision."""

from collections import Counter
from copy import copy
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QUrl, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from smanp.library import DecisionAPI
from smanp.model.decision import ViewPoint
from smanp.survey import load_response, parse_response
from smanp.survey.html import render_html
from smanp.survey.responses import (
    ImportResult,
    ModelChanged,
    NameConflict,
    participant_names,
)


class ExportSurveyDialog(QDialog):
    def __init__(self, api, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Export Survey")
        self.resize(600, 460)
        self.api = api
        self.spec = spec = api.build_survey()
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.title = QLineEdit(spec["title"])
        self.intro = QPlainTextEdit(spec["intro"])
        form.addRow("Title", self.title)
        form.addRow("Introduction", self.intro)
        layout.addLayout(form)
        counts = Counter(i.get("network_id") for i in spec["items"])
        paths = {n["id"]: " › ".join(n["path"]) for n in spec.get("networks", [])}
        lines = [f"{len(spec['items'])} questions"]
        lines.extend(f"{path} — {counts[nid]}" for nid, path in paths.items())
        if not spec["items"]:
            lines.append(
                "No eligible questions. Add comparisons with at least two options and enable them for surveys."
            )
        if spec["skipped"]:
            lines.append("\nSkipped comparisons")
            for row in spec["skipped"]:
                path = paths.get(row.get("network_id"), "")
                lines.append(f"{path} {row['label']} — {row['reason']}")
        self.summary = QPlainTextEdit("\n".join(lines))
        self.summary.setReadOnly(True)
        layout.addWidget(self.summary)
        self.error = QLabel()
        self.error.setWordWrap(True)
        layout.addWidget(self.error)
        self.save_button = QPushButton("Save HTML…")
        self.save_button.setEnabled(bool(spec["items"]))
        self.save_button.clicked.connect(self.save)
        layout.addWidget(self.save_button)

    def save(self):
        base = (
            Path(self.api.path)
            if self.api.path
            else Path(Path(self.api.decision.name).name or "model")
        )
        default = base.with_name(base.stem + "-questionnaire.html")
        filename, _ = QFileDialog.getSaveFileName(
            self, "Save Survey", str(default), "HTML (*.html)"
        )
        if not filename:
            return
        if not filename.lower().endswith(".html"):
            filename += ".html"
            if (
                Path(filename).exists()
                and QMessageBox.question(self, "Overwrite survey?", filename)
                != QMessageBox.Yes
            ):
                return
        try:
            spec = dict(
                self.spec, title=self.title.text(), intro=self.intro.toPlainText()
            )
            Path(filename).write_text(render_html(spec), encoding="utf-8")
        except OSError as exc:
            self.error.setText(f"Could not save survey. {exc}")
            return
        if (
            QMessageBox.question(
                self, "Survey saved", "Open the survey in your browser?"
            )
            == QMessageBox.Yes
        ):
            QDesktopServices.openUrl(QUrl.fromLocalFile(filename))
        self.accept()


@dataclass
class Row:
    source: str
    data: dict | None
    error: str = ""
    choice: str = "error"
    force: bool = False
    conflict: bool = False
    changed: bool = False
    status: str = ""
    result: ImportResult | None = None
    ready: bool = False


def preview(api, rows):
    # Reserve names only. The dry run never changes shared networks or judgments.
    decision = copy(api.decision)
    decision.view_points = list(decision.view_points)
    scratch = DecisionAPI(decision)
    owners = {}
    for number, row in enumerate(rows, 1):
        row.ready = row.changed = row.conflict = False
        row.result = None
        row.status = row.error
        if row.data is None:
            continue

        def check(mode="error", force=False):
            return scratch.import_survey_response(
                row.data, source=row.source, dry_run=True, on_conflict=mode, force=force
            )

        try:
            try:
                row.result = check()
            except ModelChanged:
                row.changed = True
            except NameConflict:
                row.conflict = True
            if row.changed:
                try:
                    row.result = check(force=True)
                except NameConflict:
                    row.conflict = True
            if row.conflict:
                row.result = check(
                    "rename" if row.choice == "rename" else "replace", True
                )
            if row.changed and not row.force:
                row.status = "Model changed"
                continue
            if row.conflict and row.choice == "error":
                row.status = "Skip — name taken"
                continue
            target = row.result.view_point_name
            row.status = "Ready"
            if row.result.replaced:
                previous = owners.get(target)
                if previous:
                    previous.ready = False
                    previous.status = f"Superseded by row {number}"
                row.status = (
                    "Replace — clears judgments in scope and overwrites description"
                )
            else:
                decision.view_points.append(
                    ViewPoint(id=f"preview-{number}", name=target)
                )
            owners[target] = row
            row.ready = True
        except (ValueError, KeyError) as exc:
            row.status = str(exc)


def apply_rows(api, rows):
    results = []
    for row in rows:
        if not row.ready:
            continue
        # Freeze the preview name even if earlier rows were superseded or failed.
        participant = dict(
            row.data["participant"], viewpoint=row.result.view_point_name
        )
        try:
            results.append(
                api.import_survey_response(
                    dict(row.data, participant=participant),
                    source=row.source,
                    force=row.force and row.changed,
                    on_conflict="replace" if row.result.replaced else "error",
                )
            )
        except (ValueError, KeyError) as exc:
            row.status = str(exc)
            row.ready = False
    return results


class ImportSurveyDialog(QDialog):
    def __init__(self, api, parent=None):
        super().__init__(parent)
        self.api = api
        self.rows = []
        self.results = []
        self.setWindowTitle("Import Survey Responses")
        self.resize(1050, 480)
        layout = QVBoxLayout(self)
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText(
            "Paste one JSON response from an email, then choose Add pasted response."
        )
        self.text.setMaximumHeight(90)
        layout.addWidget(self.text)
        bar = QHBoxLayout()
        for label, action in [
            ("Add JSON files…", self.files),
            ("Add pasted response", self.paste),
            ("Clear batch", self.clear),
        ]:
            button = QPushButton(label)
            button.clicked.connect(action)
            bar.addWidget(button)
        layout.addLayout(bar)
        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            [
                "Source",
                "Participant",
                "View point",
                "Answered",
                "Unanswered",
                "Conflict",
                "Model",
                "Status",
            ]
        )
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table)
        self.detail = QLabel()
        self.detail.setWordWrap(True)
        self.detail.setTextFormat(Qt.PlainText)
        layout.addWidget(self.detail)
        self.table.currentCellChanged.connect(self.details)
        self.submit = QPushButton("Import")
        self.submit.clicked.connect(self.apply)
        self.submit.setEnabled(False)
        layout.addWidget(self.submit)

    def clear(self):
        self.rows.clear()
        self.table.setRowCount(0)
        self.refresh()

    def files(self):
        names, _ = QFileDialog.getOpenFileNames(
            self, "Survey responses", "", "JSON (*.json)"
        )
        for name in names:
            self.add(name, load_response, name)
        self.refresh()

    def paste(self):
        self.add(
            f"Pasted {len(self.rows) + 1}", parse_response, self.text.toPlainText()
        )
        self.text.clear()
        self.refresh()

    def add(self, source, reader, value):
        try:
            row = Row(source, reader(value))
        except ValueError as exc:
            row = Row(source, None, str(exc))
        i = len(self.rows)
        self.rows.append(row)
        self.table.insertRow(i)
        combo = QComboBox()
        combo.addItems(["Skip", "Keep both", "Replace"])
        combo.currentIndexChanged.connect(lambda index: self.choose(row, index))
        self.table.setCellWidget(i, 5, combo)
        force = QCheckBox("Import anyway")
        force.toggled.connect(lambda checked: self.allow(row, checked))
        self.table.setCellWidget(i, 6, force)

    def choose(self, row, index):
        row.choice = ("error", "rename", "replace")[index]
        self.refresh()

    def allow(self, row, checked):
        row.force = checked
        self.refresh()

    def refresh(self):
        preview(self.api, self.rows)
        for i, row in enumerate(self.rows):
            r = row.result
            try:
                name, target = participant_names(row.data) if row.data else ("", "")
            except ValueError:
                name, target = "", ""
            values = [
                Path(row.source).name,
                name,
                r.view_point_name if r else target,
                str(len(r.imported)) if r else "",
                str(len(r.unanswered)) if r else "",
            ]
            for col, value in enumerate(values + [None, None, row.status]):
                if value is not None:
                    item = QTableWidgetItem(value)
                    item.setToolTip(row.source if col == 0 else value)
                    self.table.setItem(i, col, item)
            self.table.cellWidget(i, 5).setEnabled(row.conflict)
            self.table.cellWidget(i, 6).setEnabled(row.changed)
        self.table.resizeColumnsToContents()
        self.table.resizeRowsToContents()
        if self.rows and self.table.currentRow() < 0:
            self.table.setCurrentCell(0, 0)
        self.details()
        self.submit.setEnabled(any(row.ready for row in self.rows))

    def details(self):
        i = self.table.currentRow()
        if not 0 <= i < len(self.rows):
            self.detail.clear()
            return
        row = self.rows[i]
        lines = [row.status]
        if row.result:
            for nid, counts in row.result.networks.items():
                path = " › ".join(
                    label for _, label in self.api.network_breadcrumb(nid)
                )
                lines.append(
                    f"{path} — {counts['answered']} answered, {counts['unanswered']} unanswered"
                )
        self.detail.setText("\n".join(lines))

    def apply(self):
        if any(r.ready and r.result.replaced for r in self.rows):
            if (
                QMessageBox.warning(
                    self,
                    "Replace responses?",
                    "Replacement clears judgments in the covered networks and overwrites the view point description. Continue?",
                    QMessageBox.Yes | QMessageBox.Cancel,
                    QMessageBox.Cancel,
                )
                != QMessageBox.Yes
            ):
                return
        self.results = apply_rows(self.api, self.rows)
        skipped = [f"{r.source} — {r.status}" for r in self.rows if not r.ready]
        QMessageBox.information(
            self,
            "Survey responses",
            f"Imported {len(self.results)}. Skipped {len(skipped)}.\n"
            + "\n".join(skipped),
        )
        if self.results:
            self.accept()
        else:
            self.refresh()
