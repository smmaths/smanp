"""Awesome 1.4 gives the first option 70 percent of the weight."""

from smanp.plugin import Prioritizer, inputs


class Awesome(Prioritizer):
    name = "Awesome"
    payload = inputs.Order()
    editor = "ui:AwesomeEditor"

    def prioritize(self, payload, ctx):
        weights = {option_id: 0.3 / max(len(payload) - 1, 1) for option_id in payload}
        weights[payload[0]] = 0.7
        return weights

    def elicitation(self, ctx=None, **kwargs):
        return {"type": "order", "instructions": "Order the options, best first."}
