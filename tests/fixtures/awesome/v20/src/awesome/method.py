"""Awesome 2.0 gives the first option 40 percent of the weight."""

from smanp.plugin import Prioritizer, inputs


class Awesome(Prioritizer):
    name = "Awesome"
    payload = inputs.Order()
    editor = "ui:AwesomeEditor"
    data_version = 2

    def migrate(self, payload, from_version):
        if from_version == 1:
            return list(payload)
        return payload

    def prioritize(self, payload, ctx):
        weights = {option_id: 0.6 / max(len(payload) - 1, 1) for option_id in payload}
        weights[payload[0]] = 0.4
        return weights

    def elicitation(self, ctx=None, **kwargs):
        return {"type": "order", "instructions": "Order the options, best first."}
