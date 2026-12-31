"""Calculation contracts. Desktop widgets are referenced by name only."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Generic, Literal, Protocol, TypeVar


class Invalid(ValueError):
    """Reject this input and retain the last valid judgment."""


class Incomplete(ValueError):
    """An explicitly unfinished judgment can use labeled equal weights."""


class CalculationError(RuntimeError):
    """The capability failed or returned unusable output."""


@dataclass(frozen=True)
class Option:
    id: str
    name: str
    description: str = ""


@dataclass(frozen=True)
class Diagnostic:
    message: str
    severity: Literal["info", "warning", "error"] = "info"
    option_id: str | None = None


@dataclass(frozen=True)
class Comparison:
    network_id: str
    key: str
    view_point_id: str
    options: tuple[Option, ...]
    kind: str = "node_cluster"
    source: Option | None = None
    inverted: bool = False
    rating_scales: Mapping[str, float] = field(default_factory=dict)

    def __post_init__(self):
        object.__setattr__(self, "options", tuple(self.options))
        ids = self.option_ids
        if (
            not ids
            or len(set(ids)) != len(ids)
            or not all(isinstance(i, str) and i for i in ids)
        ):
            raise Invalid("Expected unique, nonempty option IDs")
        object.__setattr__(
            self, "rating_scales", MappingProxyType(dict(self.rating_scales))
        )

    @property
    def option_ids(self) -> tuple[str, ...]:
        return tuple(option.id for option in self.options)


SettingsT = TypeVar("SettingsT")
OptionsT = TypeVar("OptionsT")
PayloadT = TypeVar("PayloadT")


@dataclass(frozen=True, kw_only=True)
class PriorityContext(Comparison, Generic[SettingsT]):
    settings: SettingsT


@dataclass(frozen=True)
class PriorityResult:
    priorities: Mapping[str, float]
    status: Literal["ready", "unanswered", "incomplete"]
    diagnostics: tuple[Diagnostic, ...] = ()

    def __post_init__(self):
        object.__setattr__(self, "priorities", MappingProxyType(dict(self.priorities)))
        object.__setattr__(self, "diagnostics", tuple(self.diagnostics))


@dataclass(frozen=True)
class AnalysisContext:
    """A detached snapshot of one comparison for local analyses."""

    comparison: Comparison
    result: PriorityResult

    def __post_init__(self):
        if set(self.comparison.option_ids) != self.result.priorities.keys():
            raise Invalid("Analysis priorities must match the comparison's option IDs")


ParsedT = TypeVar("ParsedT", covariant=True)


class Input(Protocol[ParsedT]):
    def parse(self, value: object, option_ids: tuple[str, ...]) -> ParsedT:
        """Validate a judgment and return the plugin's typed input."""
        ...


class Prioritizer(ABC, Generic[PayloadT, SettingsT]):
    name: str
    payload: Input[PayloadT]
    editor: str
    Settings: type | None = None
    data_version = 1
    kinds = ("node_cluster", "clusters")
    min_options = 2
    max_options: int | None = None

    def validate(self, payload: PayloadT, ctx: PriorityContext[SettingsT]) -> None:
        """Raise Invalid or Incomplete when additional method rules apply."""

    def diagnose(
        self, payload: PayloadT, ctx: PriorityContext[SettingsT]
    ) -> list[Diagnostic]:
        return []

    @abstractmethod
    def prioritize(
        self, payload: PayloadT, ctx: PriorityContext[SettingsT]
    ) -> Mapping[str, float]:
        """Return nonnegative weights by ID. The host normalizes them."""


class Analysis(ABC, Generic[OptionsT]):
    name: str
    Options: type | None = None
    data_version = 1
    requires_synthesizer = False
    requires_methods: tuple[str, ...] = ()
    result_view: str | None = None

    def check(self, ctx: AnalysisContext) -> str | None:
        """Return an explanation when the analysis does not apply."""
        return None

    @abstractmethod
    def run(self, ctx: AnalysisContext, options: OptionsT) -> dict[str, Any]:
        """Return finite JSON data without changing the decision."""
