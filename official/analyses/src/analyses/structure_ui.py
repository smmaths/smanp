"""Desktop options and results for the structure analysis."""

from __future__ import annotations


from PySide6.QtWidgets import (
    QDoubleSpinBox,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from smanp.plugin.widgets import hint, lead, simple_table, stat_row, title


class Presentation:
    def __init__(self, plugin):
        self.plugin = plugin

    def options_widget(self, api, options, *, on_change, parent=None):
        opts = self.plugin.validate_options(options)
        wrap = QWidget(parent)
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)
        ins = QDoubleSpinBox()
        ins.setRange(0.1, 50.0)
        ins.setDecimals(1)
        ins.setSuffix(" %")
        ins.setValue(opts["insensitivePct"])
        sen = QDoubleSpinBox()
        sen.setRange(1.0, 100.0)
        sen.setDecimals(1)
        sen.setSuffix(" %")
        sen.setValue(opts["sensitivePct"])

        def _emit() -> None:
            on_change({"insensitivePct": ins.value(), "sensitivePct": sen.value()})

        ins.valueChanged.connect(lambda _v: _emit())
        sen.valueChanged.connect(lambda _v: _emit())
        lay.addWidget(QLabel("Insensitive cutoff"))
        lay.addWidget(ins)
        lay.addWidget(
            hint(
                "Raw change (p₀=0.5 → 0.25/0.75): insensitive if alt scores move less than this."
            )
        )
        lay.addWidget(QLabel("Sensitive cutoff"))
        lay.addWidget(sen)
        lay.addWidget(
            hint(
                "Sensitive if at least one alternative changes by at least this percent."
            )
        )
        lay.addStretch(1)
        return wrap

    def result_widget(self, api, result, *, expanded, parent=None):
        wrap = QWidget(parent)
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)
        if not result:
            lay.addWidget(hint("Run the analysis to see structure results."))
            return wrap
        kind = result["kind"]
        detail = (
            f"{result['levels']} levels"
            if kind == "hierarchy"
            else f"{result['connectivity_pct']:.1f}% connectivity"
        )
        lay.addWidget(
            title("Structure" if not expanded else f"{kind.title()} · {detail}")
        )
        lay.addWidget(
            lead(
                f"{kind.title()} · {detail} · synthesizer “{result['synthesizer_name']}”."
                if expanded
                else f"Synopsis · {kind.title()} ({detail}). Expand for node lists."
            )
        )
        lay.addWidget(
            stat_row(
                [
                    ("Kind", kind.title()),
                    ("Insensitive", str(len(result["insensitive"]))),
                    ("Sensitive", str(len(result["sensitive"]))),
                ]
            )
        )
        if expanded:
            lay.addWidget(QLabel("Insensitive nodes"))
            ins_rows = [
                [n["name"], f"{100 * n['max_alt_change']:.1f}%"]
                for n in result["insensitive"]
            ] or [["None", "—"]]
            lay.addWidget(simple_table(["Node", "Max |Δ|"], ins_rows))
            lay.addWidget(QLabel("Sensitive nodes"))
            sen_rows = [
                [n["name"], f"{100 * n['max_alt_change']:.1f}%"]
                for n in result["sensitive"]
            ] or [["None", "—"]]
            lay.addWidget(simple_table(["Node", "Max |Δ|"], sen_rows))
            all_rows = [
                [n["name"], f"{100 * n['max_alt_change']:.1f}%", n["class"]]
                for n in sorted(result["nodes"], key=lambda x: -x["max_alt_change"])
            ]
            lay.addWidget(simple_table(["Node", "Max |Δ|", "Class"], all_rows))
        else:
            lay.addWidget(
                hint(
                    f"Cutoffs {result['insensitive_pct']}% / {result['sensitive_pct']}% · "
                    "expand for lists."
                )
            )
        lay.addStretch(1)
        return wrap
