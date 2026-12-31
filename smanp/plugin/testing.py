"""Small calculation fixtures with no dependency on pytest, Qt or a model file."""

from collections.abc import Mapping
from math import isclose

from . import Comparison, Option, PriorityResult


def comparison(names: Mapping[str, str], *, kind: str = "node_cluster") -> Comparison:
    """Keep the caller's ID order. Display names need not be unique."""
    return Comparison(
        "network",
        "comparison",
        "view",
        tuple(Option(key, name) for key, name in names.items()),
        kind=kind,
    )


def assert_priorities(
    result: PriorityResult,
    expected: Mapping[str, float],
    *,
    status: str = "ready",
    tolerance: float = 1e-12,
) -> None:
    if result.status != status or result.priorities.keys() != expected.keys():
        raise AssertionError(f"Unexpected status or IDs: {result}")
    for key, value in expected.items():
        actual = result.priorities[key]
        if not isclose(actual, value, rel_tol=tolerance, abs_tol=tolerance):
            raise AssertionError(f"{key}: expected {value}, got {actual}")
