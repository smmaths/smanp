"""Import participant survey responses into a model.

Single-network responses use flat comparison keys. Version 2 groups answers
by network. Validate the whole response before replacing any judgments.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from smanp.catalog import LocalMethod
from smanp.plugin import CalculationError, JudgmentConflict, Incomplete, Invalid, calculate
from smanp.model.decision import ViewPoint
from smanp.model.ids import new_id
from smanp.survey.spec import RESPONSE_FORMAT, build_survey

if TYPE_CHECKING:
    from smanp.library import DecisionAPI

CONFLICT_MODES = ("error", "rename", "replace")


class ResponseError(ValueError):
    """A response file cannot be imported."""


class NameConflict(ResponseError):
    """An existing view point requires a conflict choice."""


class ModelChanged(ResponseError):
    """The survey fingerprint differs from the current model."""


@dataclass
class ImportResult:
    source: str
    participant_name: str
    view_point_id: str
    view_point_name: str
    imported: list[str] = field(default_factory=list)
    unanswered: list[str] = field(default_factory=list)  # askable keys with no answer
    networks: dict[str, dict[str, int]] = field(default_factory=dict)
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
            "networks": self.networks,
            "replaced": self.replaced,
            "dry_run": self.dry_run,
        }


def parse_response(text: str) -> dict[str, Any]:
    try:
        return check_response_shape(json.loads(text))
    except (ValueError, RecursionError) as exc:
        raise ResponseError(f"Cannot parse response: {exc}") from exc


def load_response(path: str | Path) -> dict[str, Any]:
    try:
        return parse_response(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError) as exc:
        raise ResponseError(f"Cannot read response {path}: {exc}") from exc


def check_response_shape(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict) or data.get("format") != RESPONSE_FORMAT:
        raise ResponseError(f"Not a {RESPONSE_FORMAT} file")
    if data.get("version") not in (1, 2):
        raise ResponseError(f"Unsupported response version: {data.get('version')}")
    if not isinstance(data.get("answers"), dict):
        raise ResponseError("Response has no 'answers' object")
    if not isinstance(data.get("model", {}), dict):
        raise ResponseError("Invalid model metadata")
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


def _all_finite(value: Any, *, allow_bool=False) -> bool:
    if isinstance(value, bool):
        return allow_bool
    if isinstance(value, (int, float)):
        return math.isfinite(float(value))
    if isinstance(value, dict):
        return all(_all_finite(v, allow_bool=allow_bool) for v in value.values() if not isinstance(v, str))
    if isinstance(value, list):
        return all(_all_finite(v, allow_bool=allow_bool) for v in value if not isinstance(v, str))
    return True


PAIRWISE_METHODS = ("pairwise", "simplified")


def _require_plugin_pairwise(method_id, qualified, payload, options) -> None:
    pairwise = method_id in PAIRWISE_METHODS or qualified.endswith(":pairwise") or qualified.endswith(":simplified")
    if not pairwise:
        return
    if not isinstance(payload, dict) or not pairs_connect_options(payload, options):
        raise ValueError(
            "the compared pairs must connect every option (a spanning set of "
            f"at least {len(options) - 1} comparisons)"
        )
    if method_id == "pairwise" or qualified.endswith(":pairwise"):
        if any(float(value) <= 0 for value in payload.values()):
            raise ValueError("pairwise ratios must be positive")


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


def _validate_answer(
    api: DecisionAPI, key: str, payload: Any, network_id: str | None
) -> None:
    net = api.decision.network(network_id)
    try:
        options = api.comparison_options(network_id, key)
    except KeyError as exc:
        raise ResponseError(f"Unknown comparison: {key}") from exc
    method_id = net.comparison_methods.get(key, "pairwise")
    method = api.catalog.method(method_id)
    if api.catalog.qualified(method_id) == "examples.ai-markdown:markdown":
        if not isinstance(payload, dict) or set(payload) != {"markdown"} or not isinstance(payload["markdown"], str) or not payload["markdown"].strip():
            raise ResponseError("Markdown survey responses must contain only participant text")
    if not isinstance(payload, (dict, list)):
        raise ResponseError(f"{key}: answer must be an object or list")
    if not _all_finite(payload, allow_bool=":" in method_id):
        raise ResponseError(f"{key}: answer contains a non-finite number")
    try:
        if isinstance(method, LocalMethod):
            ctx = api._comparison(net, key, "survey", options)

            try:
                result = calculate(
                    method.plugin,
                    payload,
                    ctx,
                    settings=api._plugin_settings(method, net, key),
                    capability_id=method.id,
                )
            except JudgmentConflict:
                method.plugin.payload.parse(payload, tuple(options))
                _require_plugin_pairwise(method_id, method.id, payload, options)
                return
            if result.status != "ready":
                raise ValueError("answer is incomplete")
            _require_plugin_pairwise(method_id, method.id, payload, options)
            return
        method.validate(payload, options)
        if method_id in ("ratings", "direct", "ranking-ties") and set(payload) - set(
            options
        ):
            raise ValueError("answer contains IDs outside the current options")
        if method_id == "ranking" and len(payload) != len(options):
            raise ValueError("each option must appear exactly once")
        if method_id in (*PAIRWISE_METHODS, "direct", "ranking-ties"):
            if any(not math.isfinite(float(v)) for v in payload.values()):
                raise ValueError("scores must be finite")
        if method_id == "simplified" and any(
            v not in (-2, -1, 0, 1, 2) for v in payload.values()
        ):
            raise ValueError("invalid simplified comparison")
        if method_id == "ranking-ties" and any(
            not 1 <= float(v) <= len(options) or not float(v).is_integer()
            for v in payload.values()
        ):
            raise ValueError("invalid ranking level")
        if method_id == "direct" and not any(float(v) > 0 for v in payload.values()):
            raise ValueError("at least one score must be positive")
        if method_id == "pairwise" and any(float(v) <= 0 for v in payload.values()):
            raise ValueError("pairwise ratios must be positive")
        if method_id in PAIRWISE_METHODS and not pairs_connect_options(
            payload, options
        ):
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
    except (CalculationError, Invalid, Incomplete, ValueError, KeyError, TypeError, AttributeError) as exc:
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
    api.require_approved()
    if on_conflict not in CONFLICT_MODES:
        raise ValueError(f"on_conflict must be one of {CONFLICT_MODES}")
    response = check_response_shape(response)
    model = response.get("model", {})
    version = response["version"]
    selected = model.get("network_id")
    if network_id is not None and "network_id" in model and network_id != selected:
        raise ResponseError("Requested network differs from the recorded survey scope")
    if selected is not None and (not isinstance(selected, str) or not selected):
        raise ResponseError("Invalid network ID")
    selected = selected or network_id
    if version == 1:
        selected = selected or api.decision.root.id
    try:
        spec = build_survey(api, network_id=selected)
    except (ValueError, KeyError) as exc:
        raise ResponseError(str(exc)) from exc
    expected = spec["model"]["fingerprint"]
    declared = response.get("fingerprint") or model.get("fingerprint")
    if declared != expected and not force:
        raise ModelChanged(
            "This response was made for a different version of the model."
        )

    name, vp_name = participant_names(response)
    scope = spec["model"].get("network_ids", [spec["model"]["network_id"]])
    if version == 2 and "network_ids" in model:
        recorded = model["network_ids"]
        if (
            not isinstance(recorded, list)
            or not recorded
            or any(nid not in scope for nid in recorded)
            or len(set(recorded)) != len(recorded)
        ):
            raise ResponseError("Unknown network or invalid survey scope")
        scope = [nid for nid in scope if nid in recorded]
    groups = response["answers"] if version == 2 else {selected: response["answers"]}
    for nid, answers in groups.items():
        if nid not in scope or not isinstance(answers, dict):
            raise ResponseError(f"Unknown network or invalid answers: {nid}")

    result = ImportResult(source, name, "", vp_name, dry_run=dry_run)
    labels = {n["id"]: " › ".join(n["path"]) for n in spec.get("networks", [])}
    for nid in scope:
        answers = groups.get(nid, {})
        askable = [i["key"] for i in spec["items"] if i.get("network_id", nid) == nid]
        for key, payload in answers.items():
            try:
                if key not in askable:
                    raise ResponseError(f"Unknown or skipped comparison: {key}")
                _validate_answer(api, key, payload, nid)
            except (
                ValueError,
                KeyError,
                TypeError,
                ArithmeticError,
                IndexError,
            ) as exc:
                raise ResponseError(f"{labels.get(nid, nid)}: {exc}") from exc
        missing = [key for key in askable if key not in answers]
        result.imported.extend(answers)
        result.unanswered.extend(missing)
        result.networks[nid] = {"answered": len(answers), "unanswered": len(missing)}

    existing = api.decision.view_point_by_name(vp_name)
    if existing is not None:
        if on_conflict == "error":
            raise NameConflict(f"A view point named '{vp_name}' already exists.")
        if on_conflict == "rename":
            result.view_point_name = _unique_name(api, vp_name)
            existing = None
        else:
            result.replaced = True
            result.view_point_id = existing.id
    if dry_run:
        return result

    # Stage independent maps so no failed validation can partially clear a view point.
    vp = existing or ViewPoint(id=new_id("vp_"), name=result.view_point_name)
    staged = {}
    for nid in scope:
        net = api.decision.network(nid)
        judgments = {key: dict(values) for key, values in net.judgments.items()}
        if existing:
            for values in judgments.values():
                values.pop(vp.id, None)
        for key, payload in groups.get(nid, {}).items():
            judgments.setdefault(key, {})[vp.id] = payload
        staged[nid] = judgments
    description = f"Questionnaire response from {name}"
    if response.get("submitted_at"):
        description += f" ({response['submitted_at']})"
    vp.description = description
    if not existing:
        api.decision.view_points.append(vp)
    for nid, judgments in staged.items():
        api.decision.network(nid).judgments = judgments
    result.view_point_id = vp.id
    api._touch_model()
    return result
