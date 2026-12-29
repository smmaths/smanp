"""Shared scroll-area gutter so a vertical scrollbar cannot cover content."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QScrollArea, QStyle, QWidget

# Breathing room between right-aligned values and the viewport or scrollbar.
SCROLL_EDGE_PAD = 6


def scrollbar_extent(widget: QWidget) -> int:
    metric = widget.style().pixelMetric(
        QStyle.PixelMetric.PM_ScrollBarExtent, None, widget
    )
    return max(int(metric), 12)


class _ScrollGutter(QObject):
    """Inset scrolled content when a vertical bar would cover the right edge."""

    def __init__(self, area: QScrollArea, pad: int) -> None:
        super().__init__(area)
        self._area = area
        self._pad = pad
        self._syncing = False
        area.installEventFilter(self)
        area.verticalScrollBar().rangeChanged.connect(self.sync)
        self.sync()

    def eventFilter(self, obj, event):  # noqa: N802
        if obj is self._area and event.type() in (
            QEvent.Type.Resize,
            QEvent.Type.Show,
            QEvent.Type.LayoutRequest,
        ):
            self.sync()
        return False

    def sync(self, *_args) -> None:
        if self._syncing:
            return
        area = self._area
        inner = area.widget()
        if inner is None:
            return
        layout = inner.layout()
        if layout is None:
            return
        self._syncing = True
        try:
            base = getattr(inner, "_scroll_gutter_base", None)
            if base is None:
                margins = layout.contentsMargins()
                base = (
                    margins.left(),
                    margins.top(),
                    margins.right(),
                    margins.bottom(),
                )
                inner._scroll_gutter_base = base
            left, top, right, bottom = base
            bar = area.verticalScrollBar()
            extent = scrollbar_extent(area)
            # Frameless areas usually shrink the viewport when the bar appears.
            # If they do not, the bar is drawn over the content and the gutter
            # has to reserve that width itself.
            reserved = max(0, area.width() - area.viewport().width())
            overlay = extent - reserved if bar.isVisible() and reserved < extent else 0
            layout.setContentsMargins(left, top, right + self._pad + overlay, bottom)
        finally:
            self._syncing = False


def install_scroll_gutter(area: QScrollArea, *, pad: int = SCROLL_EDGE_PAD) -> None:
    """Keep a scroll area's content clear of its vertical scrollbar.

    Call after ``setWidget``. Safe to call more than once on the same area.
    """
    if getattr(area, "_scroll_gutter", None) is not None:
        return
    area._scroll_gutter = _ScrollGutter(area, pad)
