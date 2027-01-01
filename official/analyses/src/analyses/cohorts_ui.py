"""Desktop options and results for the cohorts analysis."""

from __future__ import annotations

from typing import Any


from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg

from matplotlib.figure import Figure

from PySide6.QtWidgets import QComboBox, QLabel, QSizePolicy, QVBoxLayout, QWidget


from smanp.plugin.widgets import hint, lead, simple_table, title

COHORT_COLORS = ["#0e6b56", "#b45309", "#1d4ed8", "#7c3aed", "#be123c"]


def _pca_scatter(
    points: list[dict[str, Any]], explained: list[float], parent=None
) -> QWidget:
    fig = Figure(figsize=(4.2, 3.2), dpi=100, tight_layout=True)
    ax = fig.add_subplot(111)
    seen: dict[int, str] = {}
    for p in points:
        idx = int(p["cohort_index"])
        color = COHORT_COLORS[idx % len(COHORT_COLORS)]
        label = p.get("cohort_id") or chr(ord("A") + idx)
        ax.scatter(
            p["pc1"],
            p["pc2"],
            c=color,
            s=55,
            zorder=3,
            label=label if idx not in seen else None,
        )
        seen[idx] = label
    if seen:
        ax.legend(title="Cohort", fontsize=7, loc="best")
    ax.margins(0.18)
    ev = explained + [0.0, 0.0]
    ax.set_xlabel(f"PC1 ({100 * ev[0]:.0f}%)")
    ax.set_ylabel(f"PC2 ({100 * ev[1]:.0f}%)")
    ax.set_title("Perspective cohorts (PCA)")
    ax.axhline(0, color="#d0cbc2", linewidth=0.8)
    ax.axvline(0, color="#d0cbc2", linewidth=0.8)
    ax.grid(True, alpha=0.25)
    canvas = FigureCanvasQTAgg(fig)
    canvas.setMinimumHeight(260)
    canvas.setMinimumWidth(160)
    canvas.setSizePolicy(
        QSizePolicy.Policy.Expanding, QSizePolicy.Policy.MinimumExpanding
    )
    return canvas


class Presentation:
    def __init__(self, plugin):
        self.plugin = plugin

    def options_widget(self, api, options, *, on_change, parent=None):
        del api
        opts = self.plugin.validate_options(options)
        wrap = QWidget(parent)
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)
        kbox = QComboBox()
        kbox.addItem("Auto (silhouette)", "auto")
        for k in (2, 3, 4):
            kbox.addItem(f"{k} cohorts", k)
        idx = kbox.findData(opts["n_clusters"])
        if idx >= 0:
            kbox.setCurrentIndex(idx)
        kbox.currentIndexChanged.connect(
            lambda _i: on_change({"n_clusters": kbox.currentData()})
        )
        lay.addWidget(QLabel("Number of cohorts"))
        lay.addWidget(kbox)
        lay.addWidget(
            hint(
                "Ward clustering on standardized local priorities; PCA scatter for display. "
                "No synthesizer."
            )
        )
        lay.addStretch(1)
        return wrap

    def result_widget(self, api, result, *, expanded, parent=None):
        del api
        wrap = QWidget(parent)
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)
        if not result:
            lay.addWidget(hint("Run the analysis to see cohorts."))
            return wrap

        k = result.get("n_clusters", 0)
        req = result.get("n_clusters_requested", "auto")
        lay.addWidget(title(f"{k} cohort{'s' if k != 1 else ''}"))
        ev = result.get("explained_variance_ratio") or [0.0, 0.0]
        lay.addWidget(
            lead(
                f"Ward agglomerative · PCA ({100 * ev[0]:.0f}% / {100 * ev[1]:.0f}% var) · "
                f"k requested: {req}."
            )
        )

        points = result.get("points") or []
        if points:
            lay.addWidget(_pca_scatter(points, ev, parent=wrap))

        rows = [
            [c["id"], ", ".join(c["members"]), c.get("notes", "")]
            for c in result.get("cohorts", [])
        ]
        lay.addWidget(simple_table(["Cohort", "Members", "Notes"], rows))

        if expanded and result.get("distances"):
            drows = [
                [d["a"], d["b"], f"{d['distance']:.3f}"] for d in result["distances"]
            ]
            lay.addWidget(simple_table(["A", "B", "Distance (scaled)"], drows))
        elif not expanded:
            lay.addWidget(
                hint("Expand for pairwise distances in scaled feature space.")
            )
        lay.addStretch(1)
        return wrap
