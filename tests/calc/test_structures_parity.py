"""No-op structures vs pyanp calculus parity."""

from __future__ import annotations

import numpy as np
import pytest
from pyanp.limitmatrix import calculus, priority_from_limit

from smanp.library import DecisionAPI
from smanp.synthesis.stepwise import NodeSpec, stepwise_limit

pytestmark = pytest.mark.calc


def test_noop_interpreter_matches_pyanp_calculus() -> None:
    mat = np.array(
        [
            [0.0, 0.2, 0.3],
            [0.5, 0.0, 0.3],
            [0.5, 0.8, 0.4],
        ],
        dtype=float,
    )
    # Column-normalize
    mat = mat / mat.sum(axis=0, keepdims=True)
    specs = [NodeSpec(name=n, interpreter="x") for n in ("A", "B", "C")]
    limit, warnings = stepwise_limit(
        mat, specs, unscaled=mat, names=["A", "B", "C"], alt_indices=[1, 2]
    )
    assert not any("did not converge" in w for w in warnings)
    py = calculus(mat)
    assert np.allclose(priority_from_limit(limit), priority_from_limit(py), atol=1e-5)


def test_empty_model_synthesize_runs() -> None:
    api = DecisionAPI()
    api.new("Empty")
    api.add_alternative("A")
    api.add_alternative("B")
    result = api.synthesize()
    assert "scores" in result
    # No comparisons → zero (or equal) scores; synthesis must still return.
    assert set(result["scores"]) >= {"A", "B"}
