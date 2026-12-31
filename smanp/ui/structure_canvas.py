from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QKeyEvent, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsLineItem,
    QGraphicsPathItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QGraphicsView,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from smanp.library import DecisionAPI
from smanp.model.network import COMBINER_KINDS, COMBINER_TRIVIAL, Cluster, Connection
from smanp.model.decision import FORMULA_BINDINGS, FORMULA_INVERT_MODES
from smanp.ui.theme import qcolor
from smanp.ui.widgets import add_button, enable_cross_links

FADED_LINK_ALPHA = 0.07
HEADER_HEIGHT = 28
ARROW_SIZE = 9.0
HANDLE_WIDTH = 16
CONTENT_WIDTH = 200
CLUSTER_WIDTH = HANDLE_WIDTH + CONTENT_WIDTH
MENU_BTN = 22
SUBNET_BADGE = 12


@dataclass(frozen=True)
class CanvasColors:
    """Structure canvas paints; always built from current_tokens()."""

    header: dict[str, QColor]
    default_header: QColor
    link: QColor
    node_fill: QColor
    node_pen: QColor
    node_selected_fill: QColor
    node_selected_pen: QColor
    subnet_fill: QColor
    subnet_inverted: QColor
    subnet_empty: QColor
    handle_fill: QColor
    handle_pen: QColor
    handle_dot: QColor
    menu: QColor
    cluster_body: QColor
    cluster_border: QColor
    canvas: QColor
    ink: QColor


def canvas_colors() -> CanvasColors:
    return CanvasColors(
        header={
            "Benefits": qcolor("benefits"),
            "Costs": qcolor("costs"),
            "Alternatives": qcolor("alts"),
        },
        default_header=qcolor("score_track"),
        link=qcolor("line_strong"),
        node_fill=qcolor("paper"),
        node_pen=qcolor("line"),
        node_selected_fill=qcolor("accent_soft"),
        node_selected_pen=qcolor("accent"),
        subnet_fill=qcolor("accent"),
        subnet_inverted=qcolor("inverted"),
        subnet_empty=qcolor("surface"),
        handle_fill=qcolor("surface_2"),
        handle_pen=qcolor("line_strong"),
        handle_dot=qcolor("muted"),
        menu=qcolor("muted"),
        cluster_body=qcolor("surface"),
        cluster_border=qcolor("line_strong"),
        canvas=qcolor("canvas"),
        ink=qcolor("ink"),
    )


def point_on_rect_edge(rect: QRectF, toward: QPointF) -> QPointF:
    """Return the point on the axis-aligned rect boundary toward ``toward``."""
    cx, cy = float(rect.center().x()), float(rect.center().y())
    dx = float(toward.x()) - cx
    dy = float(toward.y()) - cy
    if abs(dx) < 1e-9 and abs(dy) < 1e-9:
        return QPointF(cx, cy)
    hw = float(rect.width()) / 2.0
    hh = float(rect.height()) / 2.0
    tx = hw / abs(dx) if abs(dx) > 1e-9 else float("inf")
    ty = hh / abs(dy) if abs(dy) > 1e-9 else float("inf")
    t = min(tx, ty)
    return QPointF(cx + t * dx, cy + t * dy)


def make_arrow_item(color: QColor, *, faded: bool = False) -> QGraphicsPathItem:
    """Static arrowhead: tip at local origin, pointing along +X.

    Geometry is created once. Drag only calls setPos/setRotation — rebuilding a
    QPainterPath or QPolygonF on every mouse move crashes PySide6 (none_dealloc).
    """
    path = QPainterPath()
    path.moveTo(0.0, 0.0)
    path.lineTo(-ARROW_SIZE, ARROW_SIZE * 0.55)
    path.lineTo(-ARROW_SIZE, -ARROW_SIZE * 0.55)
    path.closeSubpath()
    item = QGraphicsPathItem(path)
    item.setBrush(QBrush(color))
    item.setPen(QPen(Qt.PenStyle.NoPen))
    item.setZValue(2)
    item.setTransformOriginPoint(0.0, 0.0)
    if faded:
        item.setOpacity(FADED_LINK_ALPHA)
    return item


def place_arrow(item: QGraphicsPathItem, tip: QPointF, from_pt: QPointF) -> None:
    """Aim a prebuilt arrow so its tip sits on ``tip``, pointing away from ``from_pt``."""
    dx = float(tip.x()) - float(from_pt.x())
    dy = float(tip.y()) - float(from_pt.y())
    if abs(dx) < 1e-9 and abs(dy) < 1e-9:
        return
    item.setPos(float(tip.x()), float(tip.y()))
    item.setRotation(math.degrees(math.atan2(dy, dx)))


def shorten_segment(start: QPointF, end: QPointF, trim: float) -> QPointF:
    """Move ``end`` toward ``start`` by ``trim`` pixels (for arrow clearance)."""
    sx, sy = float(start.x()), float(start.y())
    dx = float(end.x()) - sx
    dy = float(end.y()) - sy
    length = math.hypot(dx, dy)
    if length <= trim or length < 1e-6:
        return QPointF(sx, sy)
    t = (length - trim) / length
    return QPointF(sx + dx * t, sy + dy * t)


class NameLoopDialog(QDialog):
    """Create-and-repeat name dialog. Enter creates another; Cancel/Esc stops."""

    name_submitted = Signal(str)

    def __init__(self, title: str, prompt: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(prompt))
        self.edit = QLineEdit()
        self.edit.setClearButtonEnabled(True)
        layout.addWidget(self.edit)
        hint = QLabel("Enter creates and asks for another. Cancel or Esc to stop.")
        hint.setObjectName("sheetLead")
        layout.addWidget(hint)
        buttons = QDialogButtonBox()
        create_btn = buttons.addButton("Create", QDialogButtonBox.ButtonRole.AcceptRole)
        cancel_btn = buttons.addButton("Cancel", QDialogButtonBox.ButtonRole.RejectRole)
        # Cancel must not be auto-default — otherwise Enter in the field closes the dialog.
        create_btn.setAutoDefault(True)
        create_btn.setDefault(True)
        cancel_btn.setAutoDefault(False)
        cancel_btn.setDefault(False)
        create_btn.clicked.connect(self._submit)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        # Enter in the name field always creates (does not activate Cancel).
        self.edit.returnPressed.connect(self._submit)
        self.edit.setFocus()

    def _submit(self) -> None:
        name = self.edit.text().strip()
        if not name:
            return
        # Block re-entry if Create + returnPressed both fire for one Enter.
        if getattr(self, "_submitting", False):
            return
        self._submitting = True
        try:
            self.name_submitted.emit(name)
            self.edit.clear()
            self.edit.setFocus()
        finally:
            self._submitting = False


class ClusterHandleItem(QGraphicsRectItem):
    """Title-height grabber that drags the parent cluster."""

    def __init__(self, cluster_item: "ClusterItem") -> None:
        super().__init__(0, 0, HANDLE_WIDTH, HEADER_HEIGHT, cluster_item)
        self._cluster_item = cluster_item
        self._dragging = False
        self._last_scene = QPointF()
        c = canvas_colors()
        self.setBrush(QBrush(c.handle_fill))
        self.setPen(QPen(c.handle_pen, 1.0))
        self.setCursor(Qt.CursorShape.SizeAllCursor)
        self.setData(1, "handle")
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)
        self.setZValue(5)
        self._dots: list[QGraphicsEllipseItem] = []
        self._place_dots()

    def _place_dots(self) -> None:
        for dot in self._dots:
            if dot.scene():
                dot.scene().removeItem(dot)
            else:
                dot.setParentItem(None)
        self._dots.clear()
        cx = HANDLE_WIDTH / 2.0
        mid = HEADER_HEIGHT / 2.0
        dot_color = canvas_colors().handle_dot
        for dy in (-5.0, 0.0, 5.0):
            for dx in (-2.5, 2.5):
                dot = QGraphicsEllipseItem(-1.4, -1.4, 2.8, 2.8, self)
                dot.setPos(cx + dx, mid + dy)
                dot.setBrush(QBrush(dot_color))
                dot.setPen(QPen(Qt.PenStyle.NoPen))
                dot.setData(1, "handle")
                dot.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
                self._dots.append(dot)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._last_scene = event.scenePos()
            self._cluster_item.canvas.begin_cluster_drag()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._dragging:
            delta = event.scenePos() - self._last_scene
            self._last_scene = event.scenePos()
            self._cluster_item.setPos(self._cluster_item.pos() + delta)
            self._cluster_item.canvas._relayout_connections()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._dragging and event.button() == Qt.MouseButton.LeftButton:
            self._dragging = False
            self._cluster_item.canvas.end_cluster_drag(self._cluster_item)
            event.accept()
            return
        super().mouseReleaseEvent(event)


class EllipsisMenuItem(QGraphicsRectItem):
    """Small ··· control that opens a context menu without selecting for connect."""

    def __init__(
        self,
        parent: QGraphicsItem,
        canvas: "StructureCanvas",
        kind: str,
        target_id: str,
    ) -> None:
        super().__init__(0, 0, MENU_BTN, MENU_BTN, parent)
        self._canvas = canvas
        self._kind = kind
        self._target_id = target_id
        self.setBrush(QBrush(Qt.BrushStyle.NoBrush))
        self.setPen(QPen(Qt.PenStyle.NoPen))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setData(1, "menu")
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)
        self.setZValue(6)
        label = QGraphicsSimpleTextItem("···", self)
        font = QFont()
        font.setBold(True)
        font.setPointSize(11)
        label.setFont(font)
        label.setBrush(QBrush(canvas_colors().menu))
        label.setData(1, "menu")
        label.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        # Center the glyph in the hit box.
        br = label.boundingRect()
        label.setPos((MENU_BTN - br.width()) / 2, (MENU_BTN - br.height()) / 2 - 1)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._canvas.open_item_menu(self._kind, self._target_id, event.screenPos())
            event.accept()
            return
        super().mousePressEvent(event)


class ClusterItem(QGraphicsRectItem):
    def __init__(self, cluster: Cluster, canvas: "StructureCanvas") -> None:
        super().__init__(0, 0, CLUSTER_WIDTH, 40)
        self.cluster = cluster
        self.canvas = canvas
        # Moving is only via the title handle — body clicks select for connecting.
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, False)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges, True)
        c = canvas_colors()
        self.setBrush(QBrush(c.cluster_body))
        self.setPen(QPen(c.cluster_border, 1.2))
        self.setPos(cluster.x, cluster.y)
        self.handle = ClusterHandleItem(self)
        self.header = QGraphicsRectItem(HANDLE_WIDTH, 0, CONTENT_WIDTH, HEADER_HEIGHT, self)
        self.header.setBrush(QBrush(c.header.get(cluster.name, c.default_header)))
        self.header.setPen(QPen(Qt.PenStyle.NoPen))
        self.header.setData(1, "header")
        self.title = QGraphicsSimpleTextItem(cluster.name, self)
        self.title.setPos(HANDLE_WIDTH + 10, 7)
        self.title.setData(1, "header")
        self.title.setBrush(QBrush(c.ink))
        font = QFont()
        font.setBold(True)
        self.title.setFont(font)
        self.menu_btn = EllipsisMenuItem(self, canvas, "cluster", cluster.id)
        self.menu_btn.setPos(CLUSTER_WIDTH - MENU_BTN - 4, (HEADER_HEIGHT - MENU_BTN) / 2)
        self.node_items: list[QGraphicsRectItem] = []
        self.refresh_nodes()

    def refresh_nodes(self) -> None:
        for item in list(self.node_items):
            item.setParentItem(None)
            if item.scene():
                item.scene().removeItem(item)
        self.node_items.clear()
        y = 36
        selected = self.canvas._connect_sources
        mode = self.canvas.api.decision.subnetwork_mode
        v1_mode = mode == "v1"
        v2_mode = mode == "v2"
        c = canvas_colors()
        for node in self.cluster.nodes:
            box = QGraphicsRectItem(0, 0, CONTENT_WIDTH - 16, 28, self)
            box.setPos(HANDLE_WIDTH + 8, y)
            is_sel = node.id in selected
            has_subnet = False
            if v1_mode:
                has_subnet = node.id in self.canvas.api.decision.v1_subnetworks
            elif v2_mode:
                net = self.canvas.api.decision.network(self.canvas.network_id)
                has_subnet = any(
                    conn.source_node_id == node.id
                    and conn.id in self.canvas.api.decision.v2_subnetworks
                    for conn in net.connections
                )
            inverted = bool(node.is_inverted)
            box.setBrush(QBrush(c.node_selected_fill if is_sel else c.node_fill))
            if is_sel:
                pen = QPen(c.node_selected_pen, 1.6)
            elif inverted and not has_subnet:
                # Subtle red outline for inverted nodes without a subnetwork badge.
                pen = QPen(c.subnet_inverted, 1.6)
            else:
                pen = QPen(c.node_pen, 1.0)
            box.setPen(pen)
            box.setData(0, node.id)
            label = QGraphicsSimpleTextItem(node.name, box)
            label.setBrush(QBrush(c.ink))
            label.setPos(10, 7)
            EllipsisMenuItem(box, self.canvas, "node", node.id).setPos(
                CONTENT_WIDTH - 16 - MENU_BTN - 2, (28 - MENU_BTN) / 2
            )
            if has_subnet:
                badge = NodeSubnetBadge(node.id, True, inverted, self.canvas, box)
                badge.setPos(CONTENT_WIDTH - 16 - MENU_BTN - SUBNET_BADGE - 8, (28 - SUBNET_BADGE) / 2)
            elif v1_mode:
                badge = NodeSubnetBadge(node.id, False, False, self.canvas, box)
                badge.setPos(CONTENT_WIDTH - 16 - MENU_BTN - SUBNET_BADGE - 8, (28 - SUBNET_BADGE) / 2)
            self.node_items.append(box)
            y += 34
        height = max(40, y + 8)
        self.setRect(0, 0, CLUSTER_WIDTH, height)
        self.header.setRect(HANDLE_WIDTH, 0, CONTENT_WIDTH, HEADER_HEIGHT)
        # Emphasize header when every node in the cluster is a selected source.
        node_ids = {n.id for n in self.cluster.nodes}
        all_selected = bool(node_ids) and node_ids <= selected
        c = canvas_colors()
        base = c.header.get(self.cluster.name, c.default_header)
        if all_selected:
            self.header.setBrush(QBrush(QColor(c.node_selected_fill)))
            self.header.setPen(QPen(c.node_selected_pen, 1.6))
        else:
            self.header.setBrush(QBrush(base))
            self.header.setPen(QPen(Qt.PenStyle.NoPen))

    def itemChange(self, change, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            # Skip while handle-dragging: Qt is mid-setPos; sceneBoundingRect/setLine
            # here has caused Shiboken none_dealloc crashes. Mouse-move relayouts after.
            if not self.canvas._suppress_move and not self.canvas._dragging_cluster:
                self.canvas.on_cluster_moved(self.cluster.id, self.pos())
        return super().itemChange(change, value)

    def node_box(self, node_id: str) -> QGraphicsRectItem | None:
        for box in self.node_items:
            if box.data(0) == node_id:
                return box
        return None

    def node_center(self, node_id: str) -> QPointF:
        box = self.node_box(node_id)
        if box is not None:
            return box.mapToScene(box.rect().center())
        return self.mapToScene(QPointF(HANDLE_WIDTH + CONTENT_WIDTH / 2, 20))

    def node_edge_toward(self, node_id: str, toward: QPointF) -> QPointF:
        box = self.node_box(node_id)
        if box is None:
            return self.node_center(node_id)
        return point_on_rect_edge(box.sceneBoundingRect(), toward)


class JunctionItem(QGraphicsEllipseItem):
    def __init__(self, connection_id: str, filled: bool, canvas: "StructureCanvas") -> None:
        super().__init__(-8, -8, 16, 16)
        self.connection_id = connection_id
        self.canvas = canvas
        c = canvas_colors()
        self.setBrush(QBrush(c.subnet_fill if filled else c.subnet_empty))
        self.setPen(QPen(c.subnet_fill, 2))
        self.setZValue(10)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, True)
        self.setData(1, "subnet")

    def mouseDoubleClickEvent(self, event) -> None:
        self.canvas.open_connection_subnet(self.connection_id)
        super().mouseDoubleClickEvent(event)


class NodeSubnetBadge(QGraphicsEllipseItem):
    """v1 host-node subnetwork indicator (green=normal, red=inverted when filled)."""

    def __init__(
        self,
        node_id: str,
        filled: bool,
        inverted: bool,
        canvas: "StructureCanvas",
        parent=None,
    ) -> None:
        super().__init__(0, 0, SUBNET_BADGE, SUBNET_BADGE, parent)
        self.node_id = node_id
        self.canvas = canvas
        c = canvas_colors()
        fill = c.subnet_empty
        pen = c.subnet_fill
        if filled:
            fill = c.subnet_inverted if inverted else c.subnet_fill
            pen = fill
        self.setBrush(QBrush(fill))
        self.setPen(QPen(pen, 1.6))
        self.setZValue(7)
        self.setData(1, "subnet")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)

    def mouseDoubleClickEvent(self, event) -> None:
        self.canvas.open_node_subnet(self.node_id)
        event.accept()

    def mousePressEvent(self, event) -> None:
        # Consume so connect-mode left-click does not treat badge as the node.
        if event.button() == Qt.MouseButton.LeftButton:
            event.accept()
            return
        super().mousePressEvent(event)


class ConnectionVisual:
    """Scene items for one node-level connection (while sources are selected)."""

    def __init__(
        self,
        *,
        connection: Connection,
        src_cluster_id: str,
        faded: bool,
        filled_junction: bool,
        canvas: "StructureCanvas",
        show_junction: bool = True,
    ) -> None:
        self.connection = connection
        self.src_cluster_id = src_cluster_id
        self.faded = faded
        self.lines: list[QGraphicsLineItem] = []
        self.arrows: list[QGraphicsPathItem] = []
        self.junction: JunctionItem | None = None

        color = QColor(canvas_colors().link)
        if faded:
            color.setAlphaF(FADED_LINK_ALPHA)
        pen = QPen(color, 2)

        stem = QGraphicsLineItem()
        stem.setPen(pen)
        stem.setZValue(1)
        canvas.scene.addItem(stem)
        self.lines.append(stem)
        for _ in connection.dest_node_ids:
            spoke = QGraphicsLineItem()
            spoke.setPen(pen)
            spoke.setZValue(1)
            canvas.scene.addItem(spoke)
            self.lines.append(spoke)
            arrow = make_arrow_item(color, faded=faded)
            canvas.scene.addItem(arrow)
            self.arrows.append(arrow)
        if show_junction:
            self.junction = JunctionItem(connection.id, filled_junction, canvas)
            if faded:
                self.junction.setOpacity(FADED_LINK_ALPHA)
            canvas.scene.addItem(self.junction)

        self.layout(canvas)

    def layout(self, canvas: "StructureCanvas") -> None:
        src_item = canvas._cluster_items.get(self.src_cluster_id)
        dest_item = canvas._cluster_items.get(self.connection.dest_cluster_id)
        if src_item is None or dest_item is None:
            return
        start_center = src_item.node_center(self.connection.source_node_id)
        dest_centers = [dest_item.node_center(nid) for nid in self.connection.dest_node_ids]
        if not dest_centers or len(self.lines) != 1 + len(dest_centers):
            return
        if len(self.arrows) != len(dest_centers):
            return
        mid = QPointF(
            (start_center.x() + sum(p.x() for p in dest_centers) / len(dest_centers)) / 2,
            (start_center.y() + sum(p.y() for p in dest_centers) / len(dest_centers)) / 2,
        )
        start = src_item.node_edge_toward(self.connection.source_node_id, mid)
        self.lines[0].setLine(
            float(start.x()), float(start.y()), float(mid.x()), float(mid.y())
        )
        for line, arrow, nid in zip(
            self.lines[1:], self.arrows, self.connection.dest_node_ids
        ):
            tip = dest_item.node_edge_toward(nid, mid)
            shaft_end = shorten_segment(mid, tip, ARROW_SIZE * 0.85)
            line.setLine(
                float(mid.x()),
                float(mid.y()),
                float(shaft_end.x()),
                float(shaft_end.y()),
            )
            place_arrow(arrow, tip, mid)
        if self.junction is not None:
            self.junction.setPos(float(mid.x()), float(mid.y()))


class ClusterLinkVisual:
    """One overview link between two clusters, with arrows for each direction present."""

    def __init__(
        self,
        *,
        cluster_a_id: str,
        cluster_b_id: str,
        arrow_at_a: bool,
        arrow_at_b: bool,
        canvas: "StructureCanvas",
    ) -> None:
        self.cluster_a_id = cluster_a_id
        self.cluster_b_id = cluster_b_id
        self.arrow_at_a = arrow_at_a  # B → A
        self.arrow_at_b = arrow_at_b  # A → B

        color = QColor(canvas_colors().link)
        pen = QPen(color, 2)

        self.line = QGraphicsLineItem()
        self.line.setPen(pen)
        self.line.setZValue(1)
        canvas.scene.addItem(self.line)

        self.arrow_a: QGraphicsPathItem | None = None
        self.arrow_b: QGraphicsPathItem | None = None
        if arrow_at_a:
            self.arrow_a = make_arrow_item(color)
            canvas.scene.addItem(self.arrow_a)
        if arrow_at_b:
            self.arrow_b = make_arrow_item(color)
            canvas.scene.addItem(self.arrow_b)

        self.layout(canvas)

    def layout(self, canvas: "StructureCanvas") -> None:
        a_item = canvas._cluster_items.get(self.cluster_a_id)
        b_item = canvas._cluster_items.get(self.cluster_b_id)
        if a_item is None or b_item is None:
            return
        a_rect = a_item.sceneBoundingRect()
        b_rect = b_item.sceneBoundingRect()
        tip_a = point_on_rect_edge(a_rect, b_rect.center())
        tip_b = point_on_rect_edge(b_rect, a_rect.center())

        start = tip_a
        end = tip_b
        if self.arrow_at_a:
            start = shorten_segment(tip_b, tip_a, ARROW_SIZE * 0.85)
        if self.arrow_at_b:
            end = shorten_segment(tip_a, tip_b, ARROW_SIZE * 0.85)
        self.line.setLine(
            float(start.x()), float(start.y()), float(end.x()), float(end.y())
        )

        if self.arrow_a is not None:
            place_arrow(self.arrow_a, tip_a, tip_b)
        if self.arrow_b is not None:
            place_arrow(self.arrow_b, tip_b, tip_a)


class StructureCanvas(QWidget):
    changed = Signal()
    network_changed = Signal(str)
    goto_setup_alts = Signal()

    def __init__(self, api: DecisionAPI, parent=None) -> None:
        super().__init__(parent)
        self.api = api
        self.network_id = api.decision.root.id
        self._connect_sources: set[str] = set()
        self._cluster_items: dict[str, ClusterItem] = {}
        self._connection_visuals: list[ConnectionVisual | ClusterLinkVisual] = []
        self._suppress_move = False
        self._dragging_cluster = False

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        bar = QHBoxLayout()
        bar.setContentsMargins(16, 10, 16, 0)
        self.crumbs = QLabel()
        bar.addWidget(self.crumbs, stretch=1)
        mode_lab = QLabel("Subnetworks")
        mode_lab.setObjectName("sheetLead")
        bar.addWidget(mode_lab)
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("v2 · on connections", "v2")
        self.mode_combo.addItem("v1 · on nodes", "v1")
        self.mode_combo.setToolTip(
            "Choose whether subnetworks attach to nodes (v1) or node→cluster connections (v2)."
        )
        self.mode_combo.currentIndexChanged.connect(self._mode_changed)
        bar.addWidget(self.mode_combo)
        self.add_btn = add_button("Add cluster")
        self.add_btn.clicked.connect(self._add_clusters_loop)
        bar.addWidget(self.add_btn)
        self.net_interp_btn = add_button("Network interpreter…")
        self.net_interp_btn.setToolTip(
            "Optional Python interpreter applied to the global priority vector."
        )
        self.net_interp_btn.clicked.connect(self.edit_network_interpreter)
        bar.addWidget(self.net_interp_btn)
        root.addLayout(bar)
        self._loading_mode = False

        self.lead = QLabel()
        self.lead.setObjectName("sheetLead")
        self.lead.setContentsMargins(16, 4, 16, 4)
        self.lead.setWordWrap(True)
        enable_cross_links(self.lead, lambda _href: self.goto_setup_alts.emit())
        root.addWidget(self.lead)

        self.scene = QGraphicsScene(self)
        self.view = ClickableView(self.scene, self)
        self.view.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.view.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.view.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        root.addWidget(self.view, stretch=1)
        self.refresh()

    @property
    def linking(self) -> bool:
        """True while one or more source nodes are selected for connecting."""
        return bool(self._connect_sources)

    def set_network(self, network_id: str) -> None:
        self.network_id = network_id
        self._connect_sources.clear()
        self.refresh()
        self.network_changed.emit(network_id)

    def refresh(self) -> None:
        brush = QBrush(canvas_colors().canvas)
        self.scene.setBackgroundBrush(brush)
        self.view.setBackgroundBrush(brush)
        self._suppress_move = True
        # Drop Python wrappers before scene.clear() so we don't double-free Qt items
        # (common crash after connection-mode visuals + stage switches).
        self._connection_visuals.clear()
        self._cluster_items.clear()
        self.scene.clear()
        net = self.api.decision.network(self.network_id)
        self._sync_mode_combo()
        self._update_crumbs()
        hide_alts = (
            self.api.decision.subnetwork_mode == "v1"
            and self.api.network_is_v1_control(self.network_id)
        )
        for cluster in net.clusters:
            if hide_alts and cluster.name == "Alternatives":
                continue
            item = ClusterItem(cluster, self)
            self.scene.addItem(item)
            self._cluster_items[cluster.id] = item

        node_cluster: dict[str, str] = {}
        for cid, item in self._cluster_items.items():
            for box in item.node_items:
                node_cluster[str(box.data(0))] = cid

        if self.linking:
            focus = self._connect_sources
            for conn in net.connections:
                if not conn.dest_node_ids:
                    continue
                src_cluster_id = node_cluster.get(conn.source_node_id)
                if src_cluster_id is None or conn.dest_cluster_id not in self._cluster_items:
                    continue
                involved = (
                    conn.source_node_id in focus
                    or bool(focus.intersection(conn.dest_node_ids))
                )
                faded = not involved
                filled = (
                    self.api.decision.subnetwork_mode == "v2"
                    and conn.id in self.api.decision.v2_subnetworks
                )
                # Connection-circle subnet UX is v2-only.
                show_junction = self.api.decision.subnetwork_mode == "v2"
                self._connection_visuals.append(
                    ConnectionVisual(
                        connection=conn,
                        src_cluster_id=src_cluster_id,
                        faded=faded,
                        filled_junction=filled,
                        canvas=self,
                        show_junction=show_junction,
                    )
                )
        else:
            # Aggregate node links into one overview edge per cluster pair.
            directed: set[tuple[str, str]] = set()
            for conn in net.connections:
                if not conn.dest_node_ids:
                    continue
                src_cluster_id = node_cluster.get(conn.source_node_id)
                if src_cluster_id is None or conn.dest_cluster_id not in self._cluster_items:
                    continue
                if src_cluster_id == conn.dest_cluster_id:
                    continue  # inner dependence is shown only while linking
                directed.add((src_cluster_id, conn.dest_cluster_id))

            pairs: dict[tuple[str, str], dict[str, bool]] = {}
            for src, dst in directed:
                lo, hi = (src, dst) if src < dst else (dst, src)
                entry = pairs.setdefault((lo, hi), {"to_lo": False, "to_hi": False})
                if src == lo and dst == hi:
                    entry["to_hi"] = True
                else:
                    entry["to_lo"] = True

            for (lo, hi), dirs in pairs.items():
                self._connection_visuals.append(
                    ClusterLinkVisual(
                        cluster_a_id=lo,
                        cluster_b_id=hi,
                        arrow_at_a=dirs["to_lo"],
                        arrow_at_b=dirs["to_hi"],
                        canvas=self,
                    )
                )
        self._suppress_move = False
        self._update_lead()

    def _relayout_connections(self) -> None:
        for visual in self._connection_visuals:
            visual.layout(self)

    def _sync_mode_combo(self) -> None:
        mode = self.api.decision.subnetwork_mode
        idx = self.mode_combo.findData(mode)
        if idx < 0:
            return
        self._loading_mode = True
        self.mode_combo.setToolTip(
            "Convert to a separate model" if self.api.has_any_subnetworks()
            else "Choose subnetwork mode"
        )
        self.mode_combo.setCurrentIndex(idx)
        self._loading_mode = False

    def _mode_changed(self, _index: int) -> None:
        if self._loading_mode:
            return
        mode = str(self.mode_combo.currentData())
        if mode == self.api.decision.subnetwork_mode:
            return
        if self.api.has_any_subnetworks():
            self._sync_mode_combo()
            self._convert_copy(mode)
            return
        label = "v1 (subnetworks on nodes)" if mode == "v1" else "v2 (subnetworks on connections)"
        msg = f"Switch this decision to {label}?"
        reply = QMessageBox.question(
            self,
            "Change subnetwork mode",
            msg,
            QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if reply != QMessageBox.StandardButton.Ok:
            self._sync_mode_combo()
            return
        self.api.set_subnetwork_mode(mode)
        self.changed.emit()
        self.refresh()

    def _convert_copy(self, mode: str) -> None:
        try:
            conversion = self.api.convert_subnetwork_mode(mode)
            dialog = QDialog(self)
            dialog.setWindowTitle(f"Create a separate {mode} model")
            layout = QVBoxLayout(dialog)
            layout.addWidget(QLabel(
                "Use the current model, including unsaved edits. The original stays open."
            ))
            report = QPlainTextEdit()
            report.setReadOnly(True)
            report.setPlainText("\n\n".join(conversion.approximations) or
                                "No approximations required.")
            layout.addWidget(report)
            buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
            buttons.button(QDialogButtonBox.Save).setText("Save new model…")
            buttons.accepted.connect(dialog.accept)
            buttons.rejected.connect(dialog.reject)
            layout.addWidget(buttons)
            dialog.resize(640, 380)
            if not dialog.exec():
                return
            base = self.api.path or Path(Path(self.api.decision.name).name or "model")
            path, _ = QFileDialog.getSaveFileName(
                self, "Save converted model", str(base.with_name(f"{base.stem}-{mode}.smanp")),
                "Saint Martin ANP (*.smanp)", options=QFileDialog.DontConfirmOverwrite,
            )
            if path:
                saved = conversion.save_new(path)
                QMessageBox.information(self, "Converted model saved", f"Saved {saved}")
        except FileExistsError:
            QMessageBox.warning(self, "Conversion", "Choose a new filename. No file was overwritten.")
        except (OSError, ValueError, KeyError) as exc:
            QMessageBox.warning(self, "Cannot convert model", str(exc))

    def _update_crumbs(self) -> None:
        self.crumbs.setTextFormat(Qt.TextFormat.RichText)
        self.crumbs.setOpenExternalLinks(False)
        if not getattr(self, "_crumbs_connected", False):
            self.crumbs.linkActivated.connect(self._crumb_activated)
            self._crumbs_connected = True
        crumbs = self.api.network_breadcrumb(self.network_id)
        parts: list[str] = []
        for i, (nid, label) in enumerate(crumbs):
            safe = label.replace("&", "&amp;").replace("<", "&lt;")
            if i == len(crumbs) - 1:
                parts.append(f"<b>{safe}</b>")
            else:
                parts.append(f'<a href="{nid}">{safe}</a>')
        self.crumbs.setText(" / ".join(parts))

    def _update_lead(self) -> None:
        n = len(self._connect_sources)
        mode = self.api.decision.subnetwork_mode
        if self.api.network_is_v1_control(self.network_id) and mode == "v1":
            control_note = (
                ' Control network: <a href="#alts">alternatives</a> live in leaf '
                "subnetworks."
            )
        else:
            control_note = ""
        if n == 0:
            if mode == "v1":
                hint = (
                    "Left-click a node or cluster to connect from. "
                    "Double-click a node’s circle to open its subnetwork "
                    "(green = normal, red = inverted in formulas). "
                    "Drag a cluster by the handle in its title. Esc clears a selection."
                )
            else:
                hint = (
                    "Left-click a node or cluster to connect from. "
                    "While linking, double-click a connection circle for a subnetwork. "
                    "Drag a cluster by the handle in its title. Esc clears a selection."
                )
            self.lead.setText(hint + control_note)
        elif n == 1:
            self.lead.setText(
                "Source selected. Right-click a destination node or cluster. Esc clears."
                + control_note
            )
        else:
            self.lead.setText(
                f"{n} sources selected. Right-click a destination node or cluster. Esc clears."
                + control_note
            )

    def begin_cluster_drag(self) -> None:
        self._dragging_cluster = True

    def end_cluster_drag(self, item: ClusterItem) -> None:
        self._dragging_cluster = False
        if self._suppress_move:
            return
        self.api.move_cluster(
            item.cluster.id, item.pos().x(), item.pos().y(), network_id=self.network_id
        )
        self._relayout_connections()
        self.changed.emit()

    def on_cluster_moved(self, cluster_id: str, pos: QPointF) -> None:
        if self._suppress_move or self._dragging_cluster:
            return
        self.api.move_cluster(cluster_id, pos.x(), pos.y(), network_id=self.network_id)
        self._relayout_connections()
        self.changed.emit()

    def _next_cluster_pos(self) -> tuple[float, float]:
        net = self.api.decision.network(self.network_id)
        n = len(net.clusters)
        return 80.0 + (n % 5) * 36.0, 80.0 + (n % 5) * 36.0

    def _add_clusters_loop(self) -> None:
        dlg = NameLoopDialog("Add cluster", "Cluster name", self)

        def on_name(name: str) -> None:
            x, y = self._next_cluster_pos()
            try:
                self.api.add_cluster(name, x=x, y=y, network_id=self.network_id)
            except ValueError as exc:
                QMessageBox.warning(dlg, "Add cluster", str(exc))
                return
            self.changed.emit()
            self.refresh()

        dlg.name_submitted.connect(on_name)
        dlg.exec()

    def _add_nodes_loop(self, cluster_id: str) -> None:
        net = self.api.decision.network(self.network_id)
        try:
            cluster = net.cluster(cluster_id)
        except KeyError:
            return
        dlg = NameLoopDialog("Add node", f"Node name in “{cluster.name}”", self)

        def on_name(name: str) -> None:
            try:
                self.api.add_node(cluster_id, name, network_id=self.network_id)
            except ValueError as exc:
                QMessageBox.warning(dlg, "Add node", str(exc))
                return
            self.changed.emit()
            self.refresh()

        dlg.name_submitted.connect(on_name)
        dlg.exec()

    def open_item_menu(self, kind: str, target_id: str, screen_pos) -> None:
        menu = QMenu(self)
        if kind == "cluster":
            menu.addAction("Edit…", lambda: self._edit_cluster(target_id))
            menu.addAction("Add node…", lambda: self._add_nodes_loop(target_id))
            menu.addSeparator()
            menu.addAction("Remove", lambda: self._remove_cluster(target_id))
        elif kind == "node":
            menu.addAction("Edit…", lambda: self._edit_node(target_id))
            menu.addAction(
                "Interpreter and combiner…",
                lambda: self._edit_node_structures(target_id),
            )
            try:
                _, node = self.api.decision.network(self.network_id).find_node(target_id)
                inverted = bool(node.is_inverted)
            except KeyError:
                inverted = False
            if inverted:
                menu.addAction(
                    "Mark not inverted",
                    lambda: self._set_node_inverted(target_id, False),
                )
            else:
                menu.addAction(
                    "Mark inverted",
                    lambda: self._set_node_inverted(target_id, True),
                )
            if self.api.decision.subnetwork_mode == "v1":
                has = target_id in self.api.decision.v1_subnetworks
                if has:
                    menu.addAction("Open subnetwork", lambda: self.open_node_subnet(target_id))
                    menu.addAction(
                        "Remove subnetwork…",
                        lambda: self._remove_node_subnet(target_id),
                    )
                else:
                    menu.addAction(
                        "Add subnetwork",
                        lambda: self.open_node_subnet(target_id),
                    )
            menu.addSeparator()
            menu.addAction("Remove", lambda: self._remove_node(target_id))
        else:
            return
        menu.exec(screen_pos.toPoint() if hasattr(screen_pos, "toPoint") else screen_pos)

    def _edit_cluster(self, cluster_id: str) -> None:
        try:
            cluster = self.api.decision.network(self.network_id).cluster(cluster_id)
        except KeyError:
            return
        name, ok = QInputDialog.getText(self, "Edit cluster", "Name", text=cluster.name)
        if not ok or not name.strip() or name.strip() == cluster.name:
            return
        try:
            self.api.rename_cluster(cluster_id, name.strip(), network_id=self.network_id)
        except ValueError as exc:
            QMessageBox.warning(self, "Edit cluster", str(exc))
            return
        self.changed.emit()
        self.refresh()

    def _remove_cluster(self, cluster_id: str) -> None:
        try:
            cluster = self.api.decision.network(self.network_id).cluster(cluster_id)
        except KeyError:
            return
        reply = QMessageBox.question(
            self,
            "Remove cluster",
            f"Remove cluster “{cluster.name}” and its nodes?",
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        try:
            self.api.remove_cluster(cluster_id, network_id=self.network_id)
        except ValueError as exc:
            QMessageBox.warning(self, "Remove cluster", str(exc))
            return
        # Drop any connect sources that lived in the removed cluster.
        self._connect_sources -= {n.id for n in cluster.nodes}
        self.changed.emit()
        self.refresh()

    def _edit_node(self, node_id: str) -> None:
        try:
            _, node = self.api.decision.network(self.network_id).find_node(node_id)
        except KeyError:
            return
        name, ok = QInputDialog.getText(self, "Edit node", "Name", text=node.name)
        if not ok or not name.strip() or name.strip() == node.name:
            return
        try:
            self.api.rename_node(node_id, name.strip(), network_id=self.network_id)
        except ValueError as exc:
            QMessageBox.warning(self, "Edit node", str(exc))
            return
        self.changed.emit()
        self.refresh()

    def _remove_node(self, node_id: str) -> None:
        try:
            _, node = self.api.decision.network(self.network_id).find_node(node_id)
        except KeyError:
            return
        reply = QMessageBox.question(
            self,
            "Remove node",
            f"Remove node “{node.name}”?",
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        try:
            self.api.remove_node(node_id, network_id=self.network_id)
        except ValueError as exc:
            QMessageBox.warning(self, "Remove node", str(exc))
            return
        self._connect_sources.discard(node_id)
        self.changed.emit()
        self.refresh()

    def _crumb_activated(self, href: str) -> None:
        if href == "root":
            self.set_network(self.api.decision.root.id)
            return
        if href in self.api.decision.networks:
            self.set_network(href)

    def open_connection_subnet(self, connection_id: str) -> None:
        if self.api.decision.subnetwork_mode != "v2":
            QMessageBox.information(
                self,
                "Subnetwork",
                "Connection subnetworks are used in v2 mode. Switch mode from the Structure toolbar.",
            )
            return
        try:
            child = self.api.create_subnetwork(connection_id=connection_id, network_id=self.network_id)
        except ValueError as exc:
            QMessageBox.warning(self, "Subnetwork", str(exc))
            return
        self.changed.emit()
        self.set_network(child.id)

    def open_node_subnet(self, node_id: str) -> None:
        if self.api.decision.subnetwork_mode != "v1":
            QMessageBox.information(
                self,
                "Subnetwork",
                "Node subnetworks are used in v1 mode. Switch mode from the Structure toolbar.",
            )
            return
        try:
            child = self.api.create_subnetwork(parent_node_id=node_id, network_id=self.network_id)
        except ValueError as exc:
            QMessageBox.warning(self, "Subnetwork", str(exc))
            return
        self.changed.emit()
        self.set_network(child.id)

    def _remove_node_subnet(self, node_id: str) -> None:
        try:
            _, node = self.api.decision.network(self.network_id).find_node(node_id)
        except KeyError:
            return
        reply = QMessageBox.question(
            self,
            "Remove subnetwork",
            f"Remove the subnetwork under “{node.name}”? The child network will be deleted if unused.",
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self.api.delete_subnetwork(parent_node_id=node_id)
        self.changed.emit()
        self.refresh()

    def _set_node_subnet_inverted(self, node_id: str, inverted: bool) -> None:
        self._set_node_inverted(node_id, inverted)

    def _set_node_inverted(self, node_id: str, inverted: bool) -> None:
        try:
            self.api.set_node_inverted(node_id, inverted, network_id=self.network_id)
        except (ValueError, KeyError) as exc:
            QMessageBox.warning(self, "Inverted", str(exc))
            return
        self.changed.emit()
        self.refresh()

    def _edit_node_structures(self, node_id: str) -> None:
        try:
            _, node = self.api.decision.network(self.network_id).find_node(node_id)
        except KeyError:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Interpreter and combiner — {node.name}")
        lay = QVBoxLayout(dlg)
        form = QFormLayout()
        interp = QPlainTextEdit()
        interp.setPlainText(node.interpreter)
        net = self.api.decision.network(self.network_id)
        if net.output and node_id in net.output.combiners.values():
            interp.setEnabled(False)
            interp.setPlaceholderText("Output nodes combine final child scores. Edit the combiner below.")
        else:
            interp.setPlaceholderText("Expression in x, or def interpret(x): ...")
        interp.setMinimumHeight(80)
        form.addRow("Interpreter", interp)
        kind = QComboBox()
        for k in COMBINER_KINDS:
            kind.addItem(k, k)
        idx = kind.findData(node.combiner or COMBINER_TRIVIAL)
        if idx >= 0:
            kind.setCurrentIndex(idx)
        form.addRow("Combiner", kind)
        expr = QPlainTextEdit()
        expr.setPlainText(node.combiner_expr)
        expr.setPlaceholderText("Custom: expression or def combine(inputs, raw, weights): ...")
        expr.setMinimumHeight(80)
        form.addRow("Combiner expr", expr)
        binding = QComboBox()
        binding.addItem("(synthesizer default)", "")
        for b in FORMULA_BINDINGS:
            binding.addItem(b, b)
        bidx = binding.findData(node.formula_binding or "")
        if bidx >= 0:
            binding.setCurrentIndex(bidx)
        form.addRow("Binding override", binding)
        invert = QComboBox()
        invert.addItem("(synthesizer default)", "")
        for m in FORMULA_INVERT_MODES:
            invert.addItem(m, m)
        iidx = invert.findData(node.formula_invert_mode or "")
        if iidx >= 0:
            invert.setCurrentIndex(iidx)
        form.addRow("Invert mode override", invert)
        lay.addLayout(form)
        err = QLabel("")
        err.setWordWrap(True)
        err.setStyleSheet("color: #b00020;")
        lay.addWidget(err)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        lay.addWidget(buttons)

        def on_save() -> None:
            try:
                b = binding.currentData()
                im = invert.currentData()
                self.api.set_node_combiner(
                    node_id,
                    str(kind.currentData()),
                    expr=expr.toPlainText(),
                    interpreter=interp.toPlainText(),
                    binding=b or None,
                    invert_mode=im or None,
                    network_id=self.network_id,
                )
            except (ValueError, KeyError, PermissionError) as exc:
                err.setText(str(exc))
                return
            self.changed.emit()
            self.refresh()
            dlg.accept()

        buttons.accepted.connect(on_save)
        buttons.rejected.connect(dlg.reject)
        dlg.exec()

    def edit_network_interpreter(self) -> None:
        net = self.api.decision.network(self.network_id)
        text, ok = QInputDialog.getMultiLineText(
            self,
            "Network interpreter",
            "Python expression in x (vector) or def interpret(x): …\n"
            "Available: unscaled_supermatrix, scaled_supermatrix, limit_matrix, names, idx, alts",
            net.interpreter,
        )
        if not ok:
            return
        try:
            self.api.set_network_interpreter(text, network_id=self.network_id)
        except PermissionError as exc:
            QMessageBox.warning(self, "Interpreter unchanged", str(exc))
            return
        self.changed.emit()
        self.refresh()

    def clear_connection_selection(self, *, refresh: bool = True) -> None:
        if not self._connect_sources:
            return
        self._connect_sources.clear()
        if refresh:
            self.refresh()

    def _is_linked(self, source_id: str, dest_id: str) -> bool:
        net = self.api.decision.network(self.network_id)
        try:
            dest_cluster, _ = net.find_node(dest_id)
        except KeyError:
            return False
        conn = net.connection_for(source_id, dest_cluster.id)
        return conn is not None and dest_id in conn.dest_node_ids

    def _toggle_link(self, source_id: str, dest_id: str) -> None:
        if source_id == dest_id:
            return
        if self._is_linked(source_id, dest_id):
            self.api.disconnect(source_id, dest_id, network_id=self.network_id)
        else:
            self.api.connect(source_id, dest_id, network_id=self.network_id)

    def _apply_dest_node(self, dest_id: str) -> None:
        if not self._connect_sources:
            return
        for source_id in list(self._connect_sources):
            self._toggle_link(source_id, dest_id)
        self.changed.emit()
        self.refresh()

    def _apply_dest_cluster(self, cluster_id: str) -> None:
        if not self._connect_sources:
            return
        cluster = self.api.decision.network(self.network_id).cluster(cluster_id)
        dest_ids = [n.id for n in cluster.nodes]
        if not dest_ids:
            return
        for source_id in list(self._connect_sources):
            targets = [d for d in dest_ids if d != source_id]
            if not targets:
                continue
            all_linked = all(self._is_linked(source_id, d) for d in targets)
            if all_linked:
                for dest_id in targets:
                    self.api.disconnect(source_id, dest_id, network_id=self.network_id)
            else:
                for dest_id in targets:
                    if not self._is_linked(source_id, dest_id):
                        self.api.connect(source_id, dest_id, network_id=self.network_id)
        self.changed.emit()
        self.refresh()

    def _set_sources(self, node_ids: set[str]) -> None:
        self._connect_sources = set(node_ids)
        self.refresh()
        self.view.setFocus(Qt.FocusReason.OtherFocusReason)

    def _hit_target(self, scene_pos: QPointF) -> tuple[str | None, str | None]:
        """Return ('node'|'header', id) for a connect click. Handle/menu hits return None."""
        item = self.scene.itemAt(scene_pos, self.view.transform())
        while item is not None:
            tag = item.data(1)
            if tag in ("handle", "menu", "subnet"):
                return None, None
            node_id = item.data(0)
            if node_id:
                return "node", str(node_id)
            if tag == "header":
                parent = item.parentItem()
                if isinstance(parent, ClusterItem):
                    return "header", parent.cluster.id
            if isinstance(item, ClusterItem):
                local = item.mapFromScene(scene_pos)
                if local.x() < HANDLE_WIDTH and local.y() <= HEADER_HEIGHT:
                    return None, None
                # Header or empty cluster body — select all nodes in the cluster.
                return "header", item.cluster.id
            item = item.parentItem()
        return None, None

    def handle_connection_click(self, scene_pos: QPointF, button: Qt.MouseButton) -> bool:
        """Handle left/right connect clicks. Returns True if consumed."""
        kind, target_id = self._hit_target(scene_pos)
        if kind is None or target_id is None:
            return False

        if button == Qt.MouseButton.LeftButton:
            if kind == "node":
                self._set_sources({target_id})
                return True
            if kind == "header":
                cluster = self.api.decision.network(self.network_id).cluster(target_id)
                self._set_sources({n.id for n in cluster.nodes})
                return True
        elif button == Qt.MouseButton.RightButton:
            if not self._connect_sources:
                self._update_lead()
                return True
            try:
                if kind == "node":
                    self._apply_dest_node(target_id)
                    return True
                if kind == "header":
                    self._apply_dest_cluster(target_id)
                    return True
            except ValueError as exc:
                QMessageBox.warning(self, "Edit connection", str(exc))
                self.refresh()
                return True
        return False


class ClickableView(QGraphicsView):
    def __init__(self, scene, canvas: StructureCanvas) -> None:
        super().__init__(scene)
        self._canvas = canvas
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)

    def mousePressEvent(self, event) -> None:
        if event.button() in (
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.RightButton,
        ):
            if self._canvas.handle_connection_click(
                self.mapToScene(event.position().toPoint()), event.button()
            ):
                event.accept()
                return
        super().mousePressEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self._canvas.clear_connection_selection()
            event.accept()
            return
        super().keyPressEvent(event)
