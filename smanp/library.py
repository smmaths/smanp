from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import numpy as np

from smanp.judgment_import import (
    extract_comparison_weights_from_supermatrix,
    pairwise_payload_from_weights,
)
from smanp.catalog import Catalog, LocalMethod
from smanp.plugin import AnalysisContext, Comparison, Option, PriorityResult, calculate
from smanp.model.decision import (
    COMBINE_AVERAGE_THEN_LIMIT,
    COMBINE_LIMIT_THEN_AVERAGE,
    COMBINE_ORDERS,
    BINDING_MULTIPLY,
    FORMULA_ADDITIVE,
    FORMULA_BINDINGS,
    FORMULA_INVERT_MODES,
    FORMULA_KINDS,
    FORMULA_NONE,
    INVERT_NORMAL,
    LIMIT_METHODS,
    AnalysisInstance,
    AttachmentRef,
    Decision,
    DocumentRef,
    RatingScale,
    Report,
    ReportFile,
    Synthesizer,
    ViewPoint,
    utc_now_iso,
)
from smanp.reports.prompts import report_prompt as build_report_prompt
from smanp.reports.prompts import stage_update_prompt as build_stage_update_prompt
from smanp.reports.status import ReportStatus, report_status
from smanp.reports.templates import (
    ReportTemplate,
    delete_user_template,
    list_templates,
    save_user_template,
    search_templates,
    template_by_id,
)
from smanp.model.ids import new_id
from smanp.model.network import (
    ALTERNATIVES_CLUSTER,
    COMBINER_KINDS,
    Cluster,
    Connection,
    Network,
    Node,
)
from smanp.storage import ApprovalStore, load_package, save_package
from smanp.storage.gate import blocks, enforce
from smanp.synthesis import compare_synthesizers, run_synthesizer
from smanp.synthesis.formula import FormulaError, combine_subnet_scores
from smanp.synthesis.engine import (
    PreparedNetwork,
    _ranked_rows,
    evaluate_alt_scores,
    evaluate_globals,
    matrices_from_prepared,
    prepare_network_synthesis,
    resolve_view_point_ids,
    resolve_view_point_weights,
)


@dataclass
class PreparedSynthesisSession:
    """Reusable prepare() results across weight remixes (live slider drag)."""

    key: tuple[Any, ...] = ()
    prepared_by_net: dict[str, PreparedNetwork] = field(default_factory=dict)
    # Cache: (child_net_id, view_point_id) -> globals by name (for v2 feed).
    v2_child_globals: dict[tuple[str, str], dict[str, float]] = field(default_factory=dict)
    # Scratch overrides while resolving v2 feedback fixed points.
    v2_feed_overrides: dict[tuple[str, str], dict[str, float]] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    resolving_v2_feeds: bool = False

    def clear(self) -> None:
        self.key = ()
        self.prepared_by_net.clear()
        self.v2_child_globals.clear()
        self.v2_feed_overrides.clear()
        self.warnings.clear()
        self.resolving_v2_feeds = False


class DecisionAPI:
    """Public mutation API used by CLI, UI, and Jupyter."""

    review = None

    @property
    def catalog(self) -> Catalog:
        return self.decision.catalog

    def _ensure_plugin(self, capability_id: str) -> None:
        if ":" not in capability_id:
            return
        package, _local = capability_id.split(":", 1)
        try:
            self.catalog.release(package)
            return
        except KeyError:
            pass
        from smanp.catalog import Release
        from smanp.plugins.loader import bind_artifact
        from smanp.plugins.store import PluginStore
        from smanp.storage.inspection import inspect_artifact

        from smanp.plugins.store import attach_host

        store = attach_host(self.approvals)
        matches = [
            row
            for row in store.records()
            if row["id"] == package and row.get("enabled", True)
        ]
        official = [row for row in matches if row.get("source") == "official"]
        if len(official) == 1:
            matches = official
        if len(matches) != 1:
            raise KeyError(f"Unknown judgment method: {capability_id}")
        row = matches[0]
        artifact = inspect_artifact(row["path"])
        if (artifact.digest != row["digest"] or artifact.manifest["id"] != package
                or artifact.manifest["version"] != row["version"]):
            raise ValueError("Installed plugin does not match its release record")
        self.approvals.require(artifact, decision=self.path)
        bind_artifact(
            self.catalog,
            artifact,
        )
        self.catalog.pin(Release(row["id"], row["version"], row["digest"]))
        self.catalog.install_legacy_aliases()

    def _bind_available_plugins(self) -> None:
        from smanp.plugins.loader import bind_artifact
        from smanp.plugins.store import PluginStore, attach_host
        from smanp.storage.inspection import inspect_artifact

        store = attach_host(self.approvals)
        grouped: dict[str, list] = {}
        for row in PluginStore().records():
            if row.get("enabled", True):
                grouped.setdefault(row["id"], []).append(row)
        for package, rows in grouped.items():
            try:
                self.catalog.release(package)
                continue
            except KeyError:
                pass
            official = [row for row in rows if row.get("source") == "official"]
            chosen = official if len(official) == 1 else rows
            if len(chosen) != 1:
                continue
            row = chosen[0]
            try:
                artifact = inspect_artifact(row["path"])
                if (artifact.digest != row["digest"] or artifact.manifest["id"] != package
                        or artifact.manifest["version"] != row["version"]):
                    continue
                self.approvals.require(artifact, decision=self.path)
                bind_artifact(self.catalog, artifact)
                self.catalog.install_legacy_aliases()
            except Exception:
                continue

    def require_approved(self, *, edits=None, review=None) -> None:
        snapshot = self.decision.package_snapshot
        enforce(
            self.approvals, self.path, blocks(self.decision, edits),
            snapshot.plugins if snapshot else (), review=review,
            session=self._session if self.path is None else None,
        )

    def __init__(self, decision: Decision | None = None) -> None:
        self._session: set[str] = set()
        self.approvals = ApprovalStore()
        self.decision = decision or Decision.new()
        self.path: Path | None = None
        self.use_saved_priorities = False
        self._reused_rows: list[dict] = []
        if decision is None:
            self._bind_available_plugins()

    # --- persistence ---

    def new(
        self,
        name: str = "Untitled",
        *,
        prefer: float | None = None,
        strongly_prefer: float | None = None,
        subnetwork_mode: str | None = None,
    ) -> Decision:
        """Create an untitled decision.

        Optional ``prefer`` / ``strongly_prefer`` / ``subnetwork_mode`` override the
        library hardcodes (used by the UI for app Configuration defaults).
        """
        self._session.clear()
        self.decision = Decision.new(name)
        self.path = None
        if prefer is not None:
            self.decision.prefer = float(prefer)
        if strongly_prefer is not None:
            self.decision.strongly_prefer = float(strongly_prefer)
        if subnetwork_mode is not None:
            if subnetwork_mode not in ("v1", "v2"):
                raise ValueError("subnetwork_mode must be v1 or v2")
            self.decision.subnetwork_mode = subnetwork_mode
        self._bind_available_plugins()
        return self.decision

    def open(self, path: str | Path, *, review_package=None) -> Decision:
        target = Path(path)
        self.decision = load_package(
            target, approvals=self.approvals, review=self.review, review_package=review_package
        )
        self._session.clear()
        self.path = target
        self._bind_available_plugins()
        return self.decision

    def import_sdmod(self, path: str | Path) -> list[str]:
        """Import a SuperDecisions ``.sdmod`` file into an untitled decision.

        Sets ``self.decision`` and ``self.path = None`` (Save As ``.smanp``).
        Returns importer warnings.
        """
        from smanp.sdmod_import import import_sdmod_file

        result = import_sdmod_file(path)
        grants = set()
        enforce(self.approvals, None, blocks(result.decision), review=self.review, session=grants)
        self._session = grants
        self.decision = result.decision
        self.path = None
        self._bind_available_plugins()
        return list(result.warnings)

    def save(self, path: str | Path | None = None, *, before_replace=None) -> Path:
        target = Path(path) if path else self.path
        if target is None:
            raise ValueError("No path to save")
        if target.suffix != ".smanp":
            target = target.with_suffix(".smanp")
        self.require_approved(review=self.review)
        if target != self.path and self.review is not None:
            enforce(self.approvals, target, blocks(self.decision), review=self.review)
        save_package(self.decision, target, before_replace=before_replace)
        from smanp.plugins.store import attach_host, inspect_kwargs
        from smanp.storage.inspection import inspect_package

        plugins = attach_host(self.approvals)
        snapshot = inspect_package(target, **inspect_kwargs(plugins, self.approvals))
        if snapshot.plugins or "plugins/saved-priorities.json" in snapshot.files:
            self.decision.package_snapshot = snapshot
        else:
            self.decision.package_snapshot = None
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
            # clusters:{network_id}:{source_cluster_id}
            parts = comparison_key.split(":", 2)
            if len(parts) < 3 or not parts[2]:
                raise KeyError(f"Cluster comparison requires a source cluster: {comparison_key}")
            source_cluster_id = parts[2]
            try:
                net.cluster(source_cluster_id)
            except KeyError as exc:
                raise KeyError(f"Unknown source cluster in {comparison_key}") from exc
            return net.cluster_destinations(source_cluster_id)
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
        self._touch_model()
        self.decision.root.name = name

    def set_subnetwork_mode(self, mode: str) -> None:
        if mode not in ("v1", "v2"):
            raise ValueError("subnetwork_mode must be v1 or v2")
        if mode != self.decision.subnetwork_mode and self.has_any_subnetworks():
            raise ValueError("Remove all subnetworks before changing mode in place, or use convert_subnetwork_mode for a new model.")
        self.decision.subnetwork_mode = mode

    def convert_subnetwork_mode(self, mode: str):
        """Build an independent, unsaved model and its approximation report."""
        from smanp.conversion import convert

        return convert(self, mode)

    def has_any_subnetworks(self) -> bool:
        return bool(self.decision.v1_subnetworks) or bool(self.decision.v2_subnetworks)

    def network_is_v1_control(self, network_id: str | None = None) -> bool:
        """True when this network has at least one v1 child subnet."""
        net = self._net(network_id)
        # A network is a control if any of its nodes host a v1 subnet.
        for node_id, child_id in self.decision.v1_subnetworks.items():
            try:
                net.find_node(node_id)
            except KeyError:
                continue
            if child_id in self.decision.networks:
                return True
        return False

    def v1_child_network_id(self, parent_node_id: str) -> str | None:
        return self.decision.v1_subnetworks.get(parent_node_id)

    def v1_hosts_in_network(self, network_id: str | None = None) -> list[Node]:
        net = self._net(network_id)
        hosts: list[Node] = []
        for cluster in net.clusters:
            for node in cluster.nodes:
                if node.id in self.decision.v1_subnetworks:
                    hosts.append(node)
        return hosts

    def v1_leaf_network_ids(self) -> list[str]:
        """Networks that have Alternatives and no further v1 children (from their nodes)."""
        if self.decision.subnetwork_mode != "v1" or not self.decision.v1_subnetworks:
            return [self.decision.root.id]
        child_ids = set(self.decision.v1_subnetworks.values())
        leaves: list[str] = []
        for nid, net in self.decision.networks.items():
            hosts_here = any(
                node.id in self.decision.v1_subnetworks
                for cluster in net.clusters
                for node in cluster.nodes
            )
            if hosts_here:
                continue
            # Prefer networks that appear as v1 children, or root if flat.
            if nid in child_ids or nid == self.decision.root.id:
                try:
                    alts = net.alternatives_cluster()
                except KeyError:
                    continue
                if alts.nodes or nid in child_ids:
                    leaves.append(nid)
        # All child leaf networks that are not themselves hosts
        for child_id in child_ids:
            if child_id in leaves:
                continue
            child = self.decision.networks.get(child_id)
            if child is None:
                continue
            hosts_here = any(
                node.id in self.decision.v1_subnetworks
                for cluster in child.clusters
                for node in cluster.nodes
            )
            if not hosts_here:
                leaves.append(child_id)
        # Deduplicate preserving order
        seen: set[str] = set()
        out: list[str] = []
        for nid in leaves:
            if nid not in seen:
                seen.add(nid)
                out.append(nid)
        return out or [self.decision.root.id]

    def uses_leaf_alternatives(self) -> bool:
        return (
            self.decision.subnetwork_mode == "v1"
            and bool(self.decision.v1_subnetworks)
        )

    def alternatives_network_id(self) -> str:
        """Network whose Alternatives cluster Setup should edit."""
        if not self.uses_leaf_alternatives():
            return self.decision.root.id
        leaves = self.v1_leaf_network_ids()
        return leaves[0] if leaves else self.decision.root.id

    def sync_v1_leaf_alternatives(self, canonical_network_id: str | None = None) -> None:
        """Copy alternative names/order from one leaf to all other v1 leaves."""
        if not self.uses_leaf_alternatives():
            return
        leaves = self.v1_leaf_network_ids()
        if len(leaves) < 2:
            return
        source_id = canonical_network_id or leaves[0]
        source = self.decision.network(source_id)
        try:
            source_alts = source.alternatives_cluster()
        except KeyError:
            return
        names = [n.name for n in source_alts.nodes]
        descriptions = {n.name: n.description for n in source_alts.nodes}
        for leaf_id in leaves:
            if leaf_id == source_id:
                continue
            leaf = self.decision.network(leaf_id)
            try:
                alts = leaf.alternatives_cluster()
            except KeyError:
                alts = Cluster(id=new_id("cl_"), name=ALTERNATIVES_CLUSTER, x=520.0, y=80.0)
                leaf.clusters.append(alts)
            by_name = {n.name: n for n in alts.nodes}
            new_nodes: list[Node] = []
            for name in names:
                if name in by_name:
                    node = by_name[name]
                    node.description = descriptions.get(name, node.description)
                    new_nodes.append(node)
                else:
                    new_nodes.append(
                        Node(
                            id=new_id("nd_"),
                            name=name,
                            description=descriptions.get(name, ""),
                        )
                    )
            removed = {n.id for n in alts.nodes if n.name not in set(names)}
            alts.nodes = new_nodes
            if removed:
                leaf.connections = [
                    c
                    for c in leaf.connections
                    if c.source_node_id not in removed
                ]
                for conn in leaf.connections:
                    conn.dest_node_ids = [d for d in conn.dest_node_ids if d not in removed]
                leaf.connections = [c for c in leaf.connections if c.dest_node_ids]
                self._cleanup_judgments(leaf)

    def network_breadcrumb(self, network_id: str | None = None) -> list[tuple[str, str]]:
        """Return [(network_id, label), ...] from root to the given network."""
        target = network_id or self.decision.root.id
        root = self.decision.root
        if target == root.id:
            return [(root.id, root.name)]

        mode = self.decision.subnetwork_mode
        # Build reverse map: child_net_id -> (parent_net_id, host_label)
        parent_of: dict[str, tuple[str, str]] = {}
        for parent_net in self.decision.networks.values():
            for cluster in parent_net.clusters:
                for node in cluster.nodes:
                    child_id = self.decision.v1_subnetworks.get(node.id) if mode == "v1" else None
                    if child_id:
                        parent_of[child_id] = (parent_net.id, node.name)
            if mode != "v2":
                continue
            for conn in parent_net.connections:
                child_id = self.decision.v2_subnetworks.get(conn.id)
                if child_id:
                    try:
                        _, src = parent_net.find_node(conn.source_node_id)
                        dest = parent_net.cluster(conn.dest_cluster_id)
                        label = f"{src.name} → {dest.name}"
                    except KeyError:
                        label = conn.id
                    parent_of[child_id] = (parent_net.id, label)

        chain: list[tuple[str, str]] = []
        cur = target
        guard = 0
        while cur != root.id and guard < len(self.decision.networks):
            guard += 1
            net = self.decision.networks.get(cur)
            label = net.name if net else cur
            chain.append((cur, label))
            parent = parent_of.get(cur)
            if parent is None:
                break
            parent_id, host_label = parent
            # Replace child label with host label for clearer crumbs
            chain[-1] = (cur, host_label)
            cur = parent_id
        chain.append((root.id, root.name))
        chain.reverse()
        return chain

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
        target = network_id or self.alternatives_network_id()
        net = self._net(target)
        if self.decision.root.output:
            tree = self.decision.subnetwork_tree()
            for other, _, _ in tree:
                other.ensure_unique_node_name(name)
            for other, _, _ in tree:
                added = Node(new_id("nd_"), name, description)
                other.alternatives_cluster().nodes.append(added)
                if other.output:
                    other.output.destinations.append(added.id)
                    for fid in other.output.feeds:
                        other.connection(fid).dest_node_ids.append(added.id)
            self._touch_model()
            return net.alternatives_cluster().node_by_name(name)
        net.ensure_unique_node_name(name)
        try:
            cluster = net.alternatives_cluster()
        except KeyError:
            cluster = Cluster(id=new_id("cl_"), name=ALTERNATIVES_CLUSTER, x=520.0, y=80.0)
            net.clusters.append(cluster)
        node = Node(id=new_id("nd_"), name=name, description=description)
        cluster.nodes.append(node)
        self.sync_v1_leaf_alternatives(canonical_network_id=target)
        return node

    def update_alternative(
        self,
        node_id: str,
        *,
        name: str | None = None,
        description: str | None = None,
        network_id: str | None = None,
    ) -> Node:
        target = network_id or self.alternatives_network_id()
        net = self._net(target)
        _, node = net.find_node(node_id)
        if name is not None:
            if self.decision.root.output and name != node.name:
                # A destination and its leaves must keep the same alternative name.
                matches = []
                for other in self.decision.networks.values():
                    alt = other.alternatives_cluster().node_by_name(node.name)
                    if alt:
                        other.ensure_unique_node_name(name, exclude_id=alt.id)
                        matches.append(alt)
                for alt in matches:
                    alt.name = name
            net.ensure_unique_node_name(name, exclude_id=node_id)
            node.name = name
        if description is not None:
            node.description = description
        self.sync_v1_leaf_alternatives(canonical_network_id=target)
        return node

    def remove_alternative(self, node_id: str, network_id: str | None = None) -> None:
        target = network_id or self.alternatives_network_id()
        net = self._net(target)
        if self.decision.root.output:
            name = net.alternatives_cluster().node(node_id).name
            for other, _, _ in self.decision.subnetwork_tree():
                cluster = other.alternatives_cluster()
                alt = cluster.node_by_name(name)
                if alt is None:
                    continue
                for att in self.alternative_attachments(alt.id):
                    self.remove_attachment(att.id)
                if other.output:
                    cluster.nodes.remove(alt)
                    other.output.destinations.remove(alt.id)
                    for fid in other.output.feeds:
                        feed = other.connection(fid)
                        if alt.id in feed.dest_node_ids:
                            feed.dest_node_ids.remove(alt.id)
                else:
                    self._remove_local_node(alt.id, other)
            self._touch_model()
            return
        for att in self.alternative_attachments(node_id):
            self.remove_attachment(att.id)
        self.remove_node(node_id, network_id=target)
        self.sync_v1_leaf_alternatives(canonical_network_id=target)

    def reorder_alternatives(
        self,
        ordered_ids: list[str],
        network_id: str | None = None,
    ) -> None:
        target = network_id or self.alternatives_network_id()
        net = self._net(target)
        cluster = net.alternatives_cluster()
        by_id = {n.id: n for n in cluster.nodes}
        if set(ordered_ids) != set(by_id):
            raise ValueError("ordered_ids must list each alternative exactly once")
        cluster.nodes = [by_id[i] for i in ordered_ids]
        self.sync_v1_leaf_alternatives(canonical_network_id=target)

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
        if self.decision.root.output and cluster.name == ALTERNATIVES_CLUSTER:
            raise ValueError("The output connections require an Alternatives cluster.")
        cluster.name = name
        return cluster

    def remove_cluster(self, cluster_id: str, network_id: str | None = None) -> None:
        net = self._net(network_id)
        cluster = net.cluster(cluster_id)
        if cluster.name == "Alternatives" and (net.id == self.decision.root.id or self.decision.root.output):
            raise ValueError("Cannot remove the Alternatives cluster from this network")
        if net.output and cluster.id == net.output.cluster_id:
            raise ValueError("Remove individual outputs through their synthesizers.")
        node_ids = {n.id for n in cluster.nodes}
        for node_id in node_ids:
            self.delete_subnetwork(parent_node_id=node_id)
        for conn in net.connections:
            if conn.dest_cluster_id == cluster_id or conn.source_node_id in node_ids:
                self.delete_subnetwork(connection_id=conn.id)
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
        if self.decision.root.output and cluster.name == ALTERNATIVES_CLUSTER:
            return self.add_alternative(name, description, net.id)
        if net.output and cluster.id == net.output.cluster_id:
            raise ValueError("This cluster is generated by conversion.")
        node = Node(id=new_id("nd_"), name=name, description=description)
        cluster.nodes.append(node)
        return node

    def rename_node(self, node_id: str, name: str, network_id: str | None = None) -> Node:
        net = self._net(network_id)
        net.ensure_unique_node_name(name, exclude_id=node_id)
        cluster, node = net.find_node(node_id)
        if self.decision.root.output and cluster.name == ALTERNATIVES_CLUSTER:
            return self.update_alternative(node_id, name=name, network_id=network_id)
        node.name = name
        return node

    def remove_node(self, node_id: str, network_id: str | None = None) -> None:
        net = self._net(network_id)
        cluster, _ = net.find_node(node_id)
        if self.decision.root.output and cluster.name == ALTERNATIVES_CLUSTER:
            self.remove_alternative(node_id, net.id)
            return
        if net.output and (cluster.id == net.output.cluster_id or
                any(net.connection(fid).source_node_id == node_id for fid in net.output.feeds)):
            raise ValueError("This node belongs to a converted output. Edit the source structure in v1.")
        self._remove_local_node(node_id, net)

    def _remove_local_node(self, node_id: str, net: Network) -> None:
        cluster, _ = net.find_node(node_id)
        cluster.nodes = [n for n in cluster.nodes if n.id != node_id]
        for conn in net.connections:
            if node_id in conn.dest_node_ids:
                conn.dest_node_ids = [d for d in conn.dest_node_ids if d != node_id]
        for conn in net.connections:
            if conn.source_node_id == node_id or not conn.dest_node_ids:
                self.delete_subnetwork(connection_id=conn.id)
        net.connections = [c for c in net.connections if c.source_node_id != node_id]
        # Drop empty connections
        net.connections = [c for c in net.connections if c.dest_node_ids]
        self.delete_subnetwork(parent_node_id=node_id)
        self._cleanup_judgments(net)

    # --- connections ---

    def connect(
        self,
        source_node_id: str,
        dest_node_id: str,
        network_id: str | None = None,
    ) -> Connection:
        net = self._net(network_id)
        source_cluster, _ = net.find_node(source_node_id)
        dest_cluster, _ = net.find_node(dest_node_id)
        if net.output and any(c.id == net.output.cluster_id or c.name == ALTERNATIVES_CLUSTER
                              for c in (source_cluster, dest_cluster)):
            raise ValueError("Generated outputs and alternatives are separate from the control matrix.")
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
        if net.output and conn.id in net.output.feeds:
            raise ValueError("Edit the generated alternative links in a v1 copy.")
        conn.dest_node_ids = [d for d in conn.dest_node_ids if d != dest_node_id]
        if not conn.dest_node_ids:
            net.connections = [c for c in net.connections if c.id != conn.id]
            self.delete_subnetwork(connection_id=conn.id)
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
        if self.decision.root.output:
            raise ValueError("Add branches in a v1 copy, then convert back to regenerate the output nodes.")
        child = Network.new_root(name or f"{parent.name} factors")
        self.decision.networks[child.id] = child
        index[key] = child.id

        if mode == "v1":
            # v1: copy parent (or sibling leaf) alternatives into the new leaf,
            # then clear parent alts once this parent becomes a control network.
            self._seed_v1_leaf_alternatives(parent_net=net, child=child)
            canonical = child.id
            if not child.alternatives_cluster().nodes:
                for leaf_id in self.v1_leaf_network_ids():
                    if leaf_id == child.id:
                        continue
                    try:
                        other = self.decision.network(leaf_id).alternatives_cluster()
                    except KeyError:
                        continue
                    if other.nodes:
                        canonical = leaf_id
                        break
            self.sync_v1_leaf_alternatives(canonical_network_id=canonical)
        return child

    def _seed_v1_leaf_alternatives(self, *, parent_net: Network, child: Network) -> None:
        """Copy alternatives into child; clear parent Alternatives if it is now a control."""
        try:
            parent_alts = parent_net.alternatives_cluster()
        except KeyError:
            parent_alts = None
        child_alts = child.alternatives_cluster()
        if parent_alts and parent_alts.nodes and not child_alts.nodes:
            for node in parent_alts.nodes:
                child_alts.nodes.append(
                    Node(id=new_id("nd_"), name=node.name, description=node.description)
                )
        elif not child_alts.nodes:
            # Later sibling leaves: copy names from an existing populated leaf.
            for leaf_id, leaf_net in self.decision.networks.items():
                if leaf_id == child.id:
                    continue
                try:
                    other = leaf_net.alternatives_cluster()
                except KeyError:
                    continue
                if not other.nodes:
                    continue
                for node in other.nodes:
                    child_alts.nodes.append(
                        Node(id=new_id("nd_"), name=node.name, description=node.description)
                    )
                break
        # Parent with any v1 host is a control network: drop decision alternatives there.
        if any(
            n.id in self.decision.v1_subnetworks
            for c in parent_net.clusters
            for n in c.nodes
        ):
            if parent_alts is not None and parent_alts.nodes:
                removed = {n.id for n in parent_alts.nodes}
                parent_alts.nodes = []
                parent_net.connections = [
                    c
                    for c in parent_net.connections
                    if c.source_node_id not in removed
                    and c.dest_cluster_id != parent_alts.id
                ]
                for conn in parent_net.connections:
                    conn.dest_node_ids = [d for d in conn.dest_node_ids if d not in removed]
                parent_net.connections = [c for c in parent_net.connections if c.dest_node_ids]
                self._cleanup_judgments(parent_net)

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
        if key in index and self.decision.root.output:
            raise ValueError("Remove branches in a v1 copy, then convert back to regenerate the output nodes.")
        nid = index.pop(key, None)
        if not nid:
            return
        pending = [nid]
        while pending:
            child = self.decision.networks.pop(pending.pop())
            keys = ([node.id for cluster in child.clusters for node in cluster.nodes]
                    if self.decision.subnetwork_mode == "v1"
                    else [conn.id for conn in child.connections])
            pending.extend(index.pop(k) for k in keys if k in index)

    def set_subnetwork_inverted(
        self,
        *,
        inverted: bool,
        parent_node_id: str | None = None,
        connection_id: str | None = None,
    ) -> Network:
        """Set inversion on the host node of a v1/v2 subnetwork (legacy wrapper)."""
        if parent_node_id:
            self.set_node_inverted(parent_node_id, inverted)
            child = self.open_subnetwork(parent_node_id=parent_node_id, connection_id=connection_id)
            if child is None:
                raise ValueError("No subnetwork found for the given host/connection")
            return child
        if connection_id:
            # Invert the source node of the connection.
            for net in self.decision.networks.values():
                try:
                    conn = net.connection(connection_id)
                except KeyError:
                    continue
                self.set_node_inverted(conn.source_node_id, inverted, network_id=net.id)
                child = self.open_subnetwork(connection_id=connection_id)
                if child is None:
                    raise ValueError("No subnetwork found for the given host/connection")
                return child
        raise ValueError("No subnetwork found for the given host/connection")

    def set_node_inverted(
        self,
        node_id: str,
        inverted: bool,
        *,
        network_id: str | None = None,
    ) -> Node:
        net = self._net(network_id)
        _, node = net.find_node(node_id)
        node.is_inverted = bool(inverted)
        self._touch_model()
        return node

    def set_node_interpreter(
        self,
        node_id: str,
        interpreter: str,
        *,
        network_id: str | None = None,
    ) -> Node:
        net = self._net(network_id)
        _, node = net.find_node(node_id)
        self.require_approved(edits={("node interpreter", (net.id, node.id)): str(interpreter or "")}, review=self.review)
        node.interpreter = str(interpreter or "")
        self._touch_model()
        return node

    def set_node_combiner(
        self,
        node_id: str,
        kind: str,
        *,
        expr: str = "",
        interpreter: str | None = None,
        binding: str | None = None,
        invert_mode: str | None = None,
        network_id: str | None = None,
    ) -> Node:
        if kind not in COMBINER_KINDS:
            raise ValueError(f"Unknown combiner kind: {kind}")
        if binding is not None and binding not in FORMULA_BINDINGS:
            raise ValueError(f"Unknown formula binding: {binding}")
        if invert_mode is not None and invert_mode not in FORMULA_INVERT_MODES:
            raise ValueError(f"Unknown formula invert mode: {invert_mode}")
        net = self._net(network_id)
        _, node = net.find_node(node_id)
        edits = {("combiner", (net.id, node.id)): str(expr or "")}
        if interpreter is not None:
            edits[("node interpreter", (net.id, node.id))] = interpreter
        self.require_approved(edits=edits, review=self.review)
        if interpreter is not None:
            node.interpreter = interpreter
        node.combiner = kind
        node.combiner_expr = str(expr or "")
        node.formula_binding = binding
        node.formula_invert_mode = invert_mode
        self._touch_model()
        return node

    def set_network_interpreter(
        self,
        interpreter: str,
        *,
        network_id: str | None = None,
    ) -> Network:
        net = self._net(network_id)
        self.require_approved(edits={("network interpreter", (net.id,)): str(interpreter or "")}, review=self.review)
        net.interpreter = str(interpreter or "")
        self._touch_model()
        return net

    def set_helper_code(self, code: str) -> None:
        self.require_approved(edits={("helper", ()): str(code or "")}, review=self.review)
        self.decision.helper_code = str(code or "")
        self._touch_model()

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
        self._touch_model()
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
        self._touch_model()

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
            _, node = self.decision.network(self.alternatives_network_id()).find_node(node_id)
            if att_id not in node.attachment_ids:
                node.attachment_ids.append(att_id)
        if role != "report":
            self._touch_model()
        return ref

    def remove_attachment(self, att_id: str) -> None:
        ref = self.decision.attachment(att_id)
        self.decision.attachments = [a for a in self.decision.attachments if a.id != att_id]
        self.decision.attachment_bytes.pop(att_id, None)
        for net in self.decision.networks.values():
            for cluster in net.clusters:
                for node in cluster.nodes:
                    node.attachment_ids = [x for x in node.attachment_ids if x != att_id]
        if ref.role != "report":
            self._touch_model()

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
        self.require_approved()
        self._ensure_plugin(method_id)
        self.catalog.method(method_id)
        net = self._net(network_id)
        if net.comparison_methods.get(comparison_key, "pairwise") != method_id:
            net.comparison_settings.pop(comparison_key, None)
            net.comparison_methods[comparison_key] = method_id
            self._touch_model()
        else:
            net.comparison_methods[comparison_key] = method_id

    def set_comparison_settings(self, comparison_key, settings, network_id=None):
        """Replace shared overrides only after validation for every respondent."""
        from smanp.plugin._host import _configuration

        self.require_approved()
        net = self._net(network_id)
        method = self.catalog.method(net.comparison_methods.get(comparison_key, "pairwise"))
        options = self.comparison_options(net.id, comparison_key)
        _configuration(method.plugin.Settings, settings)
        values = {**(self._plugin_settings(method) or {}), **settings}
        for vp in self.decision.view_points:
            payload = net.judgments.get(comparison_key, {}).get(vp.id)
            if payload is not None:
                calculate(method.plugin, payload, self._comparison(net, comparison_key, vp.id, options),
                          settings=values, capability_id=method.id)
        if settings:
            net.comparison_settings[comparison_key] = dict(settings)
        else:
            net.comparison_settings.pop(comparison_key, None)
        self._touch_model()

    def set_judgment(
        self,
        comparison_key: str,
        view_point_id: str,
        payload: Any,
        network_id: str | None = None,
    ) -> None:
        self.require_approved()
        self.decision.view_point(view_point_id)
        net = self._net(network_id)
        method_id = net.comparison_methods.get(comparison_key, "pairwise")
        method = self.catalog.method(method_id)
        options = self.comparison_options(network_id, comparison_key)
        if isinstance(method, LocalMethod):
            from smanp.plugin import JudgmentConflict, Incomplete, Invalid

            ctx = self._comparison(net, comparison_key, view_point_id, options)
            try:
                method.plugin.payload.parse(payload, tuple(options))
            except Incomplete:
                pass
            except Invalid:
                raise
            try:
                calculate(
                    method.plugin,
                    payload,
                    ctx,
                    settings=self._plugin_settings(method, net, comparison_key),
                    capability_id=method.id,
                )
            except JudgmentConflict:
                net.judgments.setdefault(comparison_key, {})[view_point_id] = payload
                self._touch_model()
                raise
        else:
            method.validate(payload, options)
        net.judgments.setdefault(comparison_key, {})[view_point_id] = payload
        self._touch_model()

    # --- participant surveys ---

    def set_comparison_survey(
        self,
        comparison_key: str,
        *,
        prompt: str | None = None,
        instructions: str | None = None,
        help: str | None = None,
        pair_question: str | None = None,
        pair_mode: str | None = None,
        reference: str | None = None,
        ask: bool | None = None,
        network_id: str | None = None,
    ) -> dict[str, Any]:
        """Override questionnaire wording or inclusion for one comparison.

        Text fields may use ``{source}``, ``{dest}``, ``{cluster}`` and ``{model}``.
        An empty string clears that override. ``ask=False`` leaves the comparison
        out of the questionnaire; ``ask=True`` clears the exclusion.

        ``pair_mode`` is ``"full"`` (show every pair) or ``"spanning_first"`` (start
        with n-1 comparisons against a reference, then offer the rest). Without an
        override, more than 4 options means ``spanning_first``. ``reference`` names
        (or gives the id of) the default reference option.
        """
        from smanp.survey.spec import PAIR_MODES, _option_records, resolve_reference

        if network_id is None:
            owners = [n.id for n, _, _ in self.decision.subnetwork_tree()
                      if any(c["key"] == comparison_key for c in n.list_comparisons())]
            if len(owners) > 1:
                raise ValueError("Ambiguous comparison, specify --network")
            if owners:
                network_id = owners[0]
        net = self._net(network_id)
        option_ids = self.comparison_options(network_id, comparison_key)  # validates the key
        entry = dict(net.comparison_survey.get(comparison_key, {}))
        if pair_mode is not None:
            if not pair_mode.strip():
                entry.pop("pair_mode", None)
            elif pair_mode in PAIR_MODES:
                entry["pair_mode"] = pair_mode
            else:
                raise ValueError(f"pair_mode must be one of {PAIR_MODES}")
        if reference is not None:
            if not reference.strip():
                entry.pop("reference", None)
            else:
                comp = next(c for c in net.list_comparisons() if c["key"] == comparison_key)
                found = resolve_reference(_option_records(net, comp, option_ids), reference)
                if found is None:
                    raise ValueError(f"No unique option matches reference: {reference}")
                entry["reference"] = found
        for name, value in (
            ("prompt", prompt),
            ("instructions", instructions),
            ("help", help),
            ("pair_question", pair_question),
        ):
            if value is None:
                continue
            if value.strip():
                entry[name] = value
            else:
                entry.pop(name, None)
        if ask is not None:
            if ask:
                entry.pop("ask", None)
            else:
                entry["ask"] = False
        if entry:
            net.comparison_survey[comparison_key] = entry
        else:
            net.comparison_survey.pop(comparison_key, None)
        self._touch_model()
        return dict(entry)

    def build_survey(
        self,
        *,
        title: str | None = None,
        intro: str | None = None,
        network_id: str | None = None,
    ) -> dict[str, Any]:
        """Participant questionnaire spec (see ``smanp.survey``)."""
        from smanp.survey import build_survey

        return build_survey(self, title=title, intro=intro, network_id=network_id)

    def import_survey_response(
        self,
        response: dict[str, Any],
        *,
        source: str = "",
        on_conflict: str = "error",
        force: bool = False,
        dry_run: bool = False,
        network_id: str | None = None,
    ):
        """Import one participant response as a new (or replaced) viewpoint."""
        from smanp.survey import import_response

        return import_response(
            self,
            response,
            source=source,
            on_conflict=on_conflict,
            force=force,
            dry_run=dry_run,
            network_id=network_id,
        )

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
                row["dest_cluster_ids"] = net.cluster_destinations(row["source_cluster_id"])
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

        self.require_approved()
        self.catalog.method(method_id)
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
        *,
        use_saved_priorities: bool | None = None,
    ) -> dict[str, float]:
        self.require_approved()
        previous = self.use_saved_priorities
        if use_saved_priorities is not None:
            self.use_saved_priorities = use_saved_priorities
        try:
            return self._local_priority(comparison_key, view_point_id, network_id)
        finally:
            self.use_saved_priorities = previous

    def _plugin_settings(self, method, net=None, key=None):
        plugin = getattr(method, "plugin", None)
        schema = getattr(plugin, "Settings", None) if plugin is not None else None
        if schema is None:
            return None
        from dataclasses import fields

        names = {item.name for item in fields(schema)}
        values = {}
        if "prefer" in names:
            values["prefer"] = self.decision.prefer
        if "strongly_prefer" in names:
            values["strongly_prefer"] = self.decision.strongly_prefer
        if net is not None:
            values.update(net.comparison_settings.get(key, {}))
        return values

    def _plugin_data_version(self, qualified):
        import json

        package, local = qualified.split(":", 1)
        manifest = self.catalog.files(package).get("manifest.json")
        if manifest:
            return json.loads(manifest)["data_versions"].get(f"prioritizer:{local}", 1)
        return 1

    def _comparison(self, net, key, vp, ids):
        if key.startswith("clusters:"):
            kind = "clusters"
            options = tuple(Option(i, net.cluster(i).name) for i in ids)
            cluster = net.cluster(key.split(":", 2)[2])
            source = Option(cluster.id, cluster.name)
        else:
            kind = "node_cluster"

            def record(i):
                node = net.find_node(i)[1]
                return Option(i, node.name, node.description)

            options = tuple(record(i) for i in ids)
            source = record(key[3:].split("->", 1)[0])
        return Comparison(
            net.id,
            key,
            vp or "",
            options,
            kind,
            source,
            net.is_inverted,
            self._rating_scale_map(),
        )

    def local_analysis_context(self, key, view_point_id, network_id=None):
        self.require_approved()
        self.decision.view_point(view_point_id)
        net = self._net(network_id)
        ctx = self._comparison(net, key, view_point_id, self.comparison_options(net.id, key))
        method = self.catalog.method(net.comparison_methods.get(key, "pairwise"))
        payload = net.judgments.get(key, {}).get(view_point_id)
        if isinstance(method, LocalMethod):
            result = calculate(
                method.plugin,
                payload,
                ctx,
                settings=self._plugin_settings(method, net, key),
                capability_id=method.id,
            )
        else:
            weights = self._local_priority(key, view_point_id, net.id)
            result = PriorityResult(weights, "unanswered" if payload is None else "ready")
        return AnalysisContext(ctx, result)

    def plugin_session(self, synthesizer_id: str | None = None):
        from smanp.plugin.session import SessionContext

        self.require_approved()
        syn = self._resolve_synthesizer(synthesizer_id)
        return SessionContext(self, syn.id)

    def _priority_record(self, net, comparison_key, view_point_id, method_id, payload, options):
        ctx = self._comparison(net, comparison_key, view_point_id, options)
        release = None
        qualified = self.catalog.qualified(method_id)
        if ":" in qualified:
            try:
                release = self.catalog.release(qualified.split(":", 1)[0])
            except KeyError:
                release = None
        record = {
            "capability": qualified,
            "digest": None if release is None else release.digest,
            "data_version": 1,
            "payload": payload,
            "network": net.id,
            "comparison": comparison_key,
            "view_point": view_point_id or "",
            "options": [
                {"id": item.id, "name": item.name, "description": item.description}
                for item in ctx.options
            ],
            "source": None
            if ctx.source is None
            else {"id": ctx.source.id, "name": ctx.source.name},
            "kind": ctx.kind,
            "inverted": ctx.inverted,
            "settings": {
                "prefer": self.decision.prefer,
                "strongly_prefer": self.decision.strongly_prefer,
                "rating_scale": self._rating_scale_map(),
            },
            "subnetwork_mode": self.decision.subnetwork_mode,
        }
        if comparison_key in net.comparison_settings:
            record["settings"]["overrides"] = dict(net.comparison_settings[comparison_key])
        if release is not None:
            record["data_version"] = self._plugin_data_version(qualified)
        snapshot = self.decision.package_snapshot
        if snapshot is not None and release is not None:
            for requirement in snapshot.plugins:
                if requirement.lock["digest"] == release.digest:
                    versions = requirement.lock.get("data_versions") or {}
                    local = qualified.split(":", 1)[1] if ":" in qualified else qualified
                    record["data_version"] = versions.get(f"prioritizer:{local}", 1)
                    break
        return record

    def _remember_priority(self, record, priorities) -> None:
        from smanp.storage.priorities import fingerprint, row_key, validate_vector

        option_ids = [item["id"] for item in record["options"]]
        row = dict(record)
        row["priorities"] = validate_vector(priorities, option_ids)
        row["fingerprint"] = fingerprint(row)
        key = row_key(record["network"], record["comparison"], record["view_point"])
        self.decision.saved_priorities[key] = row

    def _saved_fallback(self, record, option_ids):
        from smanp.storage.priorities import fingerprint, row_key, validate_vector

        if not self.use_saved_priorities:
            raise KeyError(f"Unavailable prioritizer · {record['capability']}")
        key = row_key(record["network"], record["comparison"], record["view_point"])
        row = self.decision.saved_priorities.get(key)
        if not row:
            raise KeyError(f"Unavailable prioritizer · {record['capability']}")
        current = dict(record)
        current["fingerprint"] = fingerprint(current)
        if row.get("fingerprint") != current["fingerprint"]:
            raise ValueError("Saved priorities are stale for this comparison")
        values = validate_vector(row.get("priorities"), option_ids)
        self._reused_rows.append(
            {
                "network": record["network"],
                "comparison": record["comparison"],
                "view_point": record["view_point"],
                "capability": record["capability"],
                "digest": record["digest"],
            }
        )
        return values

    def _local_priority(self, comparison_key, view_point_id, network_id):
        net = self._net(network_id)
        method_id = net.comparison_methods.get(comparison_key, "pairwise")
        options = self.comparison_options(network_id, comparison_key)
        payload = None
        if view_point_id:
            payload = net.judgments.get(comparison_key, {}).get(view_point_id)
        record = self._priority_record(
            net, comparison_key, view_point_id, method_id, payload, options
        )
        try:
            method = self.catalog.method(method_id)
        except KeyError:
            return self._saved_fallback(record, options)
        if isinstance(method, LocalMethod):
            ctx = self._comparison(net, comparison_key, view_point_id, options)
            weights = method.local_priority(
                payload,
                options,
                comparison=ctx,
                settings=self._plugin_settings(method, net, comparison_key),
                prefer=self.decision.prefer,
                strongly_prefer=self.decision.strongly_prefer,
                rating_scale=self._rating_scale_map(),
            )
            self._remember_priority(record, weights)
            return weights
        return method.local_priority(
            payload,
            options,
            prefer=self.decision.prefer,
            strongly_prefer=self.decision.strongly_prefer,
            rating_scale=self._rating_scale_map(),
        )

    def _cleanup_judgments(self, net: Network) -> None:
        valid = {c["key"] for c in net.list_comparisons()}
        net.comparison_settings = {k: v for k, v in net.comparison_settings.items() if k in valid}
        net.comparison_methods = {k: v for k, v in net.comparison_methods.items() if k in valid}
        net.judgments = {k: v for k, v in net.judgments.items() if k in valid}
        net.comparison_survey = {k: v for k, v in net.comparison_survey.items() if k in valid}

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
        formula_kind: str = FORMULA_NONE,
        formula_expr: str = "",
        formula_binding: str = BINDING_MULTIPLY,
        formula_invert_mode: str = INVERT_NORMAL,
        use_structures: bool = True,
    ) -> Synthesizer:
        self.decision.ensure_unique_synthesizer_name(name)
        if combine not in COMBINE_ORDERS:
            raise ValueError(f"Unknown combine order: {combine}")
        if limit_method not in LIMIT_METHODS:
            raise ValueError(f"Unknown limit method: {limit_method}")
        if formula_kind not in FORMULA_KINDS:
            raise ValueError(f"Unknown formula kind: {formula_kind}")
        if formula_binding not in FORMULA_BINDINGS:
            raise ValueError(f"Unknown formula binding: {formula_binding}")
        if formula_invert_mode not in FORMULA_INVERT_MODES:
            raise ValueError(f"Unknown formula invert mode: {formula_invert_mode}")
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
            formula_kind=formula_kind,
            formula_expr=formula_expr,
            formula_binding=formula_binding,
            formula_invert_mode=formula_invert_mode,
            use_structures=bool(use_structures),
        )
        if self.decision.root.output:
            from smanp.conversion import install_combiner
            for net in self.decision.networks.values():
                if net.output:
                    install_combiner(net, syn)
        self.decision.synthesizers.append(syn)
        self._touch_model()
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
        formula_kind: str | None = None,
        formula_expr: str | None = None,
        formula_binding: str | None = None,
        formula_invert_mode: str | None = None,
        use_structures: bool | None = None,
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
        if formula_kind is not None:
            if syn.locked and formula_kind != FORMULA_NONE:
                raise ValueError("Cannot set a formula on the Standard synthesizer")
            if formula_kind not in FORMULA_KINDS:
                raise ValueError(f"Unknown formula kind: {formula_kind}")
            syn.formula_kind = formula_kind
        if formula_expr is not None:
            if syn.locked and formula_expr:
                raise ValueError("Cannot set a formula on the Standard synthesizer")
            syn.formula_expr = formula_expr
        if formula_binding is not None:
            if syn.locked and formula_binding != BINDING_MULTIPLY:
                raise ValueError("Cannot set a formula binding on the Standard synthesizer")
            if formula_binding not in FORMULA_BINDINGS:
                raise ValueError(f"Unknown formula binding: {formula_binding}")
            syn.formula_binding = formula_binding
        if formula_invert_mode is not None:
            if syn.locked and formula_invert_mode != INVERT_NORMAL:
                raise ValueError("Cannot set formula invert mode on the Standard synthesizer")
            if formula_invert_mode not in FORMULA_INVERT_MODES:
                raise ValueError(f"Unknown formula invert mode: {formula_invert_mode}")
            syn.formula_invert_mode = formula_invert_mode
        if use_structures is not None:
            syn.use_structures = bool(use_structures)
        self._touch_model()
        return syn

    def remove_synthesizer(self, synthesizer_id: str) -> None:
        syn = self._resolve_synthesizer(synthesizer_id)
        if syn.locked:
            raise ValueError("Cannot remove the Standard synthesizer")
        for net in self.decision.networks.values():
            if net.output:
                nid = net.output.combiners.pop(syn.id)
                cluster = net.cluster(net.output.cluster_id)
                cluster.nodes = [node for node in cluster.nodes if node.id != nid]
        self.decision.synthesizers = [s for s in self.decision.synthesizers if s.id != syn.id]
        self.decision.ensure_standard_synthesizer()
        self._touch_model()

    def synthesize(
        self,
        synthesizer_id: str | None = None,
        *,
        include_networks: bool = True,
        session: PreparedSynthesisSession | None = None,
        use_saved_priorities: bool | None = None,
    ) -> dict[str, Any]:
        """Synthesize alternative scores (root limit matrix, or v1 formula flow)."""
        previous = self.use_saved_priorities
        if use_saved_priorities is not None:
            self.use_saved_priorities = use_saved_priorities
        self._reused_rows = []
        try:
            syn = self._resolve_synthesizer(synthesizer_id)
            result = self._synthesize_with(
                syn, include_networks=include_networks, session=session
            )
        finally:
            self.use_saved_priorities = previous
        if self._reused_rows:
            result["saved_priorities"] = list(self._reused_rows)
        return result

    def synthesize_preview(
        self,
        synthesizer_id: str | None = None,
        *,
        view_point_ids: list[str] | None = None,
        view_point_weights: dict[str, float] | None = None,
        include_networks: bool = False,
        session: PreparedSynthesisSession | None = None,
    ) -> dict[str, Any]:
        """Run synthesis with temporary perspective overrides (does not mutate the model)."""
        syn = self._resolve_synthesizer(synthesizer_id)
        if view_point_ids is not None and not list(view_point_ids):
            raise ValueError("Select at least one view point")
        preview = replace(
            syn,
            locked=False,
            view_point_ids=(
                list(view_point_ids)
                if view_point_ids is not None
                else list(syn.view_point_ids)
            ),
            view_point_weights=(
                {str(k): float(v) for k, v in view_point_weights.items()}
                if view_point_weights is not None
                else dict(syn.view_point_weights)
            ),
        )
        return self._synthesize_with(
            preview,
            include_networks=include_networks,
            session=session,
        )

    def _source_key(self) -> tuple[tuple[str, tuple[str, ...], str], ...]:
        """Track live code, including changes within a single model-clock tick."""
        return tuple((item.role, item.location, item.digest) for item in blocks(self.decision))

    def _prepared_session_key(self, syn: Synthesizer, vp_ids: list[str]) -> tuple[Any, ...]:
        vps = resolve_view_point_ids(syn, vp_ids)
        return (
            self.decision.model_changed_at,
            self.decision.subnetwork_mode,
            self._source_key(),
            self.catalog.revision,
            syn.id,
            syn.combine,
            syn.limit_method,
            syn.formula_kind,
            syn.formula_expr,
            syn.formula_binding,
            syn.formula_invert_mode,
            syn.use_structures,
            tuple(vps),
            self.use_saved_priorities,
        )

    def _ensure_session(
        self,
        syn: Synthesizer,
        vp_ids: list[str],
        session: PreparedSynthesisSession | None,
    ) -> PreparedSynthesisSession:
        key = self._prepared_session_key(syn, vp_ids)
        if session is None:
            return PreparedSynthesisSession(key=key)
        if session.key != key:
            session.clear()
            session.key = key
        return session

    def _prepared_for_network(
        self,
        session: PreparedSynthesisSession,
        net: Network,
        syn: Synthesizer,
        vp_ids: list[str],
    ) -> PreparedNetwork:
        vps = resolve_view_point_ids(syn, vp_ids)
        existing = session.prepared_by_net.get(net.id)
        if (
            existing is not None
            and existing.view_point_ids == vps
            and existing.limit_method == syn.limit_method
            and existing.use_structures == syn.use_structures
            and existing.v2_mode == (self.decision.subnetwork_mode == "v2")
            and existing.network_interpreter == (
                net.interpreter if syn.use_structures else ""
            )
            and existing.helper_code == self.decision.helper_code
        ):
            return existing
        # Resolve v2 child feeds before building matrices.
        if (
            self.decision.subnetwork_mode == "v2"
            and self.decision.v2_subnetworks
            and not session.resolving_v2_feeds
        ):
            self._resolve_v2_feeds(session, syn, vps)
        prepared = prepare_network_synthesis(
            net=net,
            view_point_ids=vps,
            local_priority=self._local_priority_fn(net.id, session=session, syn=syn),
            limit_method=syn.limit_method,
            network_interpreter=net.interpreter if syn.use_structures else "",
            helper_code=self.decision.helper_code,
            v2_mode=self.decision.subnetwork_mode == "v2",
            use_structures=bool(syn.use_structures),
            default_binding=syn.formula_binding,
            default_invert_mode=syn.formula_invert_mode,
        )
        for w in prepared.warnings:
            if w not in session.warnings:
                session.warnings.append(w)
        session.prepared_by_net[net.id] = prepared
        return prepared

    def _v2_parent_of_child(self) -> dict[str, tuple[str, str]]:
        """child_net_id -> (parent_net_id, connection_id)."""
        out: dict[str, tuple[str, str]] = {}
        for parent in self.decision.networks.values():
            for conn in parent.connections:
                child_id = self.decision.v2_subnetworks.get(conn.id)
                if child_id:
                    out[child_id] = (parent.id, conn.id)
        return out

    def _v2_adjacency(self) -> dict[str, set[str]]:
        """Directed edges parent_net -> child_net via v2 attachments."""
        edges: dict[str, set[str]] = {nid: set() for nid in self.decision.networks}
        for parent in self.decision.networks.values():
            for conn in parent.connections:
                child_id = self.decision.v2_subnetworks.get(conn.id)
                if child_id and child_id in edges:
                    edges[parent.id].add(child_id)
        return edges

    def _strongly_connected_components(self, edges: dict[str, set[str]]) -> list[list[str]]:
        """Tarjan SCC; returns components in reverse topological order of the condensation."""
        index = 0
        stack: list[str] = []
        on_stack: set[str] = set()
        indices: dict[str, int] = {}
        lowlink: dict[str, int] = {}
        components: list[list[str]] = []

        def strongconnect(v: str) -> None:
            nonlocal index
            indices[v] = index
            lowlink[v] = index
            index += 1
            stack.append(v)
            on_stack.add(v)
            for w in edges.get(v, ()):
                if w not in indices:
                    strongconnect(w)
                    lowlink[v] = min(lowlink[v], lowlink[w])
                elif w in on_stack:
                    lowlink[v] = min(lowlink[v], indices[w])
            if lowlink[v] == indices[v]:
                comp: list[str] = []
                while True:
                    w = stack.pop()
                    on_stack.discard(w)
                    comp.append(w)
                    if w == v:
                        break
                components.append(comp)

        for v in edges:
            if v not in indices:
                strongconnect(v)
        return components

    def _child_globals_for_connection(
        self,
        parent: Network,
        conn: Connection,
        child: Network,
        syn: Synthesizer,
        vp: str,
        session: PreparedSynthesisSession,
    ) -> dict[str, float]:
        """Globals of child nodes matching the destination cluster, renormalized."""
        cache_key = (child.id, vp)
        if cache_key in session.v2_feed_overrides:
            globals_by_name = session.v2_feed_overrides[cache_key]
        elif cache_key in session.v2_child_globals:
            globals_by_name = session.v2_child_globals[cache_key]
        else:
            # Synthesize the child for this single view point (no nested resolve).
            solo = replace(syn, view_point_ids=[vp], locked=False)
            session.prepared_by_net.pop(child.id, None)
            prepared = prepare_network_synthesis(
                net=child,
                view_point_ids=[vp],
                local_priority=self._local_priority_fn(
                    child.id, session=session, syn=syn
                ),
                limit_method=syn.limit_method,
                network_interpreter=child.interpreter if syn.use_structures else "",
                helper_code=self.decision.helper_code,
                v2_mode=self.decision.subnetwork_mode == "v2",
                use_structures=bool(syn.use_structures),
                default_binding=syn.formula_binding,
                default_invert_mode=syn.formula_invert_mode,
            )
            weight_map = {vp: 1.0}
            globals_by_name = evaluate_globals(
                prepared, weight_map, self._combine_order(solo)
            )
            session.v2_child_globals[cache_key] = globals_by_name

        dest = parent.cluster(conn.dest_cluster_id)
        scores = {
            node.name: float(globals_by_name.get(node.name, 0.0))
            for node in dest.nodes
            if node.id in conn.dest_node_ids
        }
        total = sum(max(0.0, v) for v in scores.values())
        if total <= 0:
            n = len(scores)
            return {k: (1.0 / n if n else 0.0) for k in scores}
        return {k: max(0.0, v) / total for k, v in scores.items()}

    def _resolve_v2_feeds(
        self,
        session: PreparedSynthesisSession,
        syn: Synthesizer,
        vps: list[str],
        *,
        tol: float = 1e-9,
        max_rounds: int = 50,
    ) -> None:
        """Bottom-up / fixed-point resolution of v2 child globals per view point."""
        if session.resolving_v2_feeds:
            return
        session.resolving_v2_feeds = True
        try:
            self._resolve_v2_feeds_inner(
                session, syn, vps, tol=tol, max_rounds=max_rounds
            )
        finally:
            session.resolving_v2_feeds = False

    def _resolve_v2_feeds_inner(
        self,
        session: PreparedSynthesisSession,
        syn: Synthesizer,
        vps: list[str],
        *,
        tol: float = 1e-9,
        max_rounds: int = 50,
    ) -> None:
        edges = self._v2_adjacency()
        components = self._strongly_connected_components(edges)
        # Components come in reverse topo of condensation; reverse so leaves first.
        for comp in reversed(components):
            child_nets = [
                nid
                for nid in comp
                if any(
                    self.decision.v2_subnetworks.get(c.id) == nid
                    for p in self.decision.networks.values()
                    for c in p.connections
                )
            ]
            if not child_nets:
                continue
            if len(comp) == 1 and not any(
                self.decision.v2_subnetworks.get(c.id) in edges.get(comp[0], set())
                for p in self.decision.networks.values()
                for c in p.connections
                if p.id == comp[0]
            ):
                # Acyclic singleton: synthesize once per vp.
                for nid in child_nets:
                    child = self.decision.network(nid)
                    for vp in vps:
                        key = (nid, vp)
                        if key in session.v2_child_globals:
                            continue
                        solo = replace(syn, view_point_ids=[vp], locked=False)
                        # Clear prepared cache for this child so feeds from deeper
                        # children are picked up.
                        session.prepared_by_net.pop(nid, None)
                        prepared = prepare_network_synthesis(
                            net=child,
                            view_point_ids=[vp],
                            local_priority=self._local_priority_fn(
                                nid, session=session, syn=syn
                            ),
                            limit_method=syn.limit_method,
                            network_interpreter=(
                                child.interpreter if syn.use_structures else ""
                            ),
                            helper_code=self.decision.helper_code,
                            v2_mode=True,
                            use_structures=bool(syn.use_structures),
                            default_binding=syn.formula_binding,
                            default_invert_mode=syn.formula_invert_mode,
                        )
                        session.v2_child_globals[key] = evaluate_globals(
                            prepared, {vp: 1.0}, self._combine_order(solo)
                        )
                continue

            # Feedback cycle: fixed-point iteration.
            for vp in vps:
                for nid in child_nets:
                    session.v2_feed_overrides.pop((nid, vp), None)
                    session.v2_child_globals.pop((nid, vp), None)
                converged = False
                for _round in range(max_rounds):
                    new_globals: dict[str, dict[str, float]] = {}
                    for nid in child_nets:
                        child = self.decision.network(nid)
                        session.prepared_by_net.pop(nid, None)
                        solo = replace(syn, view_point_ids=[vp], locked=False)
                        prepared = prepare_network_synthesis(
                            net=child,
                            view_point_ids=[vp],
                            local_priority=self._local_priority_fn(
                                nid, session=session, syn=syn
                            ),
                            limit_method=syn.limit_method,
                            network_interpreter=(
                                child.interpreter if syn.use_structures else ""
                            ),
                            helper_code=self.decision.helper_code,
                            v2_mode=True,
                            use_structures=bool(syn.use_structures),
                            default_binding=syn.formula_binding,
                            default_invert_mode=syn.formula_invert_mode,
                        )
                        new_globals[nid] = evaluate_globals(
                            prepared, {vp: 1.0}, self._combine_order(solo)
                        )
                    # Check convergence.
                    max_delta = 0.0
                    for nid, g in new_globals.items():
                        prev = session.v2_feed_overrides.get((nid, vp), {})
                        keys = set(prev) | set(g)
                        for k in keys:
                            max_delta = max(
                                max_delta, abs(float(g.get(k, 0.0)) - float(prev.get(k, 0.0)))
                            )
                        session.v2_feed_overrides[(nid, vp)] = g
                        session.v2_child_globals[(nid, vp)] = g
                    if max_delta <= tol:
                        converged = True
                        break
                if not converged:
                    msg = (
                        "v2 subnetwork feedback did not converge within "
                        f"{max_rounds} rounds."
                    )
                    if msg not in session.warnings:
                        session.warnings.append(msg)
                for nid in child_nets:
                    session.v2_feed_overrides.pop((nid, vp), None)

    def _combine_order(self, syn: Synthesizer) -> str:
        if syn.combine in (COMBINE_AVERAGE_THEN_LIMIT, COMBINE_LIMIT_THEN_AVERAGE):
            return syn.combine
        return COMBINE_AVERAGE_THEN_LIMIT

    def _synthesize_with(
        self,
        syn: Synthesizer,
        *,
        include_networks: bool = True,
        session: PreparedSynthesisSession | None = None,
    ) -> dict[str, Any]:
        self.decision.subnetwork_tree()
        self.require_approved()
        vp_ids = [vp.id for vp in self.decision.view_points]
        session = self._ensure_session(syn, vp_ids, session)
        hosts = self.v1_hosts_in_network(self.decision.root.id)
        use_v1 = (
            self.decision.subnetwork_mode == "v1"
            and bool(self.decision.v1_subnetworks)
            and bool(hosts)
        )
        if self.decision.root.output:
            from smanp.conversion import synthesize_outputs

            return synthesize_outputs(self, syn, vp_ids, include_networks, session)
        if use_v1:
            return self._synthesize_v1_formula(
                syn,
                vp_ids,
                include_networks=include_networks,
                session=session,
            )

        prepared = self._prepared_for_network(session, self.decision.root, syn, vp_ids)
        result = run_synthesizer(
            net=self.decision.root,
            synthesizer=syn,
            view_point_ids=vp_ids,
            local_priority=self._local_priority_fn(
                self.decision.root.id, session=session, syn=syn
            ),
            include_networks=include_networks,
            prepared=prepared,
        )
        for w in session.warnings:
            if w not in result.get("warnings", []):
                result.setdefault("warnings", []).append(w)
        return result

    def _local_priority_fn(
        self,
        network_id: str,
        *,
        session: PreparedSynthesisSession | None = None,
        syn: Synthesizer | None = None,
    ):
        def _local(comparison_key: str, view_point_id: str | None) -> dict[str, float]:
            if (
                session is not None
                and syn is not None
                and self.decision.subnetwork_mode == "v2"
                and comparison_key.startswith("nc:")
                and view_point_id
            ):
                fed = self._v2_feed_for_key(
                    network_id, comparison_key, view_point_id, session, syn
                )
                if fed is not None:
                    return fed
            return self._local_priority(comparison_key, view_point_id, network_id)

        return _local

    def _v2_feed_for_key(
        self,
        network_id: str,
        comparison_key: str,
        view_point_id: str,
        session: PreparedSynthesisSession,
        syn: Synthesizer,
    ) -> dict[str, float] | None:
        """If this nc: key has a v2 child, return dest-cluster globals from the child."""
        net = self.decision.network(network_id)
        # comparison_key = nc:{source_node_id}->{dest_cluster_id}
        try:
            body = comparison_key[3:]
            source_node_id, dest_cluster_id = body.split("->", 1)
        except ValueError:
            return None
        conn = net.connection_for(source_node_id, dest_cluster_id)
        if conn is None:
            return None
        child_id = self.decision.v2_subnetworks.get(conn.id)
        if not child_id:
            return None
        child = self.decision.network(child_id)
        # Map destination node names -> ids for local_priority return shape.
        name_scores = self._child_globals_for_connection(
            net, conn, child, syn, view_point_id, session
        )
        # local_priority returns id -> weight for dest nodes.
        out: dict[str, float] = {}
        dest = net.cluster(dest_cluster_id)
        for node in dest.nodes:
            if node.id in conn.dest_node_ids and node.name in name_scores:
                out[node.id] = name_scores[node.name]
        total = sum(out.values())
        if total > 0:
            out = {k: v / total for k, v in out.items()}
        return out

    def _network_global_by_name(
        self,
        net: Network,
        syn: Synthesizer,
        vp_ids: list[str],
        *,
        session: PreparedSynthesisSession | None = None,
    ) -> dict[str, float]:
        """Map node name -> global priority from a single-network limit path."""
        session = self._ensure_session(syn, vp_ids, session)
        prepared = self._prepared_for_network(session, net, syn, vp_ids)
        weight_map = resolve_view_point_weights(syn, vp_ids)
        return evaluate_globals(prepared, weight_map, self._combine_order(syn))

    def _synthesize_network_alts(
        self,
        net: Network,
        syn: Synthesizer,
        vp_ids: list[str],
        *,
        session: PreparedSynthesisSession | None = None,
    ) -> dict[str, float]:
        """Limit-matrix alternative scores for one network (with v1 formula recursion)."""
        hosts = [
            node
            for cluster in net.clusters
            for node in cluster.nodes
            if node.id in self.decision.v1_subnetworks
        ]
        if hosts and self.decision.subnetwork_mode == "v1":
            return self._synthesize_v1_formula_at(
                net, syn, vp_ids, hosts, session=session
            )

        session = self._ensure_session(syn, vp_ids, session)
        prepared = self._prepared_for_network(session, net, syn, vp_ids)
        weight_map = resolve_view_point_weights(syn, vp_ids)
        return evaluate_alt_scores(prepared, weight_map, self._combine_order(syn))

    def _synthesis_network_packs(
        self,
        syn: Synthesizer,
        vp_ids: list[str],
        *,
        include_v1_leaves: bool = False,
        session: PreparedSynthesisSession | None = None,
    ) -> list[dict[str, Any]]:
        """Matrices for root, and optionally each distinct v1 leaf under root hosts."""
        session = self._ensure_session(syn, vp_ids, session)
        packs: list[dict[str, Any]] = []
        seen: set[str] = set()
        weight_map = resolve_view_point_weights(syn, vp_ids)

        def add_net(net: Network) -> None:
            if net.id in seen:
                return
            seen.add(net.id)
            prepared = self._prepared_for_network(session, net, syn, vp_ids)
            packs.append(matrices_from_prepared(prepared, weight_map))

        add_net(self.decision.root)
        if include_v1_leaves:
            for leaf_id in self.v1_leaf_network_ids():
                add_net(self.decision.network(leaf_id))
        return packs

    def _synthesize_v1_formula(
        self,
        syn: Synthesizer,
        vp_ids: list[str],
        *,
        include_networks: bool = True,
        session: PreparedSynthesisSession | None = None,
    ) -> dict[str, Any]:
        session = self._ensure_session(syn, vp_ids, session)
        scores = self._synthesize_v1_formula_at(
            self.decision.root,
            syn,
            vp_ids,
            self.v1_hosts_in_network(self.decision.root.id),
            session=session,
        )
        networks = (
            self._synthesis_network_packs(
                syn, vp_ids, include_v1_leaves=True, session=session
            )
            if include_networks
            else []
        )
        return {
            "synthesizer_id": syn.id,
            "synthesizer_name": syn.name,
            "combine": syn.combine,
            "limit_method": syn.limit_method,
            "formula_kind": syn.formula_kind,
            "formula_expr": syn.formula_expr,
            "formula_binding": syn.formula_binding,
            "formula_invert_mode": syn.formula_invert_mode,
            "view_point_ids": resolve_view_point_ids(syn, vp_ids),
            "view_point_weights": resolve_view_point_weights(syn, vp_ids),
            "scores": scores,
            "ranks": _ranked_rows(scores),
            "networks": networks,
        }

    def _synthesize_v1_formula_at(
        self,
        net: Network,
        syn: Synthesizer,
        vp_ids: list[str],
        hosts: list[Node],
        *,
        session: PreparedSynthesisSession | None = None,
    ) -> dict[str, float]:
        session = self._ensure_session(syn, vp_ids, session)
        if not hosts:
            return self._synthesize_network_alts(net, syn, vp_ids, session=session)

        globals_by_name = self._network_global_by_name(
            net, syn, vp_ids, session=session
        )
        host_weights = {h.name: float(globals_by_name.get(h.name, 0.0)) for h in hosts}
        alt_scores: dict[str, dict[str, float]] = {}
        host_inverted: dict[str, bool] = {}
        alt_names: list[str] = []
        for host in hosts:
            child_id = self.decision.v1_subnetworks[host.id]
            child = self.decision.network(child_id)
            scores = self._synthesize_network_alts(
                child, syn, vp_ids, session=session
            )
            alt_scores[host.name] = scores
            host_inverted[host.name] = bool(host.is_inverted)
            if not alt_names:
                alt_names = list(scores.keys())
            else:
                for name in scores:
                    if name not in alt_names:
                        alt_names.append(name)
        if not alt_names:
            # Fall back to any leaf alternatives listing
            for leaf_id in self.v1_leaf_network_ids():
                try:
                    alts = self.decision.network(leaf_id).alternatives_cluster()
                except KeyError:
                    continue
                alt_names = [n.name for n in alts.nodes]
                if alt_names:
                    break
        kind = syn.formula_kind if syn.formula_kind != FORMULA_NONE else FORMULA_ADDITIVE
        try:
            return combine_subnet_scores(
                formula_kind=kind,
                formula_expr=syn.formula_expr,
                host_weights=host_weights,
                alt_scores=alt_scores,
                alt_names=alt_names,
                formula_binding=syn.formula_binding,
                host_inverted=host_inverted,
                formula_invert_mode=syn.formula_invert_mode,
            )
        except FormulaError as exc:
            raise ValueError(str(exc)) from exc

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
        return self.catalog.analyses()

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
        self.require_approved()
        self._ensure_plugin(type_id)
        atype = self.catalog.analysis(type_id)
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
        self._touch_model()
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
        self.require_approved()
        item = self.decision.analysis(analysis_id)
        atype = self.catalog.analysis(item.type_id)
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
        self._touch_model()
        return item

    def remove_analysis(self, analysis_id: str) -> None:
        self.decision.analysis(analysis_id)
        self.decision.analyses = [a for a in self.decision.analyses if a.id != analysis_id]
        self._touch_model()

    def run_analysis(self, analysis_id: str) -> dict[str, Any]:
        self.require_approved()
        item = self.decision.analysis(analysis_id)
        atype = self.catalog.analysis(item.type_id)
        if atype.requires_synthesizer and not item.synthesizer_id:
            item.synthesizer_id = self.decision.standard_synthesizer().id
        return atype.run(
            self,
            synthesizer_id=item.synthesizer_id,
            options=atype.validate_options(item.options),
        )

    # --- clocks / reports ---

    def _touch_model(self) -> None:
        self.decision.touch_model_clock()
        self._drop_stale_priorities()

    def _drop_stale_priorities(self) -> None:
        from smanp.storage.priorities import fingerprint, row_key

        kept = {}
        for net in self.decision.networks.values():
            for comparison, method_id in net.comparison_methods.items():
                method_id = self.catalog.qualified(method_id)
                if ":" not in method_id:
                    continue
                try:
                    options = self.comparison_options(net.id, comparison)
                except KeyError:
                    continue
                for view_point in self.decision.view_points:
                    payload = net.judgments.get(comparison, {}).get(view_point.id)
                    record = self._priority_record(
                        net, comparison, view_point.id, method_id, payload, options
                    )
                    key = row_key(net.id, comparison, view_point.id)
                    row = self.decision.saved_priorities.get(key)
                    if row and row.get("fingerprint") == fingerprint(record):
                        kept[key] = row
        self.decision.saved_priorities = kept

    def list_reports(self) -> list[Report]:
        return list(self.decision.reports)

    def get_report(self, report: str) -> Report:
        """Resolve by id or unique name."""
        try:
            return self.decision.report(report)
        except KeyError:
            found = self.decision.report_by_name(report)
            if found is None:
                raise KeyError(f"Unknown report: {report}") from None
            return found

    def add_report(
        self,
        name: str,
        *,
        instructions: str | None = None,
        template_id: str | None = None,
    ) -> Report:
        self.decision.ensure_unique_report_name(name)
        body = instructions if instructions is not None else ""
        if template_id:
            tpl = template_by_id(template_id)
            if tpl is None:
                raise KeyError(f"Unknown template: {template_id}")
            body = tpl.body
        if not body.strip():
            body = "# \n\nWrite the instructions for this report.\n"
        item = Report(
            id=new_id("rep_"),
            name=name,
            instructions=body,
            instructions_changed_at=utc_now_iso(),
            files=[],
        )
        self.decision.reports.append(item)
        # Creating a report does not move either clock (spec).
        return item

    def rename_report(self, report_id: str, name: str) -> Report:
        item = self.decision.report(report_id)
        self.decision.ensure_unique_report_name(name, exclude_id=item.id)
        item.name = name
        return item

    def remove_report(self, report_id: str) -> None:
        item = self.decision.report(report_id)
        for rf in list(item.files):
            self._drop_report_file_bytes(rf.attachment_id)
        self.decision.reports = [r for r in self.decision.reports if r.id != report_id]

    def set_report_instructions(self, report_id: str, instructions: str) -> Report:
        item = self.decision.report(report_id)
        item.instructions = instructions
        item.instructions_changed_at = utc_now_iso()
        return item

    def report_instructions(self, report: str) -> str:
        return self.get_report(report).instructions

    def _drop_report_file_bytes(self, attachment_id: str) -> None:
        self.decision.attachments = [
            a for a in self.decision.attachments if a.id != attachment_id
        ]
        self.decision.attachment_bytes.pop(attachment_id, None)

    def remove_report_file(self, report_id: str, name: str) -> None:
        item = self.decision.report(report_id)
        keep: list[ReportFile] = []
        for rf in item.files:
            if rf.name == name:
                self._drop_report_file_bytes(rf.attachment_id)
            else:
                keep.append(rf)
        item.files = keep

    def add_report_attachment(
        self,
        report: str,
        name: str,
        *,
        file_path: str | Path | None = None,
        data: bytes | None = None,
        original_filename: str | None = None,
    ) -> ReportFile:
        item = self.get_report(report)
        if data is None:
            if file_path is None:
                raise ValueError("Provide file_path or data")
            path = Path(file_path)
            data = path.read_bytes()
            original_filename = original_filename or path.name
        else:
            original_filename = original_filename or name
        # Replace existing file with the same stable name.
        for rf in list(item.files):
            if rf.name == name:
                self._drop_report_file_bytes(rf.attachment_id)
                item.files = [x for x in item.files if x.name != name]
                break
        att = self.add_attachment(
            original_filename,
            data,
            title=name,
            role="report",
            owner=f"report:{item.id}",
        )
        rf = ReportFile(
            name=name,
            attachment_id=att.id,
            generated_at=utc_now_iso(),
        )
        item.files.append(rf)
        return rf

    def get_report_status(self, report: str) -> ReportStatus:
        item = self.get_report(report)
        return report_status(self.decision, item)

    def report_prompt_text(self, report: str, package_path: str | None = None) -> str:
        item = self.get_report(report)
        path = str(package_path or self.path or "<unsaved.smanp>")
        return build_report_prompt(self.decision, item, path)

    def stage_update_prompt_text(self, package_path: str | None = None) -> str:
        path = str(package_path or self.path or "<unsaved.smanp>")
        return build_stage_update_prompt(self.decision, path)

    def list_report_templates(self) -> list[ReportTemplate]:
        return list_templates()

    def search_report_templates(self, query: str) -> list[ReportTemplate]:
        return search_templates(query)

    def get_report_template(self, template_id: str) -> ReportTemplate:
        tpl = template_by_id(template_id)
        if tpl is None:
            raise KeyError(f"Unknown template: {template_id}")
        return tpl

    def save_report_template(self, name: str, body: str, *, stem: str | None = None) -> ReportTemplate:
        return save_user_template(name, body, stem=stem)

    def delete_report_template(self, template_id: str) -> None:
        delete_user_template(template_id)
