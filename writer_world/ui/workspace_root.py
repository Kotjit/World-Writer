from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..theme import current_accent_color
from .workspace import BoardWidget, EditorTabs, ObjectEditor
from .map_workspace import MapWorkspace


class WorkspaceRoot(QWidget):
    """Central editor/board workspace; tool windows are managed by the main window."""

    mode_changed = Signal(str)
    status_message = Signal(str)
    object_saved = Signal()
    formatting_state_changed = Signal(bool, bool, bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.db = None
        self.mode = "editor"
        self._object_windows: dict[int, ObjectEditor] = {}

        self.editor_button = QPushButton("Редактор")
        self.board_button = QPushButton("Доска")
        self.map_button = QPushButton("Карта")
        self.mode_button_group = QButtonGroup(self)
        self.mode_button_group.setExclusive(True)
        for button in (self.editor_button, self.board_button, self.map_button):
            button.setObjectName("workspaceModeButton")
            button.setCheckable(True)
            button.setAutoDefault(False)
            self.mode_button_group.addButton(button)
        self.editor_button.setChecked(True)
        self.editor_button.clicked.connect(lambda: self.set_mode("editor"))
        self.board_button.clicked.connect(lambda: self.set_mode("board"))
        self.map_button.clicked.connect(lambda: self.set_mode("map"))

        mode_row = QHBoxLayout()
        mode_row.setContentsMargins(10, 7, 10, 5)
        mode_row.setSpacing(6)
        mode_row.addWidget(self.editor_button)
        mode_row.addWidget(self.board_button)
        mode_row.addWidget(self.map_button)
        mode_row.addStretch(1)
        self.mode_hint = QLabel("Выберите страницу слева или создайте новую.")
        self.mode_hint.setObjectName("muted")
        mode_row.addWidget(self.mode_hint)

        self.editor_tabs = EditorTabs()
        self.board = BoardWidget()
        self.map_workspace = MapWorkspace()
        self.editor_tabs.page_open_requested.connect(self.open_page)
        self.editor_tabs.world_object_open_requested.connect(self.open_object)
        self.editor_tabs.formatting_state_changed.connect(self.formatting_state_changed.emit)
        self.board.page_open_requested.connect(self.open_page)
        self.board.world_object_open_requested.connect(self.open_object)
        self.board.status_message.connect(self.status_message.emit)
        self.map_workspace.status_message.connect(self.status_message.emit)

        self.stack = QStackedWidget()
        self.stack.setObjectName("workspaceModeStack")
        self.stack.addWidget(self.editor_tabs)
        self.stack.addWidget(self.board)
        # Keep the requested workspace order: Editor → Board → Map.
        self.stack.addWidget(self.map_workspace)

        self._tool_palette = None
        self._tool_position: str | None = None
        self.tools_top_host, self._tools_top_hint = self._create_tool_host(
            "Перетащите сюда: над редактором", "top"
        )
        self.tools_bottom_host, self._tools_bottom_hint = self._create_tool_host(
            "Перетащите сюда: под редактором", "bottom"
        )
        self.tools_left_host, self._tools_left_hint = self._create_tool_host(
            "◀", "left"
        )
        self.tools_right_host, self._tools_right_hint = self._create_tool_host(
            "▶", "right"
        )
        self._tool_hosts = {
            "top": self.tools_top_host,
            "bottom": self.tools_bottom_host,
            "left": self.tools_left_host,
            "right": self.tools_right_host,
        }
        self._tool_hints = {
            "top": self._tools_top_hint,
            "bottom": self._tools_bottom_hint,
            "left": self._tools_left_hint,
            "right": self._tools_right_hint,
        }

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addLayout(mode_row)
        layout.addWidget(self.tools_top_host)

        center_row = QHBoxLayout()
        center_row.setContentsMargins(0, 0, 0, 0)
        center_row.setSpacing(0)
        center_row.addWidget(self.tools_left_host)
        center_row.addWidget(self.stack, 1)
        center_row.addWidget(self.tools_right_host)
        layout.addLayout(center_row, 1)
        layout.addWidget(self.tools_bottom_host)

    def refresh_theme(self) -> None:
        """Refresh canvases and every open WebEngine document after theme changes."""
        self.board.refresh_theme()
        self.map_workspace.refresh_theme()
        self.editor_tabs.refresh_theme()
        self.update()

    def _create_tool_host(self, hint_text: str, position: str) -> tuple[QFrame, QLabel]:
        host = QFrame(self)
        host.setObjectName(f"toolDockHost_{position}")
        host.setFrameShape(QFrame.Shape.NoFrame)
        host.setLineWidth(0)
        host.setMidLineWidth(0)
        if position in ("left", "right"):
            host.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
            host.setMinimumWidth(0)
            host.setMaximumWidth(0)
            host_layout = QVBoxLayout(host)
            host_layout.setContentsMargins(2, 3, 2, 3)
            host_layout.setSpacing(0)
        else:
            host.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            host.setMinimumHeight(0)
            host.setMaximumHeight(0)
            host_layout = QHBoxLayout(host)
            host_layout.setContentsMargins(0, 0, 0, 0)
            host_layout.setSpacing(0)

        hint = QLabel(hint_text, host)
        hint.setObjectName("toolDockHint")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if position in ("left", "right"):
            hint.setToolTip("Закрепить панель инструментов сбоку от редактора")
        host_layout.addWidget(hint)
        host.hide()
        return host, hint

    def _tool_host(self, position: str) -> QFrame:
        return self._tool_hosts[position]

    def _tool_hint(self, position: str) -> QLabel:
        return self._tool_hints[position]

    def _host_contains_palette(self, host: QFrame) -> bool:
        return bool(self._tool_palette and self._tool_palette.parentWidget() is host)

    def _reset_host_geometry(self, position: str, host: QFrame) -> None:
        if position in ("left", "right"):
            host.setMinimumWidth(0)
            host.setMaximumWidth(0)
            host.setMinimumHeight(0)
            host.setMaximumHeight(16777215)
        else:
            host.setMinimumHeight(0)
            host.setMaximumHeight(0)
            host.setMinimumWidth(0)
            host.setMaximumWidth(16777215)

    def _hide_empty_tool_host(self, position: str) -> None:
        host = self._tool_host(position)
        if self._host_contains_palette(host):
            return
        self._tool_hint(position).show()
        host.setStyleSheet("")
        self._reset_host_geometry(position, host)
        host.hide()

    def attach_tool_palette(self, palette: QWidget, position: str = "top") -> None:
        """Dock the palette directly around the editor: top, bottom, left or right."""
        if position not in ("top", "bottom", "left", "right"):
            position = "top"
        old_parent = palette.parentWidget()
        if old_parent in self._tool_hosts.values():
            old_parent.layout().removeWidget(palette)
        palette.hide()
        host = self._tool_host(position)
        palette.setParent(host, Qt.WindowType.Widget)
        palette.set_docked(True, position)
        hint = self._tool_hint(position)
        hint.hide()
        host.layout().addWidget(palette)
        host.setStyleSheet("")
        if position in ("left", "right"):
            host.setMinimumWidth(54)
            host.setMaximumWidth(62)
            host.setMinimumHeight(0)
            host.setMaximumHeight(16777215)
        else:
            host.setMinimumHeight(36)
            host.setMaximumHeight(36)
            host.setMinimumWidth(0)
            host.setMaximumWidth(16777215)
        host.show()
        self._tool_palette = palette
        self._tool_position = position
        palette.show()
        other_positions = [p for p in self._tool_hosts if p != position]
        for other_position in other_positions:
            self._hide_empty_tool_host(other_position)

    def detach_tool_palette(self, palette: QWidget) -> None:
        """Detach the palette into a small floating utility panel."""
        old_parent = palette.parentWidget()
        global_origin = palette.mapToGlobal(QPoint(0, 0))
        if old_parent in self._tool_hosts.values():
            old_parent.layout().removeWidget(palette)
        palette.hide()
        palette.setParent(
            None,
            Qt.WindowType.Tool,
        )
        palette.set_docked(False, "top")
        for position in self._tool_hosts:
            self._hide_empty_tool_host(position)
        palette.resize(max(760, palette.width()), 58)
        palette.move(global_origin)
        palette.show()
        palette.raise_()
        self._tool_position = None

    def set_tool_palette_visible(self, palette: QWidget, visible: bool) -> None:
        """Show/hide the palette without leaving an empty dock strip behind."""
        visible = bool(visible)
        parent = palette.parentWidget()
        if parent in self._tool_hosts.values():
            parent.setVisible(visible)
        palette.setVisible(visible)

    def set_tool_drop_targets_visible(self, visible: bool) -> None:
        """Expose four drop targets around the editor during a palette drag."""
        accent = current_accent_color()
        accent_hex = accent.name()
        accent_fill = f"rgba({accent.red()}, {accent.green()}, {accent.blue()}, 35)"
        accent_light = accent.lighter(125).name()
        labels = {
            "top": "НАД РЕДАКТОРОМ",
            "bottom": "ПОД РЕДАКТОРОМ",
            "left": "◀",
            "right": "▶",
        }
        for position, host in self._tool_hosts.items():
            hint = self._tool_hint(position)
            if self._host_contains_palette(host):
                host.setStyleSheet(
                    f"QFrame {{ border: 1px dashed {accent_hex}; background: {accent_fill}; }}"
                ) if visible else host.setStyleSheet("")
                continue
            if visible:
                hint.setText(labels[position])
                hint.show()
                if position in ("left", "right"):
                    host.setMinimumWidth(54)
                    host.setMaximumWidth(62)
                    host.setMinimumHeight(0)
                    host.setMaximumHeight(16777215)
                else:
                    host.setMinimumHeight(42)
                    host.setMaximumHeight(42)
                    host.setMinimumWidth(0)
                    host.setMaximumWidth(16777215)
                host.setStyleSheet(
                    f"QFrame {{ border: 1px dashed {accent_hex}; border-radius: 4px; background: {accent_fill}; }}"
                    f"QLabel {{ color: {accent_light}; background: transparent; font-weight: 600; }}"
                )
                host.show()
            else:
                self._hide_empty_tool_host(position)

    def tool_drop_target_at(self, global_position) -> str | None:
        local = self.mapFromGlobal(global_position)
        for position, host in self._tool_hosts.items():
            if host.isVisible() and host.geometry().contains(local):
                return position
        return None

    def _forget_object_editor(self, object_id: int, editor: ObjectEditor) -> None:
        """Remove a closed editor only if it is still the registered instance."""
        if self._object_windows.get(object_id) is editor:
            self._object_windows.pop(object_id, None)

    def close_floating_editors(self) -> None:
        """Flush and close every non-modal editor while its project is alive."""
        self.board.close_card_editors()
        editors = list(self._object_windows.items())
        for object_id, editor in editors:
            try:
                editor.save_timer.stop()
                editor.save_now()
                editor.close()
            except RuntimeError:
                # A child window may already have been deleted by Qt.
                self._forget_object_editor(object_id, editor)
        self._object_windows.clear()

    def set_database(self, db) -> None:
        # Save and close floating World editors before the active database is
        # replaced or closed; no window may retain a stale DB connection.
        self.close_floating_editors()
        self.db = db
        self.editor_tabs.set_database(db)
        self.board.set_database(db)
        self.map_workspace.set_database(db)
        if db:
            pages = [row for row in db.list_pages() if row["node_type"] == "page"]
            if not pages:
                first_page_id = db.create_page("Новая страница", "page")
            else:
                first_page_id = int(pages[0]["id"])
            self.editor_tabs.open_page(first_page_id)
            self.set_mode("editor")
            self.mode_hint.setText("Проект открыт · изменения сохраняются локально")
        else:
            self.mode_hint.setText("Создайте или откройте проект")

    def set_mode(self, mode: str) -> None:
        if mode not in ("editor", "board", "map"):
            mode = "editor"
        if self.mode == "editor" and mode != "editor":
            current_document = self.editor_tabs.current_document()
            if current_document is not None:
                current_document.save_now()
        self.mode = mode
        index = {"editor": 0, "board": 1, "map": 2}[mode]
        self.stack.setCurrentIndex(index)
        if mode == "map":
            self.map_workspace.activate_view()
        self.editor_button.setChecked(mode == "editor")
        self.board_button.setChecked(mode == "board")
        self.map_button.setChecked(mode == "map")
        hints = {
            "editor": "Текстовый редактор",
            "board": "Бесконечное полотно · соединяйте карточки точка-к-точке",
            "map": "Карта мира проекта · добавляйте фон и перемещаемые метки",
        }
        self.mode_hint.setText(hints[mode])
        self.mode_changed.emit(mode)

    def open_page(self, page_id: int) -> None:
        self.set_mode("editor")
        self.editor_tabs.open_page(page_id)

    def open_object(self, object_id: int) -> None:
        if not self.db:
            return
        object_id = int(object_id)
        row = self.db.get_world_object(object_id)
        if not row:
            return
        editor = self._object_windows.get(object_id)
        if editor is not None:
            try:
                editor.show()
                editor.raise_()
                editor.activateWindow()
                return
            except RuntimeError:
                self._object_windows.pop(object_id, None)
        editor = ObjectEditor(self.db, object_id, self)
        self._object_windows[object_id] = editor
        editor.saved.connect(lambda: self.status_message.emit("Объект сохранён."))
        editor.saved.connect(self.object_saved.emit)
        editor.destroyed.connect(
            lambda _obj=None, key=object_id, instance=editor:
                self._forget_object_editor(key, instance)
        )
        editor.show()
        editor.raise_()
        editor.activateWindow()

    def save_all(self) -> None:
        self.editor_tabs.save_all()
        for editor in list(self._object_windows.values()):
            try:
                editor.save_now()
            except RuntimeError:
                pass
        self.map_workspace.save_all()

    def apply_formatting_action(self, action: str, enabled: bool) -> None:
        if self.mode == "editor":
            self.editor_tabs.apply_formatting_action(action, bool(enabled))

    def apply_toolbar_option(self, name: str, value) -> None:
        if self.mode == "editor":
            self.editor_tabs.apply_option(name, value)

    def execute_tool(self, action: str) -> None:
        if self.mode == "editor":
            self.editor_tabs.apply_action(action)
            return
        if self.mode == "map":
            if action == "add_marker":
                self.map_workspace.add_marker()
            elif action == "marker_browser":
                self.map_workspace.open_marker_browser()
            elif action == "map_background":
                self.map_workspace.choose_background()
            elif action == "map_clear_background":
                self.map_workspace.clear_background()
            elif action == "zoom_in":
                self.map_workspace.zoom(1)
            elif action == "zoom_out":
                self.map_workspace.zoom(-1)
            elif action == "zoom_reset":
                self.map_workspace.view.reset_zoom()
            return
        if action == "add_card":
            self.board.add_card()
        elif action == "zoom_in":
            self.board.zoom(1)
        elif action == "zoom_out":
            self.board.zoom(-1)
        elif action == "zoom_reset":
            self.board.reset_zoom()
        elif action == "select":
            from PySide6.QtWidgets import QGraphicsView
            self.board.view.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
