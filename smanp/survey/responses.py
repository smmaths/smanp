"""Import participant survey responses into a model.

A response file (``smanp-response``) carries the participant's self-declared
name and viewpoint name plus ``answers``: ``{comparison_key: payload}`` where
each payload is the comparison method's own payload. Import therefore reduces
to ``set_judgment``; it validates every answer first so a bad file changes
nothing.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from smanp.methods import registry
from smanp.model.decision import ViewPoint
from smanp.model.ids import new_id
from smanp.survey.spec import FORMAT_VERSION, RESPONSE_FORMAT, structure_fingerprint

if TYPE_CHECKING:
    from smanp.library import DecisionAPI

CONFLICT_MODES = ("error", "rename", "replace")


class ResponseError(ValueError):
    """A response file cannot be imported."""


@dataclass
class ImportResult:
    source: str
    participant_name: str
    view_point_id: str
    view_point_name: str
    imported: list[str] = field(default_factory=list)
    unanswered: list[str] = field(default_factory=list)  # askable keys with no answer
    replaced: bool = False
    dry_run: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "participant_name": self.participant_name,
            "view_point_id": self.view_point_id,
            "view_point_name": self.view_point_name,
            "imported": len(self.imported),
            "unanswered": len(self.unanswered),
            "replaced": self.replaced,
            "dry_run": self.dry_run,
        }


def load_response(path: str | Path) -> dict[str, Any]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ResponseError(f"Cannot read response {path}: {exc}") from exc
    return check_response_shape(data)


def check_response_shape(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict) or data.get("format") != RESPONSE_FORMAT:
        raise ResponseError(f"Not a {RESPONSE_FORMAT} file")
    if int(data.get("version", 0)) != FORMAT_VERSION:
        raise ResponseError(f"Unsupported response version: {data.get('version')}")
    if not isinstance(data.get("answers"), dict):
        raise ResponseError("Response has no 'answers' object")
    participant = data.get("participant")
    if not isinstance(participant, dict):
        raise ResponseError("Response has no 'participant' object")
    return data


def participant_names(response: dict[str, Any]) -> tuple[str, str]:
    """(name, viewpoint name). The viewpoint name falls back to the name."""
    participant = response["participant"]
    name = str(participant.get("name") or "").strip()
    viewpoint = str(participant.get("viewpoint") or "").strip() or name
    if not viewpoint:
        raise ResponseError("Response has no participant name or viewpoint name")
    return name or viewpoint, viewpoint


def _all_finite(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return math.isfinite(float(value))
    if isinstance(value, dict):
        return all(_all_finite(v) for v in value.values() if not isinstance(v, str))
    if isinstance(value, list):
        return all(_all_finite(v) for v in value if not isinstance(v, str))
    return True


PAIRWISE_METHODS = ("pairwise", "simplified")


def pairs_connect_options(payload: dict[str, Any], option_ids: list[str]) -> bool:
    """True if the answered pairs link every option into one group.

    A set of pairs that does not (e.g. ``a|b`` and ``c|d`` only) says nothing about how
    the groups compare, so its priorities would be meaningless.
    """
    parent = {oid: oid for oid in option_ids}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for key in payload:
        a, b = str(key).split("|", 1)
        parent[find(a)] = find(b)
    return len({find(o) for o in option_ids}) == 1


def _validate_answer(api: DecisionAPI, key: str, payload: Any, network_id: str | None) -> None:
    net = api.decision.network(network_id)
    try:
        options = api.comparison_options(network_id, key)
    except KeyError as exc:
        raise ResponseError(f"Unknown comparison: {key}") from exc
    method_id = net.comparison_methods.get(key, "pairwise")
    method = registry.get(method_id)
    if not isinstance(payload, (dict, list)):
        raise ResponseError(f"{key}: answer must be an object or list")
    if not _all_finite(payload):
        raise ResponseError(f"{key}: answer contains a non-finite number")
    try:
        method.validate(payload, options)
        if method_id == "pairwise" and any(float(v) <= 0 for v in payload.values()):
            raise ValueError("pairwise ratios must be positive")
        if method_id in PAIRWISE_METHODS and not pairs_connect_options(payload, options):
            raise ValueError(
                "the compared pairs must connect every option (a spanning set of "
                f"at least {len(options) - 1} comparisons)"
            )
        if method_id == "direct" and any(float(v) < 0 for v in payload.values()):
            raise ValueError("direct scores must not be negative")
        # Dry-run the maths so e.g. an unknown rating word fails now, not later.
        method.local_priority(
            payload,
            options,
            prefer=api.decision.prefer,
            strongly_prefer=api.decision.strongly_prefer,
            rating_scale=api._rating_scale_map(),
        )
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ResponseError(f"{key}: {exc}") from exc


def _unique_name(api: DecisionAPI, name: str) -> str:
    taken = {vp.name for vp in api.decision.view_points}
    if name not in taken:
        return name
    n = 2
    while f"{name} ({n})" in taken:
        n += 1
    return f"{name} ({n})"


def import_response(
    api: DecisionAPI,
    response: dict[str, Any],
    *,
    source: str = "",
    on_conflict: str = "error",
    force: bool = False,
    dry_run: bool = False,
    network_id: str | None = None,
) -> ImportResult:
    """Validate ``response`` and write it as a viewpoint's judgments.

    ``on_conflict`` decides what happens when the viewpoint name already
    exists: ``error`` (default), ``rename`` (append " (2)"), or ``replace``
    (clear that viewpoint's judgments, then import).
    """
    if on_conflict not in CONFLICT_MODES:
        raise ValueError(f"on_conflict must be one of {CONFLICT_MODES}")
    response = check_response_shape(response)
    net = api.decision.network(network_id)

    expected = structure_fingerprint(api, network_id)
    declared = str(response.get("fingerprint") or response.get("model", {}).get("fingerprint") or "")
    if declared != expected and not force:
        raise ResponseError(
            "This response was made for a different version of the model "
            f"(fingerprint {declared or 'missing'} vs {expected}). "
            "Re-export the questionnaire, or pass force=True to import answers that still fit."
        )

    name, vp_name = participant_names(response)
    answers: dict[str, Any] = response["answers"]
    for key, payload in answers.items():
        _validate_answer(api, key, payload, network_id)

    existing = api.decision.view_point_by_name(vp_name)
    replaced = False
    if existing is not None:
        if on_conflict == "error":
            raise ResponseError(
                f"A viewpoint named '{vp_name}' already exists "
                "(use on_conflict='rename' or 'replace')"
            )
        if on_conflict == "rename":
            vp_name = _unique_name(api, vp_name)
            existing = None
        else:
            replaced = True

    description = f"Questionnaire response from {name}"
    submitted = response.get("submitted_at")
    if submitted:
        description += f" ({submitted})"

    askable = [
        c["key"]
        for c in net.list_comparisons()
        if len(api.comparison_options(network_id, c["key"])) >= 2
        and net.comparison_survey.get(c["key"], {}).get("ask") is not False
    ]
    unanswered = [k for k in askable if k not in answers]

    result = ImportResult(
        source=source,
        participant_name=name,
        view_point_id=existing.id if existing else "",
        view_point_name=vp_name,
        imported=list(answers),
        unanswered=unanswered,
        replaced=replaced,
        dry_run=dry_run,
    )
    if dry_run:
        return result

    if existing is not None:
        vp = existing
        for by_vp in net.judgments.values():
            by_vp.pop(vp.id, None)
        vp.description = description
    else:
        vp = ViewPoint(id=new_id("vp_"), name=vp_name, description=description)
        api.decision.view_points.append(vp)
    result.view_point_id = vp.id
    for key, payload in answers.items():
        api.set_judgment(key, vp.id, payload, network_id=network_id)
    api._touch_model()
    return result
