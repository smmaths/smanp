"""Independent subnetwork conversions and v2 output-node synthesis."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

from smanp.model.ids import new_id
from smanp.model.network import (
    Cluster,
    Connection,
    ControlOutput,
    Network,
    Node,
    COMBINER_CUSTOM,
    COMBINER_MULTIPLICATIVE,
    COMBINER_TRIVIAL,
)
from smanp.synthesis.engine import (
    _ranked_rows,
    evaluate_alt_scores,
    evaluate_globals,
    matrices_from_prepared,
    prepare_network_synthesis,
    resolve_view_point_ids,
    resolve_view_point_weights,
)
from smanp.synthesis.formula import (
    _host_weights,
    _normalize,
    _normalize_allowing_negative,
    bind_host_value,
    tokenize_expression,
)
from smanp.synthesis.stepwise import compile_combiner

if TYPE_CHECKING:
    from smanp.library import DecisionAPI


@dataclass
class Conversion:
    api: DecisionAPI
    approximations: list[str]

    def save_new(self, path: str | Path) -> Path:
        """Reserve a fresh path before the package writer's atomic replacement."""
        target = Path(path).with_suffix(".smanp")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.touch(exist_ok=False)
        try:
            return self.api.save(target)
        except Exception:
            target.unlink(missing_ok=True)
            raise


def _unique(label, taken):
    candidate = label
    i = 2
    while candidate in taken:
        candidate = f"{label} ({i})"
        i += 1
    return candidate


def _cluster(net, label):
    name = _unique(label, {c.name for c in net.clusters})
    cluster = Cluster(new_id("cl_"), name, max(c.x for c in net.clusters) + 260, 80)
    net.clusters.append(cluster)
    return cluster


def _expression(source):
    # Never splice a v1 identifier into executable code. Missing terms at nested
    # levels have value zero, as in the v1 arithmetic parser.
    return " ".join(
        f"inputs.get({value!r}, 0.0)"
        if kind == "ident"
        else repr(float(value))
        if kind == "number"
        else value
        for kind, value in tokenize_expression(source.strip())
    )


def install_combiner(net, syn):
    cluster = net.cluster(net.output.cluster_id)
    names = {n.name for c in net.clusters for n in c.nodes}
    node = Node(new_id("nd_"), _unique(f"Output · {syn.name}", names))
    node.formula_invert_mode = syn.formula_invert_mode
    if syn.formula_kind == "custom":
        node.combiner = COMBINER_CUSTOM
        node.combiner_expr = _expression(syn.formula_expr)
        node.formula_binding = syn.formula_binding
    elif syn.formula_kind == "multiplicative":
        node.combiner = COMBINER_MULTIPLICATIVE
        node.formula_binding = "power"
    else:
        node.combiner = COMBINER_TRIVIAL
        node.formula_binding = "multiply"
    cluster.nodes.append(node)
    net.output.combiners[syn.id] = node.id


def _to_connections(d, tree):
    # Children already expose their alternatives when we visit their parent.
    for net, _, _ in reversed(tree):
        hosts = [n for c in net.clusters for n in c.nodes if n.id in d.v1_subnetworks]
        if not hosts:
            continue
        outputs = _cluster(net, "Synthesis outputs")
        net.output = ControlOutput(outputs.id, [], [], {})
        alts = net.alternatives_cluster()
        by_name = {n.name: n for n in alts.nodes}
        for host in hosts:
            child = d.network(d.v1_subnetworks[host.id])
            destinations = []
            for alt in child.alternatives_cluster().nodes:
                if alt.name not in by_name:
                    node = Node(new_id("nd_"), alt.name, alt.description)
                    by_name[alt.name] = node
                    alts.nodes.append(node)
                    net.output.destinations.append(node.id)
                destinations.append(by_name[alt.name].id)
            feed = Connection(new_id("cn_"), host.id, alts.id, destinations)
            net.connections.append(feed)
            net.output.feeds.append(feed.id)
            d.v2_subnetworks[feed.id] = child.id
        for syn in d.synthesizers:
            install_combiner(net, syn)
    d.v1_subnetworks.clear()


def _control_matrix(net):
    """Keep generated destination rows and feed columns out of host weights."""
    out = net.output
    if not out:
        return net
    return replace(
        net,
        output=None,
        clusters=[
            replace(c, nodes=[n for n in c.nodes if n.id not in out.destinations])
            for c in net.clusters
            if c.id != out.cluster_id
        ],
        connections=[c for c in net.connections if c.id not in out.feeds],
    )


def _combine(node, hosts, scores, globals_by_name, helper_code):
    """Run a v2 node on completed child vectors, once per destination."""
    binding = node.formula_binding or "multiply"
    if node.combiner == COMBINER_MULTIPLICATIVE:
        binding = "power"
    elif node.combiner == COMBINER_TRIVIAL:
        binding = "multiply"
    weights = _host_weights(globals_by_name, list(scores), formula_binding=binding)
    custom = (
        compile_combiner(node.combiner_expr, helper_code=helper_code)
        if node.combiner == COMBINER_CUSTOM
        else None
    )
    result = {}
    for alt in dict.fromkeys(a for vector in scores.values() for a in vector):
        raw = {name: vector.get(alt, 0.0) for name, vector in scores.items()}
        inputs = {
            h.name: bind_host_value(
                raw[h.name],
                weights[h.name],
                binding,
                inverted=h.is_inverted,
                invert_mode=node.formula_invert_mode or "normal",
            )
            for h in hosts
        }
        if custom:
            result[alt] = float(
                custom(
                    inputs,
                    raw,
                    weights,
                    inputs=inputs,
                    raw=raw,
                    weights=weights,
                    _ctx=dict(inputs),
                )
            )
        elif node.combiner == COMBINER_MULTIPLICATIVE:
            value = 1.0
            for term in inputs.values():
                value *= term
            result[alt] = value
        else:
            value = 0.0
            for term in inputs.values():
                value += term
            result[alt] = value
    if node.combiner == COMBINER_MULTIPLICATIVE:
        return _normalize(result)
    return _normalize_allowing_negative(result)


def synthesize_outputs(api, syn, vp_ids, include_networks, session):
    """Output feeds aggregate after each network resolves its view points."""
    d = api.decision
    selected = resolve_view_point_ids(syn, vp_ids)
    weights = resolve_view_point_weights(syn, vp_ids)
    order = api._combine_order(syn)
    vectors = {}
    packs = []
    tree = d.subnetwork_tree()
    for net, _, _ in reversed(tree):
        prepared = session.prepared_by_net.get(net.id)
        if prepared is None:
            # The output combiner owns inversion. Existing matrix nodes retain
            # their original interpreters, order and local comparison weights.
            prepared = prepare_network_synthesis(
                net=_control_matrix(net),
                view_point_ids=selected,
                local_priority=lambda key, vp, nid=net.id: api.local_priority(
                    key, vp, nid
                ),
                limit_method=syn.limit_method,
                network_interpreter=net.interpreter,
                helper_code=d.helper_code,
                use_structures=syn.use_structures,
                default_binding=syn.formula_binding,
                default_invert_mode=syn.formula_invert_mode,
            )
            session.prepared_by_net[net.id] = prepared
        if include_networks:
            packs.append(matrices_from_prepared(prepared, weights))
        if not net.output:
            vectors[net.id] = evaluate_alt_scores(prepared, weights, order)
            continue
        hosts, scores = [], {}
        for fid in net.output.feeds:
            conn = net.connection(fid)
            host = net.find_node(conn.source_node_id)[1]
            hosts.append(host)
            child = vectors[d.v2_subnetworks[fid]]
            dest = net.cluster(conn.dest_cluster_id)
            scores[host.name] = {
                dest.node(i).name: child[dest.node(i).name] for i in conn.dest_node_ids
            }
        node = net.find_node(net.output.combiners[syn.id])[1]
        vectors[net.id] = _combine(
            node,
            hosts,
            scores,
            evaluate_globals(prepared, weights, order),
            d.helper_code,
        )
    scores = vectors[d.root.id]
    return {
        "synthesizer_id": syn.id,
        "synthesizer_name": syn.name,
        "combine": syn.combine,
        "limit_method": syn.limit_method,
        "view_point_ids": selected,
        "view_point_weights": weights,
        "scores": scores,
        "ranks": _ranked_rows(scores),
        "networks": list(reversed(packs)),
        "warnings": [w for p in session.prepared_by_net.values() for w in p.warnings],
    }


def _restore_controls(d, tree, report):
    """Undo the generated topology using live nodes, never a saved source model."""
    for net, path, _ in tree:
        if not net.output:
            continue
        for syn in d.synthesizers:
            node = net.find_node(net.output.combiners[syn.id])[1]
            expected = {
                "multiplicative": COMBINER_MULTIPLICATIVE,
                "custom": COMBINER_CUSTOM,
            }.get(syn.formula_kind, COMBINER_TRIVIAL)
            if (
                node.combiner != expected
                or node.formula_invert_mode != syn.formula_invert_mode
                or (
                    expected == COMBINER_CUSTOM
                    and (
                        node.combiner_expr != _expression(syn.formula_expr)
                        or node.formula_binding != syn.formula_binding
                    )
                )
            ):
                report.append(
                    f"{' › '.join(path)} / {node.name}: restored the shared {syn.name} "
                    "formula. Local output edits may change the ranking."
                )
        for fid in net.output.feeds:
            d.v1_subnetworks[net.connection(fid).source_node_id] = d.v2_subnetworks[fid]
        projected = _control_matrix(net)
        net.clusters, net.connections = projected.clusters, projected.connections
        net.output = None


def _local_leaf(net, conn, host):
    """Move an ordinary source-to-alternatives comparison into a v1 leaf."""
    leaf = Network.new_root(host.name + " factors")
    alts = leaf.alternatives_cluster()
    source = Node(new_id("nd_"), "Assess " + host.name)
    leaf.clusters.append(Cluster(new_id("cl_"), "Assessment", nodes=[source]))
    original = net.alternatives_cluster()
    # Keep local option order and translate all payload keys, including pairwise.
    names = {n.id: new_id("nd_") for n in original.nodes}
    alts.nodes = [replace(n, id=names[n.id]) for n in original.nodes]
    leaf.connections.append(
        Connection(
            new_id("cn_"), source.id, alts.id, [names[i] for i in conn.dest_node_ids]
        )
    )
    old = net.comparison_key_node_cluster(host.id, original.id)
    new = leaf.comparison_key_node_cluster(source.id, alts.id)
    if old in net.comparison_methods:
        leaf.comparison_methods[new] = net.comparison_methods[old]
    if old in net.comparison_survey:
        settings = dict(net.comparison_survey[old])
        if settings.get("reference") in names:
            settings["reference"] = names[settings["reference"]]
        leaf.comparison_survey[new] = settings
    for vp, data in net.judgments.get(old, {}).items():
        if isinstance(data, list):
            mapped = [names[i] for i in data]
        else:
            mapped = {
                "|".join(names[i] for i in key.split("|")): value
                for key, value in data.items()
            }
        leaf.judgments.setdefault(new, {})[vp] = mapped
    return leaf


def _to_hosts(api, tree, report):
    d = api.decision
    for net, path, _ in tree:
        prefix = " › ".join(path)
        old_dests = {c.id: net.cluster_destinations(c.id) for c in net.clusters}
        feeds = [c for c in net.connections if c.id in d.v2_subnetworks]
        if not feeds:
            continue
        alts = net.alternatives_cluster()
        alt_ids = {n.id for n in alts.nodes}
        branches = {}
        # Feedback from an alternative cannot originate in a v1 control. Keep
        # those nodes as criteria so the outgoing branches retain their owner.
        if any(c.source_node_id in alt_ids for c in net.connections):
            feedback = _cluster(net, "Alternative feedback")
            feedback.nodes = [replace(n, id=new_id("nd_")) for n in alts.nodes]
            copies = {n.id: proxy for n, proxy in zip(alts.nodes, feedback.nodes)}
            for conn in net.connections:
                if conn.source_node_id not in copies:
                    continue
                source = copies[conn.source_node_id]
                old = net.comparison_key_node_cluster(
                    conn.source_node_id, conn.dest_cluster_id
                )
                conn.source_node_id = source.id
                new = net.comparison_key_node_cluster(source.id, conn.dest_cluster_id)
                for store in (
                    net.judgments,
                    net.comparison_methods,
                    net.comparison_survey,
                ):
                    if old in store:
                        store[new] = store.pop(old)
                report.append(
                    f"{prefix} / {conn.id}: {source.name} becomes a control criterion. "
                    "Feedback from the final alternative score is lost."
                )
        for conn in net.connections:
            source = net.find_node(conn.source_node_id)[1]
            dest = net.cluster(conn.dest_cluster_id)
            label = f"{prefix} / {source.name} → {dest.name} ({conn.id})"
            if conn.id in d.v2_subnetworks:
                child = d.network(d.v2_subnetworks[conn.id])
                report.append(
                    f"{label}: child {child.name} now supplies final alternative scores "
                    "after view point aggregation. Local priorities and ranks can change."
                )
                if dest.id != alts.id:
                    report.append(
                        f"{label}: retained the original local judgments or equal defaults "
                        "for this intermediate comparison. The child no longer weights these nodes."
                    )
                if (
                    net.comparison_key_node_cluster(source.id, dest.id) in net.judgments
                    and dest.id == alts.id
                ):
                    report.append(
                        f"{label}: removed inactive local judgments previously overridden by the feed."
                    )
            elif dest.id == alts.id:
                child = _local_leaf(net, conn, source)
                d.networks[child.id] = child
                report.append(
                    f"{label}: moved local judgments into a new leaf. Its priorities now "
                    "enter the host formula instead of the matrix."
                )
            else:
                continue
            branches.setdefault(source.id, []).append((conn, child, label))
        if not branches:
            raise ValueError(
                f"{prefix}: no non-alternative hosts for these subnetworks"
            )
        split_links = []
        for sid, entries in branches.items():
            source = net.find_node(sid)[1]
            if len(entries) == 1:
                d.v1_subnetworks[sid] = entries[0][1].id
                continue
            # Keep every branch. A destination-specific host separates otherwise
            # incompatible child roles without aliasing a network.
            split = _cluster(net, source.name + " branches")
            source_cluster = net.find_node(sid)[0]
            original_key = net.comparison_key_clusters(source_cluster.id)
            split_key = net.comparison_key_node_cluster(sid, split.id)
            prior = {
                vp: api.local_priority(original_key, vp, net.id)
                for vp in net.judgments.get(original_key, {})
            }
            for conn, child, label in entries:
                name = _unique(
                    f"{source.name} · {net.cluster(conn.dest_cluster_id).name}",
                    {n.name for c in net.clusters for n in c.nodes},
                )
                host = Node(new_id("nd_"), name, is_inverted=source.is_inverted)
                split.nodes.append(host)
                d.v1_subnetworks[host.id] = child.id
                for vp, local in prior.items():
                    net.comparison_methods[split_key] = "direct"
                    net.judgments.setdefault(split_key, {}).setdefault(vp, {})[
                        host.id
                    ] = local.get(conn.dest_cluster_id, 0.0)
                rule = (
                    "reuses relative cluster priorities where available and equal weights otherwise"
                    if prior
                    else "starts with equal weights"
                )
                report.append(
                    f"{label}: assigned to {name}. The new branch comparison {rule}. "
                    "Review the split before relying on the ranking."
                )
            split_links.append(
                Connection(new_id("cn_"), sid, split.id, [n.id for n in split.nodes])
            )
        net.connections.extend(split_links)
        net.connections = [
            c
            for c in net.connections
            if c.dest_cluster_id != alts.id and c.source_node_id not in alt_ids
        ]
        alts.nodes.clear()
        old_keys = set(net.judgments)
        api._cleanup_judgments(net)
        for key in sorted(old_keys - set(net.judgments)):
            if key.startswith("clusters:"):
                report.append(
                    f"{prefix} / {key}: removed obsolete cluster weights. Review host weights."
                )
        for cluster in net.clusters:
            key = net.comparison_key_clusters(cluster.id)
            if key in net.judgments and old_dests.get(
                cluster.id
            ) != net.cluster_destinations(cluster.id):
                net.judgments.pop(key)
                report.append(
                    f"{prefix} / {cluster.name}: changed destinations. Cluster weights "
                    "reset to equal defaults."
                )
    for net, path, _ in tree:
        for cluster in net.clusters:
            for node in cluster.nodes:
                if node.is_inverted:
                    effect = (
                        "inversion now applies once at the formula"
                        if node.id in d.v1_subnetworks
                        else "matrix inversion is inactive in v1"
                    )
                    report.append(
                        f"{' › '.join(path)} / {node.name}: {effect}. Priorities may change."
                    )
    for syn in d.synthesizers:
        if syn.formula_kind != "none":
            report.append(
                f"{syn.name}: previously inactive v1 formula reset to additive. "
                "Review how the new hosts combine."
            )
            syn.formula_kind = "none"
            syn.formula_expr = ""


def _align_leaves(api, alternatives, report):
    """Intermediate v2 destinations are not necessarily decision alternatives."""
    expected = [a.name for a in alternatives]
    for nid in api.v1_leaf_network_ids():
        leaf = api.decision.network(nid)
        alts = leaf.alternatives_cluster()
        if [n.name for n in alts.nodes] == expected:
            continue
        by_name = {n.name: n for n in alts.nodes}
        extras = [n for n in alts.nodes if n.name not in expected]
        if extras:
            # Keep intermediate comparisons intact by reclassifying the old
            # destination cluster and adding fresh final alternatives.
            alts.name = _unique("Intermediate results", {c.name for c in leaf.clusters})
            alts = _cluster(leaf, "Alternatives")
            by_name = {}
        for c in leaf.clusters:
            if c is not alts:
                for n in c.nodes:
                    if n.name in expected:
                        old = n.name
                        n.name = _unique(
                            old + " (intermediate)",
                            {i.name for k in leaf.clusters for i in k.nodes},
                        )
                        report.append(
                            f"{leaf.name} / {old}: renamed to {n.name} to keep names unique. "
                            "Review expressions that reference this node."
                        )
        alts.nodes = [
            by_name.get(a.name) or Node(new_id("nd_"), a.name, a.description)
            for a in alternatives
        ]
        report.append(
            f"{leaf.name} ({nid}): aligned leaf alternatives to {', '.join(expected)}. "
            "Unmatched alternatives need comparisons and may receive zero priority."
        )


def convert(source: DecisionAPI, mode: str) -> Conversion:
    from smanp.library import DecisionAPI

    if mode not in ("v1", "v2") or mode == source.decision.subnetwork_mode:
        raise ValueError("Choose the other subnetwork mode.")
    source.require_approved()
    api = DecisionAPI(deepcopy(source.decision))
    api.review = source.review
    api.approvals = source.approvals
    d = api.decision
    native_reverse = mode == "v1" and not d.root.output and bool(d.v2_subnetworks)
    original_alts = list(
        d.network(api.alternatives_network_id()).alternatives_cluster().nodes
    )
    tree = d.subnetwork_tree()
    report = []
    if mode == "v2":
        d.v2_subnetworks.clear()
        _to_connections(d, tree)
    else:
        d.v1_subnetworks.clear()
        if d.root.output:
            _restore_controls(d, tree, report)
        elif d.v2_subnetworks:
            _to_hosts(api, tree, report)
        d.v2_subnetworks.clear()
    d.subnetwork_mode = mode
    if native_reverse and original_alts:
        _align_leaves(api, original_alts, report)
    d.subnetwork_tree()
    if original_alts and d.active_subnet_index():
        # Setup uses root alternatives in v2 and a canonical leaf in v1.
        canonical = d.network(api.alternatives_network_id()).alternatives_cluster()
        for old in original_alts:
            new = canonical.node_by_name(old.name)
            if new is None:
                continue
            for ref in [*d.attachments, *d.documents]:
                if ref.owner == f"alt:{old.id}":
                    ref.owner = f"alt:{new.id}"
            new.attachment_ids = list(
                dict.fromkeys(new.attachment_ids + old.attachment_ids)
            )
    api.require_approved(review=api.review)
    api._touch_model()
    return Conversion(api, report)
