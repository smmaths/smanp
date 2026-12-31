"""Simplified pairwise using prefer and strongly-prefer ratios from settings."""

from dataclasses import dataclass

from smanp.plugin import Invalid, Prioritizer

from .matrix import pairwise_weights
from .pairwise import PairInput


@dataclass(frozen=True)
class PreferSettings:
    prefer: float = 3.0
    strongly_prefer: float = 7.0


class Simplified(Prioritizer[dict, PreferSettings]):
    name = "Simplified pairwise"
    payload = PairInput()
    Settings = PreferSettings
    editor = "ui:SimplifiedEditor"

    def prioritize(self, payload, ctx):
        scale = {
            -2: 1 / ctx.settings.strongly_prefer,
            -1: 1 / ctx.settings.prefer,
            0: 1.0,
            1: ctx.settings.prefer,
            2: ctx.settings.strongly_prefer,
        }
        ratios = {}
        for pair, code in payload.items():
            value = int(code)
            if value not in scale:
                raise Invalid("Unknown simplified code")
            ratios[pair] = scale[value]
        return pairwise_weights(ratios, ctx.option_ids)
