"""Remove one view point at a time and resynthesize.

The host supplies a read-only session. This module never changes the decision.
Zero-weight view points are ignored. Remaining weights keep their proportions.
"""

from dataclasses import dataclass

from smanp.plugin import Analysis, Invalid


@dataclass(frozen=True)
class Options:
    sort_by: str = "max_change"

    def __post_init__(self):
        if self.sort_by not in ("max_change", "name"):
            raise Invalid("sort_by must be max_change or name")


def _scores(result):
    scores = result.get("scores") or {}
    return {str(key): float(value) for key, value in scores.items()}


def _winners(scores):
    if not scores:
        return []
    best = max(scores.values())
    return sorted(name for name, value in scores.items() if abs(value - best) <= 1e-12)


def _order(scores):
    return [name for name, _ in sorted(scores.items(), key=lambda item: (-item[1], item[0]))]


def kendall_tau_b(left, right):
    """Tau-b on two score maps. Ties are counted, not broken by name."""
    names = sorted(set(left) | set(right))
    concordant = discordant = tie_left = tie_right = 0
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            dl = left.get(a, 0.0) - left.get(b, 0.0)
            dr = right.get(a, 0.0) - right.get(b, 0.0)
            if dl == 0 and dr == 0:
                continue
            if dl == 0:
                tie_left += 1
            elif dr == 0:
                tie_right += 1
            elif dl * dr > 0:
                concordant += 1
            else:
                discordant += 1
    denom = ((concordant + discordant + tie_left) * (concordant + discordant + tie_right)) ** 0.5
    if denom == 0:
        return None
    return (concordant - discordant) / denom


class LeaveOneOut(Analysis[Options]):
    name = "Leave-One-Out"
    Options = Options
    requires_synthesizer = True
    result_view = "ui:HeatMap"

    def check(self, ctx):
        active = [row for row in ctx.view_points() if row[2] > 0]
        if len(active) < 2:
            return "Leave-One-Out needs two view points with positive weight."
        return None

    def run(self, ctx, options):
        active = [row for row in ctx.view_points() if row[2] > 0]
        baseline = _scores(ctx.synthesize())
        rows = []
        for vid, name, _weight in active:
            remaining = [item[0] for item in active if item[0] != vid]
            scenario = _scores(ctx.scenario(remaining).synthesize())
            changes = {
                key: abs(scenario.get(key, 0.0) - baseline.get(key, 0.0))
                for key in set(baseline) | set(scenario)
            }
            rows.append(
                {
                    "view_point_id": vid,
                    "view_point": name,
                    "scores": scenario,
                    "max_change": max(changes.values()) if changes else 0.0,
                    "winners": _winners(scenario),
                    "kendall_tau_b": kendall_tau_b(baseline, scenario),
                    "order": _order(scenario),
                }
            )
        if options.sort_by == "name":
            rows.sort(key=lambda row: row["view_point"])
        else:
            rows.sort(key=lambda row: (-row["max_change"], row["view_point"]))
        return {
            "baseline": baseline,
            "winners": _winners(baseline),
            "rows": rows,
        }
