"""First-party prioritizer calculations through the public SDK."""

from pathlib import Path

import pytest

from smanp.plugin import calculate
from smanp.plugin.testing import comparison
from smanp.plugins.build import build_plugin
from smanp.plugins.loader import resolve_release
from smanp.storage.inspection import inspect_artifact

PROJECT = Path(__file__).resolve().parents[1] / "official" / "methods"


@pytest.fixture(scope="module")
def methods(tmp_path_factory):
    archive = build_plugin(PROJECT, tmp_path_factory.mktemp("fp") / "methods.smanpplugin")
    return resolve_release(inspect_artifact(archive))[0]


def answers(ids):
    a, b, c = ids
    return {
        "pairwise": {f"{a}|{b}": 3, f"{a}|{c}": 3, f"{b}|{c}": 1},
        "simplified": {f"{a}|{b}": 1, f"{a}|{c}": 1, f"{b}|{c}": 0},
        "direct": {a: 2, b: 3, c: 5},
        "ratings": {a: "poor", b: "fair", c: "good"},
        "ranking": [c, a, b],
        "ranking_ties": {a: 1, b: 2, c: 1},
    }


@pytest.mark.parametrize(
    "local, weights",
    [
        ("pairwise", (3, 1, 1)),
        ("simplified", (3, 1, 1)),
        ("direct", (2, 3, 5)),
        ("ratings", (1, 4, 8)),
        ("ranking", (2, 1, 3)),
        ("ranking_ties", (2, 1, 2)),
    ],
)
def test_first_party_matches_baseline(methods, local, weights):
    ids = ("electric", "hybrid", "diesel")
    ctx = comparison({key: key.title() for key in ids})
    object.__setattr__(
        ctx,
        "rating_scales",
        {"poor": 0.1, "fair": 0.4, "good": 0.8},
    )
    result = calculate(
        methods[local](),
        answers(ids)[local],
        ctx,
        settings={"prefer": 3.0, "strongly_prefer": 7.0} if local == "simplified" else None,
        capability_id=f"smmaths.methods:{local}",
    )
    expected = [weight / sum(weights) for weight in weights]
    assert result.status == "ready"
    assert [result.priorities[key] for key in ids] == pytest.approx(expected)
