"""Cluster view points from local-priority profiles."""

from dataclasses import dataclass
from typing import Any

import numpy as np
from sklearn.cluster import AgglomerativeClustering
from sklearn.decomposition import PCA
from sklearn.metrics import pairwise_distances, silhouette_score
from sklearn.preprocessing import StandardScaler

from smanp.plugin import Analysis


@dataclass(frozen=True)
class Options:
    n_clusters: str = "auto"


def _choose_k(x, requested):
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


class Cohorts(Analysis[Options]):
    name = "Perspective cohorts"
    Options = Options
    requires_synthesizer = False
    requires_session = True

    description = (
        "Cluster view points from local-priority profiles (PCA + Ward agglomerative)."
    )
    presentation = "cohorts_ui:Presentation"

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

    def run(self, ctx, options):
        requested = options.n_clusters
        if requested not in (None, "auto"):
            try:
                requested = str(max(2, min(int(requested), 4)))
            except (TypeError, ValueError):
                requested = "2"
        else:
            requested = "auto"
        net_id = ctx.networks()[0][0]
        comps = [c for c in ctx.comparisons(net_id) if c["kind"] == "node_cluster"]
        vps = list(ctx.all_view_points())
        names = [name for _vid, name in vps]
        n = len(vps)
        if n == 0:
            return {
                "n_clusters": 0,
                "n_clusters_requested": requested,
                "cohorts": [],
                "points": [],
                "explained_variance_ratio": [],
                "distances": [],
                "method": "ward_agglomerative+pca",
            }
        col_keys = []
        per_comp = []
        for comp in comps:
            opt_ids = set()
            for vid, _name in vps:
                opt_ids.update(ctx.local_priority(comp["key"], vid, net_id).keys())
            ordered = sorted(opt_ids)
            per_comp.append(ordered)
            col_keys.extend((comp["key"], oid) for oid in ordered)
        if not col_keys:
            matrix = np.zeros((n, 1), dtype=float)
        else:
            rows = []
            for vid, _name in vps:
                row = []
                for comp, opts_ids in zip(comps, per_comp, strict=True):
                    pris = ctx.local_priority(comp["key"], vid, net_id)
                    for oid in opts_ids:
                        row.append(float(pris.get(oid, 0.0)))
                rows.append(row)
            matrix = np.asarray(rows, dtype=float)
        if n == 1 or matrix.shape[1] == 0:
            return {
                "n_clusters": 1,
                "n_clusters_requested": requested,
                "cohorts": [
                    {"id": "A", "members": names, "notes": "Single perspective"}
                ],
                "points": [
                    {
                        "name": names[0],
                        "pc1": 0.0,
                        "pc2": 0.0,
                        "cohort_index": 0,
                        "cohort_id": "A",
                    }
                ],
                "explained_variance_ratio": [1.0, 0.0],
                "distances": [],
                "method": "ward_agglomerative+pca",
            }
        scaled = StandardScaler().fit_transform(matrix)
        scaled = np.nan_to_num(scaled, nan=0.0, posinf=0.0, neginf=0.0)
        k = _choose_k(scaled, requested)
        if k <= 1:
            labels = np.zeros(n, dtype=int)
        else:
            labels = AgglomerativeClustering(n_clusters=k, linkage="ward").fit_predict(
                scaled
            )
        pca = PCA(n_components=min(2 if n >= 2 else 1, scaled.shape[1], n))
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
        dist_mat = pairwise_distances(scaled, metric="euclidean")
        dist_rows = []
        for i in range(n):
            for j in range(i + 1, n):
                dist_rows.append(
                    {"a": names[i], "b": names[j], "distance": float(dist_mat[i, j])}
                )
        return {
            "n_clusters": int(len(set(int(x) for x in labels))),
            "n_clusters_requested": requested,
            "cohorts": cohorts,
            "points": points,
            "explained_variance_ratio": explained[:2],
            "distances": dist_rows,
            "method": "ward_agglomerative+pca",
            "feature_dim": int(matrix.shape[1]),
        }
