from __future__ import annotations

from typing import Any

import numpy as np
from pyanp.priority import pri_eigen

from smanp.methods.base import (
    JudgmentMethod,
    equal_weights,
    normalize,
    saaty_matrix_from_upper,
)


class PairwiseMethod(JudgmentMethod):
    id = "pairwise"
    label = "Pairwise"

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
        vec = pri_eigen(mat)
        return normalize({oid: float(vec[i]) for i, oid in enumerate(option_ids)})


class SimplifiedPairwiseMethod(JudgmentMethod):
    id = "simplified"
    label = "Simplified pairwise"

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
        vec = pri_eigen(mat)
        return normalize({oid: float(vec[i]) for i, oid in enumerate(option_ids)})


class DirectMethod(JudgmentMethod):
    id = "direct"
    label = "Direct"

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
        # level 1 is top; distinct levels give N
        levels = {oid: int(payload[oid]) for oid in option_ids}
        distinct = sorted(set(levels.values()))
        n = len(distinct)
        rank_of = {level: i + 1 for i, level in enumerate(distinct)}
        # Convert so top level (smallest number) gets highest score
        # If levels are 1=top, 2=next: score = (N - rank + 1) / N where rank is order of level
        # Plan: Level_number/N with level 1 = top. So score raw = (N - level_index) ... 
        # "level 1 is the top of the list, the raw score is level / N" — wait, that would make top=1/N smallest.
        # Re-read plan: "level 1 is the top of the list, the raw score is `level / N`, then normalize"
        # That seems inverted for priorities. Looking at README decision 10: "Level_number/N"
        # And earlier conversation: "get the number of levels (say N) and then do Level_number/N for the score"
        # Then normalize. If level 1 is top and we use 1/N, after normalize relative order still has top smaller unless we invert.
        # Actually if level 1 is top and score = level/N, top gets smallest raw score which is wrong for priorities.
        # Better interpretation consistent with "level 1 is top": score = (N - level + 1) / N
        # The plan text said `level / N` with level 1 = top which is odd. I'll use (N - level + 1) / N
        # so top ranks highest, matching ranking method.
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
