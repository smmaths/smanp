from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from smanp.judgment_import import (
    extract_comparison_weights_from_supermatrix,
    pairwise_payload_from_weights,
)
from smanp.methods import registry
from smanp.analysis import get as get_analysis_type
from smanp.analysis import list_types as list_analysis_types
from smanp.model.decision import (
    COMBINE_ORDERS,
    LIMIT_METHODS,
    AnalysisInstance,
    AttachmentRef,
    Decision,
    DocumentRef,
    RatingScale,
    Synthesizer,
    ViewPoint,
)
from smanp.model.ids import new_id
from smanp.model.network import Cluster, Connection, Network, Node
from smanp.storage.package import load_package, save_package
from smanp.synthesis import compare_synthesizers, run_synthesizer


class DecisionAPI:
    """Public mutation API used by CLI, UI, and Jupyter."""

    def __init__(self, decision: Decision | None = None) -> None:
        self.decision = decision or Decision.new()
        self.path: Path | None = None

    # --- persistence ---

    def new(self, name: str = "Untitled") -> Decision:
        self.decision = Decision.new(name)
        self.path = None
        return self.decision

    def open(self, path: str | Path) -> Decision:
        self.path = Path(path)
        self.decision = load_package(self.path)
        return self.decision

    def save(self, path: str | Path | None = None) -> Path:
        target = Path(path) if path else self.path
        if target is None:
            raise ValueError("No path to save")
        if target.suffix != ".smanp":
            target = target.with_suffix(".smanp")
        save_package(self.decision, target)
        self.path = target
        return target

    # --- helpers ---

    def _net(self, network_id: str | None = None) -> Network:
        return self.decision.network(network_id)

    def _rating_scale_map(self) -> dict[str, float]:
        words: dict[str, float] = {}
        for scale in self.decision.rating_scales:
            for word, score in scale.words.items():
                words[word.strip().lower()] = float(score)
        return words

    def comparison_options(self, network_id: str | None, comparison_key: str) -> list[str]:
        net = self._net(network_id)
        if comparison_key.startswith("clusters:"):
            # clusters:{network_id}:{source_node_id}
            # Legacy keys clusters:{network_id} with no source are unused.
            parts = comparison_key.split(":", 2)
            if len(parts) < 3 or not parts[2]:
                raise KeyError(f"Cluster comparison requires a source node: {comparison_key}")
            source_node_id = parts[2]
            return net.node_cluster_destinations(source_node_id)
        if comparison_key.startswith("nc:"):
            # nc:<source>-><dest_cluster>
            body = comparison_key[3:]
            source_id, dest_cluster_id = body.split("->", 1)
            conn = net.connection_for(source_id, dest_cluster_id)
            if conn is None:
                raise KeyError(f"No connection for comparison {comparison_key}")
            return list(conn.dest_node_ids)
        raise KeyError(f"Unknown comparison key: {comparison_key}")

    # --- name / meta ---

    def set_name(self, name: str) -> None:
        self.decision.name = name
        self.decision.root.name = name

    def set_subnetwork_mode(self, mode: str) -> None:
        if mode not in ("v1", "v2"):
            raise ValueError("subnetwork_mode must be v1 or v2")
        self.decision.subnetwork_mode = mode

    def set_prefer_settings(self, prefer: float | None = None, strongly_prefer: float | None = None) -> None:
        if prefer is not None:
            self.decision.prefer = float(prefer)
        if strongly_prefer is not None:
            self.decision.strongly_prefer = float(strongly_prefer)

    # --- view points ---

    def add_view_point(self, name: str, description: str = "") -> ViewPoint:
        self.decision.ensure_unique_view_point_name(name)
        vp = ViewPoint(id=new_id("vp_"), name=name, description=description)
        self.decision.view_points.append(vp)
        return vp

    def rename_view_point(self, vp_id: str, name: str) -> ViewPoint:
        return self.update_view_point(vp_id, name=name)

    def update_view_point(
        self,
        vp_id: str,
        *,
        name: str | None = None,
        description: str | None = None,
    ) -> ViewPoint:
        vp = self.decision.view_point(vp_id)
        if name is not None:
            self.decision.ensure_unique_view_point_name(name, exclude_id=vp_id)
            vp.name = name
        if description is not None:
            vp.description = description
        return vp

    def reorder_view_points(self, ordered_ids: list[str]) -> None:
        by_id = {vp.id: vp for vp in self.decision.view_points}
        if set(ordered_ids) != set(by_id):
            raise ValueError("ordered_ids must list each view point exactly once")
        self.decision.view_points = [by_id[i] for i in ordered_ids]

    def viewpoint_attachments(self, vp_id: str) -> list[AttachmentRef]:
        owner = f"vp:{vp_id}"
        return [a for a in self.decision.attachments if a.owner == owner]

    def remove_view_point(self, vp_id: str) -> None:
        self.decision.view_point(vp_id)
        owner = f"vp:{vp_id}"
        for att in list(self.decision.attachments):
            if att.owner == owner:
                self.remove_attachment(att.id)
        self.decision.view_points = [vp for vp in self.decision.view_points if vp.id != vp_id]
        for net in self.decision.networks.values():
            for key, by_vp in list(net.judgments.items()):
                by_vp.pop(vp_id, None)
        for syn in self.decision.synthesizers:
            if syn.locked:
                continue
            syn.view_point_ids = [x for x in syn.view_point_ids if x != vp_id]

    # --- alternatives / clusters / nodes ---

    def add_alternative(self, name: str, description: str = "", network_id: str | None = None) -> Node:
        net = self._net(network_id or self.decision.root.id)
        net.ensure_unique_node_name(name)
        cluster = net.alternatives_cluster()
        node = Node(id=new_id("nd_"), name=name, description=description)
        cluster.nodes.append(node)
        return node

    def update_alternative(
        self,
        node_id: str,
        *,
        name: str | None = None,
        description: str | None = None,
        network_id: str | None = None,
    ) -> Node:
        net = self._net(network_id or self.decision.root.id)
        _, node = net.find_node(node_id)
        if name is not None:
            net.ensure_unique_node_name(name, exclude_id=node_id)
            node.name = name
        if description is not None:
            node.description = description
        return node

    def remove_alternative(self, node_id: str, network_id: str | None = None) -> None:
        owner = f"alt:{node_id}"
        for att in list(self.decision.attachments):
            if att.owner == owner:
                self.remove_attachment(att.id)
        self.remove_node(node_id, network_id=network_id or self.decision.root.id)

    def reorder_alternatives(
        self,
        ordered_ids: list[str],
        network_id: str | None = None,
    ) -> None:
        net = self._net(network_id or self.decision.root.id)
        cluster = net.alternatives_cluster()
        by_id = {n.id: n for n in cluster.nodes}
        if set(ordered_ids) != set(by_id):
            raise ValueError("ordered_ids must list each alternative exactly once")
        cluster.nodes = [by_id[i] for i in ordered_ids]

    def alternative_attachments(self, node_id: str) -> list[AttachmentRef]:
        owner = f"alt:{node_id}"
        return [a for a in self.decision.attachments if a.owner == owner]

    def add_cluster(
        self,
        name: str,
        *,
        x: float = 40.0,
        y: float = 40.0,
        network_id: str | None = None,
    ) -> Cluster:
        net = self._net(network_id)
        net.ensure_unique_cluster_name(name)
        cluster = Cluster(id=new_id("cl_"), name=name, x=x, y=y)
        net.clusters.append(cluster)
        return cluster

    def move_cluster(self, cluster_id: str, x: float, y: float, network_id: str | None = None) -> Cluster:
        cluster = self._net(network_id).cluster(cluster_id)
        cluster.x = float(x)
        cluster.y = float(y)
        return cluster

    def rename_cluster(self, cluster_id: str, name: str, network_id: str | None = None) -> Cluster:
        net = self._net(network_id)
        net.ensure_unique_cluster_name(name, exclude_id=cluster_id)
        cluster = net.cluster(cluster_id)
        cluster.name = name
        return cluster

    def remove_cluster(self, cluster_id: str, network_id: str | None = None) -> None:
        net = self._net(network_id)
        cluster = net.cluster(cluster_id)
        if cluster.name == "Alternatives" and net.id == self.decision.root.id:
            raise ValueError("Cannot remove the Alternatives cluster from the root network")
        node_ids = {n.id for n in cluster.nodes}
        net.clusters = [c for c in net.clusters if c.id != cluster_id]
        net.connections = [
            c
            for c in net.connections
            if c.dest_cluster_id != cluster_id and c.source_node_id not in node_ids
        ]
        self._cleanup_judgments(net)

    def add_node(
        self,
        cluster_id: str,
        name: str,
        description: str = "",
        network_id: str | None = None,
    ) -> Node:
        net = self._net(network_id)
        net.ensure_unique_node_name(name)
        cluster = net.cluster(cluster_id)
        node = Node(id=new_id("nd_"), name=name, description=description)
        cluster.nodes.append(node)
        return node

    def rename_node(self, node_id: str, name: str, network_id: str | None = None) -> Node:
        net = self._net(network_id)
        net.ensure_unique_node_name(name, exclude_id=node_id)
        _, node = net.find_node(node_id)
        node.name = name
        return node

    def remove_node(self, node_id: str, network_id: str | None = None) -> None:
        net = self._net(network_id)
        cluster, _ = net.find_node(node_id)
        cluster.nodes = [n for n in cluster.nodes if n.id != node_id]
        for conn in net.connections:
            if node_id in conn.dest_node_ids:
                conn.dest_node_ids = [d for d in conn.dest_node_ids if d != node_id]
        net.connections = [c for c in net.connections if c.source_node_id != node_id]
        # Drop empty connections
        net.connections = [c for c in net.connections if c.dest_node_ids]
        self.decision.v1_subnetworks.pop(node_id, None)
        self._cleanup_judgments(net)

    # --- connections ---

    def connect(
        self,
        source_node_id: str,
        dest_node_id: str,
        network_id: str | None = None,
    ) -> Connection:
        net = self._net(network_id)
        net.find_node(source_node_id)
        dest_cluster, _ = net.find_node(dest_node_id)
        conn = net.connection_for(source_node_id, dest_cluster.id)
        if conn is None:
            conn = Connection(
                id=new_id("cn_"),
                source_node_id=source_node_id,
                dest_cluster_id=dest_cluster.id,
                dest_node_ids=[dest_node_id],
            )
            net.connections.append(conn)
        elif dest_node_id not in conn.dest_node_ids:
            conn.dest_node_ids.append(dest_node_id)
        return conn

    def disconnect(
        self,
        source_node_id: str,
        dest_node_id: str,
        network_id: str | None = None,
    ) -> None:
        net = self._net(network_id)
        dest_cluster, _ = net.find_node(dest_node_id)
        conn = net.connection_for(source_node_id, dest_cluster.id)
        if conn is None:
            return
        conn.dest_node_ids = [d for d in conn.dest_node_ids if d != dest_node_id]
        if not conn.dest_node_ids:
            net.connections = [c for c in net.connections if c.id != conn.id]
            self.decision.v2_subnetworks.pop(conn.id, None)
        self._cleanup_judgments(net)

    # --- subnetworks ---

    def create_subnetwork(
        self,
        *,
        parent_node_id: str | None = None,
        connection_id: str | None = None,
        name: str | None = None,
        network_id: str | None = None,
    ) -> Network:
        net = self._net(network_id)
        mode = self.decision.subnetwork_mode
        if mode == "v2":
            if not connection_id:
                raise ValueError("v2 subnetworks require connection_id")
            conn = net.connection(connection_id)
            parent_node_id = conn.source_node_id
            key = connection_id
            index = self.decision.v2_subnetworks
        else:
            if not parent_node_id:
                raise ValueError("v1 subnetworks require parent_node_id")
            net.find_node(parent_node_id)
            key = parent_node_id
            index = self.decision.v1_subnetworks

        if key in index:
            return self.decision.network(index[key])

        _, parent = net.find_node(parent_node_id)
        child = Network.new_root(name or f"{parent.name} factors")
        # Child starts with Alternatives empty; user builds it
        self.decision.networks[child.id] = child
        index[key] = child.id

        # Keep counterpart index up to date when empty
        if mode == "v2":
            if parent_node_id not in self.decision.v1_subnetworks:
                self.decision.v1_subnetworks[parent_node_id] = child.id
        else:
            for conn in net.connections:
                if conn.source_node_id == parent_node_id and conn.id not in self.decision.v2_subnetworks:
                    self.decision.v2_subnetworks[conn.id] = child.id
        return child

    def open_subnetwork(
        self,
        *,
        parent_node_id: str | None = None,
        connection_id: str | None = None,
    ) -> Network | None:
        if self.decision.subnetwork_mode == "v2":
            nid = self.decision.v2_subnetworks.get(connection_id or "")
        else:
            nid = self.decision.v1_subnetworks.get(parent_node_id or "")
        return self.decision.network(nid) if nid else None

    def delete_subnetwork(
        self,
        *,
        parent_node_id: str | None = None,
        connection_id: str | None = None,
    ) -> None:
        if self.decision.subnetwork_mode == "v2":
            key = connection_id or ""
            index = self.decision.v2_subnetworks
        else:
            key = parent_node_id or ""
            index = self.decision.v1_subnetworks
        nid = index.pop(key, None)
        if not nid:
            return
        still_used = nid in self.decision.v1_subnetworks.values() or nid in self.decision.v2_subnetworks.values()
        if not still_used and nid != self.decision.root.id:
            self.decision.networks.pop(nid, None)

    # --- documents / attachments ---

    def set_context_markdown(self, text: str, doc_id: str | None = None) -> DocumentRef:
        if doc_id is None:
            setup_docs = [d for d in self.decision.documents if d.role == "setup" and d.owner == "model"]
            if not setup_docs:
                doc_id = new_id("doc_")
                ref = DocumentRef(id=doc_id, title="Context", role="setup", owner="model")
                self.decision.documents.append(ref)
            else:
                ref = setup_docs[0]
                doc_id = ref.id
        else:
            ref = self.decision.document(doc_id)
        self.decision.document_bodies[doc_id] = text
        return ref

    def get_context_markdown(self) -> str:
        for doc in self.decision.documents:
            if doc.role == "setup" and doc.owner == "model":
                return self.decision.document_bodies.get(doc.id, "")
        return ""

    def add_document(self, title: str, body: str = "", *, role: str = "setup", owner: str = "model") -> DocumentRef:
        doc_id = new_id("doc_")
        ref = DocumentRef(id=doc_id, title=title, role=role, owner=owner)
        self.decision.documents.append(ref)
        self.decision.document_bodies[doc_id] = body
        return ref

    def set_document_body(self, doc_id: str, body: str) -> None:
        self.decision.document(doc_id)
        self.decision.document_bodies[doc_id] = body

    def add_attachment(
        self,
        original_filename: str,
        data: bytes,
        *,
        title: str | None = None,
        role: str = "setup",
        owner: str = "model",
    ) -> AttachmentRef:
        att_id = new_id("att_")
        ref = AttachmentRef(
            id=att_id,
            title=title or original_filename,
            role=role,
            owner=owner,
            original_filename=Path(original_filename).name,
        )
        self.decision.attachments.append(ref)
        self.decision.attachment_bytes[att_id] = data
        if owner.startswith("alt:"):
            node_id = owner.split(":", 1)[1]
            _, node = self.decision.root.find_node(node_id)
            if att_id not in node.attachment_ids:
                node.attachment_ids.append(att_id)
        return ref

    def remove_attachment(self, att_id: str) -> None:
        self.decision.attachment(att_id)
        self.decision.attachments = [a for a in self.decision.attachments if a.id != att_id]
        self.decision.attachment_bytes.pop(att_id, None)
        for net in self.decision.networks.values():
            for cluster in net.clusters:
                for node in cluster.nodes:
                    node.attachment_ids = [x for x in node.attachment_ids if x != att_id]

    # --- rating scales ---

    def add_rating_scale(
        self,
        name: str,
        words: dict[str, float] | None = None,
    ) -> RatingScale:
        scale = RatingScale(
            id=new_id("rs_"),
            name=name,
            words=dict(words or {"low": 0.2, "medium": 0.5, "high": 0.8}),
        )
        self.decision.rating_scales.append(scale)
        return scale

    def update_rating_scale(
        self,
        scale_id: str,
        *,
        name: str | None = None,
        words: dict[str, float] | None = None,
    ) -> RatingScale:
        scale = self.decision.rating_scale(scale_id)
        if name is not None:
            scale.name = name
        if words is not None:
            scale.words = {str(k): float(v) for k, v in words.items()}
        return scale

    def delete_rating_scale(self, scale_id: str) -> None:
        self.decision.rating_scale(scale_id)
        self.decision.rating_scales = [s for s in self.decision.rating_scales if s.id != scale_id]

    def ensure_default_rating_scale(self) -> RatingScale:
        if self.decision.rating_scales:
            return self.decision.rating_scales[0]
        return self.add_rating_scale("Default")

    # --- judgments ---

    def set_comparison_method(
        self,
        comparison_key: str,
        method_id: str,
        network_id: str | None = None,
    ) -> None:
        registry.get(method_id)
        net = self._net(network_id)
        net.comparison_methods[comparison_key] = method_id

    def set_judgment(
        self,
        comparison_key: str,
        view_point_id: str,
        payload: Any,
        network_id: str | None = None,
    ) -> None:
        self.decision.view_point(view_point_id)
        net = self._net(network_id)
        method_id = net.comparison_methods.get(comparison_key, "pairwise")
        method = registry.get(method_id)
        options = self.comparison_options(network_id, comparison_key)
        method.validate(payload, options)
        net.judgments.setdefault(comparison_key, {})[view_point_id] = payload

    def backfill_pairwise_from_supermatrix(
        self,
        matrix: Any,
        *,
        view_point_ids: list[str] | None = None,
        network_id: str | None = None,
        method_id: str = "pairwise",
    ) -> dict[str, Any]:
        """
        Recover local priorities from a scaled/unscaled supermatrix and store them
        as consistent pairwise (ratio) judgments for each comparison.

        ``matrix`` must be n×n in the model's cluster/node order. Ratios within each
        destination-cluster block recover node locals; cluster weights follow pyanp's
        average-column-then-block-sum rule.
        """
        net = self._net(network_id)
        mat = np.asarray(matrix, dtype=float)
        node_ids: list[str] = []
        cluster_ids: list[str] = []
        cluster_sizes: list[int] = []
        for cluster in net.clusters:
            cluster_ids.append(cluster.id)
            cluster_sizes.append(len(cluster.nodes))
            for node in cluster.nodes:
                node_ids.append(node.id)

        comparisons = net.list_comparisons()
        enriched: list[dict[str, Any]] = []
        for cmp_ in comparisons:
            row = dict(cmp_)
            if row["kind"] == "clusters":
                row["dest_cluster_ids"] = net.node_cluster_destinations(row["source_node_id"])
            enriched.append(row)

        connection_dests: dict[tuple[str, str], list[str]] = {}
        for conn in net.connections:
            connection_dests[(conn.source_node_id, conn.dest_cluster_id)] = list(conn.dest_node_ids)

        weight_map = extract_comparison_weights_from_supermatrix(
            mat,
            cluster_sizes=cluster_sizes,
            node_ids=node_ids,
            cluster_ids=cluster_ids,
            comparisons=enriched,
            connection_dests=connection_dests,
        )

        if view_point_ids is None:
            vps = [vp.id for vp in self.decision.view_points]
        else:
            vps = list(view_point_ids)
            for vp_id in vps:
                self.decision.view_point(vp_id)

        registry.get(method_id)
        filled = 0
        for key, weights in weight_map.items():
            options = self.comparison_options(network_id, key)
            # Restrict to comparison options; drop zeros that are not options
            pruned = {oid: float(weights.get(oid, 0.0)) for oid in options}
            if sum(pruned.values()) <= 0:
                continue
            if method_id == "direct":
                payload: Any = pruned
            else:
                payload = pairwise_payload_from_weights(options, pruned)
                if not payload and len(options) > 1:
                    # All-zero or single positive — leave equal; skip
                    continue
            net.comparison_methods[key] = method_id
            for vp_id in vps:
                self.set_judgment(key, vp_id, payload, network_id=network_id)
            filled += 1

        return {
            "comparisons_filled": filled,
            "comparisons_total": len(comparisons),
            "view_points": list(vps),
            "method": method_id,
        }

    def local_priority(
        self,
        comparison_key: str,
        view_point_id: str | None = None,
        network_id: str | None = None,
    ) -> dict[str, float]:
        net = self._net(network_id)
        method_id = net.comparison_methods.get(comparison_key, "pairwise")
        method = registry.get(method_id)
        options = self.comparison_options(network_id, comparison_key)
        payload = None
        if view_point_id:
            payload = net.judgments.get(comparison_key, {}).get(view_point_id)
        return method.local_priority(
            payload,
            options,
            prefer=self.decision.prefer,
            strongly_prefer=self.decision.strongly_prefer,
            rating_scale=self._rating_scale_map(),
        )

    def _cleanup_judgments(self, net: Network) -> None:
        valid = {c["key"] for c in net.list_comparisons()}
        net.comparison_methods = {k: v for k, v in net.comparison_methods.items() if k in valid}
        net.judgments = {k: v for k, v in net.judgments.items() if k in valid}

    # --- synthesizers ---

    def _resolve_synthesizer(self, synthesizer_id: str | None = None) -> Synthesizer:
        self.decision.ensure_standard_synthesizer()
        if synthesizer_id is None:
            return self.decision.standard_synthesizer()
        try:
            return self.decision.synthesizer(synthesizer_id)
        except KeyError:
            by_name = self.decision.synthesizer_by_name(synthesizer_id)
            if by_name is None:
                raise
            return by_name

    def list_synthesizers(self) -> list[Synthesizer]:
        self.decision.ensure_standard_synthesizer()
        return list(self.decision.synthesizers)

    def add_synthesizer(
        self,
        name: str,
        *,
        view_point_ids: list[str] | None = None,
        view_point_weights: dict[str, float] | None = None,
        combine: str = "average_then_limit",
        limit_method: str = "calculus",
    ) -> Synthesizer:
        self.decision.ensure_unique_synthesizer_name(name)
        if combine not in COMBINE_ORDERS:
            raise ValueError(f"Unknown combine order: {combine}")
        if limit_method not in LIMIT_METHODS:
            raise ValueError(f"Unknown limit method: {limit_method}")
        vps = list(view_point_ids) if view_point_ids is not None else []
        known = {vp.id for vp in self.decision.view_points}
        for vp_id in vps:
            if vp_id not in known:
                raise KeyError(f"Unknown view point: {vp_id}")
        weights = {
            str(k): max(0.0, float(v))
            for k, v in (view_point_weights or {}).items()
            if str(k) in known
        }
        syn = Synthesizer(
            id=new_id("syn_"),
            name=name,
            view_point_ids=vps,
            view_point_weights=weights,
            combine=combine,
            limit_method=limit_method,
            locked=False,
        )
        self.decision.synthesizers.append(syn)
        return syn

    def update_synthesizer(
        self,
        synthesizer_id: str,
        *,
        name: str | None = None,
        view_point_ids: list[str] | None = None,
        view_point_weights: dict[str, float] | None = None,
        combine: str | None = None,
        limit_method: str | None = None,
    ) -> Synthesizer:
        syn = self._resolve_synthesizer(synthesizer_id)
        if name is not None:
            if syn.locked and name != syn.name:
                raise ValueError("Cannot rename the Standard synthesizer")
            self.decision.ensure_unique_synthesizer_name(name, exclude_id=syn.id)
            syn.name = name
        if view_point_ids is not None:
            if syn.locked:
                syn.view_point_ids = []
            else:
                known = {vp.id for vp in self.decision.view_points}
                for vp_id in view_point_ids:
                    if vp_id not in known:
                        raise KeyError(f"Unknown view point: {vp_id}")
                syn.view_point_ids = list(view_point_ids)
        if view_point_weights is not None:
            known = {vp.id for vp in self.decision.view_points}
            syn.view_point_weights = {
                str(k): max(0.0, float(v))
                for k, v in view_point_weights.items()
                if str(k) in known
            }
        if combine is not None:
            if combine not in COMBINE_ORDERS:
                raise ValueError(f"Unknown combine order: {combine}")
            syn.combine = combine
        if limit_method is not None:
            if limit_method not in LIMIT_METHODS:
                raise ValueError(f"Unknown limit method: {limit_method}")
            syn.limit_method = limit_method
        return syn

    def remove_synthesizer(self, synthesizer_id: str) -> None:
        syn = self._resolve_synthesizer(synthesizer_id)
        if syn.locked:
            raise ValueError("Cannot remove the Standard synthesizer")
        self.decision.synthesizers = [s for s in self.decision.synthesizers if s.id != syn.id]
        self.decision.ensure_standard_synthesizer()

    def synthesize(self, synthesizer_id: str | None = None) -> dict[str, Any]:
        """Synthesize alternative scores for the root network."""
        syn = self._resolve_synthesizer(synthesizer_id)
        vp_ids = [vp.id for vp in self.decision.view_points]

        def _local(comparison_key: str, view_point_id: str | None) -> dict[str, float]:
            return self.local_priority(comparison_key, view_point_id, network_id=self.decision.root.id)

        return run_synthesizer(
            net=self.decision.root,
            synthesizer=syn,
            view_point_ids=vp_ids,
            local_priority=_local,
        )

    def compare_synthesizers(
        self,
        synthesizer_ids: list[str] | None = None,
        *,
        mode: str = "scores",
        top_n: int = 3,
    ) -> dict[str, Any]:
        self.decision.ensure_standard_synthesizer()
        if synthesizer_ids:
            synths = [self._resolve_synthesizer(sid) for sid in synthesizer_ids]
        else:
            synths = list(self.decision.synthesizers)
        results = [self.synthesize(syn.id) for syn in synths]
        baseline = self.decision.standard_synthesizer()
        return compare_synthesizers(
            results,
            mode=mode,
            top_n=top_n,
            baseline_id=baseline.id,
        )

    # --- analyses ---

    def list_analysis_types(self) -> list[Any]:
        return list_analysis_types()

    def list_analyses(self) -> list[AnalysisInstance]:
        return list(self.decision.analyses)

    def add_analysis(
        self,
        type_id: str,
        name: str | None = None,
        *,
        synthesizer_id: str | None = None,
        options: dict[str, Any] | None = None,
    ) -> AnalysisInstance:
        atype = get_analysis_type(type_id)
        opts = atype.validate_options(options or atype.default_options())
        syn_id: str | None = None
        if atype.requires_synthesizer:
            syn = self._resolve_synthesizer(synthesizer_id)
            syn_id = syn.id
        display = name or f"New {atype.name}"
        self.decision.ensure_unique_analysis_name(display)
        item = AnalysisInstance(
            id=new_id("an_"),
            name=display,
            type_id=atype.id,
            synthesizer_id=syn_id,
            options=opts,
        )
        self.decision.analyses.append(item)
        return item

    def update_analysis(
        self,
        analysis_id: str,
        *,
        name: str | None = None,
        synthesizer_id: str | None = None,
        options: dict[str, Any] | None = None,
        clear_synthesizer: bool = False,
    ) -> AnalysisInstance:
        item = self.decision.analysis(analysis_id)
        atype = get_analysis_type(item.type_id)
        if name is not None:
            self.decision.ensure_unique_analysis_name(name, exclude_id=item.id)
            item.name = name
        if clear_synthesizer:
            if atype.requires_synthesizer:
                raise ValueError(f"Analysis type {atype.id} requires a synthesizer")
            item.synthesizer_id = None
        elif synthesizer_id is not None:
            if not atype.requires_synthesizer:
                item.synthesizer_id = None
            else:
                item.synthesizer_id = self._resolve_synthesizer(synthesizer_id).id
        if options is not None:
            item.options = atype.validate_options(options)
        return item

    def remove_analysis(self, analysis_id: str) -> None:
        self.decision.analysis(analysis_id)
        self.decision.analyses = [a for a in self.decision.analyses if a.id != analysis_id]

    def run_analysis(self, analysis_id: str) -> dict[str, Any]:
        item = self.decision.analysis(analysis_id)
        atype = get_analysis_type(item.type_id)
        if atype.requires_synthesizer and not item.synthesizer_id:
            item.synthesizer_id = self.decision.standard_synthesizer().id
        return atype.run(
            self,
            synthesizer_id=item.synthesizer_id,
            options=atype.validate_options(item.options),
        )
