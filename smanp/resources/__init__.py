"""Packaged static assets (app icon, etc.)."""

from pathlib import Path

RESOURCES_DIR = Path(__file__).resolve().parent
APP_ICON_PATH = RESOURCES_DIR / "app-icon.png"
