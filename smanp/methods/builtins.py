from __future__ import annotations

from typing import Any

import numpy as np
from pyanp.priority import incon_gci, incon_std, pri_eigen, pri_llsm

from smanp.methods.base import (
    JudgmentMethod,
    equal_weights,
    normalize,
    pairwise_has_missing,
    saaty_matrix_from_upper,
)


def pairwise_priority_vector(
    mat: np.ndarray,
    *,
    method: str = "eigen",
) -> np.ndarray:
    """Local priorities from a (possibly incomplete) Saaty matrix.

    Incomplete matrices (off-diagonal zeros) use Harker's fix with the
    eigenvector method, or Bozóki incomplete LLSM when ``method='llsm'``.
    """
    mat = np.asarray(mat, dtype=float)
    if method == "llsm":
        return np.asarray(pri_llsm(mat), dtype=float)
    # Default: eigen with Harker when incomplete
    return np.asarray(pri_eigen(mat, use_harker=True), dtype=float)


def pairwise_consistency(mat: np.ndarray) -> dict[str, float]:
    """Consistency ratio (Saaty) and GCI (Aguarón & Moreno-Jiménez 2003)."""
    mat = np.asarray(mat, dtype=float)
    return {
        "CR": float(incon_std(mat, use_harker=True)),
        "GCI": float(incon_gci(mat, use_harker=True)),
    }


_SAATY_LABELS = {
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


def pairwise_elicitation_steps() -> list[dict[str, Any]]:
    """Saaty 1-9 ratio steps; ``value`` is the ratio ``a/b`` stored for ``a|b``."""
    steps: list[dict[str, Any]] = []
    for m in range(9, 1, -1):
        steps.append(
            {"value": float(m), "side": "first", "short": str(m), "label": _SAATY_LABELS[m]}
        )
    steps.append({"value": 1.0, "side": "equal", "short": "1", "label": _SAATY_LABELS[1]})
    for m in range(2, 10):
        steps.append(
            {"value": 1.0 / m, "side": "second", "short": str(m), "label": _SAATY_LABELS[m]}
        )
    return steps


class PairwiseMethod(JudgmentMethod):
    id = "pairwise"
    label = "Pairwise"

    def elicitation(self, *, prefer=3.0, strongly_prefer=7.0, rating_scale=None):
        return {
            "type": "pairwise",
            "steps": pairwise_elicitation_steps(),
            "instructions": (
                "For each pair, choose which item matters more and how strongly. "
                "Pick the middle circle if they matter equally. "
                "1 = equal, 3 = moderate, 5 = strong, 7 = very strong, 9 = extreme."
            ),
        }

    def validate(self, payload: Any, option_ids: list[str]) -> None:
        if payload is None:
            return
        if not isinstance(payload, dict):
            raise ValueError("Pairwise payload must be a dict of pairs")
        known = set(option_ids)
        for key, value in payload.items():
            if isinstance(key, str) and "|" in key:
                a, b = key.split("|", 1)
            elif isinstance(key, (list, tuple)) and len(key) == 2:
                a, b = key
            else:
                raise ValueError(f"Bad pairwise key: {key}")
            if a not in known or b not in known:
                raise ValueError(f"Unknown pairwise option: {a}, {b}")
            float(value)

    def local_priority(
        self,
        payload: Any | None,
        option_ids: list[str],
        *,
        prefer: float = 3.0,
        strongly_prefer: float = 7.0,
        rating_scale: dict[str, float] | None = None,
    ) -> dict[str, float]:
        if not option_ids:
            return {}
        if not payload:
            return equal_weights(option_ids)
        pairs: dict[tuple[str, str], float] = {}
        for key, value in payload.items():
            if isinstance(key, str) and "|" in key:
                a, b = key.split("|", 1)
            else:
                a, b = key
            pairs[(a, b)] = float(value)
        mat = saaty_matrix_from_upper(pairs, option_ids)
        if pairwise_has_missing(mat):
            # Incomplete: Harker eigen (pri_eigen use_harker=True)
            vec = pairwise_priority_vector(mat, method="eigen")
        else:
            vec = pairwise_priority_vector(mat, method="eigen")
        return normalize({oid: float(vec[i]) for i, oid in enumerate(option_ids)})


class SimplifiedPairwiseMethod(JudgmentMethod):
    id = "simplified"
    label = "Simplified pairwise"

    def elicitation(self, *, prefer=3.0, strongly_prefer=7.0, rating_scale=None):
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

    # -2 strongly prefer left, -1 prefer left, 0 neutral, 1 prefer right, 2 strongly prefer right
    # Stored as pairs with signed preference relative to (a,b): positive means a over b

    def validate(self, payload: Any, option_ids: list[str]) -> None:
        PairwiseMethod().validate(payload, option_ids)

    def local_priority(
        self,
        payload: Any | None,
        option_ids: list[str],
        *,
        prefer: float = 3.0,
        strongly_prefer: float = 7.0,
        rating_scale: dict[str, float] | None = None,
    ) -> dict[str, float]:
        if not option_ids:
            return {}
        if not payload:
            return equal_weights(option_ids)
        scale = {-2: 1 / strongly_prefer, -1: 1 / prefer, 0: 1.0, 1: prefer, 2: strongly_prefer}
        pairs: dict[tuple[str, str], float] = {}
        for key, value in payload.items():
            if isinstance(key, str) and "|" in key:
                a, b = key.split("|", 1)
            else:
                a, b = key
            code = int(value)
            if code not in scale:
                # Allow already-mapped Saaty values
                pairs[(a, b)] = float(value)
            else:
                pairs[(a, b)] = scale[code]
        mat = saaty_matrix_from_upper(pairs, option_ids)
        vec = pairwise_priority_vector(mat, method="eigen")
        return normalize({oid: float(vec[i]) for i, oid in enumerate(option_ids)})


class DirectMethod(JudgmentMethod):
    id = "direct"
    label = "Direct"

    def elicitation(self, *, prefer=3.0, strongly_prefer=7.0, rating_scale=None):
        return {
            "type": "numbers",
            "min": 0,
            "instructions": (
                "Enter a number for each item. Larger numbers mean more important; "
                "only the ratios between your numbers matter."
            ),
        }

    def validate(self, payload: Any, option_ids: list[str]) -> None:
        if payload is None:
            return
        if not isinstance(payload, dict):
            raise ValueError("Direct payload must be a dict of scores")
        for oid in option_ids:
            if oid in payload:
                float(payload[oid])

    def local_priority(
        self,
        payload: Any | None,
        option_ids: list[str],
        *,
        prefer: float = 3.0,
        strongly_prefer: float = 7.0,
        rating_scale: dict[str, float] | None = None,
    ) -> dict[str, float]:
        if not option_ids:
            return {}
        if not payload:
            return equal_weights(option_ids)
        scores = {oid: float(payload.get(oid, 0.0)) for oid in option_ids}
        return normalize(scores)


class RatingsMethod(JudgmentMethod):
    id = "ratings"
    label = "Ratings"

    def elicitation(self, *, prefer=3.0, strongly_prefer=7.0, rating_scale=None):
        if not rating_scale:
            return None
        ordered = sorted(rating_scale.items(), key=lambda kv: (-kv[1], kv[0]))
        return {
            "type": "categories",
            "choices": [
                {"value": word, "label": word[:1].upper() + word[1:]} for word, _ in ordered
            ],
            "instructions": "Rate each item using the choices provided.",
        }

    def validate(self, payload: Any, option_ids: list[str]) -> None:
        if payload is None:
            return
        if not isinstance(payload, dict):
            raise ValueError("Ratings payload must be a dict")

    def local_priority(
        self,
        payload: Any | None,
        option_ids: list[str],
        *,
        prefer: float = 3.0,
        strongly_prefer: float = 7.0,
        rating_scale: dict[str, float] | None = None,
    ) -> dict[str, float]:
        if not option_ids:
            return {}
        if not payload:
            return equal_weights(option_ids)
        scale = rating_scale or {}
        scores: dict[str, float] = {}
        for oid in option_ids:
            raw = payload.get(oid)
            if raw is None:
                scores[oid] = 0.0
            elif isinstance(raw, (int, float)):
                scores[oid] = float(raw)
            else:
                word = str(raw).strip().lower()
                if word not in scale:
                    raise ValueError(f"Unknown rating word: {raw}")
                scores[oid] = float(scale[word])
        return normalize(scores)


class RankingMethod(JudgmentMethod):
    id = "ranking"
    label = "Ranking"

    def elicitation(self, *, prefer=3.0, strongly_prefer=7.0, rating_scale=None):
        return {
            "type": "order",
            "instructions": (
                "Arrange the items from most important (top) to least important (bottom), "
                "then confirm."
            ),
        }

    def validate(self, payload: Any, option_ids: list[str]) -> None:
        if payload is None:
            return
        if not isinstance(payload, list):
            raise ValueError("Ranking payload must be an ordered list of option ids")
        if set(payload) != set(option_ids):
            raise ValueError("Ranking must include each option exactly once")

    def local_priority(
        self,
        payload: Any | None,
        option_ids: list[str],
        *,
        prefer: float = 3.0,
        strongly_prefer: float = 7.0,
        rating_scale: dict[str, float] | None = None,
    ) -> dict[str, float]:
        if not option_ids:
            return {}
        if not payload:
            return equal_weights(option_ids)
        # payload is ordered best-first; level 1 is top
        n = len(payload)
        scores = {oid: float(n - i) / n for i, oid in enumerate(payload)}
        return normalize(scores)


class RankingWithTiesMethod(JudgmentMethod):
    id = "ranking-ties"
    label = "Ranking with ties"

    def elicitation(self, *, prefer=3.0, strongly_prefer=7.0, rating_scale=None):
        return {
            "type": "levels",
            "instructions": (
                "Give each item a level: 1 is most important, 2 next, and so on. "
                "Items that matter equally can share a level."
            ),
        }

    def validate(self, payload: Any, option_ids: list[str]) -> None:
        if payload is None:
            return
        if not isinstance(payload, dict):
            raise ValueError("Ranking-with-ties payload must map option id -> level")
        levels = [int(payload[oid]) for oid in option_ids if oid in payload]
        if len(levels) != len(option_ids):
            raise ValueError("Ranking-with-ties must include each option")

    def local_priority(
        self,
        payload: Any | None,
        option_ids: list[str],
        *,
        prefer: float = 3.0,
        strongly_prefer: float = 7.0,
        rating_scale: dict[str, float] | None = None,
    ) -> dict[str, float]:
        if not option_ids:
            return {}
        if not payload:
            return equal_weights(option_ids)
        # Convention (documented in calculation-verification): level 1 is top.
        # Raw score is (N - rank + 1) / N so the top level gets the highest
        # priority, matching RankingMethod (best-first). Distinct level numbers
        # define N; ties share a level.
        levels = {oid: int(payload[oid]) for oid in option_ids}
        distinct = sorted(set(levels.values()))
        n = len(distinct)
        rank_of = {level: i + 1 for i, level in enumerate(distinct)}
        scores = {oid: float(n - rank_of[levels[oid]] + 1) / n for oid in option_ids}
        return normalize(scores)


def all_builtin_methods() -> list[JudgmentMethod]:
    return [
        PairwiseMethod(),
        SimplifiedPairwiseMethod(),
        DirectMethod(),
        RatingsMethod(),
        RankingMethod(),
        RankingWithTiesMethod(),
    ]
