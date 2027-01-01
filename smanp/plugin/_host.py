"""Shared contract checks for trusted plugin instances and worked tests."""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from copy import deepcopy
from dataclasses import fields, is_dataclass
from typing import Any, get_type_hints

from ._contracts import (
    Analysis,
    AnalysisContext,
    CalculationError,
    JudgmentConflict,
    Comparison,
    Diagnostic,
    Incomplete,
    Invalid,
    Prioritizer,
    PriorityContext,
    PriorityResult,
)
from .inputs import _number


def _scalar(name: str, expected: type, value: object) -> object:
    if expected is float:
        return _number(value)
    if expected is str:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return str(value)
        if type(value) is not str:
            raise Invalid(f"Invalid value or unsupported type for {name}")
        return value
    if expected not in (str, bool, int) or type(value) is not expected:
        raise Invalid(f"Invalid value or unsupported type for {name}")
    return value


def _configuration(schema: type | None, values: Mapping[str, Any] | None):
    """Build immutable scalar settings or options, including declared defaults."""
    if values is None:
        values = {}
    if not isinstance(values, Mapping):
        raise Invalid("Expected an object")
    if schema is None:
        if values:
            raise Invalid("Unknown fields for this capability")
        return None
    if not is_dataclass(schema) or not getattr(schema, "__dataclass_params__").frozen:
        raise Invalid("Use a frozen dataclass for settings and options")
    allowed = {f.name for f in fields(schema) if f.init}
    unknown = set(values) - allowed
    if unknown:
        raise Invalid(f"Unknown fields: {sorted(unknown, key=str)}")
    hints = get_type_hints(schema)
    supplied = {
        name: _scalar(name, hints[name], value) for name, value in values.items()
    }
    try:
        config = schema(**supplied)
    except (TypeError, ValueError) as exc:
        raise Invalid(str(exc)) from exc
    for f in fields(schema):
        _scalar(f.name, hints[f.name], getattr(config, f.name))
    return config


def _normalize(raw: Mapping[str, float], ids: tuple[str, ...]) -> Mapping[str, float]:
    if not isinstance(raw, Mapping) or set(raw) != set(ids):
        raise ValueError("Output must contain exactly the comparison's option IDs")
    weights = {key: _number(raw[key]) for key in ids}
    if any(weight < 0 for weight in weights.values()):
        raise ValueError("Negative priority")
    total = math.fsum(weights.values())
    if not math.isfinite(total) or total <= 0:
        raise ValueError("Expected a positive finite total")
    return {key: weight / total for key, weight in weights.items()}


def _location(name: str, comparison: Comparison) -> str:
    return (
        f"{name} [{comparison.network_id}/{comparison.key}/{comparison.view_point_id}]"
    )


def calculate(
    method: Prioritizer,
    payload: object,
    comparison: Comparison,
    *,
    settings: Mapping[str, Any] | None = None,
    capability_id: str | None = None,
) -> PriorityResult:
    """Validate before calculation. Only absent or explicitly incomplete input defaults."""
    ids = comparison.option_ids
    if not isinstance(method, Prioritizer):
        raise CalculationError(
            _location(capability_id or "Unavailable prioritizer", comparison)
        )
    where = _location(capability_id or method.name, comparison)
    equal = dict.fromkeys(ids, 1.0 / len(ids))
    try:
        if comparison.kind not in method.kinds:
            raise Invalid("Unsupported comparison kind")
        if len(ids) != 1 and len(ids) < method.min_options:
            raise Invalid("Too few options")
        if method.max_options is not None and len(ids) > method.max_options:
            raise Invalid("Too many options")
        config = _configuration(method.Settings, settings)
        ctx = PriorityContext(
            network_id=comparison.network_id,
            key=comparison.key,
            view_point_id=comparison.view_point_id,
            options=comparison.options,
            kind=comparison.kind,
            source=comparison.source,
            inverted=comparison.inverted,
            rating_scales=comparison.rating_scales,
            settings=config,
        )
        if len(ids) == 1:
            return PriorityResult(equal, "ready")
        if payload is None:
            return PriorityResult(equal, "unanswered")
        if isinstance(payload, Mapping):
            payload = dict(payload)
        parsed = method.payload.parse(deepcopy(payload), ids)
        method.validate(parsed, ctx)
    except Incomplete as exc:
        return PriorityResult(equal, "incomplete", (Diagnostic(str(exc)),))
    except Invalid as exc:
        raise Invalid(f"{where}: {exc}") from exc
    except Exception as exc:
        raise CalculationError(f"{where}: {exc}") from exc

    try:
        diagnostics = tuple(method.diagnose(parsed, ctx))
        for item in diagnostics:
            if not isinstance(item, Diagnostic) or item.severity not in (
                "info",
                "warning",
                "error",
            ):
                raise ValueError("Invalid diagnostic")
            if item.option_id is not None and item.option_id not in ids:
                raise ValueError("Unknown diagnostic option ID")
            if item.severity == "error":
                raise JudgmentConflict(f"{where}: {item.message}")
        try:
            raw = method.prioritize(parsed, ctx)
        except Invalid:
            raise
        except Exception as exc:
            raise CalculationError(f"{where}: {exc}") from exc
        try:
            return PriorityResult(_normalize(raw, ids), "ready", diagnostics)
        except Exception as exc:
            raise CalculationError(f"{where}: {exc}") from exc
    except (Invalid, JudgmentConflict):
        raise
    except Exception as exc:
        raise CalculationError(f"{where}: {exc}") from exc


def _check_json(value: Any) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError("JSON keys must be strings")
            _check_json(item)
    elif isinstance(value, list):
        for item in value:
            _check_json(item)
    elif value is not None and not isinstance(value, (str, int, float, bool)):
        raise ValueError("Expected JSON values")


def run_analysis(
    analysis: Analysis,
    ctx: AnalysisContext,
    options: Mapping[str, Any] | None = None,
    *,
    capability_id: str | None = None,
) -> dict[str, Any]:
    """Apply defaults and applicability checks, then detach a finite JSON result."""
    if not isinstance(analysis, Analysis):
        raise CalculationError(
            _location(capability_id or "Unavailable analysis", ctx.comparison)
        )
    comparison = getattr(ctx, "comparison", None)
    where = (
        _location(capability_id or analysis.name, comparison)
        if comparison is not None
        else (capability_id or analysis.name)
    )
    try:
        session = hasattr(ctx, "synthesize")
        if (analysis.requires_synthesizer or analysis.requires_methods) and not session:
            raise Invalid(
                "This local analysis context cannot supply synthesis or method dependencies"
            )
        config = _configuration(analysis.Options, options)
        reason = analysis.check(ctx)
        if reason:
            raise Invalid(reason)
        result = analysis.run(ctx, config)
        if not isinstance(result, dict):
            raise ValueError("Expected a JSON object")
        _check_json(result)
        return json.loads(json.dumps(result, allow_nan=False))
    except Invalid as exc:
        raise Invalid(f"{where}: {exc}") from exc
    except Exception as exc:
        raise CalculationError(f"{where}: {exc}") from exc
