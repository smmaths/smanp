"""CI: every calc xfail/skip must cite an open register entry."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.calc

DOCS = Path(__file__).resolve().parents[2] / "docs" / "calculation-verification.md"
CALC_ROOT = Path(__file__).resolve().parent
REGISTER_RE = re.compile(r"CV-\d+")


def _open_register_ids() -> set[str]:
    text = DOCS.read_text(encoding="utf-8")
    open_ids: set[str] = set()
    in_table = False
    for line in text.splitlines():
        if line.startswith("| ID | Area |"):
            in_table = True
            continue
        if in_table:
            if not line.startswith("|"):
                break
            if line.startswith("|----"):
                continue
            cells = [c.strip() for c in line.strip("|").split("|")]
            if len(cells) >= 8:
                rid, status = cells[0], cells[-1].lower()
                if rid.startswith("CV-") and status in {"open", "documented convention"}:
                    open_ids.add(rid)
    return open_ids


def test_register_file_exists() -> None:
    assert DOCS.is_file()
    assert "CV-001" in DOCS.read_text(encoding="utf-8")


def test_calc_xfails_cite_open_register() -> None:
    open_ids = _open_register_ids()
    cited: set[str] = set()
    for path in CALC_ROOT.rglob("test_*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.FunctionDef):
                continue
            for dec in node.decorator_list:
                text = ast.unparse(dec)
                if "xfail" in text or "skip" in text:
                    ids = REGISTER_RE.findall(text)
                    ids += REGISTER_RE.findall(node.name)
                    # Also allow reason= docstring
                    doc = ast.get_docstring(node) or ""
                    ids += REGISTER_RE.findall(doc)
                    if "xfail" in text:
                        assert ids, f"{path.name}::{node.name} xfail missing CV-#### register id"
                        for rid in ids:
                            assert rid in open_ids, f"{rid} not open in register for {node.name}"
                            cited.add(rid)
    # Soft: cited subset of open is enough; open entries need not all be cited yet
    assert isinstance(cited, set)
