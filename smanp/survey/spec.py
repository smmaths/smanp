"""Build a renderer-neutral participant survey from the active model tree.

A survey is a list of *items*, one per local-priority comparison. Each item
carries wording (a derived default the model can override per comparison), the
options being compared, and an ``input`` descriptor made of a few primitives
(see :meth:`smanp.methods.base.JudgmentMethod.elicitation`). Renderers (HTML
today; spreadsheet or form renderers later) only need to understand those
primitives. A participant's answers are the methods' own payloads, so
importing a response is ``set_judgment`` per key.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import TYPE_CHECKING, Any

from smanp.model.decision import utc_now_iso
from smanp.model.network import ALTERNATIVES_CLUSTER, Network

if TYPE_CHECKING:
    from smanp.library import DecisionAPI

SURVEY_FORMAT = "smanp-survey"
RESPONSE_FORMAT = "smanp-response"
FORMAT_VERSION = 1

DEFAULT_INTRO = (
    "Thank you for taking part. This questionnaire collects your judgments for "
    "the decision model \u201c{model}\u201d. It runs entirely in your browser: "
    "nothing is sent anywhere. When you finish, save your response file and "
    "send it back to the person who shared this questionnaire."
)

# Keys a model may override per comparison via ``Network.comparison_survey``.
OVERRIDE_TEXT_KEYS = ("prompt", "instructions", "help", "pair_question")

# Pairwise-type questions: show every pair, or start with a spanning set.
PAIR_MODE_FULL = "full"
PAIR_MODE_SPANNING_FIRST = "spanning_first"
PAIR_MODES = (PAIR_MODE_FULL, PAIR_MODE_SPANNING_FIRST)
# With more options than this, default to a spanning set first (n-1 pairs, not n(n-1)/2).
SPANNING_THRESHOLD = 4

_PLACEHOLDER = re.compile(r"\{(source|dest|cluster|model)\}")


class SurveyUnsupportedError(ValueError):
    """The model uses features the participant survey does not handle yet."""


def _fill(text: str, values: dict[str, str]) -> str:
    """Substitute ``{source}``, ``{dest}``, ``{cluster}``, ``{model}`` only."""
    return _PLACEHOLDER.sub(lambda m: values.get(m.group(1), m.group(0)), text)


def _network_fingerprint(api: DecisionAPI, network_id: str | None = None) -> str:
    """Hash of every comparison's key, method and option ids.

    A response is only importable into a model with the same fingerprint:
    adding an alternative or changing a method changes the payload shape.
    Wording, ``ask`` flags and names are deliberately excluded.
    """
    net = api.decision.network(network_id)
    rows = []
    for comp in net.list_comparisons():
        row = [
            comp["key"],
            comp["method"],
            list(api.comparison_options(network_id, comp["key"])),
        ]
        if ":" in str(comp["method"]):
            qualified = api.catalog.qualified(comp["method"])
            package = qualified.split(":", 1)[0]
            try:
                release = api.catalog.release(package)
                row.extend([release.digest, api._plugin_data_version(qualified)])
            except KeyError:
                row.extend(["missing", 1])
        if comp["key"] in net.comparison_settings:
            row.append(net.comparison_settings[comp["key"]])
        rows.append(row)
    rows.sort(key=lambda r: r[0])
    blob = json.dumps(rows, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def _option_records(
    net: Network, comp: dict[str, Any], option_ids: list[str]
) -> list[dict[str, str]]:
    records: list[dict[str, str]] = []
    for oid in option_ids:
        if comp["kind"] == "clusters":
            cluster = net.cluster(oid)
            records.append({"id": oid, "name": cluster.name, "description": ""})
        else:
            _, node = net.find_node(oid)
            records.append(
                {"id": oid, "name": node.name, "description": node.description}
            )
    return records


def default_prompt(net: Network, comp: dict[str, Any]) -> str:
    """Derived wording for a comparison; overridable per comparison."""
    if comp["kind"] == "clusters":
        return "With respect to the \u201c{source}\u201d group, how important is each group?"
    dest = net.cluster(comp["dest_cluster_id"])
    if dest.name == ALTERNATIVES_CLUSTER:
        return "With respect to \u201c{source}\u201d, how do the alternatives compare?"
    return "With respect to \u201c{source}\u201d, how important is each element of \u201c{dest}\u201d?"


def resolve_reference(option_records: list[dict[str, str]], value: str) -> str | None:
    """Option id for ``value`` (an id or a unique name), or None if not found."""
    for rec in option_records:
        if rec["id"] == value:
            return rec["id"]
    matches = [rec["id"] for rec in option_records if rec["name"] == value]
    return matches[0] if len(matches) == 1 else None


def _default_pair_question(net: Network, comp: dict[str, Any]) -> str:
    if comp["kind"] == "node_cluster":
        dest = net.cluster(comp["dest_cluster_id"])
        if dest.name == ALTERNATIVES_CLUSTER:
            return "Which is better, and by how much?"
    return "Which is more important, and by how much?"


def _ordered_comparisons(net: Network) -> list[dict[str, Any]]:
    """Cluster order: each cluster's weight comparison, then its nodes' comparisons."""
    cluster_comps: dict[str, dict[str, Any]] = {}
    by_source: dict[str, list[dict[str, Any]]] = {}
    for comp in net.list_comparisons():
        if comp["kind"] == "clusters":
            cluster_comps[comp["source_cluster_id"]] = comp
        else:
            by_source.setdefault(comp["source_node_id"], []).append(comp)
    out: list[dict[str, Any]] = []
    for cluster in net.clusters:
        if cluster.id in cluster_comps:
            out.append(cluster_comps.pop(cluster.id))
        for node in cluster.nodes:
            out.extend(by_source.pop(node.id, []))
    out.extend(cluster_comps.values())  # defensive: orphaned sources
    for group in by_source.values():
        out.extend(group)
    return out


def survey_scope(api, network_id=None):
    tree = api.decision.subnetwork_tree()
    selected = [
        entry for entry in tree if network_id is None or entry[0].id == network_id
    ]
    if not selected:
        raise ValueError(f"Unknown or inactive network: {network_id}")
    return selected, len(tree) > 1


def structure_fingerprint(api: DecisionAPI, network_id: str | None = None) -> str:
    scope, multi = survey_scope(api, network_id)
    if not multi:
        return _network_fingerprint(api, network_id)
    d = api.decision
    rows = sorted((net.id, _network_fingerprint(api, net.id)) for net, _, _ in scope)
    data = [d.subnetwork_mode, d.active_subnet_index(), rows]
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:16]


def build_survey(
    api: DecisionAPI, *, title=None, intro=None, network_id=None
) -> dict[str, Any]:
    api.require_approved()
    scope, multi = survey_scope(api, network_id)
    name = api.decision.name
    model = {
        "name": name,
        "root_id": api.decision.root.id,
        "network_id": network_id if multi else scope[0][0].id,
        "fingerprint": structure_fingerprint(api, network_id),
    }
    result = {
        "format": SURVEY_FORMAT,
        "version": 2 if multi else FORMAT_VERSION,
        "title": title or f"{name} — questionnaire",
        "intro": _fill(intro if intro is not None else DEFAULT_INTRO, {"model": name}),
        "generated_at": utc_now_iso(),
        "model": model,
        "items": [],
        "skipped": [],
    }
    if multi:
        model["network_ids"] = [net.id for net, _, _ in scope]
        result["networks"] = [
            {"id": net.id, "label": path[-1], "path": path} for net, path, _ in scope
        ]
    for net, _, inverted in scope:
        items, skipped = _network_questions(api, net, inverted)
        if multi:
            for row in items + skipped:
                row["network_id"] = net.id
        result["items"].extend(items)
        result["skipped"].extend(skipped)
    return result


_INVERTED = {
    "pairwise": "Choose which has more and how strongly. The middle circle means equal amounts.",
    "simplified": "Choose which has more, moderately or strongly. Use the middle for equal amounts.",
    "direct": "Enter larger numbers for greater amounts. Only the ratios matter.",
    "ratings": "Choose a higher rating for a greater amount.",
    "ranking": "Arrange from greatest amount to least, then confirm.",
    "ranking-ties": "Use level 1 for the greatest amount, 2 for the next, and so on. Ties are allowed.",
}


def _network_questions(api, net, inverted):
    decision = api.decision
    network_id = net.id
    rating_scale = api._rating_scale_map()

    items: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []

    for comp in _ordered_comparisons(net):
        key = comp["key"]
        if (
            decision.subnetwork_mode == "v2"
            and comp.get("connection_id") in decision.v2_subnetworks
        ):
            skipped.append(
                {
                    "key": key,
                    "label": comp["label"],
                    "reason": "Priorities supplied by a subnetwork",
                }
            )
            continue
        override = net.comparison_survey.get(key, {})
        option_ids = api.comparison_options(network_id, key)
        if override.get("ask") is False:
            skipped.append(
                {"key": key, "label": comp["label"], "reason": "excluded by model"}
            )
            continue
        if len(option_ids) < 2:
            skipped.append(
                {"key": key, "label": comp["label"], "reason": "single option"}
            )
            continue
        method = api.catalog.method(comp["method"])
        descriptor = method.elicitation(
            prefer=decision.prefer,
            strongly_prefer=decision.strongly_prefer,
            rating_scale=rating_scale,
        )
        if descriptor is None:
            skipped.append(
                {
                    "key": key,
                    "label": comp["label"],
                    "reason": f"method '{method.id}' has no participant input",
                }
            )
            continue
        if descriptor.get("type") == "module":
            package = api.catalog.qualified(method.id).split(":", 1)[0]
            files = api.catalog.files(package)
            source = None
            for name, data in files.items():
                if name.endswith("survey.js") or name.endswith("/survey.js"):
                    source = data.decode("utf-8")
                    break
            if not source:
                skipped.append(
                    {
                        "key": key,
                        "label": comp["label"],
                        "reason": f"method '{method.id}' has no survey module",
                    }
                )
                continue
            descriptor = dict(descriptor)
            descriptor["module_source"] = source

        if comp["kind"] == "node_cluster":
            source_cluster, source_node = net.find_node(comp["source_node_id"])
            source_name, source_description = source_node.name, source_node.description
            group_name = source_cluster.name
            dest_name = net.cluster(comp["dest_cluster_id"]).name
        else:
            source_name = net.cluster(comp["source_cluster_id"]).name
            source_description = ""
            group_name = source_name
            dest_name = ""
        values = {
            "source": source_name,
            "dest": dest_name,
            "cluster": dest_name,
            "model": decision.name,
        }

        instructions = descriptor.get("instructions", "")
        negative = inverted
        if comp["kind"] == "node_cluster" and decision.subnetwork_mode == "v2":
            negative ^= source_node.is_inverted
        if negative:
            instructions = _INVERTED.get(method.id, instructions)
        input_spec = {k: v for k, v in descriptor.items() if k != "instructions"}
        option_records = _option_records(net, comp, option_ids)
        if input_spec["type"] == "pairwise":
            pair_question = override.get("pair_question") or (
                "Which has more of this, and by how much?"
                if negative
                else _default_pair_question(net, comp)
            )
            input_spec["pair_question"] = _fill(pair_question, values)
            default_mode = (
                PAIR_MODE_SPANNING_FIRST
                if len(option_ids) > SPANNING_THRESHOLD
                else PAIR_MODE_FULL
            )
            mode = override.get("pair_mode") or default_mode
            if mode not in PAIR_MODES:
                mode = default_mode
            input_spec["pair_mode"] = mode
            if mode == PAIR_MODE_SPANNING_FIRST:
                # Star around a reference option: n-1 pairs, and no two options are
                # more than two comparisons apart, so errors accumulate less than in a chain.
                ref = resolve_reference(
                    option_records, str(override.get("reference") or "")
                )
                input_spec["reference"] = ref or option_ids[0]

        items.append(
            {
                "key": key,
                **(
                    {
                        "note": "A higher score means more of this factor and counts against the alternative."
                    }
                    if negative
                    else {}
                ),
                "kind": comp["kind"],
                "method": method.id,
                "section": source_name,
                # Where the item sits in the model, for renderers that offer navigation:
                # the source's cluster, and the destination cluster (empty for cluster weights).
                "group": group_name,
                "dest": dest_name,
                "prompt": _fill(
                    override.get("prompt")
                    or (
                        "With respect to “{source}”, how much does each item have?"
                        if negative
                        else default_prompt(net, comp)
                    ),
                    values,
                ),
                "instructions": _fill(
                    override.get("instructions") or instructions, values
                ),
                "help": _fill(override.get("help") or source_description, values),
                "options": option_records,
                "input": input_spec,
            }
        )

    return items, skipped
