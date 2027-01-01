"""Smallest |Δp| that moves a chosen alternative's rank."""

from dataclasses import dataclass
from typing import Any

import numpy as np

from smanp.plugin import Analysis

from .matrix import find_node_index, ranks_from_scores


def _meets_target(base_rank, new_rank, target, better_n, worse_m):
    if target == "any":
        return new_rank != base_rank
    if target == "better":
        return new_rank <= better_n and new_rank < base_rank
    if target == "worse":
        return new_rank >= worse_m and new_rank > base_rank
    return new_rank != base_rank


def _min_delta_for_node(
    ctx, row, cluster_nodes, alt_name, base_rank, target, better_n, worse_m, error=1e-4
):
    def hit(p):
        scores = ctx.scores_at_p(row, p, cluster_nodes=cluster_nodes, p0mode=0.5)
        ranks = ranks_from_scores(scores)
        return _meets_target(
            base_rank, ranks.get(alt_name, base_rank), target, better_n, worse_m
        )

    best = 0.5
    for lo, hi in ((0.5, 0.9999), (0.0001, 0.5)):
        if not hit(hi if lo == 0.5 else lo):
            continue
        left, right = lo, hi
        if lo == 0.5:
            if not hit(right):
                continue
            while right - left > error:
                mid = (left + right) / 2
                if hit(mid):
                    right = mid
                else:
                    left = mid
            best = min(best, abs(right - 0.5))
        else:
            if not hit(left):
                continue
            while right - left > error:
                mid = (left + right) / 2
                if hit(mid):
                    left = mid
                else:
                    right = mid
            best = min(best, abs(left - 0.5))
    return best


@dataclass(frozen=True)
class Options:
    alternative: str = ""
    target: str = "any"
    betterRank: int = 1
    worseRank: int = 3


class RankStability(Analysis[Options]):
    name = "Rank stability of an alternative"
    Options = Options
    requires_synthesizer = True

    description = (
        "Smallest |Δp| from p₀=0.5 (over nodes) that moves a chosen alternative’s rank; "
        "maps to a 0–100% stability score."
    )
    presentation = "rank_stability_ui:Presentation"

    def default_options(self) -> dict[str, Any]:
        return {"alternative": "", "target": "any", "betterRank": 1, "worseRank": 3}

    def validate_options(self, options: dict[str, Any]) -> dict[str, Any]:
        out = self.default_options()
        out.update(options or {})
        out["alternative"] = str(out.get("alternative") or "")
        target = str(out.get("target") or "any")
        if target not in ("any", "better", "worse"):
            target = "any"
        out["target"] = target
        out["betterRank"] = max(1, int(out.get("betterRank", 1)))
        out["worseRank"] = max(1, int(out.get("worseRank", 3)))
        return out

    def run(self, ctx, options):
        info = ctx.synthesizer_info()
        alts = [option.name for option in ctx.alternatives()]
        alt = (
            options.alternative
            if options.alternative in alts
            else (alts[0] if alts else "")
        )
        target = (
            options.target if options.target in ("any", "better", "worse") else "any"
        )
        better = max(1, int(options.betterRank))
        worse = max(1, int(options.worseRank))
        mat = np.asarray(ctx.supermatrix(), dtype=float)
        base_scores = ctx.limit_scores(mat)
        base_rank = ranks_from_scores(base_scores).get(alt, 1)
        order = ctx.node_order()
        per_node = []
        for row in order:
            if row["alternative"]:
                continue
            index = find_node_index(order, row["name"])
            mates = ctx.cluster_mates(row["id"])
            delta = _min_delta_for_node(
                ctx, index, mates, alt, base_rank, target, better, worse
            )
            per_node.append(
                {
                    "name": row["name"],
                    "delta": delta,
                    "stability_pct": 100.0 * (delta / 0.5),
                }
            )
        if not per_node:
            delta = 0.5
            crit = None
        else:
            crit_row = min(per_node, key=lambda r: r["delta"])
            delta = crit_row["delta"]
            crit = crit_row["name"]
        labels = {
            "any": "any rank change",
            "better": f"better · rank ≤ {better}",
            "worse": f"worse · rank ≥ {worse}",
        }
        return {
            "alternative": alt,
            "base_rank": base_rank,
            "target": target,
            "target_label": labels[target],
            "delta": delta,
            "stability_pct": 100.0 * (delta / 0.5),
            "critical_node": crit,
            "nodes": sorted(per_node, key=lambda r: r["delta"]),
            "synthesizer_id": info["id"],
            "synthesizer_name": info["name"],
        }
