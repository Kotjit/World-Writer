from __future__ import annotations

from pathlib import Path
import json
from math import ceil, hypot

from ..theme import current_accent_color
from .paged_editor import A4_HEIGHT_PX, A4_WIDTH_PX, PaginatedDocumentWidget
from .dialogs import (
    FramelessDialog,
    FramelessTextDialog,
    StudioColorDialog,
    StudioFileDialog,
    StudioMessageDialog,
    TableSizePickerDialog,
)
from .story_flow import (
    STORY_NODE_TYPES, STORY_CONNECTION_TYPES, StoryVariablesDialog,
    StoryFlowReportDialog, DialogueBatchDialog, validate_story_flow, initial_story_fields,
    infer_connection_type, calculate_flow_layout, normalize_choice_options,
    missing_choice_options,
)

from PySide6.QtCore import Qt, QTimer, Signal, QSize, QSizeF, QPointF, QRect, QRectF
from PySide6.QtGui import (
    QAction,
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QPainter,
    QPen,
    QPainterPath,
    QPainterPathStroker,
    QPolygonF,
    QTextDocument,
    QPixmap,
    QIcon,
)
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QSizePolicy,
    QFormLayout,
    QGraphicsItem,
    QGraphicsRectItem,
    QGraphicsPathItem,
    QGraphicsScene,
    QGraphicsView,
    QGraphicsProxyWidget,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QStackedWidget,
    QStyle,
    QTabWidget,
    QTabBar,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
    QMenu,
)


PAGE_MIME_TYPE = "application/x-writerworld-page"
PAGE_NODE_TYPE_MIME = "application/x-writerworld-node-type"
WORLD_OBJECT_MIME_TYPE = "application/x-writerworld-world-object"


class DocumentEditor(QWidget):
    """Real A4 document editor hosted by Chromium's contenteditable engine."""

    page_open_requested = Signal(int)
    world_object_open_requested = Signal(int)
    formatting_state_changed = Signal(bool, bool, bool)

    def __init__(self, db, page_id: int, parent=None):
        super().__init__(parent)
        self.db = db
        self.page_id = int(page_id)
        self._loading = True
        self._view_scale = 1.0
        self._page_count = 1

        row = self.db.get_page(self.page_id) if self.db else None
        initial_html = str(row.get("content") or "") if row else ""
        self.paged_editor = PaginatedDocumentWidget(db, self.page_id, initial_html, self)
        self.view = self.paged_editor.view
        self.text = self.paged_editor
        self.paged_editor.page_open_requested.connect(self.page_open_requested.emit)
        self.paged_editor.world_object_open_requested.connect(self.world_object_open_requested.emit)
        self.paged_editor.formatting_state_changed.connect(self.formatting_state_changed.emit)
        self.paged_editor.page_count_changed.connect(self._page_count_changed)
        self.paged_editor.content_changed.connect(self._text_changed)

        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.setInterval(700)
        self.save_timer.timeout.connect(self.save_now)

        self.resize_timer = QTimer(self)
        self.resize_timer.setSingleShot(True)
        self.resize_timer.setInterval(80)
        self.resize_timer.timeout.connect(self._fit_view_to_page)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.paged_editor)
        self._loading = False
        QTimer.singleShot(0, self._fit_view_to_page)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.resize_timer.start()

    def showEvent(self, event) -> None:
        """Re-fit after a tab/editor first becomes visible.

        The first queued fit can run while a newly-created editor is still in
        a hidden tab. In that case _fit_view_to_page() intentionally returns;
        schedule another pass after Qt has completed the show/layout event.
        """
        super().showEvent(event)
        QTimer.singleShot(0, self._fit_view_to_page)

    def _page_count_changed(self, count: int) -> None:
        self._page_count = max(1, int(count))
        # Browser pagination is already complete when this signal is emitted.
        # We only update the zoom/scroll presentation, never rebuild page DOM.
        self._fit_view_to_page()

    def _fit_view_to_page(self) -> None:
        """Fit A4 sheets using the QWidget geometry of QWebEngineView.

        QWebEngineView is a QWidget, not QAbstractScrollArea, and therefore has
        no viewport() method. Calling viewport() here raised on every initial
        fit/page-count update under PySide6 6.12 and could interrupt editor
        startup. contentsRect() is the correct size source for this widget.
        """
        view = self.view
        if view is None or not view.isVisible() or view.width() <= 0 or view.height() <= 0:
            return
        available = view.contentsRect()
        width = max(200, available.width() - 44)
        height = max(200, available.height() - 44)
        scale = min(1.0, width / A4_WIDTH_PX, height / A4_HEIGHT_PX)
        scale = max(0.35, scale)
        if abs(scale - self._view_scale) > 0.005:
            self._view_scale = scale
            self.paged_editor.set_zoom(scale)

    def refresh_theme(self) -> None:
        self.paged_editor.refresh_theme()

    def _text_changed(self) -> None:
        if not self._loading:
            self.save_timer.start()

    def save_now(self) -> None:
        """Flush Chromium's current editable DOM to SQLite before lifecycle changes."""
        self.save_timer.stop()
        if not self.paged_editor._ready:
            return
        from PySide6.QtCore import QEventLoop
        loop = QEventLoop(self)
        finished = {"done": False}

        def saved() -> None:
            finished["done"] = True
            if loop.isRunning():
                loop.quit()

        QTimer.singleShot(4000, loop.quit)
        self.paged_editor.save_content(saved)
        if not finished["done"]:
            loop.exec()
        if not finished["done"]:
            raise RuntimeError("Не удалось получить HTML документа из редактора Chromium за 4 секунды.")

    def _insert_hyperlink_dialog(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Вставить ссылку")
        form = QFormLayout(dialog)
        title_edit = QLineEdit(dialog)
        title_edit.setPlaceholderText("Текст ссылки")
        url_edit = QLineEdit(dialog)
        url_edit.setPlaceholderText("https://example.com")
        form.addRow("Название", title_edit)
        form.addRow("URL", url_edit)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, parent=dialog)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Вставить")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Отмена")
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        title, url = title_edit.text().strip(), url_edit.text().strip()
        if not url:
            StudioMessageDialog.warning(self, "Не удалось вставить ссылку", "Укажи URL ссылки.")
            return
        self.paged_editor.run_js(
            f"window.wwInsertLink({json.dumps(url, ensure_ascii=False)}, {json.dumps(title or url, ensure_ascii=False)});"
        )

    def _show_action_result(self, title: str, message: str) -> None:
        StudioMessageDialog.warning(self, title, message)

    def refresh_formatting_state(self) -> None:
        self.paged_editor.refresh_formatting_state()

    def apply_formatting_action(self, action: str, enabled: bool) -> None:
        if action in {"bold", "italic", "underline"}:
            self.paged_editor.apply_formatting_action(action, bool(enabled))

    def apply_action(self, action: str) -> None:
        if action in {"bold", "italic", "underline"}:
            self.paged_editor.apply_action(action)
            return
        if action == "bullet" or action.startswith("bullet:"):
            style = action.partition(":")[2] or "disc"
            style_map = {"disc": "disc", "circle": "circle", "square": "square"}
            self.paged_editor.run_js(
                f"window.wwSetList('unordered', {json.dumps(style_map.get(style, 'disc'))});"
            )
            return
        if action == "numbered" or action.startswith("numbered:"):
            style = action.partition(":")[2] or "decimal"
            start = 1
            if style == "start":
                start, ok = FramelessTextDialog.get_int(
                    self, "Начало нумерации", "Первый номер списка:",
                    value=1, minimum=1, maximum=9999, accept_text="Применить",
                )
                if not ok:
                    return
                style = "decimal"
            style_map = {
                "decimal": "decimal", "lower_alpha": "lower-alpha",
                "upper_alpha": "upper-alpha", "lower_roman": "lower-roman",
                "upper_roman": "upper-roman",
            }
            self.paged_editor.run_js(
                f"window.wwSetList('ordered', {json.dumps(style_map.get(style, 'decimal'))}, {int(start)});"
            )
            return
        if action == "link":
            self._insert_hyperlink_dialog()
            return
        if action == "image":
            path, _ = StudioFileDialog.get_open_file_name(
                self, "Вставить изображение", "",
                "Изображения (*.png *.jpg *.jpeg *.webp *.bmp)",
            )
            if path:
                try:
                    stored_path = self.db.add_asset(path) if self.db else path
                except Exception as exc:
                    self._show_action_result("Не удалось добавить изображение", str(exc))
                    return
                self.paged_editor.run_js(
                    f"window.wwInsertImage({json.dumps(str(stored_path), ensure_ascii=False)}, '');"
                )
            return
        if action == "table":
            size = TableSizePickerDialog.get_size(self)
            if size:
                rows, columns = size
                self.paged_editor.run_js(
                    f"window.wwInsertTable({int(rows)}, {int(columns)});"
                )
            return
        if action == "text_color":
            color = StudioColorDialog.get_color(QColor("#202833"), self, "Цвет текста")
            if color.isValid():
                self.paged_editor.apply_command("foreColor", color.name())
            return
        if action == "quote":
            self.apply_option("paragraph_style", "quote")

    def apply_option(self, name: str, value) -> None:
        self.paged_editor.apply_option(name, value)

    def a4_diagnostics(self) -> dict:
        """Return live Chromium page metrics for the Help → A4 diagnostics command."""
        if not self.paged_editor._ready:
            return {"ready": False}
        from PySide6.QtCore import QEventLoop
        loop = QEventLoop(self)
        result: dict = {}
        finished = {"done": False}

        def received(metrics) -> None:
            if isinstance(metrics, dict):
                result.update(metrics)
            finished["done"] = True
            if loop.isRunning():
                loop.quit()

        QTimer.singleShot(4000, loop.quit)
        self.paged_editor.diagnostics(received)
        if not finished["done"]:
            loop.exec()
        result["ready"] = finished["done"]
        return result

    def close_editor(self) -> None:
        self.save_now()
        self.resize_timer.stop()


class EditorTabs(QTabWidget):
    page_open_requested = Signal(int)
    world_object_open_requested = Signal(int)
    formatting_state_changed = Signal(bool, bool, bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("editorTabs")
        # The top-docked formatting palette ends directly above the tab strip.
        # Keep both the tab widget and its page pane frameless; a native/Fusion
        # pane edge otherwise appears as a stray pale line under the toolbar.
        self.setStyleSheet(
            "QTabWidget#editorTabs { border: 0; background: transparent; margin: 0; padding: 0; }"
            "QTabWidget#editorTabs::pane { border: 0; background: transparent; margin: 0; padding: 0; }"
        )
        self.db = None
        # Do not use the platform's native tab-close glyph: on Windows/Fusion
        # it picked up a bright red background that does not belong to this UI.
        # Each tab gets our own neutral QToolButton instead.
        self.setTabsClosable(False)
        self.setMovable(True)
        self.setDocumentMode(True)
        self.tabBar().setObjectName("editorTabBar")
        self.tabBar().setDrawBase(False)
        self.currentChanged.connect(self._sync_current_formatting_state)

    def refresh_theme(self) -> None:
        for index in range(self.count()):
            widget = self.widget(index)
            if isinstance(widget, DocumentEditor):
                widget.refresh_theme()

    def set_database(self, db) -> None:
        for index in range(self.count() - 1, -1, -1):
            widget = self.widget(index)
            if hasattr(widget, "close_editor"):
                widget.close_editor()
            self.removeTab(index)
            widget.deleteLater()
        self.db = db

    def open_page(self, page_id: int) -> None:
        if not self.db:
            return
        current = self.current_document()
        if current is not None:
            current.save_now()
        row = self.db.get_page(page_id)
        if not row or row["node_type"] != "page":
            return
        for index in range(self.count()):
            widget = self.widget(index)
            if getattr(widget, "page_id", None) == page_id:
                self.setCurrentIndex(index)
                return
        editor = DocumentEditor(self.db, page_id)
        editor.page_open_requested.connect(self.page_open_requested.emit)
        editor.world_object_open_requested.connect(self.world_object_open_requested.emit)
        editor.formatting_state_changed.connect(self.formatting_state_changed.emit)
        index = self.addTab(editor, row["title"])
        self._install_tab_close_button(index, editor)
        self.setCurrentIndex(index)
        self.setTabToolTip(index, row["title"])

    def open_object(self, object_editor: QWidget, title: str) -> None:
        index = self.addTab(object_editor, title)
        self._install_tab_close_button(index, object_editor)
        self.setCurrentIndex(index)

    def _install_tab_close_button(self, index: int, tab_widget: QWidget) -> None:
        button = QToolButton(self.tabBar())
        button.setObjectName("editorTabClose")
        button.setText("×")
        button.setToolTip("Закрыть вкладку")
        button.setAutoRaise(False)
        button.setFixedSize(22, 22)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.clicked.connect(
            lambda _checked=False, target=tab_widget: self._close_widget(target)
        )
        self.tabBar().setTabButton(
            index, QTabBar.ButtonPosition.RightSide, button
        )

    def _close_widget(self, tab_widget: QWidget) -> None:
        index = self.indexOf(tab_widget)
        if index >= 0:
            self._close_tab(index)

    def _close_tab(self, index: int) -> None:
        widget = self.widget(index)
        if hasattr(widget, "close_editor"):
            widget.close_editor()
        self.removeTab(index)
        widget.deleteLater()

    def save_all(self) -> None:
        for index in range(self.count()):
            widget = self.widget(index)
            if hasattr(widget, "save_now"):
                widget.save_now()

    def current_document(self) -> DocumentEditor | None:
        widget = self.currentWidget()
        return widget if isinstance(widget, DocumentEditor) else None

    def _sync_current_formatting_state(self, _index: int = -1) -> None:
        document = self.current_document()
        if document is None:
            self.formatting_state_changed.emit(False, False, False)
            return
        document.refresh_formatting_state()

    def apply_formatting_action(self, action: str, enabled: bool) -> None:
        document = self.current_document()
        if document:
            document.apply_formatting_action(action, bool(enabled))

    def apply_action(self, action: str) -> None:
        document = self.current_document()
        if document:
            document.apply_action(action)

    def apply_option(self, name: str, value) -> None:
        document = self.current_document()
        if document:
            document.apply_option(name, value)


class BoardCardEditorDialog(FramelessDialog):
    """Non-modal frameless editor that debounces changes back to its board card."""

    values_changed = Signal(str, str)

    def __init__(self, title: str, content: str, parent=None):
        super().__init__(
            parent, title="Редактирование карточки", object_name="studioDialog",
            window_type=Qt.WindowType.Window,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setModal(False)
        self.setMinimumSize(520, 390)
        self.resize(640, 500)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(10)
        self.install_title_bar(layout)
        content_host = QWidget(self)
        content_layout = QVBoxLayout(content_host)
        content_layout.setContentsMargins(20, 12, 20, 16)
        content_layout.setSpacing(10)
        layout.addWidget(content_host, 1)
        heading = QLabel("Карточка доски")
        heading.setObjectName("studioDialogSectionTitle")
        heading.setStyleSheet("font-size: 15pt; font-weight: 650;")
        content_layout.addWidget(heading)

        title_label = QLabel("Название")
        self.title_edit = QLineEdit(self)
        self.title_edit.setText(str(title or ""))
        self.title_edit.setPlaceholderText("Название карточки")
        content_layout.addWidget(title_label)
        content_layout.addWidget(self.title_edit)

        content_label = QLabel("Содержимое")
        self.content_edit = QTextEdit(self)
        self.content_edit.setPlainText(str(content or ""))
        self.content_edit.setPlaceholderText("Запишите мысли, заметки и детали…")
        content_layout.addWidget(content_label)
        content_layout.addWidget(self.content_edit, 1)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        done = QPushButton("Готово", self)
        done.setDefault(True)
        done.clicked.connect(self._finish_editing)
        buttons.addWidget(done)
        content_layout.addLayout(buttons)
        self._change_timer = QTimer(self)
        self._change_timer.setSingleShot(True)
        self._change_timer.setInterval(350)
        self._change_timer.timeout.connect(self.flush_changes)
        self.title_edit.textChanged.connect(self._schedule_change)
        self.content_edit.textChanged.connect(self._schedule_change)
        self.title_edit.setFocus()
        self.title_edit.selectAll()

    def values(self) -> tuple[str, str]:
        return self.title_edit.text(), self.content_edit.toPlainText()

    def _schedule_change(self, *_args) -> None:
        self._change_timer.start()

    def flush_changes(self) -> None:
        self._change_timer.stop()
        self.values_changed.emit(*self.values())

    def _finish_editing(self) -> None:
        self.flush_changes()
        self.accept()

    def closeEvent(self, event) -> None:
        self.flush_changes()
        super().closeEvent(event)


class ObjectEditor(FramelessDialog):
    """Non-modal, frameless editor for a World object."""

    saved = Signal()

    def __init__(self, db, object_id: int, parent=None):
        super().__init__(
            parent, title="Редактирование объекта", object_name="studioDialog",
            window_type=Qt.WindowType.Window,
        )
        self.setModal(False)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.db = db
        self.object_id = object_id
        row = self.db.get_world_object(object_id)
        if not row:
            return
        self._row = row
        self.set_dialog_title(f"Редактирование · {row['name']}")
        self.setMinimumSize(620, 480)
        self.resize(760, 600)
        self.name = QLineEdit(row["name"])
        self.short_description = QLineEdit(row["short_description"])
        self.description = QTextEdit()
        self.description.setPlainText(row["description"])
        self.image_path = row["image_path"]
        self.image_label = QLabel(Path(self.image_path).name if self.image_path else "Изображение не выбрано")
        self.image_button = QPushButton("Выбрать изображение…")
        self.image_button.clicked.connect(self._choose_image)
        self.save_button = QPushButton("Сохранить")
        self.save_button.clicked.connect(self.save)
        self._loading = True
        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.setInterval(650)
        self.save_timer.timeout.connect(self.save_now)
        self.name.textChanged.connect(self._schedule_save)
        self.short_description.textChanged.connect(self._schedule_save)
        self.description.textChanged.connect(self._schedule_save)
        self._loading = False

        form = QFormLayout()
        form.addRow("Имя", self.name)
        form.addRow("Краткое описание", self.short_description)
        image_row = QHBoxLayout()
        image_row.addWidget(self.image_button)
        image_row.addWidget(self.image_label, 1)
        form.addRow("Изображение", image_row)
        form.addRow("Описание", self.description)

        section_title = QLabel("Сведения об объекте")
        section_title.setObjectName("studioDialogSectionTitle")
        section_title.setStyleSheet("font-size: 15pt; font-weight: 650;")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(12)
        self.install_title_bar(layout)
        content_host = QWidget(self)
        content_layout = QVBoxLayout(content_host)
        content_layout.setContentsMargins(22, 12, 22, 18)
        content_layout.setSpacing(12)
        layout.addWidget(content_host, 1)
        content_layout.addWidget(section_title)
        content_layout.addLayout(form, 1)
        content_layout.addWidget(self.save_button, alignment=Qt.AlignRight)

    def _choose_image(self) -> None:
        path, _ = StudioFileDialog.get_open_file_name(
            self, "Выбрать изображение", "", "Изображения (*.png *.jpg *.jpeg *.webp *.bmp)"
        )
        if path:
            try:
                self.image_path = self.db.add_asset(path)
                self.image_label.setText(Path(path).name)
                self.save_timer.start()
            except Exception as exc:
                StudioMessageDialog.warning(self, "Не удалось добавить изображение", str(exc))

    def _schedule_save(self, *_args) -> None:
        if not self._loading:
            self.save_timer.start()

    def save_now(self) -> None:
        if not self.db or not self.db.get_world_object(self.object_id):
            return
        final_name = self.name.text().strip() or "Без названия"
        self.db.update_world_object(
            self.object_id,
            name=final_name,
            short_description=self.short_description.text().strip(),
            description=self.description.toPlainText(),
            image_path=self.image_path,
        )
        self.set_dialog_title(f"Редактирование · {final_name}")
        self.saved.emit()

    def save(self) -> None:
        # The editor is a non-modal top-level window. Opening a second modal
        # dialog over it causes the confirmation to cover the editor content.
        # The existing `saved` signal updates the status bar and refreshes the
        # World/Board previews, so a second dialog is unnecessary.
        self.save_timer.stop()
        self.save_now()

    def closeEvent(self, event) -> None:
        self.save_timer.stop()
        self.save_now()
        super().closeEvent(event)

    def close_editor(self) -> None:
        # ObjectEditor owns only the debounced world-object save timer. The
        # page-resize timer belongs exclusively to DocumentEditor.
        timer = getattr(self, "save_timer", None)
        if timer is not None:
            timer.stop()
        if hasattr(self, "name") and hasattr(self, "description"):
            self.save_now()


CARD_COLORS = {
    "Заметка": "#E7EAF0",
    "Персонаж": "#DCE8F4",
    "Локация": "#DDEBE3",
    "Событие": "#EEE5D8",
    "Предмет": "#E8E0F0",
    "Организация": "#DCE9E9",
    "Крафт": "#F0E5D9",
    "Страница": "#E5E8EC",
    **{meta["title"]: meta["color"] for meta in STORY_NODE_TYPES.values()},
}
STORY_CARD_TYPES = {meta["title"] for meta in STORY_NODE_TYPES.values()}


class WorldObjectPickerDialog(FramelessDialog):
    """Select an existing World object and show its real project thumbnail."""

    def __init__(self, parent, db, category_name: str, rows: list[dict]):
        super().__init__(
            parent, title=f"Связать карточку с объектом · {category_name}",
            object_name="studioDialog", window_type=Qt.WindowType.Dialog,
        )
        self.setModal(True)
        self.resize(420, 470)
        root = QVBoxLayout(self)
        root.setContentsMargins(1, 1, 1, 1)
        root.setSpacing(0)
        self.install_title_bar(root)
        content_host = QWidget(self)
        content_layout = QVBoxLayout(content_host)
        content_layout.setContentsMargins(14, 12, 14, 14)
        content_layout.setSpacing(9)
        root.addWidget(content_host, 1)
        self.items = QListWidget(self)
        self.items.setIconSize(QSize(60, 60))
        self.items.setSpacing(4)
        self.items.setViewMode(QListWidget.ViewMode.ListMode)
        self.items.setUniformItemSizes(False)
        self._rows = {int(row["id"]): row for row in rows}
        for row in rows:
            image_path = row.get("image_path") or ""
            pixmap = QPixmap()
            if image_path:
                resolved = db.resolve_asset_path(image_path)
                if resolved.exists():
                    pixmap = QPixmap(str(resolved))
            if pixmap.isNull():
                pixmap = self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon).pixmap(QSize(60, 60))
            item = QListWidgetItem(QIcon(pixmap) if not pixmap.isNull() else QIcon(), row["name"])
            item.setData(Qt.ItemDataRole.UserRole, int(row["id"]))
            item.setToolTip(row.get("short_description", "") or row["name"])
            item.setSizeHint(QSize(360, 72))
            self.items.addItem(item)
        content_layout.addWidget(self.items, 1)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Отмена", self)
        accept = QPushButton("Выбрать", self)
        accept.setDefault(True)
        cancel.clicked.connect(self.reject)
        accept.clicked.connect(self.accept)
        buttons.addWidget(cancel)
        buttons.addWidget(accept)
        content_layout.addLayout(buttons)
        self.items.itemDoubleClicked.connect(lambda _item: self.accept())
        if self.items.count():
            self.items.setCurrentRow(0)

    def selected_object(self) -> dict | None:
        item = self.items.currentItem()
        if not item:
            return None
        return self._rows.get(int(item.data(Qt.ItemDataRole.UserRole)))


class BoardCardItem(QGraphicsRectItem):
    WIDTH = 360
    HEIGHT = 230
    MIN_WIDTH = 320
    MIN_HEIGHT = 220

    def __init__(
        self, row: dict, on_change, on_delete, on_moved=None, on_open_page=None,
        on_choose_world_object=None, on_edit_field=None, on_open_world_object=None,
        on_create_story_node=None, on_auto_layout=None, on_create_choice_branches=None, parent=None,
    ):
        super().__init__(0, 0, float(row["width"]), float(row["height"]), parent)
        self.card_id = int(row["id"])
        self.db_row = row
        self.card_type = self._display_type(row["card_type"])
        self.title = row["title"]
        self.content = row["content"]
        stored_color = str(row.get("color") or "").strip()
        # The old "Финал" story node default was a pale pink. Treat that one
        # legacy default as the new neutral grey on load, without changing
        # project schema or rewriting a user's database during startup.
        if self.card_type == "Финал" and stored_color.lower() == "#f0e4e8":
            stored_color = CARD_COLORS.get("Финал", "#E5E8EC")
        self.color = stored_color or CARD_COLORS.get(self.card_type, CARD_COLORS["Заметка"])
        self.on_change = on_change
        self.on_delete = on_delete
        self.on_moved = on_moved or (lambda _item: None)
        self.on_open_page = on_open_page or (lambda _page_id: None)
        self.on_open_world_object = on_open_world_object or (lambda _object_id: None)
        self.linked_object_type = row.get("linked_object_type", "")
        self.linked_object_id = row.get("linked_object_id")
        self.linked_image_path = row.get("linked_image_path", "") or ""
        try:
            self.extra_fields = json.loads(row.get("extra_json") or "{}")
            if not isinstance(self.extra_fields, dict):
                self.extra_fields = {}
        except (TypeError, json.JSONDecodeError):
            self.extra_fields = {}
        self.on_choose_world_object = on_choose_world_object or (lambda _item: None)
        self.on_edit_field = on_edit_field or (lambda _item, _field: None)
        self.on_create_story_node = on_create_story_node or (lambda _item, _node_type, _edge_type=None: None)
        self.on_auto_layout = on_auto_layout or (lambda _item: None)
        self.on_create_choice_branches = on_create_choice_branches or (lambda _item, _node_type="scene": None)
        self.setPos(float(row["x"]), float(row["y"]))
        self.setFlags(
            QGraphicsItem.ItemIsMovable
            | QGraphicsItem.ItemIsSelectable
            | QGraphicsItem.ItemSendsGeometryChanges
        )
        self.setZValue(2)
        self.setCacheMode(QGraphicsItem.CacheMode.NoCache)
        self.setPen(QPen(QColor("#C9D0D8"), 1))
        self.setBrush(QBrush(QColor("#FFFFFF")))
        self._hovered = False
        self._connection_handles_visible = False
        self._connection_target_anchor: str | None = None
        self._header_press_position: QPointF | None = None
        self._header_click_global_position = None
        self._press_screen_position: QPointF | None = None
        self._press_field_key: str | None = None
        self._resizing = False
        self._resize_press_position: QPointF | None = None
        self._resize_start_size: QSizeF | None = None
        self._header_click_timer = QTimer()
        self._header_click_timer.setSingleShot(True)
        self._header_click_timer.setInterval(400)
        self._header_click_timer.timeout.connect(self._show_card_type_menu)
        self.setAcceptHoverEvents(True)
        self.setToolTip(
            "Нажмите на заголовок, чтобы изменить тип карточки. Перетаскивайте карточку за заголовок, "
            "чтобы переместить её. Нажимайте на видимые поля, чтобы редактировать их. "
            "Точки по краям позволяют создавать связи перетаскиванием. Нижний правый угол меняет размер."
        )

    ANCHOR_RADIUS = 6.0

    def anchor_positions(self) -> dict[str, QPointF]:
        """Four visible connection ports centered exactly on the card edges."""
        rect = self.rect()
        return {
            "left": QPointF(rect.left(), rect.center().y()),
            "right": QPointF(rect.right(), rect.center().y()),
            "top": QPointF(rect.center().x(), rect.top()),
            "bottom": QPointF(rect.center().x(), rect.bottom()),
        }

    def resize_handle_rect(self) -> QRectF:
        rect = self.rect()
        return QRectF(rect.right() - 15, rect.bottom() - 15, 13, 13)

    def _interactive_field_rects(self) -> dict[str, QRectF]:
        """Clickable regions are derived from the same safe margins as Atlas templates.

        Keep regions non-overlapping: every visible chip, image and metadata value
        should activate the field that is actually drawn there.
        """
        r = self.rect()
        l, t, right, bottom = r.left(), r.top(), r.right(), r.bottom()
        w, h = r.width(), r.height()
        pad = 12.0
        fields: dict[str, QRectF] = {}
        if self.card_type in STORY_CARD_TYPES:
            if self.card_type == "Сцена":
                fields["scene_summary"] = QRectF(l + 16, t + 62, w - 32, h - 88)
                fields["scene_goal"] = QRectF(l + 16, bottom - 24, w - 32, 16)
            elif self.card_type == "Диалог":
                fields["dialogue_purpose"] = QRectF(l + 16, t + 58, w - 32, 50)
                fields["short_description"] = QRectF(l + 16, t + 116, w - 32, h - 145)
            elif self.card_type == "Реплика":
                fields["speaker"] = QRectF(l + 16, t + 48, w - 32, 22)
                fields["dialogue_text"] = QRectF(l + 16, t + 76, w - 32, 94)
                fields["stage_direction"] = QRectF(l + 16, bottom - 47, w - 32, 18)
                fields["menu_text"] = QRectF(l + 16, bottom - 25, w - 32, 16)
            elif self.card_type == "Выбор":
                fields["choice_prompt"] = QRectF(l + 16, t + 52, w - 32, 48)
                fields["choice_options"] = QRectF(l + 16, t + 108, w - 32, h - 132)
            elif self.card_type == "Условие":
                fields["condition_expression"] = QRectF(l + 18, t + 64, w - 36, 82)
                fields["condition_note"] = QRectF(l + 18, bottom - 42, w - 36, 24)
            elif self.card_type == "Действие":
                fields["instruction_expression"] = QRectF(l + 16, t + 62, w - 32, 90)
                fields["instruction_note"] = QRectF(l + 16, bottom - 40, w - 32, 22)
            elif self.card_type == "Переход":
                fields["jump_target"] = QRectF(l + 16, t + 64, w - 32, 70)
                fields["jump_note"] = QRectF(l + 16, bottom - 40, w - 32, 22)
            elif self.card_type == "Хаб":
                fields["hub_description"] = QRectF(l + 16, t + 62, w - 32, 98)
            else:  # Финал
                fields["ending_result"] = QRectF(l + 16, t + 66, w - 32, h - 88)
            return fields
        if self.card_type == "Персонаж":
            portrait_w = min(108.0, w * 0.34)
            portrait = QRectF(l + pad, t + pad, portrait_w, h - pad * 2)
            side_x = portrait.right() + 12
            side_w = max(70.0, right - side_x - pad)
            fields["image_path"] = portrait
            fields["role"] = QRectF(side_x, t + 40, side_w, 22)
            fields["short_description"] = QRectF(side_x, t + 68, side_w, max(25.0, h - 108))
            fields["status"] = QRectF(side_x, bottom - 27, side_w, 17)
        elif self.card_type == "Локация":
            image_h = min(92.0, h * 0.46)
            image = QRectF(l + pad, t + pad, w - pad * 2, image_h)
            fields["image_path"] = image
            fields["region"] = QRectF(l + pad, image.bottom() + 5, w - pad * 2, 17)
            fields["short_description"] = QRectF(l + pad, image.bottom() + 24, w - pad * 2, max(18.0, h - image_h - 67))
            fields["related_event"] = QRectF(l + pad, bottom - 24, min(138.0, w - pad * 2), 16)
        elif self.card_type == "Событие":
            rail_w = 82.0
            narrative_x = l + rail_w + 12
            narrative_w = max(90.0, right - narrative_x - pad)
            fields["date"] = QRectF(l + 9, t + 16, rail_w - 18, 44)
            fields["image_path"] = QRectF(narrative_x, t + 48, 62, min(62.0, h - 88))
            fields["short_description"] = QRectF(narrative_x + 70, t + 45, max(55.0, narrative_w - 70), max(32.0, h - 83))
            fields["place"] = QRectF(narrative_x, bottom - 25, narrative_w, 16)
        elif self.card_type == "Предмет":
            image = QRectF(l + 12, t + 16, 88, min(108.0, h - 58))
            title_x = image.right() + 12
            title_w = max(90.0, right - title_x - pad)
            fields["image_path"] = image
            fields["rarity"] = QRectF(title_x, t + 46, title_w, 20)
            fields["short_description"] = QRectF(title_x, t + 72, title_w, max(28.0, h - 111))
            fields["item_class"] = QRectF(l + 13, bottom - 21, w - 26, 14)
        elif self.card_type == "Организация":
            seal = QRectF(l + 14, t + 17, 80, 80)
            detail_x = seal.right() + 14
            detail_w = max(88.0, right - detail_x - pad)
            fields["image_path"] = seal
            fields["organization_type"] = QRectF(detail_x, t + 45, detail_w, 18)
            fields["short_description"] = QRectF(detail_x, t + 68, detail_w, max(22.0, h - 142))
            fields["territory"] = QRectF(l + 12, bottom - 66, w - 24, 16)
            gap = 6.0
            col_w = (w - 24 - gap * 2) / 3.0
            fields["leadership"] = QRectF(l + 12, bottom - 42, col_w, 22)
            fields["departments"] = QRectF(l + 12 + col_w + gap, bottom - 42, col_w, 22)
            fields["groups"] = QRectF(l + 12 + (col_w + gap) * 2, bottom - 42, col_w, 22)
        elif self.card_type == "Крафт":
            fields["name"] = QRectF(l + 10, t + 6, w - 20, 28)
            slot_y = t + 54
            for index in range(3):
                fields[f"ingredient_{index + 1}"] = QRectF(l + 12 + index * 58, slot_y - 2, 54, 64)
            fields["result"] = QRectF(right - 66, slot_y - 8, 54, 78)
            fields["requirements"] = QRectF(l + 10, bottom - 26, w - 20, 18)
        elif self.card_type == "Страница":
            fields["open_page"] = QRectF(l + 8, t + 8, 70, h - 16)
            fields["description"] = QRectF(l + 84, t + 42, w - 96, h - 68)
        else:
            fields["description"] = QRectF(l + 32, t + 45, w - 48, h - 58)
        return fields

    def interactive_field_at(self, position: QPointF) -> str | None:
        if self.title_hit_rect().contains(position):
            return None
        for field_key, field_rect in self._interactive_field_rects().items():
            if field_rect.contains(position):
                return field_key
        return None

    def boundingRect(self) -> QRectF:
        # Connection ports protrude outside the card body. Include them in the
        # scene's geometry so Qt paints/hit-tests the complete circular handles.
        margin = self.ANCHOR_RADIUS + 2.0
        return super().boundingRect().adjusted(-margin, -margin, margin, margin)

    def shape(self) -> QPainterPath:
        # Match the interactive hit shape to the visible Atlas silhouette.
        path = self._card_outline_path(self.rect())
        radius = self.ANCHOR_RADIUS + 2.0
        for point in self.anchor_positions().values():
            path.addEllipse(point, radius, radius)
        path.addRoundedRect(self.resize_handle_rect(), 2, 2)
        return path

    def anchor_scene_point(self, anchor: str) -> QPointF:
        return self.mapToScene(self.anchor_positions().get(anchor, self.anchor_positions()["right"]))

    def anchor_at(self, local_position: QPointF, tolerance: float = 12.0) -> str | None:
        positions = self.anchor_positions()
        nearest_name = None
        nearest_distance = tolerance
        for name, point in positions.items():
            dx = local_position.x() - point.x()
            dy = local_position.y() - point.y()
            distance = (dx * dx + dy * dy) ** 0.5
            if distance <= nearest_distance:
                nearest_name = name
                nearest_distance = distance
        return nearest_name

    def set_connection_handles_visible(self, visible: bool) -> None:
        visible = bool(visible)
        if self._connection_handles_visible != visible:
            self._connection_handles_visible = visible
            if not visible:
                self._connection_target_anchor = None
            self.update()

    def set_connection_target_anchor(self, anchor: str | None) -> None:
        if self._connection_target_anchor != anchor:
            self._connection_target_anchor = anchor
            self.update()

    def hoverEnterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event) -> None:
        self._hovered = False
        self.update()
        super().hoverLeaveEvent(event)

    @staticmethod
    def _display_type(value: str) -> str:
        mapping = {
            "note": "Заметка", "character": "Персонаж", "location": "Локация",
            "event": "Событие", "item": "Предмет", "organization": "Организация",
            "craft": "Крафт", "page": "Страница",
            **{key: meta["title"] for key, meta in STORY_NODE_TYPES.items()},
        }
        return mapping.get(value, value if value in CARD_COLORS else "Заметка")

    @staticmethod
    def _storage_type(value: str) -> str:
        mapping = {
            "Заметка": "note", "Персонаж": "character", "Локация": "location",
            "Событие": "event", "Предмет": "item", "Организация": "organization",
            "Крафт": "craft", "Страница": "page",
            **{meta["title"]: key for key, meta in STORY_NODE_TYPES.items()},
        }
        return mapping.get(value, "note")

    def _draw_type_symbol(self, painter: QPainter, center: QPointF, accent: QColor) -> None:
        """Draw a distinct small vector emblem for each semantic card type."""
        badge = QRectF(center.x() - 11, center.y() - 11, 22, 22)
        painter.save()
        painter.setPen(QPen(QColor(255, 255, 255, 220), 1.0))
        painter.setBrush(QColor(255, 255, 255, 215))
        painter.drawEllipse(badge)
        painter.setPen(QPen(accent, 1.55, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)

        if self.card_type == "Персонаж":
            painter.drawEllipse(QRectF(center.x() - 3.0, center.y() - 6.5, 6.0, 6.0))
            shoulders = QPainterPath(QPointF(center.x() - 7.0, center.y() + 6.0))
            shoulders.quadTo(center.x() - 6.5, center.y() - 1.0, center.x(), center.y() - 1.0)
            shoulders.quadTo(center.x() + 6.5, center.y() - 1.0, center.x() + 7.0, center.y() + 6.0)
            painter.drawPath(shoulders)
        elif self.card_type == "Локация":
            pin = QPainterPath(QPointF(center.x(), center.y() + 8))
            pin.cubicTo(center.x() - 1, center.y() + 3, center.x() - 7, center.y() - 1, center.x() - 7, center.y() - 5)
            pin.arcTo(QRectF(center.x() - 7, center.y() - 12, 14, 14), 180, -180)
            pin.cubicTo(center.x() + 7, center.y() - 1, center.x() + 1, center.y() + 3, center.x(), center.y() + 8)
            painter.drawPath(pin)
            painter.drawEllipse(QRectF(center.x() - 2, center.y() - 7, 4, 4))
        elif self.card_type == "Событие":
            painter.drawRoundedRect(QRectF(center.x() - 7.5, center.y() - 7, 15, 15), 2, 2)
            painter.drawLine(QPointF(center.x() - 7, center.y() - 2), QPointF(center.x() + 7, center.y() - 2))
            painter.drawLine(QPointF(center.x() - 4, center.y() - 9), QPointF(center.x() - 4, center.y() - 5))
            painter.drawLine(QPointF(center.x() + 4, center.y() - 9), QPointF(center.x() + 4, center.y() - 5))
            painter.drawEllipse(QRectF(center.x() - 4, center.y() + 1, 2, 2))
            painter.drawEllipse(QRectF(center.x() + 1, center.y() + 1, 2, 2))
        elif self.card_type == "Предмет":
            painter.drawPolygon(QPolygonF([
                QPointF(center.x(), center.y() - 8),
                QPointF(center.x() + 7, center.y() - 1),
                QPointF(center.x(), center.y() + 8),
                QPointF(center.x() - 7, center.y() - 1),
            ]))
            painter.drawLine(QPointF(center.x() - 7, center.y() - 1), QPointF(center.x() + 7, center.y() - 1))
            painter.drawLine(QPointF(center.x(), center.y() - 8), QPointF(center.x(), center.y() + 8))
        elif self.card_type == "Организация":
            painter.drawRect(QRectF(center.x() - 7, center.y() - 7, 14, 15))
            for dx in (-3, 3):
                for dy in (-3, 2):
                    painter.drawRect(QRectF(center.x() + dx - 1, center.y() + dy - 1, 2, 2))
            painter.drawLine(QPointF(center.x() - 3, center.y() + 8), QPointF(center.x() + 3, center.y() + 8))
        elif self.card_type == "Крафт":
            painter.drawLine(QPointF(center.x() - 6, center.y() + 6), QPointF(center.x() + 5, center.y() - 5))
            painter.drawLine(QPointF(center.x() - 7, center.y() - 6), QPointF(center.x() - 2, center.y() - 1))
            painter.drawLine(QPointF(center.x() + 2, center.y() + 1), QPointF(center.x() + 7, center.y() + 6))
            painter.drawEllipse(QRectF(center.x() - 8, center.y() - 8, 5, 5))
            painter.drawEllipse(QRectF(center.x() + 3, center.y() + 3, 5, 5))
        elif self.card_type == "Страница":
            painter.drawRect(QRectF(center.x() - 6.5, center.y() - 8, 13, 16))
            painter.drawLine(QPointF(center.x() - 3.5, center.y() - 3), QPointF(center.x() + 3.5, center.y() - 3))
            painter.drawLine(QPointF(center.x() - 3.5, center.y() + 1), QPointF(center.x() + 3.5, center.y() + 1))
            painter.drawLine(QPointF(center.x() - 3.5, center.y() + 5), QPointF(center.x() + 1.5, center.y() + 5))
        else:  # Заметка
            painter.drawLine(QPointF(center.x() - 5, center.y() + 6), QPointF(center.x() + 5, center.y() - 4))
            painter.drawLine(QPointF(center.x() + 2, center.y() - 7), QPointF(center.x() + 7, center.y() - 2))
            painter.drawLine(QPointF(center.x() - 7, center.y() + 8), QPointF(center.x() - 3, center.y() + 7))
        painter.restore()

    def title_hit_rect(self) -> QRectF:
        """Header hit targets follow the actual title labels, never metadata rows."""
        rect = self.rect()
        l, t, right, bottom = rect.left(), rect.top(), rect.right(), rect.bottom()
        if self.card_type == "Персонаж":
            portrait_w = min(108.0, rect.width() * 0.34)
            return QRectF(l + 12, bottom - 43, portrait_w, 31)
        if self.card_type == "Локация":
            image_h = min(92.0, rect.height() * 0.46)
            return QRectF(l + 12, t + 12 + image_h - 29, rect.width() - 24, 29)
        if self.card_type == "Событие":
            return QRectF(l + 86, t + 11, rect.width() - 98, 30)
        if self.card_type == "Предмет":
            return QRectF(l + 112, t + 12, rect.width() - 124, 30)
        if self.card_type == "Организация":
            return QRectF(l + 108, t + 13, rect.width() - 120, 32)
        if self.card_type == "Крафт":
            return QRectF(l + 10, t + 6, rect.width() - 20, 28)
        if self.card_type == "Страница":
            return QRectF(l + 82, t + 13, rect.width() - 93, 29)
        if self.card_type in STORY_CARD_TYPES:
            return QRectF(l + 16, t + 10, rect.width() - 32, 30)
        return QRectF(l + 15, t + 12, rect.width() - 42, 25)

    def _cached_linked_pixmap(self) -> QPixmap:
        path = self.linked_image_path or ""
        if getattr(self, "_cached_image_path", None) != path:
            self._cached_image_path = path
            self._cached_image_pixmap = QPixmap(path) if path and Path(path).is_file() else QPixmap()
        return getattr(self, "_cached_image_pixmap", QPixmap())

    def _card_outline_path(self, rect: QRectF) -> QPainterPath:
        """Return the exact visible silhouette used for both painting and hit tests."""
        path = QPainterPath()
        l, t, r, b = rect.left(), rect.top(), rect.right(), rect.bottom()
        if self.card_type == "Локация":
            path.moveTo(l + 10, t); path.lineTo(r - 10, t); path.lineTo(r, t + 10)
            path.lineTo(r, b - 10); path.lineTo(r - 10, b); path.lineTo(l + 10, b)
            path.lineTo(l, b - 10); path.lineTo(l, t + 10); path.closeSubpath()
        elif self.card_type == "Событие":
            path.moveTo(l + 12, t); path.lineTo(r, t); path.lineTo(r, b - 9)
            path.lineTo(r - 9, b); path.lineTo(l + 12, b); path.lineTo(l, b - 12)
            path.lineTo(l, t + 12); path.closeSubpath()
        elif self.card_type == "Предмет":
            cut = 12
            path.moveTo(l + cut, t); path.lineTo(r - cut, t); path.lineTo(r, t + cut)
            path.lineTo(r, b - cut); path.lineTo(r - cut, b); path.lineTo(l + cut, b)
            path.lineTo(l, b - cut); path.lineTo(l, t + cut); path.closeSubpath()
        elif self.card_type == "Организация":
            # A clean heraldic panel with clipped corners, but a flat bottom edge
            # so the three lower interactive chips never cross the silhouette.
            cut = 9.0
            path.moveTo(l + cut, t); path.lineTo(r - cut, t)
            path.lineTo(r, t + cut); path.lineTo(r, b - cut)
            path.lineTo(r - cut, b); path.lineTo(l + cut, b)
            path.lineTo(l, b - cut); path.lineTo(l, t + cut)
            path.closeSubpath()
        elif self.card_type == "Крафт":
            path.moveTo(l + 8, t); path.lineTo(r - 8, t); path.lineTo(r, t + 8)
            path.lineTo(r, b - 8); path.lineTo(r - 8, b); path.lineTo(l + 8, b)
            path.lineTo(l, b - 8); path.lineTo(l, t + 8); path.closeSubpath()
        elif self.card_type == "Страница":
            fold = min(17.0, rect.width() * 0.12)
            path.moveTo(l + 8, t); path.lineTo(r - fold, t); path.lineTo(r, t + fold)
            path.lineTo(r, b - 8); path.quadTo(r, b, r - 8, b); path.lineTo(l + 8, b)
            path.quadTo(l, b, l, b - 8); path.lineTo(l, t + 8); path.quadTo(l, t, l + 8, t)
            path.closeSubpath()
        elif self.card_type == "Заметка":
            fold = min(18.0, rect.width() * 0.13)
            path.moveTo(l + 9, t); path.lineTo(r - fold, t); path.lineTo(r, t + fold)
            path.lineTo(r, b - 9); path.quadTo(r, b, r - 9, b); path.lineTo(l + 9, b)
            path.quadTo(l, b, l, b - 9); path.lineTo(l, t + 9); path.quadTo(l, t, l + 9, t)
            path.closeSubpath()
        elif self.card_type == "Выбор":
            cut = min(24.0, rect.width() * 0.08)
            path.moveTo(l + cut, t); path.lineTo(r - cut, t); path.lineTo(r, t + 18)
            path.lineTo(r, b - 18); path.lineTo(r - cut, b); path.lineTo(l + cut, b)
            path.lineTo(l, b - 18); path.lineTo(l, t + 18); path.closeSubpath()
        elif self.card_type == "Условие":
            cut = min(22.0, rect.width() * 0.075)
            path.moveTo(l + cut, t); path.lineTo(r - cut, t); path.lineTo(r, t + cut)
            path.lineTo(r, b - cut); path.lineTo(r - cut, b); path.lineTo(l + cut, b)
            path.lineTo(l, b - cut); path.lineTo(l, t + cut); path.closeSubpath()
        elif self.card_type == "Переход":
            path.addRoundedRect(rect, rect.height() / 2.0, rect.height() / 2.0)
        elif self.card_type == "Реплика":
            path.addRoundedRect(rect, 16, 16)
            tail = QPolygonF([QPointF(l + 28, b - 2), QPointF(l + 45, b - 2), QPointF(l + 31, b + 12)])
            path.addPolygon(tail)
        elif self.card_type == "Хаб":
            path.addRoundedRect(rect, 26, 26)
        elif self.card_type == "Финал":
            cut = 15.0
            path.moveTo(l + cut, t); path.lineTo(r - cut, t)
            path.lineTo(r, t + cut); path.lineTo(r, b - cut)
            path.lineTo(r - cut, b); path.lineTo(l + cut, b)
            path.lineTo(l, b - cut); path.lineTo(l, t + cut); path.closeSubpath()
        elif self.card_type in STORY_CARD_TYPES:
            path.addRoundedRect(rect, 12, 12)
        else:
            path.addRoundedRect(rect, 12, 12)
        return path

    def _draw_card_outline(self, painter: QPainter, rect: QRectF, fill: QColor, accent: QColor) -> QPainterPath:
        """Paint the same silhouette that BoardCardItem.shape() uses for hit testing."""
        path = self._card_outline_path(rect)
        painter.setPen(QPen(accent, 1.25, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(fill)
        painter.drawPath(path)

        left, top, right, bottom = rect.left(), rect.top(), rect.right(), rect.bottom()
        painter.setPen(QPen(accent, 1.35, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(accent)
        if self.card_type == "Персонаж":
            painter.drawRoundedRect(QRectF(left + 2, top + 10, 4, rect.height() - 20), 2, 2)
        elif self.card_type == "Локация":
            painter.drawLine(QPointF(left + 13, top + 4), QPointF(right - 13, top + 4))
        elif self.card_type == "Событие":
            painter.drawPolygon(QPolygonF([QPointF(left, top), QPointF(left + 8, top), QPointF(left, top + 26)]))
        elif self.card_type == "Предмет":
            painter.drawPolygon(QPolygonF([QPointF(left + 1, top + 13), QPointF(left + 7, top + 7),
                                           QPointF(left + 7, bottom - 7), QPointF(left + 1, bottom - 13)]))
        elif self.card_type == "Организация":
            painter.drawLine(QPointF(left + 16, bottom - 8), QPointF(right - 16, bottom - 8))
        elif self.card_type == "Крафт":
            painter.drawLine(QPointF(left + 12, top + 5), QPointF(right - 12, top + 5))
        elif self.card_type == "Страница":
            painter.drawLine(QPointF(right - 17, top + 17), QPointF(right - 17, top + 7))
        elif self.card_type == "Заметка":
            painter.drawRoundedRect(QRectF(left + 7, top + 12, 3, rect.height() - 24), 1.5, 1.5)
        return path

    def _draw_photo(self, painter: QPainter, image_rect: QRectF, accent: QColor, shape: str = "rounded", radius: float = 8) -> None:
        """Draw a linked World image using the crop/mask of its semantic card."""
        pixmap = self._cached_linked_pixmap()
        clip = QPainterPath()
        if shape == "circle":
            clip.addEllipse(image_rect)
        elif shape == "diamond":
            clip.moveTo(image_rect.center().x(), image_rect.top())
            clip.lineTo(image_rect.right(), image_rect.center().y())
            clip.lineTo(image_rect.center().x(), image_rect.bottom())
            clip.lineTo(image_rect.left(), image_rect.center().y())
            clip.closeSubpath()
        elif shape == "hex":
            cut = min(12.0, image_rect.width() * 0.18)
            clip.addPolygon(QPolygonF([
                QPointF(image_rect.left() + cut, image_rect.top()),
                QPointF(image_rect.right() - cut, image_rect.top()),
                QPointF(image_rect.right(), image_rect.top() + cut),
                QPointF(image_rect.right(), image_rect.bottom() - cut),
                QPointF(image_rect.right() - cut, image_rect.bottom()),
                QPointF(image_rect.left() + cut, image_rect.bottom()),
                QPointF(image_rect.left(), image_rect.bottom() - cut),
                QPointF(image_rect.left(), image_rect.top() + cut),
            ]))
        else:
            clip.addRoundedRect(image_rect, radius, radius)

        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(accent.red(), accent.green(), accent.blue(), 22))
        painter.drawPath(clip)
        if not pixmap.isNull():
            ratio = max(image_rect.width() / pixmap.width(), image_rect.height() / pixmap.height())
            source_width = image_rect.width() / ratio
            source_height = image_rect.height() / ratio
            source_rect = QRectF(
                (pixmap.width() - source_width) / 2,
                (pixmap.height() - source_height) / 2,
                source_width,
                source_height,
            )
            painter.setClipPath(clip)
            painter.drawPixmap(image_rect, pixmap, source_rect)
        else:
            painter.setClipPath(clip)
            painter.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 145), 1.5,
                                Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            center = image_rect.center()
            if self.card_type == "Персонаж":
                painter.drawEllipse(QRectF(center.x() - 12, center.y() - 19, 24, 24))
                shoulders = QPainterPath(QPointF(center.x() - 24, center.y() + 25))
                shoulders.cubicTo(center.x() - 23, center.y() - 2, center.x() + 23, center.y() - 2, center.x() + 24, center.y() + 25)
                painter.drawPath(shoulders)
            elif self.card_type == "Локация":
                skyline = QPainterPath(QPointF(image_rect.left() + 5, image_rect.bottom() - 7))
                skyline.lineTo(image_rect.left() + image_rect.width() * .28, image_rect.top() + image_rect.height() * .48)
                skyline.lineTo(image_rect.center().x(), image_rect.bottom() - 20)
                skyline.lineTo(image_rect.right() - 5, image_rect.top() + image_rect.height() * .35)
                skyline.lineTo(image_rect.right() - 5, image_rect.bottom() - 7)
                painter.drawPath(skyline)
                painter.drawEllipse(QRectF(image_rect.right() - 33, image_rect.top() + 8, 12, 12))
            elif self.card_type == "Событие":
                painter.drawEllipse(QRectF(center.x() - 12, center.y() - 12, 24, 24))
                painter.drawLine(QPointF(center.x(), center.y() - 7), QPointF(center.x(), center.y() + 7))
                painter.drawLine(QPointF(center.x() - 7, center.y()), QPointF(center.x() + 7, center.y()))
            elif self.card_type == "Организация":
                painter.drawPolygon(QPolygonF([QPointF(center.x(), center.y() - 22), QPointF(center.x() + 20, center.y() - 10),
                                                QPointF(center.x() + 15, center.y() + 16), QPointF(center.x(), center.y() + 24),
                                                QPointF(center.x() - 15, center.y() + 16), QPointF(center.x() - 20, center.y() - 10)]))
            elif self.card_type == "Предмет":
                painter.drawPolygon(QPolygonF([QPointF(center.x(), center.y() - 20), QPointF(center.x() + 19, center.y() - 1),
                                                QPointF(center.x(), center.y() + 20), QPointF(center.x() - 19, center.y() - 1)]))
            elif self.card_type == "Крафт":
                painter.drawEllipse(QRectF(center.x() - 16, center.y() - 16, 32, 32))
                painter.drawEllipse(QRectF(center.x() - 6, center.y() - 6, 12, 12))
            else:
                painter.drawRect(QRectF(center.x() - 15, center.y() - 20, 30, 40))
                for offset in (-10, 0, 10):
                    painter.drawLine(QPointF(center.x() - 9, center.y() + offset), QPointF(center.x() + 9, center.y() + offset))
        painter.restore()
        painter.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 210), 1.35))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(clip)

    @staticmethod
    def _draw_text(painter: QPainter, text: str, rect: QRectF, *, size: int = 8, color: str = "#647184",
                   bold: bool = False, wrap: bool = False, align=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   max_chars: int = 180) -> None:
        font = QFont("Segoe UI", size)
        if bold:
            font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(color))
        value = str(text or "").strip()
        if wrap:
            painter.drawText(rect, Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignTop, value[:max_chars])
        else:
            metrics = QFontMetrics(font)
            value = metrics.elidedText(value, Qt.TextElideMode.ElideRight, max(1, int(rect.width())))
            painter.drawText(rect, align, value)

    @staticmethod
    def _draw_chip(painter: QPainter, rect: QRectF, text: str, fill: QColor, ink: QColor) -> None:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(fill)
        painter.drawRoundedRect(rect, 5, 5)
        font = QFont("Segoe UI", 7)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(ink)
        painter.drawText(rect.adjusted(4, 0, -4, 0), Qt.AlignmentFlag.AlignCenter, str(text or "").upper()[:24])

    def paint(self, painter: QPainter, option, widget=None) -> None:
        painter.save()
        try:
            rect = self.rect().adjusted(0.7, 0.7, -0.7, -0.7)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            painter.setClipRect(self.boundingRect())

            base = QColor(self.color)
            # Atlas cards share one neutral paper surface; the semantic tint is
            # used for their small labels, side rails and outline instead of
            # giving every card a differently tinted full background.
            accent = base.darker(148)
            ink = QColor("#25313E")
            muted = QColor("#5D6A78")
            paper = QColor("#FCFDFE")
            faint = QColor("#738191")
            semantic_fill = QColor(
                round(255 * 0.64 + base.red() * 0.36),
                round(255 * 0.64 + base.green() * 0.36),
                round(255 * 0.64 + base.blue() * 0.36),
            )
            semantic_ink = accent.darker(108)

            # Consistent low-elevation shadow and crisp neutral edge match the
            # rest of Writer World's restrained panel language.
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(30, 43, 58, 22))
            shadow_path = QPainterPath()
            shadow_path.addRoundedRect(rect.translated(0, 2.5), 11, 11)
            painter.drawPath(shadow_path)
            card_clip = self._draw_card_outline(painter, rect, paper, QColor("#A5B1BE"))
            # A subtle semantic top keyline ties every Atlas template to the
            # program accent language without flattening its unique silhouette.
            painter.save()
            painter.setClipPath(card_clip)
            semantic_keyline = QColor(accent)
            semantic_keyline.setAlpha(145)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(semantic_keyline)
            painter.drawRoundedRect(
                QRectF(rect.left() + 9, rect.top() + 2.2, rect.width() - 18, 2.6),
                1.3, 1.3,
            )
            painter.restore()
            # A restrained inset hairline gives cards the same crisp, layered
            # edge language as Writer World's panels without flattening the
            # type-specific Atlas silhouettes.
            painter.save()
            painter.setClipPath(card_clip)
            inner_path = self._card_outline_path(rect.adjusted(2.5, 2.5, -2.5, -2.5))
            painter.setPen(QPen(QColor("#E5EAF0"), 0.75))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(inner_path)
            painter.restore()
            painter.setClipPath(card_clip)

            left, top, right, bottom = rect.left(), rect.top(), rect.right(), rect.bottom()
            short_text = (self.extra_fields.get("short_description") or self.content or "").strip()
            description = (self.extra_fields.get("description") or self.content or short_text).strip()

            field_rects = self._interactive_field_rects()
            if self.card_type in STORY_CARD_TYPES:
                badge = next((meta["badge"] for meta in STORY_NODE_TYPES.values() if meta["title"] == self.card_type), "СЮЖЕТ")
                self._draw_text(painter, badge, QRectF(left + 16, top + 12, rect.width() - 32, 13),
                                size=7, color=semantic_ink.name(), bold=True)
                title_rect = QRectF(left + 16, top + 27, rect.width() - 32, 27)
                self._draw_text(painter, self.title, title_rect, size=11, color=ink.name(), bold=True, max_chars=46)
                painter.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 105), 1.0))
                painter.drawLine(QPointF(left + 16, top + 55), QPointF(right - 16, top + 55))
                if self.card_type == "Сцена":
                    self._draw_text(painter, self.extra_fields.get("scene_summary") or short_text or "Кратко опишите, что происходит в сцене…",
                                    field_rects["scene_summary"], size=9, color=muted.name(), wrap=True, max_chars=220)
                    goal = self.extra_fields.get("scene_goal") or "ЦЕЛЬ СЦЕНЫ НЕ УКАЗАНА"
                    self._draw_text(painter, str(goal).upper(), field_rects["scene_goal"], size=7, color=faint.name(), bold=True, max_chars=70)
                elif self.card_type == "Диалог":
                    self._draw_text(painter, self.extra_fields.get("dialogue_purpose") or "ЗАДАЧА ДИАЛОГА · КОНФЛИКТ · РЕЗУЛЬТАТ",
                                    field_rects["dialogue_purpose"], size=8, color=semantic_ink.name(), bold=True, wrap=True, max_chars=100)
                    self._draw_text(painter, short_text or "Добавьте контекст беседы и связанные реплики…",
                                    field_rects["short_description"], size=8, color=muted.name(), wrap=True, max_chars=180)
                elif self.card_type == "Реплика":
                    speaker = self.extra_fields.get("speaker") or "ГОВОРЯЩИЙ НЕ УКАЗАН"
                    self._draw_text(painter, str(speaker).upper(), field_rects["speaker"], size=8, color=semantic_ink.name(), bold=True, max_chars=60)
                    line_text = self.extra_fields.get("dialogue_text") or short_text or "Текст реплики…"
                    self._draw_text(painter, f"«{line_text}»", field_rects["dialogue_text"], size=10, color=ink.name(), wrap=True, max_chars=240)
                    direction = self.extra_fields.get("stage_direction") or "РЕМАРКА НЕ УКАЗАНА"
                    self._draw_text(painter, f"[ {direction} ]", field_rects["stage_direction"], size=7, color=faint.name(), wrap=True, max_chars=90)
                    menu_text = self.extra_fields.get("menu_text") or "ТЕКСТ ВАРИАНТА ДЛЯ ИГРОКА"
                    self._draw_text(painter, str(menu_text).upper(), field_rects["menu_text"], size=6, color=semantic_ink.name(), bold=True, max_chars=90)
                elif self.card_type == "Выбор":
                    self._draw_text(painter, self.extra_fields.get("choice_prompt") or short_text or "Что может выбрать игрок?",
                                    field_rects["choice_prompt"], size=9, color=ink.name(), bold=True, wrap=True, max_chars=120)
                    options = self.extra_fields.get("choice_options") or []
                    if isinstance(options, str):
                        options = [part.strip() for part in options.splitlines() if part.strip()]
                    options = list(options) if isinstance(options, (list, tuple)) else []
                    if not options:
                        options = ["＋ Добавить варианты выбора"]
                    row_h = min(23.0, field_rects["choice_options"].height() / max(1, min(4, len(options))))
                    for index, option in enumerate(options[:4]):
                        chip = QRectF(field_rects["choice_options"].left(), field_rects["choice_options"].top() + index * row_h,
                                      field_rects["choice_options"].width(), row_h - 3)
                        self._draw_chip(painter, chip, f"{index + 1}. {option}", semantic_fill, semantic_ink)
                elif self.card_type == "Условие":
                    expr = self.extra_fields.get("condition_expression") or "Задайте выражение, например: has_key == true"
                    self._draw_text(painter, str(expr), field_rects["condition_expression"], size=10, color=ink.name(),
                                    bold=True, wrap=True, align=Qt.AlignmentFlag.AlignCenter, max_chars=150)
                    self._draw_text(painter, "ДА  →   /   НЕТ  →", field_rects["condition_note"], size=8, color=semantic_ink.name(), bold=True,
                                    align=Qt.AlignmentFlag.AlignCenter)
                elif self.card_type == "Действие":
                    expr = self.extra_fields.get("instruction_expression") or "Задайте действие, например: gold += 10"
                    self._draw_text(painter, str(expr), field_rects["instruction_expression"], size=10, color=ink.name(),
                                    wrap=True, max_chars=150)
                    self._draw_text(painter, "ИЗМЕНЕНИЕ СОСТОЯНИЯ ИСТОРИИ", field_rects["instruction_note"], size=7, color=semantic_ink.name(), bold=True)
                elif self.card_type == "Переход":
                    target = self.extra_fields.get("jump_target") or "Перетащите связь к целевому узлу"
                    self._draw_text(painter, str(target), field_rects["jump_target"], size=9, color=ink.name(),
                                    wrap=True, align=Qt.AlignmentFlag.AlignCenter, max_chars=100)
                    self._draw_text(painter, "ПЕРЕХОД ПО СОЕДИНЕНИЮ", field_rects["jump_note"], size=7, color=semantic_ink.name(), bold=True,
                                    align=Qt.AlignmentFlag.AlignCenter)
                elif self.card_type == "Хаб":
                    self._draw_text(painter, self.extra_fields.get("hub_description") or short_text or "Объединяет несколько входящих и исходящих ветвей.",
                                    field_rects["hub_description"], size=9, color=muted.name(), wrap=True, max_chars=180)
                else:  # Финал
                    self._draw_text(painter, "ЗАВЕРШЕНИЕ ИСТОРИИ",
                                    QRectF(left + 16, top + 64, rect.width() - 32, 16),
                                    size=8, color=semantic_ink.name(), bold=True, align=Qt.AlignmentFlag.AlignCenter)
                    self._draw_text(painter, self.extra_fields.get("ending_result") or "Опишите итог истории и последствия выбора игрока…",
                                    field_rects["ending_result"], size=9, color=muted.name(), wrap=True, max_chars=180)
            elif self.card_type == "Персонаж":
                # Portrait and clickable regions share one geometry source.
                portrait = field_rects["image_path"]
                self._draw_photo(painter, portrait, accent, "rounded", 9)
                name_band = QRectF(portrait.left(), portrait.bottom() - 31, portrait.width(), 31)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(27, 39, 55, 218))
                painter.drawRoundedRect(name_band, 7, 7)
                painter.drawRect(QRectF(name_band.left(), name_band.top() + 9, name_band.width(), name_band.height() - 9))
                self._draw_text(painter, self.title, name_band.adjusted(5, 1, -5, -1), size=9, color="#FFFFFF", bold=True,
                                align=Qt.AlignmentFlag.AlignCenter, max_chars=26)
                side = QRectF(portrait.right() + 12, top + 12, right - portrait.right() - 24, rect.height() - 23)
                self._draw_text(painter, "ПЕРСОНАЖ", QRectF(side.left(), side.top(), side.width(), 15), size=7, color="#58718D", bold=True)
                role = self.extra_fields.get("role") or self.extra_fields.get("occupation") or "＋ ДОБАВИТЬ РОЛЬ"
                self._draw_chip(painter, field_rects["role"], str(role), base, accent)
                self._draw_text(painter, short_text or "Краткое описание персонажа",
                                field_rects["short_description"], size=8, color=muted.name(), wrap=True, max_chars=160)
                status = self.extra_fields.get("status") or "СТАТУС НЕ УКАЗАН"
                self._draw_text(painter, str(status), field_rects["status"], size=7, color=faint.name(), bold=True)

            elif self.card_type == "Локация":
                # Wide panoramic image is the dominant plane; the title sits over
                # its lower edge and the region is a compact map-label below.
                panorama = field_rects["image_path"]
                self._draw_photo(painter, panorama, accent, "rounded", 8)
                title_band = QRectF(panorama.left(), panorama.bottom() - 29, panorama.width(), 29)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(26, 43, 48, 214))
                painter.drawRoundedRect(title_band, 7, 7)
                painter.drawRect(QRectF(title_band.left(), title_band.top() + 9, title_band.width(), title_band.height() - 9))
                self._draw_text(painter, self.title, title_band.adjusted(8, 0, -8, 0), size=9, color="#FFFFFF", bold=True, max_chars=42)
                pin = QPointF(left + 18, panorama.bottom() + 18)
                painter.setPen(QPen(QColor("#5D8268"), 1.65))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawEllipse(QRectF(pin.x() - 5, pin.y() - 7, 10, 10))
                painter.drawEllipse(QRectF(pin.x() - 1.8, pin.y() - 3.8, 3.6, 3.6))
                painter.drawLine(QPointF(pin.x(), pin.y() + 3), QPointF(pin.x(), pin.y() + 8))
                region = self.extra_fields.get("region") or self.extra_fields.get("area") or "РЕГИОН НЕ УКАЗАН"
                self._draw_text(painter, str(region), field_rects["region"].adjusted(20, 0, 0, 0), size=8, color=semantic_ink.name(), bold=True)
                self._draw_text(painter, short_text or "Краткое описание места", field_rects["short_description"], size=8, color=muted.name(), wrap=True, max_chars=120)
                related = self.extra_fields.get("related_event") or "＋ СВЯЗАТЬ СОБЫТИЕ"
                if isinstance(related, dict):
                    related = related.get("name") or "Связанное событие"
                self._draw_chip(painter, field_rects["related_event"], str(related), semantic_fill, semantic_ink)

            elif self.card_type == "Событие":
                # Timeline split: a slanted date rail on the left and a narrative
                # column on the right. Any event artwork is a supporting stamp.
                rail = QPolygonF([QPointF(left + 8, top + 8), QPointF(left + 88, top + 8),
                                 QPointF(left + 80, bottom - 8), QPointF(left + 8, bottom - 8)])
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(base.red(), base.green(), base.blue(), 205))
                painter.drawPolygon(rail)
                date_text = str(self.extra_fields.get("date") or self.extra_fields.get("year") or "ДАТА")
                self._draw_text(painter, date_text, self._interactive_field_rects()["date"], size=8, color=accent.name(), bold=True,
                                align=Qt.AlignmentFlag.AlignCenter, max_chars=18)
                painter.setPen(QPen(accent, 1.4))
                painter.drawLine(QPointF(left + 16, top + 64), QPointF(left + 56, top + 64))
                self._draw_text(painter, "ПЕРИОД", QRectF(left + 9, top + 72, 68, 14), size=6, color=accent.name(), bold=True,
                                align=Qt.AlignmentFlag.AlignCenter)
                narrative = QRectF(left + 96, top + 11, rect.width() - 108, rect.height() - 20)
                self._draw_text(painter, self.title, QRectF(narrative.left(), narrative.top(), narrative.width(), 30), size=9, color=ink.name(), bold=True, wrap=True, max_chars=60)
                image_rect = field_rects["image_path"]
                self._draw_photo(painter, image_rect, accent, "rounded", 5)
                self._draw_text(painter, short_text or "Описание события", field_rects["short_description"],
                                size=8, color=muted.name(), wrap=True, max_chars=105)
                self._draw_text(painter, str(self.extra_fields.get("place") or "МЕСТО НЕ УКАЗАНО"), self._interactive_field_rects()["place"],
                                size=7, color=faint.name(), bold=True)

            elif self.card_type == "Предмет":
                # Showcase: a cut-corner square illustration on the left, properties
                # in a separate right-hand column, with a rarity rail below.
                art = field_rects["image_path"]
                self._draw_photo(painter, art, accent, "hex")
                title_rect = QRectF(art.right() + 12, top + 12, rect.width() - art.width() - 36, 30)
                self._draw_text(painter, self.title, title_rect, size=10, color=ink.name(), bold=True, max_chars=25)
                rarity = str(self.extra_fields.get("rarity") or self.extra_fields.get("quality") or "ПРЕДМЕТ")
                self._draw_chip(painter, field_rects["rarity"], rarity, base, accent)
                self._draw_text(painter, short_text or "Свойства не заполнены", field_rects["short_description"],
                                size=8, color=muted.name(), wrap=True, max_chars=90)
                painter.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 95), 1.0))
                painter.drawLine(QPointF(left + 12, bottom - 24), QPointF(right - 12, bottom - 24))
                self._draw_text(painter, str(self.extra_fields.get("item_class") or "КЛАСС НЕ УКАЗАН"),
                                field_rects["item_class"], size=7, color=faint.name(), bold=True)

            elif self.card_type == "Организация":
                # Emblem-led faction plate with a heraldic base and a command line.
                seal = field_rects["image_path"]
                painter.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 105), 1.5))
                painter.setBrush(QColor(base.red(), base.green(), base.blue(), 125))
                painter.drawEllipse(seal.adjusted(-4, -4, 4, 4))
                self._draw_photo(painter, seal, accent, "circle")
                detail = QRectF(seal.right() + 14, top + 13, rect.width() - seal.width() - 40, rect.height() - 88)
                self._draw_text(painter, self.title, QRectF(detail.left(), detail.top(), detail.width(), 32), size=10, color=ink.name(), bold=True, wrap=True, max_chars=48)
                org_type = str(self.extra_fields.get("organization_type") or self.extra_fields.get("kind") or "ОРГАНИЗАЦИЯ")
                self._draw_text(painter, org_type.upper(), field_rects["organization_type"], size=7, color=semantic_ink.name(), bold=True)
                self._draw_text(painter, short_text or "Добавьте краткое описание", field_rects["short_description"], size=8, color=muted.name(), wrap=True, max_chars=70)
                territory = str(self.extra_fields.get("territory") or "ТЕРРИТОРИЯ / ВЛИЯНИЕ")
                self._draw_text(painter, territory, field_rects["territory"], size=7, color="#668182", bold=True)
                cols = (field_rects["leadership"], field_rects["departments"], field_rects["groups"])
                labels = (str(self.extra_fields.get("leadership") or "РУКОВОДСТВО"),
                          str(self.extra_fields.get("departments") or "ОТДЕЛЫ"),
                          str(self.extra_fields.get("groups") or "ГРУППЫ"))
                for field_rect, label in zip(cols, labels):
                    self._draw_chip(painter, field_rect.adjusted(0, 0, 0, -1), label, semantic_fill, semantic_ink)

            elif self.card_type == "Крафт":
                # Recipe diagram: ingredient sockets flow through an arrow to the
                # linked result image. Labels can be supplied in extra_fields.
                self._draw_text(painter, self.title, QRectF(left + 10, top + 8, rect.width() - 20, 24), size=9, color=ink.name(), bold=True, max_chars=38)
                slot_y = top + 54
                slot_size = 36
                ingredient_values = self.extra_fields.get("ingredients") or []
                if isinstance(ingredient_values, str):
                    ingredient_values = [part.strip() for part in ingredient_values.split(",") if part.strip()]
                if not isinstance(ingredient_values, (list, tuple)):
                    ingredient_values = []
                for index in range(3):
                    ingredient_rect = field_rects[f"ingredient_{index + 1}"]
                    slot = QRectF(ingredient_rect.left() + 3, ingredient_rect.top() + 3, 36, 36)
                    x = slot.left()
                    painter.setPen(QPen(accent, 1.0, Qt.PenStyle.DashLine))
                    painter.setBrush(semantic_fill)
                    painter.drawRoundedRect(slot, 5, 5)
                    painter.setPen(QPen(accent, 1.2))
                    painter.drawLine(QPointF(x + 11, slot_y + 18), QPointF(x + 25, slot_y + 18))
                    painter.drawLine(QPointF(x + 18, slot_y + 11), QPointF(x + 18, slot_y + 25))
                    if index < len(ingredient_values):
                        ingredient = ingredient_values[index]
                        if isinstance(ingredient, dict):
                            ingredient_label = str(ingredient.get("name") or "Предмет")
                            ingredient_quantity = int(ingredient.get("quantity", 1) or 1)
                            ingredient_label = f"{ingredient_label} ×{ingredient_quantity}"
                        else:
                            ingredient_label = str(ingredient)
                        self._draw_text(painter, ingredient_label, QRectF(x - 8, slot_y + 38, slot_size + 16, 22),
                                        size=6, color=muted.name(), align=Qt.AlignmentFlag.AlignCenter, max_chars=22)
                    else:
                        self._draw_text(painter, str(index + 1), QRectF(x, slot_y + 10, slot_size, 14), size=8,
                                        color=semantic_ink.name(), bold=True, align=Qt.AlignmentFlag.AlignCenter)
                arrow_x = left + 190
                painter.setPen(QPen(accent, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.drawLine(QPointF(arrow_x, slot_y + 13), QPointF(arrow_x + 20, slot_y + 13))
                painter.drawLine(QPointF(arrow_x + 14, slot_y + 7), QPointF(arrow_x + 20, slot_y + 13))
                painter.drawLine(QPointF(arrow_x + 14, slot_y + 19), QPointF(arrow_x + 20, slot_y + 13))
                output_hit = field_rects["result"]
                output = QRectF(output_hit.left() + 3, output_hit.top() + 4, 48, 48)
                self._draw_photo(painter, output, accent, "rounded", 7)
                self._draw_text(painter, str(self.extra_fields.get("result_name") or "ВЫБРАТЬ РЕЗУЛЬТАТ"),
                                QRectF(output_hit.left() - 5, output.bottom() + 2, output_hit.width() + 10, 17), size=6,
                                color=muted.name(), bold=True, align=Qt.AlignmentFlag.AlignCenter, max_chars=22)
                self._draw_text(painter, str(self.extra_fields.get("requirements") or short_text or "УСЛОВИЯ / РЕЦЕПТ"),
                                field_rects["requirements"], size=7, color=muted.name(), max_chars=100)

            elif self.card_type == "Страница":
                # Document slip: visible folded sheet, text preview, and a small
                # content-density meter instead of a generic icon and paragraph.
                sheet = QRectF(left + 11, top + 11, 59, rect.height() - 22)
                painter.setPen(QPen(QColor("#929CAA"), 1.1))
                painter.setBrush(QColor("#FFFFFF"))
                painter.drawRoundedRect(sheet, 3, 3)
                fold = QPolygonF([QPointF(sheet.right() - 15, sheet.top() + 1), QPointF(sheet.right() - 1, sheet.top() + 15),
                                  QPointF(sheet.right() - 15, sheet.top() + 15)])
                painter.setBrush(QColor("#E4EAF0"))
                painter.drawPolygon(fold)
                painter.setPen(QPen(QColor("#AAB5C2"), 1.0))
                for y in (sheet.top() + 28, sheet.top() + 37, sheet.top() + 46, sheet.top() + 55, sheet.top() + 64):
                    if y < sheet.bottom() - 5:
                        painter.drawLine(QPointF(sheet.left() + 8, y), QPointF(sheet.right() - 8, y))
                detail = QRectF(left + 82, top + 13, rect.width() - 93, rect.height() - 26)
                self._draw_text(painter, self.title, QRectF(detail.left(), detail.top(), detail.width(), 29), size=9, color=ink.name(), bold=True, wrap=True, max_chars=45)
                self._draw_text(painter, short_text or "Содержимое страницы", field_rects["description"],
                                size=8, color=muted.name(), wrap=True, max_chars=140)
                self._draw_text(painter, "СТРАНИЦА · ПРЕВЬЮ", QRectF(detail.left(), bottom - 22, detail.width(), 12), size=7, color=faint.name(), bold=True)

            else:  # Заметка
                # A clipped stationery note with a folded corner, bookmark strip,
                # and a single readable excerpt; it intentionally avoids photos.
                fold = min(20.0, rect.width() * .14)
                fold_path = QPolygonF([QPointF(right - fold, top + 1), QPointF(right - 1, top + 1),
                                       QPointF(right - 1, top + fold)])
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(base.red(), base.green(), base.blue(), 230))
                painter.drawPolygon(fold_path)
                self._draw_text(painter, self.title, QRectF(left + 15, top + 12, rect.width() - 42, 25), size=10, color=ink.name(), bold=True, max_chars=44)
                painter.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 90), 1.0))
                painter.drawLine(QPointF(left + 15, top + 40), QPointF(right - 16, top + 40))
                # Small bookmark marker at the left edge.
                bookmark = QPolygonF([QPointF(left + 15, top + 49), QPointF(left + 27, top + 49),
                                      QPointF(left + 27, top + 69), QPointF(left + 21, top + 64),
                                      QPointF(left + 15, top + 69)])
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(accent)
                painter.drawPolygon(bookmark)
                self._draw_text(painter, description or "Текст заметки…", field_rects["description"],
                                size=8, color=muted.name(), wrap=True, max_chars=220)

            # Connection ports, selection and focus remain above each template.
            if self._hovered or self.isSelected() or self._connection_handles_visible:
                for name, anchor_point in self.anchor_positions().items():
                    is_target = name == self._connection_target_anchor
                    radius = 8.0 if is_target else self.ANCHOR_RADIUS
                    accent = current_accent_color()
                    painter.setPen(QPen(accent, 2.0 if is_target else 1.6))
                    painter.setBrush(
                        QColor(accent.red(), accent.green(), accent.blue(), 42)
                        if is_target else QColor("#FFFFFF")
                    )
                    painter.drawEllipse(anchor_point, radius, radius)
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(accent)
                    painter.drawEllipse(anchor_point, 2.8 if is_target else 2.0, 2.8 if is_target else 2.0)

            if self._hovered and not self.isSelected():
                # Hover feedback is an unobtrusive accent keyline; it replaces
                # the visually ambiguous dark rectangle on an otherwise white
                # card while keeping the Atlas paper surface unchanged.
                accent = current_accent_color()
                hover_accent = QColor(accent)
                hover_accent.setAlpha(190)
                painter.setPen(QPen(hover_accent, 1.85, Qt.PenStyle.SolidLine,
                                    Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawPath(self._card_outline_path(rect.adjusted(1.7, 1.7, -1.7, -1.7)))

            if self.isSelected():
                accent = current_accent_color()
                # A selected card must remain visibly selected after the
                # pointer leaves it. Use a solid, slightly stronger accent
                # outline instead of the previous low-contrast dashed line.
                halo = QColor(accent)
                halo.setAlpha(55)
                painter.setPen(QPen(halo, 4.2, Qt.PenStyle.SolidLine,
                                    Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawPath(self._card_outline_path(rect.adjusted(2.4, 2.4, -2.4, -2.4)))
                painter.setPen(QPen(accent, 2.2, Qt.PenStyle.SolidLine,
                                    Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                painter.drawPath(self._card_outline_path(rect.adjusted(1.8, 1.8, -1.8, -1.8)))
                grip = self.resize_handle_rect()
                painter.setPen(QPen(accent, 1.0))
                painter.setBrush(QColor("#FFFFFF"))
                painter.drawRoundedRect(grip, 2, 2)
                painter.drawLine(grip.bottomLeft() + QPointF(3, -2), grip.topRight() + QPointF(-2, 3))
                painter.drawLine(grip.bottomLeft() + QPointF(7, -2), grip.topRight() + QPointF(-2, 7))
        finally:
            painter.restore()

    def itemChange(self, change, value):
        result = super().itemChange(change, value)
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            self.on_moved(self)
        return result

    def hoverMoveEvent(self, event) -> None:
        if self.resize_handle_rect().contains(event.pos()):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        elif self.interactive_field_at(event.pos()):
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        elif self.title_hit_rect().contains(event.pos()):
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        super().hoverMoveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_screen_position = QPointF(event.screenPos())
            self._press_field_key = self.interactive_field_at(event.pos())
            if self.resize_handle_rect().contains(event.pos()):
                self._resizing = True
                self._resize_press_position = QPointF(event.pos())
                self._resize_start_size = QSizeF(self.rect().size())
                self.setCursor(Qt.CursorShape.SizeFDiagCursor)
                event.accept()
                return
            if self.title_hit_rect().contains(event.pos()):
                self._header_press_position = QPointF(event.screenPos())
            else:
                self._header_press_position = None
        else:
            self._press_screen_position = None
            self._press_field_key = None
            self._header_press_position = None
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._resizing and self._resize_press_position is not None and self._resize_start_size is not None:
            delta = QPointF(event.pos()) - self._resize_press_position
            new_width = max(self.MIN_WIDTH, self._resize_start_size.width() + delta.x())
            new_height = max(self.MIN_HEIGHT, self._resize_start_size.height() + delta.y())
            self.setRect(QRectF(0, 0, new_width, new_height))
            self.update()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._resizing:
            self._resizing = False
            self._resize_press_position = None
            self._resize_start_size = None
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self.on_change(self)
            event.accept()
            return
        pressed_on_header = self._header_press_position is not None
        press_position = self._header_press_position
        press_screen = self._press_screen_position
        field_key = self._press_field_key
        self._header_press_position = None
        self._press_screen_position = None
        self._press_field_key = None
        super().mouseReleaseEvent(event)
        self.on_change(self)
        if press_screen is not None:
            delta = QPointF(event.screenPos()) - press_screen
            click_distance = abs(delta.x()) + abs(delta.y())
            if click_distance < max(5, QApplication.startDragDistance()):
                if field_key:
                    self.on_edit_field(self, field_key)
                    event.accept()
                    return
        if pressed_on_header and press_position is not None:
            delta = QPointF(event.screenPos()) - press_position
            if abs(delta.x()) + abs(delta.y()) < max(5, QApplication.startDragDistance()):
                self._header_click_global_position = event.screenPos()
                self._header_click_timer.start()

    def _show_card_type_menu(self) -> None:
        if self.scene() is None:
            return
        views = self.scene().views()
        menu = QMenu(views[0] if views else None)
        heading = menu.addAction(f"Тип карточки: {self.card_type}")
        heading.setEnabled(False)
        menu.addSeparator()
        type_actions = {}
        for name in CARD_COLORS:
            action = menu.addAction(name)
            action.setCheckable(True)
            action.setChecked(name == self.card_type)
            type_actions[action] = name
        global_position = self._header_click_global_position
        if global_position is None:
            return
        chosen = menu.exec(global_position)
        if chosen in type_actions:
            self.card_type = type_actions[chosen]
            self.color = CARD_COLORS[self.card_type]
            self.linked_object_type = ""
            self.linked_object_id = None
            self.linked_image_path = ""
            self.extra_fields = {}
            if self.card_type in {"Персонаж", "Локация", "Предмет", "Организация", "Крафт", "Событие"}:
                self.on_choose_world_object(self)
            self.update()
            self.on_change(self)

    def mouseDoubleClickEvent(self, event) -> None:
        self._header_click_timer.stop()
        if self.linked_object_type == "page" and self.linked_object_id:
            self.on_open_page(int(self.linked_object_id))
            event.accept()
            return
        if (self.linked_object_type == "world" and self.linked_object_id
                and self.title_hit_rect().contains(event.pos())):
            self.on_open_world_object(int(self.linked_object_id))
            event.accept()
            return
        # A double-click opens one proper floating editor instead of a chain
        # of tiny title/content prompts. Linked World objects use their own
        # floating metadata editor and remain the source of truth.
        if self.linked_object_type == "world" and self.linked_object_id:
            self.on_open_world_object(int(self.linked_object_id))
            event.accept()
            return
        current_dialog = getattr(self, "_editor_dialog", None)
        if current_dialog is not None:
            try:
                current_dialog.show()
                current_dialog.raise_()
                current_dialog.activateWindow()
                event.accept()
                return
            except RuntimeError:
                self._editor_dialog = None

        views = self.scene().views() if self.scene() else []
        parent_window = views[0].window() if views else None
        dialog = BoardCardEditorDialog(self.title, self.content, parent_window)
        self._editor_dialog = dialog

        def apply_values(title: str, content: str) -> None:
            normalized_title = title.strip()
            if normalized_title:
                self.title = normalized_title
            self.content = content
            self.update()
            self.on_change(self)

        def finish_edit(_result: int) -> None:
            if getattr(self, "_editor_dialog", None) is dialog:
                self._editor_dialog = None

        dialog.values_changed.connect(apply_values)
        dialog.finished.connect(finish_edit)
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
        event.accept()

    def contextMenuEvent(self, event) -> None:
        menu = QMenu()
        field_actions: dict[object, str] = {}

        # A consistent hierarchy keeps long Atlas/story node menus scannable.
        # Each node exposes only fields that are meaningful for its template.
        field_specs = {
            "Заметка": [
                ("name", "Изменить заголовок…"),
                ("description", "Добавить / изменить текст…"),
            ],
            "Персонаж": [
                ("name", "Добавить / изменить имя…"),
                ("image_path", "Добавить / изменить аватар…"),
                ("role", "Роль / занятие…"),
                ("short_description", "Добавить краткое описание…"),
                ("status", "Статус…"),
                ("description", "Добавить подробное описание…"),
            ],
            "Локация": [
                ("name", "Добавить / изменить название…"),
                ("image_path", "Добавить / изменить изображение…"),
                ("region", "Регион / район…"),
                ("short_description", "Добавить краткое описание…"),
                ("related_event", "Связанное событие…"),
                ("description", "Дополнительное описание…"),
            ],
            "Событие": [
                ("name", "Добавить / изменить название…"),
                ("date", "Дата / период…"),
                ("image_path", "Добавить / изменить иллюстрацию…"),
                ("short_description", "Добавить краткое описание…"),
                ("place", "Место события…"),
                ("description", "Добавить подробности события…"),
            ],
            "Предмет": [
                ("name", "Добавить / изменить название…"),
                ("image_path", "Добавить / изменить изображение предмета…"),
                ("rarity", "Редкость / качество…"),
                ("short_description", "Добавить краткое описание…"),
                ("item_class", "Класс предмета…"),
                ("description", "Добавить свойства и описание…"),
            ],
            "Организация": [
                ("name", "Добавить / изменить название…"),
                ("image_path", "Добавить / изменить эмблему…"),
                ("organization_type", "Тип организации…"),
                ("short_description", "Добавить краткое описание…"),
                ("territory", "Территория / влияние…"),
                ("leadership", "Руководство…"),
                ("departments", "Отделы…"),
                ("groups", "Группы…"),
                ("description", "Добавить подробное описание…"),
            ],
            "Крафт": [
                ("name", "Добавить / изменить название…"),
                ("ingredient_1", "Ингредиент 1…"),
                ("ingredient_2", "Ингредиент 2…"),
                ("ingredient_3", "Ингредиент 3…"),
                ("result", "Результат изготовления…"),
                ("requirements", "Условия и требования…"),
                ("image_path", "Добавить / изменить иллюстрацию…"),
                ("short_description", "Добавить краткое описание…"),
                ("description", "Добавить рецепт и подробности…"),
            ],
            "Страница": [
                ("name", "Изменить название карточки…"),
                ("description", "Изменить краткое содержание…"),
            ],
            "Сцена": [
                ("name", "Название сцены…"),
                ("scene_summary", "События сцены…"),
                ("scene_goal", "Цель сцены…"),
            ],
            "Диалог": [
                ("name", "Название диалога…"),
                ("dialogue_purpose", "Цель и конфликт диалога…"),
                ("short_description", "Контекст беседы…"),
            ],
            "Реплика": [
                ("speaker", "Говорящий…"),
                ("dialogue_text", "Текст реплики…"),
                ("stage_direction", "Ремарка / интонация…"),
                ("menu_text", "Короткий текст для выбора…"),
            ],
            "Выбор": [
                ("choice_prompt", "Вопрос игроку…"),
                ("choice_options", "Варианты ответа…"),
            ],
            "Условие": [
                ("condition_expression", "Условие (логическое выражение)…"),
                ("condition_note", "Пояснение условия…"),
            ],
            "Действие": [
                ("instruction_expression", "Изменение состояния / действие…"),
                ("instruction_note", "Пояснение действия…"),
            ],
            "Переход": [
                ("jump_target", "Целевой узел…"),
                ("jump_note", "Пояснение перехода…"),
            ],
            "Хаб": [
                ("hub_description", "Описание точки возврата…"),
            ],
            "Финал": [
                ("ending_result", "Итог истории…"),
            ],
        }

        content_menu = menu.addMenu("Содержимое карточки")
        for field_key, label in field_specs.get(self.card_type, field_specs["Заметка"]):
            action = content_menu.addAction(label)
            field_actions[action] = field_key

        branch_actions: dict[object, tuple[str, str | None]] = {}
        choice_branches_action = None
        choice_dialogue_branches_action = None
        if self.card_type in STORY_CARD_TYPES:
            branch_menu = menu.addMenu("Сюжет · создать следующий узел")
            if self.card_type == "Условие":
                for edge_type, label in (("true", "Ветка «Да»"), ("false", "Ветка «Нет»")):
                    sub = branch_menu.addMenu(label)
                    for node_key, metadata in STORY_NODE_TYPES.items():
                        action = sub.addAction(metadata["title"])
                        branch_actions[action] = (node_key, edge_type)
                branch_menu.addSeparator()
            for node_key, metadata in STORY_NODE_TYPES.items():
                action = branch_menu.addAction(metadata["title"])
                branch_actions[action] = (node_key, None)
            if self.card_type == "Выбор":
                branch_menu.addSeparator()
                choice_branches_action = branch_menu.addAction("Создать сцены по вариантам выбора")
                choice_dialogue_branches_action = branch_menu.addAction("Создать диалоги по вариантам выбора")
            menu.addSeparator()
            layout_action = menu.addAction("Авторасположить сюжетную схему")
        else:
            layout_action = None

        type_menu = menu.addMenu("Тип карточки")
        type_actions = {}
        for name in CARD_COLORS:
            action = type_menu.addAction(name)
            action.setCheckable(True)
            action.setChecked(name == self.card_type)
            type_actions[action] = name

        source_menu = menu.addMenu("Источник и связи")
        link_action = source_menu.addAction("Связать с объектом из «Мира»…")
        link_action.setEnabled(self.card_type in {"Персонаж", "Локация", "Предмет", "Организация", "Крафт", "Событие"})
        open_source_action = None
        if self.linked_object_type == "page" and self.linked_object_id:
            open_source_action = source_menu.addAction("Открыть исходную страницу")
        open_world_action = None
        if self.linked_object_type == "world" and self.linked_object_id:
            open_world_action = source_menu.addAction("Открыть объект из «Мира»")

        card_menu = menu.addMenu("Карточка")
        rename_action = card_menu.addAction("Переименовать…")
        delete_action = card_menu.addAction("Удалить карточку")

        chosen = menu.exec(event.screenPos())
        if chosen in field_actions:
            self.on_edit_field(self, field_actions[chosen])
        elif choice_branches_action is not None and chosen == choice_branches_action:
            self.on_create_choice_branches(self, "scene")
        elif choice_dialogue_branches_action is not None and chosen == choice_dialogue_branches_action:
            self.on_create_choice_branches(self, "dialogue")
        elif chosen in branch_actions:
            node_type, edge_type = branch_actions[chosen]
            self.on_create_story_node(self, node_type, edge_type)
        elif layout_action is not None and chosen == layout_action:
            self.on_auto_layout(self)
        elif chosen in type_actions:
            self.card_type = type_actions[chosen]
            self.color = CARD_COLORS[self.card_type]
            self.linked_object_type = ""
            self.linked_object_id = None
            self.linked_image_path = ""
            self.extra_fields = {}
            if self.card_type in {"Персонаж", "Локация", "Предмет", "Организация", "Крафт", "Событие"}:
                self.on_choose_world_object(self)
            self.update()
            self.on_change(self)
        elif chosen == link_action:
            self.on_choose_world_object(self)
        elif open_source_action is not None and chosen == open_source_action:
            self.on_open_page(int(self.linked_object_id))
        elif open_world_action is not None and chosen == open_world_action:
            self.on_open_world_object(int(self.linked_object_id))
        elif chosen == rename_action:
            self.on_edit_field(self, "name")
        elif chosen == delete_action:
            self.on_delete(self)
        event.accept()


class BoardView(QGraphicsView):
    create_card_requested = Signal(QPointF)
    create_story_node_requested = Signal(str, QPointF)
    dialogue_batch_requested = Signal(QPointF)
    page_drop_requested = Signal(int, QPointF)
    world_object_drop_requested = Signal(int, QPointF)
    connection_requested = Signal(int, int, str, str)
    story_variables_requested = Signal()
    validate_story_requested = Signal()
    auto_layout_requested = Signal()
    status_message = Signal(str)

    def __init__(self, scene: QGraphicsScene, parent=None):
        super().__init__(scene, parent)
        self.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        self.setCacheMode(QGraphicsView.CacheMode.CacheNone)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setSceneRect(-5000, -5000, 10000, 10000)
        self._panning = False
        self.refresh_theme()
        self._last_pos = None
        self._connection_start: tuple[int, str, QPointF] | None = None
        self._connection_preview: QGraphicsPathItem | None = None
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)

    def refresh_theme(self) -> None:
        """Keep the board canvas and grid in step with the application theme."""
        app = QApplication.instance()
        dark = bool(app.property("writerWorldDarkTheme")) if app else False
        self.setBackgroundBrush(QColor("#20252B" if dark else "#E5E5E5"))
        self.viewport().update()
        if self.scene():
            for item in self.scene().items():
                item.update()

    def _card_at(self, position):
        item = self.itemAt(position)
        while item is not None and not isinstance(item, BoardCardItem):
            item = item.parentItem()
        return item if isinstance(item, BoardCardItem) else None

    def _anchor_at(self, card: BoardCardItem, viewport_position) -> str | None:
        """Return the nearest port within a fixed, screen-space hit radius."""
        pointer = QPointF(viewport_position)
        nearest_name = None
        nearest_distance = 14.0
        for name, local_point in card.anchor_positions().items():
            screen_point = self.mapFromScene(card.mapToScene(local_point))
            distance = hypot(screen_point.x() - pointer.x(), screen_point.y() - pointer.y())
            if distance <= nearest_distance:
                nearest_name = name
                nearest_distance = distance
        return nearest_name

    def _anchor_hit_at(
        self, viewport_position, exclude_card_id: int | None = None,
    ) -> tuple[BoardCardItem, str] | None:
        """Hit-test all visible ports in viewport pixels, not card item shapes.

        The old itemAt()->parentItem()->local-anchor sequence could miss ports
        at low zoom or when the cursor landed just outside the card body. This
        one helper is shared by press, hover-preview and release so the selected
        source/target pair cannot differ between the three phases.
        """
        pointer = QPointF(viewport_position)
        radius = 14.0

        # When the pointer is over a card body/port, respect the top-most card.
        # Do not accidentally connect to a lower card whose port is hidden
        # underneath an overlapping card.
        top_card = self._card_at(viewport_position)
        if top_card is not None:
            if exclude_card_id is not None and top_card.card_id == exclude_card_id:
                return None
            top_anchor = self._anchor_at(top_card, viewport_position)
            return (top_card, top_anchor) if top_anchor else None

        candidates: list[tuple[float, int, BoardCardItem, str]] = []
        for stack_order, item in enumerate(self.scene().items()):
            if not isinstance(item, BoardCardItem):
                continue
            if exclude_card_id is not None and item.card_id == exclude_card_id:
                continue
            for name, local_point in item.anchor_positions().items():
                screen_point = self.mapFromScene(item.mapToScene(local_point))
                distance = hypot(screen_point.x() - pointer.x(), screen_point.y() - pointer.y())
                if distance <= radius:
                    candidates.append((distance, stack_order, item, name))
        if not candidates:
            return None
        # First minimize pixel distance; ties follow QGraphicsScene's stacking
        # order (items() is returned top-most first).
        _distance, _order, card, anchor = min(candidates, key=lambda row: (row[0], row[1]))
        return card, anchor

    @staticmethod
    def _connection_path(start: QPointF, end: QPointF) -> QPainterPath:
        dx = end.x() - start.x()
        dy = end.y() - start.y()
        distance = max(1.0, (dx * dx + dy * dy) ** 0.5)
        control = max(34.0, min(140.0, distance * 0.38))
        if abs(dx) >= abs(dy):
            first = QPointF(start.x() + (control if dx >= 0 else -control), start.y())
            second = QPointF(end.x() - (control if dx >= 0 else -control), end.y())
        else:
            first = QPointF(start.x(), start.y() + (control if dy >= 0 else -control))
            second = QPointF(end.x(), end.y() - (control if dy >= 0 else -control))
        path = QPainterPath(start)
        path.cubicTo(first, second, end)
        return path

    def _set_connection_handles_visible(self, visible: bool) -> None:
        for item in self.scene().items():
            if isinstance(item, BoardCardItem):
                item.set_connection_handles_visible(visible)
                if not visible:
                    item.set_connection_target_anchor(None)

    def _update_connection_target(self, viewport_position):
        if not self._connection_start:
            return None
        source_id = self._connection_start[0]
        hit = self._anchor_hit_at(viewport_position, exclude_card_id=source_id)
        target_card, target_anchor = hit if hit else (None, None)
        for item in self.scene().items():
            if isinstance(item, BoardCardItem):
                item.set_connection_target_anchor(
                    target_anchor if target_card is item else None
                )
        return hit

    def _begin_connection(self, card: BoardCardItem, anchor: str) -> None:
        start = card.anchor_scene_point(anchor)
        self._connection_start = (card.card_id, anchor, start)
        self._set_connection_handles_visible(True)
        preview = QGraphicsPathItem()
        preview.setZValue(1.0)
        preview.setPen(QPen(current_accent_color(), 2.0, Qt.PenStyle.DashLine, Qt.PenCapStyle.RoundCap))
        self.scene().addItem(preview)
        self._connection_preview = preview
        self.viewport().setCursor(Qt.CursorShape.CrossCursor)
        self.status_message.emit("Перетащите линию к одной из подсвеченных точек другой карточки.")

    def _finish_connection(self, viewport_position) -> None:
        if not self._connection_start:
            return
        source_id, source_anchor, _start = self._connection_start
        hit = self._anchor_hit_at(viewport_position, exclude_card_id=source_id)
        target_card, target_anchor = hit if hit else (None, None)
        if target_card and target_anchor:
            self.connection_requested.emit(source_id, target_card.card_id, source_anchor, target_anchor)
        else:
            self.status_message.emit("Связь отменена. Отпустите её на круглой точке другой карточки.")
        self._clear_connection_preview()

    def _clear_connection_preview(self) -> None:
        if self._connection_preview is not None:
            self.scene().removeItem(self._connection_preview)
            self._connection_preview = None
        self._connection_start = None
        self._set_connection_handles_visible(False)
        self.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        self.viewport().update()

    def cancel_connection_drag(self) -> None:
        """Remove an unfinished rubber-band line, e.g. before a card is deleted."""
        if self._connection_start or self._connection_preview is not None:
            self._clear_connection_preview()

    @staticmethod
    def _is_page_drop(mime) -> bool:
        if not mime.hasFormat(PAGE_MIME_TYPE):
            return False
        if mime.hasFormat(PAGE_NODE_TYPE_MIME):
            return bytes(mime.data(PAGE_NODE_TYPE_MIME)).decode("ascii", errors="ignore") == "page"
        return True

    @staticmethod
    def _world_object_id_from_mime(mime) -> int | None:
        if not mime.hasFormat(WORLD_OBJECT_MIME_TYPE):
            return None
        try:
            object_id = int(bytes(mime.data(WORLD_OBJECT_MIME_TYPE)).decode("ascii").strip())
        except (TypeError, ValueError, UnicodeDecodeError):
            return None
        return object_id if object_id > 0 else None

    def dragEnterEvent(self, event) -> None:
        if self._is_page_drop(event.mimeData()) or self._world_object_id_from_mime(event.mimeData()):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            return
        event.ignore()

    def dragMoveEvent(self, event) -> None:
        if self._is_page_drop(event.mimeData()) or self._world_object_id_from_mime(event.mimeData()):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            return
        event.ignore()

    def dropEvent(self, event) -> None:
        if self._is_page_drop(event.mimeData()):
            try:
                page_id = int(bytes(event.mimeData().data(PAGE_MIME_TYPE)).decode("ascii").strip())
            except (ValueError, UnicodeDecodeError):
                event.ignore()
                return
            self.page_drop_requested.emit(page_id, self.mapToScene(event.position().toPoint()))
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            return
        object_id = self._world_object_id_from_mime(event.mimeData())
        if object_id is not None:
            self.world_object_drop_requested.emit(
                object_id, self.mapToScene(event.position().toPoint())
            )
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            return
        event.ignore()

    def drawBackground(self, painter: QPainter, rect) -> None:
        super().drawBackground(painter, rect)
        painter.save()
        app = QApplication.instance()
        dark = bool(app.property("writerWorldDarkTheme")) if app else False
        minor = QColor("#303740" if dark else "#DCE3EA")
        major = QColor("#3A434E" if dark else "#CBD4DE")
        painter.setPen(QPen(minor, 0.7))
        grid = 24
        left = int(rect.left()) - (int(rect.left()) % grid)
        top = int(rect.top()) - (int(rect.top()) % grid)
        x = left
        while x < rect.right():
            y = top
            while y < rect.bottom():
                painter.drawPoint(x, y)
                y += grid
            x += grid
        painter.restore()

    def wheelEvent(self, event) -> None:
        factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        self.scale(factor, factor)

    def contextMenuEvent(self, event) -> None:
        if self.itemAt(event.pos()) is not None:
            super().contextMenuEvent(event)
            return
        menu = QMenu(self)
        create_card_menu = menu.addMenu("Создать карточку")
        create_note = create_card_menu.addAction("Заметка")
        story_menu = create_card_menu.addMenu("Сюжетный узел")
        story_actions = {}
        for node_key, metadata in STORY_NODE_TYPES.items():
            action = story_menu.addAction(metadata["title"])
            story_actions[action] = node_key
        dialogue_action = create_card_menu.addAction("Диалог по сценарию…")
        flow_tools = menu.addMenu("Инструменты сюжетной схемы")
        variables_action = flow_tools.addAction("Переменные сюжета…")
        validate_action = flow_tools.addAction("Проверить сюжетную схему")
        flow_tools.addSeparator()
        layout_action = flow_tools.addAction("Авторасположить сюжетные узлы")
        selected = menu.exec(event.globalPos())
        scene_position = self.mapToScene(event.pos())
        if selected == create_note:
            self.create_card_requested.emit(self.mapToScene(event.pos()))
        elif selected in story_actions:
            self.create_story_node_requested.emit(story_actions[selected], scene_position)
        elif selected == dialogue_action:
            self.dialogue_batch_requested.emit(scene_position)
        elif selected == variables_action:
            self.story_variables_requested.emit()
        elif selected == validate_action:
            self.validate_story_requested.emit()
        elif selected == layout_action:
            self.auto_layout_requested.emit()
        event.accept()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape and self._connection_start:
            self._clear_connection_preview()
            event.accept()
            return
        if event.key() == Qt.Key.Key_Delete:
            # Delete only explicitly selected board objects. The handler lives
            # on BoardView, so typing in floating card editors is unaffected.
            selected = list(self.scene().selectedItems()) if self.scene() else []
            cards = [item for item in selected if isinstance(item, BoardCardItem)]
            connections = [item for item in selected if isinstance(item, BoardConnectionItem)]
            if cards or connections:
                # Remove connections first; deleting a card also removes its
                # incident connections and updates the corresponding records.
                for item in connections:
                    item.on_delete(item)
                for item in cards:
                    item.on_delete(item)
                event.accept()
                return
        super().keyPressEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.MiddleButton:
            self._panning = True
            self._last_pos = event.position().toPoint()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            hit = self._anchor_hit_at(event.position().toPoint())
            if hit:
                card, anchor = hit
                self._begin_connection(card, anchor)
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._connection_start and self._connection_preview is not None:
            viewport_position = event.position().toPoint()
            start = self._connection_start[2]
            hit = self._update_connection_target(viewport_position)
            end = hit[0].anchor_scene_point(hit[1]) if hit else self.mapToScene(viewport_position)
            self._connection_preview.setPath(self._connection_path(start, end))
            event.accept()
            return
        if self._panning and self._last_pos is not None:
            pos = event.position().toPoint()
            delta = pos - self._last_pos
            self._last_pos = pos
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - delta.y())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._connection_start:
            self._finish_connection(event.position().toPoint())
            event.accept()
            return
        if event.button() == Qt.MouseButton.MiddleButton and self._panning:
            self._panning = False
            self._last_pos = None
            self.setCursor(Qt.CursorShape.ArrowCursor)
            event.accept()
            return
        super().mouseReleaseEvent(event)


class BoardConnectionItem(QGraphicsPathItem):
    """A persistent curved arrow connecting two board cards."""

    def __init__(
        self, source: BoardCardItem, target: BoardCardItem, on_delete,
        source_anchor: str = "right", target_anchor: str = "left", parent=None,
        *, connection_id: int = 0, on_edit=None,
        connection_type: str = "next", label: str = "",
    ):
        super().__init__(parent)
        self.connection_id = int(connection_id)
        self.source = source
        self.target = target
        self.source_anchor = source_anchor
        self.target_anchor = target_anchor
        self.on_delete = on_delete
        self.on_edit = on_edit or (lambda _item, **_fields: None)
        self.connection_type = str(connection_type or "next")
        self.label = str(label or "")
        self.setZValue(0.5)
        self.setAcceptedMouseButtons(Qt.MouseButton.RightButton)
        self.setPen(QPen(current_accent_color(), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        self.arrow_head = QPolygonF()
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, True)
        self.update_path()

    def boundingRect(self):
        # The arrowhead extends beyond the shaft's endpoint. Include the full
        # triangle in the item's geometry so QGraphicsScene does not clip its
        # tip or leave stale fragments while either card is moved.
        bounds = super().boundingRect()
        if not self.arrow_head.isEmpty():
            bounds = bounds.united(self.arrow_head.boundingRect())
        # Connection labels are painted around the path midpoint and need to
        # be part of the invalidation rectangle, otherwise they may disappear
        # while panning or moving a connected card.
        label = self.label.strip()
        if label or self.connection_type in {"true", "false", "choice"}:
            measured = QFontMetrics(QFont("Segoe UI", 8)).horizontalAdvance(label or "ВАРИАНТ")
            half_width = min(170.0, max(34.0, measured / 2 + 11.0))
            bounds = bounds.united(
                QRectF(self.path().pointAtPercent(0.5).x() - half_width,
                       self.path().pointAtPercent(0.5).y() - 16.0,
                       half_width * 2, 32.0)
            )
        return bounds.adjusted(-4.0, -4.0, 4.0, 4.0)

    def shape(self) -> QPainterPath:
        # Make both the curved shaft and the arrowhead selectable.
        stroker = QPainterPathStroker()
        stroker.setWidth(max(8.0, self.pen().widthF() + 5.0))
        stroker.setCapStyle(Qt.PenCapStyle.RoundCap)
        shaft = stroker.createStroke(self.path())
        head = QPainterPath()
        if not self.arrow_head.isEmpty():
            head.addPolygon(self.arrow_head)
            head.closeSubpath()
        return shaft.united(head)

    def update_path(self) -> None:
        # Our overridden boundingRect also depends on arrow_head, so notify the
        # scene before replacing either piece of geometry.
        self.prepareGeometryChange()
        start = self.source.anchor_scene_point(self.source_anchor)
        end = self.target.anchor_scene_point(self.target_anchor)
        dx = end.x() - start.x()
        dy = end.y() - start.y()
        direction = end - start
        length = max(1.0, (direction.x() ** 2 + direction.y() ** 2) ** 0.5)
        ux, uy = direction.x() / length, direction.y() / length
        px, py = -uy, ux
        control = max(38.0, min(160.0, length * 0.38))
        lane_offset = 0.0
        scene = self.scene()
        if scene is not None:
            has_reverse = any(
                isinstance(item, BoardConnectionItem)
                and item is not self
                and item.source is self.target
                and item.target is self.source
                for item in scene.items()
            )
            if has_reverse:
                lane_offset = 12.0
        normal = QPointF(-uy, ux)
        lane = QPointF(normal.x() * lane_offset, normal.y() * lane_offset)
        anchor_vectors = {
            "left": QPointF(-1, 0), "right": QPointF(1, 0),
            "top": QPointF(0, -1), "bottom": QPointF(0, 1),
        }
        source_vector = anchor_vectors.get(self.source_anchor, QPointF(1, 0))
        target_vector = anchor_vectors.get(self.target_anchor, QPointF(-1, 0))
        path = QPainterPath(start)
        path.cubicTo(
            QPointF(start.x() + source_vector.x() * control + lane.x(),
                    start.y() + source_vector.y() * control + lane.y()),
            QPointF(end.x() + target_vector.x() * control + lane.x(),
                    end.y() + target_vector.y() * control + lane.y()),
            end,
        )
        self.setPath(path)
        # The arrowhead follows the target port's inward direction, so it
        # meets the target cleanly even when source/target ports are on top/bottom.
        travel = QPointF(-target_vector.x(), -target_vector.y())
        head_length = 12.0
        base = QPointF(end.x() - travel.x() * head_length, end.y() - travel.y() * head_length)
        perpendicular = QPointF(-travel.y(), travel.x())
        left = QPointF(base.x() + perpendicular.x() * 5.5, base.y() + perpendicular.y() * 5.5)
        right = QPointF(base.x() - perpendicular.x() * 5.5, base.y() - perpendicular.y() * 5.5)
        self.arrow_head = QPolygonF([end, left, right])
        self.update()

    def paint(self, painter: QPainter, option, widget=None) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        color = current_accent_color()
        style = {
            "choice": Qt.PenStyle.DashLine,
            "true": Qt.PenStyle.SolidLine,
            "false": Qt.PenStyle.DashLine,
            "jump": Qt.PenStyle.DashDotLine,
            "loop": Qt.PenStyle.DotLine,
        }.get(self.connection_type, Qt.PenStyle.SolidLine)
        pen = QPen(color, 3.0 if self.isSelected() else 2.4, style)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)

        # A QPainterPath used for the curved shaft is open. Giving it a solid
        # brush makes Qt implicitly close the path for filling, producing the
        # huge wedge-shaped blobs visible on the board. The shaft must be
        # stroke-only; only the triangular arrowhead is filled.
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(self.path())

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawPolygon(self.arrow_head)
        label = self.label.strip()
        if self.connection_type == "true" and not label:
            label = "ДА"
        elif self.connection_type == "false" and not label:
            label = "НЕТ"
        elif self.connection_type == "choice" and not label:
            label = "ВАРИАНТ"
        if label:
            point = self.path().pointAtPercent(0.5)
            font = QFont("Segoe UI", 8)
            font.setWeight(QFont.Weight.DemiBold)
            painter.setFont(font)
            metrics = QFontMetrics(font)
            label = metrics.elidedText(label, Qt.TextElideMode.ElideRight, 160)
            text_rect = metrics.boundingRect(label).adjusted(-8, -4, 8, 4)
            text_rect.moveCenter(point.toPoint())
            painter.setBrush(QColor("#FCFDFE"))
            painter.setPen(QPen(QColor(color.red(), color.green(), color.blue(), 145), 1.0))
            painter.drawRoundedRect(QRectF(text_rect), 7, 7)
            painter.setPen(QColor("#25313E"))
            painter.drawText(QRectF(text_rect), Qt.AlignmentFlag.AlignCenter, label)
        painter.restore()

    def contextMenuEvent(self, event) -> None:
        menu = QMenu()
        flow_menu = menu.addMenu("Тип связи")
        type_actions = {}
        for key, title in STORY_CONNECTION_TYPES.items():
            action = flow_menu.addAction(title)
            action.setCheckable(True)
            action.setChecked(key == self.connection_type)
            type_actions[action] = key
        properties_menu = menu.addMenu("Подпись")
        edit_label_action = properties_menu.addAction("Изменить подпись…")
        clear_label_action = properties_menu.addAction("Убрать подпись")
        menu.addSeparator()
        delete_menu = menu.addMenu("Связь")
        delete_action = delete_menu.addAction("Удалить связь")
        chosen = menu.exec(event.screenPos())
        if chosen == delete_action:
            self.on_delete(self)
        elif chosen in type_actions:
            key = type_actions[chosen]
            self.connection_type = key
            self.on_edit(self, connection_type=key)
            self.update()
        elif chosen == edit_label_action:
            value, ok = FramelessTextDialog.get_text(
                None, "Подпись связи", "Название ветки / комментарий:", text=self.label,
            )
            if ok:
                self.label = value.strip()
                self.on_edit(self, label=self.label)
                self.update()
        elif chosen == clear_label_action:
            self.label = ""
            self.on_edit(self, label="")
            self.update()
        event.accept()


class BoardWidget(QWidget):
    status_message = Signal(str)
    page_open_requested = Signal(int)
    world_object_open_requested = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.db = None
        self.board_id = None
        self.scene = QGraphicsScene(self)
        self.view = BoardView(self.scene)
        self.view.create_card_requested.connect(self.add_card_at)
        self.view.create_story_node_requested.connect(self.add_story_node_at)
        self.view.dialogue_batch_requested.connect(self.create_dialogue_from_script)
        self.view.page_drop_requested.connect(self.add_page_card)
        self.view.world_object_drop_requested.connect(self.add_world_object_card)
        self.view.connection_requested.connect(self.create_connection)
        self.view.story_variables_requested.connect(self.open_story_variables)
        self.view.validate_story_requested.connect(self.show_story_validation)
        self.view.auto_layout_requested.connect(self.auto_layout_story)
        self.view.status_message.connect(self.status_message.emit)
        self.scene.setSceneRect(-5000, -5000, 10000, 10000)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.view)
        self._items: dict[int, BoardCardItem] = {}
        self._connections: dict[int, BoardConnectionItem] = {}

    def refresh_theme(self) -> None:
        self.view.refresh_theme()
        for item in self._items.values():
            item.update()
        for connection in self._connections.values():
            connection.update()

    def close_card_editors(self) -> None:
        """Flush and close any floating card editors before changing projects."""
        for item in list(self._items.values()):
            dialog = getattr(item, "_editor_dialog", None)
            if dialog is not None:
                try:
                    dialog.close()
                except RuntimeError:
                    pass

    def set_database(self, db) -> None:
        self.close_card_editors()
        self.view.cancel_connection_drag()
        for item in self._items.values():
            item._header_click_timer.stop()
        self.db = db
        self.scene.clear()
        self._items.clear()
        self._connections.clear()
        self.board_id = None
        if not db:
            return
        board = db.get_default_board()
        if not board:
            return
        self.board_id = int(board["id"])
        for row in db.list_board_cards(self.board_id):
            self._add_item(row)
        for row in db.list_board_connections(self.board_id):
            source_id = int(row["source_card_id"])
            target_id = int(row["target_card_id"])
            if source_id not in self._items or target_id not in self._items:
                # Older project schemas may not have had cascading foreign keys.
                # Prune any stale connection records on load as a repair step.
                db.delete_board_connection(int(row["id"]))
                continue
            self._add_connection(row)

    def _add_item(self, row: dict) -> None:
        row = dict(row)
        # Earlier Atlas prototypes stored very small 238x142 cards. Enlarge only
        # those legacy defaults (which had no user-resize capability), preserving
        # their centers and all links. Explicitly resized cards are left alone.
        old_width = float(row.get("width") or 240)
        old_height = float(row.get("height") or 150)
        if old_width <= 245 and old_height <= 155:
            new_width = float(BoardCardItem.WIDTH)
            new_height = float(BoardCardItem.HEIGHT)
            center_x = float(row.get("x") or 0) + old_width / 2
            center_y = float(row.get("y") or 0) + old_height / 2
            row.update({"width": new_width, "height": new_height,
                        "x": center_x - new_width / 2, "y": center_y - new_height / 2})
            if self.db:
                self.db.update_board_card(int(row["id"]), width=new_width, height=new_height,
                                          x=row["x"], y=row["y"])
        # Restore card-local image fields as well as images from linked World
        # objects. Local card fields are persisted in board_cards.extra_json.
        if self.db and row.get("extra_json"):
            try:
                local_fields = json.loads(row.get("extra_json") or "{}")
            except (TypeError, json.JSONDecodeError):
                local_fields = {}
            if isinstance(local_fields, dict) and local_fields.get("image_path"):
                local_image = self.db.resolve_asset_path(str(local_fields["image_path"]))
                row["linked_image_path"] = str(local_image) if local_image.exists() else ""
        if row.get("linked_object_type") == "world" and row.get("linked_object_id") and self.db:
            linked = self.db.get_world_object(int(row["linked_object_id"]))
            if linked and linked.get("image_path"):
                image_path = self.db.resolve_asset_path(linked["image_path"])
                row["linked_image_path"] = str(image_path) if image_path.exists() else ""
            else:
                row["linked_image_path"] = ""
        item = BoardCardItem(
            row, self._save_item, self._delete_item,
            on_moved=self._refresh_connections,
            on_open_page=self.page_open_requested.emit,
            on_choose_world_object=self._choose_world_object_for_card,
            on_edit_field=self._edit_board_card_field,
            on_open_world_object=self.world_object_open_requested.emit,
            on_create_story_node=self.create_story_successor,
            on_auto_layout=lambda _item: self.auto_layout_story(),
            on_create_choice_branches=self.create_choice_branches,
        )
        self.scene.addItem(item)
        self._items[item.card_id] = item

    def _add_connection(self, row: dict) -> None:
        source = self._items.get(int(row["source_card_id"]))
        target = self._items.get(int(row["target_card_id"]))
        if not source or not target:
            return
        item = BoardConnectionItem(
            source, target, self._delete_connection,
            row.get("source_anchor", "right"), row.get("target_anchor", "left"),
            connection_id=int(row["id"]), on_edit=self._edit_connection,
            connection_type=row.get("connection_type", "next"),
            label=row.get("label", ""),
        )
        self.scene.addItem(item)
        self._connections[int(row["id"])] = item
        self._refresh_connections()

    def add_card(self) -> None:
        if not self.db or not self.board_id:
            return
        center = self.view.mapToScene(self.view.viewport().rect().center())
        self.add_card_at(center)

    def add_card_at(self, scene_position: QPointF) -> None:
        if not self.db or not self.board_id:
            return
        card_id = self.db.create_board_card(
            self.board_id, "Новая карточка", "note",
            scene_position.x() - BoardCardItem.WIDTH / 2,
            scene_position.y() - BoardCardItem.HEIGHT / 2,
        )
        row = next((r for r in self.db.list_board_cards(self.board_id) if r["id"] == card_id), None)
        if row:
            self._add_item(row)
            item = self._items[card_id]
            item.setSelected(True)
            self.view.ensureVisible(item)

    def add_story_node_at(self, node_type: str, scene_position: QPointF) -> int | None:
        """Create a persistent narrative node at a scene coordinate."""
        if not self.db or not self.board_id:
            self.status_message.emit("Сначала создайте или откройте проект.")
            return None
        key = str(node_type or "").strip()
        metadata = STORY_NODE_TYPES.get(key)
        if not metadata:
            self.status_message.emit("Неизвестный тип сюжетного узла.")
            return None
        count = sum(
            1 for row in self.db.list_board_cards(self.board_id)
            if str(row.get("card_type") or "") == key
        )
        title = f"{metadata['title']} {count + 1}"
        card_id = self.db.create_board_card(
            self.board_id, title, key,
            float(scene_position.x()) - BoardCardItem.WIDTH / 2,
            float(scene_position.y()) - BoardCardItem.HEIGHT / 2,
        )
        self.db.update_board_card(
            card_id,
            color=metadata["color"],
            extra_json=json.dumps(initial_story_fields(key), ensure_ascii=False, separators=(",", ":")),
        )
        row = next((r for r in self.db.list_board_cards(self.board_id) if int(r["id"]) == card_id), None)
        if row:
            self._add_item(row)
            item = self._items[card_id]
            item.setSelected(True)
            self.view.ensureVisible(item)
            self.status_message.emit(f"Создан сюжетный узел «{metadata['title']}».")
            return card_id
        return None

    def create_story_successor(
        self, source_item: BoardCardItem, node_type: str, edge_type: str | None = None,
    ) -> None:
        """Create a next narrative node and connect it to its parent node."""
        if not source_item or source_item.card_id not in self._items:
            return
        existing = self.db.list_board_connections(self.board_id) if self.db and self.board_id else []
        source_row = {
            "id": source_item.card_id,
            "card_type": source_item._storage_type(source_item.card_type),
        }
        resolved_edge = edge_type or infer_connection_type(source_row, existing)
        label = ""
        if resolved_edge == "choice":
            outgoing = [row for row in existing if int(row.get("source_card_id") or 0) == source_item.card_id]
            default_label = f"Вариант {len(outgoing) + 1}"
            label, ok = FramelessTextDialog.get_text(
                self.view, "Вариант выбора", "Подпись, которую увидит игрок:",
                text=default_label,
            )
            if not ok:
                return
            label = label.strip() or default_label
        elif resolved_edge == "true":
            label = "Да"
        elif resolved_edge == "false":
            label = "Нет"

        x = source_item.pos().x() + source_item.rect().width() + 150
        y = source_item.pos().y()
        if resolved_edge == "true":
            y -= 150
        elif resolved_edge == "false":
            y += 150
        node_id = self.add_story_node_at(str(node_type), QPointF(x + BoardCardItem.WIDTH / 2, y + BoardCardItem.HEIGHT / 2))
        if node_id:
            self.create_connection(source_item.card_id, node_id, "right", "left", resolved_edge, label)

    def create_dialogue_from_script(self, scene_position: QPointF) -> None:
        """Build a dialogue container and a linked sequence of utterance nodes."""
        if not self.db or not self.board_id:
            self.status_message.emit("Сначала откройте проект.")
            return
        dialog = DialogueBatchDialog(self.view)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        values = dialog.values()
        utterances = values.get("utterances") or []
        if not utterances:
            self.status_message.emit("В сценарии не найдено реплик.")
            return

        self.scene.clearSelection()
        dialogue_id = self.add_story_node_at("dialogue", scene_position)
        if not dialogue_id:
            return
        dialogue_item = self._items[dialogue_id]
        dialogue_item.title = values.get("title") or "Новый диалог"
        if values.get("purpose"):
            dialogue_item.extra_fields["dialogue_purpose"] = values["purpose"]
        dialogue_item.extra_fields["short_description"] = f"Реплик в цепочке: {len(utterances)}"
        self._save_item(dialogue_item)
        previous_id = dialogue_id
        first_line_id = None
        spacing_x = BoardCardItem.WIDTH + 110.0
        for index, utterance in enumerate(utterances, start=1):
            center = QPointF(
                scene_position.x() + spacing_x * index,
                scene_position.y(),
            )
            line_id = self.add_story_node_at("line", center)
            if not line_id:
                continue
            line_item = self._items[line_id]
            line_item.title = f"Реплика {index}"
            line_item.extra_fields.update({
                "speaker": str(utterance.get("speaker") or ""),
                "dialogue_text": str(utterance.get("dialogue_text") or ""),
                "stage_direction": str(utterance.get("stage_direction") or ""),
            })
            self._save_item(line_item)
            self.create_connection(previous_id, line_id, "right", "left", "next", "")
            previous_id = line_id
            if first_line_id is None:
                first_line_id = line_id

        self.scene.clearSelection()
        final_item = self._items.get(previous_id)
        if final_item:
            final_item.setSelected(True)
            self.view.ensureVisible(final_item)
        self.status_message.emit(
            f"Создан диалог «{dialogue_item.title}»: {len(utterances)} реплик связаны в последовательность."
        )

    def create_choice_branches(
        self, source_item: BoardCardItem, branch_node_type: str = "scene",
    ) -> None:
        """Create one scene or dialogue branch for every declared player choice."""
        if not self.db or not self.board_id or not source_item:
            return
        branch_node_type = "dialogue" if str(branch_node_type) == "dialogue" else "scene"
        options = normalize_choice_options(source_item.extra_fields.get("choice_options") or [])
        if len(options) < 2:
            self._edit_board_card_field(source_item, "choice_options")
            options = normalize_choice_options(source_item.extra_fields.get("choice_options") or [])
        if len(options) < 2:
            self.status_message.emit("Для создания веток добавьте минимум два разных варианта выбора.")
            return

        existing = self.db.list_board_connections(self.board_id)
        outgoing = [edge for edge in existing if int(edge.get("source_card_id") or 0) == source_item.card_id]
        missing_options = missing_choice_options(options, outgoing)
        if not missing_options:
            self.status_message.emit("Все варианты уже имеют отдельные сюжетные ветки.")
            return

        source_center_y = source_item.pos().y() + source_item.rect().height() / 2
        branch_row_gap = BoardCardItem.HEIGHT + 34.0
        first_y = source_center_y - ((len(missing_options) - 1) * branch_row_gap) / 2
        x = source_item.pos().x() + source_item.rect().width() + 170.0
        node_title = "сцен" if branch_node_type == "scene" else "диалогов"
        for index, option in enumerate(missing_options):
            center = QPointF(x + BoardCardItem.WIDTH / 2, first_y + index * branch_row_gap)
            node_id = self.add_story_node_at(branch_node_type, center)
            if not node_id:
                continue
            branch_item = self._items[node_id]
            branch_item.title = option[:48] or f"Ветка {index + 1}"
            if branch_node_type == "scene":
                branch_item.extra_fields["scene_summary"] = f"Сцена после выбора игрока: {option}"
                branch_item.extra_fields["scene_goal"] = "Показать последствия выбранного варианта"
            else:
                branch_item.extra_fields["dialogue_purpose"] = f"Диалоговая ветка после выбора: {option}"
                branch_item.extra_fields["short_description"] = "Развить выбранный игроком вариант; добавьте реплики и дальнейшие решения."
            self._save_item(branch_item)
            self.create_connection(source_item.card_id, node_id, "right", "left", "choice", option)

        self.scene.clearSelection()
        source_item.setSelected(True)
        self.view.ensureVisible(source_item)
        self.status_message.emit(
            f"Создано {len(missing_options)} {node_title} по вариантам выбора."
        )

    def open_story_variables(self) -> None:
        if not self.db or not self.board_id:
            self.status_message.emit("Сначала откройте проект.")
            return
        dialog = StoryVariablesDialog(self, self.db, self.board_id)
        dialog.exec()

    def show_story_validation(self) -> None:
        if not self.db or not self.board_id:
            self.status_message.emit("Сначала откройте проект.")
            return
        findings = validate_story_flow(
            self.db.list_board_cards(self.board_id),
            self.db.list_board_connections(self.board_id),
            self.db.list_story_variables(self.board_id),
        )
        StoryFlowReportDialog(self, findings).exec()

    def auto_layout_story(self) -> None:
        """Arrange narrative nodes left-to-right without moving ordinary notes."""
        if not self.db or not self.board_id:
            return
        cards = self.db.list_board_cards(self.board_id)
        connections = self.db.list_board_connections(self.board_id)
        positions = calculate_flow_layout(cards, connections, start_x=120, start_y=120)
        if not positions:
            self.status_message.emit("На доске пока нет сюжетных узлов.")
            return
        for card_id, center in positions.items():
            item = self._items.get(card_id)
            if not item:
                continue
            item.setPos(
                center[0] - item.rect().width() / 2,
                center[1] - item.rect().height() / 2,
            )
            self._save_item(item)
        self._refresh_connections()
        self.status_message.emit(f"Авторасположение выполнено: {len(positions)} сюжетных узлов.")

    def add_page_card(self, page_id: int, scene_position: QPointF) -> None:
        if not self.db or not self.board_id:
            return
        page = self.db.get_page(page_id)
        if not page or page["node_type"] != "page":
            return
        plain_document = QTextDocument()
        plain_document.setHtml(page.get("content", ""))
        preview = plain_document.toPlainText().strip().replace("\n", " ")[:220]
        card_id = self.db.create_board_card(
            self.board_id, page["title"], "page",
            scene_position.x() - BoardCardItem.WIDTH / 2,
            scene_position.y() - BoardCardItem.HEIGHT / 2,
        )
        self.db.update_board_card(
            card_id, content=preview, linked_object_type="page", linked_object_id=page_id,
        )
        row = next((r for r in self.db.list_board_cards(self.board_id) if r["id"] == card_id), None)
        if row:
            self._add_item(row)
            self.status_message.emit(f"На доску добавлена связанная страница: {page['title']}")

    def add_world_object_card(self, object_id: int, scene_position: QPointF) -> None:
        """Create a board card linked to the dragged World object."""
        if not self.db or not self.board_id:
            self.status_message.emit("Сначала создайте или откройте проект.")
            return
        world_row = self.db.get_world_object(int(object_id))
        if not world_row:
            self.status_message.emit("Объект больше не существует в «Мире».")
            return

        category = next(
            (row for row in self.db.list_categories()
             if int(row["id"]) == int(world_row.get("category_id") or 0)),
            None,
        )
        category_name = str(category.get("name") or "") if category else ""
        normalized_category = category_name.strip().casefold()
        category_to_card_type = {
            "персонажи": "character", "персонаж": "character",
            "локации": "location", "локация": "location",
            "события": "event", "событие": "event",
            "предметы": "item", "предмет": "item",
            "организации": "organization", "организация": "organization",
            "крафты": "craft", "крафт": "craft",
        }
        card_type = category_to_card_type.get(normalized_category, "note")
        title = str(world_row.get("name") or "Объект без названия")
        short_description = str(world_row.get("short_description") or "")
        description = str(world_row.get("description") or "")
        try:
            extra_fields = json.loads(world_row.get("extra_json") or "{}")
            if not isinstance(extra_fields, dict):
                extra_fields = {}
        except (TypeError, json.JSONDecodeError):
            extra_fields = {}
        extra_fields.setdefault("short_description", short_description)
        extra_fields.setdefault("description", description)
        if category_name:
            extra_fields.setdefault("world_category", category_name)

        card_id = self.db.create_board_card(
            self.board_id, title, card_type,
            scene_position.x() - BoardCardItem.WIDTH / 2,
            scene_position.y() - BoardCardItem.HEIGHT / 2,
        )
        self.db.update_board_card(
            card_id,
            content=short_description or description,
            linked_object_type="world",
            linked_object_id=int(object_id),
            extra_json=json.dumps(extra_fields, ensure_ascii=False, separators=(",", ":")),
        )
        row = next((item for item in self.db.list_board_cards(self.board_id)
                    if int(item["id"]) == card_id), None)
        if row:
            self._add_item(row)
            self._items[card_id].setSelected(True)
            self.view.ensureVisible(self._items[card_id])
        self.status_message.emit(f"На доску добавлен связанный объект: {title}")

    def _choose_world_object_for_card(self, item: BoardCardItem) -> None:
        if not self.db:
            return
        category_candidates = {
            "Персонаж": ("персонажи", "персонаж"),
            "Локация": ("локации", "локация"),
            "Предмет": ("предметы", "предмет"),
            "Организация": ("организации", "организация"),
            "Крафт": ("крафты", "крафт"),
            "Событие": ("события", "событие"),
        }.get(item.card_type, ())
        if not category_candidates:
            return
        category = next(
            (row for row in self.db.list_categories()
             if row["name"].strip().casefold() in category_candidates),
            None,
        )
        if not category:
            self.status_message.emit(f"В «Мире» нет категории для типа «{item.card_type}».")
            return
        rows = self.db.list_world_objects(int(category["id"]))
        if not rows:
            self.status_message.emit(f"В категории «{category['name']}» пока нет объектов для привязки.")
            return
        dialog = WorldObjectPickerDialog(self, self.db, category["name"], rows)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        selected = dialog.selected_object()
        if not selected:
            return
        item.linked_object_type = "world"
        item.linked_object_id = int(selected["id"])
        # The semantic card represents this World entity, so its header should
        # mirror the selected entity name rather than retain "Новая карточка".
        item.title = str(selected.get("name") or item.title)
        stored_image = selected.get("image_path") or ""
        resolved_image = self.db.resolve_asset_path(stored_image) if stored_image else None
        item.linked_image_path = str(resolved_image) if resolved_image and resolved_image.exists() else ""
        item.extra_fields["short_description"] = selected.get("short_description", "") or ""
        item.extra_fields["description"] = selected.get("description", "") or ""
        try:
            world_extra = json.loads(selected.get("extra_json") or "{}")
            if isinstance(world_extra, dict):
                # Linked World fields are the source of truth; preserve board-only notes.
                board_only = {k: v for k, v in item.extra_fields.items()
                              if k in {"board_note", "board_caption", "local_notes"}}
                item.extra_fields.update(world_extra)
                item.extra_fields.update(board_only)
        except (TypeError, json.JSONDecodeError):
            pass
        if not item.content.strip():
            item.content = selected.get("short_description", "") or ""
        item.update()
        self._save_item(item)

    def _edit_board_card_field(self, item: BoardCardItem, field_key: str) -> None:
        """Edit the exact visible Atlas field; linked World metadata stays synchronized."""
        if not self.db:
            return
        if field_key == "open_page":
            if item.linked_object_type == "page" and item.linked_object_id:
                self.page_open_requested.emit(int(item.linked_object_id))
            return

        linked = None
        linked_extra: dict = {}
        if item.linked_object_type == "world" and item.linked_object_id:
            linked = self.db.get_world_object(int(item.linked_object_id))
            if linked:
                try:
                    parsed = json.loads(linked.get("extra_json") or "{}")
                    if isinstance(parsed, dict):
                        linked_extra = parsed
                except (TypeError, json.JSONDecodeError):
                    linked_extra = {}
                # Mirror World values into the card before displaying the dialog.
                item.extra_fields.update(linked_extra)

        def persist_extra(key: str, value) -> None:
            item.extra_fields[key] = value
            if linked:
                merged = dict(linked_extra)
                merged[key] = value
                self.db.update_world_object(
                    int(item.linked_object_id),
                    extra_json=json.dumps(merged, ensure_ascii=False, separators=(",", ":")),
                )
                linked_extra[key] = value

        if field_key == "name":
            current = linked.get("name", "") if linked else item.title
            value, ok = FramelessTextDialog.get_text(
                self.view, "Название", "Имя / название:", text=str(current or ""),
            )
            if not ok or not value.strip():
                return
            value = value.strip()
            if linked:
                self.db.update_world_object(int(item.linked_object_id), name=value)
            item.title = value

        elif field_key == "image_path":
            path, _ = StudioFileDialog.get_open_file_name(
                self.view, "Выбрать изображение", "",
                "Изображения (*.png *.jpg *.jpeg *.webp *.bmp)",
            )
            if not path:
                return
            try:
                stored_path = self.db.add_asset(path)
            except Exception as exc:
                StudioMessageDialog.warning(self.view, "Не удалось добавить изображение", str(exc))
                return
            if linked:
                self.db.update_world_object(int(item.linked_object_id), image_path=stored_path)
            else:
                item.extra_fields["image_path"] = stored_path
            resolved = self.db.resolve_asset_path(stored_path)
            item.linked_image_path = str(resolved) if resolved.exists() else ""

        elif field_key in {"short_description", "description"}:
            current = (linked or {}).get(field_key, item.extra_fields.get(field_key, ""))
            if field_key == "description" and not current:
                current = item.content
            label = "Краткое описание:" if field_key == "short_description" else "Подробное описание:"
            value, ok = FramelessTextDialog.get_multiline_text(
                self.view, "Заполнить поле карточки", label, text=str(current or ""),
            )
            if not ok:
                return
            if linked:
                self.db.update_world_object(int(item.linked_object_id), **{field_key: value})
            else:
                item.extra_fields[field_key] = value
            if field_key == "description":
                item.content = value

        elif field_key in {"ingredient_1", "ingredient_2", "ingredient_3", "result"}:
            category = next((row for row in self.db.list_categories()
                             if row["name"].strip().casefold() == "предметы"), None)
            if not category:
                StudioMessageDialog.information(self.view, "Предметы не найдены",
                    "Сначала создайте категорию «Предметы» в окне «Мир».")
                return
            rows = self.db.list_world_objects(int(category["id"]))
            if not rows:
                StudioMessageDialog.information(self.view, "Нет предметов",
                    "Добавьте предметы в категорию «Предметы», чтобы выбирать их в рецепте.")
                return
            dialog = WorldObjectPickerDialog(self.view, self.db, "Предметы", rows)
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            selected = dialog.selected_object()
            if not selected:
                return
            if field_key == "result":
                persist_extra("result_object_id", int(selected["id"]))
                persist_extra("result_name", str(selected.get("name") or "Предмет"))
            else:
                index = int(field_key.rsplit("_", 1)[1]) - 1
                ingredients = item.extra_fields.get("ingredients") or []
                if isinstance(ingredients, str):
                    ingredients = [part.strip() for part in ingredients.split(",") if part.strip()]
                ingredients = list(ingredients) if isinstance(ingredients, (list, tuple)) else []
                while len(ingredients) <= index:
                    ingredients.append("")
                old_value = ingredients[index]
                old_quantity = 1
                if isinstance(old_value, dict):
                    old_quantity = int(old_value.get("quantity", 1) or 1)
                quantity, ok = FramelessTextDialog.get_text(
                    self.view, "Количество ингредиента", "Количество:", text=str(old_quantity),
                )
                if not ok:
                    return
                try:
                    amount = max(1, int(quantity.strip()))
                except (TypeError, ValueError):
                    StudioMessageDialog.warning(self.view, "Некорректное количество", "Введите целое число больше нуля.")
                    return
                ingredients[index] = {
                    "object_id": int(selected["id"]),
                    "name": str(selected.get("name") or "Предмет"),
                    "quantity": amount,
                }
                persist_extra("ingredients", ingredients)

        else:
            labels = {
                "role": ("Роль персонажа", "Роль / занятие:", False),
                "status": ("Статус персонажа", "Статус:", False),
                "region": ("Регион локации", "Регион / район:", False),
                "related_event": ("Связанное событие", "Событие:", False),
                "date": ("Дата события", "Дата / период:", False),
                "place": ("Место события", "Место:", False),
                "rarity": ("Редкость предмета", "Редкость / качество:", False),
                "item_class": ("Класс предмета", "Класс:", False),
                "organization_type": ("Тип организации", "Тип организации:", False),
                "territory": ("Территория организации", "Территория / влияние:", False),
                "leadership": ("Руководство", "Руководство:", False),
                "departments": ("Отделы", "Отделы:", False),
                "groups": ("Группы", "Группы:", False),
                "requirements": ("Условия крафта", "Условия / требования:", True),
                # Narrative flow fields (stored per board node in extra_json).
                "scene_summary": ("Сцена", "Что происходит в этой сцене:", True),
                "scene_goal": ("Цель сцены", "Что должно измениться к концу сцены:", True),
                "dialogue_purpose": ("Задача диалога", "Цель, конфликт и результат разговора:", True),
                "speaker": ("Говорящий", "Имя персонажа:", False),
                "dialogue_text": ("Текст реплики", "Что говорит персонаж:", True),
                "stage_direction": ("Ремарка", "Интонация, жест или действие:", True),
                "menu_text": ("Текст варианта", "Короткая подпись для игрового меню:", True),
                "choice_prompt": ("Выбор игрока", "Как сформулирован вопрос / ситуация выбора:", True),
                "choice_options": ("Варианты ответа", "Каждый вариант — с новой строки:", True),
                "condition_expression": ("Условие", "Логическое выражение, например: has_key == true:", True),
                "condition_note": ("Пояснение условия", "Когда и почему проверяется условие:", True),
                "instruction_expression": ("Действие", "Что изменить, например: gold += 10:", True),
                "instruction_note": ("Пояснение действия", "Зачем выполняется это действие:", True),
                "jump_target": ("Цель перехода", "Название узла, к которому должен вести переход:", False),
                "jump_note": ("Пояснение перехода", "Зачем сюжет возвращается или перескакивает:", True),
                "hub_description": ("Хаб", "Описание общей точки возврата / меню диалога:", True),
                "ending_result": ("Финал истории", "Как заканчивается история и к чему приводят решения игрока:", True),
            }
            spec = labels.get(field_key)
            if not spec:
                return
            title, prompt, multiline = spec
            current = item.extra_fields.get(field_key, "")
            if field_key == "related_event":
                event_category = next((row for row in self.db.list_categories()
                    if row["name"].strip().casefold() in {"события", "событие", "события проекта"}), None)
                if event_category:
                    event_rows = self.db.list_world_objects(int(event_category["id"]))
                    if event_rows:
                        picker = WorldObjectPickerDialog(self.view, self.db, event_category["name"], event_rows)
                        if picker.exec() != QDialog.DialogCode.Accepted:
                            return
                        event_row = picker.selected_object()
                        if event_row:
                            persist_extra("related_event", {
                                "object_id": int(event_row["id"]),
                                "name": str(event_row.get("name") or "Событие"),
                            })
                            item.update()
                            self._save_item(item)
                            self.status_message.emit("Связанное событие добавлено.")
                            return
                if isinstance(current, dict):
                    current = current.get("name", "")
            if multiline:
                value, ok = FramelessTextDialog.get_multiline_text(
                    self.view, title, prompt, text=str(current or ""),
                )
            else:
                value, ok = FramelessTextDialog.get_text(
                    self.view, title, prompt, text=str(current or ""),
                )
            if not ok:
                return
            if field_key == "choice_options":
                parsed_options = [line.strip() for line in value.splitlines() if line.strip()]
                if len(parsed_options) < 2:
                    StudioMessageDialog.warning(
                        self.view, "Нужно минимум два варианта",
                        "Добавьте хотя бы два варианта, каждый с новой строки.",
                    )
                    return
                persist_extra(field_key, parsed_options)
            else:
                persist_extra(field_key, value.strip())

        if linked:
            refreshed = self.db.get_world_object(int(item.linked_object_id)) or linked
            item.title = str(refreshed.get("name") or item.title)
            item.extra_fields["short_description"] = refreshed.get("short_description", "") or ""
            item.extra_fields["description"] = refreshed.get("description", "") or ""
            try:
                world_extra = json.loads(refreshed.get("extra_json") or "{}")
                if isinstance(world_extra, dict):
                    item.extra_fields.update(world_extra)
            except (TypeError, json.JSONDecodeError):
                pass
            stored_image = refreshed.get("image_path", "") or ""
            resolved = self.db.resolve_asset_path(stored_image) if stored_image else None
            item.linked_image_path = str(resolved) if resolved and resolved.exists() else ""
        item.update()
        self._save_item(item)
        self.status_message.emit(f"Поле карточки «{item.title}» обновлено.")

    def refresh_linked_world_objects(self) -> None:
        """Refresh all World-linked fields and images on board cards."""
        if not self.db:
            return
        for item in self._items.values():
            if item.linked_object_type != "world" or not item.linked_object_id:
                continue
            linked = self.db.get_world_object(int(item.linked_object_id))
            if not linked:
                continue
            item.title = str(linked.get("name") or item.title)
            item.extra_fields["short_description"] = linked.get("short_description", "") or ""
            item.extra_fields["description"] = linked.get("description", "") or ""
            try:
                world_extra = json.loads(linked.get("extra_json") or "{}")
                if isinstance(world_extra, dict):
                    item.extra_fields.update(world_extra)
            except (TypeError, json.JSONDecodeError):
                pass
            stored = linked.get("image_path", "") or ""
            resolved = self.db.resolve_asset_path(stored) if stored else None
            item.linked_image_path = str(resolved) if resolved and resolved.exists() else ""
            item.update()
            self._save_item(item)

    def create_connection(
        self, source_card_id: int, target_card_id: int,
        source_anchor: str = "right", target_anchor: str = "left",
        connection_type: str | None = None, label: str | None = None,
    ) -> None:
        if not self.db or not self.board_id or source_card_id == target_card_id:
            return
        if not self._items.get(source_card_id) or not self._items.get(target_card_id):
            return
        for row in self.db.list_board_connections(self.board_id):
            if (
                int(row["source_card_id"]) == source_card_id
                and int(row["target_card_id"]) == target_card_id
                and row.get("source_anchor", "right") == source_anchor
                and row.get("target_anchor", "left") == target_anchor
            ):
                self.status_message.emit("Такая стрелка уже существует.")
                return
        source_item = self._items[source_card_id]
        existing = self.db.list_board_connections(self.board_id)
        edge_type = connection_type or infer_connection_type(
            {"id": source_card_id, "card_type": source_item._storage_type(source_item.card_type)},
            existing,
        )
        edge_label = str(label or "")
        if label is None:
            if edge_type == "true":
                edge_label = "Да"
            elif edge_type == "false":
                edge_label = "Нет"
            elif edge_type == "choice":
                options = source_item.extra_fields.get("choice_options") or []
                if isinstance(options, str):
                    options = [part.strip() for part in options.splitlines() if part.strip()]
                used_labels = {
                    str(edge.get("label") or "").strip().casefold()
                    for edge in existing if int(edge.get("source_card_id") or 0) == source_card_id
                }
                next_option = next((str(option).strip() for option in options
                                    if str(option).strip() and str(option).strip().casefold() not in used_labels), None)
                count = sum(1 for edge in existing if int(edge.get("source_card_id") or 0) == source_card_id)
                edge_label = next_option or f"Вариант {count + 1}"
        connection_id = self.db.create_board_connection(
            self.board_id, source_card_id, target_card_id, edge_type, edge_label,
            source_anchor, target_anchor,
        )
        row = next((r for r in self.db.list_board_connections(self.board_id) if r["id"] == connection_id), None)
        if row:
            self._add_connection(row)
            if source_item.card_type == "Переход":
                target_title = self._items[target_card_id].title
                source_item.extra_fields["jump_target"] = target_title
                self._save_item(source_item)
            self.status_message.emit("Карточки соединены.")

    def _edit_connection(self, item: BoardConnectionItem, **fields) -> None:
        if not self.db or item.connection_id not in self._connections:
            return
        allowed = {key: value for key, value in fields.items() if key in {"connection_type", "label"}}
        if not allowed:
            return
        self.db.update_board_connection(item.connection_id, **allowed)
        if "connection_type" in allowed:
            item.connection_type = str(allowed["connection_type"])
        if "label" in allowed:
            item.label = str(allowed["label"] or "")
        item.update()

    def _refresh_connections(self, _item=None) -> None:
        for connection in self._connections.values():
            connection.update_path()

    def _save_item(self, item: BoardCardItem) -> None:
        if not self.db:
            return
        self.db.update_board_card(
            item.card_id, title=item.title, content=item.content,
            card_type=item._storage_type(item.card_type), color=item.color,
            x=item.pos().x(), y=item.pos().y(),
            width=item.rect().width(), height=item.rect().height(),
            linked_object_type=item.linked_object_type, linked_object_id=item.linked_object_id,
            extra_json=json.dumps(item.extra_fields, ensure_ascii=False, separators=(",", ":")),
        )
        self._refresh_connections()

    def _delete_item(self, item: BoardCardItem) -> None:
        # A card can be deleted while an unfinished connection drag is active.
        # Always cancel that temporary path before removing scene items.
        self.view.cancel_connection_drag()
        item._header_click_timer.stop()
        editor = getattr(item, "_editor_dialog", None)
        if editor is not None:
            try:
                editor.close()  # flushes the last debounced edits first
            except RuntimeError:
                pass
        if self.db:
            self.db.delete_board_card(item.card_id)
        for connection_id, connection in list(self._connections.items()):
            if connection.source is item or connection.target is item:
                self.scene.removeItem(connection)
                self._connections.pop(connection_id, None)
        self.scene.removeItem(item)
        self._items.pop(item.card_id, None)
        self.scene.update()
        self.view.viewport().update()

    def _delete_connection(self, item: BoardConnectionItem) -> None:
        if not self.db:
            return
        for connection_id, current in list(self._connections.items()):
            if current is item:
                self.db.delete_board_connection(connection_id)
                self._connections.pop(connection_id, None)
                break
        self.scene.removeItem(item)
        self._refresh_connections()

    def zoom(self, direction: int) -> None:
        factor = 1.15 if direction > 0 else 1 / 1.15
        self.view.scale(factor, factor)

    def reset_zoom(self) -> None:
        self.view.resetTransform()

