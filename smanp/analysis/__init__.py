"""Pluggable analysis types and registry (dogfood: builtins are plugins too)."""

from smanp.analysis import registry
from smanp.analysis.base import AnalysisType
from smanp.analysis.registry import get, list_types, register

registry.ensure_builtins()

__all__ = [
    "AnalysisType",
    "get",
    "list_types",
    "register",
]
