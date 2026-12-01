from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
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
    QVBoxLayout,
    QWidget,
)

from smanp.library import DecisionAPI
from smanp.model.decision import (
    COMBINE_AVERAGE_THEN_LIMIT,
    COMBINE_LIMIT_THEN_AVERAGE,
    LIMIT_METHODS,
    Synthesizer,
)
from smanp.synthesis import LIMIT_METHOD_LABELS


class _Choice:
    def __init__(self, frame: QFrame, button: QRadioButton) -> None:
        self.frame = frame
        self.button = button


def _meta_for(api: DecisionAPI, syn: Synthesizer) -> str:
    vps = api.decision.view_points
    if syn.locked or not syn.view_point_ids:
        who = "All perspectives"
    else:
        names = [vp.name for vp in vps if vp.id in set(syn.view_point_ids)]
        who = ", ".join(names) if names else "All perspectives"
    combine = (
        "Average locals → limit"
        if syn.combine == COMBINE_AVERAGE_THEN_LIMIT
        else "Limit per VP → average"
    )
    limit = LIMIT_METHOD_LABELS.get(syn.limit_method, syn.limit_method)
    return f"{who} · {combine} · {limit}"


def _delta_label(delta: int) -> tuple[str, str]:
    if delta > 0:
        return f"▲ +{delta}", "deltaUp"
    if delta < 0:
        return f"▼ {delta}", "deltaDown"
    return "—", "deltaSame"


class SynthesisPanel(QWidget):
    changed = Signal()

    def __init__(self, api: DecisionAPI, parent=None) -> None:
        super().__init__(parent)
        self.api = api
        self._sub = "synthesizers"
        self._selected_id: str | None = None
        self._loading = False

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

        # List pane (scrollable so many synthesizers do not grow the window)
        list_wrap = QWidget()
        list_wrap.setFixedWidth(260)
        list_wrap.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        list_lay = QVBoxLayout(list_wrap)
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
        self.list_host = QVBoxLayout(list_inner)
        self.list_host.setContentsMargins(0, 0, 0, 0)
        self.list_host.setSpacing(8)
        list_scroll.setWidget(list_inner)
        list_lay.addWidget(list_scroll, stretch=1)

        note = QLabel("Root network only. v1/v2 subnetwork synthesis is deferred.")
        note.setObjectName("noteBox")
        note.setWordWrap(True)
        list_lay.addWidget(note)
        lay.addWidget(list_wrap)

        # Editor pane
        edit_scroll = QScrollArea()
        edit_scroll.setWidgetResizable(True)
        edit_scroll.setFrameShape(QFrame.Shape.NoFrame)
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

        vp_label = QLabel("Perspectives")
        vp_label.setObjectName("fieldLabel")
        self.edit_lay.addWidget(vp_label)
        self.vp_host = QVBoxLayout()
        self.vp_host.setSpacing(6)
        self.edit_lay.addLayout(self.vp_host)
        self.vp_hint = QLabel("")
        self.vp_hint.setObjectName("hintLabel")
        self.vp_hint.setWordWrap(True)
        self.edit_lay.addWidget(self.vp_hint)

        combine_label = QLabel("How to combine perspectives")
        combine_label.setObjectName("fieldLabel")
        self.edit_lay.addWidget(combine_label)
        self.combine_group = QButtonGroup(self)
        self.combine_avg = self._choice_radio(
            "Average locals, then one limit matrix",
            "Average each comparison across the selected perspectives, then run a single limit.",
            COMBINE_AVERAGE_THEN_LIMIT,
        )
        self.combine_lim = self._choice_radio(
            "Limit per view point, then average scores",
            "Synthesize each perspective separately, then average the alternative scores.",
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

        self.remove_btn = QPushButton("Remove synthesizer")
        self.remove_btn.clicked.connect(self._remove_synthesizer)
        self.edit_lay.addWidget(self.remove_btn, alignment=Qt.AlignmentFlag.AlignLeft)
        self.edit_lay.addStretch(1)
        edit_scroll.setWidget(edit_inner)
        lay.addWidget(edit_scroll, stretch=1)

        # Results pane (scrollable)
        result_wrap = QWidget()
        result_wrap.setMinimumWidth(280)
        result_wrap.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        result_lay = QVBoxLayout(result_wrap)
        result_lay.setContentsMargins(18, 16, 18, 24)
        rk = QLabel("Results")
        rk.setObjectName("paneKicker")
        result_lay.addWidget(rk)
        self.result_title = QLabel("Alternative scores")
        self.result_title.setObjectName("sheetTitle")
        result_lay.addWidget(self.result_title)
        self.result_meta = QLabel("")
        self.result_meta.setObjectName("sheetLead")
        self.result_meta.setWordWrap(True)
        result_lay.addWidget(self.result_meta)

        result_scroll = QScrollArea()
        result_scroll.setWidgetResizable(True)
        result_scroll.setFrameShape(QFrame.Shape.NoFrame)
        result_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        result_inner = QWidget()
        self.score_host = QVBoxLayout(result_inner)
        self.score_host.setContentsMargins(0, 0, 0, 0)
        self.score_host.setSpacing(0)
        result_scroll.setWidget(result_inner)
        result_lay.addWidget(result_scroll, stretch=1)
        lay.addWidget(result_wrap)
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
        lay.addWidget(self.compare_scroll, stretch=1)
        return page

    def refresh(self) -> None:
        self.api.decision.ensure_standard_synthesizer()
        synths = self.api.list_synthesizers()
        if not synths:
            return
        if self._selected_id is None or not any(s.id == self._selected_id for s in synths):
            self._selected_id = synths[0].id
        if self._sub == "compare":
            self._refresh_compare()
        else:
            self._refresh_list()
            self._refresh_editor()
            self._refresh_results()

    def _clear_layout(self, layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
            child = item.layout()
            if child is not None:
                self._clear_layout(child)

    def _refresh_list(self) -> None:
        self._clear_layout(self.list_host)
        for syn in self.api.list_synthesizers():
            btn = QPushButton()
            btn.setObjectName("synthCard")
            btn.setCheckable(True)
            btn.setChecked(syn.id == self._selected_id)
            btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            badge = "  · Default" if syn.locked else ""
            btn.setText(f"{syn.name}{badge}\n{_meta_for(self.api, syn)}")
            btn.setStyleSheet("text-align: left;")
            btn.clicked.connect(lambda _=False, sid=syn.id: self._select(sid))
            self.list_host.addWidget(btn)
        self.list_host.addStretch(1)

    def _select(self, syn_id: str) -> None:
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
            "Standard always includes every perspective. Weights are relative (renormalized). "
            "Unchecking one or changing a weight can create a copy."
            if syn.locked
            else "Restrict which view points feed this synthesizer. Sliders are relative weights."
        )

        self._clear_layout(self.vp_host)
        selected_vps = set(syn.view_point_ids)
        raw_weights = syn.view_point_weights or {}
        for vp in self.api.decision.view_points:
            row = QWidget()
            row_lay = QHBoxLayout(row)
            row_lay.setContentsMargins(0, 0, 0, 0)
            row_lay.setSpacing(8)
            cb = QCheckBox(vp.name)
            checked = syn.locked or (not syn.view_point_ids) or (vp.id in selected_vps)
            cb.setChecked(checked)
            cb.setProperty("vp_id", vp.id)
            cb.stateChanged.connect(lambda _state, vp_id=vp.id: self._on_vp_toggled(vp_id))
            row_lay.addWidget(cb, stretch=1)
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(0, 100)
            raw_val = raw_weights.get(vp.id)
            if raw_val is None:
                slider.setValue(50)
            else:
                slider.setValue(int(round(max(0.0, min(100.0, float(raw_val))))))
            slider.setEnabled(checked)
            slider.setProperty("vp_id", vp.id)
            slider.setMinimumWidth(100)
            slider.valueChanged.connect(
                lambda _v, vp_id=vp.id: self._on_vp_weight_changed(vp_id)
            )
            row_lay.addWidget(slider)
            weight_lbl = QLabel(str(slider.value()))
            weight_lbl.setMinimumWidth(28)
            weight_lbl.setObjectName("hintLabel")
            slider.valueChanged.connect(lambda v, lbl=weight_lbl: lbl.setText(str(v)))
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
        self._loading = False

    def _refresh_results(self) -> None:
        self._clear_layout(self.score_host)
        syn = self._selected()
        if syn is None:
            return
        try:
            result = self.api.synthesize(syn.id)
        except Exception as exc:  # noqa: BLE001
            err = QLabel(f"Could not synthesize: {exc}")
            err.setObjectName("hintLabel")
            err.setWordWrap(True)
            self.score_host.addWidget(err)
            return
        self.result_meta.setText(_meta_for(self.api, syn))
        rows = result["ranks"]
        max_score = max((r["score"] for r in rows), default=1.0) or 1.0
        for row in rows:
            item = QWidget()
            grid = QVBoxLayout(item)
            grid.setContentsMargins(0, 8, 0, 8)
            top = QHBoxLayout()
            rank = QLabel(str(row["rank"]))
            rank.setObjectName("rankBadge")
            rank.setAlignment(Qt.AlignmentFlag.AlignCenter)
            top.addWidget(rank)
            name = QLabel(row["name"])
            name.setStyleSheet("font-weight: 650;")
            top.addWidget(name, stretch=1)
            val = QLabel(f"{row['score']:.2f}")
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
            pct = max(0.0, min(1.0, row["score"] / max_score))
            fill.setMinimumWidth(1)
            track_lay.addWidget(fill, stretch=max(1, int(pct * 1000)))
            track_lay.addStretch(max(1, int((1 - pct) * 1000)))
            grid.addWidget(track)
            line = QFrame()
            line.setFrameShape(QFrame.Shape.HLine)
            line.setStyleSheet("color: #e2ddd4;")
            grid.addWidget(line)
            self.score_host.addWidget(item)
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
        )
        self._selected_id = new.id
        self.changed.emit()
        self.refresh()
        return new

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

    def _current_vp_weights(self) -> dict[str, float]:
        weights: dict[str, float] = {}
        for cb, slider in self._vp_rows():
            vp_id = cb.property("vp_id")
            if not vp_id:
                continue
            weights[str(vp_id)] = float(slider.value())
            slider.setEnabled(cb.isChecked())
        return weights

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

    def _on_vp_toggled(self, _vp_id: str) -> None:
        if self._loading:
            return
        syn = self._selected()
        if syn is None:
            return
        selected = self._current_vp_selection()
        weights = self._current_vp_weights()
        if syn.locked:
            # Re-selecting all perspectives with equal default weights is a no-op for Standard.
            all_ids = [vp.id for vp in self.api.decision.view_points]
            equal = not syn.view_point_weights or all(
                abs(weights.get(vp, 50.0) - 50.0) < 1e-9 for vp in all_ids
            )
            if set(selected) == set(all_ids) and equal:
                self._refresh_editor()
                return
            self._fork_from_standard(view_point_ids=selected, view_point_weights=weights)
            return
        self.api.update_synthesizer(syn.id, view_point_ids=selected, view_point_weights=weights)
        self.changed.emit()
        self._refresh_list()
        self._refresh_results()

    def _on_vp_weight_changed(self, _vp_id: str) -> None:
        if self._loading:
            return
        syn = self._selected()
        if syn is None:
            return
        selected = self._current_vp_selection()
        weights = self._current_vp_weights()
        if syn.locked:
            self._fork_from_standard(view_point_ids=selected, view_point_weights=weights)
            return
        self.api.update_synthesizer(syn.id, view_point_ids=selected, view_point_weights=weights)
        self.changed.emit()
        self._refresh_list()
        self._refresh_results()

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
