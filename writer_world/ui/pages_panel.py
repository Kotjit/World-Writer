from __future__ import annotations

from PySide6.QtCore import Qt, Signal, QMimeData, QPointF, QRectF
from .dialogs import FramelessTextDialog, StudioMessageDialog
from ..theme import current_accent_color
from .tool_panel import _make_icon
from PySide6.QtGui import QBrush, QColor, QCursor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QAbstractItemView,
    QLabel,
    QMenu,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QStyledItemDelegate,
    QStyle,
    QStyleOptionViewItem,
    QVBoxLayout,
    QWidget,
)


PAGE_MIME_TYPE = "application/x-writerworld-page"
PAGE_NODE_TYPE_MIME = "application/x-writerworld-node-type"


class PagesItemDelegate(QStyledItemDelegate):
    """Draw item content only; unified row selection is painted by the tree."""

    def initStyleOption(self, option, index) -> None:
        # QStyledItemDelegate.paint() calls initStyleOption() internally.
        # Clearing State_Selected only in paint() before calling super().paint()
        # is ineffective: the base implementation rebuilds the option from the
        # model and restores the selected state, painting a native highlight
        # behind the decoration (the icon) in addition to DraggablePagesTree's
        # full-row background.
        super().initStyleOption(option, index)
        option.state &= ~QStyle.StateFlag.State_Selected
        option.state &= ~QStyle.StateFlag.State_HasFocus
        option.state &= ~QStyle.StateFlag.State_KeyboardFocusChange
        option.state &= ~QStyle.StateFlag.State_MouseOver
        option.backgroundBrush = QBrush(Qt.BrushStyle.NoBrush)


class DraggablePagesTree(QTreeWidget):
    """Tree that exports page IDs for drops into the editor or board."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setAutoExpandDelay(750)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        # Preserve focus/keyboard navigation, but do not let the item delegate
        # add a second focus frame on top of the selected row.
        self.setItemDelegate(PagesItemDelegate(self))
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setAutoScroll(True)
        self.setAutoScrollMargin(28)
        self.setExpandsOnDoubleClick(True)
        self.setToolTip(
            "Перетаскивайте страницы в редактор или на доску. "
            "Перетаскивайте элементы друг на друга, чтобы переместить их в папки."
        )

    def _row_state_colors(self):
        app = QApplication.instance()
        dark = bool(app.property("writerWorldDarkTheme")) if app else True
        selected = QColor("#39414B") if dark else QColor("#E5E5E5")
        hovered = QColor("#303740") if dark else QColor("#ECECEC")
        border = QColor("#55616F") if dark else QColor("#C8C8C8")
        return selected, hovered, border

    def drawRow(self, painter, option, index) -> None:
        """Paint selection across the full width, including indentation gutter."""
        selected = self.selectionModel().isSelected(index)
        pointer_index = self.indexAt(self.viewport().mapFromGlobal(QCursor.pos()))
        hovered = pointer_index.isValid() and pointer_index == index
        selected_color, hover_color, border_color = self._row_state_colors()
        row_rect = QRectF(
            3.0, float(option.rect.top() + 1),
            max(1.0, float(self.viewport().width() - 6)),
            max(1.0, float(option.rect.height() - 2)),
        )
        # QTreeWidget's native row painter still receives State_Selected even
        # though the delegate clears it. On some Qt styles this paints the
        # platform Highlight over the icon/branch gutter (a bright yellow block).
        # Clear selection/focus for the native pass; our row surface below is
        # the only selected-state background.
        clean_option = QStyleOptionViewItem(option)
        clean_option.state &= ~QStyle.StateFlag.State_Selected
        clean_option.state &= ~QStyle.StateFlag.State_HasFocus
        clean_option.state &= ~QStyle.StateFlag.State_KeyboardFocusChange
        if selected or hovered:
            painter.save()
            try:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                painter.setBrush(selected_color if selected else hover_color)
                painter.setPen(QPen(border_color, 1.0) if selected else Qt.PenStyle.NoPen)
                painter.drawRoundedRect(row_rect, 5.0, 5.0)
                if selected:
                    # A restrained, blended accent instead of the saturated
                    # theme color; keep the indicator narrow and inside the row.
                    accent = QColor(current_accent_color())
                    accent.setAlpha(105)
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(accent)
                    painter.drawRoundedRect(
                        QRectF(row_rect.left() + 1.0, row_rect.top() + 6.0,
                               2.0, max(1.0, row_rect.height() - 12.0)),
                        1.0, 1.0,
                    )
            finally:
                painter.restore()
        super().drawRow(painter, clean_option, index)

    def drawBranches(self, painter, rect, index) -> None:
        """Draw only the disclosure chevron; drawRow owns the full row surface.

        Repainting a second rounded background through the clipped branch
        gutter caused overlapping anti-aliased corners and pale seams at the
        left edge of selected rows. The single row pass already covers this
        gutter, so branch painting is limited to the folder indicator.
        """
        if not self.model().hasChildren(index):
            return
        center_x = float(rect.right()) - max(1.0, self.indentation() / 2.0)
        center_y = float(rect.center().y())
        selected = self.selectionModel().isSelected(index)
        color = QColor(current_accent_color()) if selected else QColor("#A2A9B3")
        painter.save()
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setPen(QPen(
                color, 1.5, Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin,
            ))
            if self.isExpanded(index):
                points = (QPointF(center_x - 3.0, center_y - 1.5),
                          QPointF(center_x, center_y + 1.5),
                          QPointF(center_x + 3.0, center_y - 1.5))
            else:
                points = (QPointF(center_x - 1.5, center_y - 3.0),
                          QPointF(center_x + 1.5, center_y),
                          QPointF(center_x - 1.5, center_y + 3.0))
            painter.drawPolyline(QPolygonF(points))
        finally:
            painter.restore()

    def mouseDoubleClickEvent(self, event) -> None:
        # QTreeWidget expands a folder by itself before emitting
        # itemDoubleClicked. Toggling it again in a signal handler immediately
        # collapsed it, making folders look impossible to open. Handle the
        # double-click here and keep Qt's automatic expansion disabled.
        item = self.itemAt(event.position().toPoint())
        if item is None:
            super().mouseDoubleClickEvent(event)
            return
        panel = self.parentWidget()
        while panel is not None and not isinstance(panel, PagesPanel):
            panel = panel.parentWidget()
        if panel is None or not panel.db:
            super().mouseDoubleClickEvent(event)
            return
        page_id = item.data(0, Qt.ItemDataRole.UserRole)
        row = panel.db.get_page(int(page_id)) if page_id is not None else None
        if row and row["node_type"] == "folder":
            # Let QTreeWidget handle folders natively. In particular, don't
            # toggle on itemClicked as well: a double click then toggles twice.
            super().mouseDoubleClickEvent(event)
            return
        if row and row["node_type"] == "page":
            panel.open_page_requested.emit(int(page_id))
            event.accept()
            return
        event.accept()

    def mimeTypes(self):
        return [PAGE_MIME_TYPE, PAGE_NODE_TYPE_MIME, "text/plain"]

    def mimeData(self, items):
        mime = QMimeData()
        if not items:
            return mime
        item = items[0]
        node_type = item.data(0, Qt.ItemDataRole.UserRole + 1)
        page_id = item.data(0, Qt.ItemDataRole.UserRole)
        if page_id is not None:
            mime.setData(PAGE_MIME_TYPE, str(int(page_id)).encode("ascii"))
            mime.setData(PAGE_NODE_TYPE_MIME, str(node_type or "page").encode("ascii"))
            mime.setText(item.text(0))
        return mime

    def supportedDropActions(self):
        return Qt.DropAction.MoveAction | Qt.DropAction.CopyAction

    def dragMoveEvent(self, event) -> None:
        if event.source() != self or not event.mimeData().hasFormat(PAGE_MIME_TYPE):
            event.ignore()
            return
        try:
            source_id = int(
                bytes(event.mimeData().data(PAGE_MIME_TYPE)).decode("ascii").strip()
            )
        except (TypeError, ValueError, UnicodeDecodeError):
            event.ignore()
            return
        panel = self.parentWidget()
        while panel is not None and not isinstance(panel, PagesPanel):
            panel = panel.parentWidget()
        source_row = panel.db.get_page(source_id) if panel and panel.db else None
        if source_row is None:
            event.ignore()
            return

        target_item = self.itemAt(event.position().toPoint())
        if target_item is not None and self.dropIndicatorPosition() == QAbstractItemView.DropIndicatorPosition.OnItem:
            target_id = int(target_item.data(0, Qt.ItemDataRole.UserRole))
            target_type = str(target_item.data(0, Qt.ItemDataRole.UserRole + 1) or "page")
            # Only folders are legal containment targets. A page already in a
            # folder cannot be dropped onto that same folder again: such a
            # no-op used to move it to the end and looked like a duplicate.
            if target_type != "folder" or source_id == target_id:
                event.ignore()
                return
            if source_row["parent_id"] == target_id:
                event.ignore()
                return
        event.setDropAction(Qt.DropAction.MoveAction)
        event.accept()

    def dropEvent(self, event) -> None:
        if event.source() != self or not event.mimeData().hasFormat(PAGE_MIME_TYPE):
            event.ignore()
            return
        try:
            page_id = int(bytes(event.mimeData().data(PAGE_MIME_TYPE)).decode("ascii").strip())
            source_type = (
                bytes(event.mimeData().data(PAGE_NODE_TYPE_MIME)).decode("ascii", errors="ignore")
                if event.mimeData().hasFormat(PAGE_NODE_TYPE_MIME) else "page"
            )
        except (TypeError, ValueError, UnicodeDecodeError):
            event.ignore()
            return
        if source_type not in {"page", "folder"}:
            event.ignore()
            return
        panel = self.parentWidget()
        while panel is not None and not isinstance(panel, PagesPanel):
            panel = panel.parentWidget()
        if panel is None or not panel.db:
            event.ignore()
            return

        source_row = panel.db.get_page(page_id)
        if not source_row or source_row["node_type"] != source_type:
            event.ignore()
            return

        position = event.position().toPoint()
        target_item = self.itemAt(position)
        indicator = self.dropIndicatorPosition()
        destination_parent = None
        destination_index = None

        if target_item is not None:
            target_id = int(target_item.data(0, Qt.ItemDataRole.UserRole))
            target_row = panel.db.get_page(target_id)
            if not target_row:
                event.ignore()
                return
            if indicator == QAbstractItemView.DropIndicatorPosition.OnItem:
                if target_row["node_type"] != "folder":
                    # A folder must never be dropped into a page/document.
                    # The same rule applies to pages, preventing accidental
                    # hidden nesting when the pointer lands on a file row.
                    panel.status_message.emit("Вложить элемент можно только в папку.")
                    event.ignore()
                    return
                if source_row["parent_id"] == target_id:
                    panel.status_message.emit("Элемент уже находится в этой папке.")
                    event.ignore()
                    return
                destination_parent = target_id
                destination_index = None
            elif indicator in (
                QAbstractItemView.DropIndicatorPosition.AboveItem,
                QAbstractItemView.DropIndicatorPosition.BelowItem,
            ):
                destination_parent = target_row["parent_id"]
                siblings = [
                    row for row in panel.db.list_pages()
                    if row["parent_id"] == destination_parent
                ]
                target_index = next(
                    (i for i, row in enumerate(siblings) if int(row["id"]) == target_id),
                    len(siblings),
                )
                destination_index = target_index + (
                    1 if indicator == QAbstractItemView.DropIndicatorPosition.BelowItem else 0
                )
            else:
                # Between rows or on the viewport: return the item to the root.
                destination_parent = None
                root_rows = [row for row in panel.db.list_pages() if row["parent_id"] is None]
                destination_index = len(root_rows)
        else:
            destination_parent = None
            destination_index = len(
                [row for row in panel.db.list_pages() if row["parent_id"] is None]
            )

        # Normalize the destination index exactly once after source removal.
        # Reject no-op drops (the same item position or the same containing
        # folder) instead of issuing an UPDATE that appears to duplicate it.
        if source_row["parent_id"] == destination_parent:
            siblings = [
                row for row in panel.db.list_pages()
                if row["parent_id"] == destination_parent
            ]
            source_index = next(
                (i for i, row in enumerate(siblings) if int(row["id"]) == page_id),
                None,
            )
            if source_index is not None:
                normalized_index = (
                    len(siblings) if destination_index is None else int(destination_index)
                )
                if source_index < normalized_index:
                    normalized_index -= 1
                if normalized_index == source_index:
                    panel.status_message.emit("Элемент уже находится на этом месте.")
                    event.ignore()
                    return
                destination_index = normalized_index

        try:
            panel.db.move_page(page_id, destination_parent, destination_index)
        except ValueError as exc:
            panel.status_message.emit(str(exc))
            event.ignore()
            return

        panel.refresh(page_id)
        panel.status_message.emit("Положение элемента изменено.")
        event.setDropAction(Qt.DropAction.MoveAction)
        event.accept()


class PagesPanel(QWidget):
    open_page_requested = Signal(int)
    status_message = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.db = None
        self.tree = DraggablePagesTree(self)
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(17)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._context_menu)

        # The dock titlebar hosts the title and this action on one shared row.
        self.add_button = QPushButton("＋")
        self.add_button.setToolTip("Создать страницу или папку")
        self.add_button.setObjectName("pagesAddButton")
        self.add_button.setFixedSize(32, 28)
        self.add_button.clicked.connect(self._new_menu)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 8)
        layout.setSpacing(0)
        layout.addWidget(self.tree, 1)

    def set_database(self, db) -> None:
        self.db = db
        self.refresh()

    def refresh(self, select_id: int | None = None) -> None:
        expanded_ids = set()
        for index in range(self.tree.topLevelItemCount()):
            stack = [self.tree.topLevelItem(index)]
            while stack:
                old_item = stack.pop()
                old_id = old_item.data(0, Qt.ItemDataRole.UserRole)
                if old_id is not None and old_item.isExpanded():
                    expanded_ids.add(int(old_id))
                stack.extend(old_item.child(i) for i in range(old_item.childCount()))
        self.tree.clear()
        if not self.db:
            return
        rows = self.db.list_pages()
        items: dict[int, QTreeWidgetItem] = {}
        # Build every item first, then connect the hierarchy. This remains
        # correct even when an old page with a small ID is moved into a newer
        # folder with a larger ID (parent_id order is not always topological).
        for row in rows:
            item = QTreeWidgetItem([row["title"]])
            item.setData(0, Qt.UserRole, row["id"])
            item.setData(0, Qt.UserRole + 1, row["node_type"])
            item.setToolTip(0, "Папка" if row["node_type"] == "folder" else "Страница")
            # Use the reviewed Claude icon assets instead of platform-native
            # folder/file glyphs, which differed between Windows and Linux.
            item.setIcon(0, _make_icon("folder" if row["node_type"] == "folder" else "page"))
            items[int(row["id"])] = item
        for row in rows:
            item = items[int(row["id"])]
            parent_id = row["parent_id"]
            parent_item = items.get(int(parent_id)) if parent_id is not None else None
            if parent_item is not None:
                parent_item.addChild(item)
            else:
                self.tree.addTopLevelItem(item)
        # Restore the user's expanded folders instead of expanding everything
        # on every refresh. This makes newly created/nested folders browsable
        # without the tree unexpectedly snapping open after every action.
        for folder_id in expanded_ids:
            if folder_id in items:
                items[folder_id].setExpanded(True)
        if select_id in items:
            selected = items[select_id]
            ancestor = selected.parent()
            while ancestor is not None:
                ancestor.setExpanded(True)
                ancestor = ancestor.parent()
            self.tree.setCurrentItem(selected)
            self.tree.scrollToItem(
                selected, QAbstractItemView.ScrollHint.PositionAtCenter
            )

    def _selected_data(self):
        item = self.tree.currentItem()
        if not item or not self.db:
            return None, None
        page_id = item.data(0, Qt.UserRole)
        return item, self.db.get_page(int(page_id)) if page_id else None

    def _new_menu(self) -> None:
        # Keep the popup anchored to the dock action, but parent the follow-up
        # dialog to the main window (not this narrow sidebar).  Centering a
        # 380 px dialog over a ~200 px dock can place half of it off-screen.
        menu = QMenu(self)
        page_action = menu.addAction("Новая страница…")
        folder_action = menu.addAction("Новая папка…")
        chosen = menu.exec(self.add_button.mapToGlobal(self.add_button.rect().bottomLeft()))
        if chosen == page_action:
            self._create("page")
        elif chosen == folder_action:
            self._create("folder")

    def _target_parent(self) -> int | None:
        _item, row = self._selected_data()
        if not row:
            return None
        if row["node_type"] == "folder":
            return int(row["id"])
        return row["parent_id"]

    def _create(self, node_type: str) -> None:
        if not self.db:
            self.status_message.emit("Сначала создайте или откройте проект.")
            return
        label = "Новая папка" if node_type == "folder" else "Новая страница"
        dialog_parent = self.window()
        try:
            title, ok = FramelessTextDialog.get_text(
                dialog_parent, label, "Название:",
                placeholder="Введите название",
                accept_text="Создать",
            )
            if not ok:
                return
            clean_title = title.strip()
            if not clean_title:
                self.status_message.emit("Введите название перед созданием.")
                return

            new_id = self.db.create_page(clean_title, node_type, self._target_parent())
            self.refresh(new_id)
            # A created page must become the active editor tab. Previously it
            # was only selected in the tree, which looked like a no-op because
            # the open document in the center never changed.
            if node_type == "page":
                self.open_page_requested.emit(int(new_id))
            self.status_message.emit(f"Создано: {clean_title}")
        except Exception as exc:
            message = f"Не удалось создать элемент «{clean_title if 'clean_title' in locals() else label}»: {exc}"
            self.status_message.emit(message)
            StudioMessageDialog.warning(dialog_parent, "Ошибка создания", str(exc))

    def _context_menu(self, position) -> None:
        item = self.tree.itemAt(position)
        if item:
            self.tree.setCurrentItem(item)
        _item, row = self._selected_data()
        menu = QMenu(self)
        if row:
            open_action = menu.addAction("Открыть") if row["node_type"] == "page" else None
            menu.addSeparator()
            inside_label = "внутри" if row["node_type"] == "folder" else "рядом"
            new_page = menu.addAction(f"Создать страницу {inside_label}")
            new_folder = menu.addAction(f"Создать папку {inside_label}")
            menu.addSeparator()
            rename = menu.addAction("Переименовать")
            duplicate = menu.addAction("Дублировать")
            type_action = menu.addAction("Сделать папкой" if row["node_type"] == "page" else "Сделать страницей")
            menu.addSeparator()
            delete = menu.addAction("Удалить")
        else:
            open_action = None
            new_page = menu.addAction("Новая страница")
            new_folder = menu.addAction("Новая папка")
            rename = duplicate = type_action = delete = None
        chosen = menu.exec(self.tree.viewport().mapToGlobal(position))
        if not chosen:
            return
        if open_action is not None and chosen == open_action:
            self.open_page_requested.emit(int(row["id"]))
        elif chosen == new_page:
            self._create("page")
        elif chosen == new_folder:
            self._create("folder")
        elif row and chosen == rename:
            title, ok = FramelessTextDialog.get_text(self.window(), "Переименовать", "Новое название:", text=row["title"])
            if ok and title.strip():
                self.db.update_page(int(row["id"]), title=title.strip())
                self.refresh(int(row["id"]))
        elif row and chosen == duplicate:
            title = f"{row['title']} — копия"
            new_id = self.db.create_page(title, row["node_type"], row["parent_id"])
            if row["node_type"] == "page":
                self.db.update_page(new_id, content=row["content"])
            self.refresh(new_id)
            if row["node_type"] == "page":
                self.open_page_requested.emit(int(new_id))
        elif row and chosen == type_action:
            new_type = "folder" if row["node_type"] == "page" else "page"
            if new_type == "page" and self.db.page_has_children(int(row["id"])):
                StudioMessageDialog.information(
                    self.window(),
                    "Нельзя изменить тип",
                    "Сначала переместите или удалите вложенные элементы. Папка с содержимым не может стать страницей.",
                )
                return
            self.db.update_page(int(row["id"]), node_type=new_type)
            self.refresh(int(row["id"]))
        elif row and chosen == delete:
            confirmed = StudioMessageDialog.question(
                self.window(),
                "Удалить элемент",
                f"Удалить «{row['title']}»? Вложенные элементы папки тоже будут удалены.",
            )
            if confirmed:
                self.db.delete_page(int(row["id"]))
                self.refresh()

