from __future__ import annotations

import re
from pathlib import Path

import markdown
from PySide6.QtCore import QMimeData, Qt, Signal
from PySide6.QtGui import QDrag, QMouseEvent
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QStackedWidget,
    QTextBrowser,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from smanp.library import DecisionAPI
from smanp.ui.scroll import install_scroll_gutter
from smanp.ui.widgets import add_button, enable_cross_links

ALT_MIME = "application/x-smanp-alt-id"
VP_MIME = "application/x-smanp-vp-id"
LIST_MIN_WIDTH = 220
LIST_DEFAULT_WIDTH = 280


def _plain_from_markdown(md: str) -> str:
    text = str(md or "")
    text = re.sub(r"!\[[^\]]*]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]+)]\([^)]*\)", r"\1", text)
    text = re.sub(r"[`*_~>#\-]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


class SetupListCard(QFrame):
    """Selectable, draggable Setup list row (alternatives or view points)."""

    selected = Signal(str)
    reorder_requested = Signal(str, str)  # from_id, to_id

    def __init__(
        self,
        item_id: str,
        name: str,
        description: str,
        *,
        has_files: bool,
        checked: bool,
        mime_type: str,
        swatch_object_name: str = "altSwatch",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.item_id = item_id
        self.node_id = item_id  # alias used by alternatives helpers
        self._mime_type = mime_type
        self._press_pos = None
        self.setObjectName("altCard")
        self.setProperty("selected", "true" if checked else "false")
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setAcceptDrops(True)

        root = QHBoxLayout(self)
        root.setContentsMargins(8, 10, 10, 10)
        root.setSpacing(8)

        grip = QLabel("⋮⋮")
        grip.setObjectName("altGrip")
        grip.setToolTip("Drag to reorder")
        root.addWidget(grip, alignment=Qt.AlignmentFlag.AlignVCenter)

        swatch = QFrame()
        swatch.setObjectName(swatch_object_name)
        swatch.setFixedSize(28, 28)
        root.addWidget(swatch, alignment=Qt.AlignmentFlag.AlignTop)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(2)
        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.setSpacing(8)
        title = QLabel(name or "Untitled")
        title.setObjectName("altCardName")
        title.setWordWrap(True)
        title_row.addWidget(title, stretch=1)
        if has_files:
            clip = QLabel("📎")
            clip.setObjectName("altClip")
            clip.setToolTip("Has attachments")
            clip.setFixedSize(22, 22)
            clip.setAlignment(Qt.AlignmentFlag.AlignCenter)
            title_row.addWidget(clip, alignment=Qt.AlignmentFlag.AlignTop)
        text_col.addLayout(title_row)
        meta = QLabel(_plain_from_markdown(description) or "Add a short description")
        meta.setObjectName("altCardMeta")
        meta.setWordWrap(True)
        meta.setMaximumHeight(38)
        text_col.addWidget(meta)
        root.addLayout(text_col, stretch=1)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.position().toPoint()
            self.selected.emit(self.item_id)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if (
            self._press_pos is not None
            and event.buttons() & Qt.MouseButton.LeftButton
            and (event.position().toPoint() - self._press_pos).manhattanLength() >= 8
        ):
            drag = QDrag(self)
            mime = QMimeData()
            mime.setData(self._mime_type, self.item_id.encode("utf-8"))
            drag.setMimeData(mime)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            drag.exec(Qt.DropAction.MoveAction)
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            self._press_pos = None
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._press_pos = None
        super().mouseReleaseEvent(event)

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasFormat(self._mime_type):
            event.acceptProposedAction()
            self.setProperty("dragOver", "true")
            self.style().unpolish(self)
            self.style().polish(self)
        else:
            event.ignore()

    def dragLeaveEvent(self, event) -> None:  # noqa: N802
        self.setProperty("dragOver", "false")
        self.style().unpolish(self)
        self.style().polish(self)
        super().dragLeaveEvent(event)

    def dropEvent(self, event) -> None:  # noqa: N802
        self.setProperty("dragOver", "false")
        self.style().unpolish(self)
        self.style().polish(self)
        raw = bytes(event.mimeData().data(self._mime_type)).decode("utf-8")
        if raw and raw != self.item_id:
            self.reorder_requested.emit(raw, self.item_id)
            event.acceptProposedAction()
        else:
            event.ignore()


# Back-compat alias used in older references during transition.
AltCard = SetupListCard


class SetupPanel(QWidget):
    changed = Signal()
    navigated = Signal(str)

    def __init__(self, api: DecisionAPI, parent=None) -> None:
        super().__init__(parent)
        self.api = api
        self._sub = "context"
        self._selected_alt_id: str | None = None
        self._desc_mode = "edit"
        self._loading_alt = False
        self._selected_vp_id: str | None = None
        self._vp_desc_mode = "edit"
        self._loading_vp = False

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
        if key != self._sub:
            self.navigated.emit(key)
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
        page, lay = self._sheet(
            "Context",
            "Write the background for this decision in markdown: the problem, goals, "
            "constraints, and anything a reader needs to understand before judging "
            "alternatives. Edit and View are the same document.",
        )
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
        page = QWidget()
        outer = QHBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.alt_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.alt_splitter.setObjectName("altSplitter")
        self.alt_splitter.setChildrenCollapsible(False)
        outer.addWidget(self.alt_splitter)

        # List pane
        list_wrap = QWidget()
        list_wrap.setObjectName("altListPane")
        list_wrap.setMinimumWidth(LIST_MIN_WIDTH)
        list_lay = QVBoxLayout(list_wrap)
        list_lay.setContentsMargins(16, 16, 16, 16)
        list_lay.setSpacing(10)
        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(8)
        kicker = QLabel("Alternatives")
        kicker.setObjectName("altListTitle")
        head.addWidget(kicker)
        head.addStretch(1)
        self.alt_add_btn = QPushButton("+New")
        self.alt_add_btn.setObjectName("primaryButton")
        self.alt_add_btn.setToolTip("Add alternative")
        self.alt_add_btn.clicked.connect(self._add_alt)
        head.addWidget(self.alt_add_btn)
        list_lay.addLayout(head)

        list_scroll = QScrollArea()
        list_scroll.setWidgetResizable(True)
        list_scroll.setFrameShape(QFrame.Shape.NoFrame)
        list_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        list_inner = QWidget()
        self.alt_list_host = QVBoxLayout(list_inner)
        self.alt_list_host.setContentsMargins(0, 0, 0, 0)
        self.alt_list_host.setSpacing(8)
        self.alt_list_host.addStretch(1)
        list_scroll.setWidget(list_inner)
        install_scroll_gutter(list_scroll)
        list_lay.addWidget(list_scroll, stretch=1)
        self.alt_hint = QLabel(
            "Drag a card to reorder. Select one to edit its name, description, and files."
        )
        self.alt_hint.setObjectName("hintLabel")
        self.alt_hint.setWordWrap(True)
        list_lay.addWidget(self.alt_hint)
        self.alt_splitter.addWidget(list_wrap)

        # Detail pane
        edit_scroll = QScrollArea()
        edit_scroll.setWidgetResizable(True)
        edit_scroll.setFrameShape(QFrame.Shape.NoFrame)
        edit_inner = QWidget()
        self.alt_edit_lay = QVBoxLayout(edit_inner)
        self.alt_edit_lay.setContentsMargins(18, 16, 18, 24)
        self.alt_edit_lay.setSpacing(8)

        self.alt_empty = QWidget()
        empty_lay = QVBoxLayout(self.alt_empty)
        empty_lay.setContentsMargins(0, 12, 0, 0)
        empty_title = QLabel("No alternatives yet")
        empty_title.setObjectName("sheetTitle")
        empty_lay.addWidget(empty_title)
        empty_lead = QLabel(
            "Add the choices under consideration. Each needs a clear name and enough "
            "description for judges to tell them apart."
        )
        empty_lead.setObjectName("sheetLead")
        empty_lead.setWordWrap(True)
        empty_lay.addWidget(empty_lead)
        empty_add = QPushButton("+ New alternative")
        empty_add.setObjectName("primaryButton")
        empty_add.clicked.connect(self._add_alt)
        empty_lay.addWidget(empty_add, alignment=Qt.AlignmentFlag.AlignLeft)
        empty_lay.addStretch(1)
        self.alt_edit_lay.addWidget(self.alt_empty)

        self.alt_detail = QWidget()
        detail_lay = QVBoxLayout(self.alt_detail)
        detail_lay.setContentsMargins(0, 0, 0, 0)
        detail_lay.setSpacing(8)

        self.alt_title = QLabel("Alternative")
        self.alt_title.setObjectName("sheetTitle")
        detail_lay.addWidget(self.alt_title)
        self.alt_lead = QLabel(
            "Edit this alternative. Attachments here belong to this choice only; "
            'decision-wide files stay under the <a href="#files">Attachments</a> substep.'
        )
        self.alt_lead.setObjectName("sheetLead")
        self.alt_lead.setWordWrap(True)
        enable_cross_links(self.alt_lead, self._on_setup_cross_link)
        detail_lay.addWidget(self.alt_lead)

        name_label = QLabel("Name")
        name_label.setObjectName("fieldLabel")
        detail_lay.addWidget(name_label)
        self.alt_name = QLineEdit()
        self.alt_name.textEdited.connect(self._on_alt_name_edited)
        self.alt_name.editingFinished.connect(self._save_alt_fields)
        detail_lay.addWidget(self.alt_name)

        desc_head = QHBoxLayout()
        desc_head.setContentsMargins(0, 4, 0, 0)
        desc_label = QLabel("Description")
        desc_label.setObjectName("fieldLabel")
        desc_head.addWidget(desc_label)
        desc_head.addStretch(1)
        self.alt_desc_view_btn = QPushButton("View")
        self.alt_desc_view_btn.setObjectName("modeToggle")
        self.alt_desc_view_btn.setCheckable(True)
        self.alt_desc_edit_btn = QPushButton("Edit")
        self.alt_desc_edit_btn.setObjectName("modeToggle")
        self.alt_desc_edit_btn.setCheckable(True)
        self.alt_desc_view_btn.clicked.connect(lambda: self._set_desc_mode("view"))
        self.alt_desc_edit_btn.clicked.connect(lambda: self._set_desc_mode("edit"))
        desc_head.addWidget(self.alt_desc_view_btn)
        desc_head.addWidget(self.alt_desc_edit_btn)
        detail_lay.addLayout(desc_head)

        self.alt_desc_edit = QPlainTextEdit()
        self.alt_desc_edit.setMinimumHeight(120)
        self.alt_desc_edit.textChanged.connect(self._on_alt_desc_edited)
        self.alt_desc_view = QTextBrowser()
        self.alt_desc_view.setMinimumHeight(120)
        self.alt_desc_stack = QStackedWidget()
        self.alt_desc_stack.addWidget(self.alt_desc_edit)
        self.alt_desc_stack.addWidget(self.alt_desc_view)
        detail_lay.addWidget(self.alt_desc_stack)
        desc_hint = QLabel(
            "Markdown is fine. Enough for a judge to tell this choice apart from the others."
        )
        desc_hint.setObjectName("hintLabel")
        desc_hint.setWordWrap(True)
        detail_lay.addWidget(desc_hint)

        files_kicker = QLabel("Attachments")
        files_kicker.setObjectName("paneKicker")
        detail_lay.addWidget(files_kicker)
        files_lead = QLabel(
            "Files for this alternative (quotes, specs, photos, spreadsheets)."
        )
        files_lead.setObjectName("hintLabel")
        files_lead.setWordWrap(True)
        detail_lay.addWidget(files_lead)
        self.alt_files_host = QVBoxLayout()
        self.alt_files_host.setSpacing(8)
        detail_lay.addLayout(self.alt_files_host)
        self.alt_add_file_btn = QPushButton("+ Add file")
        self.alt_add_file_btn.setObjectName("ghostButton")
        self.alt_add_file_btn.clicked.connect(self._add_alt_file)
        detail_lay.addWidget(self.alt_add_file_btn, alignment=Qt.AlignmentFlag.AlignLeft)

        actions = QHBoxLayout()
        self.alt_remove_btn = QPushButton("Remove alternative")
        self.alt_remove_btn.clicked.connect(self._remove_alt)
        actions.addWidget(self.alt_remove_btn)
        actions.addStretch(1)
        detail_lay.addLayout(actions)
        detail_lay.addStretch(1)

        self.alt_edit_lay.addWidget(self.alt_detail)
        self.alt_edit_lay.addStretch(1)
        edit_scroll.setWidget(edit_inner)
        install_scroll_gutter(edit_scroll)
        self.alt_splitter.addWidget(edit_scroll)
        self.alt_splitter.setStretchFactor(0, 0)
        self.alt_splitter.setStretchFactor(1, 1)
        self.alt_splitter.setSizes([LIST_DEFAULT_WIDTH, 640])

        self._set_desc_mode("edit")
        return page

    def _set_desc_mode(self, mode: str) -> None:
        self._desc_mode = mode
        self.alt_desc_edit_btn.setChecked(mode == "edit")
        self.alt_desc_view_btn.setChecked(mode == "view")
        if mode == "view":
            html = markdown.markdown(self.alt_desc_edit.toPlainText())
            self.alt_desc_view.setHtml(html)
            self.alt_desc_stack.setCurrentIndex(1)
        else:
            self.alt_desc_stack.setCurrentIndex(0)

    def _clear_layout(self, layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
            child = item.layout()
            if child is not None:
                self._clear_layout(child)

    def _alts(self):
        net_id = self.api.alternatives_network_id()
        net = self.api.decision.network(net_id)
        try:
            return net.alternatives_cluster().nodes
        except KeyError:
            return []

    def _selected_alt(self):
        if self._selected_alt_id is None:
            return None
        net_id = self.api.alternatives_network_id()
        try:
            _, node = self.api.decision.network(net_id).find_node(self._selected_alt_id)
            return node
        except KeyError:
            return None

    def _refresh_alt_list(self) -> None:
        if self.api.uses_leaf_alternatives():
            self.alt_hint.setText(
                "v1 leaf alternatives: edits sync across every leaf subnetwork. "
                "Drag a card to reorder. Select one to edit name, description, and files."
            )
        else:
            self.alt_hint.setText(
                "Drag a card to reorder. Select one to edit its name, description, and files."
            )
        # Keep stretch at end.
        while self.alt_list_host.count() > 1:
            item = self.alt_list_host.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        alts = self._alts()
        if self._selected_alt_id is None or not any(n.id == self._selected_alt_id for n in alts):
            self._selected_alt_id = alts[0].id if alts else None
        for node in alts:
            has_files = bool(self.api.alternative_attachments(node.id))
            card = SetupListCard(
                node.id,
                node.name,
                node.description,
                has_files=has_files,
                checked=node.id == self._selected_alt_id,
                mime_type=ALT_MIME,
                swatch_object_name="altSwatch",
            )
            card.selected.connect(self._select_alt)
            card.reorder_requested.connect(self._reorder_alt)
            self.alt_list_host.insertWidget(self.alt_list_host.count() - 1, card)

    def _select_alt(self, node_id: str) -> None:
        if self._selected_alt_id == node_id:
            return
        self._flush_alt_fields()
        self._selected_alt_id = node_id
        self._refresh_alt_list()
        self._refresh_alt_detail()

    def _reorder_alt(self, from_id: str, to_id: str) -> None:
        ids = [n.id for n in self._alts()]
        if from_id not in ids or to_id not in ids or from_id == to_id:
            return
        ids.remove(from_id)
        ids.insert(ids.index(to_id), from_id)
        try:
            self.api.reorder_alternatives(ids)
        except ValueError as exc:
            QMessageBox.warning(self, "Reorder alternatives", str(exc))
            return
        self.changed.emit()
        self._refresh_alt_list()

    def _refresh_alt_detail(self) -> None:
        alts = self._alts()
        node = self._selected_alt()
        self.alt_empty.setVisible(not alts)
        self.alt_detail.setVisible(bool(alts) and node is not None)
        if not alts or node is None:
            return
        self._loading_alt = True
        self.alt_title.setText(node.name or "Untitled")
        self.alt_name.setText(node.name)
        self.alt_desc_edit.setPlainText(node.description)
        self._loading_alt = False
        self._set_desc_mode(self._desc_mode)
        self._refresh_alt_files(node.id)

    def _refresh_alt_files(self, node_id: str) -> None:
        self._clear_layout(self.alt_files_host)
        atts = self.api.alternative_attachments(node_id)
        if not atts:
            empty = QLabel("No files on this alternative yet.")
            empty.setObjectName("hintLabel")
            self.alt_files_host.addWidget(empty)
            return
        for att in atts:
            row = QFrame()
            row.setObjectName("fileRow")
            row_lay = QHBoxLayout(row)
            row_lay.setContentsMargins(10, 8, 10, 8)
            row_lay.setSpacing(12)
            name = QLabel(att.title or att.original_filename)
            name.setObjectName("altCardName")
            row_lay.addWidget(name, stretch=1)
            meta = QLabel(att.original_filename)
            meta.setObjectName("hintLabel")
            row_lay.addWidget(meta)
            remove = QToolButton()
            remove.setText("Remove")
            remove.setObjectName("linkButton")
            remove.clicked.connect(
                lambda _=False, att_id=att.id: self._remove_alt_file(att_id)
            )
            row_lay.addWidget(remove)
            self.alt_files_host.addWidget(row)

    def _flush_alt_fields(self) -> None:
        node = self._selected_alt()
        if node is None or self._loading_alt:
            return
        name = self.alt_name.text().strip()
        description = self.alt_desc_edit.toPlainText()
        if name == node.name and description == node.description:
            return
        try:
            self.api.update_alternative(
                node.id,
                name=name or node.name,
                description=description,
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Update alternative", str(exc))
            self._refresh_alt_detail()
            self._refresh_alt_list()
            return
        self.changed.emit()

    def _save_alt_fields(self) -> None:
        self._flush_alt_fields()
        self._refresh_alt_list()
        self._refresh_alt_detail()

    def _on_alt_name_edited(self, text: str) -> None:
        if self._loading_alt:
            return
        label = text.strip() or "Untitled"
        self.alt_title.setText(label)
        node = self._selected_alt()
        if node is None:
            return
        for i in range(self.alt_list_host.count() - 1):
            w = self.alt_list_host.itemAt(i).widget()
            if isinstance(w, SetupListCard) and w.item_id == node.id:
                title = w.findChild(QLabel, "altCardName")
                if title is not None:
                    title.setText(label)
                break

    def _on_alt_desc_edited(self) -> None:
        if self._loading_alt:
            return
        node = self._selected_alt()
        if node is None:
            return
        # Live-update description without forcing unique-name checks repeatedly.
        try:
            self.api.update_alternative(
                node.id,
                description=self.alt_desc_edit.toPlainText(),
            )
        except ValueError:
            return
        self.changed.emit()
        # Update selected card meta without full rebuild when possible.
        for i in range(self.alt_list_host.count() - 1):
            w = self.alt_list_host.itemAt(i).widget()
            if isinstance(w, SetupListCard) and w.item_id == node.id:
                meta = w.findChild(QLabel, "altCardMeta")
                if meta is not None:
                    meta.setText(
                        _plain_from_markdown(self.alt_desc_edit.toPlainText())
                        or "Add a short description"
                    )
                break

    def _add_alt(self) -> None:
        name, ok = QInputDialog.getText(self, "Add alternative", "Name")
        if not ok or not name.strip():
            return
        try:
            node = self.api.add_alternative(name.strip())
        except ValueError as exc:
            QMessageBox.warning(self, "Add alternative", str(exc))
            return
        self._selected_alt_id = node.id
        self.changed.emit()
        self.refresh()

    def _remove_alt(self) -> None:
        node = self._selected_alt()
        if node is None:
            return
        ans = QMessageBox.question(
            self,
            "Remove alternative",
            f"Remove “{node.name or 'Untitled'}”?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        ids = [n.id for n in self._alts()]
        idx = ids.index(node.id)
        self.api.remove_alternative(node.id)
        remaining = [n.id for n in self._alts()]
        self._selected_alt_id = remaining[min(idx, len(remaining) - 1)] if remaining else None
        self.changed.emit()
        self.refresh()

    def _add_alt_file(self) -> None:
        node = self._selected_alt()
        if node is None:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Add alternative file")
        if not path:
            return
        data = Path(path).read_bytes()
        self.api.add_attachment(
            Path(path).name,
            data,
            owner=f"alt:{node.id}",
        )
        self.changed.emit()
        self._refresh_alt_files(node.id)
        self._refresh_alt_list()

    def _remove_alt_file(self, att_id: str) -> None:
        self.api.remove_attachment(att_id)
        self.changed.emit()
        node = self._selected_alt()
        if node is not None:
            self._refresh_alt_files(node.id)
        self._refresh_alt_list()

    def _build_viewpoints(self) -> QWidget:
        page = QWidget()
        outer = QHBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.vp_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.vp_splitter.setObjectName("altSplitter")
        self.vp_splitter.setChildrenCollapsible(False)
        outer.addWidget(self.vp_splitter)

        list_wrap = QWidget()
        list_wrap.setObjectName("altListPane")
        list_wrap.setMinimumWidth(LIST_MIN_WIDTH)
        list_lay = QVBoxLayout(list_wrap)
        list_lay.setContentsMargins(16, 16, 16, 16)
        list_lay.setSpacing(10)
        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(8)
        kicker = QLabel("View Points")
        kicker.setObjectName("altListTitle")
        head.addWidget(kicker)
        head.addStretch(1)
        self.vp_add_btn = QPushButton("+New")
        self.vp_add_btn.setObjectName("primaryButton")
        self.vp_add_btn.setToolTip("Add view point")
        self.vp_add_btn.clicked.connect(self._add_vp)
        head.addWidget(self.vp_add_btn)
        list_lay.addLayout(head)

        list_scroll = QScrollArea()
        list_scroll.setWidgetResizable(True)
        list_scroll.setFrameShape(QFrame.Shape.NoFrame)
        list_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        list_inner = QWidget()
        self.vp_list_host = QVBoxLayout(list_inner)
        self.vp_list_host.setContentsMargins(0, 0, 0, 0)
        self.vp_list_host.setSpacing(8)
        self.vp_list_host.addStretch(1)
        list_scroll.setWidget(list_inner)
        install_scroll_gutter(list_scroll)
        list_lay.addWidget(list_scroll, stretch=1)
        hint = QLabel(
            "A unique name for a judging perspective. Drag to reorder; select one to edit."
        )
        hint.setObjectName("hintLabel")
        hint.setWordWrap(True)
        list_lay.addWidget(hint)
        self.vp_splitter.addWidget(list_wrap)

        edit_scroll = QScrollArea()
        edit_scroll.setWidgetResizable(True)
        edit_scroll.setFrameShape(QFrame.Shape.NoFrame)
        edit_inner = QWidget()
        self.vp_edit_lay = QVBoxLayout(edit_inner)
        self.vp_edit_lay.setContentsMargins(18, 16, 18, 24)
        self.vp_edit_lay.setSpacing(8)

        self.vp_empty = QWidget()
        empty_lay = QVBoxLayout(self.vp_empty)
        empty_lay.setContentsMargins(0, 12, 0, 0)
        empty_title = QLabel("No view points yet")
        empty_title.setObjectName("sheetTitle")
        empty_lay.addWidget(empty_title)
        empty_lead = QLabel(
            "Add the perspectives that will judge this decision. Each needs a clear name "
            "and enough description for others to understand whose lens it is."
        )
        empty_lead.setObjectName("sheetLead")
        empty_lead.setWordWrap(True)
        empty_lay.addWidget(empty_lead)
        empty_add = QPushButton("+ New view point")
        empty_add.setObjectName("primaryButton")
        empty_add.clicked.connect(self._add_vp)
        empty_lay.addWidget(empty_add, alignment=Qt.AlignmentFlag.AlignLeft)
        empty_lay.addStretch(1)
        self.vp_edit_lay.addWidget(self.vp_empty)

        self.vp_detail = QWidget()
        detail_lay = QVBoxLayout(self.vp_detail)
        detail_lay.setContentsMargins(0, 0, 0, 0)
        detail_lay.setSpacing(8)

        self.vp_title = QLabel("View point")
        self.vp_title.setObjectName("sheetTitle")
        detail_lay.addWidget(self.vp_title)
        self.vp_lead = QLabel(
            "Edit this view point. Attachments here belong to this perspective only; "
            'decision-wide files stay under the <a href="#files">Attachments</a> substep.'
        )
        self.vp_lead.setObjectName("sheetLead")
        self.vp_lead.setWordWrap(True)
        enable_cross_links(self.vp_lead, self._on_setup_cross_link)
        detail_lay.addWidget(self.vp_lead)

        name_label = QLabel("Name")
        name_label.setObjectName("fieldLabel")
        detail_lay.addWidget(name_label)
        self.vp_name = QLineEdit()
        self.vp_name.textEdited.connect(self._on_vp_name_edited)
        self.vp_name.editingFinished.connect(self._save_vp_fields)
        detail_lay.addWidget(self.vp_name)

        desc_head = QHBoxLayout()
        desc_head.setContentsMargins(0, 4, 0, 0)
        desc_label = QLabel("Description")
        desc_label.setObjectName("fieldLabel")
        desc_head.addWidget(desc_label)
        desc_head.addStretch(1)
        self.vp_desc_view_btn = QPushButton("View")
        self.vp_desc_view_btn.setObjectName("modeToggle")
        self.vp_desc_view_btn.setCheckable(True)
        self.vp_desc_edit_btn = QPushButton("Edit")
        self.vp_desc_edit_btn.setObjectName("modeToggle")
        self.vp_desc_edit_btn.setCheckable(True)
        self.vp_desc_view_btn.clicked.connect(lambda: self._set_vp_desc_mode("view"))
        self.vp_desc_edit_btn.clicked.connect(lambda: self._set_vp_desc_mode("edit"))
        desc_head.addWidget(self.vp_desc_view_btn)
        desc_head.addWidget(self.vp_desc_edit_btn)
        detail_lay.addLayout(desc_head)

        self.vp_desc_edit = QPlainTextEdit()
        self.vp_desc_edit.setMinimumHeight(120)
        self.vp_desc_edit.textChanged.connect(self._on_vp_desc_edited)
        self.vp_desc_view = QTextBrowser()
        self.vp_desc_view.setMinimumHeight(120)
        self.vp_desc_stack = QStackedWidget()
        self.vp_desc_stack.addWidget(self.vp_desc_edit)
        self.vp_desc_stack.addWidget(self.vp_desc_view)
        detail_lay.addWidget(self.vp_desc_stack)
        desc_hint = QLabel(
            "Markdown is fine. Enough for others to understand this perspective’s "
            "priorities and constraints."
        )
        desc_hint.setObjectName("hintLabel")
        desc_hint.setWordWrap(True)
        detail_lay.addWidget(desc_hint)

        files_kicker = QLabel("Attachments")
        files_kicker.setObjectName("paneKicker")
        detail_lay.addWidget(files_kicker)
        files_lead = QLabel(
            "Files for this view point (notes, scoring rubrics, interview write-ups)."
        )
        files_lead.setObjectName("hintLabel")
        files_lead.setWordWrap(True)
        detail_lay.addWidget(files_lead)
        self.vp_files_host = QVBoxLayout()
        self.vp_files_host.setSpacing(8)
        detail_lay.addLayout(self.vp_files_host)
        self.vp_add_file_btn = QPushButton("+ Add file")
        self.vp_add_file_btn.setObjectName("ghostButton")
        self.vp_add_file_btn.clicked.connect(self._add_vp_file)
        detail_lay.addWidget(self.vp_add_file_btn, alignment=Qt.AlignmentFlag.AlignLeft)

        actions = QHBoxLayout()
        self.vp_remove_btn = QPushButton("Remove view point")
        self.vp_remove_btn.clicked.connect(self._remove_vp)
        actions.addWidget(self.vp_remove_btn)
        actions.addStretch(1)
        detail_lay.addLayout(actions)
        detail_lay.addStretch(1)

        self.vp_edit_lay.addWidget(self.vp_detail)
        self.vp_edit_lay.addStretch(1)
        edit_scroll.setWidget(edit_inner)
        install_scroll_gutter(edit_scroll)
        self.vp_splitter.addWidget(edit_scroll)
        self.vp_splitter.setStretchFactor(0, 0)
        self.vp_splitter.setStretchFactor(1, 1)
        self.vp_splitter.setSizes([LIST_DEFAULT_WIDTH, 640])
        self._set_vp_desc_mode("edit")
        return page

    def _set_vp_desc_mode(self, mode: str) -> None:
        self._vp_desc_mode = mode
        self.vp_desc_edit_btn.setChecked(mode == "edit")
        self.vp_desc_view_btn.setChecked(mode == "view")
        if mode == "view":
            html = markdown.markdown(self.vp_desc_edit.toPlainText())
            self.vp_desc_view.setHtml(html)
            self.vp_desc_stack.setCurrentIndex(1)
        else:
            self.vp_desc_stack.setCurrentIndex(0)

    def _selected_vp(self):
        if self._selected_vp_id is None:
            return None
        try:
            return self.api.decision.view_point(self._selected_vp_id)
        except KeyError:
            return None

    def _refresh_vp_list(self) -> None:
        while self.vp_list_host.count() > 1:
            item = self.vp_list_host.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        vps = self.api.decision.view_points
        if self._selected_vp_id is None or not any(vp.id == self._selected_vp_id for vp in vps):
            self._selected_vp_id = vps[0].id if vps else None
        for vp in vps:
            has_files = bool(self.api.viewpoint_attachments(vp.id))
            card = SetupListCard(
                vp.id,
                vp.name,
                vp.description,
                has_files=has_files,
                checked=vp.id == self._selected_vp_id,
                mime_type=VP_MIME,
                swatch_object_name="vpSwatch",
            )
            card.selected.connect(self._select_vp)
            card.reorder_requested.connect(self._reorder_vp)
            self.vp_list_host.insertWidget(self.vp_list_host.count() - 1, card)

    def _select_vp(self, vp_id: str) -> None:
        if self._selected_vp_id == vp_id:
            return
        self._flush_vp_fields()
        self._selected_vp_id = vp_id
        self._refresh_vp_list()
        self._refresh_vp_detail()

    def _reorder_vp(self, from_id: str, to_id: str) -> None:
        ids = [vp.id for vp in self.api.decision.view_points]
        if from_id not in ids or to_id not in ids or from_id == to_id:
            return
        ids.remove(from_id)
        ids.insert(ids.index(to_id), from_id)
        try:
            self.api.reorder_view_points(ids)
        except ValueError as exc:
            QMessageBox.warning(self, "Reorder view points", str(exc))
            return
        self.changed.emit()
        self._refresh_vp_list()

    def _refresh_vp_detail(self) -> None:
        vps = self.api.decision.view_points
        vp = self._selected_vp()
        self.vp_empty.setVisible(not vps)
        self.vp_detail.setVisible(bool(vps) and vp is not None)
        if not vps or vp is None:
            return
        self._loading_vp = True
        self.vp_title.setText(vp.name or "Untitled")
        self.vp_name.setText(vp.name)
        self.vp_desc_edit.setPlainText(vp.description)
        self._loading_vp = False
        self._set_vp_desc_mode(self._vp_desc_mode)
        self._refresh_vp_files(vp.id)

    def _refresh_vp_files(self, vp_id: str) -> None:
        self._clear_layout(self.vp_files_host)
        atts = self.api.viewpoint_attachments(vp_id)
        if not atts:
            empty = QLabel("No files on this view point yet.")
            empty.setObjectName("hintLabel")
            self.vp_files_host.addWidget(empty)
            return
        for att in atts:
            row = QFrame()
            row.setObjectName("fileRow")
            row_lay = QHBoxLayout(row)
            row_lay.setContentsMargins(10, 8, 10, 8)
            row_lay.setSpacing(12)
            name = QLabel(att.title or att.original_filename)
            name.setObjectName("altCardName")
            row_lay.addWidget(name, stretch=1)
            meta = QLabel(att.original_filename)
            meta.setObjectName("hintLabel")
            row_lay.addWidget(meta)
            remove = QToolButton()
            remove.setText("Remove")
            remove.setObjectName("linkButton")
            remove.clicked.connect(
                lambda _=False, att_id=att.id: self._remove_vp_file(att_id)
            )
            row_lay.addWidget(remove)
            self.vp_files_host.addWidget(row)

    def _flush_vp_fields(self) -> None:
        vp = self._selected_vp()
        if vp is None or self._loading_vp:
            return
        name = self.vp_name.text().strip()
        description = self.vp_desc_edit.toPlainText()
        if name == vp.name and description == vp.description:
            return
        try:
            self.api.update_view_point(
                vp.id,
                name=name or vp.name,
                description=description,
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Update view point", str(exc))
            self._refresh_vp_detail()
            self._refresh_vp_list()
            return
        self.changed.emit()

    def _save_vp_fields(self) -> None:
        self._flush_vp_fields()
        self._refresh_vp_list()
        self._refresh_vp_detail()

    def _on_vp_name_edited(self, text: str) -> None:
        if self._loading_vp:
            return
        label = text.strip() or "Untitled"
        self.vp_title.setText(label)
        vp = self._selected_vp()
        if vp is None:
            return
        for i in range(self.vp_list_host.count() - 1):
            w = self.vp_list_host.itemAt(i).widget()
            if isinstance(w, SetupListCard) and w.item_id == vp.id:
                title = w.findChild(QLabel, "altCardName")
                if title is not None:
                    title.setText(label)
                break

    def _on_vp_desc_edited(self) -> None:
        if self._loading_vp:
            return
        vp = self._selected_vp()
        if vp is None:
            return
        try:
            self.api.update_view_point(
                vp.id,
                description=self.vp_desc_edit.toPlainText(),
            )
        except ValueError:
            return
        self.changed.emit()
        for i in range(self.vp_list_host.count() - 1):
            w = self.vp_list_host.itemAt(i).widget()
            if isinstance(w, SetupListCard) and w.item_id == vp.id:
                meta = w.findChild(QLabel, "altCardMeta")
                if meta is not None:
                    meta.setText(
                        _plain_from_markdown(self.vp_desc_edit.toPlainText())
                        or "Add a short description"
                    )
                break

    def _add_vp(self) -> None:
        name, ok = QInputDialog.getText(self, "Add view point", "Name")
        if not ok or not name.strip():
            return
        try:
            vp = self.api.add_view_point(name.strip())
        except ValueError as exc:
            QMessageBox.warning(self, "Add view point", str(exc))
            return
        self._selected_vp_id = vp.id
        self.changed.emit()
        self.refresh()

    def _remove_vp(self) -> None:
        vp = self._selected_vp()
        if vp is None:
            return
        ans = QMessageBox.question(
            self,
            "Remove view point",
            f"Remove “{vp.name or 'Untitled'}”?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        ids = [x.id for x in self.api.decision.view_points]
        idx = ids.index(vp.id)
        self.api.remove_view_point(vp.id)
        remaining = [x.id for x in self.api.decision.view_points]
        self._selected_vp_id = remaining[min(idx, len(remaining) - 1)] if remaining else None
        self.changed.emit()
        self.refresh()

    def _add_vp_file(self) -> None:
        vp = self._selected_vp()
        if vp is None:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Add view point file")
        if not path:
            return
        data = Path(path).read_bytes()
        self.api.add_attachment(
            Path(path).name,
            data,
            owner=f"vp:{vp.id}",
        )
        self.changed.emit()
        self._refresh_vp_files(vp.id)
        self._refresh_vp_list()

    def _remove_vp_file(self, att_id: str) -> None:
        self.api.remove_attachment(att_id)
        self.changed.emit()
        vp = self._selected_vp()
        if vp is not None:
            self._refresh_vp_files(vp.id)
        self._refresh_vp_list()

    def _on_setup_cross_link(self, href: str) -> None:
        key = href.lstrip("#")
        if key in ("context", "alts", "viewpoints", "files"):
            self.show_sub(key)

    def _build_files(self) -> QWidget:
        page, lay = self._sheet(
            "Attachments",
            "Files on the decision itself. "
            '<a href="#alts">Alternative</a> and '
            '<a href="#viewpoints">view point</a> files stay on those items.',
            add_tooltip="Add attachment",
            on_add=self._add_file,
        )
        # Lead is the widget after the title-row layout.
        lead = lay.itemAt(1).widget()
        if isinstance(lead, QLabel):
            enable_cross_links(lead, self._on_setup_cross_link)
        self.file_list = QListWidget()
        lay.addWidget(self.file_list, stretch=1)
        return page

    def _add_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Add attachment")
        if not path:
            return
        data = Path(path).read_bytes()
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
        self._refresh_alt_list()
        self._refresh_alt_detail()

        # View points
        self._refresh_vp_list()
        self._refresh_vp_detail()

        # Attachments
        self.file_list.clear()
        for att in self.api.decision.attachments:
            if att.owner == "model":
                self.file_list.addItem(f"{att.title} ({att.original_filename})")
