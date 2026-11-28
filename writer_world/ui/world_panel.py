from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal, QSize, QPoint, QTimer, QMimeData, QByteArray
from .dialogs import FramelessTextDialog, StudioMessageDialog
from .tool_panel import make_tool_icon
from PySide6.QtGui import QDrag, QPixmap, QMouseEvent
from PySide6.QtWidgets import (
    QFrame,
    QApplication,
    QAbstractItemView,
    QSizePolicy,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QLineEdit,
    QSplitter,
    QStackedWidget,
    QStyle,
    QToolButton,
    QVBoxLayout,
    QWidget,
    QListView,
)


WORLD_OBJECT_MIME_TYPE = "application/x-writerworld-world-object"


class DraggableWorldListWidget(QListWidget):
    """World object list with click-first, threshold-based drag-and-drop.

    Qt's built-in QListView drag state machine can start a drag while an
    embedded item widget is still handling a click on Windows. The World
    previews are mouse-transparent, but the native drag mode still consumed
    ordinary pointer interactions. This class keeps native dragging disabled
    and starts a QDrag only after the user crosses QApplication's drag
    threshold with the left mouse button held. A normal press/release therefore
    remains a normal selection/click; a deliberate gesture becomes a copy drag.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._drag_press_position: QPoint | None = None
        self._drag_press_item: QListWidgetItem | None = None
        # Do not let QAbstractItemView compete with the custom threshold logic.
        self.setDragEnabled(False)
        self.setDragDropMode(QAbstractItemView.DragDropMode.NoDragDrop)
        self.setDefaultDropAction(Qt.DropAction.CopyAction)
        self.setMouseTracking(True)

    def mimeTypes(self) -> list[str]:
        return [WORLD_OBJECT_MIME_TYPE, "text/plain"]

    def mimeData(self, items) -> QMimeData:
        mime = QMimeData()
        if not items:
            return mime
        item = items[0]
        object_id = item.data(Qt.ItemDataRole.UserRole)
        try:
            object_id = int(object_id)
        except (TypeError, ValueError):
            return mime
        if object_id <= 0:
            return mime
        name = str(item.data(Qt.ItemDataRole.UserRole + 2) or item.text() or "Объект")
        mime.setData(WORLD_OBJECT_MIME_TYPE, QByteArray(str(object_id).encode("ascii")))
        mime.setText(name)
        return mime

    def supportedDragActions(self):
        return Qt.DropAction.CopyAction

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self._drag_press_position = None
        self._drag_press_item = None
        if event.button() == Qt.MouseButton.LeftButton:
            position = event.position().toPoint()
            item = self.itemAt(position)
            if item is not None and int(item.data(Qt.ItemDataRole.UserRole) or 0) > 0:
                self._drag_press_position = position
                self._drag_press_item = item
        # Let QListWidget do selection/focus/normal click bookkeeping first.
        super().mousePressEvent(event)
        if self._drag_press_item is not None and self.row(self._drag_press_item) >= 0:
            self.setCurrentItem(self._drag_press_item)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        item = self._drag_press_item
        press_position = self._drag_press_position
        if item is None or press_position is None:
            super().mouseMoveEvent(event)
            return
        if not (event.buttons() & Qt.MouseButton.LeftButton):
            self._clear_drag_press()
            super().mouseMoveEvent(event)
            return
        current_position = event.position().toPoint()
        if (current_position - press_position).manhattanLength() < QApplication.startDragDistance():
            super().mouseMoveEvent(event)
            return

        # Clear before entering QDrag.exec(): the nested event loop may deliver
        # additional pointer events and must not start a second drag.
        self._clear_drag_press()
        if self.row(item) >= 0:
            self.setCurrentItem(item)
            self._start_world_drag(item)
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        super().mouseReleaseEvent(event)
        self._clear_drag_press()

    def leaveEvent(self, event) -> None:
        # Do not clear on leave while the left button is held: the pointer may
        # be crossing from a preview child into the list's drop zone.
        if not (QApplication.mouseButtons() & Qt.MouseButton.LeftButton):
            self._clear_drag_press()
        super().leaveEvent(event)

    def _clear_drag_press(self) -> None:
        self._drag_press_position = None
        self._drag_press_item = None

    def _start_world_drag(self, item: QListWidgetItem) -> None:
        mime = self.mimeData([item])
        if not mime.hasFormat(WORLD_OBJECT_MIME_TYPE):
            return
        drag = QDrag(self)
        drag.setMimeData(mime)
        preview = self.itemWidget(item)
        if preview is not None:
            pixmap = preview.grab()
            if not pixmap.isNull():
                scaled = pixmap.scaled(
                    QSize(220, 160),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                drag.setPixmap(scaled)
                drag.setHotSpot(QPoint(max(1, scaled.width() // 3), max(1, scaled.height() // 3)))
        drag.exec(Qt.DropAction.CopyAction)


class WorldObjectPreview(QWidget):
    """Image-first preview used by both World list and card views."""

    def __init__(
        self,
        name: str,
        description: str,
        image_path: str | None,
        image_size: QSize,
        parent=None,
    ):
        super().__init__(parent)
        self.setObjectName("worldObjectPreview")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        root = QHBoxLayout(self)
        root.setContentsMargins(8, 7, 8, 7)
        root.setSpacing(12)

        image_frame = QFrame(self)
        image_frame.setObjectName("worldObjectImageFrame")
        image_frame.setFixedSize(image_size.width() + 6, image_size.height() + 6)
        image_layout = QVBoxLayout(image_frame)
        image_layout.setContentsMargins(2, 2, 2, 2)
        image_layout.setSpacing(0)
        self.image_label = QLabel(image_frame)
        self.image_label.setObjectName("worldObjectImage")
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setFixedSize(image_size)
        self.image_label.setScaledContents(False)
        image_layout.addWidget(self.image_label)

        pixmap = QPixmap(image_path) if image_path else QPixmap()
        if pixmap.isNull():
            fallback = self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon)
            pixmap = fallback.pixmap(image_size)
        if not pixmap.isNull():
            self.image_label.setPixmap(
                pixmap.scaled(
                    image_size,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )

        root.addWidget(image_frame, 0, Qt.AlignmentFlag.AlignVCenter)

        text_column = QVBoxLayout()
        text_column.setContentsMargins(0, 2, 0, 2)
        text_column.setSpacing(5)
        self.name_label = QLabel(name, self)
        self.name_label.setObjectName("worldObjectName")
        self.name_label.setWordWrap(True)
        self.name_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.name_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        text_column.addWidget(self.name_label)

        self.description_label = QLabel(description.strip() or "", self)
        self.description_label.setObjectName("worldObjectDescription")
        self.description_label.setWordWrap(True)
        self.description_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.description_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        if not description.strip():
            self.description_label.hide()
        text_column.addWidget(self.description_label, 1)
        text_column.addStretch(1)
        root.addLayout(text_column, 1)

        self.setMinimumHeight(image_size.height() + 20)
        self.setStyleSheet("""
            QWidget#worldObjectPreview { background: transparent; }
            QFrame#worldObjectImageFrame {
                background: rgba(127, 139, 153, 0.10);
                border: 1px solid rgba(127, 139, 153, 0.30);
                border-radius: 4px;
            }
            QLabel#worldObjectImage { background: transparent; border: none; }
            QLabel#worldObjectName { background: transparent; font-weight: 600; }
            QLabel#worldObjectDescription { background: transparent; color: palette(mid); }
        """)


class WorldObjectCardPreview(QWidget):
    """Compact portrait card with its name below the image."""

    def __init__(self, name: str, image_path: str | None, image_size: QSize = QSize(104, 126), parent=None):
        super().__init__(parent)
        self.setObjectName("worldObjectCardPreview")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        root = QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(5)
        root.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)

        frame = QFrame(self)
        frame.setObjectName("worldCardImageFrame")
        frame.setFixedSize(image_size.width() + 6, image_size.height() + 6)
        image_layout = QVBoxLayout(frame)
        image_layout.setContentsMargins(2, 2, 2, 2)
        image_layout.setSpacing(0)
        image = QLabel(frame)
        image.setObjectName("worldCardImage")
        image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        image.setFixedSize(image_size)
        pixmap = QPixmap(image_path) if image_path else QPixmap()
        if pixmap.isNull():
            pixmap = self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon).pixmap(image_size)
        if not pixmap.isNull():
            image.setPixmap(
                pixmap.scaled(
                    image_size,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        image_layout.addWidget(image)
        root.addWidget(frame, 0, Qt.AlignmentFlag.AlignHCenter)

        self.name_label = QLabel(name, self)
        self.name_label.setObjectName("worldCardName")
        self.name_label.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self.name_label.setWordWrap(True)
        self.name_label.setMaximumHeight(38)
        self.name_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        root.addWidget(self.name_label)
        self.setMinimumSize(image_size.width() + 20, image_size.height() + 58)

        self.setStyleSheet("""
            QFrame#worldCardImageFrame {
                background: rgba(127, 139, 153, 0.10);
                border: 1px solid rgba(127, 139, 153, 0.30);
                border-radius: 5px;
            }
            QLabel#worldCardImage { background: transparent; border: none; }
            QLabel#worldCardName { background: transparent; font-weight: 600; }
        """)


class WorldPanel(QWidget):
    open_object_requested = Signal(int)
    status_message = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.db = None
        self.categories = QListWidget()
        self.categories.setContextMenuPolicy(Qt.CustomContextMenu)
        self.categories.customContextMenuRequested.connect(self._category_context_menu)
        self.categories.currentItemChanged.connect(self._category_changed)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Поиск объектов в выбранной категории…")
        self.search.textChanged.connect(self._filter_objects)
        self.search.hide()

        self.search_button = QToolButton()
        self.search_button.setObjectName("worldSearchButton")
        self.search_button.setProperty("worldViewToggle", True)
        self.search_button.setIcon(make_tool_icon("search"))
        self.search_button.setIconSize(QSize(18, 18))
        self.search_button.setToolTip("Показать поиск по объектам")
        self.search_button.setAccessibleName("Поиск по объектам")
        self.search_button.setCheckable(True)
        self.search_button.setAutoRaise(False)
        self.search_button.setFixedSize(28, 28)
        self.search_button.setMinimumSize(28, 28)
        self.search_button.setMaximumSize(28, 28)
        self.search_button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.search_button.setContentsMargins(0, 0, 0, 0)
        self.search_button.toggled.connect(self._set_search_visible)

        self.list_view = DraggableWorldListWidget()
        # The user's "Список" layout is intentionally a horizontal gallery of
        # portrait previews. IconMode + a real tile width lets Qt distribute
        # objects across the available row instead of stacking them in one
        # narrow column.
        self.list_view.setViewMode(QListView.ViewMode.IconMode)
        self.list_view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list_view.setDragEnabled(False)
        self.list_view.setDragDropMode(QAbstractItemView.DragDropMode.NoDragDrop)
        self.list_view.setDefaultDropAction(Qt.DropAction.CopyAction)
        self.list_view.setToolTip("Перетащите объект на доску или в текстовый редактор, чтобы создать связанную карточку или гиперссылку.")
        self.list_view.setFlow(QListView.Flow.LeftToRight)
        self.list_view.setWrapping(True)
        self.list_view.setResizeMode(QListView.ResizeMode.Adjust)
        self.list_view.setMovement(QListView.Movement.Static)
        self.list_view.setGridSize(QSize(100, 145))
        self.list_view.setSpacing(2)
        self.list_view.setMinimumWidth(190)
        self.list_view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list_view.setLayoutMode(QListView.LayoutMode.Batched)
        self.list_view.setBatchSize(48)
        self.list_view.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.list_view.setUniformItemSizes(True)
        self.list_view.setIconSize(QSize(0, 0))
        self.list_view.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list_view.customContextMenuRequested.connect(self._object_context_menu)
        self.list_view.itemDoubleClicked.connect(self._open_item)

        self.grid_view = DraggableWorldListWidget()
        # "Карточки" is a horizontal catalogue row: large thumbnail on the
        # left and title/description on the right. Use ListMode so every row
        # spans the current viewport width instead of forming narrow columns.
        self.grid_view.setViewMode(QListView.ViewMode.ListMode)
        self.grid_view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.grid_view.setDragEnabled(False)
        self.grid_view.setDragDropMode(QAbstractItemView.DragDropMode.NoDragDrop)
        self.grid_view.setDefaultDropAction(Qt.DropAction.CopyAction)
        self.grid_view.setToolTip("Перетащите объект на доску или в текстовый редактор, чтобы создать связанную карточку или гиперссылку.")
        self.grid_view.setFlow(QListView.Flow.TopToBottom)
        self.grid_view.setWrapping(False)
        self.grid_view.setResizeMode(QListView.ResizeMode.Adjust)
        self.grid_view.setMovement(QListView.Movement.Static)
        self.grid_view.setSpacing(6)
        self.grid_view.setUniformItemSizes(False)
        self.grid_view.setIconSize(QSize(0, 0))
        self.grid_view.setContextMenuPolicy(Qt.CustomContextMenu)
        self.grid_view.customContextMenuRequested.connect(self._object_context_menu_grid)
        self.grid_view.itemDoubleClicked.connect(self._open_item)

        self.views = QStackedWidget()
        self.views.addWidget(self.list_view)
        self.views.addWidget(self.grid_view)
        self.current_view_mode = "list"

        self.list_button = QToolButton()
        self.list_button.setIcon(make_tool_icon("cards"))
        self.list_button.setIconSize(QSize(18, 18))
        self.list_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.list_button.setToolTip("Список")
        self.list_button.setAccessibleName("Список")
        self.list_button.setCheckable(True)
        self.list_button.setAutoRaise(False)
        self.list_button.setFixedSize(28, 28)
        self.list_button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.list_button.setProperty("worldViewToggle", True)
        self.grid_button = QToolButton()
        self.grid_button.setIcon(make_tool_icon("list"))
        self.grid_button.setIconSize(QSize(18, 18))
        self.grid_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.grid_button.setToolTip("Карточки")
        self.grid_button.setAccessibleName("Карточки")
        self.grid_button.setCheckable(True)
        self.grid_button.setAutoRaise(False)
        self.grid_button.setFixedSize(28, 28)
        self.grid_button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.grid_button.setProperty("worldViewToggle", True)
        self.list_button.setChecked(True)
        self.list_button.clicked.connect(lambda: self.set_view_mode("list"))
        self.grid_button.clicked.connect(lambda: self.set_view_mode("grid"))

        self.add_object_button = QPushButton("＋ Объект")
        self.add_object_button.setObjectName("worldAddObjectButton")
        self.add_object_button.setToolTip("Создать объект мира")
        self.add_object_button.setFixedSize(84, 28)
        self.add_object_button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.add_object_button.clicked.connect(self._create_object)
        self.add_category_button = QPushButton("＋ Категория")
        self.add_category_button.setObjectName("worldAddCategoryButton")
        self.add_category_button.clicked.connect(self._create_category)

        # The dock titlebar places the panel name and this action on one line.
        self.add_category_button.setFixedHeight(30)

        category_box = QWidget()
        category_box.setObjectName("worldCategoriesPane")
        category_layout = QVBoxLayout(category_box)
        category_layout.setContentsMargins(8, 6, 8, 8)
        category_layout.setSpacing(8)
        self.categories_heading = QLabel("Категории")
        self.categories_heading.setObjectName("worldCategoriesHeading")
        self.categories_heading.setFixedHeight(30)
        category_layout.addWidget(self.categories_heading)
        category_layout.addWidget(self.categories, 1)

        objects_box = QWidget()
        objects_box.setObjectName("worldObjectsPane")
        objects_layout = QVBoxLayout(objects_box)
        objects_layout.setContentsMargins(14, 6, 6, 6)
        objects_layout.setSpacing(6)

        # Keep the selected category name on its own full-width line.  In the
        # previous one-row header, the search/view/create controls consumed
        # most of the available width and labels degraded to "Перс…"/"Лока…".
        objects_header = QVBoxLayout()
        objects_header.setContentsMargins(0, 0, 0, 2)
        objects_header.setSpacing(4)
        self.category_title = QLabel("Выберите категорию")
        self.category_title.setObjectName("worldSelectedCategoryTitle")
        self.category_title.setMinimumWidth(0)
        self.category_title.setMinimumHeight(22)
        self.category_title.setMaximumHeight(24)
        self.category_title.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.category_title.setStyleSheet("font-weight: 650; padding-left: 2px;")
        self.category_title.setToolTip("Выберите категорию")
        objects_header.addWidget(self.category_title)

        objects_controls = QHBoxLayout()
        objects_controls.setContentsMargins(0, 0, 0, 0)
        objects_controls.setSpacing(4)
        objects_controls.addStretch(1)
        objects_controls.addWidget(self.search_button)
        objects_controls.addWidget(self.list_button)
        objects_controls.addWidget(self.grid_button)
        objects_controls.addWidget(self.add_object_button)
        objects_header.addLayout(objects_controls)

        objects_layout.addLayout(objects_header)
        objects_layout.addWidget(self.search)
        objects_layout.addWidget(self.views, 1)

        # Give Russian category names enough room without forcing the object
        # browser into a narrow strip. Users can still resize the splitter.
        category_box.setMinimumWidth(160)
        category_box.setMaximumWidth(184)
        category_box.setStyleSheet("""
            QWidget#worldCategoriesPane {
                border-right: 1px solid rgba(127, 139, 153, 0.28);
            }
            QLabel#worldCategoriesHeading {
                background: transparent;
                border: none;
                padding-left: 3px;
                font-size: 10pt;
                font-weight: 700;
            }
        """)
        objects_box.setMinimumWidth(270)
        objects_box.setStyleSheet("QWidget#worldObjectsPane { border: none; }")
        splitter = QSplitter(Qt.Horizontal)
        splitter.setObjectName("worldPanelSplitter")
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(category_box)
        splitter.addWidget(objects_box)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([164, 280])

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        layout.addWidget(splitter, 1)

    def _update_category_title_elision(self) -> None:
        full_text = str(getattr(self, "_category_title_full_text", self.category_title.text()))
        width = max(12, self.category_title.contentsRect().width())
        display_text = self.category_title.fontMetrics().elidedText(
            full_text, Qt.TextElideMode.ElideRight, width
        )
        self.category_title.setText(display_text)
        self.category_title.setToolTip(full_text)

    def _set_search_visible(self, visible: bool) -> None:
        self.search.setVisible(visible)
        if visible:
            self.search_button.setToolTip("Скрыть поиск")
            self.search.setFocus()
            self.search.selectAll()
        else:
            self.search_button.setToolTip("Показать поиск по объектам")
            self.search.clear()
            self._filter_objects("")

    def refresh_theme_icons(self) -> None:
        """Recreate header SVGs after the light/dark palette changes."""
        for button, icon_name in (
            (self.search_button, "search"),
            (self.list_button, "cards"),
            (self.grid_button, "list"),
        ):
            button.setIcon(make_tool_icon(icon_name))
            button.update()

    def set_database(self, db) -> None:
        self.db = db
        if not db:
            self.search_button.setChecked(False)
        self.refresh_categories()

    def refresh_categories(self, select_id: int | None = None) -> None:
        self.categories.clear()
        if not self.db:
            self._category_title_full_text = "Выберите категорию"
            self._update_category_title_elision()
            self._fill_objects([])
            return
        rows = self.db.list_categories()
        for row in rows:
            item = QListWidgetItem(row["name"])
            item.setData(Qt.UserRole, row["id"])
            item.setData(Qt.UserRole + 1, bool(row["is_default"]))
            item.setIcon(make_tool_icon("folder"))
            self.categories.addItem(item)
            if select_id == row["id"]:
                self.categories.setCurrentItem(item)
        if self.categories.count() and self.categories.currentRow() < 0:
            self.categories.setCurrentRow(0)

    def _current_category(self):
        item = self.categories.currentItem()
        if not item:
            return None
        return {"id": int(item.data(Qt.UserRole)), "name": item.text(), "is_default": bool(item.data(Qt.UserRole + 1))}

    def refresh_objects(self) -> None:
        self._category_changed(self.categories.currentItem(), None)

    def _category_changed(self, current, _previous) -> None:
        category = self._current_category()
        if not category or not self.db:
            self._fill_objects([])
            return
        self._category_title_full_text = str(category["name"])
        self._update_category_title_elision()
        self._fill_objects(self.db.list_world_objects(category["id"]))

    def _fill_objects(self, rows: list[dict]) -> None:
        self.list_view.clear()
        self.grid_view.clear()
        for row in rows:
            image_path = row.get("image_path", "")
            resolved_image = self.db.resolve_asset_path(image_path) if image_path and self.db else None
            image_file = str(resolved_image) if resolved_image and resolved_image.exists() else None
            name = str(row.get("name", "Без названия"))
            description = str(row.get("short_description", "") or "")

            # Reversed presentation requested for categories:
            # List mode is image-first, with the title directly below the image.
            list_widget = WorldObjectCardPreview(name, image_file, QSize(70, 96))
            list_item = QListWidgetItem()
            list_item.setData(Qt.UserRole, row["id"])
            list_item.setData(Qt.UserRole + 1, description)
            list_item.setData(Qt.UserRole + 2, name)
            list_item.setData(Qt.UserRole + 3, image_file or "")
            list_item.setToolTip(description or name)
            list_item.setSizeHint(QSize(100, 145))
            list_item.setFlags(list_item.flags() | Qt.ItemFlag.ItemIsDragEnabled)
            self.list_view.addItem(list_item)
            self.list_view.setItemWidget(list_item, list_widget)

            # Card mode is now the horizontal presentation: image on the left,
            # title and description on the right, matching a compact catalogue row.
            grid_widget = WorldObjectPreview(name, description, image_file, QSize(86, 126))
            grid_item = QListWidgetItem()
            grid_item.setData(Qt.UserRole, row["id"])
            grid_item.setData(Qt.UserRole + 1, description)
            grid_item.setData(Qt.UserRole + 2, name)
            grid_item.setToolTip(description or name)
            grid_item.setSizeHint(QSize(max(260, self.grid_view.viewport().width() - 8), 156))
            grid_item.setFlags(grid_item.flags() | Qt.ItemFlag.ItemIsDragEnabled)
            self.grid_view.addItem(grid_item)
            self.grid_view.setItemWidget(grid_item, grid_widget)
        self._filter_objects(self.search.text())
        self._update_list_tile_sizes()
        self._update_object_item_sizes()

    def _update_list_tile_sizes(self) -> None:
        # Keep a genuine two-column portrait gallery at normal dock widths.
        # Shrink slightly only when the user makes the World dock very narrow.
        available = max(180, self.list_view.viewport().width())
        tile_width = max(88, min(112, (available - 8) // 2))
        image_width = max(60, min(78, tile_width - 26))
        image_height = int(image_width * 1.36)
        tile_height = image_height + 48
        self.list_view.setGridSize(QSize(tile_width, tile_height))
        for index in range(self.list_view.count()):
            item = self.list_view.item(index)
            item.setSizeHint(QSize(tile_width, tile_height))
            name = str(item.data(Qt.UserRole + 2) or "Без названия")
            image_path = str(item.data(Qt.UserRole + 3) or "") or None
            self.list_view.setItemWidget(
                item, WorldObjectCardPreview(name, image_path, QSize(image_width, image_height))
            )

    def _update_object_item_sizes(self) -> None:
        """Keep horizontal catalogue rows full-width after dock resizing."""
        width = max(250, self.grid_view.viewport().width() - 8)
        for index in range(self.grid_view.count()):
            item = self.grid_view.item(index)
            item.setSizeHint(QSize(width, 156))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        QTimer.singleShot(0, self._update_category_title_elision)
        QTimer.singleShot(0, self._update_list_tile_sizes)
        QTimer.singleShot(0, self._update_object_item_sizes)

    def set_view_mode(self, mode: str) -> None:
        self.current_view_mode = mode
        is_list = mode == "list"
        self.views.setCurrentIndex(0 if is_list else 1)
        self.list_button.setChecked(is_list)
        self.grid_button.setChecked(not is_list)
        if is_list:
            QTimer.singleShot(0, self._update_list_tile_sizes)
        else:
            QTimer.singleShot(0, self._update_object_item_sizes)

    def _active_view(self) -> QListWidget:
        return self.list_view if self.current_view_mode == "list" else self.grid_view

    def _filter_objects(self, text: str) -> None:
        for view in (self.list_view, self.grid_view):
            for index in range(view.count()):
                item = view.item(index)
                searchable_name = str(item.data(Qt.UserRole + 2) or "")
                searchable_description = str(item.data(Qt.UserRole + 1) or "")
                query = text.strip().casefold()
                item.setHidden(bool(query) and query not in searchable_name.casefold()
                               and query not in searchable_description.casefold())

    def _create_category(self) -> None:
        if not self.db:
            self.status_message.emit("Сначала создайте или откройте проект.")
            return
        name, ok = FramelessTextDialog.get_text(self, "Новая категория", "Название категории:")
        if ok and name.strip():
            try:
                category_id = self.db.create_category(name)
                self.refresh_categories(category_id)
                self.status_message.emit(f"Создана категория: {name.strip()}")
            except Exception as exc:
                StudioMessageDialog.warning(self, "Не удалось создать категорию", str(exc))

    def _create_object(self) -> None:
        category = self._current_category()
        if not self.db or not category:
            self.status_message.emit("Сначала выберите категорию.")
            return
        name, ok = FramelessTextDialog.get_text(self, "Новый объект", f"Название · {category['name']}:")
        if ok and name.strip():
            object_id = self.db.create_world_object(category["id"], name)
            self._category_changed(self.categories.currentItem(), None)
            self.status_message.emit(f"Создан объект: {name.strip()}")
            # Open the new object immediately so the user can add its initial information.
            self.open_object_requested.emit(object_id)

    def _open_item(self, item: QListWidgetItem) -> None:
        object_id = item.data(Qt.UserRole)
        if object_id:
            self.open_object_requested.emit(int(object_id))

    def _context_menu_for(self, item: QListWidgetItem | None, view: QListWidget, position) -> None:
        if not item or not self.db:
            return
        object_id = int(item.data(Qt.UserRole))
        row = self.db.get_world_object(object_id)
        if not row:
            return
        menu = QMenu(self)
        open_action = menu.addAction("Открыть")
        rename_action = menu.addAction("Переименовать")
        duplicate_action = menu.addAction("Дублировать")
        menu.addSeparator()
        delete_action = menu.addAction("Удалить")
        chosen = menu.exec(view.viewport().mapToGlobal(position))
        if chosen == open_action:
            self.open_object_requested.emit(object_id)
        elif chosen == rename_action:
            name, ok = FramelessTextDialog.get_text(self, "Переименовать объект", "Новое название:", text=row["name"])
            if ok and name.strip():
                self.db.update_world_object(object_id, name=name.strip())
                self._category_changed(self.categories.currentItem(), None)
        elif chosen == duplicate_action:
            category = self._current_category()
            if category:
                new_id = self.db.create_world_object(category["id"], f"{row['name']} — копия")
                self.db.update_world_object(
                    new_id,
                    short_description=row["short_description"],
                    description=row["description"],
                    image_path=row["image_path"],
                    extra_json=row["extra_json"],
                )
                self._category_changed(self.categories.currentItem(), None)
        elif chosen == delete_action:
            confirmed = StudioMessageDialog.question(
                self,
                "Удалить объект",
                f"Удалить «{row['name']}»?",
            )
            if confirmed:
                self.db.delete_world_object(object_id)
                self._category_changed(self.categories.currentItem(), None)

    def _object_context_menu(self, position) -> None:
        self._context_menu_for(self.list_view.itemAt(position), self.list_view, position)

    def _object_context_menu_grid(self, position) -> None:
        self._context_menu_for(self.grid_view.itemAt(position), self.grid_view, position)

    def _category_context_menu(self, position) -> None:
        item = self.categories.itemAt(position)
        if not item or not self.db:
            return
        category_id = int(item.data(Qt.UserRole))
        is_default = bool(item.data(Qt.UserRole + 1))
        menu = QMenu(self)
        create_action = menu.addAction("Создать объект")
        menu.addSeparator()
        rename_action = menu.addAction("Переименовать")
        delete_action = menu.addAction("Удалить")
        rename_action.setEnabled(not is_default)
        delete_action.setEnabled(not is_default)
        chosen = menu.exec(self.categories.viewport().mapToGlobal(position))
        if chosen == create_action:
            self.categories.setCurrentItem(item)
            self._create_object()
        elif chosen == rename_action and not is_default:
            name, ok = FramelessTextDialog.get_text(self, "Переименовать категорию", "Новое название:", text=item.text())
            if ok and name.strip():
                try:
                    self.db.rename_category(category_id, name.strip())
                    self.refresh_categories(category_id)
                except Exception as exc:
                    StudioMessageDialog.warning(self, "Не удалось переименовать", str(exc))
        elif chosen == delete_action and not is_default:
            confirmed = StudioMessageDialog.question(
                self,
                "Удалить категорию",
                f"Удалить категорию «{item.text()}» и все её объекты?",
            )
            if confirmed:
                self.db.delete_category(category_id)
                self.refresh_categories()
