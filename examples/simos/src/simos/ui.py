"""Card list for Revised Simos. Best rank at the top."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from smanp.plugin.ui import Editor


class SimosEditor(Editor):
    def build(self):
        layout = QVBoxLayout(self)
        self.list = QListWidget(self)
        self.list.setDragDropMode(QListWidget.DragDropMode.InternalMove)
        self.list.model().rowsMoved.connect(self._changed)
        layout.addWidget(self.list)
        self.ties = {}
        self.gaps = []
        self.gap_host = QWidget(self)
        self.gap_layout = QVBoxLayout(self.gap_host)
        self.gap_layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.gap_host)
        form = QFormLayout()
        self.ratio = QDoubleSpinBox(self)
        self.ratio.setRange(1.01, 100)
        self.ratio.setValue(4)
        self.ratio.valueChanged.connect(self._changed)
        form.addRow("z", self.ratio)
        layout.addLayout(form)
        note = QLabel(
            "Drag cards from most important to least. Tick a card to tie it "
            "with the card above. White cards sit between ranks."
        )
        note.setWordWrap(True)
        layout.addWidget(note)

    def load(self, payload):
        payload = payload or {}
        self.list.clear()
        self.ties = {}
        names = {option.id: option.name for option in self.ctx.options}
        ranks = payload.get("ranks") or [[option.id] for option in self.ctx.options]
        for group in ranks:
            for index, option_id in enumerate(group):
                if option_id not in names:
                    continue
                item = QListWidgetItem()
                item.setData(Qt.ItemDataRole.UserRole, option_id)
                row = QWidget(self.list)
                box = QHBoxLayout(row)
                box.setContentsMargins(4, 2, 4, 2)
                box.addWidget(QLabel(names[option_id], row))
                tick = QCheckBox("Tie with card above", row)
                tick.setChecked(index > 0)
                tick.toggled.connect(self._changed)
                box.addWidget(tick)
                item.setSizeHint(row.sizeHint())
                self.list.addItem(item)
                self.list.setItemWidget(item, row)
                self.ties[option_id] = tick
        self._sync_tie_enabled()
        self._cards = list(payload.get("white_cards") or [])
        self.ratio.setValue(float(payload.get("z") or 4))
        self._rebuild_gaps()

    def _sync_tie_enabled(self):
        for index in range(self.list.count()):
            option_id = self.list.item(index).data(Qt.ItemDataRole.UserRole)
            tick = self.ties.get(option_id)
            if tick is None:
                continue
            tick.setEnabled(index > 0)
            if index == 0 and tick.isChecked():
                tick.blockSignals(True)
                tick.setChecked(False)
                tick.blockSignals(False)

    def _rebuild_gaps(self):
        while self.gap_layout.count():
            item = self.gap_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        groups = self._groups()
        self.gaps = []
        for index in range(max(len(groups) - 1, 0)):
            row = QWidget(self.gap_host)
            box = QHBoxLayout(row)
            box.setContentsMargins(0, 0, 0, 0)
            spin = QSpinBox(row)
            spin.setRange(0, 20)
            spin.setValue(int(self._cards[index]) if index < len(self._cards) else 0)
            spin.valueChanged.connect(self._changed)
            box.addWidget(QLabel(f"White cards after rank {index + 1}"))
            box.addWidget(spin)
            self.gap_layout.addWidget(row)
            self.gaps.append(spin)

    def _groups(self):
        groups = []
        current = []
        for index in range(self.list.count()):
            option_id = self.list.item(index).data(Qt.ItemDataRole.UserRole)
            tick = self.ties.get(option_id)
            tied = bool(index and tick is not None and tick.isChecked())
            if index and not tied:
                if current:
                    groups.append(current)
                current = [option_id]
            else:
                current.append(option_id)
        if current:
            groups.append(current)
        return groups

    def _changed(self, *_args):
        self._sync_tie_enabled()
        ranks = self._groups()
        cards = [int(spin.value()) for spin in self.gaps]
        if len(cards) != max(len(ranks) - 1, 0):
            self._cards = cards
            self._rebuild_gaps()
            cards = [int(spin.value()) for spin in self.gaps]
        self.commit({"ranks": ranks, "white_cards": cards, "z": float(self.ratio.value())})
