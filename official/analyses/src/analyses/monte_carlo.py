"""Perturb nonzero supermatrix entries, renormalize, and take the limit."""

from dataclasses import dataclass
from typing import Any

import numpy as np

from smanp.plugin import Analysis

from .matrix import ranks_from_scores, renormalize_columns


@dataclass(frozen=True)
class Options:
    trials: int = 200
    noisePct: float = 10.0
    seed: int = 42


class MonteCarlo(Analysis[Options]):
    name = "Supermatrix Monte Carlo"
    Options = Options
    requires_synthesizer = True

    description = (
        "Perturb each supermatrix entry by up to noise %, renormalize columns, "
        "then take the limit each trial."
    )
    presentation = "monte_carlo_ui:Presentation"

    def default_options(self) -> dict[str, Any]:
        return {"trials": 200, "noisePct": 10.0, "seed": 42}

    def validate_options(self, options: dict[str, Any]) -> dict[str, Any]:
        out = self.default_options()
        out.update(options or {})
        out["trials"] = max(1, int(out.get("trials", 200)))
        out["noisePct"] = max(0.0, float(out.get("noisePct", 10.0)))
        out["seed"] = int(out.get("seed", 42))
        return out

    def run(self, ctx, options):
        info = ctx.synthesizer_info()
        trials = max(1, int(options.trials))
        noise = max(0.0, float(options.noisePct)) / 100.0
        seed = int(options.seed)
        base = np.asarray(ctx.supermatrix(), dtype=float)
        baseline = ctx.limit_scores(base)
        rng = np.random.default_rng(seed)
        alt_names = [option.name for option in ctx.alternatives()]
        wins = {name: 0 for name in alt_names}
        samples = {name: [] for name in alt_names}
        for _ in range(trials):
            mat = base.copy()
            mask = np.abs(mat) > 1e-15
            u = rng.uniform(-noise, noise, size=mat.shape)
            mat = np.where(mask, mat * (1.0 + u), mat)
            mat = renormalize_columns(mat)
            scores = ctx.limit_scores(mat)
            for name in alt_names:
                samples[name].append(float(scores.get(name, 0.0)))
            if scores:
                winner = max(scores.items(), key=lambda kv: (kv[1], kv[0]))[0]
                if winner in wins:
                    wins[winner] += 1
        means = {
            n: float(np.mean(samples[n])) if samples[n] else 0.0 for n in alt_names
        }
        stds = {n: float(np.std(samples[n])) if samples[n] else 0.0 for n in alt_names}
        lows = {n: float(np.min(samples[n])) if samples[n] else 0.0 for n in alt_names}
        highs = {n: float(np.max(samples[n])) if samples[n] else 0.0 for n in alt_names}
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
            "noise_pct": float(options.noisePct),
            "seed": seed,
            "baseline": {n: float(baseline.get(n, 0.0)) for n in alt_names},
            "means": means,
            "stds": stds,
            "lows": lows,
            "highs": highs,
            "win_pct": win_pct,
            "rows": rows,
            "synthesizer_id": info["id"],
            "synthesizer_name": info["name"],
            "baseline_ranks": ranks_from_scores(baseline),
        }
