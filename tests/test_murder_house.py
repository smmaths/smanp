"""Murder house example: compensatory failure and veto solutions."""

from __future__ import annotations

from pathlib import Path

import pytest

from smanp.library import DecisionAPI

EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "murder-house"


def _require(name: str) -> Path:
    path = EXAMPLES / name
    if not path.exists():
        pytest.skip(f"Run examples/build_murder_house.py first ({path} missing)")
    return path


def _open(name: str) -> DecisionAPI:
    api = DecisionAPI()
    api.open(_require(name))
    return api


def _other_order(scores: dict[str, float]) -> list[str]:
    return [
        name
        for name, _ in sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
        if name != "MurderHouse"
    ]


def test_baseline_ranks_murder_house_first() -> None:
    api = _open("S0-baseline.smanp")
    result = api.synthesize()
    assert result["ranks"][0]["name"] == "MurderHouse"
    # With 20 criteria the absolute share is modest after renormalizing 10 houses,
    # but MurderHouse still outranks the honest alternative.
    assert result["scores"]["MurderHouse"] > result["scores"]["HonestHouse"]


def test_s1_network_veto_zeros_murder_house() -> None:
    api = _open("S1-network-veto.smanp")
    result = api.synthesize()
    baseline = api.synthesize(api.decision.synthesizer_by_name("Baseline").id)
    assert result["scores"]["MurderHouse"] < 1e-9
    assert result["ranks"][-1]["name"] == "MurderHouse"
    assert baseline["ranks"][0]["name"] == "MurderHouse"
    assert _other_order(result["scores"]) == _other_order(baseline["scores"])


def test_s2_safety_cutoff_is_negative_control() -> None:
    api = _open("S2-safety-cutoff.smanp")
    result = api.synthesize()
    baseline = api.synthesize(api.decision.synthesizer_by_name("Baseline").id)
    assert result["ranks"][0]["name"] == "MurderHouse"
    assert abs(result["scores"]["MurderHouse"] - baseline["scores"]["MurderHouse"]) < 0.02


def test_s3a_multiplicative_goal_vetoes() -> None:
    api = _open("S3a-multiplicative-goal.smanp")
    result = api.synthesize()
    assert result["scores"]["MurderHouse"] < 1e-9
    assert result["ranks"][-1]["name"] == "MurderHouse"
    assert result["ranks"][0]["name"] == "HonestHouse"


def test_s3b_gated_goal_soft_veto() -> None:
    api = _open("S3b-gated-goal.smanp")
    result = api.synthesize()
    baseline = api.synthesize(api.decision.synthesizer_by_name("Baseline").id)
    assert result["scores"]["MurderHouse"] < 0.05
    assert result["ranks"][-1]["name"] == "MurderHouse"
    assert _other_order(result["scores"]) == _other_order(baseline["scores"])


pytestmark = pytest.mark.usefixtures("review_example_code")
