"""Direct scores. Larger numbers mean more important."""

from smanp.plugin import Invalid, Prioritizer

from . import survey


class DirectInput:
    def parse(self, value, option_ids):
        if not isinstance(value, dict):
            raise Invalid("Expected scores for the comparison options")
        extra = set(value) - set(option_ids)
        if extra:
            raise Invalid("answer contains IDs outside the current options")
        scores = {}
        for option_id in option_ids:
            raw = value.get(option_id, 0.0)
            number = float(raw)
            if number < 0:
                raise Invalid("direct scores must not be negative")
            scores[option_id] = number
        if not any(score > 0 for score in scores.values()):
            raise Invalid("at least one score must be positive")
        return scores


class Direct(Prioritizer):
    name = "Direct"
    payload = DirectInput()
    editor = "ui:DirectEditor"

    def prioritize(self, payload, ctx):
        return dict(payload)

    def elicitation(self, ctx=None, **kwargs):
        return survey.direct()
