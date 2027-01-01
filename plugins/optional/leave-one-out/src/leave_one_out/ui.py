"""Heat map of view points by alternatives. Calculation stays in analysis.py."""

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtWidgets import QVBoxLayout

from smanp.plugin.ui import ResultView


class HeatMap(ResultView):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        self.figure = Figure(figsize=(5.2, 3.4), dpi=100, tight_layout=True)
        self.canvas = FigureCanvasQTAgg(self.figure)
        layout.addWidget(self.canvas)

    def show_result(self, result, expanded):
        self.figure.clear()
        axis = self.figure.add_subplot(111)
        rows = (result or {}).get("rows") or []
        baseline = (result or {}).get("baseline") or {}
        names = list(baseline)
        if not rows or not names:
            axis.set_axis_off()
            axis.text(0.5, 0.5, "Run Leave-One-Out to see the heat map.", ha="center")
            self.canvas.draw_idle()
            return
        grid = []
        labels = []
        for row in rows:
            labels.append(str(row.get("view_point", "")))
            grid.append(
                [
                    abs(float((row.get("scores") or {}).get(name, 0.0)) - float(baseline.get(name, 0.0)))
                    for name in names
                ]
            )
        image = axis.imshow(grid, aspect="auto", cmap="Blues")
        axis.set_xticks(range(len(names)))
        axis.set_xticklabels(names, rotation=30, ha="right")
        axis.set_yticks(range(len(labels)))
        axis.set_yticklabels(labels)
        if expanded:
            self.figure.colorbar(image, ax=axis, fraction=0.046)
        axis.set_title("Absolute score change after leaving out one view point")
        self.canvas.draw_idle()
