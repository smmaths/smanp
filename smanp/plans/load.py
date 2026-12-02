from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator

from smanp.plans.paths import schema_path

_DEPRECATED_PATTERN_IDS = {
    "tree": "Use pattern_id hierarchy (model_form hierarchy).",
    "simple-hierarchy": "Use pattern_id hierarchy (model_form hierarchy).",
    "complex-hierarchy": "Use pattern_id hierarchy (model_form hierarchy).",
    "alt-feedback": "Use framework.feedback (alternative|general); see patterns/feedback-modifier.md.",
}


def load_plan(path: str | Path) -> dict[str, Any]:
    raw = Path(path).read_text(encoding="utf-8")
    data = yaml.safe_load(raw)
    if not isinstance(data, dict):
        raise ValueError("Plan must be a YAML mapping")
    return data


def load_schema() -> dict[str, Any]:
    return json.loads(schema_path().read_text(encoding="utf-8"))


def validate_plan(plan: dict[str, Any]) -> list[str]:
    """Return a list of validation error messages (empty if valid)."""
    errors: list[str] = []
    fw = plan.get("framework") if isinstance(plan.get("framework"), dict) else {}

    if "complexity_tier" in fw and "model_form" not in fw:
        old = fw.get("complexity_tier")
        errors.append(
            "framework/complexity_tier: removed. Use model_form "
            "(hierarchy|sparse_network|dense_network) and feedback "
            f"(none|alternative|general). Old value was {old!r}."
        )

    validator = Draft202012Validator(load_schema())
    schema_errors = sorted(validator.iter_errors(plan), key=lambda e: list(e.path))
    errors.extend(
        f"{'/'.join(str(p) for p in err.path) or '<root>'}: {err.message}"
        for err in schema_errors
    )

    if isinstance(fw, dict) and fw.get("model_form") == "hierarchy" and fw.get("feedback") not in (
        None,
        "none",
    ):
        errors.append(
            "framework/feedback: hierarchy requires feedback=none "
            f"(got {fw.get('feedback')!r})."
        )

    if isinstance(fw, dict) and fw.get("control_merits") in ("bcr", "bocr"):
        formula = fw.get("synthesis_formula")
        if not isinstance(formula, dict) or not (
            formula.get("name") or formula.get("expr")
        ):
            errors.append(
                "framework/synthesis_formula: required when control_merits is "
                "bcr or bocr (name the formula and note commensurability)."
            )

    meta = plan.get("meta") if isinstance(plan.get("meta"), dict) else {}
    pattern_id = meta.get("pattern_id")
    if isinstance(pattern_id, str) and pattern_id in _DEPRECATED_PATTERN_IDS:
        errors.append(
            f"meta/pattern_id: {pattern_id!r} is deprecated. "
            f"{_DEPRECATED_PATTERN_IDS[pattern_id]}"
        )

    return errors
