"""Saved local priorities for unavailable plugin calculations."""

from __future__ import annotations

import hashlib
import json
from math import isclose, isfinite

MEMBER = "plugins/saved-priorities.json"


def canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def fingerprint(record: dict) -> str:
    body = {key: record[key] for key in record if key != "priorities"}
    return "sha256:" + hashlib.sha256(canonical(body).encode("utf-8")).hexdigest()


def row_key(network_id: str, comparison: str, view_point: str) -> str:
    return canonical([network_id, comparison, view_point])


def validate_vector(priorities, option_ids) -> dict[str, float]:
    if not isinstance(priorities, dict) or set(priorities) != set(option_ids):
        raise ValueError("Saved priorities do not match the comparison option IDs")
    values = {}
    total = 0.0
    for key in option_ids:
        number = priorities[key]
        if isinstance(number, bool) or not isinstance(number, (int, float)):
            raise ValueError("Saved priorities must be finite real numbers")
        value = float(number)
        if not isfinite(value) or value < 0:
            raise ValueError("Saved priorities must be finite and nonnegative")
        values[key] = value
        total += value
    if total <= 0 or not isclose(total, 1.0, rel_tol=1e-9, abs_tol=1e-9):
        raise ValueError("Saved priorities must be normalized")
    return values


def load_rows(files: dict[str, bytes]) -> dict[str, dict]:
    raw = files.get(MEMBER)
    if not raw:
        return {}
    data = json.loads(raw.decode("utf-8"))
    rows = data.get("rows", data)
    if not isinstance(rows, dict):
        raise ValueError("Saved priorities must be an object of rows")
    return {str(key): dict(value) for key, value in rows.items()}


def dump_rows(rows: dict[str, dict]) -> bytes:
    payload = {"version": 1, "rows": rows}
    return (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
