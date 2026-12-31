"""A spin box per option. The title comes from this release's resource file."""

from importlib.resources import files

from PySide6.QtWidgets import QFormLayout, QSpinBox

from smanp.plugin.ui import Editor

from .method import Awesome


class AwesomeEditor(Editor):
    def build(self):
        self.setWindowTitle(
            files(__package__).joinpath("title.txt").read_text(encoding="utf-8").strip()
        )
        form = QFormLayout(self)
        self.fields = {}
        for option in self.ctx.options:
            box = QSpinBox(self)
            box.setRange(1, 10)
            box.valueChanged.connect(self._changed)
            form.addRow(option.name, box)
            self.fields[option.id] = box
        self.method = Awesome

    def load(self, payload):
        for key, box in self.fields.items():
            box.setValue(int((payload or {}).get(key, 1)))

    def _changed(self, _value=None):
        self.commit({key: box.value() for key, box in self.fields.items()})
