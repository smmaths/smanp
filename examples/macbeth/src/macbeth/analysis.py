"""Inspect MACBETH consistency and one-step category changes."""

from dataclasses import dataclass

from smanp.plugin import Analysis

from .scale import next_categories, solve_scale


@dataclass(frozen=True)
class Options:
    comparison: str = ""


def _winners(scores):
    if not scores:
        return []
    best = max(scores.values())
    return sorted(name for name, value in scores.items() if abs(value - best) <= 1e-12)


class Consistency(Analysis[Options]):
    name = "MACBETH consistency"
    Options = Options
    requires_synthesizer = True
    requires_methods = ("examples.macbeth:macbeth",)

    def run(self, ctx, options):
        reports = []
        skipped = 0
        inconsistent = []
        payloads = []
        for network_id, _name in ctx.networks():
            for comparison in ctx.comparisons(network_id):
                if options.comparison and comparison["key"] != options.comparison:
                    continue
                method = ctx.method_id(comparison["key"], network_id)
                if method not in self.requires_methods:
                    continue
                for vid, vp_name, weight in ctx.view_points():
                    if weight <= 0:
                        continue
                    payload = ctx.payload(comparison["key"], vid, network_id)
                    option_ids = comparison.get("options") or []
                    needed = len(option_ids) * (len(option_ids) - 1) // 2
                    pairs = (payload or {}).get("pairs") if isinstance(payload, dict) else None
                    if not pairs or len(pairs) < needed:
                        skipped += 1
                        continue
                    scores = solve_scale(tuple(option_ids), pairs)
                    row = {
                        "comparison": comparison["key"],
                        "view_point": vp_name,
                        "view_point_id": vid,
                        "network": network_id,
                        "consistent": scores is not None,
                    }
                    reports.append(row)
                    payloads.append((network_id, comparison, vid, payload, option_ids))
                    if scores is None:
                        inconsistent.append(row)
        baseline = {}
        winners = []
        if not inconsistent:
            baseline = ctx.synthesize().get("scores") or {}
            if not baseline:
                raise ValueError("Cannot compare winners without baseline scores")
            winners = _winners(baseline)
        changes = []
        winner_changes = 0
        if not inconsistent:
            for network_id, comparison, vid, payload, option_ids in payloads:
                for pair, judgment in (payload.get("pairs") or {}).items():
                    if judgment.get("equal"):
                        continue
                    for step, label in ((-1, "weaker"), (1, "stronger")):
                        moved = next_categories(judgment.get("categories") or [], step)
                        if not moved:
                            continue
                        changed = {"pairs": dict(payload["pairs"])}
                        changed["pairs"][pair] = {
                            "better": judgment["better"],
                            "categories": moved,
                        }
                        if solve_scale(tuple(option_ids), changed["pairs"]) is None:
                            changes.append(
                                {
                                    "judgment": pair,
                                    "from": list(judgment.get("categories") or []),
                                    "to": moved,
                                    "direction": label,
                                    "status": "infeasible",
                                }
                            )
                            continue
                        scenario = ctx.with_payload(comparison["key"], vid, changed, network_id)
                        scores = scenario.synthesize().get("scores") or {}
                        new_winners = _winners(scores)
                        flipped = new_winners != winners
                        winner_changes += int(flipped)
                        delta = max(
                            (
                                abs(scores.get(name, 0.0) - baseline.get(name, 0.0))
                                for name in set(scores) | set(baseline)
                            ),
                            default=0.0,
                        )
                        changes.append(
                            {
                                "judgment": pair,
                                "from": list(judgment.get("categories") or []),
                                "to": moved,
                                "direction": label,
                                "status": "feasible",
                                "scores": scores,
                                "max_change": delta,
                                "winner": new_winners,
                                "winner_changed": flipped,
                            }
                        )
        return {
            "baseline": baseline,
            "winner": winners,
            "scenarios_run": 0 if inconsistent else len([row for row in changes if row.get("status") == "feasible"]),
            "winner_changes": 0 if inconsistent else winner_changes,
            "skipped_incomplete": skipped,
            "comparisons": reports,
            "changes": [] if inconsistent else changes,
            "inconsistent": inconsistent,
        }
