from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, TYPE_CHECKING

if TYPE_CHECKING:
    from PySide6.QtWidgets import QWidget


class AnalysisType(ABC):
    """Plugin contract for every analysis (builtins and third-party)."""

    id: str
    name: str
    description: str
    requires_synthesizer: bool = True

    def default_options(self) -> dict[str, Any]:
        return {}

    def validate_options(self, options: dict[str, Any]) -> dict[str, Any]:
        return dict(options)

    @abstractmethod
    def run(
        self,
        api: Any,
        *,
        synthesizer_id: str | None,
        options: dict[str, Any],
    ) -> dict[str, Any]:
        """Return a JSON-serializable result payload. Never persisted."""

    def options_widget(
        self,
        api: Any,
        options: dict[str, Any],
        *,
        on_change,
        parent: QWidget | None = None,
    ) -> QWidget:
        from PySide6.QtWidgets import QLabel, QWidget

        w = QLabel("No options for this analysis.", parent)
        w.setObjectName("hintLabel")
        w.setWordWrap(True)
        return w

    def result_widget(
        self,
        api: Any,
        result: dict[str, Any] | None,
        *,
        expanded: bool,
        parent: QWidget | None = None,
    ) -> QWidget:
        from PySide6.QtWidgets import QLabel, QWidget

        text = "Run the analysis to see results." if result is None else str(result)
        w = QLabel(text, parent)
        w.setObjectName("hintLabel")
        w.setWordWrap(True)
        return w
