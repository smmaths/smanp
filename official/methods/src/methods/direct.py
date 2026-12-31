"""Direct scores. Larger numbers mean more important."""

from smanp.plugin import Prioritizer, inputs


class Direct(Prioritizer):
    name = "Direct"
    payload = inputs.Numbers(minimum=0)
    editor = "ui:DirectEditor"

    def prioritize(self, payload, ctx):
        return dict(payload)
