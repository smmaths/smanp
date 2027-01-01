"""Desktop options and results for the influence analysis."""

from __future__ import annotations


from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from smanp.plugin.widgets import hint, lead, score_list, sortable_table, title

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


class Presentation:
    def __init__(self, plugin):
        self.plugin = plugin

    def options_widget(self, api, options, *, on_change, parent=None):
        opts = self.plugin.validate_options(options)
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
        names = [n["name"] for n in api.node_order()]
        focus.addItems(names)
        if opts["focus"] in names:
            focus.setCurrentText(opts["focus"])
        elif names:
            focus.setCurrentIndex(0)
        focus_hint = hint(
            "Used for limit influence only. Fixed / rank / marginal score every node."
        )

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
            wrap.setSizePolicy(
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
            )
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
                headers.extend([f"{alt} orig", f"{alt} down", f"{alt} up"])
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
            wrap.setSizePolicy(
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
            )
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
            wrap.setSizePolicy(
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
            )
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
