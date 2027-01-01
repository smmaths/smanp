"""Comparison grid for MACBETH. Calculation stays in scale.py."""

from PySide6.QtWidgets import QComboBox, QFormLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from smanp.plugin.ui import Editor

from .scale import CATEGORIES


def _pairs(option_ids):
    ids = list(option_ids)
    for i, left in enumerate(ids):
        for right in ids[i + 1 :]:
            yield left, right


def _range_categories(low, high):
    start = CATEGORIES.index(low)
    stop = CATEGORIES.index(high)
    if start > stop:
        start, stop = stop, start
    return list(CATEGORIES[start : stop + 1])


class MacbethEditor(Editor):
    def build(self):
        layout = QVBoxLayout(self)
        names = {option.id: option.name for option in self.ctx.options}
        self.fields = {}
        for left, right in _pairs(self.ctx.option_ids):
            row = QWidget(self)
            form = QFormLayout(row)
            relation = QComboBox(row)
            relation.addItem("Unanswered", None)
            relation.addItem("Equal", ("equal", None))
            relation.addItem(f"{names[left]} over {names[right]}", ("better", left))
            relation.addItem(f"{names[right]} over {names[left]}", ("better", right))
            low = QComboBox(row)
            high = QComboBox(row)
            for category in CATEGORIES:
                low.addItem(category, category)
                high.addItem(category, category)
            high.setCurrentIndex(len(CATEGORIES) - 1)
            for combo in (relation, low, high):
                combo.currentIndexChanged.connect(self._changed)
            cats = QWidget(row)
            cat_row = QHBoxLayout(cats)
            cat_row.setContentsMargins(0, 0, 0, 0)
            cat_row.addWidget(low)
            cat_row.addWidget(QLabel("to", cats))
            cat_row.addWidget(high)
            form.addRow(f"{names[left]} vs {names[right]}", relation)
            form.addRow("Hesitation", cats)
            layout.addWidget(row)
            self.fields[(left, right)] = (relation, low, high)
        note = QLabel("Choose equal, or which option is better and a neighbouring range of categories.")
        note.setWordWrap(True)
        layout.addWidget(note)

    def load(self, payload):
        pairs = (payload or {}).get("pairs") or {}
        for (left, right), (relation, low, high) in self.fields.items():
            judgment = pairs.get(f"{left}|{right}") or pairs.get(f"{right}|{left}")
            relation.setCurrentIndex(0)
            low.setCurrentIndex(0)
            high.setCurrentIndex(0)
            if not judgment:
                continue
            if judgment.get("equal"):
                relation.setCurrentIndex(1)
                continue
            better = judgment.get("better")
            relation.setCurrentIndex(2 if better == left else 3)
            categories = list(judgment.get("categories") or [CATEGORIES[0]])
            low.setCurrentIndex(CATEGORIES.index(categories[0]))
            high.setCurrentIndex(CATEGORIES.index(categories[-1]))

    def _changed(self, *_args):
        pairs = {}
        complete = True
        for (left, right), (relation, low, high) in self.fields.items():
            data = relation.currentData()
            if not data:
                complete = False
                continue
            if data[0] == "equal":
                pairs[f"{left}|{right}"] = {"equal": True}
            else:
                pairs[f"{left}|{right}"] = {
                    "better": data[1],
                    "categories": _range_categories(low.currentData(), high.currentData()),
                }
        self.commit({"pairs": pairs} if pairs else None)
        if not complete:
            return
