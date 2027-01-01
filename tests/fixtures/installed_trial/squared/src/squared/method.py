from smanp.plugin import Prioritizer, inputs


class Method(Prioritizer):
    name = "Squared ratings"
    payload = inputs.Numbers(minimum=1, maximum=10)

    def prioritize(self, payload, ctx):
        return {key: value ** 2 for key, value in payload.items()}
