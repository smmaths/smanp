"""Load-time migrations for older ``.smanp`` models."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from smanp.model.decision import Decision
    from smanp.model.network import Network

# Two cluster-weight vectors "agree" when every pairwise ratio matches within 1%
# (absorbs rounding from supermatrix back-fill, which reaches ~0.06% in examples).
_AGREE_LOG_TOL = math.log(1.01)


def _max_log_ratio_gap(a: dict[str, float], b: dict[str, float]) -> float:
    common = [k for k in a if k in b and a[k] > 0 and b[k] > 0]
    gap = 0.0
    for i, x in enumerate(common):
        for y in common[i + 1 :]:
            gap = max(gap, abs(math.log(a[x] / a[y]) - math.log(b[x] / b[y])))
    return gap


def migrate_node_cluster_weights(decision: Decision) -> list[str]:
    """Turn legacy per-node cluster comparisons into per-cluster ones.

    Old models keyed cluster weights by source *node* (``clusters:{net}:{node}``).
    Standard ANP compares clusters with respect to a source *cluster*. Nodes of one
    cluster that link into different subsets of clusters used to store that one
    vector renormalized per node; we recover it exactly. If nodes genuinely
    disagreed, their vectors are merged (geometric mean of ratios) into a
    ``direct`` judgment and a note is returned.
    """
    notes: list[str] = []
    for net in decision.networks.values():
        notes.extend(_migrate_network(decision, net))
    return notes


def _migrate_network(decision: Decision, net: Network) -> list[str]:
    from smanp.judgment_import import merge_partial_vectors

    node_cluster = {n.id: c.id for c in net.clusters for n in c.nodes}
    legacy: dict[str, list[str]] = {}
    for store in (net.judgments, net.comparison_methods, net.comparison_survey):
        for key in store:
            if not key.startswith("clusters:"):
                continue
            source = key.split(":", 2)[2] if key.count(":") >= 2 else ""
            if source in node_cluster:
                group = legacy.setdefault(node_cluster[source], [])
                if key not in group:
                    group.append(key)
    if not legacy:
        return []

    rating_scale = {
        word.strip().lower(): float(score)
        for scale in decision.rating_scales
        for word, score in scale.words.items()
    }
    vp_names = {vp.id: vp.name for vp in decision.view_points}
    notes: list[str] = []

    for cluster_id, keys in legacy.items():
        cluster_name = net.cluster(cluster_id).name
        new_key = net.comparison_key_clusters(cluster_id)
        dests = net.cluster_destinations(cluster_id)

        # A missing plugin cannot be reconstructed from a partial legacy vector.
        if any(":" in net.comparison_methods.get(key, "") for key in keys):
            notes.append(f"Preserved plugin cluster weights for {cluster_name} without migration.")
            continue

        # Per viewpoint: (key, method, payload, priority vector over that node's dests)
        per_vp: dict[str, list[tuple[str, str, Any, dict[str, float]]]] = {}
        for key in keys:
            node_id = key.split(":", 2)[2]
            method_id = net.comparison_methods.get(key, "pairwise")
            options = net.node_cluster_destinations(node_id)
            for vp_id, payload in net.judgments.get(key, {}).items():
                try:
                    vec = decision.catalog.method(method_id).local_priority(
                        payload,
                        options,
                        prefer=decision.prefer,
                        strongly_prefer=decision.strongly_prefer,
                        rating_scale=rating_scale,
                    )
                except (KeyError, ValueError, TypeError) as exc:
                    notes.append(
                        f"Cluster weights w.r.t. {cluster_name}: dropped an unreadable "
                        f"judgment ({exc})."
                    )
                    continue
                per_vp.setdefault(vp_id, []).append((key, method_id, payload, vec))

        # Keep a node's own method + payload when it covers every destination
        # cluster and all other nodes agree with it, for every viewpoint, with one
        # method shared by all viewpoints. Otherwise store merged direct vectors.
        kept: dict[str, Any] = {}
        kept_method: str | None = None
        exact = True
        for vp_id, entries in per_vp.items():
            full = [e for e in entries if set(e[3]) == set(dests)]
            pick = next(
                (
                    e
                    for e in full
                    if all(_max_log_ratio_gap(e[3], other[3]) <= _AGREE_LOG_TOL for other in entries)
                ),
                None,
            )
            if pick is None or (kept_method is not None and pick[1] != kept_method):
                exact = False
                break
            kept_method = pick[1]
            kept[vp_id] = pick[2]

        new_judgments: dict[str, Any] = {}
        if exact:
            new_judgments = kept
            new_method = kept_method or net.comparison_methods.get(keys[0], "pairwise")
        else:
            new_method = "direct"
            for vp_id, entries in per_vp.items():
                vectors = [e[3] for e in entries]
                merged = merge_partial_vectors(vectors, dests)
                new_judgments[vp_id] = merged
                gap = max(
                    (_max_log_ratio_gap(a, b) for i, a in enumerate(vectors) for b in vectors[i + 1 :]),
                    default=0.0,
                )
                if gap > _AGREE_LOG_TOL:
                    notes.append(
                        f"Cluster weights w.r.t. {cluster_name} "
                        f"(view point {vp_names.get(vp_id, vp_id)}): its nodes' cluster "
                        f"weights differed by up to {100 * (math.exp(gap) - 1):.0f}% in "
                        f"ratio; merged into one direct vector."
                    )

        survey = next((net.comparison_survey[k] for k in keys if k in net.comparison_survey), None)
        legacy_methods = {net.comparison_methods[k] for k in keys if k in net.comparison_methods}
        for key in keys:
            net.judgments.pop(key, None)
            net.comparison_methods.pop(key, None)
            net.comparison_survey.pop(key, None)
        if len(dests) < 2:
            continue  # no comparison needed any more
        if new_judgments:
            net.judgments[new_key] = new_judgments
            net.comparison_methods[new_key] = new_method
        elif len(legacy_methods) == 1:
            net.comparison_methods[new_key] = legacy_methods.pop()
        if survey:
            net.comparison_survey[new_key] = dict(survey)
    return notes
