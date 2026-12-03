"""Guard: SMAnp may only call pyanp entry points covered by the pyanp suite."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

SMANP_ROOT = Path(__file__).resolve().parents[1] / "smanp"
PYANP_TESTS = Path("/home/wjadams/Documents/github/pyanp/tests")

# Symbols SMAnp imports from pyanp, mapped to a pyanp test module that covers them.
COVERED: dict[str, str] = {
    "pyanp.priority.pri_eigen": "test_priority.py",
    "pyanp.priority.pri_llsm": "test_priority.py",
    "pyanp.priority.incon_std": "test_priority.py",
    "pyanp.priority.incon_gci": "test_priority.py",
    "pyanp.limitmatrix.calculus": "test_limitmatrix.py",
    "pyanp.limitmatrix.cesaro": "test_limitmatrix.py",
    "pyanp.limitmatrix.hiearhcy_formula": "test_limitmatrix.py",
    "pyanp.limitmatrix.limit_sinks": "test_limitmatrix.py",
    "pyanp.limitmatrix.limit_newhierarchy": "test_limitmatrix.py",
    "pyanp.limitmatrix.normalize": "test_limitmatrix.py",
    "pyanp.limitmatrix.priority_from_limit": "test_limitmatrix.py",
    "pyanp.rowsens.calcp0": "test_rowsens.py",
    "pyanp.rowsens.influence_marginal": "test_rowsens.py",
    "pyanp.rowsens.influence_rank": "test_rowsens.py",
    "pyanp.rowsens.row_adjust_priority": "test_rowsens.py",
    "pyanp.general.get_matrix": "test_exmat.py",
}


def _collect_pyanp_imports(root: Path) -> set[str]:
    found: set[str] = set()
    for path in root.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("pyanp"):
                for alias in node.names:
                    found.add(f"{node.module}.{alias.name}")
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.startswith("pyanp"):
                        found.add(alias.name)
    return found


@pytest.mark.calc
def test_smanp_pyanp_calls_are_covered() -> None:
    used = _collect_pyanp_imports(SMANP_ROOT)
    # Ignore submodule imports without a concrete symbol (handled via from-import).
    concrete = {u for u in used if u.count(".") >= 2}
    missing = sorted(concrete - set(COVERED))
    assert not missing, f"SMAnp calls uncovered pyanp APIs: {missing}"
    if PYANP_TESTS.is_dir():
        for symbol, test_mod in COVERED.items():
            if symbol not in concrete:
                continue
            assert (PYANP_TESTS / test_mod).is_file(), f"missing pyanp test module {test_mod} for {symbol}"
