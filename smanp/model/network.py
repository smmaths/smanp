from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from smanp.model.ids import new_id

ALTERNATIVES_CLUSTER = "Alternatives"

COMBINER_TRIVIAL = "trivial"
COMBINER_MULTIPLICATIVE = "multiplicative"
COMBINER_CUSTOM = "custom"
COMBINER_KINDS = (COMBINER_TRIVIAL, COMBINER_MULTIPLICATIVE, COMBINER_CUSTOM)


@dataclass
class Node:
    id: str
    name: str
    description: str = ""
    attachment_ids: list[str] = field(default_factory=list)
    # Polarity for v1 formula hosts / v2 limit-matrix inversion.
    is_inverted: bool = False
    # Python expression in x, or a ``def interpret(x):`` block.
    interpreter: str = ""
    combiner: str = COMBINER_TRIVIAL
    combiner_expr: str = ""
    # Per-node overrides; None means use the synthesizer default.
    formula_binding: str | None = None
    formula_invert_mode: str | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "attachment_ids": list(self.attachment_ids),
            "is_inverted": bool(self.is_inverted),
            "interpreter": self.interpreter,
            "combiner": self.combiner,
            "combiner_expr": self.combiner_expr,
        }
        if self.formula_binding is not None:
            out["formula_binding"] = self.formula_binding
        if self.formula_invert_mode is not None:
            out["formula_invert_mode"] = self.formula_invert_mode
        return out

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Node:
        combiner = str(data.get("combiner", COMBINER_TRIVIAL))
        if combiner not in COMBINER_KINDS:
            combiner = COMBINER_TRIVIAL
        binding = data.get("formula_binding")
        invert_mode = data.get("formula_invert_mode")
        return cls(
            id=str(data["id"]),
            name=str(data["name"]),
            description=str(data.get("description", "")),
            attachment_ids=[str(x) for x in data.get("attachment_ids", [])],
            is_inverted=bool(data.get("is_inverted", False)),
            interpreter=str(data.get("interpreter", "")),
            combiner=combiner,
            combiner_expr=str(data.get("combiner_expr", "")),
            formula_binding=None if binding in (None, "") else str(binding),
            formula_invert_mode=None if invert_mode in (None, "") else str(invert_mode),
        )


@dataclass
class Cluster:
    id: str
    name: str
    x: float = 40.0
    y: float = 40.0
    nodes: list[Node] = field(default_factory=list)

    def node(self, node_id: str) -> Node:
        for node in self.nodes:
            if node.id == node_id:
                return node
        raise KeyError(f"Unknown node: {node_id}")

    def node_by_name(self, name: str) -> Node | None:
        for node in self.nodes:
            if node.name == name:
                return node
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "x": self.x,
            "y": self.y,
            "nodes": [n.to_dict() for n in self.nodes],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Cluster:
        return cls(
            id=str(data["id"]),
            name=str(data["name"]),
            x=float(data.get("x", 40.0)),
            y=float(data.get("y", 40.0)),
            nodes=[Node.from_dict(n) for n in data.get("nodes", [])],
        )


@dataclass
class Connection:
    """Source node to destination nodes in one cluster."""

    id: str
    source_node_id: str
    dest_cluster_id: str
    dest_node_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "source_node_id": self.source_node_id,
            "dest_cluster_id": self.dest_cluster_id,
            "dest_node_ids": list(self.dest_node_ids),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Connection:
        return cls(
            id=str(data["id"]),
            source_node_id=str(data["source_node_id"]),
            dest_cluster_id=str(data["dest_cluster_id"]),
            dest_node_ids=[str(x) for x in data.get("dest_node_ids", [])],
        )


@dataclass
class ControlOutput:
    """Generated v2 connections and post-aggregation nodes of a converted control."""

    cluster_id: str
    feeds: list[str]
    destinations: list[str]
    combiners: dict[str, str]  # synthesizer id -> node id


@dataclass
class Network:
    id: str
    name: str
    clusters: list[Cluster] = field(default_factory=list)
    connections: list[Connection] = field(default_factory=list)
    # Comparison method by comparison key (node->cluster or cluster comparison)
    comparison_settings: dict[str, dict[str, Any]] = field(default_factory=dict)
    comparison_methods: dict[str, str] = field(default_factory=dict)
    # Judgments: {comparison_key: {viewpoint_id: payload}}
    judgments: dict[str, dict[str, Any]] = field(default_factory=dict)
    # Participant-survey overrides by comparison key. Each entry may set
    # ``prompt``, ``instructions``, ``help`` (strings) and ``ask`` (bool).
    comparison_survey: dict[str, dict[str, Any]] = field(default_factory=dict)
    # Python expression / ``def interpret(x):`` applied to the global priority vector.
    interpreter: str = ""
    output: ControlOutput | None = None
    # Legacy: polarity used to live on the child network. Kept for load migration only.
    is_inverted: bool = False

    def cluster(self, cluster_id: str) -> Cluster:
        for cluster in self.clusters:
            if cluster.id == cluster_id:
                return cluster
        raise KeyError(f"Unknown cluster: {cluster_id}")

    def cluster_by_name(self, name: str) -> Cluster | None:
        for cluster in self.clusters:
            if cluster.name == name:
                return cluster
        return None

    def alternatives_cluster(self) -> Cluster:
        found = self.cluster_by_name(ALTERNATIVES_CLUSTER)
        if found is None:
            raise KeyError("Alternatives cluster is missing")
        return found

    def find_node(self, node_id: str) -> tuple[Cluster, Node]:
        for cluster in self.clusters:
            for node in cluster.nodes:
                if node.id == node_id:
                    return cluster, node
        raise KeyError(f"Unknown node: {node_id}")

    def connection(self, connection_id: str) -> Connection:
        for conn in self.connections:
            if conn.id == connection_id:
                return conn
        raise KeyError(f"Unknown connection: {connection_id}")

    def connection_for(self, source_node_id: str, dest_cluster_id: str) -> Connection | None:
        for conn in self.connections:
            if conn.source_node_id == source_node_id and conn.dest_cluster_id == dest_cluster_id:
                return conn
        return None

    def ensure_unique_node_name(self, name: str, exclude_id: str | None = None) -> None:
        for cluster in self.clusters:
            for node in cluster.nodes:
                if node.name == name and node.id != exclude_id:
                    raise ValueError(f"Node name already used: {name}")

    def ensure_unique_cluster_name(self, name: str, exclude_id: str | None = None) -> None:
        for cluster in self.clusters:
            if cluster.name == name and cluster.id != exclude_id:
                raise ValueError(f"Cluster name already used: {name}")

    def comparison_key_node_cluster(self, source_node_id: str, dest_cluster_id: str) -> str:
        return f"nc:{source_node_id}->{dest_cluster_id}"

    def comparison_key_clusters(self, source_cluster_id: str) -> str:
        """Cluster-weight comparison with respect to a source cluster (standard ANP).

        One vector per source cluster. A node in that cluster that links into only
        some of the destination clusters uses the same vector renormalized over
        those clusters (done when the supermatrix columns are normalized).
        """
        return f"clusters:{self.id}:{source_cluster_id}"

    def node_cluster_destinations(self, source_node_id: str) -> list[str]:
        """Cluster ids that ``source_node_id`` connects into (includes own cluster if linked)."""
        self.find_node(source_node_id)
        dests: list[str] = []
        seen: set[str] = set()
        for conn in self.connections:
            # Output feeds distribute final scores, not control matrix mass.
            if self.output and conn.id in self.output.feeds:
                continue
            if conn.source_node_id != source_node_id or not conn.dest_node_ids:
                continue
            if conn.dest_cluster_id in seen:
                continue
            seen.add(conn.dest_cluster_id)
            dests.append(conn.dest_cluster_id)
        return dests

    def cluster_destinations(self, source_cluster_id: str) -> list[str]:
        """Union of cluster ids that any node in ``source_cluster_id`` connects into."""
        source = self.cluster(source_cluster_id)
        dests: list[str] = []
        seen: set[str] = set()
        for node in source.nodes:
            for cid in self.node_cluster_destinations(node.id):
                if cid in seen:
                    continue
                seen.add(cid)
                dests.append(cid)
        return dests

    def list_comparisons(self) -> list[dict[str, str]]:
        items: list[dict[str, str]] = []
        for conn in self.connections:
            if not conn.dest_node_ids:
                continue
            key = self.comparison_key_node_cluster(conn.source_node_id, conn.dest_cluster_id)
            _, source = self.find_node(conn.source_node_id)
            dest = self.cluster(conn.dest_cluster_id)
            items.append(
                {
                    "key": key,
                    "kind": "node_cluster",
                    "label": f"{source.name} → {dest.name}",
                    "method": self.comparison_methods.get(key, "pairwise"),
                    "source_node_id": conn.source_node_id,
                    "dest_cluster_id": conn.dest_cluster_id,
                    "connection_id": conn.id,
                }
            )
        for cluster in self.clusters:
            dests = self.cluster_destinations(cluster.id)
            if len(dests) < 2:
                # Single (or no) destination cluster: weight is trivially 1.
                continue
            key = self.comparison_key_clusters(cluster.id)
            items.append(
                {
                    "key": key,
                    "kind": "clusters",
                    "label": f"Clusters w.r.t. {cluster.name}",
                    "method": self.comparison_methods.get(key, "pairwise"),
                    "source_cluster_id": cluster.id,
                }
            )
        return items

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "clusters": [c.to_dict() for c in self.clusters],
            "connections": [c.to_dict() for c in self.connections],
            "comparison_settings": {k: dict(v) for k, v in self.comparison_settings.items()},
            "comparison_methods": dict(self.comparison_methods),
            "judgments": dict(self.judgments),
            "interpreter": self.interpreter,
        }
        if self.output:
            out["output"] = asdict(self.output)
        if self.comparison_survey:
            out["comparison_survey"] = {k: dict(v) for k, v in self.comparison_survey.items()}
        return out

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Network:
        return cls(
            id=str(data["id"]),
            name=str(data["name"]),
            output=ControlOutput(**data["output"]) if data.get("output") else None,
            clusters=[Cluster.from_dict(c) for c in data.get("clusters", [])],
            connections=[Connection.from_dict(c) for c in data.get("connections", [])],
            comparison_settings={k: dict(v) for k, v in data.get("comparison_settings", {}).items()},
            comparison_methods={str(k): str(v) for k, v in data.get("comparison_methods", {}).items()},
            judgments=dict(data.get("judgments", {})),
            comparison_survey={
                str(k): dict(v) for k, v in (data.get("comparison_survey") or {}).items()
            },
            interpreter=str(data.get("interpreter", "")),
            # Read for migration onto host nodes; no longer written.
            is_inverted=bool(data.get("is_inverted", False)),
        )

    @classmethod
    def new_root(cls, name: str = "Decision") -> Network:
        alts = Cluster(id=new_id("cl_"), name=ALTERNATIVES_CLUSTER, x=520.0, y=80.0)
        return cls(id=new_id("net_"), name=name, clusters=[alts])
