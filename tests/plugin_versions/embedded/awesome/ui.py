"""A single editable score drives a two-option comparison."""

from importlib.resources import files

from PySide6.QtWidgets import QFormLayout, QSpinBox, QWidget

from .method import Awesome


class AwesomeEditor(QWidget):
    def __init__(self, on_change):
        super().__init__()
        self.setWindowTitle(files(__package__).joinpath("title.txt").read_text(encoding="utf-8").strip())
        self.score = QSpinBox()
        self.score.setRange(1, 10)
        QFormLayout(self).addRow("A score (B = 1)", self.score)
        self.score.valueChanged.connect(lambda value: on_change(Awesome.payload(value, 1)))
