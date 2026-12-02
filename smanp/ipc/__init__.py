"""CLI ↔ desktop-window IPC for live (including unsaved) decision state."""

from smanp.ipc.client import call_open_window, find_open_window
from smanp.ipc.paths import normalize_package_path

__all__ = [
    "call_open_window",
    "find_open_window",
    "normalize_package_path",
]
