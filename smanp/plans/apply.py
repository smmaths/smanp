from __future__ import annotations

from pathlib import Path
from typing import Any

from smanp.library import DecisionAPI


def _node_by_name(api: DecisionAPI, name: str, network_id: str) -> str:
    net = api.decision.network(network_id)
    for cluster in net.clusters:
        for node in cluster.nodes:
            if node.name == name:
                return node.id
    raise KeyError(f"Node not found in network {network_id!r}: {name}")


def _ensure_cluster(api: DecisionAPI, name: str, network_id: str):
    net = api.decision.network(network_id)
    for cluster in net.clusters:
        if cluster.name == name:
            return cluster
    return api.add_cluster(name, network_id=network_id)


def _ensure_node(api: DecisionAPI, cluster_name: str, node_name: str, network_id: str) -> str:
    net = api.decision.network(network_id)
    for cluster in net.clusters:
        if cluster.name != cluster_name:
            continue
        for node in cluster.nodes:
            if node.name == node_name:
                return node.id
    cluster = _ensure_cluster(api, cluster_name, network_id)
    return api.add_node(cluster.id, node_name, network_id=network_id).id


def apply_plan(
    plan: dict[str, Any],
    out_path: str | Path,
    *,
    force: bool = False,
) -> DecisionAPI:
    """Create a new .smanp from a design plan (structure only; no judgment values)."""
    out = Path(out_path)
    if out.suffix != ".smanp":
        out = out.with_suffix(".smanp")
    if out.exists() and not force:
        raise FileExistsError(f"Refusing to overwrite {out} (pass force=True)")

    meta = plan.get("meta") or {}
    fw = plan.get("framework") or {}
    structure = plan.get("structure") or {}
    name = str(meta.get("decision_name") or "Untitled")
    mode = str(fw.get("subnetwork_mode") or "v1")

    api = DecisionAPI()
    api.new(name, subnetwork_mode=mode)

    ctx = structure.get("context_markdown") or fw.get("rationale") or ""
    if ctx:
        api.set_context_markdown(str(ctx))

    existing_vp = {vp.name for vp in api.decision.view_points}
    for vp in plan.get("view_points") or []:
        if vp.get("include_by_default", True) is False:
            continue
        name = str(vp["name"])
        if name in existing_vp:
            # new() may already create Default; update description when provided.
            for existing in api.decision.view_points:
                if existing.name == name and vp.get("description"):
                    existing.description = str(vp.get("description") or "")
                    break
            continue
        api.add_view_point(name, str(vp.get("description") or ""))
        existing_vp.add(name)

    # If leaf-host BCR style: add root alternatives first so subnet seed copies them.
    networks = list(structure.get("networks") or [])
    root_specs = [n for n in networks if not n.get("parent_host")]
    leaf_specs = [n for n in networks if n.get("parent_host")]

    root_id = api.decision.root.id

    # Alternatives must exist before root connections that name them.
    for alt in structure.get("alternatives") or []:
        try:
            api.add_alternative(str(alt["name"]), str(alt.get("description") or ""))
        except ValueError:
            pass  # name may already exist

    for net_spec in root_specs:
        _apply_network_body(api, net_spec, root_id, skip_alternatives_cluster=bool(leaf_specs))

    # Create subnets for hosts, then fill leaf bodies.
    host_to_child: dict[str, str] = {}
    for leaf in leaf_specs:
        host_name = str(leaf["parent_host"])
        host_id = _node_by_name(api, host_name, root_id)
        child = api.create_subnetwork(parent_node_id=host_id, name=str(leaf.get("name") or host_name))
        if leaf.get("inverted"):
            api.set_subnetwork_inverted(inverted=True, parent_node_id=host_id)
        host_to_child[host_name] = child.id
        _apply_network_body(api, leaf, child.id, skip_alternatives_cluster=False)

    syn = structure.get("synthesizer")
    if syn and syn.get("name"):
        api.add_synthesizer(
            str(syn["name"]),
            formula_kind=str(syn.get("formula_kind") or "none"),
            formula_expr=str(syn.get("formula_expr") or ""),
            formula_binding=str(syn.get("formula_binding") or "multiply"),
            formula_invert_mode=str(syn.get("formula_invert_mode") or "normal"),
        )

    todos: list[str] = []
    for att in plan.get("attachments") or []:
        if att.get("include_by_default", True) is False:
            continue
        src = att.get("source") or {}
        kind = src.get("kind")
        title = str(att.get("title") or "Attachment")
        if kind == "path" and src.get("value"):
            path = Path(str(src["value"]))
            if path.is_file():
                api.add_attachment(title, path.read_bytes(), owner=str(att.get("owner") or "model"))
            else:
                todos.append(f"{title}: missing path {path}")
        elif kind == "url":
            todos.append(f"{title}: fetch url {src.get('value')}")
        else:
            todos.append(f"{title}: {src.get('value') or 'todo'}")

    if todos:
        note = "\n\n## Attachment checklist\n" + "\n".join(f"- {t}" for t in todos)
        existing = api.get_context_markdown()
        api.set_context_markdown(existing + note)

    api.save(out)
    return api


def _apply_network_body(
    api: DecisionAPI,
    net_spec: dict[str, Any],
    network_id: str,
    *,
    skip_alternatives_cluster: bool,
) -> None:
    for cluster in net_spec.get("clusters") or []:
        cname = str(cluster["name"])
        if skip_alternatives_cluster and cname == "Alternatives":
            continue
        if cname == "Alternatives":
            # Ensure alternatives exist by name (leaf sync may have seeded them).
            for nname in cluster.get("nodes") or []:
                net = api.decision.network(network_id)
                try:
                    alts = net.alternatives_cluster()
                except KeyError:
                    alts = None
                if alts and any(n.name == nname for n in alts.nodes):
                    continue
                api.add_alternative(str(nname), network_id=network_id)
            continue
        for nname in cluster.get("nodes") or []:
            _ensure_node(api, cname, str(nname), network_id)

    for link in net_spec.get("connections") or []:
        src = _node_by_name(api, str(link["source"]), network_id)
        dst = _node_by_name(api, str(link["dest"]), network_id)
        api.connect(src, dst, network_id=network_id)
