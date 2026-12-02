from __future__ import annotations

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap, QColor
from PySide6.QtSvg import QSvgRenderer

_SVGS = {
    "setup": """<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><rect x="6" y="5" width="12" height="15" rx="2" fill="none" stroke="COLOR" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/><path d="M9 5V4.2A1.2 1.2 0 0 1 10.2 3h3.6A1.2 1.2 0 0 1 15 4.2V5" fill="none" stroke="COLOR" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/><path d="M9 11h6M9 14.5h4" fill="none" stroke="COLOR" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>""",
    "structure": """<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><circle cx="6.5" cy="8" r="2.1" fill="none" stroke="COLOR" stroke-width="1.7"/><circle cx="17.5" cy="8" r="2.1" fill="none" stroke="COLOR" stroke-width="1.7"/><circle cx="12" cy="17" r="2.1" fill="none" stroke="COLOR" stroke-width="1.7"/><path d="M8.4 8.7 10.3 15.2M15.6 8.7 13.7 15.2M8.6 8h6.8" fill="none" stroke="COLOR" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>""",
    "data": """<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><rect x="4.5" y="5" width="15" height="14" rx="2" fill="none" stroke="COLOR" stroke-width="1.7"/><path d="M4.5 10h15M12 10v9" fill="none" stroke="COLOR" stroke-width="1.7" stroke-linecap="round"/></svg>""",
    "synthesis": """<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><path d="M5.5 6.5h13L14.2 12.2V16.4l-4.4 1.8v-6z" fill="none" stroke="COLOR" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>""",
    "analysis": """<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><path d="M5 19V5.5M5 19h14" fill="none" stroke="COLOR" stroke-width="1.7" stroke-linecap="round"/><path d="M8.2 15.2 11.4 10.8l3 2.3L19 7.2" fill="none" stroke="COLOR" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>""",
    "reports": """<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><path d="M7 4h7.2L18 7.8V19a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z" fill="none" stroke="COLOR" stroke-width="1.7" stroke-linejoin="round"/><path d="M14 4v4h4M9 12.5h6M9 16h4" fill="none" stroke="COLOR" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>""",
}


def _default_rail_ink() -> str:
    from smanp.ui.theme import current_tokens

    return current_tokens()["rail_ink"]


def rail_pixmap(name: str, color: str | None = None, size: int = 30) -> QPixmap:
    """Rasterize a rail SVG at exact ``size``×``size`` logical pixels.

    Avoid device-pixel-ratio upscaling here: QLabel clips DPR pixmaps and only
    shows the upper-left quadrant.
    """
    if color is None:
        color = _default_rail_ink()
    svg = _SVGS[name].replace("COLOR", color)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter)
    painter.end()
    return pix


def rail_icon(name: str, color: str | None = None, size: int = 30) -> QIcon:
    return QIcon(rail_pixmap(name, color=color, size=size))


def avatar_pixmap(initials: str = "WA", size: int = 22) -> QPixmap:
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor("#d7b07a"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawEllipse(0, 0, size, size)
    painter.setPen(QColor("#1d2430"))
    painter.drawText(pix.rect(), Qt.AlignmentFlag.AlignCenter, initials)
    painter.end()
    return pix


def brand_pixmap(size: int = 30) -> QPixmap:
    """Product mark for the Configuration rail control."""
    from smanp.resources import APP_ICON_PATH

    src = QPixmap(str(APP_ICON_PATH))
    if src.isNull():
        return avatar_pixmap("SM", size=size)
    return src.scaled(
        size,
        size,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
