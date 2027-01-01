"""Desktop options and results for the monte carlo analysis."""

from __future__ import annotations


from PySide6.QtWidgets import (
    QDoubleSpinBox,
    QLabel,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from smanp.plugin.widgets import hint, lead, score_list, simple_table, stat_row, title


class Presentation:
    def __init__(self, plugin):
        self.plugin = plugin

    def options_widget(self, api, options, *, on_change, parent=None):
        opts = self.plugin.validate_options(options)
        wrap = QWidget(parent)
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)
        trials = QSpinBox()
        trials.setRange(1, 10000)
        trials.setValue(opts["trials"])
        noise = QDoubleSpinBox()
        noise.setRange(0.1, 100.0)
        noise.setDecimals(1)
        noise.setSuffix(" %")
        noise.setValue(opts["noisePct"])
        seed = QSpinBox()
        seed.setRange(0, 2_000_000_000)
        seed.setValue(opts["seed"])

        def _emit() -> None:
            on_change(
                {
                    "trials": trials.value(),
                    "noisePct": noise.value(),
                    "seed": seed.value(),
                }
            )

        trials.valueChanged.connect(lambda _v: _emit())
        noise.valueChanged.connect(lambda _v: _emit())
        seed.valueChanged.connect(lambda _v: _emit())
        lay.addWidget(QLabel("Trials"))
        lay.addWidget(trials)
        lay.addWidget(QLabel("Noise"))
        lay.addWidget(noise)
        lay.addWidget(
            hint(
                "Max % change per nonzero entry (±). Zeros stay zero; then column-renormalize → limit."
            )
        )
        lay.addWidget(QLabel("Seed"))
        lay.addWidget(seed)
        lay.addStretch(1)
        return wrap

    def result_widget(self, api, result, *, expanded, parent=None):
        wrap = QWidget(parent)
        wrap.setMinimumWidth(0)
        wrap.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)
        if not result:
            lay.addWidget(hint("Run the analysis to see Monte Carlo results."))
            return wrap
        lay.addWidget(title(f"{result['trials']} trials"))
        lay.addWidget(
            lead(
                f"Synthesizer “{result['synthesizer_name']}” · noise ±{result['noise_pct']}%."
            )
        )
        lay.addWidget(
            hint("Bars show initial priorities; whiskers are min–max across trials.")
        )
        lay.addWidget(score_list(result["rows"]))
        win_items = [
            (f"P({n} #1)", f"{result['win_pct'].get(n, 0.0):.0f}%")
            for n, _ in sorted(result["win_pct"].items(), key=lambda kv: -kv[1])[:3]
        ]
        lay.addWidget(stat_row(win_items or [("Trials", str(result["trials"]))]))
        if expanded:
            table_rows = [
                [
                    r["name"],
                    f"{r['score']:.4f}",
                    f"{r['mean']:.4f}",
                    f"{r['std']:.4f}",
                    f"{r['low']:.4f}",
                    f"{r['high']:.4f}",
                    f"{result['win_pct'].get(r['name'], 0.0):.1f}%",
                ]
                for r in result["rows"]
            ]
            lay.addWidget(
                simple_table(
                    ["Alternative", "Initial", "Mean", "Std", "Min", "Max", "P(#1)"],
                    table_rows,
                )
            )
            lay.addWidget(
                hint(
                    f"Each trial: ±{result['noise_pct']}% on nonzero entries, column renormalize, limit."
                )
            )
        else:
            lay.addWidget(hint("Expand for mean / std / min / max table."))
        lay.addStretch(1)
        return wrap
