from __future__ import annotations

from typing import Any

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtWidgets import QComboBox, QLabel, QSizePolicy, QVBoxLayout, QWidget
from sklearn.cluster import AgglomerativeClustering
from sklearn.decomposition import PCA
from sklearn.metrics import pairwise_distances, silhouette_score
from sklearn.preprocessing import StandardScaler

from smanp.analysis.base import AnalysisType
from smanp.analysis.widgets import hint, lead, simple_table, title

COHORT_COLORS = ["#0e6b56", "#b45309", "#1d4ed8", "#7c3aed", "#be123c"]


def _feature_matrix(api: Any) -> tuple[list[Any], np.ndarray]:
    """Build aligned local-priority feature rows, one per view point."""
    net = api.decision.root
    comps = [c for c in net.list_comparisons() if c["kind"] == "node_cluster"]
    vps = list(api.decision.view_points)
    if not vps:
        return [], np.zeros((0, 0))

    # Union of option ids per comparison, sorted for stable columns
    col_keys: list[tuple[str, str]] = []
    per_comp_opts: list[list[str]] = []
    for comp in comps:
        key = comp["key"]
        opt_ids: set[str] = set()
        for vp in vps:
            pris = api.local_priority(key, vp.id, network_id=net.id)
            opt_ids.update(pris.keys())
        ordered = sorted(opt_ids)
        per_comp_opts.append(ordered)
        for oid in ordered:
            col_keys.append((key, oid))

    if not col_keys:
        # No comparisons: one constant feature so PCA/cluster still have a shape
        return vps, np.zeros((len(vps), 1), dtype=float)

    rows = []
    for vp in vps:
        row: list[float] = []
        for comp, opts_ids in zip(comps, per_comp_opts, strict=True):
            pris = api.local_priority(comp["key"], vp.id, network_id=net.id)
            for oid in opts_ids:
                row.append(float(pris.get(oid, 0.0)))
        rows.append(row)
    return vps, np.asarray(rows, dtype=float)


def _choose_k(x: np.ndarray, requested: str | int) -> int:
    n = x.shape[0]
    if n <= 1:
        return 1
    if n == 2:
        return 2 if requested != 1 else 1
    if requested != "auto":
        return max(2, min(int(requested), n - 1, 4))

    best_k = 2
    best_score = -1.0
    for k in range(2, min(4, n - 1) + 1):
        labels = AgglomerativeClustering(n_clusters=k, linkage="ward").fit_predict(x)
        if len(set(labels)) < 2:
            continue
        score = float(silhouette_score(x, labels, metric="euclidean"))
        if score > best_score:
            best_score = score
            best_k = k
    return best_k


def _pca_scatter(points: list[dict[str, Any]], explained: list[float], parent=None) -> QWidget:
    fig = Figure(figsize=(4.2, 3.2), dpi=100, tight_layout=True)
    ax = fig.add_subplot(111)
    seen: dict[int, str] = {}
    for p in points:
        idx = int(p["cohort_index"])
        color = COHORT_COLORS[idx % len(COHORT_COLORS)]
        label = p.get("cohort_id") or chr(ord("A") + idx)
        ax.scatter(
            p["pc1"],
            p["pc2"],
            c=color,
            s=55,
            zorder=3,
            label=label if idx not in seen else None,
        )
        seen[idx] = label
    if seen:
        ax.legend(title="Cohort", fontsize=7, loc="best")
    ax.margins(0.18)
    ev = explained + [0.0, 0.0]
    ax.set_xlabel(f"PC1 ({100 * ev[0]:.0f}%)")
    ax.set_ylabel(f"PC2 ({100 * ev[1]:.0f}%)")
    ax.set_title("Perspective cohorts (PCA)")
    ax.axhline(0, color="#d0cbc2", linewidth=0.8)
    ax.axvline(0, color="#d0cbc2", linewidth=0.8)
    ax.grid(True, alpha=0.25)
    canvas = FigureCanvasQTAgg(fig)
    canvas.setMinimumHeight(260)
    canvas.setMinimumWidth(160)
    canvas.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.MinimumExpanding)
    return canvas


class PerspectiveCohorts(AnalysisType):
    id = "cohort_perspectives"
    name = "Perspective cohorts"
    description = (
        "Cluster view points from local-priority profiles (PCA + Ward agglomerative)."
    )
    requires_synthesizer = False

    def default_options(self) -> dict[str, Any]:
        return {"n_clusters": "auto"}

    def validate_options(self, options: dict[str, Any]) -> dict[str, Any]:
        out = self.default_options()
        out.update(options or {})
        # Migrate old metric-only instances
        raw = out.get("n_clusters", "auto")
        if raw == "auto" or raw is None:
            out["n_clusters"] = "auto"
        else:
            try:
                k = int(raw)
            except (TypeError, ValueError):
                k = 2
            out["n_clusters"] = max(2, min(k, 4))
        return out

    def run(self, api: Any, *, synthesizer_id: str | None, options: dict[str, Any]) -> dict[str, Any]:
        del synthesizer_id
        opts = self.validate_options(options)
        vps, matrix = _feature_matrix(api)
        names = [vp.name for vp in vps]
        n = len(vps)

        if n == 0:
            return {
                "n_clusters": 0,
                "n_clusters_requested": opts["n_clusters"],
                "cohorts": [],
                "points": [],
                "explained_variance_ratio": [],
                "distances": [],
                "method": "ward_agglomerative+pca",
            }

        if n == 1 or matrix.shape[1] == 0:
            return {
                "n_clusters": 1,
                "n_clusters_requested": opts["n_clusters"],
                "cohorts": [{"id": "A", "members": names, "notes": "Single perspective"}],
                "points": [{"name": names[0], "pc1": 0.0, "pc2": 0.0, "cohort_index": 0, "cohort_id": "A"}],
                "explained_variance_ratio": [1.0, 0.0],
                "distances": [],
                "method": "ward_agglomerative+pca",
            }

        scaler = StandardScaler()
        scaled = scaler.fit_transform(matrix)
        # Constant columns → NaN from StandardScaler; replace with 0
        scaled = np.nan_to_num(scaled, nan=0.0, posinf=0.0, neginf=0.0)

        k = _choose_k(scaled, opts["n_clusters"])
        if k <= 1:
            labels = np.zeros(n, dtype=int)
        else:
            labels = AgglomerativeClustering(n_clusters=k, linkage="ward").fit_predict(scaled)

        n_components = 2 if n >= 2 else 1
        pca = PCA(n_components=min(n_components, scaled.shape[1], n))
        coords = pca.fit_transform(scaled)
        if coords.shape[1] == 1:
            coords = np.column_stack([coords[:, 0], np.zeros(n)])
        explained = [float(v) for v in pca.explained_variance_ratio_]
        while len(explained) < 2:
            explained.append(0.0)

        cohort_ids = [chr(ord("A") + int(lab)) for lab in labels]
        points = [
            {
                "name": names[i],
                "pc1": float(coords[i, 0]),
                "pc2": float(coords[i, 1]),
                "cohort_index": int(labels[i]),
                "cohort_id": cohort_ids[i],
            }
            for i in range(n)
        ]

        cohorts = []
        for lab in sorted(set(int(x) for x in labels)):
            members = [names[i] for i in range(n) if int(labels[i]) == lab]
            cohorts.append(
                {
                    "id": chr(ord("A") + lab),
                    "members": members,
                    "notes": f"{len(members)} perspective(s)",
                }
            )

        # Pairwise distances in scaled feature space
        dist_mat = pairwise_distances(scaled, metric="euclidean")
        dist_rows = []
        for i in range(n):
            for j in range(i + 1, n):
                dist_rows.append(
                    {"a": names[i], "b": names[j], "distance": float(dist_mat[i, j])}
                )

        return {
            "n_clusters": int(len(set(int(x) for x in labels))),
            "n_clusters_requested": opts["n_clusters"],
            "cohorts": cohorts,
            "points": points,
            "explained_variance_ratio": explained[:2],
            "distances": dist_rows,
            "method": "ward_agglomerative+pca",
            "feature_dim": int(matrix.shape[1]),
        }

    def options_widget(self, api, options, *, on_change, parent=None):
        del api
        opts = self.validate_options(options)
        wrap = QWidget(parent)
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)
        kbox = QComboBox()
        kbox.addItem("Auto (silhouette)", "auto")
        for k in (2, 3, 4):
            kbox.addItem(f"{k} cohorts", k)
        idx = kbox.findData(opts["n_clusters"])
        if idx >= 0:
            kbox.setCurrentIndex(idx)
        kbox.currentIndexChanged.connect(lambda _i: on_change({"n_clusters": kbox.currentData()}))
        lay.addWidget(QLabel("Number of cohorts"))
        lay.addWidget(kbox)
        lay.addWidget(
            hint(
                "Ward clustering on standardized local priorities; PCA scatter for display. "
                "No synthesizer."
            )
        )
        lay.addStretch(1)
        return wrap

    def result_widget(self, api, result, *, expanded, parent=None):
        del api
        wrap = QWidget(parent)
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)
        if not result:
            lay.addWidget(hint("Run the analysis to see cohorts."))
            return wrap

        k = result.get("n_clusters", 0)
        req = result.get("n_clusters_requested", "auto")
        lay.addWidget(title(f"{k} cohort{'s' if k != 1 else ''}"))
        ev = result.get("explained_variance_ratio") or [0.0, 0.0]
        lay.addWidget(
            lead(
                f"Ward agglomerative · PCA ({100 * ev[0]:.0f}% / {100 * ev[1]:.0f}% var) · "
                f"k requested: {req}."
            )
        )

        points = result.get("points") or []
        if points:
            lay.addWidget(_pca_scatter(points, ev, parent=wrap))

        rows = [
            [c["id"], ", ".join(c["members"]), c.get("notes", "")] for c in result.get("cohorts", [])
        ]
        lay.addWidget(simple_table(["Cohort", "Members", "Notes"], rows))

        if expanded and result.get("distances"):
            drows = [
                [d["a"], d["b"], f"{d['distance']:.3f}"] for d in result["distances"]
            ]
            lay.addWidget(simple_table(["A", "B", "Distance (scaled)"], drows))
        elif not expanded:
            lay.addWidget(hint("Expand for pairwise distances in scaled feature space."))
        lay.addStretch(1)
        return wrap
