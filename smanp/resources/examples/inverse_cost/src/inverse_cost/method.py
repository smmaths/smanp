"""Prefer lower costs. The host checks positive inputs and normalizes our weights."""

from collections.abc import Mapping
from dataclasses import dataclass

from smanp.plugin import Diagnostic, Invalid, Prioritizer, PriorityContext, inputs


@dataclass(frozen=True)
class CostSettings:
    exponent: int = 1

    def __post_init__(self):
        if self.exponent not in (1, 2):
            raise Invalid("Choose linear or squared inverse cost")


class InverseCost(Prioritizer[Mapping[str, float], CostSettings]):
    name = "Inverse cost"
    payload = inputs.Numbers(above=0)
    Settings = CostSettings
    editor = "ui:CostEditor"

    def prioritize(
        self, payload: Mapping[str, float], ctx: PriorityContext[CostSettings]
    ) -> dict[str, float]:
        # A cost twice as high receives half the weight at exponent 1.
        exponent = ctx.settings.exponent
        return {key: (1 / cost) ** exponent for key, cost in payload.items()}

    def diagnose(self, payload, ctx):
        if len(set(payload.values())) < len(payload):
            return [Diagnostic("Equal costs receive equal weights.")]
        return []
