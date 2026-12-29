from __future__ import annotations

from typing import Any

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)


def hint(text: str, parent: QWidget | None = None) -> QLabel:
    lbl = QLabel(text, parent)
    lbl.setObjectName("hintLabel")
    lbl.setWordWrap(True)
    return lbl


def kicker(text: str, parent: QWidget | None = None) -> QLabel:
    lbl = QLabel(text, parent)
    lbl.setObjectName("paneKicker")
    return lbl


def title(text: str, parent: QWidget | None = None) -> QLabel:
    lbl = QLabel(text, parent)
    lbl.setObjectName("sheetTitle")
    lbl.setWordWrap(True)
    return lbl


def lead(text: str, parent: QWidget | None = None) -> QLabel:
    lbl = QLabel(text, parent)
    lbl.setObjectName("sheetLead")
    lbl.setWordWrap(True)
    return lbl


class _StatFlow(QWidget):
    """Stat cards in a row that wraps when the results pane is narrow."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._cards: list[QWidget] = []
        self._gap = 8
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def add_card(self, card: QWidget) -> None:
        card.setParent(self)
        self._cards.append(card)
        self.updateGeometry()

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._place(max(width, 1), apply=False)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        if not self._cards:
            return QSize(0, 0)
        width = max(card.minimumSizeHint().width() for card in self._cards)
        height = self._place(width, apply=False)
        return QSize(width, height)

    def sizeHint(self) -> QSize:  # noqa: N802
        if not self._cards:
            return QSize(0, 0)
        width = sum(card.sizeHint().width() for card in self._cards)
        width += self._gap * (len(self._cards) - 1)
        height = max(card.sizeHint().height() for card in self._cards)
        return QSize(width, height)

    def resizeEvent(self, event) -> None:  # noqa: N802
        self._place(max(self.width(), 1), apply=True)
        super().resizeEvent(event)
        self.updateGeometry()

    def _card_size(self, card: QWidget, width: int) -> tuple[int, int]:
        hint = card.sizeHint()
        min_hint = card.minimumSizeHint()
        card_w = min(max(hint.width(), min_hint.width()), width)
        if card.hasHeightForWidth():
            card_h = max(card.heightForWidth(card_w), min_hint.height())
        else:
            card_h = max(hint.height(), min_hint.height())
        return card_w, card_h

    def _place(self, width: int, *, apply: bool) -> int:
        x = 0
        y = 0
        row_h = 0
        for card in self._cards:
            card_w, card_h = self._card_size(card, width)
            if x > 0 and x + card_w > width:
                x = 0
                y += row_h + self._gap
                row_h = 0
            if apply:
                card.setGeometry(QRect(x, y, card_w, card_h))
            x += card_w + self._gap
            row_h = max(row_h, card_h)
        return y + row_h


def stat_row(items: list[tuple[str, str]], parent: QWidget | None = None) -> QWidget:
    wrap = _StatFlow(parent)
    for key, val in items:
        frame = QFrame()
        frame.setObjectName("compareCol")
        frame.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        fl = QVBoxLayout(frame)
        fl.setContentsMargins(10, 10, 10, 10)
        k = QLabel(key)
        k.setObjectName("paneKicker")
        k.setWordWrap(True)
        fl.addWidget(k)
        v = QLabel(val)
        v.setStyleSheet("font-size: 18px; font-weight: 700;")
        v.setWordWrap(True)
        fl.addWidget(v)
        wrap.add_card(frame)
    return wrap


def simple_table(
    headers: list[str],
    rows: list[list[str]],
    parent: QWidget | None = None,
) -> QTableWidget:
    table = QTableWidget(len(rows), len(headers), parent)
    table.setHorizontalHeaderLabels(headers)
    table.verticalHeader().setVisible(False)
    table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
    table.setAlternatingRowColors(True)
    for r, row in enumerate(rows):
        for c, cell in enumerate(row):
            table.setItem(r, c, QTableWidgetItem(cell))
    table.resizeColumnsToContents()
    table.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    table.setMinimumWidth(120)
    table.horizontalHeader().setStretchLastSection(True)
    return table


class _SortItem(QTableWidgetItem):
    """QTableWidgetItem that sorts by UserRole when set, else by display text."""

    def __lt__(self, other: QTableWidgetItem) -> bool:  # type: ignore[override]
        left = self.data(Qt.ItemDataRole.UserRole)
        right = other.data(Qt.ItemDataRole.UserRole)
        if left is not None and right is not None:
            try:
                return float(left) < float(right)
            except (TypeError, ValueError):
                pass
        return self.text() < other.text()


def sortable_table(
    headers: list[str],
    rows: list[list[Any]],
    *,
    numeric_columns: set[int] | None = None,
    parent: QWidget | None = None,
) -> QTableWidget:
    """Table with clickable headers; numeric_columns sort by float value."""
    numeric_columns = numeric_columns or set()
    table = QTableWidget(len(rows), len(headers), parent)
    table.setHorizontalHeaderLabels(headers)
    table.verticalHeader().setVisible(False)
    table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    table.setAlternatingRowColors(True)
    table.setSortingEnabled(False)
    for r, row in enumerate(rows):
        for c, cell in enumerate(row):
            item = _SortItem()
            if c in numeric_columns:
                try:
                    val = float(cell)
                except (TypeError, ValueError):
                    val = 0.0
                    item.setText(str(cell))
                else:
                    item.setData(Qt.ItemDataRole.UserRole, val)
                    if isinstance(cell, str):
                        item.setText(cell)
                    else:
                        item.setText(f"{val:g}")
                item.setTextAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                )
            else:
                item.setText(str(cell))
            table.setItem(r, c, item)
    table.setSortingEnabled(True)
    table.resizeColumnsToContents()
    # Ignored: a wide column set must scroll inside the table, not widen the pane.
    table.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
    table.setMinimumWidth(120)
    table.horizontalHeader().setStretchLastSection(True)
    return table


class ScoreBarTrack(QWidget):
    """Priority bar with optional Monte Carlo error whiskers (low–high)."""

    def __init__(
        self,
        score: float,
        *,
        scale: float,
        low: float | None = None,
        high: float | None = None,
        color: str = "#0e6b56",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._score = float(score)
        self._scale = max(float(scale), 1e-12)
        self._low = None if low is None else float(low)
        self._high = None if high is None else float(high)
        self._color = color
        self.setMinimumHeight(10)
        self.setMaximumHeight(10)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = float(self.width())
        h = float(self.height())
        # Keep min/max caps inside the track so the results scrollbar cannot cover them.
        inset = 5.0
        track_w = max(1.0, w - 2.0 * inset)
        track = QRectF(inset, 0, track_w, h)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#ece8e0"))
        painter.drawRoundedRect(track, h / 2, h / 2)

        fill_w = max(0.0, min(1.0, self._score / self._scale)) * track_w
        if fill_w > 0:
            painter.setBrush(QColor(self._color))
            painter.drawRoundedRect(QRectF(inset, 0, fill_w, h), h / 2, h / 2)

        if self._low is not None and self._high is not None:
            lo = inset + max(0.0, min(1.0, self._low / self._scale)) * track_w
            hi = inset + max(0.0, min(1.0, self._high / self._scale)) * track_w
            if hi < lo:
                lo, hi = hi, lo
            cy = h / 2
            pen = QPen(QColor("#1a1a1a"))
            pen.setWidthF(1.5)
            painter.setPen(pen)
            painter.drawLine(QPointF(lo, cy), QPointF(hi, cy))
            cap = max(3.0, h * 0.7)
            painter.drawLine(QPointF(lo, cy - cap / 2), QPointF(lo, cy + cap / 2))
            painter.drawLine(QPointF(hi, cy - cap / 2), QPointF(hi, cy + cap / 2))
        painter.end()


def score_list(rows: list[dict[str, Any]], parent: QWidget | None = None) -> QWidget:
    wrap = QWidget(parent)
    wrap.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    wrap.setMinimumWidth(0)
    lay = QVBoxLayout(wrap)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(0)
    has_new = any(r.get("new_score") is not None for r in rows)
    max_score = max((float(r.get("score", 0.0)) for r in rows), default=1.0) or 1.0
    for r in rows:
        if r.get("high") is not None:
            max_score = max(max_score, float(r["high"]))
        if r.get("new_score") is not None:
            max_score = max(max_score, float(r["new_score"]))
    if has_new:
        lay.addWidget(hint("Grey = original synthesizer · Green = after focus p→1"))
    for i, row in enumerate(rows):
        item = QWidget()
        grid = QVBoxLayout(item)
        grid.setContentsMargins(0, 8, 0, 8)
        top = QHBoxLayout()
        rank = QLabel(str(row.get("rank", i + 1)))
        rank.setObjectName("rankBadge")
        rank.setAlignment(Qt.AlignmentFlag.AlignCenter)
        top.addWidget(rank)
        name = QLabel(str(row.get("name", "")))
        name.setStyleSheet("font-weight: 650;")
        name.setWordWrap(True)
        name.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        name.setMinimumWidth(0)
        top.addWidget(name, stretch=1)
        score = float(row.get("score", 0.0))
        if row.get("new_score") is not None:
            val = QLabel(f"{score:.2f} → {float(row['new_score']):.2f}")
        elif row.get("low") is not None and row.get("high") is not None:
            val = QLabel(f"{score:.2f}  [{float(row['low']):.2f}–{float(row['high']):.2f}]")
        else:
            val = QLabel(f"{score:.2f}")
        val.setStyleSheet("font-weight: 700;")
        val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(val)
        grid.addLayout(top)
        if row.get("new_score") is not None:
            grid.addWidget(ScoreBarTrack(score, scale=max_score, color="#9a948a"))
            grid.addWidget(ScoreBarTrack(float(row["new_score"]), scale=max_score, color="#0e6b56"))
        else:
            grid.addWidget(
                ScoreBarTrack(
                    score,
                    scale=max_score,
                    low=row.get("low"),
                    high=row.get("high"),
                )
            )
        lay.addWidget(item)
    lay.addStretch(1)
    return wrap


def form_box(parent: QWidget | None = None) -> tuple[QWidget, QFormLayout]:
    w = QWidget(parent)
    lay = QFormLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(10)
    return w, lay
