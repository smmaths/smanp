"""Shared light/dark chrome tokens from mocks/theme-explorer.html."""

from __future__ import annotations

from typing import Callable, Literal

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QPalette

SchemeName = Literal["light", "dark"]

# Callbacks notified after tokens are applied (painted widgets, rail icons).
_listeners: list[Callable[[], None]] = []
_current: dict[str, str] | None = None
_applying = False
_scheme_listener_connected = False


def _hex_to_rgb(value: str) -> tuple[int, int, int]:
    h = value.lstrip("#")
    if len(h) != 6:
        raise ValueError(f"expected #RRGGBB, got {value!r}")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _rgb_to_hex(r: int, g: int, b: int) -> str:
    return f"#{max(0, min(255, r)):02x}{max(0, min(255, g)):02x}{max(0, min(255, b)):02x}"


def _adjust(hex_color: str, factor: float) -> str:
    """Lighten (factor > 1) or darken (factor < 1) an opaque hex color."""
    r, g, b = _hex_to_rgb(hex_color)
    if factor >= 1.0:
        t = factor - 1.0
        r = int(r + (255 - r) * t)
        g = int(g + (255 - g) * t)
        b = int(b + (255 - b) * t)
    else:
        r = int(r * factor)
        g = int(g * factor)
        b = int(b * factor)
    return _rgb_to_hex(r, g, b)


def _with_derived(base: dict[str, str], *, dark: bool) -> dict[str, str]:
    tokens = dict(base)
    accent = tokens["accent"]
    if dark:
        tokens["accent_hover"] = _adjust(accent, 1.12)
        tokens["accent_pressed"] = _adjust(accent, 1.22)
        tokens["on_accent"] = "#0c0f14"
        tokens["warn_ink"] = "#d7a15a"
    else:
        tokens["accent_hover"] = _adjust(accent, 0.86)
        tokens["accent_pressed"] = _adjust(accent, 0.74)
        tokens["on_accent"] = "#ffffff"
        tokens["warn_ink"] = "#c27a2c"
    tokens["disabled_fill"] = tokens["chip_mute"]
    tokens["disabled_text"] = tokens["muted"]
    # Extra roles used by existing QSS that are not mock CSS vars.
    tokens.setdefault("danger", "#9b2c2c" if not dark else "#e08a8a")
    tokens.setdefault("likert_hover_border", "#9fc4b8" if not dark else tokens["accent_border"])
    tokens.setdefault("likert_checked_border", "#8fbfb0" if not dark else tokens["accent"])
    tokens.setdefault("line_dashed", "#cfc8bc" if not dark else tokens["line_strong"])
    tokens.setdefault("score_track", "#ece8e0" if not dark else tokens["surface_2"])
    tokens.setdefault("grip", "#b0a89c" if not dark else tokens["muted"])
    tokens.setdefault("note_bg", "#fff8e8" if not dark else tokens["warn_soft"])
    tokens.setdefault("note_border", "#ead9a8" if not dark else tokens["line_strong"])
    tokens.setdefault("note_ink", "#5c4b1a" if not dark else tokens["warn_ink"])
    tokens.setdefault("warn_chip_bg", "#f6edd9" if not dark else tokens["warn_soft"])
    tokens.setdefault("warn_chip_border", "#e5d5b0" if not dark else tokens["line_strong"])
    tokens.setdefault("warn_chip_ink", "#8a5a12" if not dark else tokens["warn_ink"])
    tokens.setdefault("lock_bg", "#eef3f8" if not dark else tokens["alts"])
    tokens.setdefault("lock_border", "#d5dee8" if not dark else tokens["line_strong"])
    tokens.setdefault("lock_ink", "#3d4a5c" if not dark else tokens["ink"])
    tokens.setdefault("pill_hover", "#d7ebe3" if not dark else tokens["accent_soft"])
    tokens.setdefault("nav_hover", "#ebe7e0" if not dark else tokens["surface_2"])
    tokens.setdefault("file_hover", "#fbfaf8" if not dark else tokens["surface_2"])
    tokens.setdefault("inverted", "#b42318")
    return tokens


# Exact values from mocks/theme-explorer.html (plus derived roles).
LIGHT = _with_derived(
    {
        "bg_page": "#e6e2d8",
        "paper": "#f7f6f3",
        "canvas": "#fbfaf7",
        "ink": "#1d2430",
        "muted": "#6e675f",
        "line": "#e2ddd4",
        "line_strong": "#d2ccc1",
        "surface": "#ffffff",
        "surface_2": "#f3f1eb",
        "accent": "#0e6b56",
        "accent_soft": "#e4f2ed",
        "accent_border": "rgba(14, 107, 86, 0.28)",
        "rail": "#1d2430",
        "rail_ink": "#c9c3b8",
        "rail_ink_active": "#ffffff",
        "rail_active_bg": "rgba(255, 255, 255, 0.1)",
        "benefits": "#e5f2ea",
        "costs": "#f8efe3",
        "alts": "#e6eef8",
        "danger_soft": "#f8e8e4",
        "ok_soft": "#e4f2ed",
        "warn_soft": "#f8efe3",
        "chip_mute": "#f0eeea",
        "focus": "rgba(14, 107, 86, 0.35)",
    },
    dark=False,
)

DARK = _with_derived(
    {
        "bg_page": "#0f1218",
        "paper": "#171b22",
        "canvas": "#12161d",
        "ink": "#ebe6dc",
        "muted": "#9a948a",
        "line": "#2a313c",
        "line_strong": "#3a4350",
        "surface": "#1e2430",
        "surface_2": "#262d3a",
        "accent": "#5ec9ad",
        "accent_soft": "rgba(94, 201, 173, 0.16)",
        "accent_border": "rgba(94, 201, 173, 0.35)",
        "rail": "#0c0f14",
        "rail_ink": "#9a948a",
        "rail_ink_active": "#ffffff",
        "rail_active_bg": "rgba(94, 201, 173, 0.16)",
        "benefits": "#1d3329",
        "costs": "#33291d",
        "alts": "#1d2838",
        "danger_soft": "#3a2420",
        "ok_soft": "rgba(94, 201, 173, 0.16)",
        "warn_soft": "#3a301d",
        "chip_mute": "#262d3a",
        "focus": "rgba(94, 201, 173, 0.4)",
    },
    dark=True,
)


def tokens_for_scheme(scheme: SchemeName) -> dict[str, str]:
    return DARK if scheme == "dark" else LIGHT


def qcolor(token_or_hex: str, tokens: dict[str, str] | None = None) -> QColor:
    """Resolve a token name or raw color string to QColor."""
    source = tokens if tokens is not None else current_tokens()
    raw = source.get(token_or_hex, token_or_hex)
    color = QColor(raw)
    if not color.isValid() and raw.startswith("rgba"):
        inner = raw[raw.find("(") + 1 : raw.rfind(")")]
        parts = [p.strip() for p in inner.split(",")]
        if len(parts) == 4:
            color = QColor(
                int(parts[0]),
                int(parts[1]),
                int(parts[2]),
                int(float(parts[3]) * 255),
            )
    return color


def current_tokens() -> dict[str, str]:
    return dict(_current or LIGHT)


def current_scheme() -> SchemeName:
    tokens = _current or LIGHT
    return "dark" if tokens.get("paper") == DARK["paper"] else "light"


def set_current_tokens(tokens: dict[str, str]) -> None:
    global _current
    _current = dict(tokens)


def add_theme_listener(callback: Callable[[], None]) -> None:
    if callback not in _listeners:
        _listeners.append(callback)


def remove_theme_listener(callback: Callable[[], None]) -> None:
    if callback in _listeners:
        _listeners.remove(callback)


def notify_theme_listeners() -> None:
    for callback in list(_listeners):
        callback()


def palette_for(tokens: dict[str, str]) -> QPalette:
    pal = QPalette()
    ink = QColor(tokens["ink"])
    muted = QColor(tokens["muted"])
    paper = QColor(tokens["paper"])
    surface = QColor(tokens["surface"])
    accent = QColor(tokens["accent"])
    on_accent = QColor(tokens["on_accent"])
    disabled_text = QColor(tokens["disabled_text"])
    disabled_fill = QColor(tokens["disabled_fill"])

    pal.setColor(QPalette.ColorRole.Window, paper)
    pal.setColor(QPalette.ColorRole.WindowText, ink)
    pal.setColor(QPalette.ColorRole.Base, surface)
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor(tokens["surface_2"]))
    pal.setColor(QPalette.ColorRole.Text, ink)
    pal.setColor(QPalette.ColorRole.Button, surface)
    pal.setColor(QPalette.ColorRole.ButtonText, ink)
    pal.setColor(QPalette.ColorRole.Highlight, accent)
    pal.setColor(QPalette.ColorRole.HighlightedText, on_accent)
    pal.setColor(QPalette.ColorRole.PlaceholderText, muted)
    pal.setColor(QPalette.ColorRole.ToolTipBase, surface)
    pal.setColor(QPalette.ColorRole.ToolTipText, ink)
    pal.setColor(QPalette.ColorRole.Link, accent)
    pal.setColor(QPalette.ColorRole.BrightText, on_accent)

    for group in (QPalette.ColorGroup.Disabled,):
        pal.setColor(group, QPalette.ColorRole.WindowText, disabled_text)
        pal.setColor(group, QPalette.ColorRole.Text, disabled_text)
        pal.setColor(group, QPalette.ColorRole.ButtonText, disabled_text)
        pal.setColor(group, QPalette.ColorRole.Base, disabled_fill)
        pal.setColor(group, QPalette.ColorRole.Button, disabled_fill)
        pal.setColor(group, QPalette.ColorRole.Highlight, QColor(tokens["line"]))
        pal.setColor(group, QPalette.ColorRole.HighlightedText, muted)
    return pal


def resolve_scheme_from_hints() -> SchemeName:
    hints = QGuiApplication.styleHints()
    scheme = hints.colorScheme()
    if scheme == Qt.ColorScheme.Dark:
        return "dark"
    return "light"


def applying() -> bool:
    return _applying


def set_applying(value: bool) -> None:
    global _applying
    _applying = value


def ensure_system_scheme_listener(handler: Callable[[Qt.ColorScheme], None]) -> None:
    """Connect colorSchemeChanged once for System preference follow."""
    global _scheme_listener_connected
    if _scheme_listener_connected:
        return
    hints = QGuiApplication.styleHints()
    hints.colorSchemeChanged.connect(handler)
    _scheme_listener_connected = True
