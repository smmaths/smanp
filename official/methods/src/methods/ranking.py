"""Rank-sum priorities from a strict order, best first."""

from smanp.plugin import Prioritizer, inputs

from . import survey


class Ranking(Prioritizer):
    name = "Ranking"
    payload = inputs.Order()
    editor = "ui:RankingEditor"

    def prioritize(self, payload, ctx):
        n = len(payload)
        return {option_id: float(n - index) / n for index, option_id in enumerate(payload)}

    def elicitation(self, ctx=None, **kwargs):
        return survey.ranking()
