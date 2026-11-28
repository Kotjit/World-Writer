from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import (
    QBoxLayout,
    QFrame,
    QHBoxLayout,
    QSizeGrip,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .tool_panel import ToolPanel


class _PaletteDragGrip(QToolButton):
    """Small integrated handle used to move a docked or floating palette."""

    drag_started = Signal(QPoint, QPoint)
    drag_moved = Signal(QPoint)
    drag_finished = Signal(QPoint)

    def __init__(self, palette: "ToolPaletteWindow"):
        super().__init__(palette)
        self.palette_window = palette
        self.setObjectName("toolPaletteDragGrip")
        self.setText("⠿")
        self.setToolTip("Перетащите панель к верхнему, нижнему, левому или правому краю редактора")
        self.setAutoRaise(True)
        self.setCursor(Qt.CursorShape.SizeAllCursor)
        self._press_global: QPoint | None = None
        self._drag_offset = QPoint()
        self._dragging = False
        self.setFixedSize(18, 18)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_global = event.globalPosition().toPoint()
            self._drag_offset = self._press_global - self.palette_window.mapToGlobal(QPoint(0, 0))
            self._dragging = False
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._press_global is not None and event.buttons() & Qt.MouseButton.LeftButton:
            global_pos = event.globalPosition().toPoint()
            if not self._dragging:
                distance = (global_pos - self._press_global).manhattanLength()
                if distance <  QApplicationDragDistance.value():
                    event.accept()
                    return
                self._dragging = True
                self.drag_started.emit(global_pos, self._drag_offset)
            self.drag_moved.emit(global_pos)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._press_global is not None:
            if self._dragging:
                self.drag_finished.emit(event.globalPosition().toPoint())
            self._press_global = None
            self._dragging = False
            event.accept()
            return
        super().mouseReleaseEvent(event)


class QApplicationDragDistance:
    """Lazy wrapper to avoid QApplication lookups during module import."""

    @staticmethod
    def value() -> int:
        from PySide6.QtWidgets import QApplication
        return QApplication.startDragDistance()


class ToolPaletteWindow(QWidget):
    """Compact palette that docks to all four sides of the editor workspace."""

    attach_requested = Signal(str)
    detach_requested = Signal()
    undock_for_drag_requested = Signal(QPoint)
    drop_targets_requested = Signal(bool)
    drag_moved = Signal(QPoint)
    drag_finished = Signal(QPoint)
    close_requested = Signal()

    def __init__(self, tool_panel: ToolPanel, parent=None):
        super().__init__(parent, Qt.WindowType.Tool)
        self.setObjectName("toolPaletteWindow")
        self.setWindowTitle("Инструменты")
        self.is_docked = False
        self.dock_position = "top"
        self.tool_panel = tool_panel
        self.tool_panel.setParent(self)

        self._drag_offset = QPoint()
        self._frame = QFrame(self)
        self._frame.setObjectName("toolPaletteFrame")
        self._frame.setFrameShape(QFrame.Shape.NoFrame)
        self._frame.setLineWidth(0)
        self._frame.setMidLineWidth(0)
        self._frame_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight, self._frame)
        self._frame_layout.setContentsMargins(0, 0, 0, 0)
        self._frame_layout.setSpacing(2)

        self.drag_grip = _PaletteDragGrip(self)
        self.drag_grip.drag_started.connect(self._on_drag_started)
        self.drag_grip.drag_moved.connect(self._on_drag_moved)
        self.drag_grip.drag_finished.connect(self.drag_finished)
        self.drag_grip.drag_finished.connect(lambda _pos: self.drop_targets_requested.emit(False))
        self._frame_layout.addWidget(self.drag_grip, 0, Qt.AlignmentFlag.AlignCenter)
        self._frame_layout.addWidget(self.tool_panel, 1)

        self.size_grip = QSizeGrip(self._frame)
        self.size_grip.setObjectName("toolPaletteSizeGrip")
        self._frame_layout.addWidget(self.size_grip, 0, Qt.AlignmentFlag.AlignBottom)

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        root_layout.addWidget(self._frame)

        self.setMinimumWidth(520)
        self.setMinimumHeight(54)
        self.setMaximumHeight(86)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.resize(920, 58)

    def _on_drag_started(self, global_pos: QPoint, drag_offset: QPoint) -> None:
        self._drag_offset = drag_offset
        if self.is_docked:
            self.undock_for_drag_requested.emit(global_pos)
        self.drop_targets_requested.emit(True)

    def _on_drag_moved(self, global_pos: QPoint) -> None:
        if not self.is_docked:
            self.move(global_pos - self._drag_offset)
            self.drag_moved.emit(global_pos)

    def set_docked(self, docked: bool, position: str = "top") -> None:
        self.is_docked = bool(docked)
        self.setProperty("paletteDocked", self.is_docked)
        self._frame.setProperty("paletteDocked", self.is_docked)
        if self.is_docked:
            self._frame.setFrameShape(QFrame.Shape.NoFrame)
            self._frame.setLineWidth(0)
            self._frame.setMidLineWidth(0)
            self._frame.setContentsMargins(0, 0, 0, 0)
            self._frame.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        style = self._frame.style()
        style.unpolish(self._frame)
        style.polish(self._frame)
        if position not in ("top", "bottom", "left", "right"):
            position = "top"
        self.dock_position = position
        vertical = position in ("left", "right") if self.is_docked else False
        self._frame_layout.setDirection(
            QBoxLayout.Direction.TopToBottom if vertical else QBoxLayout.Direction.LeftToRight
        )
        self.tool_panel.set_panel_orientation("vertical" if vertical else "horizontal")
        self.size_grip.setVisible(not self.is_docked)

        if self.is_docked:
            self.drag_grip.setFixedSize(18, 18)
            self.setMinimumWidth(52 if vertical else 0)
            self.setMaximumWidth(60 if vertical else 16777215)
            self.setMinimumHeight(0 if vertical else 36)
            self.setMaximumHeight(16777215 if vertical else 36)
            self.setSizePolicy(
                QSizePolicy.Policy.Fixed if vertical else QSizePolicy.Policy.Expanding,
                QSizePolicy.Policy.Expanding if vertical else QSizePolicy.Policy.Fixed,
            )
            self._frame_layout.setContentsMargins(0, 0, 0, 0)
        else:
            self.drag_grip.setFixedSize(18, 18)
            self.setMinimumWidth(520)
            self.setMaximumWidth(16777215)
            self.setMinimumHeight(54)
            self.setMaximumHeight(86)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            self._frame_layout.setContentsMargins(3, 3, 3, 3)
        self._frame_layout.activate()
        self.updateGeometry()
