from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QMouseEvent, QPainter, QPainterPath, QPaintEvent, QPixmap
from PySide6.QtWidgets import QLabel, QSizePolicy, QVBoxLayout, QWidget

from smanp.ui.theme import current_tokens, qcolor


class RailButton(QWidget):
    """Centered icon-over-label control; selected = flat glass wash + teal leading bar."""

    clicked = Signal()

    def __init__(self, label: str, icon: QIcon | QPixmap, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("railButton")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(64)
        self.setMinimumWidth(72)
        self._checked = False
        self._checkable = False
        self._auto_exclusive = False
        self._hovered = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 6, 4, 4)
        lay.setSpacing(3)
        lay.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)

        self.icon_label = QLabel()
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_label.setFixedSize(30, 30)
        self.icon_label.setScaledContents(False)
        self.icon_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        lay.addWidget(self.icon_label, alignment=Qt.AlignmentFlag.AlignHCenter)

        self.text_label = QLabel(label)
        self.text_label.setObjectName("railButtonLabel")
        self.text_label.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self.text_label.setWordWrap(True)
        self.text_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        lay.addWidget(self.text_label, alignment=Qt.AlignmentFlag.AlignHCenter)

        self.setIcon(icon)
        self._apply_style()

    def setCheckable(self, checkable: bool) -> None:
        self._checkable = checkable

    def setAutoExclusive(self, exclusive: bool) -> None:
        self._auto_exclusive = exclusive

    def setChecked(self, checked: bool) -> None:
        self._checked = checked
        self._apply_style()
        self.update()

    def isChecked(self) -> bool:
        return self._checked

    def setIcon(self, icon: QIcon | QPixmap) -> None:
        if isinstance(icon, QPixmap):
            pix = icon
        else:
            pix = icon.pixmap(30, 30)
        if pix.width() != 30 or pix.height() != 30:
            pix = pix.scaled(
                30,
                30,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        self.icon_label.setPixmap(pix)

    def enterEvent(self, event) -> None:  # noqa: ANN001 - Qt signature
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: ANN001 - Qt signature
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            if self._checkable:
                if self._auto_exclusive:
                    parent = self.parentWidget()
                    if parent is not None:
                        for child in parent.findChildren(RailButton):
                            if child is not self and child._auto_exclusive:
                                child.setChecked(False)
                self.setChecked(True)
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, 10.0, 10.0)
        tokens = current_tokens()
        accent = qcolor("accent", tokens)
        wash = qcolor("rail_ink_active", tokens)

        if self._checked:
            grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
            c0 = QColor(wash)
            c0.setAlpha(51)
            c1 = QColor(wash)
            c1.setAlpha(20)
            c2 = QColor(wash)
            c2.setAlpha(13)
            grad.setColorAt(0.0, c0)
            grad.setColorAt(0.45, c1)
            grad.setColorAt(1.0, c2)
            painter.fillPath(path, grad)
            rim = QColor(wash)
            rim.setAlpha(31)
            painter.setPen(rim)
            painter.drawPath(path)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(accent)
            bar = QRectF(0.0, 10.0, 3.0, max(8.0, self.height() - 20.0))
            painter.drawRoundedRect(bar, 1.5, 1.5)
        elif self._hovered:
            hover = QColor(wash)
            hover.setAlpha(15)
            painter.fillPath(path, hover)

    def _apply_style(self) -> None:
        # Color comes from the application stylesheet (railButtonLabel).
        self.setProperty("selected", self._checked)
        self.style().unpolish(self)
        self.style().polish(self)
        weight = "650" if self._checked else "500"
        self.text_label.setStyleSheet(
            f"font-size: 10px; font-weight: {weight}; background: transparent;"
        )
