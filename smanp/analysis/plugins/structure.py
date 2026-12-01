from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import (
    QDoubleSpinBox,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from smanp.analysis.base import AnalysisType
from smanp.analysis.context import (
    cluster_mates,
    connectivity_pct,
    find_node_index,
    limit_alt_scores,
    max_alt_score_change,
    nilpotency_index,
    non_alternative_nodes,
    resolve_synthesizer,
    scaled_supermatrix,
)
from smanp.analysis.widgets import hint, lead, simple_table, stat_row, title
from smanp.synthesis.engine import resolve_limit_fn


class StructureAnalysis(AnalysisType):
    id = "structure_summary"
    name = "Structure"
    description = (
        "Hierarchy vs network, connectivity or levels, and insensitive / sensitive "
        "nodes via raw change sensitivity."
    )
    requires_synthesizer = True

    def default_options(self) -> dict[str, Any]:
        return {"insensitivePct": 1.0, "sensitivePct": 20.0}

    def validate_options(self, options: dict[str, Any]) -> dict[str, Any]:
        out = self.default_options()
        out.update(options or {})
        out["insensitivePct"] = max(0.0, float(out.get("insensitivePct", 1.0)))
        out["sensitivePct"] = max(0.0, float(out.get("sensitivePct", 20.0)))
        return out

    def run(
        self,
        api: Any,
        *,
        synthesizer_id: str | None,
        options: dict[str, Any],
    ) -> dict[str, Any]:
        opts = self.validate_options(options)
        syn = resolve_synthesizer(api, synthesizer_id)
        mat = scaled_supermatrix(api, syn.id)
        net = api.decision.root
        limit_fn = resolve_limit_fn(syn.limit_method)
        nil_k = nilpotency_index(mat)
        kind = "hierarchy" if nil_k is not None else "network"
        conn = connectivity_pct(mat)
        ins_cut = opts["insensitivePct"] / 100.0
        sen_cut = opts["sensitivePct"] / 100.0

        nodes = []
        for node in non_alternative_nodes(net):
            row = find_node_index(net, node.name)
            mates = cluster_mates(net, node.id)
            delta = max_alt_score_change(
                mat, row, cluster_nodes=mates, limit_fn=limit_fn, net=net
            )
            klass = "—"
            if delta < ins_cut:
                klass = "insensitive"
            elif delta >= sen_cut:
                klass = "sensitive"
            nodes.append({"name": node.name, "max_alt_change": delta, "class": klass})

        insensitive = [n for n in nodes if n["class"] == "insensitive"]
        sensitive = [n for n in nodes if n["class"] == "sensitive"]
        return {
            "kind": kind,
            "levels": nil_k,
            "connectivity_pct": conn,
            "insensitive_pct": opts["insensitivePct"],
            "sensitive_pct": opts["sensitivePct"],
            "insensitive": insensitive,
            "sensitive": sensitive,
            "nodes": nodes,
            "synthesizer_id": syn.id,
            "synthesizer_name": syn.name,
            "baseline_scores": limit_alt_scores(api, syn.id, mat),
        }

    def options_widget(self, api, options, *, on_change, parent=None):
        opts = self.validate_options(options)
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
            hint("Raw change (p₀=0.5 → 0.25/0.75): insensitive if alt scores move less than this.")
        )
        lay.addWidget(QLabel("Sensitive cutoff"))
        lay.addWidget(sen)
        lay.addWidget(
            hint("Sensitive if at least one alternative changes by at least this percent.")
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
        lay.addWidget(title("Structure" if not expanded else f"{kind.title()} · {detail}"))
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
                [n["name"], f"{100 * n['max_alt_change']:.1f}%"] for n in result["insensitive"]
            ] or [["None", "—"]]
            lay.addWidget(simple_table(["Node", "Max |Δ|"], ins_rows))
            lay.addWidget(QLabel("Sensitive nodes"))
            sen_rows = [
                [n["name"], f"{100 * n['max_alt_change']:.1f}%"] for n in result["sensitive"]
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
