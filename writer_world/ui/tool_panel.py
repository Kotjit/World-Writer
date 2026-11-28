from __future__ import annotations

from pathlib import Path
import json

from PySide6.QtCore import QByteArray, Qt, QSize, QPointF, QRect, Signal, QTimer
from PySide6.QtGui import QColor, QFontDatabase, QIcon, QPainter, QPainterPath, QPixmap, QIntValidator, QPen, QPalette

from ..theme import current_accent_color
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QBoxLayout,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QVBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QWidget,
    QWidgetAction,
    QApplication,
)


TOOLBAR_CONTROL_HEIGHT = 32
TOOLBAR_CONTROL_WIDTH = 152
TOOLBAR_CONTROL_SIZE = QSize(TOOLBAR_CONTROL_WIDTH, TOOLBAR_CONTROL_HEIGHT)
TOOL_BUTTON_SIZE = QSize(32, TOOLBAR_CONTROL_HEIGHT)
MENU_TOOL_BUTTON_SIZE = QSize(42, TOOLBAR_CONTROL_HEIGHT)
MICRO_MENU_BUTTON_SIZE = QSize(28, 28)
TOOLBAR_ARROW_CELL_WIDTH = 32


_ICON_BODY = {
    "bold": '<path d="M6 4h8a4 4 0 0 1 0 8H6zM6 12h9a4 4 0 0 1 0 8H6z" fill="none" stroke="#D4DEE9" stroke-width="2" stroke-linejoin="round"/>',
    "italic": '<path d="M9 4h10M5 20h10M15 4L9 20" fill="none" stroke="#D4DEE9" stroke-width="2.2" stroke-linecap="round"/>',
    "underline": '<path d="M6 4v7a6 6 0 0 0 12 0V4M4 21h16" fill="none" stroke="#D4DEE9" stroke-width="2" stroke-linecap="round"/>',
    "bullet": '<g fill="none" stroke="#D4DEE9" stroke-width="1.8" stroke-linecap="round"><circle cx="5" cy="6" r="1.4" fill="#D4DEE9"/><circle cx="5" cy="12" r="1.4" fill="#D4DEE9"/><circle cx="5" cy="18" r="1.4" fill="#D4DEE9"/><path d="M10 6H21M10 12H21M10 18H21"/></g>',
    "numbered": '<g fill="none" stroke="#D4DEE9" stroke-width="1.8" stroke-linecap="round"><path d="M11 6H21M11 12H21M11 18H21M4 4v4M3 8h3M3 11h3l-3 3h3M3 17h3M3 17l-1 2 2 2"/></g>',
    "link": '<g fill="none" stroke="#D4DEE9" stroke-width="2" stroke-linecap="round"><path d="M9 15l-2 2a4 4 0 0 1-6-6l4-4a4 4 0 0 1 6 0M15 9l2-2a4 4 0 0 1 6 6l-4 4a4 4 0 0 1-6 0M8 16l8-8"/></g>',
    "image": '<g fill="none" stroke="#D4DEE9" stroke-width="1.8" stroke-linejoin="round"><rect x="2.5" y="3.5" width="19" height="17" rx="2"/><circle cx="8" cy="9" r="1.7"/><path d="M4 18l5.5-5 3.5 3 3.2-4 4.8 5"/></g>',
    "table": '<g fill="none" stroke="#D4DEE9" stroke-width="1.8" stroke-linejoin="round"><rect x="2.5" y="3.5" width="19" height="17" rx="1.5"/><path d="M2.5 9H21.5M2.5 14.5H21.5M9 3.5V20.5M15 3.5V20.5"/></g>',
    "quote": '<path d="M4 11h7v8H3v-7c0-4 2-6 6-7M14 11h7v8h-8v-7c0-4 2-6 6-7" fill="none" stroke="#D4DEE9" stroke-width="1.8" stroke-linejoin="round"/>',
    "text_color": '<g fill="none" stroke="#D4DEE9" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M5 18L11 4h2l6 14M7.5 13h11M4 21h16"/></g>',
    "select": '<path d="M5 2.5L5.4 19L9.6 14.8L13 21L16 19.5L12.4 13.5L18.5 12.8Z" fill="none" stroke="#D4DEE9" stroke-width="1.7" stroke-linejoin="round"/>',
    "add_card": '<g fill="none" stroke="#D4DEE9" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"><rect x="2.5" y="3.5" width="14" height="17" rx="2"/><path d="M5 8H14M5 12H11M19.5 13.5V20.5M16 17H23"/></g>',
    "zoom_in": '<g fill="none" stroke="#D4DEE9" stroke-width="1.8" stroke-linecap="round"><circle cx="10" cy="10" r="6.5"/><path d="M15 15L21 21M10 7V13M7 10H13"/></g>',
    "zoom_out": '<g fill="none" stroke="#D4DEE9" stroke-width="1.8" stroke-linecap="round"><circle cx="10" cy="10" r="6.5"/><path d="M15 15L21 21M7 10H13"/></g>',
    "zoom_reset": '<g fill="none" stroke="#D4DEE9" stroke-width="1.8" stroke-linecap="round"><circle cx="10" cy="10" r="7"/><path d="M15 15L21 21M7 10H13M10 7V13"/></g>',
    "map_pin": '<g fill="none" stroke="#D4DEE9" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 1 1 14 0Z"/><circle cx="12" cy="10" r="2.3"/></g>',
    "image_remove": '<g fill="none" stroke="#D4DEE9" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M4 17l5-5 3 3 3-4 5 6M16 7l3 3M19 7l-3 3"/></g>',
    # World-panel header controls use the same illustrated 24px outline style.
    "search": '<g fill="none" stroke="#D4DEE9" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="10.2" cy="10.2" r="6.4"/><path d="m15 15 5.2 5.2"/></g>',
    "list": '<g fill="none" stroke="#D4DEE9" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="4.2" cy="6" r="1.05"/><circle cx="4.2" cy="12" r="1.05"/><circle cx="4.2" cy="18" r="1.05"/><path d="M8.5 6H20M8.5 12H20M8.5 18H20"/></g>',
    "cards": '<g fill="none" stroke="#D4DEE9" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><rect x="2.8" y="3.2" width="8.1" height="7.8" rx="1.2"/><rect x="13.1" y="3.2" width="8.1" height="7.8" rx="1.2"/><rect x="2.8" y="13" width="8.1" height="7.8" rx="1.2"/><rect x="13.1" y="13" width="8.1" height="7.8" rx="1.2"/></g>',
    # Paragraph alignment icons. Explicit stroke attributes are required here:
    # unlike atlas SVGs, these fallback fragments have no inherited SVG styling.
    # The compact alignment combo and its menu entries all use this same family.
    "align_left": '<path d="M3 5h18M3 9h12M3 13h18M3 17h12M3 21h18" fill="none" stroke="#D4DEE9" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"/>',
    "align_center": '<path d="M3 5h18M6 9h12M3 13h18M6 17h12M3 21h18" fill="none" stroke="#D4DEE9" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"/>',
    "align_right": '<path d="M3 5h18M9 9h12M3 13h18M9 17h12M3 21h18" fill="none" stroke="#D4DEE9" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"/>',
    "align_justify": '<path d="M3 5h18M3 9h18M3 13h18M3 17h18M3 21h18" fill="none" stroke="#D4DEE9" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"/>',
    "align_combo": '<g fill="none" stroke="#D4DEE9" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M3 5h18M6 9h12M3 13h18M6 17h12M3 21h18"/><path d="M12 2v20" stroke-dasharray="1.5 2.5"/></g>',
    "font_family": '<path d="M3 19 9.5 4h2L18 19M5.5 13h10M15 19h6M18 16l3 3-3 3" fill="none" stroke="#D4DEE9" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>',
    "font_size": '<path d="M3 7h10M8 4v14M4 21h8M17 5v14M14.5 8l2.5-3 2.5 3M14.5 16l2.5 3 2.5-3" fill="none" stroke="#D4DEE9" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>',
    "style_normal": '<path d="M4 5h16M4 9h16M4 13h12M4 17h16M4 21h10" fill="none" stroke="#D4DEE9" stroke-width="1.7" stroke-linecap="round"/>',
    "style_heading1": '<path d="M4 4v16M11 4v16M4 12h7M15 7h5M17.5 7v12M15 19h5" fill="none" stroke="#D4DEE9" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>',
    "style_heading2": '<path d="M4 4v16M11 4v16M4 12h7M15 8a2.5 2.5 0 1 1 5 0c0 2-5 4-5 8h5" fill="none" stroke="#D4DEE9" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>',
    "style_heading3": '<path d="M4 4v16M11 4v16M4 12h7M15 7h5l-2.5 4 2.5 2.5a2.5 2.5 0 1 1-4 2" fill="none" stroke="#D4DEE9" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>',
    "style_quote": '<path d="M4 5h16M4 19h16M7 9h10M7 15h10M5 8v3h4V8M15 8v3h4V8" fill="none" stroke="#D4DEE9" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>',
}


def _paint_chevron(
    painter: QPainter, center_x: float, center_y: float, direction: str,
    color: QColor, *, half_width: float = 3.2, half_height: float = 1.8,
    line_width: float = 1.4,
) -> None:
    """Paint the same outlined chevron for the font stepper and every dropdown."""
    painter.setPen(QPen(
        color, line_width, Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin,
    ))
    if direction == "up":
        points = (
            QPointF(center_x - half_width, center_y + half_height),
            QPointF(center_x, center_y - half_height),
            QPointF(center_x + half_width, center_y + half_height),
        )
    else:
        points = (
            QPointF(center_x - half_width, center_y - half_height),
            QPointF(center_x, center_y + half_height),
            QPointF(center_x + half_width, center_y - half_height),
        )
    painter.drawLine(points[0], points[1])
    painter.drawLine(points[1], points[2])


_ICON_ASSET_DIR = Path(__file__).resolve().parents[1] / "assets" / "icons"
_ICON_MANIFEST_PATH = _ICON_ASSET_DIR / "manifest.json"
try:
    _ICON_MANIFEST = json.loads(_ICON_MANIFEST_PATH.read_text(encoding="utf-8"))
except (OSError, ValueError):
    _ICON_MANIFEST = {}

# The original toolbar's internal keys are intentionally retained. Only their
# artwork is redirected to the corresponding reviewed Claude SVG assets.
_TOOLBAR_ASSET_IDS = {
    "bold": "bold", "italic": "italic", "underline": "underline",
    # Dedicated toolbar-only artwork: do not reuse generic list/quote assets.
    "bullet": "toolbar-bullet", "numbered": "toolbar-numbered", "quote": "toolbar-quote",
    "link": "link", "image": "image", "table": "table",
    "text_color": "text-color", "select": "select-object",
    "add_card": "card-new", "zoom_in": "zoom-in", "zoom_out": "zoom-out",
    "zoom_reset": "zoom-reset", "map_pin": "marker-new",
    "image_remove": "map-bg-remove", "search": "search",
    "list": "view-list", "cards": "view-grid",
}


def _make_icon(name: str) -> QIcon:
    """Render the supplied SVG icon set with theme-aware foreground colours."""
    app = QApplication.instance()
    dark = bool(app.property("writerWorldDarkTheme")) if app else True
    normal_color = "#D4DEE9" if dark else "#485462"
    checked_color = "#F4F7FA" if dark else "#29313B"
    asset_id = _TOOLBAR_ASSET_IDS.get(name, name)
    asset = _ICON_MANIFEST.get(asset_id)
    source = None
    if asset:
        try:
            source = (_ICON_ASSET_DIR / asset["file"]).read_text(encoding="utf-8")
        except OSError:
            source = None
    if source is None:
        body = _ICON_BODY.get(name, _ICON_BODY["select"])
        source = ('<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" '
                  f'viewBox="0 0 24 24">{body}</svg>')
    icon = QIcon()
    for state, color in ((QIcon.State.Off, normal_color), (QIcon.State.On, checked_color)):
        svg = source.replace("currentColor", color).replace("#D4DEE9", color)
        renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
        pixmap = QPixmap(28, 28)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            renderer.render(painter)
        finally:
            painter.end()
        icon.addPixmap(pixmap, QIcon.Mode.Normal, state)
    return icon


def make_tool_icon(name: str) -> QIcon:
    """Shared icon factory for the formatting toolbar and other app panels."""
    return _make_icon(name)


def _control_border(*, hover: bool = False) -> QColor:
    """Return the active theme's accessible outline colour for small controls."""
    app = QApplication.instance()
    key = "writerWorldControlBorderHover" if hover else "writerWorldControlBorder"
    value = app.property(key) if app is not None else None
    fallback = "#AAB5C1" if hover else "#687482"
    color = QColor(str(value)) if value else QColor(fallback)
    return color if color.isValid() else QColor(fallback)


class ChevronButton(QToolButton):
    """Small outlined stepper arrow matching the font-size field reference."""

    def __init__(self, direction: str, parent=None):
        super().__init__(parent)
        self.direction = direction
        self.setText("")
        self.setAutoRaise(False)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            border = _control_border(hover=self.underMouse())
            if self.isDown():
                border = current_accent_color()
            painter.setPen(QPen(border, 1.0))
            painter.setBrush(self.palette().color(QPalette.ColorRole.Button))
            painter.drawRoundedRect(self.rect().adjusted(0.5, 0.5, -0.5, -0.5), 2.0, 2.0)
            color = self.palette().color(QPalette.ColorRole.ButtonText)
            if not self.isEnabled():
                color = self.palette().color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText)
            _paint_chevron(
                painter, self.width() / 2.0, self.height() / 2.0,
                self.direction, color, half_width=4.0, half_height=2.35,
                line_width=1.6,
            )
        finally:
            painter.end()


class ToolbarComboBox(QComboBox):
    """Fixed-metric toolbar field with the same chevron as the font stepper."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(TOOLBAR_CONTROL_SIZE)
        self.setMaximumSize(TOOLBAR_CONTROL_SIZE)
        self.setFixedSize(TOOLBAR_CONTROL_SIZE)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(12)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setContentsMargins(0, 0, 0, 0)
        # Qt's native Windows combo popup can ignore the app's QWidget colors
        # and fall back to a white list with pale text.  Give the actual popup
        # view a stable selector and let apply_theme set its palette.
        popup = self.view()
        popup.setObjectName("toolbarComboPopupView")
        popup.setMouseTracking(True)
        popup.setUniformItemSizes(True)
        popup.setSpacing(1)
        popup.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        popup.setTextElideMode(Qt.TextElideMode.ElideRight)

    def sizeHint(self) -> QSize:
        # Qt otherwise derives the width from the selected label, so e.g.
        # alignment becomes narrower than the font-size field.
        return QSize(TOOLBAR_CONTROL_WIDTH, TOOLBAR_CONTROL_HEIGHT)

    def minimumSizeHint(self) -> QSize:
        return QSize(TOOLBAR_CONTROL_WIDTH, TOOLBAR_CONTROL_HEIGHT)

    def paintEvent(self, event) -> None:
        # Paint the closed field ourselves instead of relying on the native
        # Windows combo sub-control geometry. The latter can move/clip the
        # arrow while hovering and vertically misalign the selected caption.
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            palette = self.palette()
            base = palette.color(QPalette.ColorRole.Base)
            arrow_fill = palette.color(QPalette.ColorRole.AlternateBase)
            text_color = palette.color(QPalette.ColorRole.Text)
            if not self.isEnabled():
                text_color = QColor("#778392")
            elif self.underMouse():
                arrow_fill = arrow_fill.lighter(108)
            outline = current_accent_color() if self.hasFocus() else _control_border()
            outer = self.rect().adjusted(0, 0, -1, -1)
            painter.setPen(QPen(outline, 1.0))
            painter.setBrush(base)
            painter.drawRoundedRect(outer.adjusted(0.5, 0.5, -0.5, -0.5), 5, 5)

            arrow_width = min(TOOLBAR_ARROW_CELL_WIDTH, max(24, self.width() // 3))
            arrow_rect = QRect(self.width() - arrow_width - 1, 1, arrow_width, self.height() - 2)
            # Clip the fill to the rounded right edge so the arrow cell reads
            # as a contained button without covering the outer border.
            painter.save()
            path = QPainterPath()
            path.moveTo(arrow_rect.left(), arrow_rect.top())
            path.lineTo(arrow_rect.right() - 5, arrow_rect.top())
            path.quadTo(arrow_rect.right(), arrow_rect.top(), arrow_rect.right(), arrow_rect.top() + 5)
            path.lineTo(arrow_rect.right(), arrow_rect.bottom() - 5)
            path.quadTo(arrow_rect.right(), arrow_rect.bottom(), arrow_rect.right() - 5, arrow_rect.bottom())
            path.lineTo(arrow_rect.left(), arrow_rect.bottom())
            path.closeSubpath()
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(arrow_fill)
            painter.drawPath(path)
            painter.restore()
            painter.setPen(QPen(_control_border(), 1.0))
            painter.drawLine(arrow_rect.left() - 0.5, 2,
                             arrow_rect.left() - 0.5, self.height() - 3)

            selected_icon = self.itemIcon(self.currentIndex()) if self.currentIndex() >= 0 else QIcon()
            if selected_icon.isNull():
                fixed_icon_name = self.property("worldIconName")
                if fixed_icon_name:
                    selected_icon = _make_icon(str(fixed_icon_name))
            text_left = 9
            if not selected_icon.isNull():
                icon_px = 16
                icon_pm = selected_icon.pixmap(icon_px, icon_px)
                painter.drawPixmap(8, (self.height() - icon_px) // 2, icon_pm)
                text_left = 30
            text_rect = QRect(text_left, 1, max(1, arrow_rect.left() - text_left - 8), self.height() - 2)
            painter.setPen(text_color)
            painter.setFont(self.font())
            caption = self.fontMetrics().elidedText(
                self.currentText(), Qt.TextElideMode.ElideRight, text_rect.width()
            )
            painter.drawText(
                text_rect,
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                caption,
            )
            _paint_chevron(
                painter, arrow_rect.center().x(), arrow_rect.center().y(), "down",
                text_color, half_width=4.2, half_height=2.6, line_width=1.7,
            )
        finally:
            painter.end()


class FontSizeControl(QFrame):
    """A reliable font-size field with a visible text box and dedicated arrows.

    A QSpinBox sub-control was repeatedly hidden/collapsed by Windows styles.
    This composite control uses a real QLineEdit for the value, a separate unit
    label, and two ordinary QToolButtons, so all three parts remain visible.
    """

    valueChanged = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("fontSizeControl")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setFrameShadow(QFrame.Shadow.Plain)
        self.setLineWidth(1)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._minimum = 6
        self._maximum = 96
        self._value = 12
        self._suffix = "пт"
        self.setFixedSize(TOOLBAR_CONTROL_SIZE)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

        self.icon_label = QLabel(self)
        self.icon_label.setObjectName("fontSizeControlIcon")
        self.icon_label.setFixedSize(18, 18)
        self.icon_label.setMinimumWidth(18)
        self.refresh_icon()

        self.value_edit = QLineEdit("12", self)
        self.value_edit.setObjectName("fontSizeControlValue")
        self.value_edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.value_edit.setFrame(True)
        self.value_edit.setMaxLength(2)
        self.value_edit.setValidator(QIntValidator(self._minimum, self._maximum, self.value_edit))
        self.value_edit.setToolTip("Размер шрифта в пунктах")
        self.value_edit.setMinimumWidth(0)
        self.value_edit.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.value_edit.editingFinished.connect(self._commit_edit)

        self.unit_label = QLabel(self._suffix, self)
        self.unit_label.setObjectName("fontSizeUnitLabel")
        self.unit_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.unit_label.setFixedWidth(18)

        self.up_button = ChevronButton("up", self)
        self.up_button.setObjectName("fontSizeIncrease")
        self.up_button.setToolTip("Увеличить размер шрифта")
        self.up_button.setFixedSize(18, 14)
        self.up_button.setAutoRepeat(True)
        self.up_button.setAutoRepeatDelay(350)
        self.up_button.setAutoRepeatInterval(85)
        self.up_button.clicked.connect(lambda: self.setValue(self.value() + 1))

        self.down_button = ChevronButton("down", self)
        self.down_button.setObjectName("fontSizeDecrease")
        self.down_button.setToolTip("Уменьшить размер шрифта")
        self.down_button.setFixedSize(18, 14)
        self.down_button.setAutoRepeat(True)
        self.down_button.setAutoRepeatDelay(350)
        self.down_button.setAutoRepeatInterval(85)
        self.down_button.clicked.connect(lambda: self.setValue(self.value() - 1))

        arrow_column = QVBoxLayout()
        arrow_column.setContentsMargins(0, 0, 1, 0)
        arrow_column.setSpacing(0)
        arrow_column.addWidget(self.up_button)
        arrow_column.addWidget(self.down_button)

        row = QHBoxLayout(self)
        row.setContentsMargins(3, 1, 2, 1)
        row.setSpacing(2)
        row.addWidget(self.icon_label, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.value_edit, 1)
        row.addWidget(self.unit_label, 0)
        row.addLayout(arrow_column, 0)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            normal_border = _control_border()
            focus_border = current_accent_color()
            border = focus_border if self.value_edit.hasFocus() else normal_border
            painter.setPen(QPen(border, 1.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(self.rect().adjusted(0.5, 0.5, -0.5, -0.5), 5, 5)

            # The unit is a separate column, like the drop-arrow cells in the
            # other toolbar combos. Draw its divider in the parent so it stays
            # crisp and does not get hidden by the QLabel's transparent fill.
            divider_x = self.unit_label.geometry().left() - 2
            if divider_x > 4:
                painter.setPen(QPen(normal_border, 1.0))
                painter.drawLine(divider_x, 6, divider_x, self.height() - 7)
        finally:
            painter.end()

    def refresh_icon(self) -> None:
        """Refresh the dedicated font-size pictogram for the active theme."""
        pixmap = _make_icon("font_size").pixmap(16, 16)
        self.icon_label.setPixmap(pixmap)
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_label.setVisible(True)

    def _commit_edit(self) -> None:
        raw = self.value_edit.text().strip()
        try:
            value = int(raw)
        except (TypeError, ValueError):
            value = self._value
        self.setValue(value)

    def value(self) -> int:
        return self._value

    def setValue(self, value: int) -> None:
        value = max(self._minimum, min(self._maximum, int(value)))
        changed = value != self._value
        self._value = value
        self.value_edit.setText(str(value))
        if changed:
            self.valueChanged.emit(value)

    def setRange(self, minimum: int, maximum: int) -> None:
        self._minimum = int(minimum)
        self._maximum = int(maximum)
        self.value_edit.setValidator(QIntValidator(self._minimum, self._maximum, self.value_edit))
        self.setValue(self._value)

    def setSuffix(self, suffix: str) -> None:
        self._suffix = str(suffix).strip()
        self.unit_label.setText(self._suffix)

    def setAccelerated(self, accelerated: bool) -> None:
        self.up_button.setAutoRepeat(bool(accelerated))
        self.down_button.setAutoRepeat(bool(accelerated))

    def setKeyboardTracking(self, _enabled: bool) -> None:
        # Values are committed on editingFinished, which avoids emitting
        # transient invalid/partial values while the user is typing.
        return

    def setAlignment(self, alignment) -> None:
        self.value_edit.setAlignment(alignment)

    def blockSignals(self, block: bool) -> bool:
        return super().blockSignals(block)


class OutlinedToolButton(QToolButton):
    """32px tool button matching the outlined combo/font-size controls.

    Menu-bearing buttons paint their own separated drop-arrow cell so the
    arrow remains visible under Windows/Fusion styles.
    """

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            app = QApplication.instance()
            dark = bool(app.property("writerWorldDarkTheme")) if app else True
            border = _control_border()
            if not self.isEnabled():
                border = QColor("#4C5662" if dark else "#B8C2CC")
            elif self.isDown():
                border = current_accent_color()
            elif self.isCheckable() and self.isChecked():
                border = current_accent_color().darker(108)
            elif self.underMouse():
                border = _control_border(hover=True)
            painter.setPen(QPen(border, 1.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(self.rect().adjusted(0.5, 0.5, -0.5, -0.5), 4.5, 4.5)

            if self.menu() is not None:
                cell = int(self.property("menuArrowCell") or 18)
                divider_x = self.width() - cell
                painter.setPen(QPen(border, 1.0))
                painter.drawLine(divider_x, 4, divider_x, self.height() - 5)
                color = self.palette().color(QPalette.ColorRole.ButtonText)
                if not self.isEnabled():
                    color = self.palette().color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText)
                _paint_chevron(
                    painter, divider_x + cell / 2.0, self.height() / 2.0, "down", color,
                    half_width=3.0 if cell <= 12 else 4.0,
                    half_height=2.0 if cell <= 12 else 2.6,
                    line_width=1.5,
                )
        finally:
            painter.end()



class ToolPanel(QWidget):
    """Formatting controls with a horizontal full mode and compact vertical mode."""

    action_requested = Signal(str)
    formatting_action_requested = Signal(str, bool)
    option_requested = Signal(str, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("formattingToolPanel")
        self._editor_widgets: list[QWidget] = []
        self._board_widgets: list[QWidget] = []
        self._map_widgets: list[QWidget] = []
        # The order lists deliberately share the same list objects as the groups.
        self._editor_order = self._editor_widgets
        self._board_order = self._board_widgets
        self._map_order = self._map_widgets
        self._controls: dict[str, QWidget] = {}
        self._actions_by_key: dict[str, QToolButton] = {}
        self._separators: list[QFrame] = []
        self._compact_controls: dict[str, QToolButton] = {}
        self._compact_separators: list[QFrame] = []
        self._orientation = "horizontal"
        self._mode = "editor"
        self._font_families = sorted(set(QFontDatabase().families()), key=str.casefold)

        self._outer_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self._outer_layout.setContentsMargins(0, 0, 0, 0)
        self._outer_layout.setSpacing(0)

        self._scroll_area = QScrollArea(self)
        self._scroll_area.setObjectName("toolsScrollArea")
        self._scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll_area.setLineWidth(0)
        self._scroll_area.setMidLineWidth(0)
        self._scroll_area.viewport().setAutoFillBackground(False)
        self._scroll_area.viewport().setStyleSheet(
            "background: transparent; border: 0; outline: 0; margin: 0; padding: 0;"
        )
        self._scroll_area.setWidgetResizable(False)
        self._scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll_area.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        self._content = QWidget()
        self._content.setObjectName("toolsContent")
        self._content_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight, self._content)
        self._content_layout.setContentsMargins(3, 1, 3, 1)
        self._content_layout.setSpacing(3)
        self._scroll_area.setWidget(self._content)
        self._outer_layout.addWidget(self._scroll_area, 1)

        self._build_editor_controls()
        self._build_board_controls()
        self._build_map_controls()
        self._build_compact_controls()
        for compact_widget in (*self._compact_controls.values(), *self._compact_separators):
            compact_widget.hide()
        self.set_mode("editor")
        self.set_panel_orientation("horizontal")

    def _add_button(
        self,
        group: list[QWidget],
        icon_name: str,
        label: str,
        key: str,
        checkable: bool = False,
    ) -> QToolButton:
        button = OutlinedToolButton(self._content)
        button.setObjectName(f"tool_{key}")
        button.setIcon(_make_icon(icon_name))
        button.setProperty("worldIconName", icon_name)
        button.setIconSize(QSize(18, 18))
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        button.setToolTip(label)
        button.setStatusTip(label)
        button.setCheckable(checkable)
        # Toolbar actions must not steal focus from the Chromium contenteditable;
        # otherwise document.execCommand may receive an empty selection.
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setProperty("toolAction", True)
        # Use the same visible inset border and 32 px control height as the
        # font-size field; auto-raise removed the outline on Windows Fusion.
        button.setAutoRaise(False)
        button.setFixedSize(TOOL_BUTTON_SIZE)
        if key in {"bold", "italic", "underline"}:
            button.clicked.connect(
                lambda checked=False, action_key=key:
                    self.formatting_action_requested.emit(action_key, bool(checked))
            )
        else:
            button.clicked.connect(
                lambda _checked=False, action_key=key: self.action_requested.emit(action_key)
            )
        group.append(button)
        self._actions_by_key[key] = button
        return button

    def _add_widget(
        self,
        group: list[QWidget],
        widget: QWidget,
        tooltip: str,
        key: str | None = None,
    ) -> QWidget:
        widget.setToolTip(tooltip)
        group.append(widget)
        if key:
            self._controls[key] = widget
        return widget

    def _separator(self, group: list[QWidget]) -> None:
        separator = QFrame(self._content)
        separator.setObjectName("toolPanelSeparator")
        separator.setFrameShape(QFrame.Shape.VLine)
        separator.setFrameShadow(QFrame.Shadow.Plain)
        separator.setFixedSize(1, 20)
        group.append(separator)
        self._separators.append(separator)

    def _make_font_combo(self, parent: QWidget, current_family: str = "Arial") -> QComboBox:
        """A plain family-name list; unlike QFontComboBox it adds no glyph preview."""
        combo = ToolbarComboBox(parent)
        combo.setObjectName("fontFamilyCombo")
        combo.setProperty("worldIconName", "font_family")
        combo.setEditable(False)
        combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        combo.setMaxVisibleItems(18)
        combo.setMinimumContentsLength(0)
        combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        combo.addItems(self._font_families)
        combo.view().setMinimumWidth(230)
        index = combo.findText(current_family, Qt.MatchFlag.MatchFixedString)
        if index < 0:
            index = combo.findText("Arial", Qt.MatchFlag.MatchFixedString)
        if index < 0 and combo.count():
            index = 0
        combo.setCurrentIndex(index)
        return combo

    def _build_editor_controls(self) -> None:
        group = self._editor_widgets

        style = ToolbarComboBox(self._content)
        style.setObjectName("paragraphStyleCombo")
        style_item_icons = {
            "normal": "style_normal", "heading1": "style_heading1",
            "heading2": "style_heading2", "heading3": "style_heading3",
        }
        for label, value in (
            ("Обычный текст", "normal"),
            ("Заголовок 1", "heading1"),
            ("Заголовок 2", "heading2"),
            ("Заголовок 3", "heading3"),
        ):
            style.addItem(_make_icon(style_item_icons[value]), label, value)
            style.setItemData(style.count() - 1, style_item_icons[value], Qt.ItemDataRole.UserRole + 1)
        style.setMinimumWidth(TOOLBAR_CONTROL_WIDTH)
        style.setMaximumWidth(TOOLBAR_CONTROL_WIDTH)
        style.setFixedSize(TOOLBAR_CONTROL_SIZE)
        style.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        style.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        style.setMinimumContentsLength(0)
        style.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        style.currentIndexChanged.connect(
            lambda index: self.option_requested.emit("paragraph_style", style.itemData(index))
            if index >= 0 else None
        )
        self._add_widget(group, style, "Стиль абзаца", "paragraph_style")
        self._separator(group)

        font = self._make_font_combo(self._content, "Arial")
        font.setMinimumWidth(TOOLBAR_CONTROL_WIDTH)
        font.setMaximumWidth(TOOLBAR_CONTROL_WIDTH)
        font.setFixedSize(TOOLBAR_CONTROL_SIZE)
        font.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        font.currentTextChanged.connect(
            lambda value: self.option_requested.emit("font_family", value) if value else None
        )
        self._add_widget(group, font, "Шрифт", "font_family")

        # Draw the stepper arrows as explicit child buttons instead of relying
        # on platform-specific QSpinBox subcontrols, which Windows styles hide.
        size = FontSizeControl(self._content)
        size.valueChanged.connect(lambda value: self.option_requested.emit("font_size", value))
        self._add_widget(group, size, "Размер шрифта", "font_size")
        self._separator(group)

        self._add_button(group, "bold", "Жирный · Ctrl+B", "bold", True)
        self._add_button(group, "italic", "Курсив · Ctrl+I", "italic", True)
        self._add_button(group, "underline", "Подчёркивание · Ctrl+U", "underline", True)
        self._add_button(group, "text_color", "Цвет текста", "text_color")
        self._separator(group)

        align = ToolbarComboBox(self._content)
        align.setObjectName("paragraphAlignmentCombo")
        align_item_icons = {"left": "align_left", "center": "align_center", "right": "align_right"}
        for label, value in (
            ("Слева", "left"),
            ("По центру", "center"),
            ("Справа", "right"),
        ):
            align.addItem(_make_icon(align_item_icons[value]), label, value)
            align.setItemData(align.count() - 1, align_item_icons[value], Qt.ItemDataRole.UserRole + 1)
        align.setMinimumWidth(TOOLBAR_CONTROL_WIDTH)
        align.setMaximumWidth(TOOLBAR_CONTROL_WIDTH)
        align.setFixedSize(TOOLBAR_CONTROL_SIZE)
        align.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        align.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        align.setMinimumContentsLength(12)
        align.currentIndexChanged.connect(
            lambda index: self.option_requested.emit("alignment", align.itemData(index))
            if index >= 0 else None
        )
        self._add_widget(group, align, "Выравнивание абзаца", "alignment")
        self._separator(group)

        bullet_button = self._add_button(group, "bullet", "Маркированный список", "bullet")
        self._attach_list_style_menu(
            bullet_button,
            [
                ("• Маркеры", "bullet:disc"),
                ("○ Кружки", "bullet:circle"),
                ("▪ Квадраты", "bullet:square"),
            ],
        )
        numbered_button = self._add_button(group, "numbered", "Нумерованный список", "numbered")
        self._attach_list_style_menu(
            numbered_button,
            [
                ("1. 2. 3.", "numbered:decimal"),
                ("a. b. c.", "numbered:lower_alpha"),
                ("A. B. C.", "numbered:upper_alpha"),
                ("i. ii. iii.", "numbered:lower_roman"),
                ("I. II. III.", "numbered:upper_roman"),
                ("Начать с номера…", "numbered:start"),
            ],
        )
        self._add_button(group, "quote", "Оформить как цитату", "quote")
        self._separator(group)
        self._add_button(group, "link", "Вставить ссылку", "link")
        self._add_button(group, "image", "Вставить изображение", "image")
        self._add_button(group, "table", "Вставить таблицу", "table")

    def _attach_list_style_menu(
        self,
        button: QToolButton,
        entries: list[tuple[str, str]],
    ) -> None:
        menu = QMenu(button)
        for label, action_key in entries:
            action = menu.addAction(label)
            action.triggered.connect(
                lambda _checked=False, key=action_key: self.action_requested.emit(key)
            )
        button.setMenu(menu)
        # A 42 px split-menu control leaves a 24 px icon zone and an
        # 18 px arrow cell. The full 18 px glyph therefore remains visible.
        button.setProperty("wideMenuButton", True)
        button.setProperty("menuArrowCell", 18)
        button.setFixedSize(MENU_TOOL_BUTTON_SIZE)
        button.setIconSize(QSize(18, 18))
        button.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)

    def _build_board_controls(self) -> None:
        group = self._board_widgets
        select_button = self._add_button(group, "select", "Выбор и перемещение", "select", True)
        select_button.setProperty("modeAction", True)
        select_button.setChecked(True)
        select_button.clicked.connect(lambda _checked=False, button=select_button: button.setChecked(True))
        self._add_button(group, "add_card", "Создать карточку", "add_card")
        self._separator(group)
        self._add_button(group, "zoom_in", "Приблизить полотно", "zoom_in")
        self._add_button(group, "zoom_out", "Отдалить полотно", "zoom_out")
        self._add_button(group, "zoom_reset", "Масштаб 100%", "zoom_reset")

    def _build_map_controls(self) -> None:
        group = self._map_widgets
        self._add_button(group, "map_pin", "Добавить метку на карту", "add_marker")
        self._add_button(group, "list", "Браузер меток", "marker_browser")
        self._add_button(group, "image", "Выбрать фоновое изображение карты", "map_background")
        self._add_button(group, "image_remove", "Убрать фоновое изображение", "map_clear_background")
        self._separator(group)
        self._add_button(group, "zoom_in", "Приблизить карту", "zoom_in")
        self._add_button(group, "zoom_out", "Отдалить карту", "zoom_out")
        self._add_button(group, "zoom_reset", "Сбросить масштаб карты", "zoom_reset")

    def _add_compact_button(self, key: str, glyph: str, tooltip: str) -> QToolButton:
        button = OutlinedToolButton(self._content)
        button.setObjectName(f"compactTool_{key}")
        button.setText(glyph)
        button.setToolTip(tooltip)
        button.setStatusTip(tooltip)
        button.setProperty("toolAction", True)
        button.setProperty("compactMenu", True)
        button.setAutoRaise(False)
        button.setFixedSize(TOOL_BUTTON_SIZE)
        self._compact_controls[key] = button
        return button

    def _add_compact_icon_menu(self, key: str, icon_name: str, tooltip: str,
                               entries: list[tuple[str, str]]) -> QToolButton:
        button = OutlinedToolButton(self._content)
        button.setObjectName(f"compactTool_{key}")
        button.setIcon(_make_icon(icon_name))
        button.setProperty("worldIconName", icon_name)
        button.setIconSize(QSize(14, 14))
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        button.setToolTip(tooltip)
        button.setStatusTip(tooltip)
        button.setProperty("toolAction", True)
        button.setProperty("compactMicroMenu", True)
        button.setProperty("menuArrowCell", 10)
        button.setAutoRaise(False)
        button.setFixedSize(MICRO_MENU_BUTTON_SIZE)
        menu = QMenu(button)
        for label, action_key in entries:
            action = menu.addAction(label)
            action.triggered.connect(
                lambda _checked=False, value=action_key: self.action_requested.emit(value)
            )
        button.setMenu(menu)
        button.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self._compact_controls[key] = button
        return button

    def _add_compact_separator(self) -> QFrame:
        separator = QFrame(self._content)
        separator.setObjectName("toolPanelSeparator")
        separator.setFrameShape(QFrame.Shape.HLine)
        separator.setFrameShadow(QFrame.Shadow.Plain)
        separator.setFixedSize(26, 1)
        self._compact_separators.append(separator)
        return separator

    def _build_compact_controls(self) -> None:
        style = self._add_compact_button("paragraph_style", "T", "Стиль абзаца")
        style_menu = QMenu(style)
        source_style = self._controls["paragraph_style"]
        self._add_compact_separator()
        for index in range(source_style.count()):
            label = source_style.itemText(index)
            value = source_style.itemData(index)
            action = style_menu.addAction(label)
            action.triggered.connect(
                lambda _checked=False, v=value, s=source_style: s.setCurrentIndex(s.findData(v))
            )
        style.setProperty("menuArrowCell", 12)
        style.setMenu(style_menu)
        style.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)

        font = self._add_compact_button("font_family", "A", "Выбрать шрифт")
        font_menu = QMenu(font)
        source_font = self._controls["font_family"]
        font_picker = self._make_font_combo(font_menu, source_font.currentText())
        font_picker.setMinimumWidth(230)
        font_picker.currentTextChanged.connect(source_font.setCurrentText)
        source_font.currentTextChanged.connect(
            lambda value: font_picker.setCurrentText(value)
            if font_picker.currentText() != value else None
        )
        font_action = QWidgetAction(font_menu)
        font_action.setDefaultWidget(font_picker)
        font_menu.addAction(font_action)
        font.setProperty("menuArrowCell", 12)
        font.setMenu(font_menu)
        font.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)

        size = self._add_compact_button("font_size", "12", "Размер шрифта")
        size_menu = QMenu(size)
        size_picker = FontSizeControl(size_menu)
        size_picker.setFixedSize(TOOLBAR_CONTROL_SIZE)
        source_size = self._controls["font_size"]
        size_picker.setValue(source_size.value())
        size.setText(str(source_size.value()))
        size_picker.valueChanged.connect(source_size.setValue)
        source_size.valueChanged.connect(
            lambda value: size_picker.setValue(value)
            if size_picker.value() != value else None
        )
        source_size.valueChanged.connect(lambda value: size.setText(str(value)))
        size_action = QWidgetAction(size_menu)
        size_action.setDefaultWidget(size_picker)
        size_menu.addAction(size_action)
        size.setProperty("menuArrowCell", 12)
        size.setMenu(size_menu)
        size.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self._add_compact_separator()

        alignment = self._add_compact_button("alignment", "", "Выравнивание абзаца")
        alignment.setIcon(_make_icon("align_combo"))
        alignment.setProperty("worldIconName", "align_combo")
        alignment.setIconSize(QSize(18, 18))
        alignment.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        alignment_menu = QMenu(alignment)
        source_alignment = self._controls["alignment"]
        alignment_icons = {"left": "align_left", "center": "align_center", "right": "align_right"}
        for index in range(source_alignment.count()):
            label = source_alignment.itemText(index)
            value = source_alignment.itemData(index)
            action = alignment_menu.addAction(label)
            alignment_icon_key = alignment_icons.get(str(value), "align_justify")
            action.setIcon(_make_icon(alignment_icon_key))
            action.setProperty("writerWorldIconKey", alignment_icon_key)
            action.triggered.connect(
                lambda _checked=False, v=value, s=source_alignment: s.setCurrentIndex(s.findData(v))
            )
        alignment.setProperty("menuArrowCell", 12)
        alignment.setMenu(alignment_menu)
        alignment.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self._add_compact_separator()
        self._add_compact_icon_menu(
            "bullet", "bullet", "Маркированный список",
            [("• Маркеры", "bullet:disc"), ("○ Кружки", "bullet:circle"), ("▪ Квадраты", "bullet:square")],
        )
        self._add_compact_icon_menu(
            "numbered", "numbered", "Нумерованный список",
            [("1. 2. 3.", "numbered:decimal"), ("a. b. c.", "numbered:lower_alpha"),
             ("A. B. C.", "numbered:upper_alpha"), ("i. ii. iii.", "numbered:lower_roman"),
             ("I. II. III.", "numbered:upper_roman"), ("Начать с номера…", "numbered:start")],
        )
        self._add_compact_separator()
        # The horizontal editor contains five separators. Keep a one-to-one
        # compact counterpart for every one, including the separator after Quote.
        self._add_compact_separator()

    def _enforce_editor_control_geometry(self) -> None:
        """Keep the four primary fields identical after all parent layout passes."""
        for key in ("paragraph_style", "font_family", "font_size", "alignment"):
            control = self._controls.get(key)
            if control is None:
                continue
            control.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            control.setFixedSize(TOOLBAR_CONTROL_SIZE)

    def _finalize_horizontal_geometry(self) -> None:
        if self._orientation != "horizontal" or self._mode != "editor":
            return
        self._enforce_editor_control_geometry()
        self._content_layout.invalidate()
        self._content_layout.activate()
        margins = self._content_layout.contentsMargins()
        active = [widget for widget in self._editor_order if not widget.isHidden()]
        spacing = max(0, self._content_layout.spacing())
        exact_width = (
            margins.left() + margins.right()
            + sum(max(widget.width(), widget.sizeHint().width()) for widget in active)
            + max(0, len(active) - 1) * spacing
        )
        exact_height = (
            margins.top() + margins.bottom()
            + max((max(widget.height(), widget.sizeHint().height()) for widget in active), default=0)
        )
        required_size = self._content_layout.sizeHint()
        required_width = max(required_size.width(), exact_width)
        required_height = max(required_size.height(), exact_height)
        self._content.setMinimumSize(required_width, required_height)
        self._content.resize(max(self._content.width(), required_width), required_height)
        self._content_layout.activate()
        self._content.updateGeometry()
        self._scroll_area.updateGeometry()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._orientation == "horizontal" and self._mode == "editor":
            # QScrollArea/ToolPaletteWindow finish their own geometry after this
            # event. Re-apply field sizes once their final layout has settled.
            self._finalize_horizontal_geometry()
            QTimer.singleShot(0, self._finalize_horizontal_geometry)
            QTimer.singleShot(40, self._finalize_horizontal_geometry)

    def _rebuild_content(self) -> None:
        # Explicitly hide every registered control before rebuilding the layout.
        # A control that was previously detached from the current layout is
        # not returned by takeAt(), so hiding only layout items is insufficient.
        # This was visible as the Board's zoom-in button
        # (magnifier with a plus) drawn over the paragraph-style combo.
        all_widgets: list[QWidget] = []
        seen_widgets: set[int] = set()
        for group in (
            self._editor_order,
            self._board_order,
            self._map_order,
            list(self._compact_controls.values()),
            self._separators,
            self._compact_separators,
        ):
            for widget in group:
                identity = id(widget)
                if identity not in seen_widgets:
                    seen_widgets.add(identity)
                    all_widgets.append(widget)
                    widget.hide()

        while self._content_layout.count():
            self._content_layout.takeAt(0)
        # Do not carry a previous mode's minimum width into the next layout.
        self._content.setMinimumSize(0, 0)

        if self._orientation == "horizontal":
            self._content_layout.setDirection(QBoxLayout.Direction.LeftToRight)
            sequence = (
                self._editor_order if self._mode == "editor"
                else self._map_order if self._mode == "map"
                else self._board_order
            )
            for widget in sequence:
                self._content_layout.addWidget(widget)
                widget.setVisible(True)
            self._scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self._scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self._scroll_area.setMinimumWidth(0)
            self._scroll_area.setMaximumWidth(16777215)
            self._scroll_area.setMinimumHeight(36)
            self._scroll_area.setMaximumHeight(36)
            self.setMinimumWidth(0)
            self.setMaximumWidth(16777215)
            self.setMinimumHeight(36)
            self.setMaximumHeight(36)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            self._content_layout.setContentsMargins(3, 1, 3, 1)
            self._content_layout.setSpacing(3)
            for separator in self._separators:
                separator.setFrameShape(QFrame.Shape.VLine)
                separator.setFixedSize(1, 20)
        else:
            self._content_layout.setDirection(QBoxLayout.Direction.TopToBottom)
            if self._mode == "editor":
                sequence = []
                compact_map = self._compact_controls
                compact_separator_by_source = {
                    source: compact for source, compact
                    in zip(self._separators, self._compact_separators)
                }
                for widget in self._editor_order:
                    if widget is self._controls.get("paragraph_style"):
                        sequence.append(compact_map["paragraph_style"])
                    elif widget is self._controls.get("font_family"):
                        sequence.append(compact_map["font_family"])
                    elif widget is self._controls.get("font_size"):
                        sequence.append(compact_map["font_size"])
                    elif widget is self._controls.get("alignment"):
                        sequence.append(compact_map["alignment"])
                    elif widget is self._actions_by_key.get("bullet"):
                        sequence.append(compact_map["bullet"])
                    elif widget is self._actions_by_key.get("numbered"):
                        sequence.append(compact_map["numbered"])
                    elif widget in compact_separator_by_source:
                        sequence.append(compact_separator_by_source[widget])
                    else:
                        sequence.append(widget)
            elif self._mode == "map":
                sequence = self._map_order
            else:
                sequence = self._board_order

            for widget in sequence:
                self._content_layout.addWidget(widget, 0, Qt.AlignmentFlag.AlignHCenter)
                widget.setVisible(True)
            self._scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self._scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            self._scroll_area.setMinimumWidth(48)
            self._scroll_area.setMaximumWidth(56)
            self._scroll_area.setMinimumHeight(0)
            self._scroll_area.setMaximumHeight(16777215)
            self.setMinimumWidth(52)
            self.setMaximumWidth(60)
            self.setMinimumHeight(0)
            self.setMaximumHeight(16777215)
            self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
            self._content_layout.setContentsMargins(2, 3, 2, 3)
            self._content_layout.setSpacing(3)
            for separator in self._separators:
                separator.setFrameShape(QFrame.Shape.HLine)
                separator.setFixedSize(26, 1)

        # Defensive final pass: inactive-mode controls must never remain visible
        # in the same scroll-area viewport after a mode or orientation change.
        active_widgets = set(sequence)
        for widget in all_widgets:
            widget.setVisible(widget in active_widgets)

        self._content_layout.invalidate()
        self._content_layout.activate()
        if self._orientation == "horizontal" and self._mode == "editor":
            self._finalize_horizontal_geometry()
        else:
            self._content.adjustSize()
        self._content.updateGeometry()
        self._scroll_area.updateGeometry()
        self.updateGeometry()

    def refresh_theme_icons(self) -> None:
        """Regenerate vector icons after application theme changes."""
        for button in self.findChildren(QToolButton):
            icon_name = button.property("worldIconName")
            if icon_name:
                button.setIcon(_make_icon(str(icon_name)))
                button.update()

    def set_panel_orientation(self, orientation: str | Qt.Orientation | None = None) -> None:
        if orientation in ("left", "right", "vertical", Qt.Orientation.Vertical):
            self._orientation = "vertical"
            self._outer_layout.setDirection(QBoxLayout.Direction.TopToBottom)
            self._scroll_area.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        else:
            self._orientation = "horizontal"
            self._outer_layout.setDirection(QBoxLayout.Direction.LeftToRight)
            self._scroll_area.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._rebuild_content()

    def set_formatting_state(self, bold: bool, italic: bool, underline: bool) -> None:
        """Mirror the active document selection state without emitting actions."""
        for key, checked in (("bold", bold), ("italic", italic), ("underline", underline)):
            button = self._actions_by_key.get(key)
            if button is None:
                continue
            button.blockSignals(True)
            button.setChecked(bool(checked))
            button.blockSignals(False)

    def set_mode(self, mode: str) -> None:
        self._mode = mode if mode in {"editor", "board", "map"} else "editor"
        self._rebuild_content()

    def set_action_checked(self, action: str, checked: bool) -> None:
        button = self._actions_by_key.get(action)
        if button is not None:
            button.setChecked(checked)

    def reset_controls(self) -> None:
        style = self._controls.get("paragraph_style")
        if isinstance(style, QComboBox):
            style.blockSignals(True)
            style.setCurrentIndex(0)
            style.blockSignals(False)
        font = self._controls.get("font_family")
        if isinstance(font, QComboBox):
            font.blockSignals(True)
            index = font.findText("Arial", Qt.MatchFlag.MatchFixedString)
            if index >= 0:
                font.setCurrentIndex(index)
            font.blockSignals(False)
        size = self._controls.get("font_size")
        if isinstance(size, FontSizeControl):
            size.blockSignals(True)
            size.setValue(12)
            size.blockSignals(False)
        alignment = self._controls.get("alignment")
        if isinstance(alignment, QComboBox):
            alignment.blockSignals(True)
            alignment.setCurrentIndex(0)
            alignment.blockSignals(False)
        compact_size = self._compact_controls.get("font_size")
        if compact_size is not None:
            compact_size.setText("12")
