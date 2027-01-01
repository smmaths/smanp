"""Report options meeting a minimum share of the normalized local priority."""

from dataclasses import dataclass

from smanp.plugin import Analysis, AnalysisContext, Invalid


@dataclass(frozen=True)
class Threshold:
    minimum: float = 0.5

    def __post_init__(self):
        if not 0 <= self.minimum <= 1:
            raise Invalid("Minimum share must be between zero and one")


class Shortlist(Analysis[Threshold]):
    name = "Priority shortlist"
    Options = Threshold

    def check(self, ctx: AnalysisContext) -> str | None:
        if ctx.result.status != "ready":
            return "Enter a complete judgment before shortlisting."
        return None

    def run(self, ctx: AnalysisContext, options: Threshold) -> dict:
        # Include ties at the threshold, in the comparison's original order.
        priorities = ctx.result.priorities
        selected = [
            key
            for key in ctx.comparison.option_ids
            if priorities[key] >= options.minimum
        ]
        return {"minimum": options.minimum, "selected": selected}
