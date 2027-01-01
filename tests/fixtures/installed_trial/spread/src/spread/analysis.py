from smanp.plugin import Analysis


class Summary(Analysis):
    name = "Local priority spread"

    def run(self, ctx, options):
        scores = ctx.result.priorities.values()
        return {"spread": max(scores) - min(scores) if scores else None}
