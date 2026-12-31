"""A separate Qt editor keeps the formula usable in a headless process."""

from PySide6.QtWidgets import QFormLayout, QLineEdit

from smanp.plugin.ui import Editor


class CostEditor(Editor):
    def build(self):
        form = QFormLayout(self)
        self.fields = {}
        for option in self.ctx.options:
            field = QLineEdit(self)
            field.editingFinished.connect(self.save_costs)
            form.addRow(option.name, field)
            self.fields[option.id] = field

    def load(self, payload):
        for key, field in self.fields.items():
            field.setText(str((payload or {}).get(key, "")))

    def save_costs(self):
        draft = {key: field.text() for key, field in self.fields.items()}
        try:
            costs = {key: float(value) for key, value in draft.items()}
        except ValueError:
            self.set_draft(draft)
            return
        if not self.commit(costs):
            self.set_draft(draft)
