"""Desktop editors are hosted later. These classes keep the package loadable."""

from PySide6.QtWidgets import QLabel, QVBoxLayout

from smanp.plugin.ui import Editor


class _Placeholder(Editor):
    title = "Editor"

    def build(self):
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(self.title))

    def load(self, payload):
        return None


class PairwiseEditor(_Placeholder):
    title = "Pairwise"


class SimplifiedEditor(_Placeholder):
    title = "Simplified pairwise"


class DirectEditor(_Placeholder):
    title = "Direct"


class RatingsEditor(_Placeholder):
    title = "Ratings"


class RankingEditor(_Placeholder):
    title = "Ranking"


class RankingTiesEditor(_Placeholder):
    title = "Ranking with ties"
