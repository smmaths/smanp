from PySide6.QtWidgets import QLabel, QVBoxLayout

from smanp.plugin.ui import Editor


class AwesomeEditor(Editor):
    def build(self):
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Awesome 2.0 editor"))

    def load(self, payload):
        return None
