from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetrics, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from smanp.library import DecisionAPI, PreparedSynthesisSession
from smanp.ui.scroll import install_scroll_gutter
from smanp.ui.widgets import enable_cross_links
from smanp.model.decision import (
    BINDING_MULTIPLY,
    BINDING_POWER,
    BINDING_RAW,
    COMBINE_AVERAGE_THEN_LIMIT,
    COMBINE_LIMIT_THEN_AVERAGE,
    FORMULA_ADDITIVE,
    FORMULA_BINDINGS,
    FORMULA_CUSTOM,
    FORMULA_INVERT_MODES,
    FORMULA_KINDS,
    FORMULA_MULTIPLICATIVE,
    FORMULA_NONE,
    INVERT_NORMAL,
    INVERT_PROBABILISTIC,
    LIMIT_METHODS,
    Synthesizer,
)
from smanp.synthesis import (
    LIMIT_METHOD_LABELS,
    WEIGHT_EPSILON,
    normalize_selected_weights,
    rebalance_after_add,
    rebalance_after_remove,
    rebalance_after_set,
    shares_to_percents,
    solo_weights,
)

_FORMULA_LABELS = {
    FORMULA_NONE: "None (flat / additive default)",
    FORMULA_ADDITIVE: "Additive",
    FORMULA_MULTIPLICATIVE: "Multiplicative",
    FORMULA_CUSTOM: "Custom expression",
}

_BINDING_LABELS = {
    BINDING_MULTIPLY: "Multiply (score × weight)",
    BINDING_POWER: "Power (score ^ weight)",
    BINDING_RAW: "Raw (ignore host weights)",
}

_INVERT_LABELS = {
    INVERT_NORMAL: "Normal (signed / reciprocal)",
    INVERT_PROBABILISTIC: "Probabilistic (1 − score)",
}


class _Choice:
    def __init__(self, frame: QFrame, button: QRadioButton) -> None:
        self.frame = frame
        self.button = button


def _meta_for(api: DecisionAPI, syn: Synthesizer) -> str:
    vps = api.decision.view_points
    if syn.locked or not syn.view_point_ids:
        who = "All view points"
    else:
        names = [vp.name for vp in vps if vp.id in set(syn.view_point_ids)]
        who = ", ".join(names) if names else "All view points"
    combine = (
        "Average locals → limit"
        if syn.combine == COMBINE_AVERAGE_THEN_LIMIT
        else "Limit per VP → average"
    )
    limit = LIMIT_METHOD_LABELS.get(syn.limit_method, syn.limit_method)
    parts = [who, combine, limit]
    if syn.formula_kind != FORMULA_NONE:
        label = _FORMULA_LABELS.get(syn.formula_kind, syn.formula_kind)
        if syn.formula_kind == FORMULA_CUSTOM and syn.formula_expr.strip():
            parts.append(f"{label}: {syn.formula_expr.strip()}")
            bind = _BINDING_LABELS.get(syn.formula_binding, syn.formula_binding)
            parts.append(bind)
        else:
            parts.append(label)
        parts.append(_INVERT_LABELS.get(syn.formula_invert_mode, syn.formula_invert_mode))
    return " · ".join(parts)


def _delta_label(delta: int) -> tuple[str, str]:
    if delta > 0:
        return f"▲ +{delta}", "deltaUp"
    if delta < 0:
        return f"▼ {delta}", "deltaDown"
    return "—", "deltaSame"


class SynthesisPanel(QWidget):
    changed = Signal()
    goto_setup_viewpoints = Signal()
    goto_structure = Signal()
    navigated = Signal(str)

    def __init__(self, api: DecisionAPI, parent=None) -> None:
        super().__init__(parent)
        self.api = api
        self._sub = "synthesizers"
        self._selected_id: str | None = None
        self._loading = False
        self._expanded = False
        self._last_result: dict[str, Any] | None = None
        self._matrix_kind = "limit"
        self._matrix_digits = 3
        self._matrix_network_id: str | None = None
        self._matrix_table: QTableWidget | None = None
        self._matrix_hint_label: QLabel | None = None
        self._vp_slider_dragging = False
        self._last_vp_weight_commit: tuple | None = None
        self._pending_live_weights: tuple[list[str], dict[str, float]] | None = None
        # Float shares (sum≈1) for selected view points — source of truth while dragging.
        self._vp_float_shares: dict[str, float] = {}
        self._prep_session = PreparedSynthesisSession()
        self._live_score_timer = QTimer(self)
        self._live_score_timer.setSingleShot(True)
        self._live_score_timer.setInterval(33)
        self._live_score_timer.timeout.connect(self._flush_live_scores)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.subbar = QWidget()
        self.subbar.setObjectName("subbar")
        sub_lay = QHBoxLayout(self.subbar)
        sub_lay.setContentsMargins(16, 6, 16, 6)
        self._sub_buttons: dict[str, QPushButton] = {}
        for key, label in [("synthesizers", "Synthesizers"), ("compare", "Compare")]:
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

        self.synth_page = self._build_synth_page()
        self.compare_page = self._build_compare_page()
        self.stack.addWidget(self.synth_page)
        self.stack.addWidget(self.compare_page)
        self.show_sub("synthesizers")

    def show_sub(self, key: str) -> None:
        if key != self._sub:
            self.navigated.emit(key)
        self._sub = key
        for k, btn in self._sub_buttons.items():
            btn.setChecked(k == key)
        self.stack.setCurrentIndex(0 if key == "synthesizers" else 1)
        self.refresh()

    def _build_synth_page(self) -> QWidget:
        page = QWidget()
        lay = QHBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self._synth_body_lay = lay

        # List pane (fixed 260 — matches Analysis/Synthesis app layout)
        self.list_wrap = QWidget()
        self.list_wrap.setFixedWidth(260)
        self.list_wrap.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        list_lay = QVBoxLayout(self.list_wrap)
        list_lay.setContentsMargins(16, 16, 16, 16)
        kicker = QLabel("Synthesizers")
        kicker.setObjectName("paneKicker")
        list_lay.addWidget(kicker)
        self.add_btn = QPushButton("+ New")
        self.add_btn.setObjectName("primary")
        self.add_btn.clicked.connect(self._add_synthesizer)
        list_lay.addWidget(self.add_btn, alignment=Qt.AlignmentFlag.AlignLeft)

        list_scroll = QScrollArea()
        list_scroll.setWidgetResizable(True)
        list_scroll.setFrameShape(QFrame.Shape.NoFrame)
        list_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        list_scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        list_inner = QWidget()
        list_inner.setMinimumWidth(0)
        list_inner.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.list_host = QVBoxLayout(list_inner)
        self.list_host.setContentsMargins(0, 0, 0, 0)
        self.list_host.setSpacing(8)
        list_scroll.setWidget(list_inner)
        install_scroll_gutter(list_scroll)
        list_lay.addWidget(list_scroll, stretch=1)

        self.list_note = QLabel("")
        self.list_note.setObjectName("noteBox")
        self.list_note.setWordWrap(True)
        list_lay.addWidget(self.list_note)
        lay.addWidget(self.list_wrap)

        # Editor pane (stretch=1 — largest)
        self.edit_scroll = QScrollArea()
        self.edit_scroll.setWidgetResizable(True)
        self.edit_scroll.setFrameShape(QFrame.Shape.NoFrame)
        edit_inner = QWidget()
        self.edit_lay = QVBoxLayout(edit_inner)
        self.edit_lay.setContentsMargins(18, 16, 18, 24)
        self.edit_title = QLabel("Standard")
        self.edit_title.setObjectName("sheetTitle")
        self.edit_lay.addWidget(self.edit_title)
        self.edit_lead = QLabel("Definition drives the scores on the right.")
        self.edit_lead.setObjectName("sheetLead")
        self.edit_lead.setWordWrap(True)
        self.edit_lay.addWidget(self.edit_lead)

        name_label = QLabel("Name")
        name_label.setObjectName("fieldLabel")
        self.edit_lay.addWidget(name_label)
        self.name_edit = QLineEdit()
        self.name_edit.textEdited.connect(self._on_name_edited)
        self.edit_lay.addWidget(self.name_edit)

        vp_label = QLabel('<a href="#viewpoints">View Points</a>')
        vp_label.setObjectName("fieldLabel")
        enable_cross_links(vp_label, lambda _href: self.goto_setup_viewpoints.emit())
        self.edit_lay.addWidget(vp_label)
        self.vp_host = QVBoxLayout()
        self.vp_host.setSpacing(6)
        self.edit_lay.addLayout(self.vp_host)
        self.vp_hint = QLabel("")
        self.vp_hint.setObjectName("hintLabel")
        self.vp_hint.setWordWrap(True)
        self.edit_lay.addWidget(self.vp_hint)

        combine_label = QLabel("How to combine view points")
        combine_label.setObjectName("fieldLabel")
        self.edit_lay.addWidget(combine_label)
        self.combine_group = QButtonGroup(self)
        self.combine_avg = self._choice_radio(
            "Average locals, then one limit matrix",
            "Average each comparison across the selected view points, then run a single limit.",
            COMBINE_AVERAGE_THEN_LIMIT,
        )
        self.combine_lim = self._choice_radio(
            "Limit per view point, then average scores",
            "Synthesize each view point separately, then average the alternative scores.",
            COMBINE_LIMIT_THEN_AVERAGE,
        )
        self.combine_group.addButton(self.combine_avg.button)
        self.combine_group.addButton(self.combine_lim.button)
        self.edit_lay.addWidget(self.combine_avg.frame)
        self.edit_lay.addWidget(self.combine_lim.frame)
        self.combine_group.buttonClicked.connect(self._on_combine_changed)

        limit_label = QLabel("Limit matrix method")
        limit_label.setObjectName("fieldLabel")
        self.edit_lay.addWidget(limit_label)
        self.limit_combo = QComboBox()
        for mid in LIMIT_METHODS:
            self.limit_combo.addItem(LIMIT_METHOD_LABELS.get(mid, mid), mid)
        self.limit_combo.currentIndexChanged.connect(self._on_limit_changed)
        self.edit_lay.addWidget(self.limit_combo)

        self.formula_label = QLabel("v1 subnet formula")
        self.formula_label.setObjectName("fieldLabel")
        self.edit_lay.addWidget(self.formula_label)
        self.formula_kind = QComboBox()
        for kind in FORMULA_KINDS:
            self.formula_kind.addItem(_FORMULA_LABELS.get(kind, kind), kind)
        self.formula_kind.currentIndexChanged.connect(self._on_formula_kind_changed)
        self.edit_lay.addWidget(self.formula_kind)
        self.expr_label = QLabel("Custom expression")
        self.expr_label.setObjectName("fieldLabel")
        self.edit_lay.addWidget(self.expr_label)
        self.formula_expr = QLineEdit()
        self.formula_expr.setPlaceholderText("e.g. Benefits + Costs + Risks")
        self.formula_expr.editingFinished.connect(self._on_formula_expr_changed)
        self.edit_lay.addWidget(self.formula_expr)
        self.binding_label = QLabel("Weight binding")
        self.binding_label.setObjectName("fieldLabel")
        self.edit_lay.addWidget(self.binding_label)
        self.formula_binding = QComboBox()
        for binding in FORMULA_BINDINGS:
            self.formula_binding.addItem(_BINDING_LABELS.get(binding, binding), binding)
        self.formula_binding.currentIndexChanged.connect(self._on_formula_binding_changed)
        self.edit_lay.addWidget(self.formula_binding)
        self.invert_label = QLabel("Invert mode")
        self.invert_label.setObjectName("fieldLabel")
        self.edit_lay.addWidget(self.invert_label)
        self.formula_invert_mode = QComboBox()
        for mode in FORMULA_INVERT_MODES:
            self.formula_invert_mode.addItem(_INVERT_LABELS.get(mode, mode), mode)
        self.formula_invert_mode.currentIndexChanged.connect(self._on_formula_invert_mode_changed)
        self.edit_lay.addWidget(self.formula_invert_mode)
        self.structures_check = QCheckBox("Use interpreters and combiners")
        self.structures_check.setToolTip(
            "When off, node/network interpreters and combiners are ignored "
            "(useful as a Compare baseline)."
        )
        self.structures_check.toggled.connect(self._on_use_structures_toggled)
        self.edit_lay.addWidget(self.structures_check)
        self.formula_hint = QLabel("")
        self.formula_hint.setObjectName("hintLabel")
        self.formula_hint.setWordWrap(True)
        enable_cross_links(
            self.formula_hint, lambda _href: self.goto_structure.emit()
        )
        self.edit_lay.addWidget(self.formula_hint)
        self.warnings_label = QLabel("")
        self.warnings_label.setObjectName("hintLabel")
        self.warnings_label.setWordWrap(True)
        self.warnings_label.setStyleSheet("color: #b06000;")
        self.edit_lay.addWidget(self.warnings_label)

        self.remove_btn = QPushButton("Remove synthesizer")
        self.remove_btn.clicked.connect(self._remove_synthesizer)
        self.edit_lay.addWidget(self.remove_btn, alignment=Qt.AlignmentFlag.AlignLeft)
        self.edit_lay.addStretch(1)
        self.edit_scroll.setWidget(edit_inner)
        install_scroll_gutter(self.edit_scroll)
        lay.addWidget(self.edit_scroll, stretch=1)

        # Results pane: fixed width when collapsed so score/meta text changes
        # do not steal width from the middle editor (Preferred sizeHint jitter).
        self._results_collapsed_width = 320
        self.result_wrap = QWidget()
        self.result_wrap.setFixedWidth(self._results_collapsed_width)
        self.result_wrap.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        result_lay = QVBoxLayout(self.result_wrap)
        result_lay.setContentsMargins(18, 16, 18, 24)

        head = QHBoxLayout()
        head_text = QVBoxLayout()
        rk = QLabel("Results")
        rk.setObjectName("paneKicker")
        head_text.addWidget(rk)
        self.result_title = QLabel("Alternative scores")
        self.result_title.setObjectName("sheetTitle")
        head_text.addWidget(self.result_title)
        self.result_meta = QLabel("")
        self.result_meta.setObjectName("sheetLead")
        self.result_meta.setWordWrap(True)
        self.result_meta.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        head_text.addWidget(self.result_meta)
        head.addLayout(head_text, stretch=1)
        self.expand_btn = QPushButton("Expand")
        self.expand_btn.clicked.connect(self._toggle_expand)
        head.addWidget(self.expand_btn, alignment=Qt.AlignmentFlag.AlignTop)
        result_lay.addLayout(head)

        self.result_scroll = QScrollArea()
        self.result_scroll.setWidgetResizable(True)
        self.result_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.result_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        result_inner = QWidget()
        self.score_host = QVBoxLayout(result_inner)
        self.score_host.setContentsMargins(0, 0, 0, 0)
        self.score_host.setSpacing(0)
        self.result_scroll.setWidget(result_inner)
        install_scroll_gutter(self.result_scroll)
        result_lay.addWidget(self.result_scroll, stretch=1)
        lay.addWidget(self.result_wrap)

        esc = QShortcut(QKeySequence(Qt.Key.Key_Escape), page)
        esc.activated.connect(self._on_escape)
        return page

    def _choice_radio(self, title: str, hint: str, value: str) -> _Choice:
        frame = QFrame()
        frame.setObjectName("choiceCard")
        lay = QHBoxLayout(frame)
        lay.setContentsMargins(10, 10, 12, 10)
        radio = QRadioButton()
        radio.setProperty("combine", value)
        body = QVBoxLayout()
        strong = QLabel(title)
        strong.setStyleSheet("font-weight: 700;")
        strong.setWordWrap(True)
        span = QLabel(hint)
        span.setObjectName("hintLabel")
        span.setWordWrap(True)
        body.addWidget(strong)
        body.addWidget(span)
        lay.addWidget(radio, alignment=Qt.AlignmentFlag.AlignTop)
        lay.addLayout(body, stretch=1)
        return _Choice(frame, radio)

    def _build_compare_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(18, 16, 18, 24)

        title = QLabel("Compare synthesizers")
        title.setObjectName("sheetTitle")
        lay.addWidget(title)
        lead = QLabel("Side-by-side alternative outcomes. Rank deltas are relative to Standard.")
        lead.setObjectName("sheetLead")
        lead.setWordWrap(True)
        lay.addWidget(lead)

        toolbar = QHBoxLayout()
        mode_box = QVBoxLayout()
        mode_label = QLabel("Show")
        mode_label.setObjectName("fieldLabel")
        mode_box.addWidget(mode_label)
        self.compare_mode = QComboBox()
        self.compare_mode.addItem("Scores", "scores")
        self.compare_mode.addItem("Ranks", "ranks")
        self.compare_mode.addItem("Top X", "top")
        self.compare_mode.currentIndexChanged.connect(self._refresh_compare)
        mode_box.addWidget(self.compare_mode)
        toolbar.addLayout(mode_box)

        top_box = QVBoxLayout()
        top_label = QLabel("Top N")
        top_label.setObjectName("fieldLabel")
        top_box.addWidget(top_label)
        self.top_spin = QSpinBox()
        self.top_spin.setRange(1, 50)
        self.top_spin.setValue(2)
        self.top_spin.valueChanged.connect(self._refresh_compare)
        top_box.addWidget(self.top_spin)
        toolbar.addLayout(top_box)
        toolbar.addStretch(1)
        lay.addLayout(toolbar)

        self.compare_scroll = QScrollArea()
        self.compare_scroll.setWidgetResizable(True)
        self.compare_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.compare_inner = QWidget()
        self.compare_host = QHBoxLayout(self.compare_inner)
        self.compare_host.setSpacing(12)
        self.compare_host.setContentsMargins(0, 8, 0, 0)
        self.compare_scroll.setWidget(self.compare_inner)
        install_scroll_gutter(self.compare_scroll)
        lay.addWidget(self.compare_scroll, stretch=1)
        return page

    def refresh(self) -> None:
        self._invalidate_prep_session()
        self.api.decision.ensure_standard_synthesizer()
        synths = self.api.list_synthesizers()
        if not synths:
            return
        previous = self._selected_id
        if self._selected_id is None or not any(s.id == self._selected_id for s in synths):
            self._selected_id = synths[0].id
        if self._selected_id != previous:
            self._expanded = False
            self._apply_expand_layout()
        if self._sub == "compare":
            self._refresh_compare()
        else:
            self._refresh_list()
            self._refresh_editor()
            self._refresh_results()

    def _invalidate_prep_session(self) -> None:
        self._prep_session.clear()

    def _clear_layout(self, layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                # takeAt leaves the widget parented and visible until deleteLater
                # runs, so the collapsed score hint can paint over the matrices.
                w.hide()
                w.setParent(None)
                w.deleteLater()
            child = item.layout()
            if child is not None:
                self._clear_layout(child)

    def _refresh_list(self) -> None:
        mode = self.api.decision.subnetwork_mode
        if mode == "v1":
            hosts = self.api.v1_hosts_in_network(self.api.decision.root.id)
            names = ", ".join(h.name for h in hosts) if hosts else "(none yet)"
            self.list_note.setText(
                f"v1 mode: leaf subnetworks synthesize first, then combine with the "
                f"synthesizer formula. Root hosts: {names}."
            )
        elif self.api.decision.root.output:
            self.list_note.setText(
                "v2 mode: each control combines child priorities after view point aggregation. "
                "Edit the synthesizer’s output node in Structure."
            )
        else:
            self.list_note.setText(
                "v2 mode: root network limit matrix. Formula fields are ignored."
            )
        self._clear_layout(self.list_host)
        for syn in self.api.list_synthesizers():
            btn = QPushButton()
            btn.setObjectName("synthCard")
            btn.setCheckable(True)
            btn.setChecked(syn.id == self._selected_id)
            # Ignored width: long meta text must not widen the card past the list.
            # Analysis cards sit in a fixed column and already shrink this way.
            btn.setMinimumWidth(0)
            btn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            badge = "  · Default" if syn.locked else ""
            btn.setText(f"{syn.name}{badge}\n{_meta_for(self.api, syn)}")
            btn.setStyleSheet("text-align: left;")
            btn.clicked.connect(lambda _=False, sid=syn.id: self._select(sid))
            self.list_host.addWidget(btn)
        self.list_host.addStretch(1)

    def _select(self, syn_id: str) -> None:
        if syn_id != self._selected_id:
            self._expanded = False
            self._matrix_network_id = None
            self._apply_expand_layout()
            self._invalidate_prep_session()
        self._selected_id = syn_id
        self._refresh_list()
        self._refresh_editor()
        self._refresh_results()

    def _selected(self) -> Synthesizer | None:
        if self._selected_id is None:
            return None
        try:
            return self.api.decision.synthesizer(self._selected_id)
        except KeyError:
            return None

    def _refresh_editor(self) -> None:
        syn = self._selected()
        if syn is None:
            return
        self._loading = True
        self.edit_title.setText(syn.name)
        self.name_edit.setText(syn.name)
        # Name stays fixed on Standard; other fields invite a fork-on-change.
        self.name_edit.setReadOnly(syn.locked)
        self.remove_btn.setVisible(not syn.locked)
        self.edit_lead.setText(
            "Standard is fixed. Changing a setting below can create a new synthesizer."
            if syn.locked
            else "Definition drives the scores on the right."
        )
        self.vp_hint.setText(
            "Standard always includes every view point. Weights sum to 100%; "
            "moving one slider rebalances the others. Unchecking or Only can create a copy."
            if syn.locked
            else "Selected view points’ weights sum to 100%. Slide one to rebalance the rest; "
            "Only keeps a single view point. Newly checked view points start at 0%."
        )

        self._clear_layout(self.vp_host)
        selected_vps = set(syn.view_point_ids)
        all_vps = list(self.api.decision.view_points)
        checked_ids = [
            vp.id
            for vp in all_vps
            if syn.locked or (not syn.view_point_ids) or (vp.id in selected_vps)
        ]
        # Stored weights are 0–100 floats; normalize_selected_weights renormalizes.
        shares = normalize_selected_weights(syn.view_point_weights or {}, checked_ids)
        self._vp_float_shares = dict(shares)
        percents = shares_to_percents(shares, checked_ids)
        sole = len(checked_ids) == 1
        for vp in all_vps:
            row = QWidget()
            row_lay = QHBoxLayout(row)
            row_lay.setContentsMargins(0, 0, 0, 0)
            row_lay.setSpacing(8)
            cb = QCheckBox(vp.name)
            checked = vp.id in checked_ids
            cb.setChecked(checked)
            cb.setEnabled(not (checked and sole))
            cb.setProperty("vp_id", vp.id)
            cb.stateChanged.connect(lambda _state, vp_id=vp.id: self._on_vp_toggled(vp_id))
            row_lay.addWidget(cb, stretch=1)
            only_btn = QToolButton()
            only_btn.setText("Only")
            only_btn.setObjectName("linkButton")
            only_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            only_btn.setToolTip("Keep only this view point (common filter “Only” control)")
            only_btn.setEnabled(not (checked and sole))
            only_btn.setProperty("vp_id", vp.id)
            only_btn.clicked.connect(lambda _=False, vp_id=vp.id: self._on_vp_only(vp_id))
            row_lay.addWidget(only_btn)
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(0, 100)
            pct = percents.get(vp.id, 0) if checked else 0
            slider.setValue(pct)
            slider.setEnabled(checked and not sole)
            slider.setProperty("vp_id", vp.id)
            slider.setMinimumWidth(100)
            # Drag: local rebalance only. Commit on release (or when not mouse-dragging).
            slider.valueChanged.connect(
                lambda _v, vp_id=vp.id: self._on_vp_weight_dragged(vp_id)
            )
            slider.sliderReleased.connect(
                lambda vp_id=vp.id: self._on_vp_weight_committed(vp_id)
            )
            row_lay.addWidget(slider)
            weight_lbl = QLabel(f"{pct}%")
            weight_lbl.setMinimumWidth(36)
            weight_lbl.setObjectName("hintLabel")
            weight_lbl.setProperty("vp_id", vp.id)
            row_lay.addWidget(weight_lbl)
            self.vp_host.addWidget(row)

        self.combine_avg.button.setChecked(syn.combine == COMBINE_AVERAGE_THEN_LIMIT)
        self.combine_lim.button.setChecked(syn.combine == COMBINE_LIMIT_THEN_AVERAGE)
        self.combine_avg.frame.setProperty("selected", syn.combine == COMBINE_AVERAGE_THEN_LIMIT)
        self.combine_lim.frame.setProperty("selected", syn.combine == COMBINE_LIMIT_THEN_AVERAGE)
        self.combine_avg.frame.style().unpolish(self.combine_avg.frame)
        self.combine_avg.frame.style().polish(self.combine_avg.frame)
        self.combine_lim.frame.style().unpolish(self.combine_lim.frame)
        self.combine_lim.frame.style().polish(self.combine_lim.frame)

        idx = self.limit_combo.findData(syn.limit_method)
        if idx >= 0:
            self.limit_combo.setCurrentIndex(idx)

        v1 = self.api.decision.subnetwork_mode == "v1"
        self.formula_label.setEnabled(v1 and not syn.locked)
        self.formula_kind.setEnabled(v1 and not syn.locked)
        fidx = self.formula_kind.findData(syn.formula_kind)
        if fidx < 0:
            fidx = self.formula_kind.findData(FORMULA_NONE)
        if fidx >= 0:
            self.formula_kind.setCurrentIndex(fidx)
        self.formula_expr.setText(syn.formula_expr)
        custom = syn.formula_kind == FORMULA_CUSTOM
        # Expression + binding only for custom; invert mode for additive/multiplicative/custom.
        self.expr_label.setVisible(custom)
        self.formula_expr.setVisible(custom)
        self.formula_expr.setEnabled(v1 and (not syn.locked) and custom)
        self.binding_label.setVisible(custom)
        self.formula_binding.setVisible(custom)
        bidx = self.formula_binding.findData(syn.formula_binding or BINDING_MULTIPLY)
        if bidx < 0:
            bidx = self.formula_binding.findData(BINDING_MULTIPLY)
        if bidx >= 0:
            self.formula_binding.setCurrentIndex(bidx)
        self.formula_binding.setEnabled(v1 and (not syn.locked) and custom)
        show_invert = (
            v1
            and (not syn.locked)
            and syn.formula_kind in (FORMULA_ADDITIVE, FORMULA_MULTIPLICATIVE, FORMULA_CUSTOM)
        )
        self.invert_label.setVisible(show_invert)
        self.formula_invert_mode.setVisible(show_invert)
        iidx = self.formula_invert_mode.findData(syn.formula_invert_mode or INVERT_NORMAL)
        if iidx < 0:
            iidx = self.formula_invert_mode.findData(INVERT_NORMAL)
        if iidx >= 0:
            self.formula_invert_mode.setCurrentIndex(iidx)
        self.formula_invert_mode.setEnabled(show_invert)
        # Show binding/invert defaults for v2 when any node is inverted or has a combiner.
        has_structures = False
        for net in self.api.decision.networks.values():
            if net.interpreter.strip():
                has_structures = True
                break
            for cluster in net.clusters:
                for node in cluster.nodes:
                    if node.is_inverted or node.combiner != "trivial" or node.interpreter.strip():
                        has_structures = True
                        break
                if has_structures:
                    break
            if has_structures:
                break
        if not v1 and has_structures and not syn.locked:
            self.invert_label.setVisible(True)
            self.formula_invert_mode.setVisible(True)
            self.formula_invert_mode.setEnabled(True)
            self.binding_label.setVisible(True)
            self.formula_binding.setVisible(True)
            self.formula_binding.setEnabled(True)
        self.structures_check.blockSignals(True)
        self.structures_check.setChecked(bool(syn.use_structures))
        self.structures_check.setEnabled(not syn.locked)
        self.structures_check.blockSignals(False)
        hosts = self.api.v1_hosts_in_network(self.api.decision.root.id)
        host_names = ", ".join(h.name for h in hosts) if hosts else "none yet"
        structure = '<a href="#structure">Structure</a>'
        if not v1:
            self.formula_hint.setText(
                f"Switch {structure} to v1 mode to use subnet formulas."
            )
        elif syn.locked:
            self.formula_hint.setText(
                "Standard has no formula. With v1 hosts it uses additive "
                f"(Σ bound hosts; red {structure} badges are inverted). "
                f"Hosts: {host_names}."
            )
        elif syn.formula_kind == FORMULA_NONE:
            self.formula_hint.setText(
                "None: root limit when there are no hosts; with hosts, additive "
                f"(Σ bound values). Mark cost/risk subnets inverted (red) in {structure}. "
                f"Hosts: {host_names}."
            )
        elif syn.formula_kind == FORMULA_ADDITIVE:
            self.formula_hint.setText(
                "Additive: Σ bound host values (multiply binding). "
                "Inverted hosts use −score×w or (1−score)×w per invert mode. "
                f"Hosts: {host_names}."
            )
        elif syn.formula_kind == FORMULA_MULTIPLICATIVE:
            self.formula_hint.setText(
                "Multiplicative: Π bound host values (power binding). "
                "Inverted hosts use (1/score)^w or (1−score)^w per invert mode. "
                f"Hosts: {host_names}."
            )
        else:
            self.formula_hint.setText(
                "Custom: identifiers are host names after invert+binding. "
                "Prefer Benefits + Costs + Risks with Costs/Risks marked inverted (red). "
                f"Hosts: {host_names}."
            )
        self._loading = False

    def _apply_expand_layout(self) -> None:
        self.edit_scroll.setVisible(not self._expanded)
        if self._expanded:
            self.result_wrap.setMinimumWidth(280)
            self.result_wrap.setMaximumWidth(16777215)
            self.result_wrap.setSizePolicy(
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
            )
            self._synth_body_lay.setStretchFactor(self.result_wrap, 1)
            self.expand_btn.setText("Collapse")
            self.result_title.setText("Scores + matrices")
        else:
            self.result_wrap.setFixedWidth(self._results_collapsed_width)
            self.result_wrap.setSizePolicy(
                QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding
            )
            self._synth_body_lay.setStretchFactor(self.result_wrap, 0)
            self.expand_btn.setText("Expand")
            self.result_title.setText("Alternative scores")

    def _toggle_expand(self) -> None:
        if self._last_result is None:
            return
        self._expanded = not self._expanded
        self._apply_expand_layout()
        self._paint_cached_results()

    def _on_escape(self) -> None:
        if self._expanded:
            self._expanded = False
            self._apply_expand_layout()
            self._paint_cached_results()

    def _score_list_widget(self, ranks: list[dict[str, Any]]) -> QWidget:
        wrap = QWidget()
        wrap.setObjectName("scoreListRoot")
        # Hug content height so the score list stays compact above the matrix.
        wrap.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        chips = QHBoxLayout()
        pri = QLabel("Limit priorities")
        pri.setObjectName("priorityChip")
        chips.addWidget(pri)
        chips.addStretch(1)
        lay.addLayout(chips)
        max_score = max((r["score"] for r in ranks), default=1.0) or 1.0
        for row in ranks:
            item = QWidget()
            item.setObjectName("scoreRow")
            item.setProperty("alt_name", row["name"])
            item.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
            grid = QVBoxLayout(item)
            grid.setContentsMargins(0, 8, 0, 8)
            top = QHBoxLayout()
            rank = QLabel(str(row["rank"]))
            rank.setObjectName("rankBadge")
            rank.setProperty("role", "rank")
            rank.setAlignment(Qt.AlignmentFlag.AlignCenter)
            top.addWidget(rank)
            name = QLabel(row["name"])
            name.setProperty("role", "name")
            name.setStyleSheet("font-weight: 650;")
            top.addWidget(name, stretch=1)
            val = QLabel(f"{row['score']:.2f}")
            val.setProperty("role", "score")
            val.setStyleSheet("font-weight: 700;")
            top.addWidget(val)
            grid.addLayout(top)
            track = QFrame()
            track.setObjectName("scoreBarTrack")
            track_lay = QHBoxLayout(track)
            track_lay.setContentsMargins(0, 0, 0, 0)
            track_lay.setSpacing(0)
            fill = QFrame()
            fill.setObjectName("scoreBarFill")
            fill.setProperty("role", "fill")
            pct = max(0.0, min(1.0, row["score"] / max_score))
            fill.setMinimumWidth(1)
            track_lay.addWidget(fill, stretch=max(1, int(pct * 1000)))
            track_lay.addStretch(max(1, int((1 - pct) * 1000)))
            grid.addWidget(track)
            line = QFrame()
            line.setObjectName("synthDivider")
            line.setFrameShape(QFrame.Shape.HLine)
            grid.addWidget(line)
            lay.addWidget(item)
        return wrap

    def _patch_score_list(self, ranks: list[dict[str, Any]]) -> bool:
        """Update rank/score/bar widgets in place. Returns False if structure mismatches."""
        root = self.findChild(QWidget, "scoreListRoot")
        if root is None:
            return False
        lay = root.layout()
        if lay is None:
            return False
        rows_by_name: dict[str, QWidget] = {}
        for i in range(lay.count()):
            w = lay.itemAt(i).widget()
            if w is None or w.objectName() != "scoreRow":
                continue
            name = str(w.property("alt_name") or "")
            if name:
                rows_by_name[name] = w
        names = [str(r["name"]) for r in ranks]
        if set(names) != set(rows_by_name):
            return False
        max_score = max((r["score"] for r in ranks), default=1.0) or 1.0
        # Reorder rows to match new ranks, then patch values.
        for idx, row in enumerate(ranks):
            item = rows_by_name[str(row["name"])]
            # Layout index 0 is the chip header; score rows start at 1.
            target = idx + 1
            current = lay.indexOf(item)
            if current >= 0 and current != target:
                lay.removeWidget(item)
                lay.insertWidget(target, item)
            rank_lbl = score_lbl = None
            fill = None
            track_lay = None
            for child in item.findChildren(QLabel):
                role = child.property("role")
                if role == "rank":
                    rank_lbl = child
                elif role == "score":
                    score_lbl = child
            for child in item.findChildren(QFrame):
                if child.property("role") == "fill":
                    fill = child
                    track_lay = child.parentWidget().layout() if child.parentWidget() else None
                    break
            if rank_lbl is not None:
                rank_lbl.setText(str(row["rank"]))
            if score_lbl is not None:
                score_lbl.setText(f"{row['score']:.2f}")
            if fill is not None and track_lay is not None:
                pct = max(0.0, min(1.0, float(row["score"]) / max_score))
                track_lay.setStretch(0, max(1, int(pct * 1000)))
                track_lay.setStretch(1, max(1, int((1 - pct) * 1000)))
        return True

    def _live_update_scores(self, selected: list[str], shares: dict[str, float]) -> None:
        """Preview synthesis and patch the score list without rebuilding the editor."""
        syn = self._selected()
        if syn is None or not selected:
            return
        weights = self._weights_for_storage(shares)
        try:
            result = self.api.synthesize_preview(
                syn.id,
                view_point_ids=selected,
                view_point_weights=weights,
                include_networks=False,
                session=self._prep_session,
            )
        except Exception:
            return
        ranks = result.get("ranks") or []
        if not self._patch_score_list(ranks):
            # First paint or structure changed — rebuild results body only.
            self._invalidate_prep_session()
            self._refresh_results()
            return
        # Keep prior networks (if any) so expanded matrices do not flicker mid-drag.
        if self._last_result and self._last_result.get("networks"):
            result = {**result, "networks": self._last_result["networks"]}
        self._last_result = result
        self.result_meta.setText(_meta_for(self.api, syn))

    def _schedule_live_scores(self, selected: list[str], shares: dict[str, float]) -> None:
        self._pending_live_weights = (list(selected), dict(shares))
        if not self._live_score_timer.isActive():
            self._live_score_timer.start()

    def _flush_live_scores(self) -> None:
        pending = self._pending_live_weights
        self._pending_live_weights = None
        if not pending:
            return
        selected, shares = pending
        self._live_update_scores(selected, shares)

    def _matrix_heat(self, value: float, peak: float) -> QColor:
        from smanp.ui.theme import qcolor

        if value <= 0 or peak <= 0:
            return qcolor("surface_2")
        t = min(1.0, float(value) / peak)
        alpha = int(20 + t * 110)
        base = qcolor("accent")
        return QColor(base.red(), base.green(), base.blue(), alpha)

    def _current_network_pack(self) -> dict[str, Any] | None:
        if not self._last_result:
            return None
        nets = self._last_result.get("networks") or []
        if not nets:
            return None
        nid = self._matrix_network_id
        if nid:
            for pack in nets:
                if pack.get("network_id") == nid:
                    return pack
        self._matrix_network_id = nets[0].get("network_id")
        return nets[0]

    def _fill_matrix_table(self, table: QTableWidget, pack: dict[str, Any]) -> None:
        """Write the selected cached matrix into ``table`` without rebuilding synthesis."""
        labels = list(pack.get("labels") or [])
        data = pack.get(self._matrix_kind) or []
        n = len(labels)
        # ResizeToContents on a visible table relayouts after every cell write.
        table.setUpdatesEnabled(False)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        if table.rowCount() != n or table.columnCount() != n:
            table.clear()
            table.setRowCount(n)
            table.setColumnCount(n)
        table.setHorizontalHeaderLabels(labels)
        table.setVerticalHeaderLabels(labels)
        peak = 0.0
        for row in data:
            for v in row:
                peak = max(peak, float(v))
        digits = self._matrix_digits
        for i in range(n):
            row = data[i] if i < len(data) else []
            for j in range(n):
                raw = float(row[j]) if j < len(row) else 0.0
                text = "·" if raw == 0.0 else f"{raw:.{digits}f}"
                item = table.item(i, j)
                if item is None:
                    item = QTableWidgetItem()
                    item.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                    )
                    table.setItem(i, j, item)
                item.setText(text)
                item.setBackground(QBrush(self._matrix_heat(raw, peak)))
                item.setToolTip(f"{labels[i]} ← {labels[j]}: {raw}")
        table.resizeColumnsToContents()
        table.resizeRowsToContents()
        table.setMinimumHeight(min(420, 48 + n * 28))
        table.setUpdatesEnabled(True)

    def _build_matrix_table(self, pack: dict[str, Any]) -> QTableWidget:
        table = QTableWidget(0, 0)
        table.setObjectName("synthMatrix")
        # Qt stylesheets ignore CSS font-variant-numeric; set tabular figures here
        # so matrix columns keep a constant digit width.
        matrix_font = QFont(table.font())
        matrix_font.setFeature(QFont.Tag("tnum"), 1)
        table.setFont(matrix_font)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self._fill_matrix_table(table, pack)
        self._matrix_table = table
        return table

    def _reload_matrix_view(self) -> None:
        """Show another cached matrix. Synthesis already produced all three."""
        if not self._expanded or self._matrix_table is None:
            self._paint_cached_results()
            return
        if self._matrix_hint_label is not None:
            self._matrix_hint_label.setText(self._matrix_hint_text())
        pack = self._current_network_pack()
        if pack is not None:
            self._fill_matrix_table(self._matrix_table, pack)

    def _matrix_hint_text(self) -> str:
        if self._matrix_kind == "limit":
            return (
                "Limit matrix · long-run priorities. Alternative scores come from "
                "the Alternatives block (group-average locals path)."
            )
        if self._matrix_kind == "scaled":
            return "Scaled supermatrix · unscaled blocks × cluster weights."
        return "Unscaled · local priorities in destination blocks; · = no link."

    def _build_expand_panel(self) -> QWidget:
        wrap = QWidget()
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(8)

        toolbar = QHBoxLayout()
        seg = QFrame()
        seg.setObjectName("viewToggleWrap")
        seg_lay = QHBoxLayout(seg)
        seg_lay.setContentsMargins(2, 2, 2, 2)
        seg_lay.setSpacing(0)
        self.matrix_kind_group = QButtonGroup(wrap)
        self.matrix_kind_group.setExclusive(True)
        for key, label in (
            ("limit", "Limit matrix"),
            ("scaled", "Scaled"),
            ("unscaled", "Unscaled"),
        ):
            btn = QPushButton(label)
            btn.setObjectName("modeToggle")
            btn.setCheckable(True)
            btn.setChecked(key == self._matrix_kind)
            btn.setProperty("matrix_kind", key)
            # Checked toggles use a heavier weight; size for that label so
            # "Limit matrix" is not clipped on the left and right.
            checked_font = QFont(btn.font())
            checked_font.setWeight(QFont.Weight.DemiBold)
            btn.setMinimumWidth(QFontMetrics(checked_font).horizontalAdvance(label) + 32)
            self.matrix_kind_group.addButton(btn)
            seg_lay.addWidget(btn)
        self.matrix_kind_group.buttonClicked.connect(self._on_matrix_kind_clicked)
        toolbar.addWidget(seg)

        net_lab = QLabel("Network")
        net_lab.setObjectName("fieldLabel")
        toolbar.addWidget(net_lab)
        self.matrix_net_combo = QComboBox()
        nets = self._last_result.get("networks") or []
        for pack in nets:
            name = pack.get("network_name") or pack.get("network_id")
            self.matrix_net_combo.addItem(str(name), pack.get("network_id"))
        if self._matrix_network_id:
            nix = self.matrix_net_combo.findData(self._matrix_network_id)
            if nix >= 0:
                self.matrix_net_combo.setCurrentIndex(nix)
            elif nets:
                self._matrix_network_id = nets[0].get("network_id")
        elif nets:
            self._matrix_network_id = nets[0].get("network_id")
        self.matrix_net_combo.currentIndexChanged.connect(self._on_matrix_net_changed)
        toolbar.addWidget(self.matrix_net_combo)

        dig_lab = QLabel("Digits")
        dig_lab.setObjectName("fieldLabel")
        toolbar.addWidget(dig_lab)
        self.matrix_digits_combo = QComboBox()
        for d in (2, 3, 4):
            self.matrix_digits_combo.addItem(str(d), d)
        idx = self.matrix_digits_combo.findData(self._matrix_digits)
        self.matrix_digits_combo.setCurrentIndex(max(0, idx))
        self.matrix_digits_combo.currentIndexChanged.connect(self._on_matrix_digits_changed)
        toolbar.addWidget(self.matrix_digits_combo)

        copy_btn = QPushButton("Copy CSV")
        copy_btn.clicked.connect(self._copy_matrix_csv)
        toolbar.addWidget(copy_btn)
        toolbar.addStretch(1)
        lay.addLayout(toolbar)

        hint = QLabel(self._matrix_hint_text())
        hint.setObjectName("hintLabel")
        hint.setWordWrap(True)
        self._matrix_hint_label = hint
        lay.addWidget(hint)

        pack = self._current_network_pack()
        if pack is None:
            lay.addWidget(QLabel("No matrix data."))
        else:
            lay.addWidget(self._build_matrix_table(pack), stretch=1)
        return wrap

    def _on_matrix_kind_clicked(self, btn: QPushButton) -> None:
        kind = btn.property("matrix_kind")
        if kind in ("limit", "scaled", "unscaled"):
            self._matrix_kind = str(kind)
            self._reload_matrix_view()

    def _on_matrix_net_changed(self, _index: int) -> None:
        nid = self.matrix_net_combo.currentData()
        if nid and nid != self._matrix_network_id:
            self._matrix_network_id = str(nid)
            self._reload_matrix_view()

    def _on_matrix_digits_changed(self, _index: int) -> None:
        data = self.matrix_digits_combo.currentData()
        if data is not None:
            self._matrix_digits = int(data)
            self._reload_matrix_view()

    def _copy_matrix_csv(self) -> None:
        pack = self._current_network_pack()
        if pack is None:
            return
        labels = list(pack.get("labels") or [])
        data = pack.get(self._matrix_kind) or []
        lines = ["," + ",".join(labels)]
        for i, lab in enumerate(labels):
            row = data[i] if i < len(data) else []
            cells = [
                f"{float(row[j]):.{self._matrix_digits}f}" if j < len(row) else "0"
                for j in range(len(labels))
            ]
            lines.append(lab + "," + ",".join(cells))
        QApplication.clipboard().setText("\n".join(lines))

    def _refresh_results(self) -> None:
        syn = self._selected()
        if syn is None:
            self._last_result = None
            self.expand_btn.setEnabled(False)
            self._paint_cached_results()
            return
        self._computing_results = True
        try:
            # All three display matrices are produced together with the scores.
            result = self.api.synthesize(
                syn.id,
                include_networks=True,
                session=self._prep_session,
            )
        except Exception as exc:  # noqa: BLE001
            self._last_result = None
            self.expand_btn.setEnabled(False)
            self._clear_layout(self.score_host)
            err = QLabel(f"Could not synthesize: {exc}")
            err.setObjectName("hintLabel")
            err.setWordWrap(True)
            self.score_host.addWidget(err)
            return
        finally:
            self._computing_results = False
        self._last_result = result
        self.expand_btn.setEnabled(True)
        self._paint_cached_results()

    def _paint_cached_results(self) -> None:
        """Rebuild the results pane from the last synthesis, without recalculating."""
        self._matrix_table = None
        self._matrix_hint_label = None
        self._clear_layout(self.score_host)
        syn = self._selected()
        result = self._last_result
        if syn is None or result is None:
            return
        if self._expanded and not result.get("networks"):
            # A scores-only preview can drop the matrices; compute them once.
            if not getattr(self, "_computing_results", False):
                self._refresh_results()
            return
        self.result_meta.setText(_meta_for(self.api, syn))
        warns = result.get("warnings") or []
        if hasattr(self, "warnings_label"):
            self.warnings_label.setText("\n".join(warns) if warns else "")
            self.warnings_label.setVisible(bool(warns))
        self._apply_expand_layout()

        ranks = result.get("ranks") or []
        if self._expanded:
            stack = QWidget()
            stack_lay = QVBoxLayout(stack)
            stack_lay.setContentsMargins(0, 0, 0, 0)
            stack_lay.setSpacing(16)
            scores = self._score_list_widget(ranks)
            stack_lay.addWidget(scores)
            stack_lay.addWidget(self._build_expand_panel(), stretch=1)
            self.score_host.addWidget(stack, stretch=1)
        else:
            self.score_host.addWidget(self._score_list_widget(ranks))
            matrix_title = QLabel("Supermatrices")
            matrix_title.setObjectName("sheetTitle")
            self.score_host.addWidget(matrix_title)
            hint = QLabel(
                "Click Expand to view the unscaled supermatrix, "
                "scaled supermatrix, and limit matrix."
            )
            hint.setObjectName("hintLabel")
            hint.setWordWrap(True)
            self.score_host.addWidget(hint)
            self.score_host.addStretch(1)

    def _refresh_compare(self) -> None:
        if self._loading:
            return
        self._clear_layout(self.compare_host)
        mode = self.compare_mode.currentData()
        top_n = self.top_spin.value()
        self.top_spin.setEnabled(mode == "top")
        try:
            compared = self.api.compare_synthesizers(mode=mode, top_n=top_n)
        except Exception as exc:  # noqa: BLE001
            err = QLabel(f"Could not compare: {exc}")
            err.setWordWrap(True)
            self.compare_host.addWidget(err)
            return
        for col in compared["columns"]:
            frame = QFrame()
            frame.setObjectName("compareCol")
            col_lay = QVBoxLayout(frame)
            col_lay.setContentsMargins(12, 12, 12, 12)
            h = QLabel(col["synthesizer_name"])
            h.setStyleSheet("font-weight: 700; font-size: 15px;")
            col_lay.addWidget(h)
            meta = QLabel(
                LIMIT_METHOD_LABELS.get(col["limit_method"], col["limit_method"])
            )
            meta.setObjectName("hintLabel")
            col_lay.addWidget(meta)
            for row in col["rows"]:
                line = QHBoxLayout()
                if mode == "ranks":
                    left = QLabel(f"{row['rank']}. {row['name']}")
                elif mode == "top":
                    left = QLabel(f"{row['rank']}. {row['name']}  {row['score']:.2f}")
                else:
                    left = QLabel(f"{row['name']}  {row['score']:.2f}")
                left.setStyleSheet("font-weight: 650;")
                line.addWidget(left, stretch=1)
                text, obj = _delta_label(int(row["delta_rank"]))
                delta = QLabel(text)
                delta.setObjectName(obj)
                line.addWidget(delta)
                col_lay.addLayout(line)
            col_lay.addStretch(1)
            self.compare_host.addWidget(frame)
        self.compare_host.addStretch(1)

    def _unique_synthesizer_name(self, base: str = "Synthesizer") -> str:
        name = base
        n = 2
        while self.api.decision.synthesizer_by_name(name) is not None:
            name = f"{base} {n}"
            n += 1
        return name

    def _add_synthesizer(self) -> None:
        syn = self.api.add_synthesizer(self._unique_synthesizer_name())
        self._selected_id = syn.id
        self.changed.emit()
        self.refresh()

    def _remove_synthesizer(self) -> None:
        syn = self._selected()
        if syn is None or syn.locked:
            return
        ans = QMessageBox.question(
            self,
            "Remove synthesizer",
            f"Remove “{syn.name}”?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        self.api.remove_synthesizer(syn.id)
        self._selected_id = None
        self.changed.emit()
        self.refresh()

    def _confirm_fork_standard(self) -> bool:
        ans = QMessageBox.question(
            self,
            "Create new synthesizer?",
            "Standard cannot be edited.\n\nCreate a new synthesizer with this change?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        return ans == QMessageBox.StandardButton.Yes

    def _fork_from_standard(
        self,
        *,
        view_point_ids: list[str] | None = None,
        view_point_weights: dict[str, float] | None = None,
        combine: str | None = None,
        limit_method: str | None = None,
        formula_kind: str | None = None,
        formula_expr: str | None = None,
        formula_binding: str | None = None,
        formula_invert_mode: str | None = None,
        name: str | None = None,
    ) -> Synthesizer | None:
        syn = self._selected()
        if syn is None or not syn.locked:
            return None
        if not self._confirm_fork_standard():
            self._refresh_editor()
            return None
        new = self.api.add_synthesizer(
            name or self._unique_synthesizer_name(),
            view_point_ids=view_point_ids if view_point_ids is not None else list(syn.view_point_ids),
            view_point_weights=(
                view_point_weights
                if view_point_weights is not None
                else dict(syn.view_point_weights)
            ),
            combine=combine or syn.combine,
            limit_method=limit_method or syn.limit_method,
            formula_kind=formula_kind if formula_kind is not None else syn.formula_kind,
            formula_expr=formula_expr if formula_expr is not None else syn.formula_expr,
            formula_binding=(
                formula_binding if formula_binding is not None else syn.formula_binding
            ),
            formula_invert_mode=(
                formula_invert_mode
                if formula_invert_mode is not None
                else syn.formula_invert_mode
            ),
        )
        self._selected_id = new.id
        self.changed.emit()
        self.refresh()
        return new

    def _on_formula_kind_changed(self) -> None:
        if self._loading:
            return
        syn = self._selected()
        if syn is None:
            return
        kind = str(self.formula_kind.currentData() or FORMULA_NONE)
        if kind == syn.formula_kind:
            return
        if syn.locked:
            self._fork_from_standard(formula_kind=kind)
            return
        self.api.update_synthesizer(syn.id, formula_kind=kind)
        self.changed.emit()
        self._refresh_editor()
        self._refresh_list()
        self._refresh_results()

    def _on_formula_expr_changed(self) -> None:
        if self._loading:
            return
        syn = self._selected()
        if syn is None or syn.locked:
            return
        expr = self.formula_expr.text()
        if expr == syn.formula_expr:
            return
        self.api.update_synthesizer(syn.id, formula_expr=expr)
        self.changed.emit()
        self._refresh_list()
        self._refresh_results()

    def _on_formula_binding_changed(self) -> None:
        if self._loading:
            return
        syn = self._selected()
        if syn is None:
            return
        binding = str(self.formula_binding.currentData() or BINDING_MULTIPLY)
        if binding == syn.formula_binding:
            return
        if syn.locked:
            self._fork_from_standard(formula_binding=binding)
            return
        if syn.formula_kind != FORMULA_CUSTOM:
            self._refresh_editor()
            return
        self.api.update_synthesizer(syn.id, formula_binding=binding)
        self.changed.emit()
        self._refresh_list()
        self._refresh_results()

    def _on_use_structures_toggled(self, checked: bool) -> None:
        if self._loading:
            return
        syn = self._selected()
        if syn is None or syn.locked:
            return
        if bool(checked) == bool(syn.use_structures):
            return
        self.api.update_synthesizer(syn.id, use_structures=bool(checked))
        self.changed.emit()
        self._refresh_list()
        self._refresh_results()

    def _on_formula_invert_mode_changed(self) -> None:
        if self._loading:
            return
        syn = self._selected()
        if syn is None:
            return
        mode = str(self.formula_invert_mode.currentData() or INVERT_NORMAL)
        if mode == syn.formula_invert_mode:
            return
        if syn.locked:
            self._fork_from_standard(formula_invert_mode=mode)
            return
        self.api.update_synthesizer(syn.id, formula_invert_mode=mode)
        self.changed.emit()
        self._refresh_list()
        self._refresh_results()

    def _vp_rows(self) -> list[tuple[QCheckBox, QSlider]]:
        rows: list[tuple[QCheckBox, QSlider]] = []
        for i in range(self.vp_host.count()):
            w = self.vp_host.itemAt(i).widget()
            if w is None:
                continue
            cb = w.findChild(QCheckBox)
            slider = w.findChild(QSlider)
            if cb is not None and slider is not None:
                rows.append((cb, slider))
        return rows

    def _current_vp_selection(self) -> list[str]:
        return [
            str(cb.property("vp_id"))
            for cb, _slider in self._vp_rows()
            if cb.isChecked() and cb.property("vp_id")
        ]

    def _weights_for_storage(self, shares: dict[str, float]) -> dict[str, float]:
        """Persist as 0–100 float weights (not rounded to whole percents)."""
        return {vp_id: float(share) * 100.0 for vp_id, share in shares.items()}

    def _remember_float_shares(self, shares: dict[str, float], selected: list[str]) -> None:
        """Keep float shares for selected ids; drop deselected from the working set."""
        self._vp_float_shares = {
            sid: float(shares[sid]) for sid in selected if sid in shares
        }

    def _vp_weight_label(self, vp_id: str) -> QLabel | None:
        for cb, _slider in self._vp_rows():
            if str(cb.property("vp_id") or "") != vp_id:
                continue
            parent = cb.parentWidget()
            if parent is None:
                return None
            for child in parent.findChildren(QLabel):
                if child.property("vp_id") == vp_id:
                    return child
        return None

    def _rebalance_sliders_local(self, changed_id: str) -> dict[str, float] | None:
        """Update sibling displays from float shares — no model writes, no list/results refresh."""
        selected = self._current_vp_selection()
        if changed_id not in selected:
            return None
        # Sibling ratios come from float cache; only the active thumb is read from the slider.
        raw = {
            sid: float(self._vp_float_shares.get(sid, WEIGHT_EPSILON))
            for sid in selected
        }
        active_slider = None
        for _cb, slider in self._vp_rows():
            if str(slider.property("vp_id") or "") == changed_id:
                active_slider = slider
                break
        if active_slider is None:
            return None
        new_share = float(active_slider.value()) / 100.0
        shares = rebalance_after_set(raw, selected, changed_id, new_share)
        self._remember_float_shares(shares, selected)
        percents = shares_to_percents(shares, selected)
        self._loading = True
        try:
            for cb, slider in self._vp_rows():
                vp_id = str(cb.property("vp_id") or "")
                if vp_id not in percents:
                    continue
                pct = percents[vp_id]
                if vp_id == changed_id:
                    display_pct = int(slider.value())
                else:
                    slider.blockSignals(True)
                    slider.setValue(pct)
                    slider.blockSignals(False)
                    display_pct = pct
                lbl = self._vp_weight_label(vp_id)
                if lbl is not None:
                    lbl.setText(f"{display_pct}%")
        finally:
            self._loading = False
        return shares

    def _set_vp_row_ui(
        self,
        shares: dict[str, float],
        selected: list[str],
        *,
        keep_slider_id: str | None = None,
    ) -> None:
        """Push selection + shares into rows (checkbox/Only/slider). Not used mid-drag."""
        selected_set = set(selected)
        sole = len(selected) == 1
        self._remember_float_shares(shares, selected)
        percents = shares_to_percents(shares, selected)
        self._loading = True
        try:
            for cb, slider in self._vp_rows():
                vp_id = str(cb.property("vp_id") or "")
                checked = vp_id in selected_set
                cb.blockSignals(True)
                cb.setChecked(checked)
                cb.setEnabled(not (checked and sole))
                cb.blockSignals(False)
                only_btn = cb.parentWidget().findChild(QToolButton) if cb.parentWidget() else None
                if only_btn is not None:
                    only_btn.setEnabled(not (checked and sole))
                pct = percents.get(vp_id, 0) if checked else 0
                if checked and vp_id == keep_slider_id:
                    display_pct = int(slider.value())
                else:
                    slider.blockSignals(True)
                    slider.setValue(pct)
                    slider.blockSignals(False)
                    display_pct = pct
                slider.setEnabled(checked and not sole)
                lbl = self._vp_weight_label(vp_id)
                if lbl is not None:
                    lbl.setText(f"{display_pct}%")
        finally:
            self._loading = False

    def _touch_selected_list_card(self) -> None:
        """Update the left-rail card caption without rebuilding the list."""
        syn = self._selected()
        if syn is None:
            return
        badge = "  · Default" if syn.locked else ""
        text = f"{syn.name}{badge}\n{_meta_for(self.api, syn)}"
        for i in range(self.list_host.count()):
            w = self.list_host.itemAt(i).widget()
            if isinstance(w, QPushButton) and w.isChecked():
                w.setText(text)
                return

    def _commit_vp_weights(
        self,
        selected: list[str],
        shares: dict[str, float],
        *,
        refresh_list: bool = False,
    ) -> None:
        syn = self._selected()
        if syn is None:
            return
        weights = self._weights_for_storage(shares)
        if syn.locked:
            all_ids = [vp.id for vp in self.api.decision.view_points]
            equal = len(selected) == len(all_ids) and set(selected) == set(all_ids)
            equal = equal and all(
                abs(shares.get(vp, 0.0) - (1.0 / len(all_ids))) < 1e-6 for vp in all_ids
            )
            if equal and (not syn.view_point_weights):
                return
            self._fork_from_standard(view_point_ids=selected, view_point_weights=weights)
            return
        self.api.update_synthesizer(syn.id, view_point_ids=selected, view_point_weights=weights)
        self.changed.emit()
        if refresh_list:
            self._refresh_list()
        else:
            self._touch_selected_list_card()
        self._refresh_results()

    def _on_name_edited(self, text: str) -> None:
        if self._loading:
            return
        syn = self._selected()
        if syn is None or syn.locked:
            return
        name = text.strip()
        if not name or name == syn.name:
            return
        try:
            self.api.update_synthesizer(syn.id, name=name)
        except ValueError:
            return
        self.changed.emit()
        self._refresh_list()
        self.edit_title.setText(name)

    def _on_vp_toggled(self, vp_id: str) -> None:
        if self._loading:
            return
        syn = self._selected()
        if syn is None:
            return
        rows = {str(cb.property("vp_id")): cb for cb, _slider in self._vp_rows()}
        cb = rows.get(vp_id)
        if cb is None:
            return
        others_checked = [
            str(other.property("vp_id"))
            for other, _slider in self._vp_rows()
            if other is not cb and other.isChecked() and other.property("vp_id")
        ]
        raw_shares = dict(self._vp_float_shares)
        if cb.isChecked():
            selected = others_checked + [vp_id]
            shares = rebalance_after_add(raw_shares, selected, vp_id)
        else:
            if not others_checked:
                # Cannot deselect the last view point.
                self._loading = True
                cb.setChecked(True)
                self._loading = False
                return
            selected = others_checked
            shares = rebalance_after_remove(raw_shares, others_checked + [vp_id], vp_id)
        self._set_vp_row_ui(shares, selected)
        self._commit_vp_weights(selected, shares, refresh_list=True)

    def _on_vp_only(self, vp_id: str) -> None:
        if self._loading:
            return
        syn = self._selected()
        if syn is None:
            return
        selected = [vp_id]
        shares = solo_weights(vp_id)
        self._set_vp_row_ui(shares, selected)
        self._commit_vp_weights(selected, shares, refresh_list=True)

    def _on_vp_weight_dragged(self, vp_id: str) -> None:
        """High-frequency path while the thumb moves: rebalance siblings + live scores."""
        if self._loading:
            return
        shares = self._rebalance_sliders_local(vp_id)
        if shares is None:
            return
        selected = self._current_vp_selection()
        self._schedule_live_scores(selected, shares)
        for _cb, slider in self._vp_rows():
            if str(slider.property("vp_id") or "") != vp_id:
                continue
            if slider.isSliderDown():
                self._vp_slider_dragging = True
            elif not self._vp_slider_dragging:
                # Keyboard / click-step: no mouse grab, commit immediately.
                self._on_vp_weight_committed(vp_id)
            return

    def _on_vp_weight_committed(self, vp_id: str) -> None:
        """Mouse release (or non-drag change): persist once and refresh results."""
        if self._loading:
            return
        self._vp_slider_dragging = False
        syn = self._selected()
        if syn is None:
            return
        selected = self._current_vp_selection()
        if vp_id not in selected:
            return
        shares = self._rebalance_sliders_local(vp_id)
        if shares is None:
            shares = normalize_selected_weights(self._vp_float_shares, selected)
            self._remember_float_shares(shares, selected)
        # Display uses whole percents; storage keeps the float shares.
        percents = shares_to_percents(shares, selected)
        self._loading = True
        try:
            for _cb, slider in self._vp_rows():
                sid = str(slider.property("vp_id") or "")
                if sid not in percents:
                    continue
                slider.blockSignals(True)
                slider.setValue(percents[sid])
                slider.blockSignals(False)
                lbl = self._vp_weight_label(sid)
                if lbl is not None:
                    lbl.setText(f"{percents[sid]}%")
        finally:
            self._loading = False
        stamp = (
            tuple(selected),
            tuple(sorted((k, round(shares[k], 12)) for k in selected)),
        )
        if stamp == getattr(self, "_last_vp_weight_commit", None):
            return
        self._last_vp_weight_commit = stamp
        self._commit_vp_weights(selected, shares)

    def _on_combine_changed(self) -> None:
        if self._loading:
            return
        syn = self._selected()
        if syn is None:
            return
        value = COMBINE_AVERAGE_THEN_LIMIT
        if self.combine_lim.button.isChecked():
            value = COMBINE_LIMIT_THEN_AVERAGE
        if value == syn.combine:
            return
        if syn.locked:
            self._fork_from_standard(combine=value)
            return
        self.api.update_synthesizer(syn.id, combine=value)
        self.changed.emit()
        self._refresh_editor()
        self._refresh_list()
        self._refresh_results()

    def _on_limit_changed(self) -> None:
        if self._loading:
            return
        syn = self._selected()
        if syn is None:
            return
        method = self.limit_combo.currentData()
        if method is None:
            return
        method_s = str(method)
        if method_s == syn.limit_method:
            return
        if syn.locked:
            self._fork_from_standard(limit_method=method_s)
            return
        self.api.update_synthesizer(syn.id, limit_method=method_s)
        self.changed.emit()
        self._refresh_list()
        self._refresh_results()
