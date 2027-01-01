"""Pairwise eigenvector priorities from Saaty ratios."""

from smanp.plugin import Invalid, Prioritizer

from . import survey
from .matrix import pairwise_weights


class PairInput:
    def parse(self, value, option_ids):
        if not isinstance(value, dict):
            raise Invalid("Expected pairwise ratios")
        known = set(option_ids)
        parsed = {}
        for key, raw in value.items():
            if not isinstance(key, str) or "|" not in key:
                raise Invalid("Expected pair keys such as a|b")
            left, right = key.split("|", 1)
            if left not in known or right not in known:
                raise Invalid("Unknown pairwise option")
            parsed[(left, right)] = float(raw)
            if parsed[(left, right)] <= 0:
                raise Invalid("Pairwise ratios must be positive")
        return parsed


class Pairwise(Prioritizer):
    name = "Pairwise"
    payload = PairInput()
    editor = "ui:PairwiseEditor"

    def prioritize(self, payload, ctx):
        return pairwise_weights(payload, ctx.option_ids)

    def elicitation(self, ctx=None, **kwargs):
        return survey.pairwise()
