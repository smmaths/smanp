"""Sweep one node's row priority and record alternative scores."""

from dataclasses import dataclass
from typing import Any

import numpy as np

from smanp.plugin import Analysis

from .matrix import find_node_index

EPS = 1e-5


def _p_grid(steps: int) -> list[float]:
    n = max(2, int(steps))
    ps = [i / (n - 1) for i in range(n)]
    ps[-1] = 1.0 - EPS
    return ps


@dataclass(frozen=True)
class Options:
    node: str = ""
    p0_mode: str = "fixed"
    p0_value: float = 0.5
    smart_alt: str = ""
    steps: int = 101


class NodeSensitivity(Analysis[Options]):
    name = "Node sensitivity"
    Options = Options
    requires_synthesizer = True

    description = (
        "Sweep a node's priority p∈[0,1) and plot alternative scores (row sensitivity)."
    )
    presentation = "node_sensitivity_ui:Presentation"

    def default_options(self) -> dict[str, Any]:
        return {
            "node": "",
            "p0_mode": "fixed",
            "p0_value": 0.5,
            "smart_alt": "",
            "steps": 101,
        }

    def validate_options(self, options: dict[str, Any]) -> dict[str, Any]:
        out = self.default_options()
        # Migrate legacy range/steps-only instances
        raw = dict(options or {})
        raw.pop("range", None)
        out.update(raw)
        out["node"] = str(out.get("node") or "")
        mode = str(out.get("p0_mode") or "fixed")
        if mode not in ("fixed", "smart", "original"):
            mode = "fixed"
        out["p0_mode"] = mode
        out["p0_value"] = max(EPS, min(1.0 - EPS, float(out.get("p0_value", 0.5))))
        out["smart_alt"] = str(out.get("smart_alt") or "")
        out["steps"] = max(2, min(501, int(out.get("steps", 101))))
        return out

    def run(self, ctx, options):
        info = ctx.synthesizer_info()
        order = ctx.node_order()
        names = [row["name"] for row in order]
        node = options.node if options.node in names else (names[0] if names else "")
        mode = (
            options.p0_mode
            if options.p0_mode in ("fixed", "smart", "original")
            else "fixed"
        )
        if not node:
            return {
                "node": "",
                "p_values": [],
                "series": {},
                "rows": [],
                "table": [["p"]],
                "p0": None,
                "p0_mode": mode,
                "synthesizer_id": info["id"],
                "synthesizer_name": info["name"],
            }
        row = find_node_index(order, node)
        mates = ctx.cluster_mates(order[row]["id"])
        mat = np.asarray(ctx.supermatrix(), dtype=float)
        if mode == "fixed":
            p0mode, p0_display = (
                max(EPS, min(1.0 - EPS, float(options.p0_value))),
                max(EPS, min(1.0 - EPS, float(options.p0_value))),
            )
        elif mode == "smart":
            alt_name = options.smart_alt
            p0mode = next(
                (
                    index
                    for index, item in enumerate(order)
                    if item["alternative"]
                    and (not alt_name or item["name"] == alt_name)
                ),
                next(
                    (index for index, item in enumerate(order) if item["alternative"]),
                    0,
                ),
            )
            from pyanp.rowsens import calcp0

            row_vals = [
                float(mat[row, c])
                for c in range(mat.shape[1])
                if abs(mat[row, c]) > 1e-15
            ]
            orig = float(sum(row_vals) / len(row_vals)) if row_vals else 0.5
            try:
                p0_display = float(calcp0(mat, row, mates, orig, p0mode))
            except Exception:  # noqa: BLE001
                p0_display = 0.5
        else:
            p0mode, p0_display = None, None
        steps = max(2, min(501, int(options.steps)))
        ps = _p_grid(steps)
        series = {}
        for p in ps:
            scores = ctx.scores_at_p(row, p, cluster_nodes=mates, p0mode=p0mode)
            for name, val in scores.items():
                series.setdefault(name, []).append(float(val))
        if p0_display is not None:
            p0_scores = {
                k: float(v)
                for k, v in ctx.scores_at_p(
                    row, float(p0_display), cluster_nodes=mates, p0mode=p0mode
                ).items()
            }
        else:
            p0_scores = {
                k: float(v)
                for k, v in ctx.scores_at_p(
                    row, 0.5, cluster_nodes=mates, p0mode=p0mode
                ).items()
            }
        ranked = [
            {"rank": i + 1, "name": n, "score": s}
            for i, (n, s) in enumerate(
                sorted(p0_scores.items(), key=lambda kv: (-kv[1], kv[0]))
            )
        ]
        alt_names = list(series.keys())
        table = [["p"] + alt_names]
        for i, p in enumerate(ps):
            table.append([f"{p:.5f}"] + [f"{series[n][i]:.4f}" for n in alt_names])
        return {
            "node": node,
            "p_values": ps,
            "series": series,
            "rows": ranked,
            "table": table,
            "p0": p0_display,
            "p0_mode": mode,
            "p0_scores": p0_scores,
            "steps": steps,
            "synthesizer_id": info["id"],
            "synthesizer_name": info["name"],
        }
