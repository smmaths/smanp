"""Host-created read-only session used by synthesizer analyses."""

from __future__ import annotations

from copy import copy, deepcopy
from typing import Any

import numpy as np

from ._contracts import DecisionContext, Invalid, Option


class SessionContext(DecisionContext):
    """DecisionAPI facade. Scenarios never mutate the source decision."""

    def __init__(self, api, synthesizer_id: str, view_point_ids=None, weights=None):
        self._api = copy(api)
        self._api.decision = deepcopy(api.decision)
        self._api._reused_rows = []
        self.synthesizer_id = synthesizer_id
        syn = api._resolve_synthesizer(synthesizer_id)
        from smanp.synthesis.engine import (
            resolve_view_point_ids,
            resolve_view_point_weights,
        )

        all_ids = [vp.id for vp in api.decision.view_points]
        if view_point_ids is None:
            self._ids = resolve_view_point_ids(syn, all_ids)
        else:
            self._ids = list(view_point_ids)
            if not self._ids:
                raise Invalid("Select at least one view point")
        if weights is None:
            if view_point_ids is None:
                self._weights = resolve_view_point_weights(syn, all_ids)
            else:
                source = resolve_view_point_weights(syn, all_ids)
                chosen = {vid: float(source.get(vid, 0.0)) for vid in self._ids}
                total = sum(chosen.values())
                if total <= 0 and self._ids:
                    chosen = {vid: 1.0 / len(self._ids) for vid in self._ids}
                elif total > 0:
                    chosen = {vid: value / total for vid, value in chosen.items()}
                self._weights = chosen
        else:
            chosen = {str(key): float(value) for key, value in weights.items()}
            total = sum(max(0.0, value) for value in chosen.values())
            if total > 0:
                chosen = {key: max(0.0, value) / total for key, value in chosen.items()}
            self._weights = chosen

    def view_points(self) -> tuple[tuple[str, str, float], ...]:
        names = {vp.id: vp.name for vp in self._api.decision.view_points}
        return tuple(
            (vid, names.get(vid, vid), self._weights.get(vid, 0.0)) for vid in self._ids
        )

    def all_view_points(self) -> tuple[tuple[str, str], ...]:
        return tuple((vp.id, vp.name) for vp in self._api.decision.view_points)

    def alternatives(self) -> tuple[Option, ...]:
        cluster = self._api.decision.root.alternatives_cluster()
        return tuple(
            Option(node.id, node.name, node.description) for node in cluster.nodes
        )

    def synthesizer_info(self) -> dict[str, Any]:
        syn = self._api._resolve_synthesizer(self.synthesizer_id)
        return {
            "id": syn.id,
            "name": syn.name,
            "limit_method": syn.limit_method,
            "combine_order": getattr(syn, "combine_order", None),
            "subnetwork_mode": self._api.decision.subnetwork_mode,
        }

    def node_order(self) -> tuple[dict[str, Any], ...]:
        from smanp.synthesis.engine import node_order

        net = self._api.decision.root
        alt_ids = {node.id for node in net.alternatives_cluster().nodes}
        return tuple(
            {
                "cluster_id": cluster_id,
                "id": node.id,
                "name": node.name,
                "alternative": node.id in alt_ids,
            }
            for cluster_id, node in node_order(net)
        )

    def cluster_mates(self, node_id: str) -> list[int]:
        order = self.node_order()
        cluster_id = next(
            (row["cluster_id"] for row in order if row["id"] == node_id), None
        )
        if cluster_id is None:
            return []
        return [
            index for index, row in enumerate(order) if row["cluster_id"] == cluster_id
        ]

    def synthesize(self) -> dict[str, Any]:
        return deepcopy(
            self._api.synthesize_preview(
                self.synthesizer_id,
                view_point_ids=list(self._ids),
                view_point_weights=dict(self._weights),
            )
        )

    def scenario(self, view_point_ids):
        ids = tuple(view_point_ids)
        if len(set(ids)) != len(ids):
            raise Invalid("Duplicate scenario view points")
        if not ids:
            raise Invalid("Select at least one view point")
        unknown = set(ids) - set(self._ids)
        if unknown:
            raise Invalid("Scenario view points must belong to the synthesizer")
        chosen = {vid: float(self._weights.get(vid, 0.0)) for vid in ids}
        if sum(chosen.values()) <= 0:
            raise Invalid("Choose a view point with positive weight")
        return SessionContext(self._api, self.synthesizer_id, ids, chosen)

    def with_payload(self, comparison, view_point_id, payload, network_id=None):
        clone = SessionContext(self._api, self.synthesizer_id, self._ids, self._weights)
        clone._api.set_judgment(
            comparison, view_point_id, deepcopy(payload), network_id=network_id
        )
        return clone

    def local_priority(self, comparison, view_point_id, network_id=None):
        return dict(
            self._api.local_priority(comparison, view_point_id, network_id=network_id)
        )

    def payload(self, comparison, view_point_id, network_id=None):
        net = self._api.decision.network(network_id)
        value = net.judgments.get(comparison, {}).get(view_point_id)
        return deepcopy(value)

    def comparisons(self, network_id=None):
        net = self._api.decision.network(network_id)
        rows = []
        for item in net.list_comparisons():
            row = dict(item)
            row["options"] = list(self._api.comparison_options(net.id, item["key"]))
            rows.append(row)
        return tuple(rows)

    def networks(self):
        return tuple((net.id, net.name) for net in self._api.decision.networks.values())

    def method_id(self, comparison, network_id=None) -> str:
        net = self._api.decision.network(network_id)
        return net.comparison_methods.get(comparison, "pairwise")

    def nodes(self, network_id=None):
        net = self._api.decision.network(network_id)
        rows = []
        for cluster in net.clusters:
            for node in cluster.nodes:
                rows.append(
                    {
                        "id": node.id,
                        "name": node.name,
                        "cluster_id": cluster.id,
                        "cluster": cluster.name,
                    }
                )
        return tuple(rows)

    def supermatrix(self):
        from smanp.analysis.context import scaled_supermatrix

        return scaled_supermatrix(self._api, self.synthesizer_id).tolist()

    def scores_from_priority(self, values) -> dict[str, float]:
        order = self.node_order()
        scores = {
            row["name"]: float(values[index])
            for index, row in enumerate(order)
            if row["alternative"]
        }
        total = sum(scores.values())
        if total > 0:
            scores = {name: value / total for name, value in scores.items()}
        return scores

    def limit_matrix(self, matrix=None):
        from pyanp.limitmatrix import (
            calculus,
            hiearhcy_formula,
            limit_newhierarchy,
            limit_sinks,
        )

        mat = np.asarray(
            matrix if matrix is not None else self.supermatrix(), dtype=float
        )
        method = self.synthesizer_info()["limit_method"]
        if method == "hierarchy":
            result = hiearhcy_formula(mat)
            return calculus(mat) if result is None else result
        if method == "limit_sinks":
            return limit_sinks(mat)
        if method == "new_hierarchy":
            return limit_newhierarchy(mat)
        return calculus(mat)

    def limit_scores(self, matrix=None) -> dict[str, float]:
        from pyanp.limitmatrix import priority_from_limit

        return self.scores_from_priority(priority_from_limit(self.limit_matrix(matrix)))

    def scores_at_p(
        self, row: int, p: float, *, cluster_nodes, p0mode=0.5
    ) -> dict[str, float]:
        from pyanp.rowsens import row_adjust_priority

        mat = np.asarray(self.supermatrix(), dtype=float)
        pri = row_adjust_priority(
            mat,
            row,
            p,
            cluster_nodes=list(cluster_nodes),
            p0mode=p0mode,
            limit_matrix_calc=self.limit_matrix,
        )
        return self.scores_from_priority(np.asarray(pri, dtype=float))
