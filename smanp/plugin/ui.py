"""Optional Qt interfaces. Only desktop code should import this module."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from PySide6.QtWidgets import QWidget

from . import PriorityContext, PriorityResult


@dataclass(frozen=True)
class EditorActions:
    """Callbacks supplied by the host for a single comparison and view point."""

    commit: Callable[[Any], bool]
    commit_settings: Callable[[Any], bool]
    preview: Callable[[Any], PriorityResult]
    set_draft: Callable[[Any], None]
    clear: Callable[[], None]
    prompt: Callable[[bool], str] | None = None


class Editor(QWidget):
    def __init__(
        self,
        ctx: PriorityContext,
        actions: EditorActions,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.ctx = ctx
        self._actions = actions
        self._loading = True
        self.build()
        self._loading = False

    def build(self) -> None:
        """Create controls once."""
        raise NotImplementedError

    def load(self, payload: Any) -> None:
        """Populate controls from a draft, a judgment or None."""
        raise NotImplementedError

    def display(self, payload: Any) -> None:
        """Host entry point. Ignore writes triggered by widget change signals."""
        self._loading = True
        try:
            self.load(payload)
        finally:
            self._loading = False

    def commit(self, payload: Any) -> bool:
        return not self._loading and self._actions.commit(payload)

    def commit_settings(self, settings: Any) -> bool:
        return not self._loading and self._actions.commit_settings(settings)

    def set_draft(self, draft: Any) -> None:
        if not self._loading:
            self._actions.set_draft(draft)

    def clear(self) -> None:
        if not self._loading:
            self._actions.clear()

    def agent_prompt(self, *, all_stale: bool = False) -> str:
        if self._actions.prompt is None:
            raise ValueError("Prompt generation is unavailable")
        return self._actions.prompt(all_stale)

    def preview(self, payload: Any) -> PriorityResult:
        return self._actions.preview(payload)


class ResultView(QWidget):
    """Optional custom analysis display."""

    def show_result(self, result: dict[str, Any], expanded: bool) -> None:
        raise NotImplementedError
