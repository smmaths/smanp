from __future__ import annotations

from smanp.methods.base import JudgmentMethod
from smanp.methods.builtins import all_builtin_methods

_REGISTRY: dict[str, JudgmentMethod] = {}


def register(method: JudgmentMethod) -> None:
    _REGISTRY[method.id] = method


def get(method_id: str) -> JudgmentMethod:
    try:
        return _REGISTRY[method_id]
    except KeyError as exc:
        raise KeyError(f"Unknown judgment method: {method_id}") from exc


def list_methods() -> list[JudgmentMethod]:
    return list(_REGISTRY.values())


def ensure_builtins() -> None:
    if _REGISTRY:
        return
    for method in all_builtin_methods():
        register(method)


ensure_builtins()
