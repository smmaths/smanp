"""Per-decision resolution. Package discovery and imports belong to the loader."""

from __future__ import annotations

import re
from copy import deepcopy
from dataclasses import dataclass

from smanp.analysis.base import AnalysisType
from smanp.methods.base import JudgmentMethod
from smanp.plugin import (
    Analysis,
    inputs,
    Comparison,
    Option,
    Prioritizer,
    calculate,
    run_analysis,
)


@dataclass(frozen=True)
class Release:
    package: str
    version: str
    digest: str

    def __post_init__(self):
        if not re.fullmatch(r"[a-z][a-z0-9_-]*(?:\.[a-z][a-z0-9_-]*)+", self.package):
            raise ValueError("Expected a qualified package ID")
        if self.package.startswith("smanp."):
            raise ValueError("Reserved smanp namespace")
        if not re.fullmatch(
            r"[0-9]+(?:\.[0-9]+){1,2}(?:[-+][0-9A-Za-z.+-]+)?", self.version
        ):
            raise ValueError("Invalid release")
        if not re.fullmatch("sha256:[0-9a-f]{64}", self.digest):
            raise ValueError("Invalid release digest")


class Catalog:
    """Snapshot legacy aliases and bind only explicitly selected, trusted classes."""

    def __init__(self):
        from smanp.analysis import list_types
        from smanp.methods.registry import list_methods

        self._methods = {m.id: deepcopy(m) for m in list_methods() if ":" not in m.id}
        self._analyses = {a.id: deepcopy(a) for a in list_types() if ":" not in a.id}
        self._pins: dict[str, Release] = {}
        self._bound: set[str] = set()
        self.revision = object()

    def pin(self, release: Release) -> None:
        existing = self._pins.get(release.package)
        if existing is not None and existing != release:
            raise ValueError(f"Conflicting release for {release.package}")
        self._pins[release.package] = release

    def release(self, package: str) -> Release:
        return self._pins[package]

    def bind(self, release: Release, *, prioritizers=None, analyses=None) -> None:
        """Register a complete trusted release atomically, never code from a path."""
        package = release.package
        if self._pins.get(package, release) != release:
            raise ValueError(f"Conflicting release for {package}")
        if package in self._bound:
            raise ValueError(f"Duplicate release for {package}")
        methods = {}
        types = {}
        for entries, base, target, occupied, adapter in (
            (prioritizers, Prioritizer, methods, self._methods, LocalMethod),
            (analyses, Analysis, types, self._analyses, LocalAnalysis),
        ):
            for local, cls in (entries or {}).items():
                if (
                    not re.fullmatch("[a-z][a-z0-9_-]*", local)
                    or not isinstance(cls, type)
                    or not issubclass(cls, base)
                ):
                    raise ValueError(f"Invalid capability {local}")
                key = f"{package}:{local}"
                if key in occupied or key in target:
                    raise ValueError(f"Collision for {key}")
                target[key] = adapter(key, cls())
        if not methods and not types:
            raise ValueError("Empty release")
        self.pin(release)
        self._methods.update(methods)
        self._analyses.update(types)
        self._bound.add(package)
        self.revision = object()

    def method(self, key: str) -> JudgmentMethod:
        if key not in self._methods:
            raise KeyError(f"Unknown judgment method: {key}")
        return self._methods[key]

    def analysis(self, key: str) -> AnalysisType:
        if key not in self._analyses:
            raise KeyError(f"Unknown analysis type: {key}")
        return self._analyses[key]

    def methods(self):
        return list(self._methods.values())

    def analyses(self):
        return list(self._analyses.values())


class LocalMethod(JudgmentMethod):
    """Bridge the existing judgment calls to the public calculation checks."""

    def __init__(self, key, plugin):
        self.id = key
        self.label = plugin.name
        self.plugin = plugin

    def elicitation(self, **kwargs):
        descriptor = self.plugin.payload
        if not isinstance(descriptor, inputs.Numbers):
            return None
        bounds = {}
        if descriptor.minimum is not None:
            bounds["min"] = descriptor.minimum
        if descriptor.maximum is not None:
            bounds["max"] = descriptor.maximum
        return {"type": "numbers", "instructions": self.label, **bounds}

    def validate(self, payload, option_ids):
        self.plugin.payload.parse(payload, tuple(option_ids))

    def local_priority(self, payload, option_ids, *, comparison=None, **kwargs):
        if comparison is None:
            comparison = Comparison(
                "legacy", "comparison", "view", tuple(Option(i, i) for i in option_ids)
            )
        return dict(
            calculate(
                self.plugin, payload, comparison, capability_id=self.id
            ).priorities
        )


class LocalAnalysis(AnalysisType):
    """C1 local analyses select one comparison using a host-owned target."""

    requires_synthesizer = False

    def __init__(self, key, plugin):
        self.id = key
        self.name = plugin.name
        self.description = plugin.__doc__ or plugin.name
        self.plugin = plugin

    def run(self, api, *, synthesizer_id, options):
        target = options.pop("target", None)
        if (
            not isinstance(target, dict)
            or not {"key", "view_point_id"} <= target.keys()
        ):
            raise ValueError("Select a comparison and view point for this analysis")
        ctx = api.local_analysis_context(
            target["key"], target["view_point_id"], target.get("network_id")
        )
        return run_analysis(self.plugin, ctx, options, capability_id=self.id)
