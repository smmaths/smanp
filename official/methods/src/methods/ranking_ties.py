"""Rank-sum priorities that allow tied levels. Level 1 is best."""

from smanp.plugin import Invalid, Prioritizer

from . import survey


class LevelInput:
    def parse(self, value, option_ids):
        if not isinstance(value, dict):
            raise Invalid("Expected one level per option")
        extra = set(value) - set(option_ids)
        if extra:
            raise Invalid("answer contains IDs outside the current options")
        if set(value) != set(option_ids):
            raise Invalid("Expected one level per option")
        return {key: int(value[key]) for key in option_ids}


class RankingTies(Prioritizer):
    name = "Ranking with ties"
    payload = LevelInput()
    editor = "ui:RankingTiesEditor"

    def prioritize(self, payload, ctx):
        distinct = sorted(set(payload.values()))
        n = len(distinct)
        rank_of = {level: index + 1 for index, level in enumerate(distinct)}
        return {
            option_id: float(n - rank_of[payload[option_id]] + 1) / n
            for option_id in ctx.option_ids
        }

    def elicitation(self, ctx=None, **kwargs):
        return survey.ranking_ties()
