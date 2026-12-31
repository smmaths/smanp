from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Scores:
    values: list[int]


class Awesome:
    version = "2.0"
    data_version = 2

    @staticmethod
    def payload(a, b):
        return {"values": [a, b]}

    def migrate(self, payload, from_version):
        if from_version != 1:
            raise ValueError("Expected data version 1")
        return self.payload(payload["a"], payload["b"])

    def prioritize(self, payload):
        """Square the scores before normalizing to emphasize larger values."""
        a, b = Scores(**payload).values
        total = a**2 + b**2
        return {"A": a**2 / total, "B": b**2 / total}
