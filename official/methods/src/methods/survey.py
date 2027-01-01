"""Built-in survey descriptors for the first-party prioritizers."""

SAATY_LABELS = {
    1: "Equal",
    2: "Equal to moderate",
    3: "Moderate",
    4: "Moderate to strong",
    5: "Strong",
    6: "Strong to very strong",
    7: "Very strong",
    8: "Very strong to extreme",
    9: "Extreme",
}


def pairwise_steps():
    steps = []
    for magnitude in range(9, 1, -1):
        steps.append(
            {
                "value": float(magnitude),
                "side": "first",
                "short": str(magnitude),
                "label": SAATY_LABELS[magnitude],
            }
        )
    steps.append(
        {"value": 1.0, "side": "equal", "short": "1", "label": SAATY_LABELS[1]}
    )
    for magnitude in range(2, 10):
        steps.append(
            {
                "value": 1.0 / magnitude,
                "side": "second",
                "short": str(magnitude),
                "label": SAATY_LABELS[magnitude],
            }
        )
    return steps


def pairwise():
    return {
        "type": "pairwise",
        "steps": pairwise_steps(),
        "instructions": (
            "For each pair, choose which item matters more and how strongly. "
            "Pick the middle circle if they matter equally. "
            "1 = equal, 3 = moderate, 5 = strong, 7 = very strong, 9 = extreme."
        ),
    }


def simplified():
    return {
        "type": "pairwise",
        "steps": [
            {"value": 2, "side": "first", "short": "Strongly", "label": "Strongly"},
            {"value": 1, "side": "first", "short": "Moderately", "label": "Moderately"},
            {"value": 0, "side": "equal", "short": "Equal", "label": "Equal"},
            {"value": -1, "side": "second", "short": "Moderately", "label": "Moderately"},
            {"value": -2, "side": "second", "short": "Strongly", "label": "Strongly"},
        ],
        "instructions": (
            "For each pair, choose which item matters more and whether strongly "
            "or moderately. Pick the middle circle if they matter equally."
        ),
    }


def direct():
    return {
        "type": "numbers",
        "min": 0,
        "instructions": (
            "Enter a number for each item. Larger numbers mean more important; "
            "only the ratios between your numbers matter."
        ),
    }


def ratings(rating_scale):
    if not rating_scale:
        return None
    ordered = sorted(rating_scale.items(), key=lambda item: (-item[1], item[0]))
    return {
        "type": "categories",
        "choices": [
            {"value": word, "label": word[:1].upper() + word[1:]} for word, _ in ordered
        ],
        "instructions": "Rate each item using the choices provided.",
    }


def ranking():
    return {
        "type": "order",
        "instructions": (
            "Arrange the items from most important (top) to least important (bottom), "
            "then confirm."
        ),
    }


def ranking_ties():
    return {
        "type": "levels",
        "instructions": (
            "Give each item a level: 1 is most important, 2 next, and so on. "
            "Items that matter equally can share a level."
        ),
    }
