"""See how synthesised scores move when z changes and the cards stay fixed."""

from dataclasses import dataclass

from smanp.plugin import Analysis, calculate

from .method import RevisedSimos


@dataclass(frozen=True)
class Options:
    z_values: str = "2,4,6,7,8"
    comparison: str = ""


def _winners(scores):
    if not scores:
        return []
    best = max(scores.values())
    return sorted(name for name, value in scores.items() if abs(value - best) <= 1e-12)


class RatioSensitivity(Analysis[Options]):
    name = "Simos ratio sensitivity"
    Options = Options
    requires_synthesizer = True
    requires_methods = ("examples.simos:simos",)

    def run(self, ctx, options):
        method = RevisedSimos()
        baseline = ctx.synthesize().get("scores") or {}
        z_values = []
        for raw in str(options.z_values).split(","):
            raw = raw.strip()
            if raw:
                z_values.append(float(raw))
        rows = []
        skipped = 0
        for network_id, _name in ctx.networks():
            for comparison in ctx.comparisons(network_id):
                if options.comparison and comparison["key"] != options.comparison:
                    continue
                if not str(ctx.method_id(comparison["key"], network_id)).endswith("simos"):
                    continue
                for vid, vp_name, weight in ctx.view_points():
                    if weight <= 0:
                        continue
                    payload = ctx.payload(comparison["key"], vid, network_id)
                    if not isinstance(payload, dict) or payload.get("z") is None:
                        skipped += 1
                        continue
                    stored = float(payload["z"])
                    if stored not in z_values:
                        z_values.append(stored)
                    for z in z_values:
                        changed = dict(payload)
                        changed["z"] = z
                        scenario = ctx.with_payload(comparison["key"], vid, changed, network_id)
                        scores = scenario.synthesize().get("scores") or {}
                        delta = max(
                            (abs(scores.get(name, 0.0) - baseline.get(name, 0.0)) for name in set(scores) | set(baseline)),
                            default=0.0,
                        )
                        from smanp.plugin import Comparison, Option

                        comparison_ctx = Comparison(
                            network_id,
                            comparison["key"],
                            vid,
                            tuple(Option(oid, oid) for oid in comparison.get("options") or []),
                        )
                        local = dict(calculate(method, changed, comparison_ctx).priorities)
                        rows.append(
                            {
                                "comparison": comparison["key"],
                                "view_point": vp_name,
                                "z": z,
                                "local": local,
                                "scores": scores,
                                "max_change": delta,
                                "winners": _winners(scores),
                            }
                        )
        return {
            "baseline": baseline,
            "winners": _winners(baseline),
            "rows": rows,
            "skipped_incomplete": skipped,
        }
