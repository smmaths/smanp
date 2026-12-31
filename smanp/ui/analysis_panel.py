from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCursor, QGuiApplication, QKeyEvent, QKeySequence, QMouseEvent, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from smanp.library import DecisionAPI
from smanp.model.decision import AnalysisInstance
from smanp.ui.scroll import install_scroll_gutter
from smanp.ui.widgets import enable_cross_links


class AnalysisPanel(QWidget):
    changed = Signal()
    goto_synthesis = Signal()

    def __init__(self, api: DecisionAPI, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.api = api
        self._selected_id: str | None = None
        self._loading = False
        self._running = False
        self._expanded = False
        self._stale = False
        self._last_result: dict[str, Any] | None = None
        self._options_snapshot: dict[str, Any] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        subbar = QHBoxLayout()
        subbar.setContentsMargins(16, 10, 16, 0)
        self.sub_analyses = QPushButton("Analyses")
        self.sub_analyses.setCheckable(True)
        self.sub_analyses.setChecked(True)
        self.sub_analyses.setObjectName("subTab")
        subbar.addWidget(self.sub_analyses)
        subbar.addStretch(1)
        root.addLayout(subbar)
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setObjectName("subbarRule")
        root.addWidget(line)

        self.body = QWidget()
        self.body_lay = QHBoxLayout(self.body)
        self.body_lay.setContentsMargins(0, 0, 0, 0)
        self.body_lay.setSpacing(0)
        root.addWidget(self.body, stretch=1)

        # List
        self.list_wrap = QWidget()
        self.list_wrap.setFixedWidth(260)
        list_outer = QVBoxLayout(self.list_wrap)
        list_outer.setContentsMargins(18, 16, 18, 24)
        k = QLabel("Analyses")
        k.setObjectName("paneKicker")
        list_outer.addWidget(k)
        self.add_btn = QPushButton("+ New")
        self.add_btn.setObjectName("primaryButton")
        self.add_btn.clicked.connect(self._add_analysis)
        list_outer.addWidget(self.add_btn, alignment=Qt.AlignmentFlag.AlignLeft)
        self.list_host = QVBoxLayout()
        self.list_host.setSpacing(8)
        list_outer.addLayout(self.list_host)
        list_outer.addWidget(
            QLabel(
                "Each item is a saved analysis instance. Select one to compute; change options and Refresh when ready."
            )
        )
        list_outer.itemAt(list_outer.count() - 1).widget().setObjectName("hintLabel")
        list_outer.itemAt(list_outer.count() - 1).widget().setWordWrap(True)
        list_outer.addStretch(1)
        self.body_lay.addWidget(self.list_wrap)

        # Editor
        self.edit_scroll = QScrollArea()
        self.edit_scroll.setWidgetResizable(True)
        self.edit_scroll.setFrameShape(QFrame.Shape.NoFrame)
        edit_inner = QWidget()
        self.edit_lay = QVBoxLayout(edit_inner)
        self.edit_lay.setContentsMargins(18, 16, 18, 24)
        self.edit_title = QLabel("Analysis")
        self.edit_title.setObjectName("sheetTitle")
        self.edit_lay.addWidget(self.edit_title)
        self.edit_lead = QLabel(
            "Configure this analysis. Changing options marks results outdated until you Refresh or re-select."
        )
        self.edit_lead.setObjectName("sheetLead")
        self.edit_lead.setWordWrap(True)
        self.edit_lay.addWidget(self.edit_lead)

        name_label = QLabel("Name")
        name_label.setObjectName("fieldLabel")
        self.edit_lay.addWidget(name_label)
        self.name_edit = QLineEdit()
        self.name_edit.textEdited.connect(self._on_name_edited)
        self.edit_lay.addWidget(self.name_edit)

        type_label = QLabel("Type")
        type_label.setObjectName("fieldLabel")
        self.edit_lay.addWidget(type_label)
        self.type_pill = QLabel("")
        self.type_pill.setObjectName("hintLabel")
        self.type_pill.setWordWrap(True)
        self.edit_lay.addWidget(self.type_pill)

        syn_label = QLabel('<a href="#synthesis">Synthesizer</a>')
        syn_label.setObjectName("fieldLabel")
        enable_cross_links(syn_label, lambda _href: self.goto_synthesis.emit())
        self.edit_lay.addWidget(syn_label)
        self.syn_combo = QComboBox()
        self.syn_combo.currentIndexChanged.connect(self._on_syn_changed)
        self.edit_lay.addWidget(self.syn_combo)
        self.syn_hint = QLabel("")
        self.syn_hint.setObjectName("hintLabel")
        self.syn_hint.setWordWrap(True)
        self.edit_lay.addWidget(self.syn_hint)

        opt_k = QLabel("Type options")
        opt_k.setObjectName("paneKicker")
        self.edit_lay.addWidget(opt_k)
        self.options_host = QVBoxLayout()
        self.edit_lay.addLayout(self.options_host)

        actions = QHBoxLayout()
        self.remove_btn = QPushButton("Remove")
        self.remove_btn.clicked.connect(self._remove)
        actions.addWidget(self.remove_btn)
        actions.addStretch(1)
        self.edit_lay.addLayout(actions)
        self.edit_lay.addStretch(1)
        self.edit_scroll.setWidget(edit_inner)
        install_scroll_gutter(self.edit_scroll)
        self.body_lay.addWidget(self.edit_scroll, stretch=1)

        # Results
        self.result_wrap = QWidget()
        self.result_wrap.setMinimumWidth(280)
        self.result_wrap.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        result_outer = QVBoxLayout(self.result_wrap)
        result_outer.setContentsMargins(18, 16, 18, 24)
        head = QHBoxLayout()
        self.result_head_host = QVBoxLayout()
        head.addLayout(self.result_head_host, stretch=1)
        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.setObjectName("primaryButton")
        self.refresh_btn.clicked.connect(self._auto_run)
        head.addWidget(self.refresh_btn, alignment=Qt.AlignmentFlag.AlignTop)
        self.expand_btn = QPushButton("Expand")
        self.expand_btn.clicked.connect(self._toggle_expand)
        head.addWidget(self.expand_btn, alignment=Qt.AlignmentFlag.AlignTop)
        result_outer.addLayout(head)
        self.result_scroll = QScrollArea()
        self.result_scroll.setWidgetResizable(True)
        self.result_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.result_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        result_inner = QWidget()
        result_inner.setMinimumWidth(0)
        # Minimum vertically so tall results scroll instead of being squeezed
        # under the chart or the scrollbar.
        result_inner.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self.result_host = QVBoxLayout(result_inner)
        self.result_host.setContentsMargins(0, 0, 0, 0)
        # Keep the scroll widget at least as tall as its contents so charts
        # are not squeezed on top of the labels below them.
        self.result_host.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        self.result_scroll.setWidget(result_inner)
        install_scroll_gutter(self.result_scroll)
        result_outer.addWidget(self.result_scroll, stretch=1)
        self.body_lay.addWidget(self.result_wrap, stretch=1)

        esc = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        esc.activated.connect(self._on_escape)

        self.refresh()

    def refresh(self) -> None:
        try:
            self.api.require_approved()
        except PermissionError as exc:
            self._last_result = None
            for layout in (self.list_host, self.options_host, self.result_head_host, self.result_host):
                self._clear_layout(layout)
            self.result_host.addWidget(QLabel(str(exc)))
            self.refresh_btn.setEnabled(False)
            self.expand_btn.setEnabled(False)
            return
        analyses = self.api.list_analyses()
        previous = self._selected_id
        if self._selected_id is None and analyses:
            self._selected_id = analyses[0].id
        if self._selected_id and all(a.id != self._selected_id for a in analyses):
            self._selected_id = analyses[0].id if analyses else None
            self._last_result = None
            self._stale = False
        selection_changed = self._selected_id != previous
        if selection_changed:
            self._last_result = None
            self._stale = False
            self._expanded = False
        self._refresh_list()
        self._refresh_editor()
        self._apply_expand_layout()
        if self._selected_id and self._last_result is None and not self._stale:
            self._auto_run()
        else:
            self._refresh_results()

    def _selected(self) -> AnalysisInstance | None:
        if not self._selected_id:
            return None
        try:
            return self.api.decision.analysis(self._selected_id)
        except KeyError:
            return None

    def _clear_layout(self, lay: QVBoxLayout) -> None:
        while lay.count():
            item = lay.takeAt(0)
            w = item.widget()
            if w is not None:
                # takeAt leaves the widget parented and visible until the event
                # loop runs deleteLater, so stale configs/results paint on top
                # of the newly selected analysis.
                w.hide()
                w.setParent(None)
                w.deleteLater()
            child = item.layout()
            if child is not None:
                self._clear_layout(child)

    def _refresh_list(self) -> None:
        self._clear_layout(self.list_host)
        for item in self.api.list_analyses():
            try:
                atype = self.api.catalog.analysis(item.type_id)
                meta = atype.name
                if atype.requires_synthesizer and item.synthesizer_id:
                    syn = self.api.decision.synthesizer(item.synthesizer_id)
                    badge = syn.name
                elif atype.requires_synthesizer:
                    badge = "Standard"
                else:
                    badge = "Model"
                meta = f"{atype.name} · {badge}"
            except Exception:  # noqa: BLE001
                meta = item.type_id
                badge = ""
            btn = QPushButton()
            btn.setCheckable(True)
            btn.setChecked(item.id == self._selected_id)
            btn.setObjectName("synthCard")
            btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            btn.setText(f"{item.name}\n{meta}")
            btn.setStyleSheet("text-align: left;")
            btn.clicked.connect(lambda _=False, aid=item.id: self._select(aid))
            self.list_host.addWidget(btn)
        self.list_host.addStretch(1)

    def _select(self, analysis_id: str) -> None:
        if analysis_id == self._selected_id:
            if self._stale or self._last_result is None:
                self._auto_run()
            return
        self._selected_id = analysis_id
        self._last_result = None
        self._stale = False
        self._expanded = False
        self._refresh_list()
        self._refresh_editor()
        self._apply_expand_layout()
        self._auto_run()

    def _mark_stale(self) -> None:
        """Parameter change: keep config, invalidate results until Refresh / re-select."""
        self._stale = True
        self._last_result = None
        if self._expanded:
            self._expanded = False
            self._apply_expand_layout()
        self._refresh_results()

    def _refresh_editor(self) -> None:
        item = self._selected()
        self._clear_layout(self.options_host)
        if item is None:
            self.edit_title.setText("No analyses")
            self.type_pill.setText("Create an analysis with + New.")
            self.syn_combo.setVisible(False)
            self.syn_hint.setText("")
            self.remove_btn.setEnabled(False)
            return
        self._loading = True
        self.remove_btn.setEnabled(True)
        try:
            atype = self.api.catalog.analysis(item.type_id)
        except KeyError:
            self.edit_title.setText(item.name)
            self.type_pill.setText(f"Unavailable analysis · {item.type_id}")
            self.syn_combo.setVisible(False)
            self.syn_hint.setVisible(False)
            self._loading = False
            return
        self.edit_title.setText(item.name)
        self.name_edit.setText(item.name)
        need = "needs synthesizer" if atype.requires_synthesizer else "model only"
        self.type_pill.setText(f"{atype.name} · {need}\n{atype.description}")
        self.syn_combo.blockSignals(True)
        self.syn_combo.clear()
        if atype.requires_synthesizer:
            self.syn_combo.setVisible(True)
            self.syn_hint.setText("From Step 4. Standard always includes every perspective.")
            for syn in self.api.list_synthesizers():
                self.syn_combo.addItem(syn.name, syn.id)
            idx = self.syn_combo.findData(item.synthesizer_id)
            if idx >= 0:
                self.syn_combo.setCurrentIndex(idx)
        else:
            self.syn_combo.setVisible(False)
            self.syn_hint.setText("This type does not use a synthesizer.")
        self.syn_combo.blockSignals(False)

        analysis_id = item.id
        self._options_snapshot = dict(item.options)

        def on_change(opts: dict[str, Any]) -> None:
            if self._loading:
                return
            merged = dict(self._options_snapshot)
            merged.update(opts)
            updated = self.api.update_analysis(analysis_id, options=merged)
            self._options_snapshot = dict(updated.options)
            self.changed.emit()
            self._mark_stale()

        widget = atype.options_widget(self.api, item.options, on_change=on_change, parent=self)
        self.options_host.addWidget(widget)
        self._loading = False

    def _refresh_results(self) -> None:
        self._clear_layout(self.result_host)
        self._clear_layout(self.result_head_host)
        item = self._selected()
        if item is None:
            self.refresh_btn.setEnabled(False)
            self.expand_btn.setEnabled(False)
            self.result_host.addWidget(QLabel("No analysis selected."))
            return
        try:
            atype = self.api.catalog.analysis(item.type_id)
        except KeyError:
            self.refresh_btn.setEnabled(False)
            self.expand_btn.setEnabled(False)
            self.result_host.addWidget(QLabel("Analysis plugin unavailable."))
            return
        head = QLabel(f"Results · {atype.name}")
        head.setObjectName("paneKicker")
        head.setWordWrap(True)
        self.result_head_host.addWidget(head)
        self.refresh_btn.setEnabled(not self._running)
        self.expand_btn.setText("Collapse" if self._expanded else "Expand")
        self.expand_btn.setEnabled(not self._stale and self._last_result is not None)

        if self._stale:
            stale = QLabel("Results outdated — parameters changed.")
            stale.setObjectName("sheetTitle")
            stale.setWordWrap(True)
            self.result_host.addWidget(stale)
            note = QLabel("Click Refresh (or re-select this analysis) to recompute.")
            note.setObjectName("hintLabel")
            note.setWordWrap(True)
            self.result_host.addWidget(note)
            self.result_host.addStretch(1)
            return

        try:
            widget = atype.result_widget(
                self.api, self._last_result, expanded=self._expanded, parent=self
            )
        except Exception as exc:  # noqa: BLE001
            failed = QLabel(f"Could not show results: {exc}")
            failed.setObjectName("hintLabel")
            failed.setWordWrap(True)
            self.result_host.addWidget(failed)
            self.result_host.addStretch(1)
            return
        self.result_host.addWidget(widget, stretch=1)

    def _apply_expand_layout(self) -> None:
        self.list_wrap.setVisible(not self._expanded)
        self.edit_scroll.setVisible(not self._expanded)

    def _toggle_expand(self) -> None:
        if self._stale or self._last_result is None:
            return
        self._expanded = not self._expanded
        self._apply_expand_layout()
        self._refresh_results()

    def _on_escape(self) -> None:
        if self._expanded:
            self._expanded = False
            self._apply_expand_layout()
            self._refresh_results()

    def _add_analysis(self) -> None:
        dlg = _TypePickerDialog(self.api, self)
        if dlg.exec() != QDialog.DialogCode.Accepted or not dlg.selected_type_id:
            return
        item = self.api.add_analysis(dlg.selected_type_id)
        self._selected_id = item.id
        self._last_result = None
        self._stale = False
        self._expanded = False
        self.changed.emit()
        self._refresh_list()
        self._refresh_editor()
        self._apply_expand_layout()
        self._auto_run()

    def _remove(self) -> None:
        item = self._selected()
        if item is None:
            return
        ans = QMessageBox.question(
            self,
            "Remove analysis",
            f"Remove “{item.name}”?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        self.api.remove_analysis(item.id)
        self._selected_id = None
        self._last_result = None
        self._stale = False
        self.changed.emit()
        self.refresh()

    def _auto_run(self) -> None:
        """Compute once; compact and expanded UIs both read this payload."""
        item = self._selected()
        if item is None:
            self._last_result = None
            self._stale = False
            self._refresh_results()
            return
        if self._running:
            return
        try:
            self.api.catalog.analysis(item.type_id)
        except KeyError:
            self._refresh_results()
            return
        self._running = True
        self.refresh_btn.setEnabled(False)
        QGuiApplication.setOverrideCursor(QCursor(Qt.CursorShape.WaitCursor))
        try:
            self._last_result = self.api.run_analysis(item.id)
            self._stale = False
        except Exception as exc:  # noqa: BLE001
            self._last_result = None
            self._stale = False
            self._refresh_results()
            QMessageBox.warning(self, "Analysis failed", str(exc))
            return
        finally:
            QGuiApplication.restoreOverrideCursor()
            self._running = False
            self.refresh_btn.setEnabled(True)
        self._refresh_results()

    def _on_name_edited(self, text: str) -> None:
        if self._loading:
            return
        item = self._selected()
        if item is None:
            return
        name = text.strip()
        if not name or name == item.name:
            return
        try:
            self.api.update_analysis(item.id, name=name)
        except ValueError:
            return
        self.changed.emit()
        self._refresh_list()
        self.edit_title.setText(name)

    def _on_syn_changed(self) -> None:
        if self._loading:
            return
        item = self._selected()
        if item is None:
            return
        syn_id = self.syn_combo.currentData()
        if not syn_id:
            return
        self.api.update_analysis(item.id, synthesizer_id=str(syn_id))
        self.changed.emit()
        self._refresh_list()
        self._mark_stale()


class _TypeChoiceCard(QFrame):
    """Clickable analysis-type row. QPushButton cannot host a child layout."""

    clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("choiceCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit()
            return
        super().keyPressEvent(event)


class _TypePickerDialog(QDialog):
    def __init__(self, api: DecisionAPI, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.api = api
        self.setWindowTitle("New analysis")
        self.selected_type_id: str | None = None
        self._query = ""
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Pick a type. Builtins and loaded plugins share this list."))
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search analysis types…")
        self.search.textChanged.connect(self._on_search)
        lay.addWidget(self.search)
        self.list_scroll = QScrollArea()
        self.list_scroll.setWidgetResizable(True)
        self.list_scroll.setFrameShape(QFrame.Shape.NoFrame)
        list_inner = QWidget()
        self.list_host = QVBoxLayout(list_inner)
        self.list_host.setContentsMargins(0, 0, 0, 0)
        self.list_host.setSpacing(8)
        self.list_scroll.setWidget(list_inner)
        install_scroll_gutter(self.list_scroll)
        lay.addWidget(self.list_scroll, stretch=1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self._rebuild()
        self.search.setFocus()
        self.resize(520, 520)

    def _on_search(self, text: str) -> None:
        self._query = text.strip().lower()
        self._rebuild()

    def _rebuild(self) -> None:
        while self.list_host.count():
            item = self.list_host.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        matches = []
        for t in self.api.list_analysis_types():
            hay = f"{t.name} {t.description} {t.id} {'synthesizer' if t.requires_synthesizer else 'model'}".lower()
            if self._query and self._query not in hay:
                continue
            matches.append(t)
        if not matches:
            empty = QLabel(f"No types match “{self._query}”.")
            empty.setObjectName("hintLabel")
            self.list_host.addWidget(empty)
            self.list_host.addStretch(1)
            return
        for t in matches:
            card = _TypeChoiceCard()
            bl = QVBoxLayout(card)
            bl.setContentsMargins(12, 10, 12, 10)
            top = QHBoxLayout()
            name = QLabel(t.name)
            name.setStyleSheet("font-weight: 700;")
            name.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            top.addWidget(name, stretch=1)
            meta = QLabel("Needs synthesizer" if t.requires_synthesizer else "Model only")
            meta.setObjectName("hintLabel")
            meta.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            top.addWidget(meta)
            bl.addLayout(top)
            desc = QLabel(t.description)
            desc.setObjectName("hintLabel")
            desc.setWordWrap(True)
            desc.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            bl.addWidget(desc)
            card.clicked.connect(lambda tid=t.id: self._pick(tid))
            self.list_host.addWidget(card)
        self.list_host.addStretch(1)

    def _pick(self, type_id: str) -> None:
        self.selected_type_id = type_id
        self.accept()
