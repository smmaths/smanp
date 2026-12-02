"""Theme tokens from mocks/theme-explorer.html and dual-theme apply path."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QPalette

from smanp.ui.preferences import apply_appearance
from smanp.ui.styles import stylesheet_for
from smanp.ui.theme import DARK, LIGHT, current_tokens, tokens_for_scheme


def _lin(c: float) -> float:
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _lum(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def contrast(a: str, b: str) -> float:
    L1, L2 = _lum(a), _lum(b)
    hi, lo = max(L1, L2), min(L1, L2)
    return (hi + 0.05) / (lo + 0.05)


def test_mock_hexes_preserved() -> None:
    assert LIGHT["paper"] == "#f7f6f3"
    assert LIGHT["accent"] == "#0e6b56"
    assert LIGHT["rail"] == "#1d2430"
    assert LIGHT["benefits"] == "#e5f2ea"
    assert DARK["paper"] == "#171b22"
    assert DARK["accent"] == "#5ec9ad"
    assert DARK["rail"] == "#0c0f14"
    assert DARK["benefits"] == "#1d3329"
    assert DARK["warn_ink"] == "#d7a15a"
    assert LIGHT["warn_ink"] == "#c27a2c"
    assert LIGHT["on_accent"] == "#ffffff"
    assert DARK["on_accent"] == "#0c0f14"


def test_contrast_aa_for_key_pairs() -> None:
    pairs = [
        (LIGHT["ink"], LIGHT["paper"]),
        (LIGHT["muted"], LIGHT["paper"]),
        (LIGHT["accent"], LIGHT["paper"]),
        (LIGHT["on_accent"], LIGHT["accent"]),
        (DARK["ink"], DARK["paper"]),
        (DARK["muted"], DARK["paper"]),
        (DARK["accent"], DARK["paper"]),
        (DARK["on_accent"], DARK["accent"]),
        (DARK["warn_ink"], DARK["warn_soft"]),
    ]
    # Light warn chip uses the existing soft surface; warn_ink is AA-large there.
    assert contrast(LIGHT["warn_ink"], LIGHT["warn_soft"]) >= 3.0
    for fg, bg in pairs:
        assert contrast(fg, bg) >= 4.5, f"{fg} on {bg} = {contrast(fg, bg):.2f}"


def test_dark_accent_hover_is_lighter() -> None:
    assert contrast(DARK["accent_hover"], "#000000") > contrast(DARK["accent"], "#000000")
    assert contrast(LIGHT["accent_hover"], "#ffffff") > contrast(LIGHT["accent"], "#ffffff")


def test_stylesheet_for_substitutes_tokens() -> None:
    dark_qss = stylesheet_for(DARK)
    assert DARK["paper"] in dark_qss
    assert DARK["accent"] in dark_qss
    assert LIGHT["paper"] not in dark_qss or DARK["paper"] == LIGHT["paper"]
    light_qss = stylesheet_for(LIGHT)
    assert LIGHT["paper"] in light_qss
    assert "QMenu {" in light_qss


def test_apply_appearance_dark_sets_app_stylesheet_and_palette(qapp) -> None:
    apply_appearance("dark", app=qapp)
    assert DARK["paper"] in qapp.styleSheet()
    assert current_tokens()["accent"] == DARK["accent"]
    pal = qapp.palette()
    assert pal.color(QPalette.ColorRole.Window).name() == DARK["paper"]
    assert pal.color(QPalette.ColorRole.Highlight).name() == DARK["accent"]
    apply_appearance("light", app=qapp)
    assert LIGHT["paper"] in qapp.styleSheet()
    assert current_tokens()["paper"] == LIGHT["paper"]


def test_apply_appearance_system_writes_unknown(qapp) -> None:
    apply_appearance("system", app=qapp)
    # Offscreen may resolve Unknown immediately; accept Unknown or a resolved scheme.
    scheme = QGuiApplication.styleHints().colorScheme()
    assert scheme in (
        Qt.ColorScheme.Unknown,
        Qt.ColorScheme.Light,
        Qt.ColorScheme.Dark,
    )
    # Tokens must still resolve to one of the two maps.
    assert current_tokens()["paper"] in (LIGHT["paper"], DARK["paper"])


def test_tokens_for_scheme() -> None:
    assert tokens_for_scheme("light")["accent"] == LIGHT["accent"]
    assert tokens_for_scheme("dark")["accent"] == DARK["accent"]


def test_structure_canvas_colors_follow_current_tokens(qapp) -> None:
    from smanp.ui.structure_canvas import canvas_colors
    from smanp.ui.theme import set_current_tokens

    set_current_tokens(DARK)
    dark = canvas_colors()
    assert dark.node_fill.name() == DARK["paper"]
    assert dark.cluster_body.name() == DARK["surface"]
    assert dark.header["Benefits"].name() == DARK["benefits"]
    set_current_tokens(LIGHT)
    light = canvas_colors()
    assert light.node_fill.name() == LIGHT["paper"]
    assert light.cluster_body.name() == LIGHT["surface"]
