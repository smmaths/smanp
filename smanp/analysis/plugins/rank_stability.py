from __future__ import annotations

from typing import Any, Callable

from PySide6.QtWidgets import QComboBox, QLabel, QSpinBox, QVBoxLayout, QWidget

from smanp.analysis.base import AnalysisType
from smanp.analysis.context import (
    alt_scores_at_p,
    cluster_mates,
    find_node_index,
    limit_alt_scores,
    non_alternative_nodes,
    ranks_from_scores,
    resolve_synthesizer,
    scaled_supermatrix,
)
from smanp.analysis.widgets import hint, lead, simple_table, stat_row, title
from smanp.synthesis.engine import resolve_limit_fn


def _meets_target(
    base_rank: int,
    new_rank: int,
    target: str,
    better_n: int,
    worse_m: int,
) -> bool:
    if target == "any":
        return new_rank != base_rank
    if target == "better":
        return new_rank <= better_n and new_rank < base_rank
    if target == "worse":
        return new_rank >= worse_m and new_rank > base_rank
    return new_rank != base_rank


def _min_delta_for_node(
    *,
    mat,
    row: int,
    cluster_nodes: list[int],
    limit_fn,
    net,
    alt_name: str,
    base_rank: int,
    target: str,
    better_n: int,
    worse_m: int,
    error: float = 1e-4,
) -> float:
    def hit(p: float) -> bool:
        scores = alt_scores_at_p(
            mat, row, p, cluster_nodes=cluster_nodes, limit_fn=limit_fn, net=net, p0mode=0.5
        )
        ranks = ranks_from_scores(scores)
        return _meets_target(base_rank, ranks.get(alt_name, base_rank), target, better_n, worse_m)

    best = 0.5
    for lo, hi in ((0.5, 0.9999), (0.0001, 0.5)):
        if not hit(hi if lo == 0.5 else lo):
            # No event on this side even at extreme
            continue
        # Ensure the far end hits and near end (0.5) does not
        left, right = lo, hi
        if lo == 0.5:
            # search upward from 0.5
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
            # search downward from 0.5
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


class RankStabilityAnalysis(AnalysisType):
    id = "rank_stability_alt"
    name = "Rank stability of an alternative"
    description = (
        "Smallest |Δp| from p₀=0.5 (over nodes) that moves a chosen alternative’s rank; "
        "maps to a 0–100% stability score."
    )
    requires_synthesizer = True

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

    def run(self, api: Any, *, synthesizer_id: str | None, options: dict[str, Any]) -> dict[str, Any]:
        opts = self.validate_options(options)
        syn = resolve_synthesizer(api, synthesizer_id)
        net = api.decision.root
        alts = [n.name for n in net.alternatives_cluster().nodes]
        alt = opts["alternative"] if opts["alternative"] in alts else (alts[0] if alts else "")
        mat = scaled_supermatrix(api, syn.id)
        base_scores = limit_alt_scores(api, syn.id, mat)
        base_ranks = ranks_from_scores(base_scores)
        base_rank = base_ranks.get(alt, 1)
        limit_fn = resolve_limit_fn(syn.limit_method)
        per_node = []
        for node in non_alternative_nodes(net):
            row = find_node_index(net, node.name)
            mates = cluster_mates(net, node.id)
            delta = _min_delta_for_node(
                mat=mat,
                row=row,
                cluster_nodes=mates,
                limit_fn=limit_fn,
                net=net,
                alt_name=alt,
                base_rank=base_rank,
                target=opts["target"],
                better_n=opts["betterRank"],
                worse_m=opts["worseRank"],
            )
            per_node.append({"name": node.name, "delta": delta, "stability_pct": 100.0 * (delta / 0.5)})
        if not per_node:
            delta = 0.5
            crit = None
        else:
            crit_row = min(per_node, key=lambda r: r["delta"])
            delta = crit_row["delta"]
            crit = crit_row["name"]
        stability = 100.0 * (delta / 0.5)
        target_label = {
            "any": "any rank change",
            "better": f"better · rank ≤ {opts['betterRank']}",
            "worse": f"worse · rank ≥ {opts['worseRank']}",
        }[opts["target"]]
        return {
            "alternative": alt,
            "base_rank": base_rank,
            "target": opts["target"],
            "target_label": target_label,
            "delta": delta,
            "stability_pct": stability,
            "critical_node": crit,
            "nodes": sorted(per_node, key=lambda r: r["delta"]),
            "synthesizer_id": syn.id,
            "synthesizer_name": syn.name,
        }

    def options_widget(self, api, options, *, on_change, parent=None):
        opts = self.validate_options(options)
        wrap = QWidget(parent)
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)
        alt = QComboBox()
        names = [n.name for n in api.decision.root.alternatives_cluster().nodes]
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
            lead(f"Synthesizer “{result['synthesizer_name']}” · {result['target_label']}.")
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
