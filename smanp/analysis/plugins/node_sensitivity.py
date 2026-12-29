from __future__ import annotations

from typing import Any

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QLabel,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from smanp.analysis.base import AnalysisType
from smanp.analysis.context import (
    alt_scores_at_p,
    cluster_mates,
    find_node_index,
    node_index_map,
    resolve_synthesizer,
    scaled_supermatrix,
)
from smanp.analysis.widgets import hint, lead, score_list, simple_table, title
from smanp.synthesis.engine import resolve_limit_fn

EPS = 1e-5
ALT_COLORS = ["#0e6b56", "#b45309", "#1d4ed8", "#7c3aed", "#be123c", "#0f766e"]


def _p_grid(steps: int) -> list[float]:
    """p from 0 to 1 with `steps` points; last value is 1−ε (never exactly 1)."""
    n = max(2, int(steps))
    ps = [i / (n - 1) for i in range(n)]
    ps[-1] = 1.0 - EPS
    return ps


def _resolve_p0mode(opts: dict[str, Any], net, ordered) -> tuple[Any, float | None]:
    """Return (p0mode for pyanp, display p0 or None)."""
    mode = opts["p0_mode"]
    if mode == "fixed":
        p0 = float(opts["p0_value"])
        return p0, p0
    if mode == "smart":
        alt_name = opts.get("smart_alt") or ""
        alt_ids = {n.id for n in net.alternatives_cluster().nodes}
        for i, (_cid, node) in enumerate(ordered):
            if node.id in alt_ids and (not alt_name or node.name == alt_name):
                return int(i), None  # display p0 filled after smart calc if needed
        # fallback: first alternative index
        for i, (_cid, node) in enumerate(ordered):
            if node.id in alt_ids:
                return int(i), None
        return 0.5, 0.5
    # original weights
    return None, None


def _sensitivity_chart(
    p_values: list[float],
    series: dict[str, list[float]],
    *,
    p0: float | None,
    p0_scores: dict[str, float] | None,
    parent=None,
) -> QWidget:
    fig = Figure(figsize=(5.2, 3.4), dpi=100, tight_layout=True)
    ax = fig.add_subplot(111)
    for i, (name, vals) in enumerate(series.items()):
        color = ALT_COLORS[i % len(ALT_COLORS)]
        ax.plot(p_values, vals, label=name, color=color, linewidth=1.8)
        if p0 is not None and p0_scores is not None and name in p0_scores:
            ax.scatter([p0], [p0_scores[name]], color=color, s=36, zorder=5, edgecolors="#111")
    if p0 is not None:
        ax.axvline(p0, color="#9a948a", linestyle="--", linewidth=1.0, label=f"p₀={p0:g}")
    ax.set_xlabel("p")
    ax.set_ylabel("Alternative score")
    ax.set_xlim(0.0, 1.0)
    ax.set_ylim(0.0, 1.0)
    ax.grid(True, alpha=0.25)
    ax.legend(loc="best", fontsize=8)
    canvas = FigureCanvasQTAgg(fig)
    canvas.setMinimumHeight(300)
    canvas.setMinimumWidth(160)
    canvas.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.MinimumExpanding)
    return canvas


class NodeSensitivityAnalysis(AnalysisType):
    id = "node_sensitivity"
    name = "Node sensitivity"
    description = "Sweep a node's priority p∈[0,1) and plot alternative scores (row sensitivity)."
    requires_synthesizer = True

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

    def run(self, api: Any, *, synthesizer_id: str | None, options: dict[str, Any]) -> dict[str, Any]:
        opts = self.validate_options(options)
        syn = resolve_synthesizer(api, synthesizer_id)
        net = api.decision.root
        mat = scaled_supermatrix(api, syn.id)
        ordered = node_index_map(net)
        names = [n.name for _, n in ordered]
        node = opts["node"] if opts["node"] in names else (names[0] if names else "")
        if not node:
            return {
                "node": "",
                "p_values": [],
                "series": {},
                "rows": [],
                "table": [["p"]],
                "p0": None,
                "p0_mode": opts["p0_mode"],
                "synthesizer_id": syn.id,
                "synthesizer_name": syn.name,
            }

        row = find_node_index(net, node)
        mates = cluster_mates(net, ordered[row][1].id)
        limit_fn = resolve_limit_fn(syn.limit_method)
        p0mode, p0_display = _resolve_p0mode(opts, net, ordered)

        # For smart mode, recover display p0 via one calcp0 using first nonzero entry if needed
        if opts["p0_mode"] == "smart" and isinstance(p0mode, int):
            from pyanp.rowsens import calcp0

            # Representative orig weight: mean of nonzero entries in the focus row
            row_vals = [float(mat[row, c]) for c in range(mat.shape[1]) if abs(mat[row, c]) > 1e-15]
            orig = float(sum(row_vals) / len(row_vals)) if row_vals else 0.5
            try:
                p0_display = float(calcp0(mat, row, mates, orig, p0mode))
            except Exception:  # noqa: BLE001
                p0_display = 0.5

        ps = _p_grid(opts["steps"])
        series: dict[str, list[float]] = {}
        for p in ps:
            scores = alt_scores_at_p(
                mat, row, p, cluster_nodes=mates, limit_fn=limit_fn, net=net, p0mode=p0mode
            )
            for name, val in scores.items():
                series.setdefault(name, []).append(float(val))

        p0_scores: dict[str, float] = {}
        if p0_display is not None:
            p0_scores = {
                k: float(v)
                for k, v in alt_scores_at_p(
                    mat,
                    row,
                    float(p0_display),
                    cluster_nodes=mates,
                    limit_fn=limit_fn,
                    net=net,
                    p0mode=p0mode,
                ).items()
            }
        else:
            # Original mode: show baseline at "rest" using p=0.5 display-only mid scores
            p0_scores = {
                k: float(v)
                for k, v in alt_scores_at_p(
                    mat, row, 0.5, cluster_nodes=mates, limit_fn=limit_fn, net=net, p0mode=p0mode
                ).items()
            }

        rows = [
            {"rank": i + 1, "name": n, "score": s}
            for i, (n, s) in enumerate(sorted(p0_scores.items(), key=lambda kv: (-kv[1], kv[0])))
        ]
        alt_names = list(series.keys())
        table = [["p"] + alt_names]
        for i, p in enumerate(ps):
            table.append([f"{p:.5f}"] + [f"{series[n][i]:.4f}" for n in alt_names])

        return {
            "node": node,
            "p_values": ps,
            "series": series,
            "rows": rows,
            "table": table,
            "p0": p0_display,
            "p0_mode": opts["p0_mode"],
            "p0_scores": p0_scores,
            "steps": opts["steps"],
            "synthesizer_id": syn.id,
            "synthesizer_name": syn.name,
        }

    def options_widget(self, api, options, *, on_change, parent=None):
        opts = self.validate_options(options)
        wrap = QWidget(parent)
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)

        ordered = node_index_map(api.decision.root)
        names = [n.name for _, n in ordered]
        alt_names = [n.name for n in api.decision.root.alternatives_cluster().nodes]

        node = QComboBox()
        node.addItems(names)
        if opts["node"] in names:
            node.setCurrentText(opts["node"])

        mode = QComboBox()
        mode.addItem("Fixed p₀", "fixed")
        mode.addItem("Smart (continuous alt)", "smart")
        mode.addItem("Original weights", "original")
        midx = mode.findData(opts["p0_mode"])
        if midx >= 0:
            mode.setCurrentIndex(midx)

        p0_label = QLabel("Fixed p₀ value")
        p0 = QDoubleSpinBox()
        p0.setRange(EPS, 1.0 - EPS)
        p0.setDecimals(4)
        p0.setSingleStep(0.05)
        p0.setValue(opts["p0_value"])

        smart_label = QLabel("Smart alternative")
        smart = QComboBox()
        smart.addItems(alt_names)
        if opts["smart_alt"] in alt_names:
            smart.setCurrentText(opts["smart_alt"])
        elif alt_names:
            smart.setCurrentIndex(0)

        steps = QSpinBox()
        steps.setRange(2, 501)
        steps.setValue(opts["steps"])

        def _sync_mode_widgets() -> None:
            m = mode.currentData()
            p0_label.setVisible(m == "fixed")
            p0.setVisible(m == "fixed")
            smart_label.setVisible(m == "smart")
            smart.setVisible(m == "smart")

        def _emit() -> None:
            on_change(
                {
                    "node": node.currentText(),
                    "p0_mode": mode.currentData(),
                    "p0_value": p0.value(),
                    "smart_alt": smart.currentText(),
                    "steps": steps.value(),
                }
            )

        node.currentIndexChanged.connect(lambda _i: _emit())
        mode.currentIndexChanged.connect(lambda _i: (_sync_mode_widgets(), _emit()))
        p0.valueChanged.connect(lambda _v: _emit())
        smart.currentIndexChanged.connect(lambda _i: _emit())
        steps.valueChanged.connect(lambda _v: _emit())

        lay.addWidget(QLabel("Node to sweep"))
        lay.addWidget(node)
        lay.addWidget(QLabel("p₀ mode"))
        lay.addWidget(mode)
        lay.addWidget(p0_label)
        lay.addWidget(p0)
        lay.addWidget(smart_label)
        lay.addWidget(smart)
        lay.addWidget(QLabel("Points (p = 0 … 1−ε)"))
        lay.addWidget(steps)
        lay.addWidget(hint("Default 101 points (Δp = 0.01). Final p is 1−ε, never exactly 1."))
        _sync_mode_widgets()
        lay.addStretch(1)
        return wrap

    def result_widget(self, api, result, *, expanded, parent=None):
        del api
        wrap = QWidget(parent)
        wrap.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        if not result:
            lay.addWidget(hint("Run the analysis to see sensitivity results."))
            return wrap

        lay.addWidget(title(f"{result['node']} sensitivity"))
        p0 = result.get("p0")
        mode = result.get("p0_mode", "fixed")
        if p0 is not None:
            p0_txt = f"p₀={p0:g} ({mode})"
        else:
            p0_txt = f"p₀ mode={mode}"
        lay.addWidget(
            lead(
                f"Synthesizer “{result['synthesizer_name']}” · {p0_txt} · "
                f"{len(result.get('p_values') or [])} points."
            )
        )

        series = result.get("series") or {}
        if series and result.get("p_values"):
            lay.addWidget(
                _sensitivity_chart(
                    result["p_values"],
                    series,
                    p0=result.get("p0"),
                    p0_scores=result.get("p0_scores"),
                    parent=wrap,
                ),
                stretch=1,
            )

        lay.addWidget(hint("Markers are scores at p₀; dashed line marks p₀."))
        if result.get("p0_scores"):
            lay.addWidget(score_list(result["rows"]))

        if expanded and result.get("table"):
            headers = result["table"][0]
            rows = result["table"][1:]
            lay.addWidget(simple_table(headers, rows))
        elif not expanded:
            lay.addWidget(hint("Expand for the full p-sweep table."))
        return wrap
