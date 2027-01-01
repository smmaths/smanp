"""Build from the installed host and check the published release metadata."""

import json
from pathlib import Path

import pytest

from smanp.plugins.build import build_plugin
from smanp.plugins.check import check_target
from smanp.storage.inspection import inspect_artifact

ROOT = Path(__file__).resolve().parents[1]
CATALOG = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))


def test_one_entry_per_project():
    assert CATALOG["format"] == 1
    rows = CATALOG["plugins"]
    expected = {
        str(p.parent.relative_to(ROOT).as_posix())
        for p in ROOT.glob("*/pyproject.toml")
    }
    assert {row["path"] for row in rows} == expected
    assert len(rows) == len(expected) == len({row["id"] for row in rows})


@pytest.mark.parametrize("row", CATALOG["plugins"], ids=lambda row: row["id"])
def test_archive_matches_catalog(row, tmp_path):
    project = ROOT / row["path"]
    archive = build_plugin(project, tmp_path / "candidate.smanpplugin")
    for target in (project, archive):
        findings = check_target(target)
        assert findings["ok"], findings
    artifact = inspect_artifact(archive)
    for key in ("id", "name", "api", "version"):
        assert row[key] == artifact.manifest[key]
    assert row["capabilities"] == artifact.manifest["data_versions"]
    assert row["digest"] == artifact.digest
