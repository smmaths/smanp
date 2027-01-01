"""Revised Simos (SRF) weights from ranks, white cards and z.

Figueira and Roy (2002). Display order is best first. The calculation reverses
that order so rank 1 is the least important published rank.
"""

from smanp.plugin import Incomplete, Invalid, Prioritizer


class SimosInput:
    def parse(self, value, option_ids):
        if not isinstance(value, dict):
            raise Invalid("Expected ranks, white cards and z")
        ranks = value.get("ranks")
        cards = value.get("white_cards")
        ratio = value.get("z")
        if not isinstance(ranks, list) or not ranks:
            raise Incomplete("Rank every option")
        seen = []
        parsed = []
        for group in ranks:
            if not isinstance(group, (list, tuple)) or not group:
                raise Invalid("Each rank must name at least one option")
            row = []
            for option_id in group:
                if option_id not in option_ids:
                    raise Invalid("Unknown option in ranks")
                if option_id in seen:
                    raise Invalid("Each option appears in exactly one rank")
                seen.append(option_id)
                row.append(option_id)
            parsed.append(tuple(row))
        if set(seen) != set(option_ids):
            raise Incomplete("Rank every option")
        if not isinstance(cards, list) or len(cards) != max(len(parsed) - 1, 0):
            raise Invalid("Need one white-card count between each pair of ranks")
        gaps = []
        for card in cards:
            if isinstance(card, bool) or not isinstance(card, int) or card < 0:
                raise Invalid("White-card counts must be integers ≥ 0")
            gaps.append(card)
        if not isinstance(ratio, (int, float)) or isinstance(ratio, bool) or ratio <= 1:
            raise Invalid("z must be greater than 1")
        return {"ranks": tuple(parsed), "white_cards": tuple(gaps), "z": float(ratio)}


def simos_weights(payload):
    ranks = list(reversed(payload["ranks"]))
    cards = list(reversed(payload["white_cards"]))
    steps = [gap + 1 for gap in cards]
    total_steps = sum(steps)
    unit = 0.0 if total_steps == 0 else (payload["z"] - 1) / total_steps
    raw = {}
    running = 0
    for index, group in enumerate(ranks):
        weight = 1 + unit * running
        for option_id in group:
            raw[option_id] = weight
        if index < len(steps):
            running += steps[index]
    return raw


class RevisedSimos(Prioritizer):
    name = "Revised Simos"
    payload = SimosInput()
    editor = "ui:SimosEditor"

    def prioritize(self, payload, ctx):
        return simos_weights(payload)

    def elicitation(self, ctx=None, **kwargs):
        return {
            "type": "module",
            "module": "survey",
            "instructions": "Order the cards, mark ties, set the gaps, and enter z.",
        }
