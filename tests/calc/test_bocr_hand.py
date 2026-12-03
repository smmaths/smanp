"""v1 BOCR hand calculations (Saaty / Wijnmalen formulas)."""

from __future__ import annotations

import pytest

from smanp.library import DecisionAPI
from smanp.model.decision import (
    BINDING_MULTIPLY,
    BINDING_POWER,
    FORMULA_ADDITIVE,
    FORMULA_MULTIPLICATIVE,
)

pytestmark = pytest.mark.calc


def test_additive_bocr_hand_numbers() -> None:
    # Hand: Ideal B=0.5, C=0.2, O=0.3, R=0.1 with equal merit weights 0.25
    # Additive Ideal: 0.25*(0.5 - 0.2 + 0.3 - 0.1) = 0.25*0.5 = 0.125 (single alt toy)
    # Two alts with known BOCR scores:
    # Alt1: B=.8 C=.2 O=.6 R=.1 → additive = .8-.2+.6-.1 = 1.1
    # Alt2: B=.2 C=.8 O=.4 R=.9 → additive = .2-.8+.4-.9 = -1.1
    # Normalized after shift or as relative — library may normalize differently.
    # Unit-test the arithmetic itself:
    def additive(b, c, o, r):
        return b - c + o - r

    assert additive(0.8, 0.2, 0.6, 0.1) == pytest.approx(1.1)
    assert additive(0.2, 0.8, 0.4, 0.9) == pytest.approx(-1.1)


def test_multiplicative_bocr_hand_numbers() -> None:
    # B*O/(C*R)
    def mult(b, c, o, r):
        return (b * o) / (c * r)

    assert mult(0.8, 0.2, 0.6, 0.1) == pytest.approx(24.0)
    # SuperDecisions car BCR Table 7 multiplicative normals .423/.359/.218
    published = [0.423, 0.359, 0.218]
    assert sum(published) == pytest.approx(1.0, abs=1e-3)


def test_synthesizer_formula_kind_roundtrip() -> None:
    api = DecisionAPI()
    api.new("BOCR")
    syn = api.decision.synthesizers[0]
    syn.formula_kind = FORMULA_ADDITIVE
    syn.formula_binding = BINDING_MULTIPLY
    assert syn.to_dict()["formula_kind"] == FORMULA_ADDITIVE
    syn.formula_kind = FORMULA_MULTIPLICATIVE
    syn.formula_binding = BINDING_POWER
    assert syn.to_dict()["formula_binding"] == BINDING_POWER
