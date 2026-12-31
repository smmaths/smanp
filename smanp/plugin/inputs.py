"""Typed judgment descriptors shared by calculation and editor code."""

from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite
from numbers import Real
from types import MappingProxyType

from ._contracts import Invalid


def _number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise Invalid("Expected a real number")
    try:
        number = float(value)
    except OverflowError as exc:
        raise Invalid("Number outside floating-point range") from exc
    if not isfinite(number):
        raise Invalid("Expected a finite number")
    return number


@dataclass(frozen=True)
class Numbers:
    """One finite number per option, with optional inclusive or strict bounds."""

    minimum: float | None = None
    maximum: float | None = None
    above: float | None = None

    def parse(self, value: object, option_ids: tuple[str, ...]) -> Mapping[str, float]:
        if not isinstance(value, Mapping) or set(value) != set(option_ids):
            raise Invalid("Expected exactly the comparison's option IDs")
        result = {}
        for key in option_ids:
            number = _number(value[key])
            if self.minimum is not None and number < self.minimum:
                raise Invalid(f"{key} must be at least {self.minimum}")
            if self.maximum is not None and number > self.maximum:
                raise Invalid(f"{key} must be at most {self.maximum}")
            if self.above is not None and number <= self.above:
                raise Invalid(f"{key} must be greater than {self.above}")
            result[key] = number
        return MappingProxyType(result)


@dataclass(frozen=True)
class Order:
    """A complete strict ranking of the comparison's option IDs, best first."""

    def parse(self, value: object, option_ids: tuple[str, ...]) -> tuple[str, ...]:
        from ._contracts import Incomplete

        if not isinstance(value, (list, tuple)):
            raise Invalid("Expected an ordered list of option IDs")
        order = tuple(str(item) for item in value)
        if len(order) != len(set(order)):
            raise Invalid("Each option must appear once")
        if set(order) - set(option_ids):
            raise Invalid("The order contains an unknown option")
        if set(order) != set(option_ids):
            raise Incomplete("Rank every option")
        return order
