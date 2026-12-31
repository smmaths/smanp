from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Scores:
    a: int
    b: int


class Awesome:
    version = "1.4"
    data_version = 1

    @staticmethod
    def payload(a, b):
        return {"a": a, "b": b}

    def prioritize(self, payload):
        """Allocate priority in direct proportion to the scores."""
        scores = Scores(**payload)
        total = scores.a + scores.b
        return {"A": scores.a / total, "B": scores.b / total}
