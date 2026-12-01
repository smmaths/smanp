from __future__ import annotations

from smanp.analysis.base import AnalysisType

_REGISTRY: dict[str, AnalysisType] = {}


def register(analysis_type: AnalysisType) -> None:
    _REGISTRY[analysis_type.id] = analysis_type


def get(type_id: str) -> AnalysisType:
    try:
        return _REGISTRY[type_id]
    except KeyError as exc:
        raise KeyError(f"Unknown analysis type: {type_id}") from exc


def list_types() -> list[AnalysisType]:
    return list(_REGISTRY.values())


def ensure_builtins() -> None:
    if _REGISTRY:
        return
    from smanp.analysis.plugins import register_builtins

    register_builtins()


ensure_builtins()
