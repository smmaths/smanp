from __future__ import annotations

import pytest

from smanp.branding import ORGANIZATION_NAME, PRODUCT_NAME, PRODUCT_TAGLINE
from smanp.cli.main import build_parser


def test_branding_constants() -> None:
    assert PRODUCT_NAME == "Saint Martin ANP"
    assert PRODUCT_TAGLINE == "Agentic Analytic Network Process"
    assert ORGANIZATION_NAME == "Saint Martin Mathematics"


def test_cli_help_description() -> None:
    parser = build_parser()
    assert PRODUCT_NAME in parser.description
    assert PRODUCT_TAGLINE in parser.description
    with pytest.raises(SystemExit) as exc:
        parser.parse_args(["--help"])
    assert exc.value.code == 0


def test_about_action_exists(qtbot) -> None:
    pytest.importorskip("PySide6")
    from PySide6.QtGui import QAction

    from smanp.ui.main_window import MainWindow

    win = MainWindow()
    qtbot.addWidget(win)
    found: QAction | None = None
    for action in win._menu_bar.actions():
        menu = action.menu()
        if menu is None:
            continue
        for sub in menu.actions():
            if sub.text() == f"About {PRODUCT_NAME}":
                found = sub
                break
        if found is not None:
            break
    assert found is not None
    assert found.menuRole() == QAction.MenuRole.AboutRole
