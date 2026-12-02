from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QLabel,
    QMenu,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)


def add_button(tooltip: str = "Add") -> QToolButton:
    """Circular + control for the top-right of a list section header."""
    btn = QToolButton()
    btn.setObjectName("addButton")
    btn.setText("+")
    btn.setToolTip(tooltip)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    btn.setAutoRaise(True)
    return btn


def enable_cross_links(label: QLabel, on_activated) -> None:
    """Make ``label`` handle in-app ``<a href>`` jumps (idempotent)."""
    label.setTextFormat(Qt.TextFormat.RichText)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
    label.setOpenExternalLinks(False)
    if getattr(label, "_cross_links_wired", False):
        return
    label.linkActivated.connect(on_activated)
    label._cross_links_wired = True  # type: ignore[attr-defined]


class PillChooser(QWidget):
    """Labeled chooser that matches the method pill (soft green pill + menu)."""

    currentIndexChanged = Signal(int)
    linkActivated = Signal(str)

    def __init__(
        self,
        label: str = "",
        *,
        grow: bool = False,
        link_href: str | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._items: list[tuple[str, object]] = []
        self._index = -1
        self._blocked = False
        self._link_href = link_href

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(4)

        caption = label.upper() if label else ""
        if link_href and caption:
            self._label = QLabel(f'<a href="{link_href}">{caption}</a>')
            enable_cross_links(self._label, self.linkActivated.emit)
        else:
            self._label = QLabel(caption)
        self._label.setObjectName("cascadeLabel")
        self._label.setVisible(bool(label))
        root.addWidget(self._label)

        self._button = QPushButton("— ▾")
        self._button.setObjectName("pill")
        self._button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._button.setMinimumHeight(32)
        self._button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        if grow:
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            self.setMinimumWidth(160)
        else:
            self.setMinimumWidth(140)
        self._button.clicked.connect(self._open_menu)
        root.addWidget(self._button)

    def set_label(self, text: str) -> None:
        self._label.setText(text.upper())
        self._label.setVisible(bool(text))

    def clear(self) -> None:
        self._items.clear()
        self._index = -1
        self._sync_button()

    def addItem(self, text: str, userData=None) -> None:  # noqa: N802 — combo API
        self._items.append((text, userData))
        if self._index < 0:
            self._index = 0
            self._sync_button()
            if not self._blocked:
                self.currentIndexChanged.emit(0)

    def count(self) -> int:
        return len(self._items)

    def currentIndex(self) -> int:  # noqa: N802
        return self._index

    def currentText(self) -> str:  # noqa: N802
        if 0 <= self._index < len(self._items):
            return self._items[self._index][0]
        return ""

    def currentData(self):  # noqa: N802
        if 0 <= self._index < len(self._items):
            return self._items[self._index][1]
        return None

    def findData(self, data) -> int:  # noqa: N802
        for i, (_, item_data) in enumerate(self._items):
            if item_data == data:
                return i
        return -1

    def setCurrentIndex(self, index: int) -> None:  # noqa: N802
        if index < 0 or index >= len(self._items):
            if self._index != -1:
                self._index = -1
                self._sync_button()
                if not self._blocked:
                    self.currentIndexChanged.emit(-1)
            return
        if index == self._index:
            self._sync_button()
            return
        self._index = index
        self._sync_button()
        if not self._blocked:
            self.currentIndexChanged.emit(index)

    def blockSignals(self, block: bool) -> bool:  # noqa: N802
        prev = self._blocked
        self._blocked = block
        super().blockSignals(block)
        return prev

    def _sync_button(self) -> None:
        if 0 <= self._index < len(self._items):
            self._button.setText(f"{self._items[self._index][0]} ▾")
            self._button.setEnabled(True)
        elif self._items:
            self._button.setText("— ▾")
            self._button.setEnabled(True)
        else:
            self._button.setText("— ▾")
            self._button.setEnabled(False)

    def _open_menu(self) -> None:
        if not self._items:
            return
        menu = QMenu(self)
        for i, (text, data) in enumerate(self._items):
            act = menu.addAction(text)
            act.setData(i)
            act.setCheckable(True)
            act.setChecked(i == self._index)
        chosen = menu.exec(self._button.mapToGlobal(self._button.rect().bottomLeft()))
        if chosen is None:
            return
        self.setCurrentIndex(int(chosen.data()))
