"""MACBETH priorities from qualitative pairwise differences.

Bana e Costa and Vansnick. Incomplete matrices stay stored and count as
unanswered. A complete inconsistent matrix is kept so the analysis can inspect
it; prioritize() then fails instead of inventing scores.
"""

from smanp.plugin import Incomplete, Invalid, Prioritizer

from .scale import CATEGORIES, feasible, solve_scale


class MacbethInput:
    def parse(self, value, option_ids):
        if not isinstance(value, dict) or not isinstance(value.get("pairs"), dict):
            raise Invalid("Expected MACBETH pairs")
        known = set(option_ids)
        pairs = {}
        for key, judgment in value["pairs"].items():
            if not isinstance(key, str) or "|" not in key:
                raise Invalid("Expected pair keys such as a|b")
            left, right = key.split("|", 1)
            if left not in known or right not in known:
                raise Invalid("Unknown MACBETH option")
            if left == right or f"{right}|{left}" in pairs:
                raise Invalid("Judge each distinct pair once")
            if not isinstance(judgment, dict):
                raise Invalid("Expected a pair judgment")
            if "equal" in judgment and type(judgment["equal"]) is not bool:
                raise Invalid("Expected a boolean equality flag")
            if judgment.get("equal"):
                pairs[key] = {"equal": True}
                continue
            better = judgment.get("better")
            categories = judgment.get("categories")
            if better not in (left, right):
                raise Invalid("better must be one of the two options")
            if not isinstance(categories, list) or not categories:
                raise Invalid("Name at least one category")
            if any(name not in CATEGORIES for name in categories):
                raise Invalid("Unknown MACBETH category")
            ranks = sorted(
                ["very weak", "weak", "moderate", "strong", "very strong", "extreme"].index(name)
                for name in categories
            )
            if ranks != list(range(ranks[0], ranks[-1] + 1)):
                raise Invalid("Categories must be successive")
            pairs[key] = {"better": better, "categories": list(categories)}
        needed = len(option_ids) * (len(option_ids) - 1) // 2
        if len(pairs) < needed:
            raise Incomplete("Judge every pair")
        return {"pairs": pairs}


class Macbeth(Prioritizer):
    name = "MACBETH"
    payload = MacbethInput()
    editor = "ui:MacbethEditor"

    def diagnose(self, payload, ctx):
        from smanp.plugin import Diagnostic

        scores = solve_scale(ctx.option_ids, payload["pairs"])
        if scores is None:
            return [Diagnostic("The qualitative judgments conflict", "error")]
        if not feasible(ctx.option_ids, payload["pairs"], scores):
            return [Diagnostic("The selected scale leaves a category constraint", "error")]
        return []

    def prioritize(self, payload, ctx):
        scores = solve_scale(ctx.option_ids, payload["pairs"])
        if scores is None:
            raise RuntimeError("The qualitative judgments conflict")
        return scores

    def elicitation(self, ctx=None, **kwargs):
        return {
            "type": "module",
            "module": "survey",
            "instructions": "For each pair, choose equal or a MACBETH category.",
        }
