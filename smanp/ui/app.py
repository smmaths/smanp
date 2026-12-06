from __future__ import annotations

import sys

from PySide6.QtCore import QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from smanp.branding import PRODUCT_NAME
from smanp.resources import APP_ICON_PATH
from smanp.ui.file_open import FileOpenRouter
from smanp.ui.main_window import MainWindow
from smanp.ui.preferences import apply_appearance


def startup_model_path(args: list[str]) -> str | None:
    """First ``.smanp`` path in launch arguments (file association / CLI).

    ``args`` excludes the program name. Options (``-x``) and non-.smanp
    arguments are ignored.
    """
    for arg in args:
        if arg.startswith("-"):
            continue
        if arg.lower().endswith(".smanp"):
            return arg
    return None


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
    # macOS Finder "open document" arrives as a FileOpen event on the app.
    # Install before the window so launch-time opens are queued, not lost.
    router = FileOpenRouter(app)
    app.installEventFilter(router)
    apply_appearance(app=app)
    icon = QIcon(str(APP_ICON_PATH))
    app.setWindowIcon(icon)
    window = MainWindow()
    window.setWindowIcon(icon)
    window.show()
    router.bind(window.open_path)
    # Windows and Linux pass the file as an argument ("%1" / "%f").
    # app.arguments() has Qt's own options already stripped.
    startup_path = startup_model_path(app.arguments()[1:])
    if startup_path:
        QTimer.singleShot(0, lambda: router.request(startup_path))
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
