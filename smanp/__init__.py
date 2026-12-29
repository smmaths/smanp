"""Saint Martin ANP — Agentic Analytic Network Process library, CLI, and desktop UI."""

import os

# Analysis plugins import Matplotlib's Qt canvas while the package loads.
# With both PyQt6 and PySide6 installed, Matplotlib otherwise prefers PyQt6,
# while the desktop UI is PySide6. Keep one binding so chart widgets accept
# PySide parents and size policies.
os.environ["QT_API"] = "PySide6"

from smanp.library import DecisionAPI

__all__ = ["DecisionAPI"]
__version__ = "0.1.0"
