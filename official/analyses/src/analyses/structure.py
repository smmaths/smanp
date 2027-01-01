"""Hierarchy versus network, connectivity, and node sensitivity classes."""

from dataclasses import dataclass
from typing import Any

import numpy as np

from smanp.plugin import Analysis

from .matrix import (
    connectivity_pct,
    find_node_index,
    max_alt_score_change,
    nilpotency_index,
)


@dataclass(frozen=True)
class Options:
    insensitivePct: float = 1.0
    sensitivePct: float = 20.0


class Structure(Analysis[Options]):
    name = "Structure"
    Options = Options
    requires_synthesizer = True

    description = (
        "Hierarchy vs network, connectivity or levels, and insensitive / sensitive "
        "nodes via raw change sensitivity."
    )
    presentation = "structure_ui:Presentation"

    def default_options(self) -> dict[str, Any]:
        return {"insensitivePct": 1.0, "sensitivePct": 20.0}

    def validate_options(self, options: dict[str, Any]) -> dict[str, Any]:
        out = self.default_options()
        out.update(options or {})
        out["insensitivePct"] = max(0.0, float(out.get("insensitivePct", 1.0)))
        out["sensitivePct"] = max(0.0, float(out.get("sensitivePct", 20.0)))
        return out

    def run(self, ctx, options):
        info = ctx.synthesizer_info()
        mat = np.asarray(ctx.supermatrix(), dtype=float)
        order = ctx.node_order()
        nil_k = nilpotency_index(mat)
        kind = "hierarchy" if nil_k is not None else "network"
        conn = connectivity_pct(mat)
        ins_cut = max(0.0, float(options.insensitivePct)) / 100.0
        sen_cut = max(0.0, float(options.sensitivePct)) / 100.0
        nodes = []
        for row in order:
            if row["alternative"]:
                continue
            index = find_node_index(order, row["name"])
            mates = ctx.cluster_mates(row["id"])
            delta = max_alt_score_change(ctx, index, mates)
            klass = "—"
            if delta < ins_cut:
                klass = "insensitive"
            elif delta >= sen_cut:
                klass = "sensitive"
            nodes.append({"name": row["name"], "max_alt_change": delta, "class": klass})
        return {
            "kind": kind,
            "levels": nil_k,
            "connectivity_pct": conn,
            "insensitive_pct": float(options.insensitivePct),
            "sensitive_pct": float(options.sensitivePct),
            "insensitive": [n for n in nodes if n["class"] == "insensitive"],
            "sensitive": [n for n in nodes if n["class"] == "sensitive"],
            "nodes": nodes,
            "synthesizer_id": info["id"],
            "synthesizer_name": info["name"],
            "baseline_scores": ctx.limit_scores(mat),
        }
