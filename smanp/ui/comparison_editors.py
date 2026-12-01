from __future__ import annotations

from PySide6.QtCore import QMimeData, Qt, Signal
from PySide6.QtGui import QDrag, QPainter, QColor, QPen
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from smanp.library import DecisionAPI

SAATY_VALUES = [
    (1 / 9, "1/9"),
    (1 / 7, "1/7"),
    (1 / 5, "1/5"),
    (1 / 3, "1/3"),
    (1.0, "1"),
    (3.0, "3"),
    (5.0, "5"),
    (7.0, "7"),
    (9.0, "9"),
]

# Questionnaire: display whole number, store Saaty value (left-favoring → right-favoring)
PW_QUESTIONNAIRE = [
    (9.0, "9", "Extreme"),
    (7.0, "7", "Very strong"),
    (5.0, "5", "Strong"),
    (3.0, "3", "Moderate"),
    (1.0, "Equal", "Equal"),
    (1 / 3, "3", "Moderate"),
    (1 / 5, "5", "Strong"),
    (1 / 7, "7", "Very strong"),
    (1 / 9, "9", "Extreme"),
]


def _nearest_saaty(value: float) -> float:
    return min(SAATY_VALUES, key=lambda item: abs(item[0] - value))[0]


def _upper_pairs(options: list[str]) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for i, a in enumerate(options):
        for b in options[i + 1 :]:
            pairs.append((a, b))
    return pairs


class LikertRadio(QWidget):
    """Custom radio indicator matching the mock's circular control."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._checked = False
        self.setFixedSize(14, 14)

    def setChecked(self, checked: bool) -> None:  # noqa: N802
        self._checked = checked
        self.update()

    def isChecked(self) -> bool:  # noqa: N802
        return self._checked

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect().adjusted(1, 1, -1, -1)
        if self._checked:
            painter.setPen(QPen(QColor("#0e6b56"), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(rect)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#0e6b56"))
            painter.drawEllipse(rect.adjusted(3, 3, -3, -3))
        else:
            painter.setPen(QPen(QColor("#cfc8bc"), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(rect)
        painter.end()


class LikertCell(QFrame):
    """One Likert choice cell: radio + bold title + muted caption (mock .likert label)."""

    clicked = Signal()

    def __init__(self, title: str, caption: str, *, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("likertCell")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(64)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self._checked = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 8, 4, 8)
        lay.setSpacing(6)
        lay.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)

        self._radio = LikertRadio()
        lay.addWidget(self._radio, 0, Qt.AlignmentFlag.AlignHCenter)

        self._title = QLabel(title)
        self._title.setObjectName("likertTitle")
        self._title.setWordWrap(True)
        self._title.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        lay.addWidget(self._title)

        self._caption = QLabel(caption)
        self._caption.setObjectName("likertCaption")
        self._caption.setWordWrap(True)
        self._caption.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        lay.addWidget(self._caption)
        lay.addStretch(1)

    def setChecked(self, checked: bool) -> None:  # noqa: N802
        self._checked = checked
        self._radio.setChecked(checked)
        self.setProperty("checked", checked)
        self.style().unpolish(self)
        self.style().polish(self)
        self._title.style().unpolish(self._title)
        self._title.style().polish(self._title)
        self._caption.style().unpolish(self._caption)
        self._caption.style().polish(self._caption)

    def isChecked(self) -> bool:  # noqa: N802
        return self._checked

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


def _q_heads(left_name: str, right_name: str) -> QWidget:
    heads = QWidget()
    lay = QHBoxLayout(heads)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(10)
    left = QLabel(left_name)
    left.setObjectName("qHeadLeft")
    left.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    mid = QLabel("or")
    mid.setObjectName("qHeadOr")
    mid.setAlignment(Qt.AlignmentFlag.AlignCenter)
    right = QLabel(right_name)
    right.setObjectName("qHeadRight")
    right.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    lay.addWidget(left, 1)
    lay.addWidget(mid)
    lay.addWidget(right, 1)
    return heads


def _q_ends(left_text: str, right_text: str) -> QWidget:
    ends = QWidget()
    lay = QHBoxLayout(ends)
    lay.setContentsMargins(0, 8, 0, 0)
    lay.setSpacing(10)
    left = QLabel(left_text)
    left.setObjectName("qEnds")
    right = QLabel(right_text)
    right.setObjectName("qEnds")
    right.setAlignment(Qt.AlignmentFlag.AlignRight)
    lay.addWidget(left, 1)
    lay.addWidget(right, 1)
    return ends


def _questionnaire_card(
    left_name: str,
    right_name: str,
    cells: list[LikertCell],
    left_end: str,
    right_end: str,
) -> QFrame:
    card = QFrame()
    card.setObjectName("qCard")
    lay = QVBoxLayout(card)
    lay.setContentsMargins(14, 14, 14, 12)
    lay.setSpacing(0)
    lay.addWidget(_q_heads(left_name, right_name))

    row = QHBoxLayout()
    row.setContentsMargins(0, 12, 0, 0)
    row.setSpacing(6)
    for cell in cells:
        row.addWidget(cell, 1)
    lay.addLayout(row)
    lay.addWidget(_q_ends(left_end, right_end))
    return card


class PairwiseEditor(QWidget):
    changed = Signal(dict)

    def __init__(
        self,
        options: list[str],
        labels: dict[str, str],
        payload: dict | None,
        *,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.options = list(options)
        self.labels = labels
        self.payload = dict(payload or {})
        self._view = "matrix"

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(14)

        toggle_wrap = QFrame()
        toggle_wrap.setObjectName("viewToggleWrap")
        toggle = QHBoxLayout(toggle_wrap)
        toggle.setContentsMargins(0, 0, 0, 0)
        toggle.setSpacing(0)
        self.matrix_btn = QPushButton("Matrix")
        self.matrix_btn.setObjectName("viewToggle")
        self.matrix_btn.setProperty("last", False)
        self.matrix_btn.setCheckable(True)
        self.matrix_btn.setChecked(True)
        self.q_btn = QPushButton("Questionnaire")
        self.q_btn.setObjectName("viewToggle")
        self.q_btn.setProperty("last", True)
        self.q_btn.setCheckable(True)
        self.matrix_btn.clicked.connect(lambda: self._set_view("matrix"))
        self.q_btn.clicked.connect(lambda: self._set_view("questionnaire"))
        toggle.addWidget(self.matrix_btn)
        toggle.addWidget(self.q_btn)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(toggle_wrap, 0)
        row.addStretch(1)
        root.addLayout(row)

        self.host = QVBoxLayout()
        self.host.setContentsMargins(0, 0, 0, 0)
        self.host.setSpacing(12)
        root.addLayout(self.host)
        self._rebuild()

    def _set_view(self, view: str) -> None:
        self._view = view
        self.matrix_btn.setChecked(view == "matrix")
        self.q_btn.setChecked(view == "questionnaire")
        self._rebuild()

    def _clear_host(self) -> None:
        while self.host.count():
            item = self.host.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
            elif item.layout():
                lay = item.layout()
                while lay.count():
                    child = lay.takeAt(0)
                    if child.widget():
                        child.widget().deleteLater()

    def _rebuild(self) -> None:
        self._clear_host()
        if self._view == "matrix":
            self.host.addWidget(self._build_matrix())
        else:
            self.host.addWidget(self._build_questionnaire())

    def _emit(self) -> None:
        self.changed.emit(dict(self.payload))

    def _set_pair(self, a: str, b: str, value: float) -> None:
        self.payload[f"{a}|{b}"] = value
        self._emit()

    def _build_matrix(self) -> QWidget:
        box = QWidget()
        grid = QGridLayout(box)
        grid.addWidget(QLabel("Row vs column"), 0, 0)
        for j, oid in enumerate(self.options):
            grid.addWidget(QLabel(self.labels[oid]), 0, j + 1)
        for i, a in enumerate(self.options):
            grid.addWidget(QLabel(self.labels[a]), i + 1, 0)
            for j, b in enumerate(self.options):
                if i == j:
                    grid.addWidget(QLabel("1"), i + 1, j + 1, alignment=Qt.AlignmentFlag.AlignCenter)
                    continue
                if i > j:
                    grid.addWidget(QLabel("—"), i + 1, j + 1, alignment=Qt.AlignmentFlag.AlignCenter)
                    continue
                combo = QComboBox()
                for val, text in SAATY_VALUES:
                    combo.addItem(text, val)
                current = float(self.payload.get(f"{a}|{b}", 1.0))
                nearest = _nearest_saaty(current)
                idx = combo.findData(nearest)
                combo.setCurrentIndex(idx if idx >= 0 else 4)
                combo.currentIndexChanged.connect(
                    lambda _=0, aa=a, bb=b, c=combo: self._set_pair(aa, bb, float(c.currentData()))
                )
                grid.addWidget(combo, i + 1, j + 1)
        note = QLabel("Classic Saaty pairwise matrix. Upper triangle only; reciprocal cells stay implied.")
        note.setObjectName("sheetLead")
        note.setWordWrap(True)
        grid.addWidget(note, len(self.options) + 1, 0, 1, len(self.options) + 1)
        return box

    def _build_questionnaire(self) -> QWidget:
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        for a, b in _upper_pairs(self.options):
            current = float(self.payload.get(f"{a}|{b}", 1.0))
            nearest = _nearest_saaty(current)
            cells: list[LikertCell] = []
            for val, shown, cap in PW_QUESTIONNAIRE:
                title = "Equal" if val == 1.0 else shown
                cell = LikertCell(title, cap)
                cell.setProperty("value", val)
                if abs(val - nearest) < 1e-9:
                    cell.setChecked(True)
                cells.append(cell)

            def _select(chosen: LikertCell, aa=a, bb=b, group=cells) -> None:
                for c in group:
                    c.setChecked(c is chosen)
                self._set_pair(aa, bb, float(chosen.property("value")))

            for cell in cells:
                cell.clicked.connect(lambda c=cell: _select(c))

            card = _questionnaire_card(
                self.labels[a],
                self.labels[b],
                cells,
                f"← more {self.labels[a]}",
                f"more {self.labels[b]} →",
            )
            lay.addWidget(card)
        note = QLabel(
            "Questionnaire mode: one question per pair, Saaty 1–9 intensities between the two options."
        )
        note.setObjectName("sheetLead")
        note.setWordWrap(True)
        lay.addWidget(note)
        return box


class SimplifiedEditor(QWidget):
    changed = Signal(dict)

    def __init__(
        self,
        options: list[str],
        labels: dict[str, str],
        payload: dict | None,
        *,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.payload = dict(payload or {})
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        for a, b in _upper_pairs(options):
            current = int(self.payload.get(f"{a}|{b}", 0))
            specs = [
                (-2, "Strongly prefer", labels[a]),
                (-1, "Prefer", labels[a]),
                (0, "Equal", "no preference"),
                (1, "Prefer", labels[b]),
                (2, "Strongly prefer", labels[b]),
            ]
            cells: list[LikertCell] = []
            for code, title, caption in specs:
                cell = LikertCell(title, caption)
                cell.setProperty("code", code)
                if code == current:
                    cell.setChecked(True)
                cells.append(cell)
            if not any(c.isChecked() for c in cells):
                cells[2].setChecked(True)

            def _select(chosen: LikertCell, aa=a, bb=b, group=cells) -> None:
                for c in group:
                    c.setChecked(c is chosen)
                self._set_pair(aa, bb, int(chosen.property("code")))

            for cell in cells:
                cell.clicked.connect(lambda c=cell: _select(c))

            card = _questionnaire_card(
                labels[a],
                labels[b],
                cells,
                f"← {labels[a]}",
                f"{labels[b]} →",
            )
            root.addWidget(card)

        note = QLabel(
            "Simplified Likert (patient-decisions style). Maps to pairwise: Prefer ≈ 3, Strongly prefer ≈ 7."
        )
        note.setObjectName("sheetLead")
        note.setWordWrap(True)
        root.addWidget(note)

    def _set_pair(self, a: str, b: str, code: int) -> None:
        self.payload[f"{a}|{b}"] = code
        self.changed.emit(dict(self.payload))


class DirectEditor(QWidget):
    changed = Signal(dict)

    def __init__(
        self,
        options: list[str],
        labels: dict[str, str],
        payload: dict | None,
        *,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.payload = dict(payload or {})
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        form = QFormLayout()
        for oid in options:
            spin = QDoubleSpinBox()
            spin.setRange(0, 1e9)
            spin.setDecimals(4)
            spin.setValue(float(self.payload.get(oid, 0.0)))
            spin.valueChanged.connect(lambda v, o=oid: self._set(o, v))
            form.addRow(labels[oid], spin)
        root.addLayout(form)
        note = QLabel("Enter a non-negative weight for each option. Values are normalized for local priorities.")
        note.setObjectName("sheetLead")
        note.setWordWrap(True)
        root.addWidget(note)

    def _set(self, oid: str, value: float) -> None:
        self.payload[oid] = value
        self.changed.emit(dict(self.payload))


class RatingsEditor(QWidget):
    changed = Signal(dict)
    scales_changed = Signal()

    def __init__(
        self,
        api: DecisionAPI,
        options: list[str],
        labels: dict[str, str],
        payload: dict | None,
        *,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.api = api
        self.options = list(options)
        self.labels = labels
        self.payload = dict(payload or {})
        self._active_id: str | None = None
        self._draft_name = ""
        self._draft_words: list[tuple[str, float]] = []
        self._option_combos: dict[str, QComboBox] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        self.scale = api.ensure_default_rating_scale()
        self._active_id = self.scale.id
        self._load_draft_from_scale(self.scale)

        self.toggle = QToolButton()
        self.toggle.setObjectName("scaleToggle")
        self.toggle.setCheckable(True)
        self.toggle.setChecked(False)
        self.toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.toggle.setArrowType(Qt.ArrowType.RightArrow)
        self.toggle.toggled.connect(self._toggle_scale)
        root.addWidget(self.toggle)

        self.scale_body = QWidget()
        self.scale_body.setVisible(False)
        scale_lay = QVBoxLayout(self.scale_body)
        scale_lay.setContentsMargins(8, 0, 8, 8)

        toolbar = QHBoxLayout()
        self.scale_select = QComboBox()
        self.scale_select.currentIndexChanged.connect(self._load_selected_scale)
        toolbar.addWidget(QLabel("Load existing"))
        toolbar.addWidget(self.scale_select, 1)
        self.name_edit = QLineEdit()
        self.name_edit.textChanged.connect(self._on_name)
        toolbar.addWidget(QLabel("Scale name"))
        toolbar.addWidget(self.name_edit, 1)
        scale_lay.addLayout(toolbar)

        actions = QHBoxLayout()
        new_btn = QPushButton("New scale")
        new_btn.clicked.connect(self._new_scale)
        add_btn = QPushButton("Add word")
        add_btn.clicked.connect(self._add_word)
        save_btn = QPushButton("Save to decision")
        save_btn.setObjectName("primary")
        save_btn.clicked.connect(self._save_scale)
        del_btn = QPushButton("Delete scale")
        del_btn.clicked.connect(self._delete_scale)
        actions.addWidget(new_btn)
        actions.addWidget(add_btn)
        actions.addWidget(save_btn)
        actions.addWidget(del_btn)
        actions.addStretch(1)
        scale_lay.addLayout(actions)

        self.words_host = QVBoxLayout()
        scale_lay.addLayout(self.words_host)
        root.addWidget(self.scale_body)

        heading = QLabel("Rate each option")
        heading.setObjectName("sheetLead")
        root.addWidget(heading)
        self.ratings_form = QFormLayout()
        root.addLayout(self.ratings_form)

        note = QLabel("Each option gets one word from the active scale; scores feed local priorities.")
        note.setObjectName("sheetLead")
        note.setWordWrap(True)
        root.addWidget(note)

        self._refresh_scale_select()
        self._rebuild_words_table()
        self._rebuild_option_combos()
        self._update_toggle_label()

    def _load_draft_from_scale(self, scale) -> None:
        self._active_id = scale.id
        self._draft_name = scale.name
        self._draft_words = [(w, float(s)) for w, s in scale.words.items()]

    def _toggle_scale(self, open_: bool) -> None:
        self.scale_body.setVisible(open_)
        self.toggle.setArrowType(Qt.ArrowType.DownArrow if open_ else Qt.ArrowType.RightArrow)
        self._update_toggle_label()

    def _update_toggle_label(self) -> None:
        n = len(self._draft_words)
        self.toggle.setText(f"Rating Scale Definition    Using “{self._draft_name}” · {n} words")

    def _refresh_scale_select(self) -> None:
        self.scale_select.blockSignals(True)
        self.scale_select.clear()
        for scale in self.api.decision.rating_scales:
            self.scale_select.addItem(scale.name, scale.id)
        idx = self.scale_select.findData(self._active_id)
        if idx >= 0:
            self.scale_select.setCurrentIndex(idx)
        self.scale_select.blockSignals(False)
        self.name_edit.setText(self._draft_name)

    def _load_selected_scale(self) -> None:
        sid = self.scale_select.currentData()
        if not sid:
            return
        scale = self.api.decision.rating_scale(sid)
        self._load_draft_from_scale(scale)
        self.name_edit.setText(self._draft_name)
        self._rebuild_words_table()
        self._rebuild_option_combos()
        self._update_toggle_label()

    def _on_name(self, text: str) -> None:
        self._draft_name = text
        self._update_toggle_label()

    def _clear_words(self) -> None:
        while self.words_host.count():
            item = self.words_host.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
            elif item.layout():
                lay = item.layout()
                while lay.count():
                    child = lay.takeAt(0)
                    if child.widget():
                        child.widget().deleteLater()

    def _rebuild_words_table(self) -> None:
        self._clear_words()
        header = QHBoxLayout()
        header.addWidget(QLabel("Word"), 1)
        header.addWidget(QLabel("Score"))
        header.addWidget(QLabel(""))
        wrap = QWidget()
        wrap.setLayout(header)
        self.words_host.addWidget(wrap)
        for i, (word, score) in enumerate(self._draft_words):
            row = QHBoxLayout()
            word_edit = QLineEdit(word)
            word_edit.textChanged.connect(lambda t, idx=i: self._set_word(idx, t))
            score_spin = QDoubleSpinBox()
            score_spin.setRange(0, 1)
            score_spin.setDecimals(3)
            score_spin.setSingleStep(0.05)
            score_spin.setValue(score)
            score_spin.valueChanged.connect(lambda v, idx=i: self._set_score(idx, v))
            rm = QPushButton("×")
            rm.setFixedWidth(36)
            rm.clicked.connect(lambda _=False, idx=i: self._remove_word(idx))
            row.addWidget(word_edit, 1)
            row.addWidget(score_spin)
            row.addWidget(rm)
            w = QWidget()
            w.setLayout(row)
            self.words_host.addWidget(w)

    def _set_word(self, idx: int, text: str) -> None:
        if 0 <= idx < len(self._draft_words):
            _, score = self._draft_words[idx]
            self._draft_words[idx] = (text, score)

    def _set_score(self, idx: int, value: float) -> None:
        if 0 <= idx < len(self._draft_words):
            word, _ = self._draft_words[idx]
            self._draft_words[idx] = (word, value)

    def _add_word(self) -> None:
        self._draft_words.append(("word", 0.5))
        self._rebuild_words_table()
        self._update_toggle_label()

    def _remove_word(self, idx: int) -> None:
        if 0 <= idx < len(self._draft_words):
            self._draft_words.pop(idx)
            self._rebuild_words_table()
            self._rebuild_option_combos()
            self._update_toggle_label()

    def _new_scale(self) -> None:
        scale = self.api.add_rating_scale("New scale", {"low": 0.2, "medium": 0.5, "high": 0.8})
        self._load_draft_from_scale(scale)
        self._refresh_scale_select()
        self._rebuild_words_table()
        self._rebuild_option_combos()
        self._update_toggle_label()
        self.scales_changed.emit()

    def _save_scale(self) -> None:
        words = {w.strip(): float(s) for w, s in self._draft_words if w.strip()}
        if not self._active_id:
            scale = self.api.add_rating_scale(self._draft_name or "Scale", words)
            self._active_id = scale.id
        else:
            self.api.update_rating_scale(self._active_id, name=self._draft_name or "Scale", words=words)
        self._load_draft_from_scale(self.api.decision.rating_scale(self._active_id))
        self._refresh_scale_select()
        self._rebuild_option_combos()
        self._update_toggle_label()
        self.scales_changed.emit()

    def _delete_scale(self) -> None:
        if not self._active_id:
            return
        if len(self.api.decision.rating_scales) <= 1:
            return
        self.api.delete_rating_scale(self._active_id)
        scale = self.api.ensure_default_rating_scale()
        self._load_draft_from_scale(scale)
        self._refresh_scale_select()
        self._rebuild_words_table()
        self._rebuild_option_combos()
        self._update_toggle_label()
        self.scales_changed.emit()

    def _clear_form(self) -> None:
        while self.ratings_form.rowCount():
            self.ratings_form.removeRow(0)
        self._option_combos.clear()

    def _rebuild_option_combos(self) -> None:
        words = [w for w, _ in self._draft_words if w.strip()]
        if not words and self._active_id:
            scale = self.api.decision.rating_scale(self._active_id)
            words = list(scale.words.keys())
        self._clear_form()
        for oid in self.options:
            combo = QComboBox()
            for w in words:
                combo.addItem(w, w)
            current = str(self.payload.get(oid, words[0] if words else ""))
            idx = combo.findData(current)
            if idx >= 0:
                combo.setCurrentIndex(idx)
            elif words:
                combo.setCurrentIndex(0)
                self.payload[oid] = words[0]
            combo.currentIndexChanged.connect(
                lambda _=0, o=oid, c=combo: self._set_rating(o, c.currentData())
            )
            self.ratings_form.addRow(self.labels[oid], combo)
            self._option_combos[oid] = combo

    def _set_rating(self, oid: str, word) -> None:
        if word is None:
            return
        self.payload[oid] = word
        self.changed.emit(dict(self.payload))


class RankingEditor(QWidget):
    changed = Signal(object)

    def __init__(
        self,
        options: list[str],
        labels: dict[str, str],
        payload,
        *,
        ties: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.options = list(options)
        self.labels = labels
        self.ties = ties
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        if ties:
            levels = self._levels_from_payload(payload)
            self.ties_widget = RankingTiesWidget(options, labels, levels)
            self.ties_widget.changed.connect(self._on_ties)
            root.addWidget(self.ties_widget)
            note = QLabel("Tied options share one rank and sit flush. Drop onto a row to join; drag out to split.")
        else:
            self.list = QListWidget()
            self.list.setDragDropMode(QListWidget.DragDropMode.InternalMove)
            self.list.setDefaultDropAction(Qt.DropAction.MoveAction)
            ordered = payload if isinstance(payload, list) and payload else list(options)
            for oid in ordered:
                if oid not in options:
                    continue
                item = QListWidgetItem(f"  {labels[oid]}")
                item.setData(Qt.ItemDataRole.UserRole, oid)
                self.list.addItem(item)
            for oid in options:
                if oid not in ordered:
                    item = QListWidgetItem(f"  {labels[oid]}")
                    item.setData(Qt.ItemDataRole.UserRole, oid)
                    self.list.addItem(item)
            self.list.model().rowsMoved.connect(lambda *_: self._on_rank())
            # Also catch drops that don't fire rowsMoved the same way
            self.list.itemChanged.connect(lambda *_: None)
            root.addWidget(self.list)
            note = QLabel("Drag to reorder from best (top) to worst. Strict order — no ties.")
            # Save immediately after drop via event filter-ish: connect to viewport drop
            self.list.viewport().installEventFilter(self)
            self._on_rank()  # renumber display
        note.setObjectName("sheetLead")
        note.setWordWrap(True)
        root.addWidget(note)
        if not ties:
            self._refresh_rank_labels()

    def eventFilter(self, obj, event):  # noqa: N802
        from PySide6.QtCore import QEvent

        if obj is self.list.viewport() and event.type() == QEvent.Type.Drop:
            result = super().eventFilter(obj, event)
            self._on_rank()
            return result
        return super().eventFilter(obj, event)

    def _levels_from_payload(self, payload) -> dict[str, int]:
        if isinstance(payload, dict) and payload:
            return {oid: int(payload.get(oid, i + 1)) for i, oid in enumerate(self.options)}
        return {oid: i + 1 for i, oid in enumerate(self.options)}

    def _refresh_rank_labels(self) -> None:
        for i in range(self.list.count()):
            item = self.list.item(i)
            oid = item.data(Qt.ItemDataRole.UserRole)
            item.setText(f"{i + 1}  {self.labels[oid]}")

    def _on_rank(self) -> None:
        self._refresh_rank_labels()
        ids = [self.list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.list.count())]
        self.changed.emit(ids)

    def _on_ties(self, levels: dict) -> None:
        self.changed.emit(levels)


class RankingTiesWidget(QWidget):
    """Draggable ranked list where dropping onto a row joins its rank."""

    changed = Signal(dict)

    def __init__(
        self,
        options: list[str],
        labels: dict[str, str],
        levels: dict[str, int],
        *,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.options = list(options)
        self.labels = labels
        self.levels = {oid: int(levels.get(oid, i + 1)) for i, oid in enumerate(options)}
        self._drag_oid: str | None = None
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(0, 0, 0, 0)
        self.root.setSpacing(8)
        self._rebuild()

    def _groups(self) -> list[tuple[int, list[str]]]:
        by_level: dict[int, list[str]] = {}
        for oid in self.options:
            level = self.levels[oid]
            by_level.setdefault(level, []).append(oid)
        return [(level, by_level[level]) for level in sorted(by_level)]

    def _renumber(self) -> None:
        groups = self._groups()
        new_levels: dict[str, int] = {}
        for i, (_, oids) in enumerate(groups, start=1):
            for oid in oids:
                new_levels[oid] = i
        self.levels = new_levels

    def _emit(self) -> None:
        self._renumber()
        self.changed.emit(dict(self.levels))
        self._rebuild()

    def _clear(self) -> None:
        while self.root.count():
            item = self.root.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

    def _rebuild(self) -> None:
        self._clear()
        for level, oids in self._groups():
            group = QFrame()
            group.setObjectName("card")
            group.setProperty("rankGroup", True)
            glay = QVBoxLayout(group)
            glay.setContentsMargins(0, 0, 0, 0)
            glay.setSpacing(0)
            for oid in oids:
                row = RankRow(oid, self.labels[oid], level, self)
                glay.addWidget(row)
            self.root.addWidget(group)
        self.root.addStretch(1)

    def begin_drag(self, oid: str) -> None:
        self._drag_oid = oid

    def drop_on(self, target_oid: str) -> None:
        if not self._drag_oid or self._drag_oid == target_oid:
            self._drag_oid = None
            return
        # Join target's rank
        self.levels[self._drag_oid] = self.levels[target_oid]
        self._drag_oid = None
        self._emit()

    def drop_as_new_before(self, target_level: int) -> None:
        if not self._drag_oid:
            return
        # Split: give dragged item a unique level just before target_level
        dragged = self._drag_oid
        self._drag_oid = None
        # Shift levels >= target up, place dragged at target
        for oid, level in list(self.levels.items()):
            if oid == dragged:
                continue
            if level >= target_level:
                self.levels[oid] = level + 1
        self.levels[dragged] = target_level
        self._emit()

    def drop_split_after(self, after_level: int) -> None:
        if not self._drag_oid:
            return
        dragged = self._drag_oid
        self._drag_oid = None
        for oid, level in list(self.levels.items()):
            if oid == dragged:
                continue
            if level > after_level:
                self.levels[oid] = level + 1
        self.levels[dragged] = after_level + 1
        self._emit()


class RankRow(QFrame):
    def __init__(self, oid: str, name: str, level: int, owner: RankingTiesWidget) -> None:
        super().__init__(owner)
        self.oid = oid
        self.owner = owner
        self.setAcceptDrops(True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        handle = QLabel("⋮⋮")
        handle.setObjectName("sheetLead")
        ord_lbl = QLabel(str(level))
        ord_lbl.setFixedSize(28, 28)
        ord_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ord_lbl.setStyleSheet(
            "background: #e4f2ed; color: #0e6b56; border-radius: 8px; font-weight: 700;"
        )
        name_lbl = QLabel(name)
        name_lbl.setStyleSheet("font-weight: 650;")
        lay.addWidget(handle)
        lay.addWidget(ord_lbl)
        lay.addWidget(name_lbl, 1)
        # Split control: move this item out of a tie group to its own rank below
        split = QPushButton("Split")
        split.setFlat(True)
        split.setObjectName("sheetLead")
        split.clicked.connect(self._split)
        lay.addWidget(split)

    def _split(self) -> None:
        # If tied with others, give this item the next level after current
        same = [oid for oid, lv in self.owner.levels.items() if lv == self.owner.levels[self.oid]]
        if len(same) <= 1:
            return
        self.owner.begin_drag(self.oid)
        self.owner.drop_split_after(self.owner.levels[self.oid])

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.owner.begin_drag(self.oid)
            drag = QDrag(self)
            mime = QMimeData()
            mime.setText(self.oid)
            drag.setMimeData(mime)
            drag.exec(Qt.DropAction.MoveAction)
        else:
            super().mousePressEvent(event)

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasText():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:  # noqa: N802
        self.owner.drop_on(self.oid)
        event.acceptProposedAction()


class PriorityBars(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(0, 0, 0, 0)
        self.root.setSpacing(10)
        self.empty = QLabel("Priorities appear when a comparison is complete enough to score.")
        self.empty.setObjectName("sheetLead")
        self.empty.setWordWrap(True)
        self.root.addWidget(self.empty)

    def set_priorities(self, items: list[tuple[str, float]]) -> None:
        while self.root.count():
            item = self.root.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        if not items:
            self.empty = QLabel("Priorities appear when a comparison is complete enough to score.")
            self.empty.setObjectName("sheetLead")
            self.empty.setWordWrap(True)
            self.root.addWidget(self.empty)
            return
        for name, value in items:
            row = QWidget()
            lay = QVBoxLayout(row)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(4)
            top = QHBoxLayout()
            name_lbl = QLabel(name)
            name_lbl.setStyleSheet("font-weight: 650;")
            val_lbl = QLabel(f"{value:.3f}")
            val_lbl.setObjectName("sheetLead")
            top.addWidget(name_lbl)
            top.addStretch(1)
            top.addWidget(val_lbl)
            lay.addLayout(top)
            bar = PriorityBar(value)
            lay.addWidget(bar)
            self.root.addWidget(row)
        self.root.addStretch(1)


class PriorityBar(QWidget):
    def __init__(self, value: float, parent=None) -> None:
        super().__init__(parent)
        self.value = max(0.0, min(1.0, float(value)))
        self.setFixedHeight(8)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#ece8e0"))
        painter.drawRoundedRect(self.rect(), 4, 4)
        fill = self.rect()
        fill.setWidth(max(2, int(self.width() * self.value)))
        painter.setBrush(QColor("#0e6b56"))
        painter.drawRoundedRect(fill, 4, 4)
        painter.end()
