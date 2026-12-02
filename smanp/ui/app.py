from __future__ import annotations

import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from smanp.branding import PRODUCT_NAME
from smanp.resources import APP_ICON_PATH
from smanp.ui.main_window import MainWindow
from smanp.ui.preferences import apply_appearance


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or sys.argv)
    # Remember the real launcher before rewriting argv[0] for the window manager,
    # so report agent prompts can point at the sibling ``smanp`` CLI.
    from smanp.reports.cli_path import remember_running_binary

    remember_running_binary(argv[0] if argv else None)
    # So Linux docks/taskbars associate with smanp.desktop instead of "python3".
    if argv:
        argv[0] = "smanp-ui"
    app = QApplication(argv)
    app.setOrganizationName("SaintMartinMathematics")
    app.setApplicationName(PRODUCT_NAME)
    app.setApplicationDisplayName(PRODUCT_NAME)
    app.setDesktopFileName("smanp")
    apply_appearance(app=app)
    icon = QIcon(str(APP_ICON_PATH))
    app.setWindowIcon(icon)
    window = MainWindow()
    window.setWindowIcon(icon)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
