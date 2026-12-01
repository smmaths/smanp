from __future__ import annotations

from pathlib import Path

from smanp.cli.main import main


def test_cli_init_and_info(tmp_path: Path) -> None:
    path = tmp_path / "demo.smanp"
    assert main(["init", str(path), "--name", "Demo"]) == 0
    assert path.exists()
    assert main(["info", str(path)]) == 0
    assert main(["add-alt", str(path), "Electric"]) == 0
    assert main(["methods"]) == 0


def test_cli_save_as_and_add_view_point(tmp_path: Path) -> None:
    path = tmp_path / "demo.smanp"
    dest = tmp_path / "demo-v2.smanp"
    assert main(["init", str(path), "--name", "Demo"]) == 0
    assert main(["save-as", str(path), str(dest), "--name", "Demo v2"]) == 0
    assert dest.exists()
    assert main(["add-view-point", str(dest), "Finance"]) == 0
    assert main(["info", str(dest)]) == 0
