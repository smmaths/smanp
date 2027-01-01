"""Per-decision resolution. Package discovery and imports belong to the loader."""

from __future__ import annotations

import re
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

LEGACY_PRIORITIZERS = {
    "pairwise": "smmaths.methods:pairwise",
    "simplified": "smmaths.methods:simplified",
    "direct": "smmaths.methods:direct",
    "ratings": "smmaths.methods:ratings",
    "ranking": "smmaths.methods:ranking",
    "ranking-ties": "smmaths.methods:ranking_ties",
}
LEGACY_ANALYSES = {
    "node_sensitivity": "smmaths.analyses:node_sensitivity",
    "influence": "smmaths.analyses:influence",
    "rank_stability_alt": "smmaths.analyses:rank_stability_alt",
    "monte_carlo": "smmaths.analyses:monte_carlo",
    "structure_summary": "smmaths.analyses:structure_summary",
    "cohort_perspectives": "smmaths.analyses:cohort_perspectives",
}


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
        from copy import deepcopy
        from smanp.analysis import list_types
        from smanp.methods.registry import list_methods

        # Preserve pre-SDK in-process extensions only. First-party names must
        # always resolve through the verified release, including during migration.
        self._methods = {m.id: deepcopy(m) for m in list_methods()
                         if ":" not in m.id and m.id not in LEGACY_PRIORITIZERS}
        self._analyses = {a.id: deepcopy(a) for a in list_types()
                          if ":" not in a.id and a.id not in LEGACY_ANALYSES}
        self._pins: dict[str, Release] = {}
        self._bound: set[str] = set()
        self._aliases: dict[str, str] = {}
        self._files: dict[str, dict[str, bytes]] = {}
        self.revision = object()

    def remember_files(self, package: str, files: dict[str, bytes]) -> None:
        self._files[package] = dict(files)

    def files(self, package: str) -> dict[str, bytes]:
        return dict(self._files.get(package) or {})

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
        self.install_legacy_aliases()
        self.revision = object()

    def without(self, package: str) -> Catalog:
        """Fork a catalog for an upgrade, retaining every other exact binding."""
        from copy import copy

        other = copy(self)
        other._pins = dict(self._pins)
        other._pins.pop(package)
        other._bound = self._bound - {package}
        other._files = dict(self._files)
        other._files.pop(package, None)
        prefix = package + ":"
        other._methods = {
            k: v for k, v in self._methods.items() if not k.startswith(prefix)
        }
        other._analyses = {
            k: v for k, v in self._analyses.items() if not k.startswith(prefix)
        }
        other._aliases = dict(self._aliases)
        other.revision = object()
        return other

    def install_legacy_aliases(self) -> None:
        """Point bare first-party IDs at the bound official plugin classes."""
        for legacy, qualified in LEGACY_PRIORITIZERS.items():
            bound = self._methods.get(qualified)
            if bound is None or not isinstance(bound, LocalMethod):
                continue
            self._methods[legacy] = LocalMethod(legacy, bound.plugin)
            self._aliases[legacy] = qualified
        for legacy, qualified in LEGACY_ANALYSES.items():
            bound = self._analyses.get(qualified)
            if bound is None or not isinstance(bound, LocalAnalysis):
                continue
            aliased = LocalAnalysis(legacy, bound.plugin)
            self._analyses[legacy] = aliased
            self._aliases[legacy] = qualified

    def qualified(self, key: str) -> str:
        return self._aliases.get(key, key)

    def _resolve_legacy(self, qualified: str) -> None:
        """Legacy model migration can run before a DecisionAPI exists."""
        from smanp.plugins.loader import bind_artifact
        from smanp.plugins.store import PluginStore
        from smanp.storage.inspection import inspect_artifact

        package = qualified.split(":", 1)[0]
        if package in self._pins:
            return
        matches = [row for row in PluginStore().records()
                   if row["source"] == "official" and row["id"] == package]
        if len(matches) != 1:
            raise RuntimeError(f"Update SMAnp to provide {package} for this legacy model")
        row = matches[0]
        artifact = inspect_artifact(row["path"])
        if artifact.digest != row["digest"]:
            raise RuntimeError("Official release changed during migration")
        bind_artifact(self, artifact)

    def method(self, key: str) -> JudgmentMethod:
        if key not in self._methods and key in LEGACY_PRIORITIZERS:
            self._resolve_legacy(LEGACY_PRIORITIZERS[key])
        if key not in self._methods:
            raise KeyError(f"Unknown judgment method: {key}")
        return self._methods[key]

    def analysis(self, key: str) -> AnalysisType:
        if key not in self._analyses and key in LEGACY_ANALYSES:
            self._resolve_legacy(LEGACY_ANALYSES[key])
        if key not in self._analyses:
            raise KeyError(f"Unknown analysis type: {key}")
        return self._analyses[key]

    def methods(self):
        hidden = set(self._aliases.values())
        return [method for method in self._methods.values() if method.id not in hidden]

    def analyses(self):
        hidden = set(self._aliases.values())
        return [
            analysis
            for analysis in self._analyses.values()
            if analysis.id not in hidden
        ]


class LocalMethod(JudgmentMethod):
    """Bridge the existing judgment calls to the public calculation checks."""

    def __init__(self, key, plugin):
        self.id = key
        self.label = plugin.name
        self.plugin = plugin

    def elicitation(self, **kwargs):
        elicit = getattr(self.plugin, "elicitation", None)
        if callable(elicit):
            try:
                descriptor = elicit(**kwargs)
            except TypeError:
                descriptor = elicit()
            if descriptor is not None:
                return descriptor
        descriptor = self.plugin.payload
        if isinstance(descriptor, inputs.Numbers):
            bounds = {}
            if descriptor.minimum is not None:
                bounds["min"] = descriptor.minimum
            if descriptor.maximum is not None:
                bounds["max"] = descriptor.maximum
            return {"type": "numbers", "instructions": self.label, **bounds}
        if isinstance(descriptor, inputs.Order):
            return {
                "type": "order",
                "instructions": (
                    "Arrange the items from most important (top) to least important (bottom), "
                    "then confirm."
                ),
            }
        return None

    def validate(self, payload, option_ids):
        self.plugin.payload.parse(payload, tuple(option_ids))

    def local_priority(self, payload, option_ids, *, comparison=None, **kwargs):
        if comparison is None:
            comparison = Comparison(
                "legacy",
                "comparison",
                "view",
                tuple(Option(i, i) for i in option_ids),
                rating_scales=kwargs.get("rating_scale") or {},
            )
        settings = kwargs.get("settings")
        if settings is None and self.plugin.Settings is not None:
            settings = {
                "prefer": kwargs.get("prefer", 3.0),
                "strongly_prefer": kwargs.get("strongly_prefer", 7.0),
            }
        return dict(
            calculate(
                self.plugin,
                payload,
                comparison,
                settings=settings,
                capability_id=self.id,
            ).priorities
        )


class LocalAnalysis(AnalysisType):
    """C1 local analyses select one comparison using a host-owned target."""

    def __init__(self, key, plugin):
        self.id = key
        self.name = plugin.name
        self.description = (
            getattr(plugin, "description", None) or plugin.__doc__ or plugin.name
        )
        self.plugin = plugin
        self.requires_synthesizer = bool(plugin.requires_synthesizer)

    def _presentation(self):
        import importlib

        reference = getattr(self.plugin, "presentation", None)
        if not reference:
            return None
        module, symbol = reference.split(":")
        parent = type(self.plugin).__module__.rsplit(".", 1)[0]
        presenter = getattr(importlib.import_module(f"{parent}.{module}"), symbol)
        return presenter(self.plugin)

    def default_options(self):
        if hasattr(self.plugin, "default_options"):
            return self.plugin.default_options()
        from dataclasses import MISSING, fields, is_dataclass

        schema = self.plugin.Options
        if schema is None or not is_dataclass(schema):
            return {}
        out = {}
        for item in fields(schema):
            if item.default is not MISSING:
                out[item.name] = item.default
            elif item.default_factory is not MISSING:
                out[item.name] = item.default_factory()
        return out

    def validate_options(self, options):
        from dataclasses import fields

        if self.plugin.Options is not None:
            unknown = set(options or {}) - {
                field.name for field in fields(self.plugin.Options)
            }
            if not (self.plugin.requires_synthesizer or self.plugin.requires_methods
                    or getattr(self.plugin, "requires_session", False)):
                unknown.discard("target")
            if unknown:
                raise ValueError(f"Unknown analysis options: {sorted(unknown)}")
        if hasattr(self.plugin, "validate_options"):
            return self.plugin.validate_options(options)
        merged = self.default_options()
        merged.update(options or {})
        return merged

    def options_widget(self, api, options, *, on_change, parent=None):
        api.require_approved()
        presentation = self._presentation()
        if presentation is not None:
            return presentation.options_widget(
                api.plugin_session(), options, on_change=on_change, parent=parent
            )
        return super().options_widget(api, options, on_change=on_change, parent=parent)

    def result_widget(self, api, result, *, expanded, parent=None):
        api.require_approved()
        presentation = self._presentation()
        if presentation is not None:
            return presentation.result_widget(
                api.plugin_session(), result, expanded=expanded, parent=parent
            )
        reference = getattr(self.plugin, "result_view", None)
        if reference and ":" in reference:
            import importlib

            module_name, symbol = reference.split(":", 1)
            parent_pkg = self.plugin.__class__.__module__.rsplit(".", 1)[0]
            try:
                cls = getattr(
                    importlib.import_module(f"{parent_pkg}.{module_name}"), symbol
                )
                view = cls(parent)
                view.show_result(result or {}, expanded)
                return view
            except Exception as exc:  # noqa: BLE001
                from PySide6.QtWidgets import QLabel

                label = QLabel(f"Plugin result view unavailable: {exc}", parent)
                label.setWordWrap(True)
                return label
        return super().result_widget(api, result, expanded=expanded, parent=parent)

    def run(self, api, *, synthesizer_id, options):
        options = dict(options or {})
        session = (
            self.plugin.requires_synthesizer
            or getattr(self.plugin, "requires_session", False)
            or self.plugin.requires_methods
        )
        if session:
            ctx = api.plugin_session(synthesizer_id)
            return run_analysis(self.plugin, ctx, options, capability_id=self.id)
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
