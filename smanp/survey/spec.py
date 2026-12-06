"""Build a renderer-neutral participant survey from a plain (single-network) model.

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

from smanp.methods import registry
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


def structure_fingerprint(api: DecisionAPI, network_id: str | None = None) -> str:
    """Hash of every comparison's key, method and option ids.

    A response is only importable into a model with the same fingerprint:
    adding an alternative or changing a method changes the payload shape.
    Wording, ``ask`` flags and names are deliberately excluded.
    """
    net = api.decision.network(network_id)
    rows = []
    for comp in net.list_comparisons():
        rows.append(
            [
                comp["key"],
                comp["method"],
                list(api.comparison_options(network_id, comp["key"])),
            ]
        )
    rows.sort(key=lambda r: r[0])
    blob = json.dumps(rows, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def _option_records(net: Network, comp: dict[str, Any], option_ids: list[str]) -> list[dict[str, str]]:
    records: list[dict[str, str]] = []
    for oid in option_ids:
        if comp["kind"] == "clusters":
            cluster = net.cluster(oid)
            records.append({"id": oid, "name": cluster.name, "description": ""})
        else:
            _, node = net.find_node(oid)
            records.append({"id": oid, "name": node.name, "description": node.description})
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


def build_survey(
    api: DecisionAPI,
    *,
    title: str | None = None,
    intro: str | None = None,
    network_id: str | None = None,
) -> dict[str, Any]:
    """Return the survey spec (JSON-serialisable) for ``network_id`` (default root)."""
    decision = api.decision
    if api.has_any_subnetworks():
        raise SurveyUnsupportedError(
            "Participant surveys do not support models with subnetworks yet."
        )
    net = decision.network(network_id)
    rating_scale = api._rating_scale_map()

    items: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []

    for comp in _ordered_comparisons(net):
        key = comp["key"]
        override = net.comparison_survey.get(key, {})
        option_ids = api.comparison_options(network_id, key)
        if override.get("ask") is False:
            skipped.append({"key": key, "label": comp["label"], "reason": "excluded by model"})
            continue
        if len(option_ids) < 2:
            skipped.append({"key": key, "label": comp["label"], "reason": "single option"})
            continue
        method = registry.get(comp["method"])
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
        input_spec = {k: v for k, v in descriptor.items() if k != "instructions"}
        option_records = _option_records(net, comp, option_ids)
        if input_spec["type"] == "pairwise":
            pair_question = override.get("pair_question") or _default_pair_question(net, comp)
            input_spec["pair_question"] = _fill(pair_question, values)
            default_mode = (
                PAIR_MODE_SPANNING_FIRST if len(option_ids) > SPANNING_THRESHOLD else PAIR_MODE_FULL
            )
            mode = override.get("pair_mode") or default_mode
            if mode not in PAIR_MODES:
                mode = default_mode
            input_spec["pair_mode"] = mode
            if mode == PAIR_MODE_SPANNING_FIRST:
                # Star around a reference option: n-1 pairs, and no two options are
                # more than two comparisons apart, so errors accumulate less than in a chain.
                ref = resolve_reference(option_records, str(override.get("reference") or ""))
                input_spec["reference"] = ref or option_ids[0]

        items.append(
            {
                "key": key,
                "kind": comp["kind"],
                "method": method.id,
                "section": source_name,
                # Where the item sits in the model, for renderers that offer navigation:
                # the source's cluster, and the destination cluster (empty for cluster weights).
                "group": group_name,
                "dest": dest_name,
                "prompt": _fill(override.get("prompt") or default_prompt(net, comp), values),
                "instructions": _fill(override.get("instructions") or instructions, values),
                "help": _fill(override.get("help") or source_description, values),
                "options": option_records,
                "input": input_spec,
            }
        )

    model_name = decision.name
    return {
        "format": SURVEY_FORMAT,
        "version": FORMAT_VERSION,
        "title": title or f"{model_name} \u2014 questionnaire",
        "intro": _fill(intro if intro is not None else DEFAULT_INTRO, {"model": model_name}),
        "generated_at": utc_now_iso(),
        "model": {
            "name": model_name,
            "root_id": decision.root.id,
            "network_id": net.id,
            "fingerprint": structure_fingerprint(api, network_id),
        },
        "items": items,
        "skipped": skipped,
    }
