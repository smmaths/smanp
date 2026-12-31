from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from smanp.model.ids import new_id
from smanp.model.network import Network


def _new_catalog():
    from smanp.catalog import Catalog
    return Catalog()


def utc_now_iso() -> str:
    """UTC timestamp with second resolution, Z suffix."""
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )

@dataclass
class ViewPoint:
    id: str
    name: str
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "description": self.description}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ViewPoint:
        return cls(
            id=str(data["id"]),
            name=str(data["name"]),
            description=str(data.get("description", "")),
        )


@dataclass
class DocumentRef:
    id: str
    title: str
    role: str  # setup | report
    owner: str  # model | alt:<node_id> | vp:<id> | doc:<id>
    filename: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "role": self.role,
            "owner": self.owner,
            "filename": self.filename,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DocumentRef:
        return cls(
            id=str(data["id"]),
            title=str(data["title"]),
            role=str(data["role"]),
            owner=str(data["owner"]),
            filename=str(data.get("filename", "")),
        )


@dataclass
class AttachmentRef:
    id: str
    title: str
    role: str
    owner: str  # model | alt:<node_id> | vp:<id> | doc:<id>
    original_filename: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "role": self.role,
            "owner": self.owner,
            "original_filename": self.original_filename,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AttachmentRef:
        return cls(
            id=str(data["id"]),
            title=str(data["title"]),
            role=str(data["role"]),
            owner=str(data["owner"]),
            original_filename=str(data["original_filename"]),
        )


@dataclass
class RatingScale:
    id: str
    name: str
    # word -> score, or numeric range markers
    words: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "words": dict(self.words)}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RatingScale:
        return cls(
            id=str(data["id"]),
            name=str(data["name"]),
            words={str(k): float(v) for k, v in data.get("words", {}).items()},
        )


COMBINE_AVERAGE_THEN_LIMIT = "average_then_limit"
COMBINE_LIMIT_THEN_AVERAGE = "limit_then_average"
COMBINE_ORDERS = (COMBINE_AVERAGE_THEN_LIMIT, COMBINE_LIMIT_THEN_AVERAGE)

LIMIT_CALCULUS = "calculus"
LIMIT_HIERARCHY = "hierarchy"
LIMIT_SINKS = "limit_sinks"
LIMIT_NEW_HIERARCHY = "new_hierarchy"
LIMIT_METHODS = (LIMIT_CALCULUS, LIMIT_HIERARCHY, LIMIT_SINKS, LIMIT_NEW_HIERARCHY)

STANDARD_SYNTHESIZER_NAME = "Standard"

FORMULA_NONE = "none"
FORMULA_ADDITIVE = "additive"
FORMULA_MULTIPLICATIVE = "multiplicative"
FORMULA_CUSTOM = "custom"
FORMULA_KINDS = (
    FORMULA_NONE,
    FORMULA_ADDITIVE,
    FORMULA_MULTIPLICATIVE,
    FORMULA_CUSTOM,
)

# How host weights bind into custom (and document additive/multiplicative) formulas.
BINDING_MULTIPLY = "multiply"  # score * w  (additive Ideal)
BINDING_POWER = "power"  # score ** w  (multiplicative Ideal)
BINDING_RAW = "raw"  # unweighted leaf score
FORMULA_BINDINGS = (BINDING_MULTIPLY, BINDING_POWER, BINDING_RAW)

INVERT_NORMAL = "normal"  # signed / reciprocal invert
INVERT_PROBABILISTIC = "probabilistic"  # complement (1 - score)
FORMULA_INVERT_MODES = (INVERT_NORMAL, INVERT_PROBABILISTIC)


@dataclass
class Synthesizer:
    """Named recipe for combining perspectives into alternative scores."""

    id: str
    name: str
    # Empty list means “all current view points” (Standard always uses this).
    view_point_ids: list[str] = field(default_factory=list)
    # Relative weights keyed by view_point id. Missing keys default to equal share.
    # Nonnegative; renormalized to sum to 1 when synthesizing. Zero is allowed.
    view_point_weights: dict[str, float] = field(default_factory=dict)
    combine: str = COMBINE_AVERAGE_THEN_LIMIT
    limit_method: str = LIMIT_CALCULUS
    locked: bool = False
    # v1-only: combine alternative scores from host-node subnetworks.
    formula_kind: str = FORMULA_NONE
    formula_expr: str = ""
    # Used by custom; additive uses multiply, multiplicative uses power.
    formula_binding: str = BINDING_MULTIPLY
    # How inverted host subnetworks transform scores before weighting.
    formula_invert_mode: str = INVERT_NORMAL
    # When False, ignore node/network interpreters and combiners (Compare baseline).
    use_structures: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "view_point_ids": list(self.view_point_ids),
            "view_point_weights": {str(k): float(v) for k, v in self.view_point_weights.items()},
            "combine": self.combine,
            "limit_method": self.limit_method,
            "locked": self.locked,
            "formula_kind": self.formula_kind,
            "formula_expr": self.formula_expr,
            "formula_binding": self.formula_binding,
            "formula_invert_mode": self.formula_invert_mode,
            "use_structures": bool(self.use_structures),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Synthesizer:
        combine = str(data.get("combine", COMBINE_AVERAGE_THEN_LIMIT))
        if combine not in COMBINE_ORDERS:
            combine = COMBINE_AVERAGE_THEN_LIMIT
        limit_method = str(data.get("limit_method", LIMIT_CALCULUS))
        if limit_method not in LIMIT_METHODS:
            limit_method = LIMIT_CALCULUS
        formula_kind = str(data.get("formula_kind", FORMULA_NONE))
        if formula_kind not in FORMULA_KINDS:
            formula_kind = FORMULA_NONE
        # Older packages used power binding for custom; default multiply for new Ideal BOCR.
        formula_binding = str(data.get("formula_binding", BINDING_MULTIPLY))
        if formula_binding not in FORMULA_BINDINGS:
            formula_binding = BINDING_MULTIPLY
        formula_invert_mode = str(data.get("formula_invert_mode", INVERT_NORMAL))
        if formula_invert_mode not in FORMULA_INVERT_MODES:
            formula_invert_mode = INVERT_NORMAL
        raw_weights = data.get("view_point_weights", {}) or {}
        weights = {str(k): max(0.0, float(v)) for k, v in raw_weights.items()}
        return cls(
            id=str(data["id"]),
            name=str(data["name"]),
            view_point_ids=[str(x) for x in data.get("view_point_ids", [])],
            view_point_weights=weights,
            combine=combine,
            limit_method=limit_method,
            locked=bool(data.get("locked", False)),
            formula_kind=formula_kind,
            formula_expr=str(data.get("formula_expr", "")),
            formula_binding=formula_binding,
            formula_invert_mode=formula_invert_mode,
            use_structures=bool(data.get("use_structures", True)),
        )


def make_standard_synthesizer() -> Synthesizer:
    return Synthesizer(
        id=new_id("syn_"),
        name=STANDARD_SYNTHESIZER_NAME,
        view_point_ids=[],
        combine=COMBINE_AVERAGE_THEN_LIMIT,
        limit_method=LIMIT_CALCULUS,
        locked=True,
    )


@dataclass
class AnalysisInstance:
    """Named analysis configuration stored in the decision package."""

    id: str
    name: str
    type_id: str
    synthesizer_id: str | None = None
    options: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "type_id": self.type_id,
            "synthesizer_id": self.synthesizer_id,
            "options": dict(self.options),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AnalysisInstance:
        syn_id = data.get("synthesizer_id")
        return cls(
            id=str(data["id"]),
            name=str(data["name"]),
            type_id=str(data["type_id"]),
            synthesizer_id=None if syn_id in (None, "") else str(syn_id),
            options=dict(data.get("options") or {}),
        )


@dataclass
class ReportFile:
    """Generated file attached to a report (bytes live in attachment_bytes)."""

    name: str
    attachment_id: str
    generated_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "attachment_id": self.attachment_id,
            "generated_at": self.generated_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ReportFile:
        return cls(
            name=str(data["name"]),
            attachment_id=str(data["attachment_id"]),
            generated_at=str(data["generated_at"]),
        )


@dataclass
class Report:
    """Named report: agent instructions + generated attachments."""

    id: str
    name: str
    instructions: str = ""
    instructions_changed_at: str = field(default_factory=utc_now_iso)
    files: list[ReportFile] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "instructions": self.instructions,
            "instructions_changed_at": self.instructions_changed_at,
            "files": [f.to_dict() for f in self.files],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Report:
        return cls(
            id=str(data["id"]),
            name=str(data["name"]),
            instructions=str(data.get("instructions", "")),
            instructions_changed_at=str(
                data.get("instructions_changed_at") or utc_now_iso()
            ),
            files=[ReportFile.from_dict(f) for f in data.get("files", [])],
        )


@dataclass
class Decision:
    version: int = 1
    name: str = "Untitled"
    subnetwork_mode: str = "v2"  # v1 | v2
    root: Network = field(default_factory=lambda: Network.new_root("Untitled"))
    networks: dict[str, Network] = field(default_factory=dict)
    # v1: parent_node_id -> network_id
    v1_subnetworks: dict[str, str] = field(default_factory=dict)
    # v2: connection_id -> network_id
    v2_subnetworks: dict[str, str] = field(default_factory=dict)
    view_points: list[ViewPoint] = field(default_factory=list)
    documents: list[DocumentRef] = field(default_factory=list)
    attachments: list[AttachmentRef] = field(default_factory=list)
    rating_scales: list[RatingScale] = field(default_factory=list)
    synthesizers: list[Synthesizer] = field(default_factory=list)
    analyses: list[AnalysisInstance] = field(default_factory=list)
    reports: list[Report] = field(default_factory=list)
    model_changed_at: str = field(default_factory=utc_now_iso)
    prefer: float = 3.0
    strongly_prefer: float = 7.0
    # Shared Python helpers for interpreters and combiners (trusted files only).
    helper_code: str = ""
    catalog: Any = field(default_factory=_new_catalog, repr=False, compare=False)
    package_snapshot: Any = field(default=None, repr=False, compare=False)
    plugin_history: list = field(default_factory=list, repr=False, compare=False)
    runtime_notes: list = field(default_factory=list, repr=False, compare=False)
    saved_priorities: dict = field(default_factory=dict, repr=False, compare=False)
    # Messages from load-time migrations (not saved).
    migration_notes: list[str] = field(default_factory=list)
    # In-memory document bodies and attachment bytes (not in model.json alone)
    document_bodies: dict[str, str] = field(default_factory=dict)
    attachment_bytes: dict[str, bytes] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.networks.setdefault(self.root.id, self.root)
        self.ensure_standard_synthesizer()

    def network(self, network_id: str | None = None) -> Network:
        nid = network_id or self.root.id
        try:
            return self.networks[nid]
        except KeyError as exc:
            raise KeyError(f"Unknown network: {nid}") from exc

    def view_point(self, vp_id: str) -> ViewPoint:
        for vp in self.view_points:
            if vp.id == vp_id:
                return vp
        raise KeyError(f"Unknown view point: {vp_id}")

    def view_point_by_name(self, name: str) -> ViewPoint | None:
        for vp in self.view_points:
            if vp.name == name:
                return vp
        return None

    def ensure_unique_view_point_name(self, name: str, exclude_id: str | None = None) -> None:
        for vp in self.view_points:
            if vp.name == name and vp.id != exclude_id:
                raise ValueError(f"View point name already used: {name}")

    def document(self, doc_id: str) -> DocumentRef:
        for doc in self.documents:
            if doc.id == doc_id:
                return doc
        raise KeyError(f"Unknown document: {doc_id}")

    def attachment(self, att_id: str) -> AttachmentRef:
        for att in self.attachments:
            if att.id == att_id:
                return att
        raise KeyError(f"Unknown attachment: {att_id}")

    def rating_scale(self, scale_id: str) -> RatingScale:
        for scale in self.rating_scales:
            if scale.id == scale_id:
                return scale
        raise KeyError(f"Unknown rating scale: {scale_id}")

    def synthesizer(self, synthesizer_id: str) -> Synthesizer:
        for syn in self.synthesizers:
            if syn.id == synthesizer_id:
                return syn
        raise KeyError(f"Unknown synthesizer: {synthesizer_id}")

    def synthesizer_by_name(self, name: str) -> Synthesizer | None:
        for syn in self.synthesizers:
            if syn.name == name:
                return syn
        return None

    def standard_synthesizer(self) -> Synthesizer:
        self.ensure_standard_synthesizer()
        for syn in self.synthesizers:
            if syn.locked:
                return syn
        return self.synthesizers[0]

    def ensure_standard_synthesizer(self) -> Synthesizer:
        for syn in self.synthesizers:
            if syn.locked or syn.name == STANDARD_SYNTHESIZER_NAME:
                syn.locked = True
                syn.name = STANDARD_SYNTHESIZER_NAME
                syn.view_point_ids = []
                return syn
        syn = make_standard_synthesizer()
        self.synthesizers.insert(0, syn)
        return syn

    def ensure_unique_synthesizer_name(self, name: str, exclude_id: str | None = None) -> None:
        for syn in self.synthesizers:
            if syn.name == name and syn.id != exclude_id:
                raise ValueError(f"Synthesizer name already used: {name}")

    def analysis(self, analysis_id: str) -> AnalysisInstance:
        for item in self.analyses:
            if item.id == analysis_id:
                return item
        raise KeyError(f"Unknown analysis: {analysis_id}")

    def ensure_unique_analysis_name(self, name: str, exclude_id: str | None = None) -> None:
        for item in self.analyses:
            if item.name == name and item.id != exclude_id:
                raise ValueError(f"Analysis name already used: {name}")

    def report(self, report_id: str) -> Report:
        for item in self.reports:
            if item.id == report_id:
                return item
        raise KeyError(f"Unknown report: {report_id}")

    def report_by_name(self, name: str) -> Report | None:
        for item in self.reports:
            if item.name == name:
                return item
        return None

    def ensure_unique_report_name(self, name: str, exclude_id: str | None = None) -> None:
        for item in self.reports:
            if item.name == name and item.id != exclude_id:
                raise ValueError(f"Report name already used: {name}")

    def touch_model_clock(self) -> None:
        self.model_changed_at = utc_now_iso()

    def subnetwork_tree(self) -> list[tuple[Network, list[str], bool]]:
        """Validate active links and return networks, host paths and inversion in preorder."""
        tree = []
        links = self.active_subnet_index()
        seen = set()
        used = set()
        stack = [(self.root.id, [self.root.name], False)]
        while stack:
            nid, path, inverted = stack.pop()
            if nid in seen:
                raise ValueError(f"Shared subnetwork or cycle at {' › '.join(path)}")
            if nid not in self.networks:
                raise ValueError(f"Unknown subnetwork: {nid}")
            seen.add(nid)
            net = self.networks[nid]
            if self.root.output:
                feeds = {c.id for c in net.connections if c.id in links}
                if feeds != (set(net.output.feeds) if net.output else set()):
                    raise ValueError(f"{net.name}: output feeds no longer match the subnetwork links")
                if net.output:
                    output = net.output
                    nodes = {n.id for n in net.cluster(output.cluster_id).nodes}
                    if (set(output.combiners) != {s.id for s in self.synthesizers}
                            or not nodes.issuperset(output.combiners.values())):
                        raise ValueError(f"{net.name}: missing synthesizer output node")
                    for fid in output.feeds:
                        feed = net.connection(fid)
                        dest = net.cluster(feed.dest_cluster_id)
                        child = self.network(links[fid])
                        available = {n.name for n in child.alternatives_cluster().nodes}
                        if any(dest.node(i).name not in available for i in feed.dest_node_ids):
                            raise ValueError(f"{net.name}: destination names must match {child.name}")
            tree.append((net, path, inverted))
            children = []
            if self.subnetwork_mode == "v1":
                for cluster in net.clusters:
                    for node in cluster.nodes:
                        if node.id in links:
                            used.add(node.id)
                            children.append((links[node.id], path + [node.name],
                                             inverted ^ node.is_inverted))
            else:
                for conn in net.connections:
                    if conn.id in links:
                        used.add(conn.id)
                        _, node = net.find_node(conn.source_node_id)
                        label = f"{node.name} → {net.cluster(conn.dest_cluster_id).name}"
                        children.append((links[conn.id], path + [label],
                                         inverted ^ node.is_inverted))
            stack.extend(reversed(children))
        if used != links.keys():
            raise ValueError("Unreachable subnetwork link or cycle")
        return tree

    def active_subnet_index(self) -> dict[str, str]:
        return self.v1_subnetworks if self.subnetwork_mode == "v1" else self.v2_subnetworks

    def to_dict(self) -> dict[str, Any]:
        self.subnetwork_tree()
        return {
            "version": self.version,
            "name": self.name,
            "subnetwork_mode": self.subnetwork_mode,
            "root_id": self.root.id,
            "networks": {nid: net.to_dict() for nid, net in self.networks.items()},
            "v1_subnetworks": dict(self.v1_subnetworks),
            "v2_subnetworks": dict(self.v2_subnetworks),
            "view_points": [vp.to_dict() for vp in self.view_points],
            "documents": [d.to_dict() for d in self.documents],
            "attachments": [a.to_dict() for a in self.attachments],
            "rating_scales": [r.to_dict() for r in self.rating_scales],
            "synthesizers": [s.to_dict() for s in self.synthesizers],
            "analyses": [a.to_dict() for a in self.analyses],
            "reports": [r.to_dict() for r in self.reports],
            "model_changed_at": self.model_changed_at,
            "prefer": self.prefer,
            "strongly_prefer": self.strongly_prefer,
            "helper_code": self.helper_code,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Decision:
        from smanp.storage.approvals import ApprovalStore
        from smanp.storage.gate import enforce
        from smanp.storage.inspection import _inventory

        code, uses = _inventory(data)
        if data.get("plugins") or uses:
            raise ValueError("Open the original package to verify plugin locks")
        enforce(ApprovalStore(), None, code)
        return cls._from_inspected_dict(data)

    @classmethod
    def _from_inspected_dict(cls, data: dict[str, Any], *, catalog=None) -> Decision:
        networks = {
            str(nid): Network.from_dict(net) for nid, net in data.get("networks", {}).items()
        }
        root_id = str(data.get("root_id") or next(iter(networks)))
        root = networks[root_id]
        v1_subnetworks = {
            str(k): str(v) for k, v in data.get("v1_subnetworks", {}).items()
        }
        decision = cls(
            catalog=catalog or _new_catalog(),
            version=int(data.get("version", 1)),
            name=str(data.get("name", "Untitled")),
            subnetwork_mode=str(data.get("subnetwork_mode", "v2")),
            root=root,
            networks=networks,
            v1_subnetworks=v1_subnetworks,
            v2_subnetworks={str(k): str(v) for k, v in data.get("v2_subnetworks", {}).items()},
            view_points=[ViewPoint.from_dict(v) for v in data.get("view_points", [])],
            documents=[DocumentRef.from_dict(d) for d in data.get("documents", [])],
            attachments=[AttachmentRef.from_dict(a) for a in data.get("attachments", [])],
            rating_scales=[RatingScale.from_dict(r) for r in data.get("rating_scales", [])],
            synthesizers=[Synthesizer.from_dict(s) for s in data.get("synthesizers", [])],
            analyses=[AnalysisInstance.from_dict(a) for a in data.get("analyses", [])],
            reports=[Report.from_dict(r) for r in data.get("reports", [])],
            model_changed_at=str(data.get("model_changed_at") or utc_now_iso()),
            prefer=float(data.get("prefer", 3.0)),
            strongly_prefer=float(data.get("strongly_prefer", 7.0)),
            helper_code=str(data.get("helper_code", "")),
        )
        active = set(decision.active_subnet_index().values())
        inactive = (decision.v2_subnetworks if decision.subnetwork_mode == "v1"
                    else decision.v1_subnetworks)
        for key in list(inactive):
            if inactive[key] in active:
                del inactive[key]
        decision.subnetwork_tree()
        # Migrate legacy Network.is_inverted onto v1 host nodes.
        for host_id, child_id in v1_subnetworks.items():
            child = networks.get(child_id)
            if child is None or not child.is_inverted:
                continue
            for net in networks.values():
                try:
                    _, host = net.find_node(host_id)
                except KeyError:
                    continue
                host.is_inverted = True
                break
        from smanp.model.migrate import migrate_node_cluster_weights

        decision.migration_notes = migrate_node_cluster_weights(decision)
        return decision

    @classmethod
    def new(cls, name: str = "Untitled") -> Decision:
        root = Network.new_root(name)
        decision = cls(name=name, root=root, networks={root.id: root})
        # Default context document
        doc_id = new_id("doc_")
        decision.documents.append(
            DocumentRef(id=doc_id, title="Context", role="setup", owner="model")
        )
        decision.document_bodies[doc_id] = f"# {name}\n\n"
        # Default view point
        decision.view_points.append(ViewPoint(id=new_id("vp_"), name="Default"))
        decision.ensure_standard_synthesizer()
        decision.touch_model_clock()
        return decision
