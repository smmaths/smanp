"""Route .smanp files that the OS hands to the running app.

macOS does not put the file in ``argv`` when Finder opens a document; Qt
delivers a ``QEvent.Type.FileOpen`` event to the ``QApplication`` instead.
Linux and Windows pass the path on the command line (see ``startup_model_path``).
Both routes end in :class:`FileOpenRouter`.
"""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QEvent, QObject


class FileOpenRouter(QObject):
    """Install on the QApplication; forwards open requests to the main window.

    Requests that arrive before :meth:`bind` (for example a Finder open
    during launch) are queued and replayed in order when bound.
    """

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._open_path: Callable[[str], None] | None = None
        self._pending: list[str] = []

    def bind(self, open_path: Callable[[str], None]) -> None:
        self._open_path = open_path
        pending, self._pending = self._pending, []
        for path in pending:
            open_path(path)

    def request(self, path: str) -> None:
        if self._open_path is None:
            self._pending.append(path)
        else:
            self._open_path(path)

    def eventFilter(self, watched: QObject | None, event: QEvent) -> bool:
        if event.type() == QEvent.Type.FileOpen:
            path = event.file()
            if path:
                self.request(path)
            return True
        return False
