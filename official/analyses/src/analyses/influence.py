"""Fixed, rank, marginal and limit influence from pyanp row sensitivity."""

from dataclasses import dataclass
from typing import Any
import math

import numpy as np

from smanp.plugin import Analysis

from .matrix import find_node_index, ranks_from_scores

EPS = 1e-5
LIMIT_P = 1.0 - EPS
ZERO_P = EPS
P0 = 0.5
KINDS = {
    "fixed": "Fixed influence",
    "rank": "Rank influence",
    "marginal": "Marginal influence",
    "limit": "Limit influence",
}


def _extreme_alt_effects(ctx, row, mates):
    base_scores = ctx.scores_at_p(row, P0, cluster_nodes=mates, p0mode=P0)
    lo_scores = ctx.scores_at_p(row, ZERO_P, cluster_nodes=mates, p0mode=P0)
    hi_scores = ctx.scores_at_p(row, LIMIT_P, cluster_nodes=mates, p0mode=P0)
    base_ranks = ranks_from_scores(base_scores)
    lo_ranks = ranks_from_scores(lo_scores)
    hi_ranks = ranks_from_scores(hi_scores)
    names = set(base_scores) | set(lo_scores) | set(hi_scores)
    if not names:
        return 0, 0.0
    max_rank = 0
    max_score_delta = 0.0
    for n in names:
        b = float(base_scores.get(n, 0.0))
        max_rank = max(
            max_rank,
            abs(lo_ranks.get(n, base_ranks.get(n, 0)) - base_ranks.get(n, 0)),
            abs(hi_ranks.get(n, base_ranks.get(n, 0)) - base_ranks.get(n, 0)),
        )
        max_score_delta = max(
            max_score_delta,
            abs(float(lo_scores.get(n, 0.0)) - b),
            abs(float(hi_scores.get(n, 0.0)) - b),
        )
    return int(max_rank), 100.0 * max_score_delta


def _smart_marginal_score(ctx, mat, row_idx, mates, influence_nodes, limit_fn):
    from pyanp.rowsens import calcp0, influence_marginal

    row_vals = [
        float(mat[row_idx, c])
        for c in range(mat.shape[1])
        if abs(mat[row_idx, c]) > 1e-15
    ]
    orig = float(sum(row_vals) / len(row_vals)) if row_vals else P0
    best = 0.0
    for alt_i in influence_nodes:
        try:
            p0 = float(calcp0(mat, row_idx, mates, orig, int(alt_i)))
        except Exception:  # noqa: BLE001
            p0 = P0
        if not math.isfinite(p0):
            p0 = P0
        p0 = max(EPS, min(LIMIT_P, p0))
        try:
            series = influence_marginal(
                mat,
                row_idx,
                cluster_nodes=mates,
                influence_nodes=influence_nodes,
                left_or_right=0,
                delta=1e-6,
                p0mode=p0,
                limit_matrix_calc=limit_fn,
            )
            if alt_i in series.index:
                val = abs(float(series.loc[alt_i]))
            elif int(alt_i) in series.index:
                val = abs(float(series.loc[int(alt_i)]))
            else:
                val = 0.0
        except Exception:  # noqa: BLE001
            val = 0.0
        if val > best:
            best = val
    return best


def _fixed_node_row(ctx, row_idx, node_name, mates, alt_names, p_down, p_up):
    orig = ctx.scores_at_p(row_idx, P0, cluster_nodes=mates, p0mode=P0)
    down = ctx.scores_at_p(row_idx, p_down, cluster_nodes=mates, p0mode=P0)
    up = ctx.scores_at_p(row_idx, p_up, cluster_nodes=mates, p0mode=P0)
    max_pct = 0.0
    alts = {}
    for name in alt_names:
        o = float(orig.get(name, 0.0))
        d = float(down.get(name, 0.0))
        u = float(up.get(name, 0.0))
        alts[name] = {"original": o, "down": d, "up": u}
        max_pct = max(max_pct, abs(d - o) * 100.0, abs(u - o) * 100.0)
    return {"node": node_name, "max_score_change_pct": max_pct, "alternatives": alts}


@dataclass(frozen=True)
class Options:
    kind: str = "fixed"
    focus: str = ""
    down_delta: float = 0.25
    up_delta: float = 0.25


class Influence(Analysis[Options]):
    name = "Influence"
    Options = Options
    requires_synthesizer = True

    description = "pyanp influence analyses: fixed, rank, marginal, and limit influence (rowsens)."
    presentation = "influence_ui:Presentation"

    def default_options(self) -> dict[str, Any]:
        return {
            "kind": "fixed",
            "focus": "",
            "down_delta": 0.25,
            "up_delta": 0.25,
        }

    def validate_options(self, options: dict[str, Any]) -> dict[str, Any]:
        out = self.default_options()
        out.update(options or {})
        kind = str(out.get("kind", "fixed"))
        if kind not in KINDS:
            kind = "fixed"
        out["kind"] = kind
        out["focus"] = str(out.get("focus") or "")
        out["down_delta"] = max(EPS, min(0.5 - EPS, float(out.get("down_delta", 0.25))))
        out["up_delta"] = max(EPS, min(0.5 - EPS, float(out.get("up_delta", 0.25))))
        return out

    def run(self, ctx, options):
        from pyanp.rowsens import influence_rank

        info = ctx.synthesizer_info()
        kind = options.kind if options.kind in KINDS else "fixed"
        down = max(EPS, min(0.5 - EPS, float(options.down_delta)))
        up = max(EPS, min(0.5 - EPS, float(options.up_delta)))
        mat = np.asarray(ctx.supermatrix(), dtype=float)
        order = ctx.node_order()
        limit_fn = ctx.limit_matrix
        influence_nodes = [i for i, row in enumerate(order) if row["alternative"]]
        alt_names = [row["name"] for row in order if row["alternative"]]

        if kind == "marginal":
            table_rows = []
            for row_idx, row in enumerate(order):
                mates = ctx.cluster_mates(row["id"])
                score = _smart_marginal_score(
                    ctx, mat, row_idx, mates, influence_nodes, limit_fn
                )
                table_rows.append(
                    {"node": row["name"], "marginal_influence": float(score)}
                )
            table_rows.sort(key=lambda r: (-r["marginal_influence"], r["node"]))
            return {
                "kind": kind,
                "kind_label": KINDS[kind],
                "focus": None,
                "rows": table_rows,
                "synthesizer_id": info["id"],
                "synthesizer_name": info["name"],
            }

        if kind == "fixed":
            p_down = max(ZERO_P, P0 - down)
            p_up = min(LIMIT_P, P0 + up)
            table_rows = []
            for row_idx, row in enumerate(order):
                mates = ctx.cluster_mates(row["id"])
                try:
                    table_rows.append(
                        _fixed_node_row(
                            ctx, row_idx, row["name"], mates, alt_names, p_down, p_up
                        )
                    )
                except Exception:  # noqa: BLE001
                    empty_alts = {
                        n: {"original": 0.0, "down": 0.0, "up": 0.0} for n in alt_names
                    }
                    table_rows.append(
                        {
                            "node": row["name"],
                            "max_score_change_pct": 0.0,
                            "alternatives": empty_alts,
                        }
                    )
            table_rows.sort(key=lambda r: (-r["max_score_change_pct"], r["node"]))
            return {
                "kind": kind,
                "kind_label": KINDS[kind],
                "focus": None,
                "rows": table_rows,
                "alt_names": alt_names,
                "down_delta": down,
                "up_delta": up,
                "p_down": p_down,
                "p_up": p_up,
                "p0": P0,
                "synthesizer_id": info["id"],
                "synthesizer_name": info["name"],
            }

        if kind == "rank":
            table_rows = []
            for row_idx, row in enumerate(order):
                mates = ctx.cluster_mates(row["id"])
                try:
                    score = float(
                        influence_rank(
                            mat,
                            row_idx,
                            cluster_nodes=mates,
                            influence_nodes=influence_nodes,
                            limit_matrix_calc=limit_fn,
                            rank_change_nodes=influence_nodes,
                        )
                    )
                except Exception:  # noqa: BLE001
                    score = 0.0
                try:
                    max_chg, max_score_pct = _extreme_alt_effects(ctx, row_idx, mates)
                except Exception:  # noqa: BLE001
                    max_chg, max_score_pct = 0, 0.0
                table_rows.append(
                    {
                        "node": row["name"],
                        "rank_influence_score": score,
                        "max_rank_change": max_chg,
                        "max_score_change_pct": float(max_score_pct),
                    }
                )
            table_rows.sort(
                key=lambda r: (
                    -r["rank_influence_score"],
                    -r["max_rank_change"],
                    -r["max_score_change_pct"],
                    r["node"],
                )
            )
            return {
                "kind": kind,
                "kind_label": KINDS[kind],
                "focus": None,
                "rows": table_rows,
                "synthesizer_id": info["id"],
                "synthesizer_name": info["name"],
                "p_low": ZERO_P,
                "p_high": LIMIT_P,
            }

        focus = options.focus or next((row["name"] for row in order if row["name"]), "")
        row = find_node_index(order, focus)
        mates = ctx.cluster_mates(order[row]["id"])
        if kind == "limit":
            baseline = ctx.limit_scores(mat)
            after = ctx.scores_at_p(row, LIMIT_P, cluster_nodes=mates, p0mode=P0)
            ranked = sorted(baseline.items(), key=lambda kv: (-kv[1], kv[0]))
            rows = [
                {
                    "rank": i + 1,
                    "name": name,
                    "score": float(score),
                    "new_score": float(after.get(name, 0.0)),
                }
                for i, (name, score) in enumerate(ranked)
            ]
            return {
                "kind": kind,
                "kind_label": KINDS[kind],
                "focus": focus,
                "rows": rows,
                "baseline": baseline,
                "after": after,
                "p": LIMIT_P,
                "synthesizer_id": info["id"],
                "synthesizer_name": info["name"],
            }
        raise ValueError(f"Unhandled influence kind: {kind}")
