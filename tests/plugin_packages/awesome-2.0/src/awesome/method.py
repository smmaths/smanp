"""Square the scores before normalizing to emphasize larger values."""

from collections.abc import Mapping
from dataclasses import dataclass

from smanp.plugin import Invalid, Prioritizer, PriorityContext


@dataclass(frozen=True)
class Scores:
    values: Mapping[str, float]


class ScoreInput:
    def parse(self, value, option_ids):
        if not isinstance(value, Mapping) or set(value) != set(option_ids):
            raise Invalid("Expected exactly the comparison's option IDs")
        scores = {}
        for key in option_ids:
            number = value[key]
            if isinstance(number, bool) or not isinstance(number, (int, float)):
                raise Invalid("Expected a real score")
            if number <= 0:
                raise Invalid(f"{key} must be greater than 0")
            scores[key] = float(number)
        return Scores(scores)


class Awesome(Prioritizer[Scores, None]):
    name = "Awesome"
    payload = ScoreInput()
    editor = "ui:AwesomeEditor"
    data_version = 2

    def prioritize(self, payload: Scores, ctx: PriorityContext[None]) -> dict[str, float]:
        return {key: value**2 for key, value in payload.values.items()}
