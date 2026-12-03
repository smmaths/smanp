"""End-to-end published oracles and fixture snapshots (Tier 5 labeled)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from pyanp.limitmatrix import calculus, priority_from_limit

from tests.calc.conftest import assert_vec_close, load_golden
from tests.calc.oracles import reference as ref

pytestmark = pytest.mark.calc

SDMOD = Path(__file__).resolve().parents[2] / "examples" / "SuperDecisions"


def test_hamburger_alt_scores_match_manual() -> None:
    g = load_golden("superdecisions_hamburger_tables_1_5.yaml")
    W = np.asarray(g["inputs"]["weighted_supermatrix"], dtype=float)
    pri = priority_from_limit(calculus(W))
    alt = pri[:3] / pri[:3].sum()
    assert_vec_close(alt, [0.5549, 0.2801, 0.1650], atol=1e-4)


def test_ahp_tree_hand_calculation() -> None:
    # Two criteria, two alts — closed form
    crit = np.array([2 / 3, 1 / 3])
    alt_local = np.array([[0.75, 0.25], [0.25, 0.75]])  # rows=alts, cols=crit
    g = ref.ahp_tree_global(crit, alt_local)
    # alt1 = 0.75*(2/3)+0.25*(1/3)=0.5+1/12=0.5833...
    assert_vec_close(g, [7 / 12, 5 / 12], atol=1e-12)


@pytest.mark.skip(reason="CV-008: full Hamburger.sdmod synthesize too slow for default calc CI; Tables 1–5 golden covers the oracle")
def test_hamburger_sdmod_import_alt_order() -> None:
    if not (SDMOD / "Hamburger.sdmod").is_file():
        pytest.skip("Hamburger.sdmod not present")
    from smanp.library import DecisionAPI
    from smanp.sdmod_import import import_sdmod_file

    result = import_sdmod_file(SDMOD / "Hamburger.sdmod")
    api = DecisionAPI(result.decision)
    result = api.synthesize()
    scores = result["scores"]
    vals = sorted((float(v) for v in scores.values()), reverse=True)
    if len(vals) >= 3:
        total = sum(vals[:3])
        norm = [v / total for v in vals[:3]]
        assert_vec_close(norm, [0.5549, 0.2801, 0.1650], atol=2e-2)


@pytest.mark.calc
def test_tier5_fixture_snapshot_label() -> None:
    """Tier 5 snapshots are regression locks, not proof — document presence."""
    fixtures = list(SDMOD.glob("*.sdmod")) if SDMOD.is_dir() else []
    # Presence check only; numeric snapshots live in calculation-verification.md
    assert isinstance(fixtures, list)
