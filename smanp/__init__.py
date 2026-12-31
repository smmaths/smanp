"""Saint Martin ANP — Agentic Analytic Network Process library, CLI, and desktop UI."""

import os
from typing import TYPE_CHECKING

# The legacy analysis registry imports Matplotlib's Qt canvas.
# With both PyQt6 and PySide6 installed, Matplotlib otherwise prefers PyQt6,
# while the desktop UI is PySide6. Keep one binding so chart widgets accept
# PySide parents and size policies.
os.environ["QT_API"] = "PySide6"

if TYPE_CHECKING:
    from smanp.library import DecisionAPI


def __getattr__(name: str):
    """Keep the plugin calculation API independent of the desktop registries."""
    if name == "DecisionAPI":
        from smanp.library import DecisionAPI

        return DecisionAPI
    raise AttributeError(name)


__all__ = ["DecisionAPI"]
__version__ = "0.2.3"
