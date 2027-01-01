"""Simplified pairwise using prefer and strongly-prefer ratios from settings."""

from dataclasses import dataclass

from smanp.plugin import Invalid, Prioritizer

from . import survey
from .matrix import pairwise_weights


class SimplifiedInput:
    def parse(self, value, option_ids):
        if not isinstance(value, dict):
            raise Invalid("Expected simplified pairwise codes")
        known = set(option_ids)
        parsed = {}
        for key, raw in value.items():
            if not isinstance(key, str) or "|" not in key:
                raise Invalid("Expected pair keys such as a|b")
            left, right = key.split("|", 1)
            if left not in known or right not in known:
                raise Invalid("Unknown pairwise option")
            parsed[(left, right)] = int(raw)
        return parsed


@dataclass(frozen=True)
class PreferSettings:
    prefer: float = 3.0
    strongly_prefer: float = 7.0


class Simplified(Prioritizer[dict, PreferSettings]):
    name = "Simplified pairwise"
    payload = SimplifiedInput()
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

    def elicitation(self, ctx=None, **kwargs):
        return survey.simplified()
