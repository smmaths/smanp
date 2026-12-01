from __future__ import annotations

import markdown
from PySide6.QtCore import Signal, Qt
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from smanp.library import DecisionAPI
from smanp.ui.widgets import add_button


class SetupPanel(QWidget):
    changed = Signal()

    def __init__(self, api: DecisionAPI, parent=None) -> None:
        super().__init__(parent)
        self.api = api
        self._sub = "context"

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.subbar = QWidget()
        self.subbar.setObjectName("subbar")
        sub_lay = QHBoxLayout(self.subbar)
        sub_lay.setContentsMargins(16, 6, 16, 6)
        self._sub_buttons: dict[str, QPushButton] = {}
        for key, label in [
            ("context", "Context"),
            ("alts", "Alternatives"),
            ("viewpoints", "View Points"),
            ("files", "Attachments"),
        ]:
            btn = QPushButton(label)
            btn.setObjectName("subPill")
            btn.setCheckable(True)
            btn.clicked.connect(lambda _=False, k=key: self.show_sub(k))
            sub_lay.addWidget(btn)
            self._sub_buttons[key] = btn
        sub_lay.addStretch(1)
        root.addWidget(self.subbar)

        self.stack = QStackedWidget()
        root.addWidget(self.stack, stretch=1)

        self.context_page = self._build_context()
        self.alts_page = self._build_alts()
        self.vp_page = self._build_viewpoints()
        self.files_page = self._build_files()
        for page in (self.context_page, self.alts_page, self.vp_page, self.files_page):
            self.stack.addWidget(page)

        self.show_sub("context")

    def show_sub(self, key: str) -> None:
        self._sub = key
        for k, btn in self._sub_buttons.items():
            btn.setChecked(k == key)
        index = {"context": 0, "alts": 1, "viewpoints": 2, "files": 3}[key]
        self.stack.setCurrentIndex(index)
        self.refresh()

    def _sheet(
        self,
        title: str,
        lead: str,
        *,
        add_tooltip: str | None = None,
        on_add=None,
    ) -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(24, 22, 24, 24)
        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        t = QLabel(title)
        t.setObjectName("sheetTitle")
        head.addWidget(t)
        head.addStretch(1)
        if on_add is not None:
            plus = add_button(add_tooltip or f"Add {title.rstrip('s').lower()}")
            plus.clicked.connect(on_add)
            head.addWidget(plus)
        lay.addLayout(head)
        l = QLabel(lead)
        l.setObjectName("sheetLead")
        l.setWordWrap(True)
        lay.addWidget(l)
        return page, lay

    def _build_context(self) -> QWidget:
        page, lay = self._sheet("Context", "One markdown file. Edit and View are the same document.")
        # Place Edit/View on the title row, opposite the title.
        head = lay.itemAt(0).layout()
        self.edit_btn = QPushButton("Edit")
        self.edit_btn.setObjectName("modeToggle")
        self.edit_btn.setCheckable(True)
        self.view_btn = QPushButton("View")
        self.view_btn.setObjectName("modeToggle")
        self.view_btn.setCheckable(True)
        self.edit_btn.clicked.connect(lambda: self._set_context_mode("edit"))
        self.view_btn.clicked.connect(lambda: self._set_context_mode("view"))
        head.addWidget(self.edit_btn)
        head.addWidget(self.view_btn)

        self.context_edit = QPlainTextEdit()
        self.context_edit.textChanged.connect(self._on_context_edited)
        self.context_view = QTextBrowser()
        self.context_stack = QStackedWidget()
        self.context_stack.addWidget(self.context_edit)
        self.context_stack.addWidget(self.context_view)
        lay.addWidget(self.context_stack, stretch=1)
        self._set_context_mode("edit")
        return page

    def _set_context_mode(self, mode: str) -> None:
        self.edit_btn.setChecked(mode == "edit")
        self.view_btn.setChecked(mode == "view")
        if mode == "view":
            html = markdown.markdown(self.context_edit.toPlainText())
            self.context_view.setHtml(html)
            self.context_stack.setCurrentIndex(1)
        else:
            self.context_stack.setCurrentIndex(0)

    def _on_context_edited(self) -> None:
        self.api.set_context_markdown(self.context_edit.toPlainText())
        self.changed.emit()

    def _build_alts(self) -> QWidget:
        page, lay = self._sheet(
            "Alternatives",
            "Nodes of the Alternatives cluster. Name, description, and files.",
            add_tooltip="Add alternative",
            on_add=self._add_alt,
        )
        self.alt_list = QListWidget()
        self.alt_list.currentItemChanged.connect(self._alt_selected)
        lay.addWidget(self.alt_list, stretch=1)
        form = QHBoxLayout()
        self.alt_name = QLineEdit()
        self.alt_name.setPlaceholderText("Name")
        self.alt_name.editingFinished.connect(self._save_alt)
        self.alt_desc = QLineEdit()
        self.alt_desc.setPlaceholderText("Description")
        self.alt_desc.editingFinished.connect(self._save_alt)
        form.addWidget(self.alt_name)
        form.addWidget(self.alt_desc, stretch=1)
        lay.addLayout(form)
        return page

    def _add_alt(self) -> None:
        name, ok = QInputDialog.getText(self, "Add alternative", "Name")
        if not ok or not name.strip():
            return
        try:
            self.api.add_alternative(name.strip())
        except ValueError as exc:
            QMessageBox.warning(self, "Add alternative", str(exc))
            return
        self.changed.emit()
        self.refresh()

    def _alt_selected(self, current: QListWidgetItem | None, _previous=None) -> None:
        if current is None:
            self.alt_name.clear()
            self.alt_desc.clear()
            return
        node_id = current.data(Qt.ItemDataRole.UserRole)
        _, node = self.api.decision.root.find_node(node_id)
        self.alt_name.setText(node.name)
        self.alt_desc.setText(node.description)

    def _save_alt(self) -> None:
        item = self.alt_list.currentItem()
        if item is None:
            return
        node_id = item.data(Qt.ItemDataRole.UserRole)
        try:
            self.api.update_alternative(
                node_id,
                name=self.alt_name.text().strip(),
                description=self.alt_desc.text().strip(),
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Update alternative", str(exc))
            self.refresh()
            return
        self.changed.emit()
        self.refresh()

    def _build_viewpoints(self) -> QWidget:
        page, lay = self._sheet(
            "View Points",
            "A unique name. It may be a person or a label. Every view point uses the same method for a comparison.",
            add_tooltip="Add view point",
            on_add=self._add_vp,
        )
        self.vp_list = QListWidget()
        lay.addWidget(self.vp_list, stretch=1)
        return page

    def _add_vp(self) -> None:
        name, ok = QInputDialog.getText(self, "Add view point", "Name")
        if not ok or not name.strip():
            return
        try:
            self.api.add_view_point(name.strip())
        except ValueError as exc:
            QMessageBox.warning(self, "Add view point", str(exc))
            return
        self.changed.emit()
        self.refresh()

    def _build_files(self) -> QWidget:
        page, lay = self._sheet(
            "Attachments",
            "Files on the decision itself. Alternative files stay on each alternative.",
            add_tooltip="Add attachment",
            on_add=self._add_file,
        )
        self.file_list = QListWidget()
        lay.addWidget(self.file_list, stretch=1)
        return page

    def _add_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Add attachment")
        if not path:
            return
        data = open(path, "rb").read()
        from pathlib import Path

        self.api.add_attachment(Path(path).name, data, owner="model")
        self.changed.emit()
        self.refresh()

    def refresh(self) -> None:
        # Context
        body = self.api.get_context_markdown()
        if self.context_edit.toPlainText() != body:
            self.context_edit.blockSignals(True)
            self.context_edit.setPlainText(body)
            self.context_edit.blockSignals(False)

        # Alternatives
        current = self.alt_list.currentItem()
        current_id = current.data(Qt.ItemDataRole.UserRole) if current else None
        self.alt_list.clear()
        alts = self.api.decision.root.alternatives_cluster().nodes
        for node in alts:
            item = QListWidgetItem(f"{node.name} — {node.description or 'Short description'}")
            item.setData(Qt.ItemDataRole.UserRole, node.id)
            self.alt_list.addItem(item)
            if node.id == current_id:
                self.alt_list.setCurrentItem(item)

        # View points
        self.vp_list.clear()
        for vp in self.api.decision.view_points:
            self.vp_list.addItem(vp.name)

        # Attachments
        self.file_list.clear()
        for att in self.api.decision.attachments:
            if att.owner == "model":
                self.file_list.addItem(f"{att.title} ({att.original_filename})")
