from __future__ import annotations

from typing import Any

import numpy as np
from PySide6.QtWidgets import (
    QDoubleSpinBox,
    QLabel,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from smanp.analysis.base import AnalysisType
from smanp.analysis.context import (
    limit_alt_scores,
    ranks_from_scores,
    renormalize_columns,
    resolve_synthesizer,
    scaled_supermatrix,
)
from smanp.analysis.widgets import hint, lead, score_list, simple_table, stat_row, title


class SupermatrixMonteCarlo(AnalysisType):
    id = "monte_carlo"
    name = "Supermatrix Monte Carlo"
    description = (
        "Perturb each supermatrix entry by up to noise %, renormalize columns, "
        "then take the limit each trial."
    )
    requires_synthesizer = True

    def default_options(self) -> dict[str, Any]:
        return {"trials": 200, "noisePct": 10.0, "seed": 42}

    def validate_options(self, options: dict[str, Any]) -> dict[str, Any]:
        out = self.default_options()
        out.update(options or {})
        out["trials"] = max(1, int(out.get("trials", 200)))
        out["noisePct"] = max(0.0, float(out.get("noisePct", 10.0)))
        out["seed"] = int(out.get("seed", 42))
        return out

    def run(self, api: Any, *, synthesizer_id: str | None, options: dict[str, Any]) -> dict[str, Any]:
        opts = self.validate_options(options)
        syn = resolve_synthesizer(api, synthesizer_id)
        base = scaled_supermatrix(api, syn.id)
        baseline = limit_alt_scores(api, syn.id, base)
        rng = np.random.default_rng(opts["seed"])
        noise = opts["noisePct"] / 100.0
        alt_names = [n.name for n in api.decision.root.alternatives_cluster().nodes]
        wins = {n: 0 for n in alt_names}
        samples: dict[str, list[float]] = {n: [] for n in alt_names}
        trials = opts["trials"]
        for _ in range(trials):
            mat = base.copy()
            mask = np.abs(mat) > 1e-15
            u = rng.uniform(-noise, noise, size=mat.shape)
            mat = np.where(mask, mat * (1.0 + u), mat)
            mat = renormalize_columns(mat)
            scores = limit_alt_scores(api, syn.id, mat)
            for n in alt_names:
                samples[n].append(float(scores.get(n, 0.0)))
            if scores:
                winner = max(scores.items(), key=lambda kv: (kv[1], kv[0]))[0]
                if winner in wins:
                    wins[winner] += 1

        means = {
            n: float(np.mean(samples[n])) if samples[n] else 0.0 for n in alt_names
        }
        stds = {
            n: float(np.std(samples[n])) if samples[n] else 0.0 for n in alt_names
        }
        lows = {
            n: float(np.min(samples[n])) if samples[n] else 0.0 for n in alt_names
        }
        highs = {
            n: float(np.max(samples[n])) if samples[n] else 0.0 for n in alt_names
        }
        win_pct = {n: 100.0 * wins[n] / trials if trials else 0.0 for n in alt_names}
        ranked = sorted(baseline.items(), key=lambda kv: (-kv[1], kv[0]))
        rows = [
            {
                "rank": i + 1,
                "name": n,
                "score": float(baseline.get(n, 0.0)),
                "low": lows[n],
                "high": highs[n],
                "mean": means[n],
                "std": stds[n],
            }
            for i, (n, _) in enumerate(ranked)
        ]
        return {
            "trials": trials,
            "noise_pct": opts["noisePct"],
            "seed": opts["seed"],
            "baseline": {n: float(baseline.get(n, 0.0)) for n in alt_names},
            "means": means,
            "stds": stds,
            "lows": lows,
            "highs": highs,
            "win_pct": win_pct,
            "rows": rows,
            "synthesizer_id": syn.id,
            "synthesizer_name": syn.name,
            "baseline_ranks": ranks_from_scores(baseline),
        }

    def options_widget(self, api, options, *, on_change, parent=None):
        opts = self.validate_options(options)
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
            on_change({"trials": trials.value(), "noisePct": noise.value(), "seed": seed.value()})

        trials.valueChanged.connect(lambda _v: _emit())
        noise.valueChanged.connect(lambda _v: _emit())
        seed.valueChanged.connect(lambda _v: _emit())
        lay.addWidget(QLabel("Trials"))
        lay.addWidget(trials)
        lay.addWidget(QLabel("Noise"))
        lay.addWidget(noise)
        lay.addWidget(
            hint("Max % change per nonzero entry (±). Zeros stay zero; then column-renormalize → limit.")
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
