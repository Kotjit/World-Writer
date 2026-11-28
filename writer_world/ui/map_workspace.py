from __future__ import annotations

import uuid
from pathlib import Path

from PySide6.QtCore import Qt, Signal, QPointF, QRectF, QSize, QTimer, QByteArray
from PySide6.QtGui import QColor, QBrush, QPen, QPainter, QPainterPath, QPixmap, QTransform, QIcon
from PySide6.QtSvg import QSvgRenderer
from functools import lru_cache
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsItem,
    QGraphicsPixmapItem,
    QGraphicsLineItem,
    QGraphicsSimpleTextItem,
    QGraphicsScene,
    QGraphicsView,
    QMenu,
    QInputDialog,
    QCheckBox,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QHBoxLayout,
    QVBoxLayout,
    QWidget,
)

from ..theme import current_accent_color
from .dialogs import FramelessDialog, FramelessTextDialog, StudioFileDialog, StudioMessageDialog, StudioColorDialog


@lru_cache(maxsize=32)
def _map_pin_pixmap(color_name: str) -> QPixmap:
    """Render the dedicated 0.3.41 map thumbtack, tinting only its head."""
    color = QColor(color_name)
    if not color.isValid():
        color = QColor("#E84C62")
    asset = Path(__file__).resolve().parents[1] / "assets" / "icons" / "map_pin.svg"
    try:
        svg = asset.read_text(encoding="utf-8").replace("#E84C62", color.name())
    except OSError:
        return QPixmap()
    pixmap = QPixmap(48, 56)
    pixmap.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    if not renderer.isValid():
        return QPixmap()
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(painter, QRectF(0, 0, 48, 56))
    painter.end()
    return pixmap


def _contrasting_text_color(background: QColor) -> QColor:
    """Return pure black or white, whichever has the better WCAG contrast."""
    color = QColor(background)
    if not color.isValid():
        return QColor("#000000")

    def linear(channel: float) -> float:
        channel /= 255.0
        return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4

    luminance = (
        0.2126 * linear(color.red())
        + 0.7152 * linear(color.green())
        + 0.0722 * linear(color.blue())
    )
    black_contrast = (luminance + 0.05) / 0.05
    white_contrast = 1.05 / (luminance + 0.05)
    return QColor("#000000" if black_contrast >= white_contrast else "#FFFFFF")


class MapConnectionLabelItem(QGraphicsSimpleTextItem):
    """Compact colored label whose text always contrasts with its fill."""

    def __init__(self, text: str, color: QColor, parent=None):
        super().__init__(text, parent)
        self.background_color = QColor(color)
        self.setBrush(QBrush(_contrasting_text_color(self.background_color)))
        font = self.font()
        font.setBold(True)
        font.setPointSize(8)
        self.setFont(font)

    def boundingRect(self) -> QRectF:
        return super().boundingRect().adjusted(-6, -4, 6, 4)

    def paint(self, painter: QPainter, option, widget=None) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(QPen(self.background_color.darker(125), 0.7))
        painter.setBrush(QBrush(self.background_color))
        painter.drawRoundedRect(self.boundingRect(), 5, 5)
        super().paint(painter, option, widget)
        painter.restore()


class MapMarkerItem(QGraphicsItem):
    """Movable map tack; expands into a named tag only while hovered."""

    def __init__(self, data: dict, on_change, on_delete, on_rename, on_connect, on_color=None, parent=None):
        super().__init__(parent)
        self.marker_id = str(data.get("id") or uuid.uuid4().hex)
        self.title = str(data.get("title") or "Метка")
        self.kind = str(data.get("kind") or "location")
        self.on_change = on_change
        self.on_delete = on_delete
        self.on_rename = on_rename
        self.on_connect = on_connect
        self.on_color = on_color or (lambda _item: None)
        stored_color = QColor(str(data.get("color") or ""))
        self._custom_color = stored_color if stored_color.isValid() else None
        self._hovered = False
        self._show_label = False
        marker_x = float(data.get("x", 0.0))
        marker_y = float(data.get("y", 0.0))
        # In 0.3.31 coordinates were stored at the top-left of a 178×38 card.
        # Shift legacy markers to that card's center so the new pin tip keeps
        # the same geographic/map position.
        if data.get("coordinate_anchor") != "tip":
            marker_x += 89.0
            marker_y += 19.0
        self.setPos(marker_x, marker_y)
        self.setFlags(
            QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
            | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        self.setAcceptHoverEvents(True)
        self.setZValue(20)
        self.setToolTip("Минималистичная метка. Наведите курсор, чтобы увидеть название.")

    def _marker_color(self) -> QColor:
        if self._custom_color is not None:
            return QColor(self._custom_color)
        accent = current_accent_color()
        if self.kind == "character":
            return accent.lighter(112)
        if self.kind == "event":
            return QColor("#B17B4F")
        if self.kind == "item":
            return QColor("#9274AE")
        return accent

    def _expanded_width(self) -> float:
        # A bounded width keeps long names from covering an excessive part of the map.
        return max(74.0, min(224.0, len(self.title) * 7.1 + 26.0))

    def boundingRect(self) -> QRectF:
        # Scene coordinate is the pin tip; the caption is centered above it.
        if self._hovered or self._show_label:
            width = self._expanded_width()
            return QRectF(-width / 2 - 4, -61, width + 8, 63)
        # Include the selection halo around the pin head and shaft.
        return QRectF(-16, -35, 32, 36)

    def set_show_label(self, visible: bool) -> None:
        visible = bool(visible)
        if visible == self._show_label:
            return
        self.prepareGeometryChange()
        self._show_label = visible
        self.update()

    def set_marker_color(self, color: QColor) -> None:
        if color.isValid():
            self._custom_color = QColor(color)
            self.update()

    def _set_hovered(self, hovered: bool) -> None:
        hovered = bool(hovered)
        if hovered == self._hovered:
            return
        self.prepareGeometryChange()
        self._hovered = hovered
        self.update()

    def hoverEnterEvent(self, event) -> None:
        self._set_hovered(True)
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event) -> None:
        self._set_hovered(False)
        super().hoverLeaveEvent(event)

    def paint(self, painter: QPainter, option, widget=None) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        accent = self._marker_color()

        if self._hovered or self._show_label:
            # Floating caption centered above the marker, with a small pointer.
            width = self._expanded_width()
            tag = QRectF(-width / 2, -57, width, 21)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(8, 12, 18, 58))
            painter.drawRoundedRect(tag.translated(0, 2), 7, 7)
            painter.setPen(QPen(accent.darker(132), 0.9))
            painter.setBrush(QBrush(accent))
            painter.drawRoundedRect(tag, 7, 7)
            pointer = QPainterPath()
            pointer.moveTo(-4.0, -37.5)
            pointer.lineTo(0, -33.5)
            pointer.lineTo(4.0, -37.5)
            pointer.closeSubpath()
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(accent.darker(132)))
            painter.drawPath(pointer)
            font = painter.font()
            font.setBold(True)
            font.setPointSize(9)
            painter.setFont(font)
            label = painter.fontMetrics().elidedText(
                self.title, Qt.TextElideMode.ElideRight, int(tag.width() - 16)
            )
            painter.setPen(_contrasting_text_color(accent))
            painter.drawText(tag.adjusted(8, 0, -8, 0), Qt.AlignmentFlag.AlignCenter, label)

        # 0.3.41 thumbtack sprite; geographic coordinate remains at its tip.
        pin = _map_pin_pixmap(accent.name())
        if not pin.isNull():
            painter.drawPixmap(QRectF(-11, -26, 22, 26), pin, QRectF(pin.rect()))
        else:
            # Safe vector fallback if the optional SVG asset is unavailable.
            shaft = QPainterPath()
            shaft.moveTo(0, 0)
            shaft.lineTo(-3.3, -14)
            shaft.lineTo(3.3, -14)
            shaft.closeSubpath()
            painter.setPen(QPen(accent.darker(155), 1.0))
            painter.setBrush(QBrush(accent.darker(122)))
            painter.drawPath(shaft)
            painter.setPen(QPen(accent.darker(145), 1.1))
            painter.setBrush(QBrush(accent))
            painter.drawEllipse(QRectF(-8, -30, 16, 16))

        if self.isSelected():
            # Selection belongs to the pin itself. Do not frame the floating
            # caption: its hover/visibility state is independent of selection.
            painter.setPen(QPen(accent, 1.35, Qt.PenStyle.DashLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QRectF(-14, -31, 28, 32))
        painter.restore()

    def itemChange(self, change, value):
        result = super().itemChange(change, value)
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            self.on_change(self)
        return result

    def mouseDoubleClickEvent(self, event) -> None:
        self.on_rename(self)
        event.accept()

    def contextMenuEvent(self, event) -> None:
        menu = QMenu()
        connect_action = menu.addAction("Создать связь с другой меткой…")
        rename_action = menu.addAction("Переименовать метку")
        color_action = menu.addAction("Изменить цвет метки…")
        menu.addSeparator()
        delete_action = menu.addAction("Удалить метку")
        selected = menu.exec(event.screenPos())
        if selected == connect_action:
            self.on_connect(self)
        elif selected == rename_action:
            self.on_rename(self)
        elif selected == color_action:
            self.on_color(self)
        elif selected == delete_action:
            self.on_delete(self)
        event.accept()


class MapView(QGraphicsView):
    add_marker_requested = Signal(QPointF)

    def __init__(self, scene: QGraphicsScene, parent=None):
        super().__init__(scene, parent)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.refresh_theme()
        self.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.TextAntialiasing
            | QPainter.RenderHint.SmoothPixmapTransform
        )
        self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        self._middle_pan_position = None
        self._zoom = 1.0
        self._base_scale = 1.0
        self._min_zoom = 0.05
        self._max_zoom = 16.0

    def refresh_theme(self) -> None:
        app = QApplication.instance()
        dark = bool(app.property("writerWorldDarkTheme")) if app else False
        self._dark_theme = dark
        self.setBackgroundBrush(QColor("#20252B" if dark else "#E5E5E5"))
        self.viewport().update()

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        dark = bool(getattr(self, "_dark_theme", False))
        painter.fillRect(rect, QColor("#20252B" if dark else "#E5E5E5"))
        grid = 40
        left = int(rect.left()) - (int(rect.left()) % grid)
        top = int(rect.top()) - (int(rect.top()) % grid)
        minor_pen = QPen(QColor("#303740" if dark else "#D6D6D6"), 0.7)
        major_pen = QPen(QColor("#3A434E" if dark else "#C4C4C4"), 1.0)
        x = left
        while x < rect.right():
            painter.setPen(major_pen if x % (grid * 5) == 0 else minor_pen)
            painter.drawLine(x, int(rect.top()), x, int(rect.bottom()))
            x += grid
        y = top
        while y < rect.bottom():
            painter.setPen(major_pen if y % (grid * 5) == 0 else minor_pen)
            painter.drawLine(int(rect.left()), y, int(rect.right()), y)
            y += grid

    def wheelEvent(self, event) -> None:
        delta = event.angleDelta().y() or event.pixelDelta().y()
        if not delta:
            event.ignore()
            return
        factor = 1.15 if delta > 0 else 1 / 1.15
        new_zoom = max(self._min_zoom, min(self._max_zoom, self._zoom * factor))
        factor = new_zoom / self._zoom
        self._zoom = new_zoom
        self.scale(factor, factor)
        event.accept()

    def zoom(self, direction: int) -> None:
        factor = 1.15 if direction > 0 else 1 / 1.15
        new_zoom = max(self._min_zoom, min(self._max_zoom, self._zoom * factor))
        factor = new_zoom / self._zoom
        self._zoom = new_zoom
        self.scale(factor, factor)

    def fit_background(self, item: QGraphicsPixmapItem) -> None:
        """Fit the map image into the viewport and remember this as 100%."""
        self.resetTransform()
        self.fitInView(item, Qt.AspectRatioMode.KeepAspectRatio)
        self._base_scale = max(0.005, float(self.transform().m11()))
        self._zoom = 1.0

    def fit_scene(self, rect: QRectF | None = None) -> None:
        """Fit the canvas to the visible viewport and set it as the zoom baseline."""
        target = rect or self.scene().sceneRect()
        if target.isNull() or target.isEmpty() or self.viewport().width() <= 0 or self.viewport().height() <= 0:
            return
        self.resetTransform()
        self.fitInView(target, Qt.AspectRatioMode.KeepAspectRatio)
        self._base_scale = max(0.005, float(self.transform().m11()))
        self._zoom = 1.0

    def reset_zoom(self) -> None:
        self.setTransform(QTransform.fromScale(self._base_scale, self._base_scale))
        self._zoom = 1.0

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.MiddleButton:
            self._middle_pan_position = event.position().toPoint()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._middle_pan_position is not None:
            current = event.position().toPoint()
            delta = current - self._middle_pan_position
            self._middle_pan_position = current
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - delta.y())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.MiddleButton and self._middle_pan_position is not None:
            self._middle_pan_position = None
            self.unsetCursor()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.itemAt(event.position().toPoint()) is None:
            self.add_marker_requested.emit(self.mapToScene(event.position().toPoint()))
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def contextMenuEvent(self, event) -> None:
        item = self.itemAt(event.pos())
        # Right-clicking the map canvas opens an explicit action instead of
        # launching a naming dialog immediately. Marker items keep their own menu.
        if item is None or not isinstance(item, MapMarkerItem):
            menu = QMenu(self)
            create_marker_action = menu.addAction("Создать метку")
            chosen = menu.exec(event.globalPos())
            if chosen == create_marker_action:
                self.add_marker_requested.emit(self.mapToScene(event.pos()))
            event.accept()
            return
        super().contextMenuEvent(event)


class MapMarkerBrowserDialog(FramelessDialog):
    """Searchable list of all markers on the current project map."""

    def __init__(self, markers: list[MapMarkerItem], on_navigate, parent=None):
        super().__init__(parent, title="Браузер меток", object_name="mapMarkerBrowser")
        self.setModal(True)
        self.setMinimumSize(390, 430)
        self._on_navigate = on_navigate
        root = QVBoxLayout(self)
        root.setContentsMargins(1, 1, 1, 1)
        root.setSpacing(0)
        self.install_title_bar(root, "Браузер меток")
        content = QWidget(self)
        content.setObjectName("studioDialogContent")
        body = QVBoxLayout(content)
        body.setContentsMargins(16, 12, 16, 14)
        body.setSpacing(9)
        from PySide6.QtWidgets import QLabel, QLineEdit
        summary = QLabel(f"Все метки карты · {len(markers)}", content)
        summary.setObjectName("muted")
        body.addWidget(summary)
        self.search = QLineEdit(content)
        self.search.setObjectName("studioDialogInput")
        self.search.setPlaceholderText("Поиск метки…")
        self.search.setClearButtonEnabled(True)
        body.addWidget(self.search)
        self.items = QListWidget(content)
        self.items.setObjectName("mapMarkerBrowserList")
        for marker in sorted(markers, key=lambda item: item.title.casefold()):
            row = QListWidgetItem(marker.title)
            row.setData(Qt.ItemDataRole.UserRole, marker.marker_id)
            swatch = QPixmap(14, 14)
            swatch.fill(Qt.GlobalColor.transparent)
            swatch_painter = QPainter(swatch)
            swatch_painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            swatch_painter.setPen(QPen(marker._marker_color().darker(135), 0.8))
            swatch_painter.setBrush(QBrush(marker._marker_color()))
            swatch_painter.drawEllipse(QRectF(2, 2, 10, 10))
            swatch_painter.end()
            row.setIcon(QIcon(swatch))
            row.setToolTip(marker.title)
            self.items.addItem(row)
        body.addWidget(self.items, 1)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        go_button = QPushButton("Перейти к метке", content)
        go_button.setObjectName("studioDialogAccept")
        close_button = QPushButton("Закрыть", content)
        close_button.setObjectName("studioDialogCancel")
        buttons.addWidget(close_button)
        buttons.addWidget(go_button)
        body.addLayout(buttons)
        root.addWidget(content, 1)
        self.search.textChanged.connect(self._filter_items)
        self.items.itemDoubleClicked.connect(self._activate_item)
        go_button.clicked.connect(lambda: self._activate_item(self.items.currentItem()))
        close_button.clicked.connect(self.reject)

    def _filter_items(self, text: str) -> None:
        needle = str(text or "").casefold().strip()
        for index in range(self.items.count()):
            row = self.items.item(index)
            row.setHidden(needle not in row.text().casefold())
        current = self.items.currentItem()
        if current is not None and current.isHidden():
            self.items.setCurrentItem(None)
        if self.items.currentItem() is None:
            for index in range(self.items.count()):
                row = self.items.item(index)
                if not row.isHidden():
                    self.items.setCurrentItem(row)
                    break

    def _activate_item(self, row: QListWidgetItem | None) -> None:
        if row is None:
            return
        self._on_navigate(str(row.data(Qt.ItemDataRole.UserRole)))
        self.accept()


class MapWorkspace(QWidget):
    """Persistent map canvas with an optional background image and movable pins."""

    status_message = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.db = None
        self.scene = QGraphicsScene(self)
        self.scene.setSceneRect(-1200, -800, 2400, 1600)
        self.view = MapView(self.scene, self)
        self.view.add_marker_requested.connect(self._add_marker_at)
        self._markers: dict[str, MapMarkerItem] = {}
        self._connections: dict[str, tuple[dict, QGraphicsLineItem, QGraphicsSimpleTextItem]] = {}
        self._background_item: QGraphicsPixmapItem | None = None
        self._map_data = {"background_asset": "", "markers": [], "connections": []}
        self._needs_initial_fit = True
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(220)
        self._save_timer.timeout.connect(self.save)

        # Map tools live in the shared contextual formatting/tool palette, just
        # like the Editor and Board tools. Keeping the canvas itself toolbar-free
        # avoids a duplicate second row and preserves the workspace's height.
        self.hint_label = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 0)
        layout.setSpacing(4)
        options = QHBoxLayout()
        self.show_connection_names = QCheckBox("Показывать все названия")
        self.show_connection_names.toggled.connect(self._toggle_all_names)
        options.addWidget(self.show_connection_names)
        options.addStretch(1)
        layout.addLayout(options)
        layout.addWidget(self.view, 1)

    def refresh_theme(self) -> None:
        self.view.refresh_theme()
        self.scene.update()
        for marker in self._markers.values():
            marker.update()

    def set_database(self, db) -> None:
        # Cancel pending debounced saves before switching projects; otherwise
        # the timer could write the previous map's stale data into the new DB.
        self._save_timer.stop()
        self.db = db
        self.scene.clear()
        self._markers.clear()
        self._connections.clear()
        self._background_item = None
        self._map_data = {"background_asset": "", "markers": [], "connections": []}
        self.scene.setSceneRect(-1200, -800, 2400, 1600)
        self.view.resetTransform()
        self.view._zoom = 1.0
        self.view._base_scale = 1.0
        self._needs_initial_fit = True
        if not db:
            self.scene.setSceneRect(-1200, -800, 2400, 1600)
            return
        data = db.get_project_setting("map_workspace", {})
        if isinstance(data, dict):
            self._map_data = {
                "background_asset": str(data.get("background_asset", "") or ""),
                "markers": list(data.get("markers", []) or []),
                "connections": list(data.get("connections", []) or []),
            }
        self._load_background()
        for marker in self._map_data["markers"]:
            if isinstance(marker, dict):
                self._add_marker_item(marker)
        for connection in self._map_data.get("connections", []):
            if isinstance(connection, dict):
                self._add_connection_item(connection)

    def _load_background(self) -> None:
        stored = self._map_data.get("background_asset", "")
        if not stored or not self.db:
            return
        path = self.db.resolve_asset_path(stored)
        pixmap = QPixmap(str(path)) if path.exists() else QPixmap()
        if pixmap.isNull():
            self.status_message.emit("Не удалось загрузить фоновое изображение карты.")
            self._map_data["background_asset"] = ""
            return
        max_size = QSize(2400, 1600)
        if pixmap.width() > max_size.width() or pixmap.height() > max_size.height():
            pixmap = pixmap.scaled(max_size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        item = self.scene.addPixmap(pixmap)
        item.setOffset(-pixmap.width() / 2, -pixmap.height() / 2)
        item.setZValue(-100)
        item.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self._background_item = item
        self.scene.setSceneRect(QRectF(-pixmap.width() / 2 - 300, -pixmap.height() / 2 - 300,
                                       pixmap.width() + 600, pixmap.height() + 600))
        self._needs_initial_fit = True

    def activate_view(self) -> None:
        """Fit the map after its stacked page is visible and has real dimensions."""
        if self._needs_initial_fit:
            QTimer.singleShot(0, self._fit_initial_view)

    def _fit_initial_view(self) -> None:
        if not self._needs_initial_fit or not self.isVisible():
            return
        if self._background_item is not None and self._background_item.scene() is self.scene:
            self.view.fit_background(self._background_item)
        else:
            self.view.fit_scene()
        self._needs_initial_fit = False

    def _serialize_markers(self) -> list[dict]:
        result = []
        for marker in self._markers.values():
            result.append({
                "id": marker.marker_id,
                "title": marker.title,
                "kind": marker.kind,
                "color": marker._marker_color().name(),
                "coordinate_anchor": "tip",
                "x": marker.pos().x(),
                "y": marker.pos().y(),
            })
        return result

    def save(self) -> None:
        self._save_timer.stop()
        if not self.db:
            return
        self._map_data["markers"] = self._serialize_markers()
        self._map_data["connections"] = [data for data, _line, _label in self._connections.values()]
        self.db.set_project_setting("map_workspace", self._map_data)

    def _add_marker_item(self, data: dict) -> None:
        marker = MapMarkerItem(data, self._marker_moved, self._delete_marker, self._rename_marker, self._connect_marker, self._change_marker_color)
        marker.set_show_label(self.show_connection_names.isChecked())
        self.scene.addItem(marker)
        self._markers[marker.marker_id] = marker

    def _add_marker_at(self, position: QPointF) -> None:
        self.add_marker(position)

    def add_marker(self, position: QPointF | None = None) -> None:
        if not self.db:
            self.status_message.emit("Сначала откройте проект.")
            return
        title, accepted = FramelessTextDialog.get_text(self, "Новая метка карты", "Название места или события:", placeholder="Например, Северный порт")
        if not accepted or not title.strip():
            return
        color = StudioColorDialog.get_color(current_accent_color(), self, "Цвет новой метки")
        if not color.isValid():
            return
        if position is None:
            position = self.view.mapToScene(self.view.viewport().rect().center())
        data = {
            "id": uuid.uuid4().hex, "title": title.strip(), "kind": "location",
            "color": color.name(), "coordinate_anchor": "tip",
            "x": position.x(), "y": position.y(),
        }
        self._add_marker_item(data)
        self.save()
        self.status_message.emit(f"Добавлена метка: {title.strip()}")

    def _marker_moved(self, _marker: MapMarkerItem) -> None:
        self._refresh_connections()
        # Persist once after a short drag pause instead of issuing a SQLite
        # transaction for every single mouse-move event.
        self._save_timer.start()

    def _rename_marker(self, marker: MapMarkerItem) -> None:
        title, accepted = FramelessTextDialog.get_text(self, "Переименовать метку", "Название:", text=marker.title)
        if accepted and title.strip():
            marker.title = title.strip()
            marker.update()
            self.save()

    def _change_marker_color(self, marker: MapMarkerItem) -> None:
        color = StudioColorDialog.get_color(marker._marker_color(), self, "Цвет метки")
        if not color.isValid():
            return
        marker.set_marker_color(color)
        self.save()

    def _delete_marker(self, marker: MapMarkerItem) -> None:
        self.scene.removeItem(marker)
        self._markers.pop(marker.marker_id, None)
        for connection_id, (data, line, label) in list(self._connections.items()):
            if marker.marker_id in {data.get("source_id"), data.get("target_id")}:
                self.scene.removeItem(line)
                self.scene.removeItem(label)
                self._connections.pop(connection_id, None)
        self.save()

    def _add_connection_item(self, data: dict) -> None:
        source = self._markers.get(str(data.get("source_id", "")))
        target = self._markers.get(str(data.get("target_id", "")))
        if not source or not target or source is target:
            return
        connection_id = str(data.get("id") or uuid.uuid4().hex)
        data["id"] = connection_id
        color = QColor(str(data.get("color") or "#4C91C7"))
        line = QGraphicsLineItem()
        line.setPen(QPen(color, 2.6))
        line.setZValue(4)
        line.setToolTip(self._connection_tooltip(data))
        self.scene.addItem(line)
        label = MapConnectionLabelItem(str(data.get("title") or "Связь"), color)
        label.setZValue(6)
        label.setToolTip(self._connection_tooltip(data))
        self.scene.addItem(label)
        label.setVisible(self.show_connection_names.isChecked())
        self._connections[connection_id] = (data, line, label)
        self._update_connection_geometry(connection_id)

    def _connection_tooltip(self, data: dict) -> str:
        text = f"{data.get('title') or 'Связь'}\nЦвет: {data.get('color') or '#4C91C7'}"
        linked_id = data.get("world_object_id")
        if linked_id and self.db:
            obj = self.db.get_world_object(int(linked_id))
            if obj:
                text += f"\nОбъект мира: {obj.get('name', 'Без названия')}"
        return text

    def _update_connection_geometry(self, connection_id: str) -> None:
        entry = self._connections.get(connection_id)
        if not entry:
            return
        data, line, label = entry
        source = self._markers.get(str(data.get("source_id", "")))
        target = self._markers.get(str(data.get("target_id", "")))
        if not source or not target:
            return
        a, b = source.mapToScene(QPointF(0, 0)), target.mapToScene(QPointF(0, 0))
        line.setLine(a.x(), a.y(), b.x(), b.y())
        label.setPos((a.x() + b.x()) / 2 + 5, (a.y() + b.y()) / 2 + 5)

    def _refresh_connections(self) -> None:
        for connection_id in self._connections:
            self._update_connection_geometry(connection_id)

    def _toggle_all_names(self, visible: bool) -> None:
        visible = bool(visible)
        for marker in self._markers.values():
            marker.set_show_label(visible)
        for _data, _line, label in self._connections.values():
            label.setVisible(visible)

    def _connect_marker(self, source: MapMarkerItem) -> None:
        candidates = [m for m in self._markers.values() if m is not source]
        if not candidates:
            self.status_message.emit("Добавь ещё одну метку, чтобы создать связь.")
            return
        names = [m.title for m in candidates]
        target_name, accepted = QInputDialog.getItem(self, "Новая связь", "Связать с меткой:", names, 0, False)
        if not accepted:
            return
        target = candidates[names.index(target_name)]
        title, accepted = FramelessTextDialog.get_text(self, "Новая связь", "Название связи:", placeholder="Например, союзники")
        if not accepted or not title.strip():
            return
        color = StudioColorDialog.get_color(QColor("#4C91C7"), self, "Цвет связи")
        if not color.isValid():
            return
        world_object_id = None
        if self.db:
            choices = [("Без привязки", None)]
            for category in self.db.list_categories():
                for obj in self.db.list_world_objects(int(category["id"])):
                    choices.append((f"{category['name']} / {obj['name']}", int(obj["id"])))
            labels = [entry[0] for entry in choices]
            chosen, ok = QInputDialog.getItem(self, "Связанный объект мира", "Необязательная привязка:", labels, 0, False)
            if ok and chosen:
                world_object_id = choices[labels.index(chosen)][1]
        data = {
            "id": uuid.uuid4().hex, "source_id": source.marker_id,
            "target_id": target.marker_id, "title": title.strip(),
            "color": color.name(), "world_object_id": world_object_id,
        }
        self._add_connection_item(data)
        self.save()
        self.status_message.emit(f"Создана связь «{title.strip()}».")

    def open_marker_browser(self) -> None:
        dialog = MapMarkerBrowserDialog(list(self._markers.values()), self._navigate_to_marker, self)
        dialog.exec()

    def _navigate_to_marker(self, marker_id: str) -> None:
        marker = self._markers.get(str(marker_id))
        if marker is None:
            return
        for other in self._markers.values():
            other.setSelected(other is marker)
        self.view.centerOn(marker)
        self.view.ensureVisible(marker, 90, 90)
        self.status_message.emit(f"Переход к метке: {marker.title}")

    def choose_background(self) -> None:
        if not self.db:
            return
        path, _ = StudioFileDialog.get_open_file_name(
            self, "Выбрать изображение карты", "", "Изображения (*.png *.jpg *.jpeg *.bmp *.webp);;Все файлы (*.*)"
        )
        if not path:
            return
        try:
            stored = self.db.add_asset(path)
        except Exception as exc:
            StudioMessageDialog.warning(self, "Не удалось добавить карту", str(exc))
            return
        self._map_data["background_asset"] = stored
        self._remove_background_item()
        self._load_background()
        self._needs_initial_fit = True
        self.activate_view()
        self.save()
        self.status_message.emit("Фоновое изображение карты сохранено в проекте.")

    def _remove_background_item(self) -> None:
        if self._background_item is not None:
            self.scene.removeItem(self._background_item)
            self._background_item = None

    def clear_background(self) -> None:
        self._remove_background_item()
        self._map_data["background_asset"] = ""
        self.scene.setSceneRect(-1200, -800, 2400, 1600)
        self._needs_initial_fit = True
        self.activate_view()
        self.save()

    def zoom(self, direction: int) -> None:
        self.view.zoom(direction)

    def save_all(self) -> None:
        self.save()
