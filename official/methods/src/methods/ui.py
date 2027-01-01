"""Desktop editors for the first-party prioritizers. Calculations stay in the method modules."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from smanp.plugin.ui import Editor

SAATY = [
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


def _pairs(option_ids):
    ids = list(option_ids)
    for i, left in enumerate(ids):
        for right in ids[i + 1 :]:
            yield left, right


def _nearest(value, choices):
    return min(choices, key=lambda item: abs(item[0] - value))[0]


class PairwiseEditor(Editor):
    def build(self):
        layout = QVBoxLayout(self)
        grid = QGridLayout()
        names = {option.id: option.name for option in self.ctx.options}
        ids = list(self.ctx.option_ids)
        grid.addWidget(QLabel("Row vs column"), 0, 0)
        for column, option_id in enumerate(ids):
            grid.addWidget(QLabel(names[option_id]), 0, column + 1)
        self.combos = {}
        for row, left in enumerate(ids):
            grid.addWidget(QLabel(names[left]), row + 1, 0)
            for column, right in enumerate(ids):
                if row == column:
                    grid.addWidget(QLabel("1"), row + 1, column + 1)
                    continue
                if row > column:
                    grid.addWidget(QLabel("—"), row + 1, column + 1)
                    continue
                combo = QComboBox(self)
                for value, text in SAATY:
                    combo.addItem(text, value)
                combo.currentIndexChanged.connect(self._changed)
                grid.addWidget(combo, row + 1, column + 1)
                self.combos[(left, right)] = combo
        layout.addLayout(grid)
        note = QLabel("Upper triangle only. Reciprocal cells stay implied.")
        note.setWordWrap(True)
        layout.addWidget(note)

    def load(self, payload):
        payload = payload or {}
        for (left, right), combo in self.combos.items():
            current = float(payload.get(f"{left}|{right}", 1.0))
            nearest = _nearest(current, SAATY)
            index = combo.findData(nearest)
            combo.setCurrentIndex(index if index >= 0 else 4)

    def _changed(self, *_args):
        payload = {
            f"{left}|{right}": float(combo.currentData())
            for (left, right), combo in self.combos.items()
        }
        self.commit(payload)


class SimplifiedEditor(Editor):
    CODES = [
        (-2, "Strongly prefer first"),
        (-1, "Prefer first"),
        (0, "Equal"),
        (1, "Prefer second"),
        (2, "Strongly prefer second"),
    ]

    def build(self):
        layout = QVBoxLayout(self)
        names = {option.id: option.name for option in self.ctx.options}
        self.combos = {}
        for left, right in _pairs(self.ctx.option_ids):
            row = QWidget(self)
            form = QFormLayout(row)
            combo = QComboBox(row)
            for code, label in self.CODES:
                combo.addItem(label, code)
            combo.currentIndexChanged.connect(self._changed)
            form.addRow(f"{names[left]} vs {names[right]}", combo)
            layout.addWidget(row)
            self.combos[(left, right)] = combo
        note = QLabel("Prefer maps to 3 and strongly prefer maps to 7 unless the decision settings say otherwise.")
        note.setWordWrap(True)
        layout.addWidget(note)

    def load(self, payload):
        payload = payload or {}
        for (left, right), combo in self.combos.items():
            current = int(payload.get(f"{left}|{right}", 0))
            index = combo.findData(current)
            combo.setCurrentIndex(index if index >= 0 else 2)

    def _changed(self, *_args):
        payload = {
            f"{left}|{right}": int(combo.currentData())
            for (left, right), combo in self.combos.items()
        }
        self.commit(payload)


class DirectEditor(Editor):
    def build(self):
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.fields = {}
        for option in self.ctx.options:
            spin = QDoubleSpinBox(self)
            spin.setRange(0, 1e9)
            spin.setDecimals(4)
            spin.valueChanged.connect(self._changed)
            form.addRow(option.name, spin)
            self.fields[option.id] = spin
        layout.addLayout(form)
        note = QLabel("Enter a non-negative score for each option. Only the ratios matter.")
        note.setWordWrap(True)
        layout.addWidget(note)

    def load(self, payload):
        payload = payload or {}
        for option_id, spin in self.fields.items():
            spin.setValue(float(payload.get(option_id, 0.0)))

    def _changed(self, *_args):
        self.commit({option_id: spin.value() for option_id, spin in self.fields.items()})


class RatingsEditor(Editor):
    def build(self):
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.fields = {}
        words = sorted(self.ctx.rating_scales, key=lambda word: (-self.ctx.rating_scales[word], word))
        for option in self.ctx.options:
            combo = QComboBox(self)
            for word in words:
                combo.addItem(word, word)
            combo.currentIndexChanged.connect(self._changed)
            form.addRow(option.name, combo)
            self.fields[option.id] = combo
        layout.addLayout(form)
        note = QLabel("Each option gets one word from the decision rating scale.")
        note.setWordWrap(True)
        layout.addWidget(note)

    def load(self, payload):
        payload = payload or {}
        for option_id, combo in self.fields.items():
            current = str(payload.get(option_id, combo.itemData(0) or ""))
            index = combo.findData(current)
            if index >= 0:
                combo.setCurrentIndex(index)

    def _changed(self, *_args):
        payload = {}
        for option_id, combo in self.fields.items():
            word = combo.currentData()
            if word:
                payload[option_id] = word
        if len(payload) == len(self.fields):
            self.commit(payload)


class RankingEditor(Editor):
    def build(self):
        layout = QVBoxLayout(self)
        self.list = QListWidget(self)
        self.list.setDragDropMode(QListWidget.DragDropMode.InternalMove)
        self.list.model().rowsMoved.connect(self._changed)
        layout.addWidget(self.list)
        note = QLabel("Drag from best (top) to worst. Ties are not allowed.")
        note.setWordWrap(True)
        layout.addWidget(note)

    def load(self, payload):
        self.list.clear()
        names = {option.id: option.name for option in self.ctx.options}
        order = list(payload or self.ctx.option_ids)
        seen = set()
        for option_id in order:
            if option_id in names and option_id not in seen:
                item = QListWidgetItem(names[option_id])
                item.setData(Qt.ItemDataRole.UserRole, option_id)
                self.list.addItem(item)
                seen.add(option_id)
        for option in self.ctx.options:
            if option.id not in seen:
                item = QListWidgetItem(option.name)
                item.setData(Qt.ItemDataRole.UserRole, option.id)
                self.list.addItem(item)

    def _changed(self, *_args):
        order = [
            self.list.item(index).data(Qt.ItemDataRole.UserRole)
            for index in range(self.list.count())
        ]
        self.commit(order)


class RankingTiesEditor(Editor):
    def build(self):
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.fields = {}
        limit = max(len(self.ctx.option_ids), 1)
        for option in self.ctx.options:
            spin = QSpinBox(self)
            spin.setRange(1, limit)
            spin.valueChanged.connect(self._changed)
            form.addRow(option.name, spin)
            self.fields[option.id] = spin
        layout.addLayout(form)
        note = QLabel("Level 1 is best. Options may share a level.")
        note.setWordWrap(True)
        layout.addWidget(note)

    def load(self, payload):
        payload = payload or {}
        for index, option_id in enumerate(self.ctx.option_ids, start=1):
            self.fields[option_id].setValue(int(payload.get(option_id, index)))

    def _changed(self, *_args):
        self.commit({option_id: spin.value() for option_id, spin in self.fields.items()})
