"""Drag the options into order, best at the top."""

from PySide6.QtWidgets import QAbstractItemView, QListWidget, QListWidgetItem, QVBoxLayout

from smanp.plugin.ui import Editor


class RocEditor(Editor):
    def build(self):
        layout = QVBoxLayout(self)
        self.list = QListWidget(self)
        self.list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.list.model().rowsMoved.connect(self._changed)
        layout.addWidget(self.list)

    def load(self, payload):
        self.list.clear()
        names = {option.id: option.name for option in self.ctx.options}
        order = list(payload or [option.id for option in self.ctx.options])
        for option_id in order:
            if option_id in names:
                item = QListWidgetItem(names[option_id])
                item.setData(256, option_id)
                self.list.addItem(item)
        for option in self.ctx.options:
            if option.id not in order:
                item = QListWidgetItem(option.name)
                item.setData(256, option.id)
                self.list.addItem(item)

    def _changed(self, *_args):
        order = [
            self.list.item(index).data(256) for index in range(self.list.count())
        ]
        self.commit(order)
