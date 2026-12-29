from __future__ import annotations

import tempfile
from datetime import datetime
from pathlib import Path

import markdown
from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication, QKeySequence, QMouseEvent, QShortcut
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
    QTextBrowser,
)

from smanp.library import DecisionAPI
from smanp.model.decision import Report
from smanp.reports.status import ReportStatus, reason_line
from smanp.reports.templates import ReportTemplate
from smanp.ui.scroll import install_scroll_gutter


def _fmt_clock(iso: str) -> str:
    if not iso:
        return "—"
    try:
        raw = iso.replace("Z", "+00:00")
        dt = datetime.fromisoformat(raw)
    except ValueError:
        return iso
    months = (
        "Jan",
        "Feb",
        "Mar",
        "Apr",
        "May",
        "Jun",
        "Jul",
        "Aug",
        "Sep",
        "Oct",
        "Nov",
        "Dec",
    )
    return (
        f"{dt.day} {months[dt.month - 1]} {dt.year}, "
        f"{dt.hour:02d}:{dt.minute:02d} UTC"
    )


def _file_kind(name: str) -> str:
    suffix = Path(name).suffix.lower().lstrip(".")
    return suffix or "file"


def _status_chip_object_name(st: ReportStatus) -> str:
    if st.chip == "warn":
        return "statusChipWarn"
    if st.chip == "ok":
        return "statusChipOk"
    return "statusChipMute"


class _ClickFrame(QFrame):
    clicked = Signal()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


def _clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.deleteLater()
        child = item.layout()
        if child is not None:
            _clear_layout(child)


class NewReportDialog(QDialog):
    def __init__(self, api: DecisionAPI, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.api = api
        self.setWindowTitle("New report")
        self.resize(520, 480)
        self._picked: str = ""  # "" = blank
        self._templates = api.list_report_templates()

        root = QVBoxLayout(self)
        name_label = QLabel("Name")
        name_label.setObjectName("fieldLabel")
        root.addWidget(name_label)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Report name")
        root.addWidget(self.name_edit)

        search_label = QLabel("Template")
        search_label.setObjectName("fieldLabel")
        root.addWidget(search_label)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search templates")
        self.search.textChanged.connect(self._rebuild_list)
        root.addWidget(self.search)

        self.list_host = QVBoxLayout()
        self.list_host.setSpacing(6)
        list_wrap = QWidget()
        list_wrap.setLayout(self.list_host)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(list_wrap)
        install_scroll_gutter(scroll)
        root.addWidget(scroll, stretch=1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)
        self._ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self._rebuild_list()

    def _rebuild_list(self) -> None:
        _clear_layout(self.list_host)
        query = self.search.text().strip().lower()
        rows: list[tuple[str, str, str]] = [("", "Blank", "")]
        for tpl in self._templates:
            if query and query not in tpl.name.lower() and query not in tpl.body.lower():
                continue
            rows.append((tpl.id, tpl.name, tpl.kind))
        if self._picked and all(r[0] != self._picked for r in rows):
            self._picked = rows[0][0] if rows else ""
        for tid, name, kind in rows:
            btn = QPushButton()
            btn.setCheckable(True)
            btn.setChecked(tid == self._picked)
            btn.setObjectName("synthCard")
            btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            label = name
            if kind == "system":
                label = f"{name}  · System"
            btn.setText(label)
            btn.setStyleSheet("text-align: left;")
            btn.clicked.connect(lambda _=False, i=tid: self._pick(i))
            self.list_host.addWidget(btn)
        self.list_host.addStretch(1)

    def _pick(self, template_id: str) -> None:
        self._picked = template_id
        if template_id:
            for tpl in self._templates:
                if tpl.id == template_id:
                    self.name_edit.setText(tpl.name)
                    break
        self._rebuild_list()

    def _accept(self) -> None:
        name = self.name_edit.text().strip()
        if not name:
            QMessageBox.warning(self, "New report", "Enter a report name.")
            return
        self.accept()

    def result_values(self) -> tuple[str, str | None]:
        name = self.name_edit.text().strip()
        tpl = self._picked or None
        return name, tpl


class ReportsPanel(QWidget):
    changed = Signal()
    navigated = Signal(str)

    def __init__(self, api: DecisionAPI, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.api = api
        self._tab = "reports"
        self._selected_id: str | None = None
        self._template_id: str | None = None
        self._instr_mode = "view"
        self._tpl_mode = "view"
        self._open_file: str | None = None
        self._expanded = False
        self._loading = False
        self._template_query = ""
        self._copied_flash = False

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        subbar = QHBoxLayout()
        subbar.setContentsMargins(16, 10, 16, 0)
        self.sub_reports = QPushButton("Reports")
        self.sub_reports.setCheckable(True)
        self.sub_reports.setChecked(True)
        self.sub_reports.setObjectName("subTab")
        self.sub_reports.clicked.connect(lambda: self._set_tab("reports"))
        subbar.addWidget(self.sub_reports)
        self.sub_templates = QPushButton("Templates")
        self.sub_templates.setCheckable(True)
        self.sub_templates.setObjectName("subTab")
        self.sub_templates.clicked.connect(lambda: self._set_tab("templates"))
        subbar.addWidget(self.sub_templates)
        subbar.addStretch(1)
        root.addLayout(subbar)
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setObjectName("subbarRule")
        root.addWidget(line)

        self.stack = QStackedWidget()
        root.addWidget(self.stack, stretch=1)

        self._build_reports_page()
        self._build_templates_page()
        self.stack.addWidget(self.reports_page)
        self.stack.addWidget(self.templates_page)

        esc = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        esc.activated.connect(self._on_escape)
        self.refresh()

    # --- construction ---

    def _build_reports_page(self) -> None:
        self.reports_page = QWidget()
        body = QHBoxLayout(self.reports_page)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        self.list_wrap = QWidget()
        self.list_wrap.setFixedWidth(270)
        list_outer = QVBoxLayout(self.list_wrap)
        list_outer.setContentsMargins(18, 16, 18, 24)
        k = QLabel("Reports")
        k.setObjectName("paneKicker")
        list_outer.addWidget(k)
        toolbar = QHBoxLayout()
        self.add_btn = QPushButton("+ New")
        self.add_btn.setObjectName("primaryButton")
        self.add_btn.clicked.connect(self._new_report)
        toolbar.addWidget(self.add_btn, alignment=Qt.AlignmentFlag.AlignLeft)
        toolbar.addStretch(1)
        self.update_btn = QPushButton("Update")
        self.update_btn.clicked.connect(self._update_all)
        toolbar.addWidget(self.update_btn)
        list_outer.addLayout(toolbar)
        self.list_host = QVBoxLayout()
        self.list_host.setSpacing(8)
        list_outer.addLayout(self.list_host)
        list_outer.addStretch(1)
        body.addWidget(self.list_wrap)

        self.detail_scroll = QScrollArea()
        self.detail_scroll.setWidgetResizable(True)
        self.detail_scroll.setFrameShape(QFrame.Shape.NoFrame)
        detail_inner = QWidget()
        self.detail_lay = QVBoxLayout(detail_inner)
        self.detail_lay.setContentsMargins(18, 16, 18, 24)
        self.detail_title = QLabel("Report")
        self.detail_title.setObjectName("sheetTitle")
        self.detail_lay.addWidget(self.detail_title)
        self.clocks_label = QLabel("")
        self.clocks_label.setObjectName("hintLabel")
        self.clocks_label.setWordWrap(True)
        self.detail_lay.addWidget(self.clocks_label)
        self.banner_host = QVBoxLayout()
        self.detail_lay.addLayout(self.banner_host)

        instr_head = QHBoxLayout()
        instr_h = QLabel("Instructions")
        instr_h.setObjectName("fieldLabel")
        instr_head.addWidget(instr_h)
        instr_head.addStretch(1)
        self.instr_view_btn = QPushButton("View")
        self.instr_view_btn.setCheckable(True)
        self.instr_view_btn.setObjectName("modeToggle")
        self.instr_view_btn.clicked.connect(lambda: self._set_instr_mode("view"))
        instr_head.addWidget(self.instr_view_btn)
        self.instr_edit_btn = QPushButton("Edit")
        self.instr_edit_btn.setCheckable(True)
        self.instr_edit_btn.setObjectName("modeToggle")
        self.instr_edit_btn.clicked.connect(lambda: self._set_instr_mode("edit"))
        instr_head.addWidget(self.instr_edit_btn)
        self.detail_lay.addLayout(instr_head)

        self.instr_stack = QStackedWidget()
        self.instr_view = QTextBrowser()
        self.instr_view.setOpenExternalLinks(True)
        self.instr_edit = QPlainTextEdit()
        self.instr_edit.textChanged.connect(self._on_instr_edited)
        self.instr_stack.addWidget(self.instr_view)
        self.instr_stack.addWidget(self.instr_edit)
        self.instr_stack.setMinimumHeight(180)
        self.detail_lay.addWidget(self.instr_stack, stretch=1)

        files_k = QLabel("Generated files")
        files_k.setObjectName("paneKicker")
        self.detail_lay.addWidget(files_k)
        self.files_host = QVBoxLayout()
        self.files_host.setSpacing(6)
        self.detail_lay.addLayout(self.files_host)

        actions = QHBoxLayout()
        self.rename_btn = QPushButton("Rename")
        self.rename_btn.clicked.connect(self._rename_report)
        actions.addWidget(self.rename_btn)
        self.remove_btn = QPushButton("Remove")
        self.remove_btn.clicked.connect(self._remove_report)
        actions.addWidget(self.remove_btn)
        actions.addStretch(1)
        self.detail_lay.addLayout(actions)

        self.detail_scroll.setWidget(detail_inner)
        install_scroll_gutter(self.detail_scroll)
        body.addWidget(self.detail_scroll, stretch=1)

        self.viewer_wrap = QWidget()
        self.viewer_wrap.setMinimumWidth(280)
        self.viewer_wrap.setSizePolicy(
            QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding
        )
        viewer_outer = QVBoxLayout(self.viewer_wrap)
        viewer_outer.setContentsMargins(18, 16, 18, 24)
        head = QHBoxLayout()
        self.viewer_title = QLabel("Viewer")
        self.viewer_title.setObjectName("sheetTitle")
        head.addWidget(self.viewer_title, stretch=1)
        self.expand_btn = QPushButton("Expand")
        self.expand_btn.clicked.connect(self._toggle_expand)
        head.addWidget(self.expand_btn, alignment=Qt.AlignmentFlag.AlignTop)
        self.close_viewer_btn = QPushButton("×")
        self.close_viewer_btn.setFixedWidth(32)
        self.close_viewer_btn.clicked.connect(self._close_viewer)
        head.addWidget(self.close_viewer_btn, alignment=Qt.AlignmentFlag.AlignTop)
        viewer_outer.addLayout(head)
        self.viewer_meta = QLabel("")
        self.viewer_meta.setObjectName("hintLabel")
        viewer_outer.addWidget(self.viewer_meta)
        self.open_system_btn = QPushButton("Open with system application")
        self.open_system_btn.clicked.connect(self._open_system)
        viewer_outer.addWidget(self.open_system_btn, alignment=Qt.AlignmentFlag.AlignLeft)
        self.viewer_browser = QTextBrowser()
        self.viewer_browser.setOpenExternalLinks(True)
        viewer_outer.addWidget(self.viewer_browser, stretch=1)
        body.addWidget(self.viewer_wrap)
        self.viewer_wrap.hide()

    def _build_templates_page(self) -> None:
        self.templates_page = QWidget()
        body = QHBoxLayout(self.templates_page)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        self.tpl_list_wrap = QWidget()
        self.tpl_list_wrap.setFixedWidth(270)
        list_outer = QVBoxLayout(self.tpl_list_wrap)
        list_outer.setContentsMargins(18, 16, 18, 24)
        k = QLabel("Templates")
        k.setObjectName("paneKicker")
        list_outer.addWidget(k)
        self.tpl_add_btn = QPushButton("+ New")
        self.tpl_add_btn.setObjectName("primaryButton")
        self.tpl_add_btn.clicked.connect(self._new_template)
        list_outer.addWidget(self.tpl_add_btn, alignment=Qt.AlignmentFlag.AlignLeft)
        self.tpl_search = QLineEdit()
        self.tpl_search.setPlaceholderText("Search templates")
        self.tpl_search.textChanged.connect(self._on_tpl_search)
        list_outer.addWidget(self.tpl_search)
        self.tpl_list_host = QVBoxLayout()
        self.tpl_list_host.setSpacing(8)
        list_outer.addLayout(self.tpl_list_host)
        list_outer.addStretch(1)
        body.addWidget(self.tpl_list_wrap)

        self.tpl_detail_scroll = QScrollArea()
        self.tpl_detail_scroll.setWidgetResizable(True)
        self.tpl_detail_scroll.setFrameShape(QFrame.Shape.NoFrame)
        detail_inner = QWidget()
        self.tpl_detail_lay = QVBoxLayout(detail_inner)
        self.tpl_detail_lay.setContentsMargins(18, 16, 18, 24)
        title_row = QHBoxLayout()
        self.tpl_title = QLabel("Template")
        self.tpl_title.setObjectName("sheetTitle")
        title_row.addWidget(self.tpl_title, stretch=1)
        self.tpl_kind_chip = QLabel("")
        title_row.addWidget(self.tpl_kind_chip)
        self.tpl_detail_lay.addLayout(title_row)
        self.tpl_lead = QLabel("")
        self.tpl_lead.setObjectName("sheetLead")
        self.tpl_lead.setWordWrap(True)
        self.tpl_detail_lay.addWidget(self.tpl_lead)

        head = QHBoxLayout()
        tpl_h = QLabel("Template")
        tpl_h.setObjectName("fieldLabel")
        head.addWidget(tpl_h)
        head.addStretch(1)
        self.tpl_save_copy_btn = QPushButton("Save a copy to edit")
        self.tpl_save_copy_btn.clicked.connect(self._save_template_copy)
        head.addWidget(self.tpl_save_copy_btn)
        self.tpl_view_btn = QPushButton("View")
        self.tpl_view_btn.setCheckable(True)
        self.tpl_view_btn.setObjectName("modeToggle")
        self.tpl_view_btn.clicked.connect(lambda: self._set_tpl_mode("view"))
        head.addWidget(self.tpl_view_btn)
        self.tpl_edit_btn = QPushButton("Edit")
        self.tpl_edit_btn.setCheckable(True)
        self.tpl_edit_btn.setObjectName("modeToggle")
        self.tpl_edit_btn.clicked.connect(lambda: self._set_tpl_mode("edit"))
        head.addWidget(self.tpl_edit_btn)
        self.tpl_detail_lay.addLayout(head)

        self.tpl_stack = QStackedWidget()
        self.tpl_view = QTextBrowser()
        self.tpl_edit = QPlainTextEdit()
        self.tpl_edit.textChanged.connect(self._on_tpl_edited)
        self.tpl_stack.addWidget(self.tpl_view)
        self.tpl_stack.addWidget(self.tpl_edit)
        self.tpl_detail_lay.addWidget(self.tpl_stack, stretch=1)

        tpl_actions = QHBoxLayout()
        self.tpl_remove_btn = QPushButton("Remove")
        self.tpl_remove_btn.clicked.connect(self._remove_template)
        tpl_actions.addWidget(self.tpl_remove_btn)
        tpl_actions.addStretch(1)
        self.tpl_detail_lay.addLayout(tpl_actions)

        self.tpl_detail_scroll.setWidget(detail_inner)
        install_scroll_gutter(self.tpl_detail_scroll)
        body.addWidget(self.tpl_detail_scroll, stretch=1)

    # --- public ---

    def refresh(self) -> None:
        reports = self.api.list_reports()
        if self._selected_id and all(r.id != self._selected_id for r in reports):
            self._selected_id = reports[0].id if reports else None
            self._open_file = None
            self._expanded = False
        if self._selected_id is None and reports:
            self._selected_id = reports[0].id
        templates = self.api.search_report_templates(self._template_query)
        if self._template_id and all(t.id != self._template_id for t in templates):
            self._template_id = templates[0].id if templates else None
        if self._template_id is None and templates:
            self._template_id = templates[0].id
        self._refresh_report_list()
        self._refresh_report_detail()
        self._refresh_template_list()
        self._refresh_template_detail()
        self._apply_expand_layout()

    # --- tab / mode ---

    def _set_tab(self, tab: str) -> None:
        if tab != self._tab:
            self.navigated.emit(tab)
        self._commit_instr()
        self._commit_tpl()
        self._tab = tab
        self.sub_reports.setChecked(tab == "reports")
        self.sub_templates.setChecked(tab == "templates")
        self.stack.setCurrentIndex(0 if tab == "reports" else 1)
        self._instr_mode = "view"
        self._tpl_mode = "view"
        self._open_file = None
        self._expanded = False
        self.refresh()

    def _set_instr_mode(self, mode: str) -> None:
        if self._instr_mode == "edit" and mode == "view":
            self._commit_instr()
        self._instr_mode = mode
        self._refresh_report_detail()

    def _set_tpl_mode(self, mode: str) -> None:
        if self._tpl_mode == "edit" and mode == "view":
            self._commit_tpl()
        self._tpl_mode = mode
        self._refresh_template_detail()

    def _require_package_path(self) -> str | None:
        if self.api.path is None:
            QMessageBox.information(
                self,
                "Save required",
                "Save this decision before copying agent prompts that need a package path.",
            )
            return None
        return str(self.api.path)

    # --- reports list/detail ---

    def _refresh_report_list(self) -> None:
        _clear_layout(self.list_host)
        for item in self.api.list_reports():
            st = self.api.get_report_status(item.id)
            card = _ClickFrame()
            card.setObjectName("reportListCard")
            card.setProperty("selected", "true" if item.id == self._selected_id else "false")
            card.style().unpolish(card)
            card.style().polish(card)
            card.setCursor(Qt.CursorShape.PointingHandCursor)
            card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            lay = QVBoxLayout(card)
            lay.setContentsMargins(10, 10, 12, 10)
            lay.setSpacing(6)
            name = QLabel(item.name)
            name.setObjectName("reportListName")
            name.setWordWrap(True)
            lay.addWidget(name)
            chip = QLabel(st.label)
            chip.setObjectName(_status_chip_object_name(st))
            chip.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
            lay.addWidget(chip, alignment=Qt.AlignmentFlag.AlignLeft)
            card.clicked.connect(lambda rid=item.id: self._select_report(rid))
            self.list_host.addWidget(card)
        self.list_host.addStretch(1)

    def _select_report(self, report_id: str) -> None:
        self._commit_instr()
        if report_id == self._selected_id:
            return
        self._selected_id = report_id
        self._instr_mode = "view"
        self._open_file = None
        self._expanded = False
        self._refresh_report_list()
        self._refresh_report_detail()
        self._apply_expand_layout()

    def _current_report(self) -> Report | None:
        if not self._selected_id:
            return None
        try:
            return self.api.decision.report(self._selected_id)
        except KeyError:
            return None

    def _refresh_report_detail(self) -> None:
        report = self._current_report()
        _clear_layout(self.banner_host)
        _clear_layout(self.files_host)
        if report is None:
            self.detail_title.setText("Report")
            self.clocks_label.setText("Create a report to store agent instructions and generated files.")
            self.instr_edit.blockSignals(True)
            self.instr_edit.setPlainText("")
            self.instr_edit.blockSignals(False)
            self.instr_view.setHtml("")
            self.instr_view_btn.setChecked(True)
            self.instr_edit_btn.setChecked(False)
            self.instr_stack.setCurrentIndex(0)
            self.viewer_wrap.hide()
            self.rename_btn.setEnabled(False)
            self.remove_btn.setEnabled(False)
            return
        self.rename_btn.setEnabled(True)
        self.remove_btn.setEnabled(True)
        self.detail_title.setText(report.name)
        self.clocks_label.setText(
            f"Model changed {_fmt_clock(self.api.decision.model_changed_at)} · "
            f"Instructions changed {_fmt_clock(report.instructions_changed_at)}"
        )
        st = self.api.get_report_status(report.id)
        banner = QFrame()
        banner_lay = QVBoxLayout(banner)
        banner_lay.setContentsMargins(10, 8, 10, 8)
        if st.kind == "current":
            banner.setObjectName("reportBannerOk")
            title = QLabel("<b>Current.</b> The files are newer than the model clock and this report's instruction clock.")
            title.setWordWrap(True)
            banner_lay.addWidget(title)
        elif st.kind == "none":
            banner.setObjectName("reportBanner")
            title = QLabel("<b>Not generated.</b>")
            title.setWordWrap(True)
            banner_lay.addWidget(title)
            body = QLabel("This report has instructions and no files yet.")
            body.setWordWrap(True)
            banner_lay.addWidget(body)
            copy_btn = QPushButton("Copied" if self._copied_flash else "Copy generate command")
            copy_btn.setObjectName("primaryButton")
            copy_btn.clicked.connect(self._copy_one_prompt)
            banner_lay.addWidget(copy_btn, alignment=Qt.AlignmentFlag.AlignLeft)
        else:
            banner.setObjectName("reportBanner")
            title = QLabel(f"<b>{st.label}.</b>")
            title.setWordWrap(True)
            banner_lay.addWidget(title)
            body = QLabel(reason_line(st.kind))
            body.setWordWrap(True)
            banner_lay.addWidget(body)
            label = "Copied" if self._copied_flash else "Copy regenerate command"
            copy_btn = QPushButton(label)
            copy_btn.setObjectName("primaryButton")
            copy_btn.clicked.connect(self._copy_one_prompt)
            banner_lay.addWidget(copy_btn, alignment=Qt.AlignmentFlag.AlignLeft)
        self.banner_host.addWidget(banner)

        self._loading = True
        if self.instr_edit.toPlainText() != report.instructions:
            self.instr_edit.blockSignals(True)
            self.instr_edit.setPlainText(report.instructions)
            self.instr_edit.blockSignals(False)
        self.instr_view.setHtml(markdown.markdown(report.instructions))
        self._loading = False
        editing = self._instr_mode == "edit"
        self.instr_view_btn.setChecked(not editing)
        self.instr_edit_btn.setChecked(editing)
        self.instr_stack.setCurrentIndex(1 if editing else 0)

        if not report.files:
            empty = QLabel(
                "No generated files yet. The agent attaches them with "
                "<code>smanp add-report-attachment</code>."
            )
            empty.setObjectName("hintLabel")
            empty.setWordWrap(True)
            empty.setTextFormat(Qt.TextFormat.RichText)
            self.files_host.addWidget(empty)
        else:
            for rf in report.files:
                row = _ClickFrame()
                row.setObjectName("reportFileCard")
                row.setProperty(
                    "selected", "true" if self._open_file == rf.name else "false"
                )
                row.style().unpolish(row)
                row.style().polish(row)
                row.setCursor(Qt.CursorShape.PointingHandCursor)
                row.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
                outer = QHBoxLayout(row)
                outer.setContentsMargins(10, 8, 10, 8)
                outer.setSpacing(8)
                meta = QVBoxLayout()
                meta.setContentsMargins(0, 0, 0, 0)
                meta.setSpacing(2)
                name = QLabel(rf.name)
                name.setObjectName("reportFileName")
                name.setWordWrap(True)
                meta.addWidget(name)
                when = QLabel(f"Generated {_fmt_clock(rf.generated_at)}")
                when.setObjectName("reportFileMeta")
                when.setWordWrap(True)
                meta.addWidget(when)
                outer.addLayout(meta, stretch=1)
                kind = QLabel(_file_kind(rf.name))
                kind.setObjectName("statusChipMute")
                kind.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
                outer.addWidget(kind, alignment=Qt.AlignmentFlag.AlignVCenter)
                row.clicked.connect(lambda n=rf.name: self._open_file_named(n))
                self.files_host.addWidget(row)
        self._refresh_viewer()

    def _on_instr_edited(self) -> None:
        if self._loading or not self._selected_id:
            return
        text = self.instr_edit.toPlainText()
        self.api.set_report_instructions(self._selected_id, text)
        self.changed.emit()
        # Refresh clocks/status without rewriting the editor.
        report = self._current_report()
        if report is None:
            return
        self.clocks_label.setText(
            f"Model changed {_fmt_clock(self.api.decision.model_changed_at)} · "
            f"Instructions changed {_fmt_clock(report.instructions_changed_at)}"
        )
        self._refresh_report_list()
        # Rebuild banner only
        _clear_layout(self.banner_host)
        st = self.api.get_report_status(report.id)
        banner = QFrame()
        banner.setObjectName("reportBanner" if st.kind != "current" else "reportBannerOk")
        lay = QVBoxLayout(banner)
        lay.setContentsMargins(10, 8, 10, 8)
        if st.kind == "current":
            lay.addWidget(QLabel("<b>Current.</b> The files are newer than the model clock and this report's instruction clock."))
        elif st.kind == "none":
            lay.addWidget(QLabel("<b>Not generated.</b>"))
            lay.addWidget(QLabel("This report has instructions and no files yet."))
            copy_btn = QPushButton("Copy generate command")
            copy_btn.setObjectName("primaryButton")
            copy_btn.clicked.connect(self._copy_one_prompt)
            lay.addWidget(copy_btn, alignment=Qt.AlignmentFlag.AlignLeft)
        else:
            lay.addWidget(QLabel(f"<b>{st.label}.</b>"))
            lay.addWidget(QLabel(reason_line(st.kind)))
            copy_btn = QPushButton("Copy regenerate command")
            copy_btn.setObjectName("primaryButton")
            copy_btn.clicked.connect(self._copy_one_prompt)
            lay.addWidget(copy_btn, alignment=Qt.AlignmentFlag.AlignLeft)
        self.banner_host.addWidget(banner)

    def _commit_instr(self) -> None:
        if self._instr_mode != "edit" or not self._selected_id:
            return
        text = self.instr_edit.toPlainText()
        report = self._current_report()
        if report is not None and text != report.instructions:
            self.api.set_report_instructions(self._selected_id, text)
            self.changed.emit()

    # --- viewer ---

    def _open_file_named(self, name: str) -> None:
        report = self._current_report()
        if report is None:
            return
        rf = next((f for f in report.files if f.name == name), None)
        if rf is None:
            return
        kind = _file_kind(name)
        if kind not in ("html", "md", "markdown", "pdf"):
            self._extract_and_open(rf.attachment_id, name)
            return
        self._open_file = name
        self._refresh_viewer()
        self._apply_expand_layout()

    def _refresh_viewer(self) -> None:
        report = self._current_report()
        if report is None or not self._open_file:
            self.viewer_wrap.hide()
            return
        rf = next((f for f in report.files if f.name == self._open_file), None)
        if rf is None:
            self.viewer_wrap.hide()
            self._open_file = None
            return
        self.viewer_wrap.show()
        self.viewer_title.setText(report.name)
        self.viewer_meta.setText(
            f"{rf.name} · Generated {_fmt_clock(rf.generated_at)}"
        )
        kind = _file_kind(rf.name)
        data = self.api.decision.attachment_bytes.get(rf.attachment_id, b"")
        if kind in ("md", "markdown"):
            text = data.decode("utf-8", errors="replace")
            self.viewer_browser.setHtml(markdown.markdown(text))
        elif kind == "html":
            self.viewer_browser.setHtml(data.decode("utf-8", errors="replace"))
        elif kind == "pdf":
            self.viewer_browser.setHtml(
                f"<h3>{rf.name}</h3><p>PDF preview opens with the system application. "
                f"Use the button above to open it.</p>"
            )
        else:
            self.viewer_browser.setHtml(f"<p>{rf.name}</p>")
        self.expand_btn.setText("Collapse" if self._expanded else "Expand")

    def _close_viewer(self) -> None:
        self._open_file = None
        self._expanded = False
        self.viewer_wrap.hide()
        self._apply_expand_layout()

    def _toggle_expand(self) -> None:
        if not self._open_file:
            return
        self._expanded = not self._expanded
        self._apply_expand_layout()

    def _apply_expand_layout(self) -> None:
        expanded = bool(self._expanded and self._open_file and self._tab == "reports")
        self.list_wrap.setVisible(not expanded)
        self.detail_scroll.setVisible(not expanded)
        if self._open_file and self._tab == "reports":
            self.viewer_wrap.show()
        elif self._tab == "reports":
            self.viewer_wrap.hide()
        self.expand_btn.setText("Collapse" if expanded else "Expand")
        self.expand_btn.setEnabled(bool(self._open_file))

    def _on_escape(self) -> None:
        if self._expanded:
            self._expanded = False
            self._apply_expand_layout()
        elif self._open_file:
            self._close_viewer()

    def _extract_path(self, attachment_id: str, name: str) -> Path:
        data = self.api.decision.attachment_bytes.get(attachment_id, b"")
        suffix = Path(name).suffix or ""
        fd, path = tempfile.mkstemp(prefix="smanp-report-", suffix=suffix)
        Path(path).write_bytes(data)
        import os

        os.close(fd)
        return Path(path)

    def _extract_and_open(self, attachment_id: str, name: str) -> None:
        path = self._extract_path(attachment_id, name)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _open_system(self) -> None:
        report = self._current_report()
        if report is None or not self._open_file:
            return
        rf = next((f for f in report.files if f.name == self._open_file), None)
        if rf is None:
            return
        self._extract_and_open(rf.attachment_id, rf.name)

    # --- report actions ---

    def _new_report(self) -> None:
        dlg = NewReportDialog(self.api, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        name, template_id = dlg.result_values()
        try:
            item = self.api.add_report(name, template_id=template_id)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "New report", str(exc))
            return
        self._selected_id = item.id
        self._instr_mode = "view"
        self._open_file = None
        self.changed.emit()
        self.refresh()

    def _rename_report(self) -> None:
        report = self._current_report()
        if report is None:
            return
        from PySide6.QtWidgets import QInputDialog

        name, ok = QInputDialog.getText(self, "Rename report", "Name:", text=report.name)
        if not ok:
            return
        name = name.strip()
        if not name or name == report.name:
            return
        try:
            self.api.rename_report(report.id, name)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Rename report", str(exc))
            return
        self.changed.emit()
        self.refresh()

    def _remove_report(self) -> None:
        report = self._current_report()
        if report is None:
            return
        reply = QMessageBox.question(
            self,
            "Remove report",
            f'Remove report "{report.name}" and its generated files?',
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self.api.remove_report(report.id)
        self._selected_id = None
        self._open_file = None
        self.changed.emit()
        self.refresh()

    def _copy_one_prompt(self) -> None:
        path = self._require_package_path()
        if path is None or not self._selected_id:
            return
        text = self.api.report_prompt_text(self._selected_id, package_path=path)
        QGuiApplication.clipboard().setText(text)
        self._copied_flash = True
        self._refresh_report_detail()
        self._copied_flash = False

    def _update_all(self) -> None:
        path = self._require_package_path()
        if path is None:
            return
        text = self.api.stage_update_prompt_text(package_path=path)
        QGuiApplication.clipboard().setText(text)
        QMessageBox.information(
            self,
            "Update all reports",
            "Copied: paste into your AI agent to update all reports",
        )

    # --- templates ---

    def _on_tpl_search(self, text: str) -> None:
        self._template_query = text
        self._refresh_template_list()
        self._refresh_template_detail()

    def _refresh_template_list(self) -> None:
        _clear_layout(self.tpl_list_host)
        templates = self.api.search_report_templates(self._template_query)
        if self._template_id and all(t.id != self._template_id for t in templates):
            self._template_id = templates[0].id if templates else None
        for tpl in templates:
            btn = QPushButton()
            btn.setCheckable(True)
            btn.setChecked(tpl.id == self._template_id)
            btn.setObjectName("synthCard")
            btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            suffix = "  · System" if tpl.kind == "system" else ""
            btn.setText(f"{tpl.name}{suffix}")
            btn.setStyleSheet("text-align: left;")
            btn.clicked.connect(lambda _=False, tid=tpl.id: self._select_template(tid))
            self.tpl_list_host.addWidget(btn)
        if not templates:
            empty = QLabel(
                "No templates match." if self._template_query.strip() else "No templates yet."
            )
            empty.setObjectName("hintLabel")
            empty.setWordWrap(True)
            self.tpl_list_host.addWidget(empty)
        self.tpl_list_host.addStretch(1)

    def _select_template(self, template_id: str) -> None:
        self._commit_tpl()
        self._template_id = template_id
        self._tpl_mode = "view"
        self._refresh_template_list()
        self._refresh_template_detail()

    def _current_template(self) -> ReportTemplate | None:
        if not self._template_id:
            return None
        try:
            return self.api.get_report_template(self._template_id)
        except KeyError:
            return None

    def _refresh_template_detail(self) -> None:
        tpl = self._current_template()
        visible = self.api.search_report_templates(self._template_query)
        if tpl is None or (visible and all(t.id != tpl.id for t in visible)):
            self.tpl_title.setText("Template")
            self.tpl_kind_chip.setText("")
            self.tpl_lead.setText(
                "No templates match this search."
                if self._template_query.strip()
                else "No templates yet. Use + New to add one."
            )
            self.tpl_view.setHtml("")
            self.tpl_edit.blockSignals(True)
            self.tpl_edit.setPlainText("")
            self.tpl_edit.blockSignals(False)
            self.tpl_save_copy_btn.hide()
            self.tpl_view_btn.hide()
            self.tpl_edit_btn.hide()
            self.tpl_remove_btn.hide()
            return
        locked = tpl.kind == "system"
        self.tpl_title.setText(tpl.name)
        self.tpl_kind_chip.setText("System · read-only" if locked else "User")
        self.tpl_kind_chip.setObjectName("statusChipLock" if locked else "statusChipOk")
        self.tpl_kind_chip.style().unpolish(self.tpl_kind_chip)
        self.tpl_kind_chip.style().polish(self.tpl_kind_chip)
        self.tpl_lead.setText(
            "Editing a system template saves a copy of your own. The copy lives in the "
            "application configuration directory."
            if locked
            else "User templates are edited here. They are stored with the app, and a "
            "report keeps its own copy of the text."
        )
        self._loading = True
        self.tpl_view.setHtml(markdown.markdown(tpl.body))
        if self.tpl_edit.toPlainText() != tpl.body:
            self.tpl_edit.blockSignals(True)
            self.tpl_edit.setPlainText(tpl.body)
            self.tpl_edit.blockSignals(False)
        self._loading = False
        if locked:
            self.tpl_save_copy_btn.show()
            self.tpl_view_btn.hide()
            self.tpl_edit_btn.hide()
            self.tpl_remove_btn.hide()
            self.tpl_stack.setCurrentIndex(0)
        else:
            self.tpl_save_copy_btn.hide()
            self.tpl_view_btn.show()
            self.tpl_edit_btn.show()
            self.tpl_remove_btn.show()
            editing = self._tpl_mode == "edit"
            self.tpl_view_btn.setChecked(not editing)
            self.tpl_edit_btn.setChecked(editing)
            self.tpl_stack.setCurrentIndex(1 if editing else 0)

    def _on_tpl_edited(self) -> None:
        if self._loading:
            return
        tpl = self._current_template()
        if tpl is None or tpl.kind != "user":
            return
        body = self.tpl_edit.toPlainText()
        self.api.save_report_template(tpl.name, body, stem=tpl.id.split(":", 1)[1])
        # No package dirty for user templates stored outside the decision.

    def _commit_tpl(self) -> None:
        if self._tpl_mode != "edit":
            return
        self._on_tpl_edited()

    def _new_template(self) -> None:
        from PySide6.QtWidgets import QInputDialog

        name, ok = QInputDialog.getText(self, "New template", "Name:")
        if not ok:
            return
        name = name.strip()
        if not name:
            return
        body = f"# {name}\n\nWrite the instructions for this report template.\n"
        tpl = self.api.save_report_template(name, body)
        self._template_id = tpl.id
        self._tpl_mode = "edit"
        self._refresh_template_list()
        self._refresh_template_detail()

    def _save_template_copy(self) -> None:
        tpl = self._current_template()
        if tpl is None:
            return
        from PySide6.QtWidgets import QInputDialog

        name, ok = QInputDialog.getText(
            self, "Save a copy", "Name for your copy:", text=f"{tpl.name} (copy)"
        )
        if not ok:
            return
        name = name.strip()
        if not name:
            return
        copy = self.api.save_report_template(name, tpl.body)
        self._template_id = copy.id
        self._tpl_mode = "edit"
        self._refresh_template_list()
        self._refresh_template_detail()

    def _remove_template(self) -> None:
        tpl = self._current_template()
        if tpl is None or tpl.kind != "user":
            return
        reply = QMessageBox.question(
            self, "Remove template", f'Remove user template "{tpl.name}"?'
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self.api.delete_report_template(tpl.id)
        self._template_id = None
        self.refresh()
