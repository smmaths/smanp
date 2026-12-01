from __future__ import annotations

import math
from typing import Any

from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from smanp.analysis.base import AnalysisType
from smanp.analysis.context import (
    alt_scores_at_p,
    alternative_indices,
    alternative_names,
    cluster_mates,
    find_node_index,
    limit_alt_scores,
    node_index_map,
    ranks_from_scores,
    resolve_synthesizer,
    scaled_supermatrix,
)
from smanp.analysis.widgets import hint, lead, score_list, sortable_table, title
from smanp.synthesis.engine import resolve_limit_fn

# Limit influence / rank extremes: never plug in exact 0 or 1.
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


def _extreme_alt_effects(
    mat,
    row: int,
    *,
    mates: list[int],
    limit_fn,
    net,
) -> tuple[int, float]:
    """Max |Δrank| and max |Δscore|×100 (%) vs baseline over alts at p≈0 and p→1."""
    base_scores = alt_scores_at_p(
        mat, row, P0, cluster_nodes=mates, limit_fn=limit_fn, net=net, p0mode=P0
    )
    lo_scores = alt_scores_at_p(
        mat, row, ZERO_P, cluster_nodes=mates, limit_fn=limit_fn, net=net, p0mode=P0
    )
    hi_scores = alt_scores_at_p(
        mat, row, LIMIT_P, cluster_nodes=mates, limit_fn=limit_fn, net=net, p0mode=P0
    )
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


def _smart_marginal_score(
    mat,
    row_idx: int,
    *,
    mates: list[int],
    limit_fn,
    influence_nodes: list[int],
) -> float:
    """
    Marginal influence for a row using smart p0 per alternative so LHS/RHS match
    for that continuous alt; report max |dy/dp| over alternatives.
    """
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


def _fixed_node_row(
    mat,
    row_idx: int,
    node_name: str,
    *,
    mates: list[int],
    limit_fn,
    net,
    alt_names: list[str],
    p_down: float,
    p_up: float,
) -> dict[str, Any]:
    orig = alt_scores_at_p(
        mat, row_idx, P0, cluster_nodes=mates, limit_fn=limit_fn, net=net, p0mode=P0
    )
    down = alt_scores_at_p(
        mat, row_idx, p_down, cluster_nodes=mates, limit_fn=limit_fn, net=net, p0mode=P0
    )
    up = alt_scores_at_p(
        mat, row_idx, p_up, cluster_nodes=mates, limit_fn=limit_fn, net=net, p0mode=P0
    )
    max_pct = 0.0
    alts: dict[str, dict[str, float]] = {}
    for name in alt_names:
        o = float(orig.get(name, 0.0))
        d = float(down.get(name, 0.0))
        u = float(up.get(name, 0.0))
        alts[name] = {"original": o, "down": d, "up": u}
        max_pct = max(max_pct, abs(d - o) * 100.0, abs(u - o) * 100.0)
    return {
        "node": node_name,
        "max_score_change_pct": max_pct,
        "alternatives": alts,
    }


class InfluenceAnalysis(AnalysisType):
    id = "influence"
    name = "Influence"
    description = "pyanp influence analyses: fixed, rank, marginal, and limit influence (rowsens)."
    requires_synthesizer = True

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

    def run(self, api: Any, *, synthesizer_id: str | None, options: dict[str, Any]) -> dict[str, Any]:
        from pyanp.rowsens import influence_rank

        opts = self.validate_options(options)
        syn = resolve_synthesizer(api, synthesizer_id)
        net = api.decision.root
        mat = scaled_supermatrix(api, syn.id)
        ordered = node_index_map(net)
        limit_fn = resolve_limit_fn(syn.limit_method)
        influence_nodes = alternative_indices(net)
        alt_names = alternative_names(net)
        kind = opts["kind"]

        if kind == "marginal":
            table_rows: list[dict[str, Any]] = []
            for row_idx, (_cid, node) in enumerate(ordered):
                mates = cluster_mates(net, node.id)
                score = _smart_marginal_score(
                    mat,
                    row_idx,
                    mates=mates,
                    limit_fn=limit_fn,
                    influence_nodes=influence_nodes,
                )
                table_rows.append(
                    {"node": node.name, "marginal_influence": float(score)}
                )
            table_rows.sort(key=lambda r: (-r["marginal_influence"], r["node"]))
            return {
                "kind": kind,
                "kind_label": KINDS[kind],
                "focus": None,
                "rows": table_rows,
                "synthesizer_id": syn.id,
                "synthesizer_name": syn.name,
            }

        if kind == "fixed":
            p_down = max(ZERO_P, P0 - float(opts["down_delta"]))
            p_up = min(LIMIT_P, P0 + float(opts["up_delta"]))
            table_rows: list[dict[str, Any]] = []
            for row_idx, (_cid, node) in enumerate(ordered):
                mates = cluster_mates(net, node.id)
                try:
                    table_rows.append(
                        _fixed_node_row(
                            mat,
                            row_idx,
                            node.name,
                            mates=mates,
                            limit_fn=limit_fn,
                            net=net,
                            alt_names=alt_names,
                            p_down=p_down,
                            p_up=p_up,
                        )
                    )
                except Exception:  # noqa: BLE001
                    empty_alts = {
                        n: {"original": 0.0, "down": 0.0, "up": 0.0} for n in alt_names
                    }
                    table_rows.append(
                        {
                            "node": node.name,
                            "max_score_change_pct": 0.0,
                            "alternatives": empty_alts,
                        }
                    )
            table_rows.sort(
                key=lambda r: (-r["max_score_change_pct"], r["node"])
            )
            return {
                "kind": kind,
                "kind_label": KINDS[kind],
                "focus": None,
                "rows": table_rows,
                "alt_names": alt_names,
                "down_delta": opts["down_delta"],
                "up_delta": opts["up_delta"],
                "p_down": p_down,
                "p_up": p_up,
                "p0": P0,
                "synthesizer_id": syn.id,
                "synthesizer_name": syn.name,
            }

        if kind == "rank":
            table_rows = []
            for row_idx, (_cid, node) in enumerate(ordered):
                mates = cluster_mates(net, node.id)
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
                    max_chg, max_score_pct = _extreme_alt_effects(
                        mat, row_idx, mates=mates, limit_fn=limit_fn, net=net
                    )
                except Exception:  # noqa: BLE001
                    max_chg, max_score_pct = 0, 0.0
                table_rows.append(
                    {
                        "node": node.name,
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
                "synthesizer_id": syn.id,
                "synthesizer_name": syn.name,
                "p_low": ZERO_P,
                "p_high": LIMIT_P,
            }

        focus = opts["focus"]
        if not focus:
            focus = next((n.name for _, n in ordered if n.name), "")
        row = find_node_index(net, focus)
        mates = cluster_mates(net, ordered[row][1].id)

        if kind == "limit":
            baseline = limit_alt_scores(api, syn.id, mat)
            after = alt_scores_at_p(
                mat,
                row,
                LIMIT_P,
                cluster_nodes=mates,
                limit_fn=limit_fn,
                net=net,
                p0mode=P0,
            )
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
                "synthesizer_id": syn.id,
                "synthesizer_name": syn.name,
            }

        raise ValueError(f"Unhandled influence kind: {kind}")

    def options_widget(self, api, options, *, on_change, parent=None):
        opts = self.validate_options(options)
        wrap = QWidget(parent)
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)
        kind = QComboBox()
        for kid, label in KINDS.items():
            kind.addItem(label, kid)
        idx = kind.findData(opts["kind"])
        if idx >= 0:
            kind.setCurrentIndex(idx)

        focus_label = QLabel("Focus node")
        focus = QComboBox()
        names = [n.name for _, n in node_index_map(api.decision.root)]
        focus.addItems(names)
        if opts["focus"] in names:
            focus.setCurrentText(opts["focus"])
        elif names:
            focus.setCurrentIndex(0)
        focus_hint = hint("Used for limit influence only. Fixed / rank / marginal score every node.")

        down_label = QLabel("Down Δp (from p₀=0.5)")
        down = QDoubleSpinBox()
        down.setRange(EPS, 0.5 - EPS)
        down.setDecimals(3)
        down.setSingleStep(0.05)
        down.setValue(opts["down_delta"])
        up_label = QLabel("Up Δp (from p₀=0.5)")
        up = QDoubleSpinBox()
        up.setRange(EPS, 0.5 - EPS)
        up.setDecimals(3)
        up.setSingleStep(0.05)
        up.setValue(opts["up_delta"])

        def _sync_visible() -> None:
            k = kind.currentData()
            needs_focus = k == "limit"
            focus_label.setVisible(needs_focus)
            focus.setVisible(needs_focus)
            focus_hint.setVisible(needs_focus)
            is_fixed = k == "fixed"
            down_label.setVisible(is_fixed)
            down.setVisible(is_fixed)
            up_label.setVisible(is_fixed)
            up.setVisible(is_fixed)

        def _emit() -> None:
            on_change(
                {
                    "kind": kind.currentData(),
                    "focus": focus.currentText(),
                    "down_delta": down.value(),
                    "up_delta": up.value(),
                }
            )

        kind.currentIndexChanged.connect(lambda _i: (_sync_visible(), _emit()))
        focus.currentIndexChanged.connect(lambda _i: _emit())
        down.valueChanged.connect(lambda _v: _emit())
        up.valueChanged.connect(lambda _v: _emit())

        lay.addWidget(QLabel("Influence kind"))
        lay.addWidget(kind)
        lay.addWidget(
            hint(
                "Fixed / Rank / Marginal: all nodes, sortable table. "
                "Marginal uses smart p₀ (LHS/RHS match). Limit: p→1 only (1−ε), needs focus."
            )
        )
        lay.addWidget(down_label)
        lay.addWidget(down)
        lay.addWidget(up_label)
        lay.addWidget(up)
        lay.addWidget(focus_label)
        lay.addWidget(focus)
        lay.addWidget(focus_hint)
        _sync_visible()
        lay.addStretch(1)
        return wrap

    def result_widget(self, api, result, *, expanded, parent=None):
        del api, expanded
        wrap = QWidget(parent)
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)
        if not result:
            lay.addWidget(hint("Run the analysis to see influence results."))
            return wrap

        if result.get("kind") == "fixed":
            wrap.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            alt_names = list(result.get("alt_names") or [])
            lay.addWidget(title("Fixed influence · all nodes"))
            lay.addWidget(
                lead(
                    f"Synthesizer “{result['synthesizer_name']}”. "
                    f"p₀={result.get('p0', P0):g}; down p={result.get('p_down', 0.25):g} "
                    f"(Δ={result.get('down_delta', 0.25):g}); "
                    f"up p={result.get('p_up', 0.75):g} "
                    f"(Δ={result.get('up_delta', 0.25):g}). Click headers to sort."
                )
            )
            headers = ["Node", "Max score change %"]
            numeric = {1}
            for alt in alt_names:
                headers.extend(
                    [f"{alt} orig", f"{alt} down", f"{alt} up"]
                )
            col = 2
            for _ in alt_names:
                numeric.update({col, col + 1, col + 2})
                col += 3
            table_rows = []
            for r in result.get("rows", []):
                row = [
                    r["node"],
                    f"{r['max_score_change_pct']:.2f}",
                ]
                alts = r.get("alternatives") or {}
                for alt in alt_names:
                    a = alts.get(alt) or {}
                    row.extend(
                        [
                            f"{float(a.get('original', 0.0)):.4f}",
                            f"{float(a.get('down', 0.0)):.4f}",
                            f"{float(a.get('up', 0.0)):.4f}",
                        ]
                    )
                table_rows.append(row)
            lay.addWidget(
                sortable_table(headers, table_rows, numeric_columns=numeric),
                stretch=1,
            )
            return wrap

        if result.get("kind") == "rank":
            wrap.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            lay.addWidget(title("Rank influence · all nodes"))
            lay.addWidget(
                lead(
                    f"Synthesizer “{result['synthesizer_name']}”. "
                    f"Max rank change uses p≈0 ({result.get('p_low', ZERO_P):g}) and "
                    f"p→1 ({result.get('p_high', LIMIT_P):g}). Click column headers to sort."
                )
            )
            table_rows = [
                [
                    r["node"],
                    f"{r['rank_influence_score']:.6f}",
                    int(r["max_rank_change"]),
                    f"{r['max_score_change_pct']:.2f}",
                ]
                for r in result.get("rows", [])
            ]
            table = sortable_table(
                [
                    "Node",
                    "Rank influence score",
                    "Max rank change",
                    "Max score change %",
                ],
                table_rows,
                numeric_columns={1, 2, 3},
            )
            lay.addWidget(table, stretch=1)
            return wrap

        if result.get("kind") == "marginal":
            wrap.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            lay.addWidget(title("Marginal influence · all nodes"))
            lay.addWidget(
                lead(
                    f"Synthesizer “{result['synthesizer_name']}”. "
                    "Smart p₀ per alternative so left/right derivatives match; "
                    "score is max |dy/dp| over alternatives. Click headers to sort."
                )
            )
            table_rows = [
                [r["node"], f"{r['marginal_influence']:.6g}"]
                for r in result.get("rows", [])
            ]
            lay.addWidget(
                sortable_table(
                    ["Node", "Marginal influence"],
                    table_rows,
                    numeric_columns={1},
                ),
                stretch=1,
            )
            return wrap

        focus = result.get("focus") or ""
        lay.addWidget(title(f"{result['kind_label']} · {focus}"))
        lay.addWidget(
            lead(
                f"Synthesizer “{result['synthesizer_name']}”. "
                f"Original scores vs after “{focus}” at p→1 (p={result.get('p', LIMIT_P):.5f})."
            )
        )
        lay.addWidget(score_list(result["rows"]))
        lay.addStretch(1)
        return wrap
