from __future__ import annotations

import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from smanp.resources import APP_ICON_PATH
from smanp.ui.main_window import MainWindow


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or sys.argv)
    # So Linux docks/taskbars associate with smanp.desktop instead of "python3".
    if argv:
        argv[0] = "smanp-ui"
    app = QApplication(argv)
    app.setOrganizationName("SaintMartinMathematics")
    app.setApplicationName("Saint Martin ANP")
    app.setApplicationDisplayName("Saint Martin ANP")
    app.setDesktopFileName("smanp")
    icon = QIcon(str(APP_ICON_PATH))
    app.setWindowIcon(icon)
    window = MainWindow()
    window.setWindowIcon(icon)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
