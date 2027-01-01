"""Desktop options and results for the rank stability analysis."""

from __future__ import annotations


from PySide6.QtWidgets import QComboBox, QLabel, QSpinBox, QVBoxLayout, QWidget

from smanp.plugin.widgets import hint, lead, simple_table, stat_row, title


class Presentation:
    def __init__(self, plugin):
        self.plugin = plugin

    def options_widget(self, api, options, *, on_change, parent=None):
        opts = self.plugin.validate_options(options)
        wrap = QWidget(parent)
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)
        alt = QComboBox()
        names = [n.name for n in api.alternatives()]
        alt.addItems(names)
        if opts["alternative"] in names:
            alt.setCurrentText(opts["alternative"])
        target = QComboBox()
        target.addItem("Any change", "any")
        target.addItem("Change for the better", "better")
        target.addItem("Change for the worse", "worse")
        ti = target.findData(opts["target"])
        if ti >= 0:
            target.setCurrentIndex(ti)
        better = QSpinBox()
        better.setRange(1, max(1, len(names)))
        better.setValue(min(opts["betterRank"], max(1, len(names))))
        worse = QSpinBox()
        worse.setRange(1, max(1, len(names)))
        worse.setValue(min(opts["worseRank"], max(1, len(names))))

        def _sync_enabled() -> None:
            better.setEnabled(target.currentData() == "better")
            worse.setEnabled(target.currentData() == "worse")

        def _emit() -> None:
            on_change(
                {
                    "alternative": alt.currentText(),
                    "target": target.currentData(),
                    "betterRank": better.value(),
                    "worseRank": worse.value(),
                }
            )

        alt.currentIndexChanged.connect(lambda _i: _emit())
        target.currentIndexChanged.connect(lambda _i: (_sync_enabled(), _emit()))
        better.valueChanged.connect(lambda _v: _emit())
        worse.valueChanged.connect(lambda _v: _emit())
        _sync_enabled()
        lay.addWidget(QLabel("Alternative"))
        lay.addWidget(alt)
        lay.addWidget(QLabel("Rank target"))
        lay.addWidget(target)
        lay.addWidget(QLabel("At least rank N"))
        lay.addWidget(better)
        lay.addWidget(QLabel("Rank M or worse"))
        lay.addWidget(worse)
        lay.addWidget(hint("stability% = 100 × (δ / 0.5); δ = min |p−0.5| over nodes."))
        lay.addStretch(1)
        return wrap

    def result_widget(self, api, result, *, expanded, parent=None):
        wrap = QWidget(parent)
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)
        if not result:
            lay.addWidget(hint("Run the analysis to see rank stability."))
            return wrap
        lay.addWidget(title(f"{result['alternative']} rank stability"))
        lay.addWidget(
            lead(
                f"Synthesizer “{result['synthesizer_name']}” · {result['target_label']}."
            )
        )
        lay.addWidget(
            stat_row(
                [
                    ("Stability", f"{result['stability_pct']:.0f}%"),
                    ("Critical node", str(result.get("critical_node") or "—")),
                    ("|Δp|", f"{result['delta']:.3f}"),
                ]
            )
        )
        if expanded:
            rows = [
                [n["name"], f"{n['delta']:.3f}", f"{n['stability_pct']:.0f}%"]
                for n in result["nodes"]
            ]
            lay.addWidget(simple_table(["Node", "Required |Δp|", "If sole"], rows))
        else:
            lay.addWidget(hint("Expand for per-node |Δp| from p₀=0.5."))
        lay.addStretch(1)
        return wrap
