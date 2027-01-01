"""Rank-Order Centroid weights from a strict order.

Barron and Barrett (1996). Rank i among n options receives

    w_i = (1/n) * (1/i + 1/(i+1) + ... + 1/n)

SMAnp checks that the payload is a complete order of the option IDs and
normalizes the returned weights.
"""

from smanp.plugin import Incomplete, Prioritizer, PriorityContext, inputs


class RankOrderCentroid(Prioritizer[tuple[str, ...], None]):
    name = "Rank-Order Centroid"
    payload = inputs.Order()
    editor = "ui:RocEditor"

    def prioritize(
        self, payload: tuple[str, ...], ctx: PriorityContext[None]
    ) -> dict[str, float]:
        n = len(payload)
        weights = {}
        for index, option_id in enumerate(payload, start=1):
            weights[option_id] = sum(1 / rank for rank in range(index, n + 1)) / n
        return weights

    def validate(self, payload, ctx):
        if len(payload) != len(ctx.option_ids):
            raise Incomplete("Rank every option")

    def elicitation(self, ctx=None, **kwargs):
        return {
            "type": "order",
            "instructions": (
                "Arrange the items from most important (top) to least important (bottom), "
                "then confirm."
            ),
        }
