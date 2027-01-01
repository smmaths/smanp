"""Map rating words through the decision's rating scale."""

from smanp.plugin import Invalid, Prioritizer

from . import survey


class RatingInput:
    def parse(self, value, option_ids):
        if not isinstance(value, dict):
            raise Invalid("Expected one rating per option")
        extra = set(value) - set(option_ids)
        if extra:
            raise Invalid("answer contains IDs outside the current options")
        if set(value) != set(option_ids):
            raise Invalid("Expected one rating per option")
        return dict(value)


class Ratings(Prioritizer):
    name = "Ratings"
    payload = RatingInput()
    editor = "ui:RatingsEditor"

    def prioritize(self, payload, ctx):
        scores = {}
        for option_id, raw in payload.items():
            if isinstance(raw, (int, float)) and not isinstance(raw, bool):
                scores[option_id] = float(raw)
                continue
            word = str(raw).strip().lower()
            if word not in ctx.rating_scales:
                raise Invalid(f"Unknown rating word: {raw}")
            scores[option_id] = float(ctx.rating_scales[word])
        return scores

    def elicitation(self, ctx=None, **kwargs):
        scale = kwargs.get("rating_scale")
        if ctx is not None:
            scale = dict(ctx.rating_scales)
        return survey.ratings(scale)
