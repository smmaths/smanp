"""Machine-local app preferences (defaults for new models, appearance, recents)."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication

from smanp.ui.styles import stylesheet_for
from smanp.ui.theme import (
    applying,
    ensure_system_scheme_listener,
    notify_theme_listeners,
    palette_for,
    resolve_scheme_from_hints,
    set_applying,
    set_current_tokens,
    tokens_for_scheme,
)

SETTINGS_ORG = "SaintMartinMathematics"
SETTINGS_APP = "SaintMartinANP"

RECENT_KEY = "recentFiles"
RECENT_MAX = 10

KEY_PREFER = "defaultPrefer"
KEY_STRONGLY = "defaultStronglyPrefer"
KEY_SUBNET_MODE = "defaultSubnetworkMode"
KEY_APPEARANCE = "appearance"

AppearanceMode = Literal["light", "dark", "system"]
SubnetworkMode = Literal["v1", "v2"]

DEFAULT_PREFER = 3.0
DEFAULT_STRONGLY = 7.0
DEFAULT_SUBNET_MODE: SubnetworkMode = "v2"
DEFAULT_APPEARANCE: AppearanceMode = "system"


class AppPreferences:
    """Read/write app defaults stored in QSettings."""

    def __init__(self, settings: QSettings | None = None) -> None:
        self._settings = settings or QSettings(SETTINGS_ORG, SETTINGS_APP)

    @property
    def settings(self) -> QSettings:
        return self._settings

    def default_prefer(self) -> float:
        raw = self._settings.value(KEY_PREFER, DEFAULT_PREFER)
        try:
            return float(raw)
        except (TypeError, ValueError):
            return DEFAULT_PREFER

    def set_default_prefer(self, value: float) -> None:
        self._settings.setValue(KEY_PREFER, float(value))

    def default_strongly_prefer(self) -> float:
        raw = self._settings.value(KEY_STRONGLY, DEFAULT_STRONGLY)
        try:
            return float(raw)
        except (TypeError, ValueError):
            return DEFAULT_STRONGLY

    def set_default_strongly_prefer(self, value: float) -> None:
        self._settings.setValue(KEY_STRONGLY, float(value))

    def default_subnetwork_mode(self) -> SubnetworkMode:
        raw = str(self._settings.value(KEY_SUBNET_MODE, DEFAULT_SUBNET_MODE) or DEFAULT_SUBNET_MODE)
        return "v1" if raw == "v1" else "v2"

    def set_default_subnetwork_mode(self, mode: SubnetworkMode) -> None:
        if mode not in ("v1", "v2"):
            raise ValueError("defaultSubnetworkMode must be v1 or v2")
        self._settings.setValue(KEY_SUBNET_MODE, mode)

    def appearance(self) -> AppearanceMode:
        raw = str(self._settings.value(KEY_APPEARANCE, DEFAULT_APPEARANCE) or DEFAULT_APPEARANCE).lower()
        if raw in ("light", "dark", "system"):
            return raw  # type: ignore[return-value]
        return DEFAULT_APPEARANCE

    def set_appearance(self, mode: AppearanceMode) -> None:
        if mode not in ("light", "dark", "system"):
            raise ValueError("appearance must be light, dark, or system")
        self._settings.setValue(KEY_APPEARANCE, mode)

    def recent_paths(self) -> list[str]:
        # Native QSettings often returns a bare str when only one path is stored.
        raw = self._settings.value(RECENT_KEY)
        if raw is None or raw == "":
            return []
        if isinstance(raw, str):
            return [raw]
        if isinstance(raw, (list, tuple)):
            return [str(p) for p in raw if p]
        try:
            return [str(p) for p in list(raw) if p]
        except TypeError:
            return []

    @staticmethod
    def friendly_path(path: str | Path) -> str:
        """Abbreviate ``$HOME`` as ``~`` for tooltips and disambiguating labels."""
        resolved = Path(path).expanduser()
        try:
            home = Path.home().resolve()
            resolved = resolved.resolve()
            if resolved == home or home in resolved.parents:
                return "~/" + resolved.relative_to(home).as_posix()
        except (OSError, RuntimeError, ValueError):
            pass
        return str(path)

    @classmethod
    def recent_menu_entries(cls, paths: list[str]) -> list[tuple[str, str, str]]:
        """Build Open Recent rows: ``(label, tooltip, path)``.

        Pattern used by Gedit / Origin / modern IDEs: lead with the file name so
        long folders do not hide it; put the full path on the tooltip. When two
        recents share a name, append an abbreviated parent folder to the label.
        """
        counts: dict[str, int] = {}
        names: list[str] = []
        for path in paths:
            name = Path(path).name or path
            names.append(name)
            counts[name] = counts.get(name, 0) + 1

        entries: list[tuple[str, str, str]] = []
        for path, name in zip(paths, names, strict=True):
            exists = Path(path).exists()
            label = name
            if not exists:
                label = f"{name} (missing)"
            elif counts[name] > 1:
                parent = Path(path).parent
                label = f"{name} — {cls.friendly_path(parent)}"
            tooltip = cls.friendly_path(path)
            entries.append((label, tooltip, path))
        return entries

    def remember_path(self, path: str | Path) -> None:
        resolved = str(Path(path).resolve())
        paths = [p for p in self.recent_paths() if p != resolved]
        paths.insert(0, resolved)
        self._settings.setValue(RECENT_KEY, paths[:RECENT_MAX])
        self._settings.sync()

    def clear_recents(self) -> None:
        self._settings.setValue(RECENT_KEY, [])
        self._settings.sync()

    def remove_recent(self, path: str) -> None:
        target = str(Path(path).resolve())
        paths = [p for p in self.recent_paths() if p != target and p != path]
        self._settings.setValue(RECENT_KEY, paths)
        self._settings.sync()

    def new_model_defaults(self) -> dict[str, float | str]:
        return {
            "prefer": self.default_prefer(),
            "strongly_prefer": self.default_strongly_prefer(),
            "subnetwork_mode": self.default_subnetwork_mode(),
        }


def _on_system_color_scheme_changed(_scheme: Qt.ColorScheme) -> None:
    """Re-resolve tokens when the OS theme changes and preference is System."""
    if applying():
        return
    if AppPreferences().appearance() != "system":
        return
    apply_appearance("system")


def apply_appearance(mode: AppearanceMode | None = None, app: QApplication | None = None) -> None:
    """Apply Light/Dark/System: Fusion scheme, QPalette, and application QSS.

    Tokens come from mocks/theme-explorer.html. System writes ColorScheme.Unknown
    and reads the resolved platform scheme for token selection.
    """
    prefs = AppPreferences()
    chosen = mode if mode is not None else prefs.appearance()
    application = app or QApplication.instance()
    if application is None:
        return

    set_applying(True)
    try:
        application.setStyle("Fusion")
        hints = QGuiApplication.styleHints()
        if chosen == "light":
            hints.setColorScheme(Qt.ColorScheme.Light)
            scheme = "light"
        elif chosen == "dark":
            hints.setColorScheme(Qt.ColorScheme.Dark)
            scheme = "dark"
        else:
            hints.setColorScheme(Qt.ColorScheme.Unknown)
            scheme = resolve_scheme_from_hints()

        tokens = tokens_for_scheme(scheme)
        set_current_tokens(tokens)
        application.setPalette(palette_for(tokens))
        application.setStyleSheet(stylesheet_for(tokens))
        ensure_system_scheme_listener(_on_system_color_scheme_changed)
    finally:
        set_applying(False)

    notify_theme_listeners()
