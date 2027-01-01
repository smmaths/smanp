"""Desktop options and results for the node sensitivity analysis."""

from __future__ import annotations


from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg

from matplotlib.figure import Figure

from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QLabel,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from smanp.plugin.widgets import hint, lead, score_list, simple_table, title

EPS = 1e-5

ALT_COLORS = ["#0e6b56", "#b45309", "#1d4ed8", "#7c3aed", "#be123c", "#0f766e"]


def _sensitivity_chart(
    p_values: list[float],
    series: dict[str, list[float]],
    *,
    p0: float | None,
    p0_scores: dict[str, float] | None,
    parent=None,
) -> QWidget:
    fig = Figure(figsize=(5.2, 3.4), dpi=100, tight_layout=True)
    ax = fig.add_subplot(111)
    for i, (name, vals) in enumerate(series.items()):
        color = ALT_COLORS[i % len(ALT_COLORS)]
        ax.plot(p_values, vals, label=name, color=color, linewidth=1.8)
        if p0 is not None and p0_scores is not None and name in p0_scores:
            ax.scatter(
                [p0], [p0_scores[name]], color=color, s=36, zorder=5, edgecolors="#111"
            )
    if p0 is not None:
        ax.axvline(
            p0, color="#9a948a", linestyle="--", linewidth=1.0, label=f"p₀={p0:g}"
        )
    ax.set_xlabel("p")
    ax.set_ylabel("Alternative score")
    ax.set_xlim(0.0, 1.0)
    ax.set_ylim(0.0, 1.0)
    ax.grid(True, alpha=0.25)
    ax.legend(loc="best", fontsize=8)
    canvas = FigureCanvasQTAgg(fig)
    canvas.setMinimumHeight(300)
    canvas.setMinimumWidth(160)
    canvas.setSizePolicy(
        QSizePolicy.Policy.Expanding, QSizePolicy.Policy.MinimumExpanding
    )
    return canvas


class Presentation:
    def __init__(self, plugin):
        self.plugin = plugin

    def options_widget(self, api, options, *, on_change, parent=None):
        opts = self.plugin.validate_options(options)
        wrap = QWidget(parent)
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)

        names = [n["name"] for n in api.node_order()]
        alt_names = [n.name for n in api.alternatives()]

        node = QComboBox()
        node.addItems(names)
        if opts["node"] in names:
            node.setCurrentText(opts["node"])

        mode = QComboBox()
        mode.addItem("Fixed p₀", "fixed")
        mode.addItem("Smart (continuous alt)", "smart")
        mode.addItem("Original weights", "original")
        midx = mode.findData(opts["p0_mode"])
        if midx >= 0:
            mode.setCurrentIndex(midx)

        p0_label = QLabel("Fixed p₀ value")
        p0 = QDoubleSpinBox()
        p0.setRange(EPS, 1.0 - EPS)
        p0.setDecimals(4)
        p0.setSingleStep(0.05)
        p0.setValue(opts["p0_value"])

        smart_label = QLabel("Smart alternative")
        smart = QComboBox()
        smart.addItems(alt_names)
        if opts["smart_alt"] in alt_names:
            smart.setCurrentText(opts["smart_alt"])
        elif alt_names:
            smart.setCurrentIndex(0)

        steps = QSpinBox()
        steps.setRange(2, 501)
        steps.setValue(opts["steps"])

        def _sync_mode_widgets() -> None:
            m = mode.currentData()
            p0_label.setVisible(m == "fixed")
            p0.setVisible(m == "fixed")
            smart_label.setVisible(m == "smart")
            smart.setVisible(m == "smart")

        def _emit() -> None:
            on_change(
                {
                    "node": node.currentText(),
                    "p0_mode": mode.currentData(),
                    "p0_value": p0.value(),
                    "smart_alt": smart.currentText(),
                    "steps": steps.value(),
                }
            )

        node.currentIndexChanged.connect(lambda _i: _emit())
        mode.currentIndexChanged.connect(lambda _i: (_sync_mode_widgets(), _emit()))
        p0.valueChanged.connect(lambda _v: _emit())
        smart.currentIndexChanged.connect(lambda _i: _emit())
        steps.valueChanged.connect(lambda _v: _emit())

        lay.addWidget(QLabel("Node to sweep"))
        lay.addWidget(node)
        lay.addWidget(QLabel("p₀ mode"))
        lay.addWidget(mode)
        lay.addWidget(p0_label)
        lay.addWidget(p0)
        lay.addWidget(smart_label)
        lay.addWidget(smart)
        lay.addWidget(QLabel("Points (p = 0 … 1−ε)"))
        lay.addWidget(steps)
        lay.addWidget(
            hint("Default 101 points (Δp = 0.01). Final p is 1−ε, never exactly 1.")
        )
        _sync_mode_widgets()
        lay.addStretch(1)
        return wrap

    def result_widget(self, api, result, *, expanded, parent=None):
        del api
        wrap = QWidget(parent)
        wrap.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        if not result:
            lay.addWidget(hint("Run the analysis to see sensitivity results."))
            return wrap

        lay.addWidget(title(f"{result['node']} sensitivity"))
        p0 = result.get("p0")
        mode = result.get("p0_mode", "fixed")
        if p0 is not None:
            p0_txt = f"p₀={p0:g} ({mode})"
        else:
            p0_txt = f"p₀ mode={mode}"
        lay.addWidget(
            lead(
                f"Synthesizer “{result['synthesizer_name']}” · {p0_txt} · "
                f"{len(result.get('p_values') or [])} points."
            )
        )

        series = result.get("series") or {}
        if series and result.get("p_values"):
            lay.addWidget(
                _sensitivity_chart(
                    result["p_values"],
                    series,
                    p0=result.get("p0"),
                    p0_scores=result.get("p0_scores"),
                    parent=wrap,
                ),
                stretch=1,
            )

        lay.addWidget(hint("Markers are scores at p₀; dashed line marks p₀."))
        if result.get("p0_scores"):
            lay.addWidget(score_list(result["rows"]))

        if expanded and result.get("table"):
            headers = result["table"][0]
            rows = result["table"][1:]
            lay.addWidget(simple_table(headers, rows))
        elif not expanded:
            lay.addWidget(hint("Expand for the full p-sweep table."))
        return wrap
