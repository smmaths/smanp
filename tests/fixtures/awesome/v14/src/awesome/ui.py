from PySide6.QtWidgets import QLabel, QVBoxLayout

from smanp.plugin.ui import Editor


class AwesomeEditor(Editor):
    def build(self):
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Awesome 1.4 editor"))

    def load(self, payload):
        return None
