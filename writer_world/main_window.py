from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, Qt, QSettings
from PySide6.QtGui import QAction, QActionGroup, QColor, QKeySequence
from PySide6.QtWidgets import (
    QDockWidget,
    QMainWindow,
    QSizePolicy,
    QStackedWidget,
    QTabWidget,
    QWidget,
    QHBoxLayout,
    QLabel,
)

from .storage import ProjectDatabase
from .theme import apply_theme
from .ui.dialogs import StudioColorDialog, StudioFileDialog, StudioMessageDialog
from .ui.pages_panel import PagesPanel
from .ui.tool_palette import ToolPaletteWindow
from .ui.tool_panel import ToolPanel
from .ui.welcome import WelcomeWidget
from .ui.world_panel import WorldPanel
from .ui.workspace_root import WorkspaceRoot


LAYOUT_VERSION = 16
RECENT_PROJECTS_LIMIT = 8


class WriterWorldWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = QSettings("WriterWorld", "WriterWorld")
        self.db: ProjectDatabase | None = None
        self.project_path: str | None = None
        self.accent = self.settings.value("appearance/accent", "#C89B32")
        self.dark_mode = self.settings.value("appearance/dark", False, type=bool)
        self._tools_docked = self.settings.value("tools/docked", True, type=bool)
        self._tools_visible = self.settings.value("tools/visible", True, type=bool)
        self._tools_position = str(self.settings.value("tools/dock_position", "top") or "top")
        self._fullscreen_restore_maximized = False
        if self._tools_position not in ("top", "bottom", "left", "right"):
            self._tools_position = "top"

        self.setWindowTitle("Writer World")
        self.setMinimumSize(1040, 680)
        self.setDockOptions(
            QMainWindow.DockOption.AnimatedDocks
            | QMainWindow.DockOption.AllowNestedDocks
            | QMainWindow.DockOption.AllowTabbedDocks
            | QMainWindow.DockOption.GroupedDragging
        )
        self.setTabPosition(Qt.DockWidgetArea.AllDockWidgetAreas, QTabWidget.TabPosition.North)

        self.pages_panel = PagesPanel()
        self.world_panel = WorldPanel()
        self.workspace = WorkspaceRoot()
        self.tools_panel = ToolPanel()
        self.tools_palette = ToolPaletteWindow(self.tools_panel)

        self.workspace.mode_changed.connect(self.tools_panel.set_mode)
        self.workspace.formatting_state_changed.connect(self.tools_panel.set_formatting_state)
        self.tools_panel.action_requested.connect(self.workspace.execute_tool)
        self.tools_panel.formatting_action_requested.connect(
            self.workspace.apply_formatting_action
        )
        self.tools_panel.option_requested.connect(self.workspace.apply_toolbar_option)
        self.workspace.status_message.connect(self._status)
        self.workspace.object_saved.connect(self.world_panel.refresh_objects)
        self.workspace.object_saved.connect(self.workspace.board.refresh_linked_world_objects)
        self.pages_panel.open_page_requested.connect(self.workspace.open_page)
        self.pages_panel.status_message.connect(self._status)
        self.world_panel.open_object_requested.connect(self.workspace.open_object)
        self.world_panel.status_message.connect(self._status)

        self.tools_palette.attach_requested.connect(self._attach_tools_palette)
        self.tools_palette.detach_requested.connect(self._detach_tools_palette)
        self.tools_palette.undock_for_drag_requested.connect(self._undock_tools_for_drag)
        self.tools_palette.drop_targets_requested.connect(
            self.workspace.set_tool_drop_targets_visible
        )
        self.tools_palette.drag_finished.connect(self._finish_tools_drag)
        self.tools_palette.close_requested.connect(self._close_tools_palette)

        self.pages_dock = self._make_dock("Страницы", "pagesDock", self.pages_panel)
        self.world_dock = self._make_dock("Мир", "worldDock", self.world_panel)

        self.central_stack = QStackedWidget()
        recent_paths = self._get_recent_project_paths()
        self.welcome = WelcomeWidget(recent_paths)
        self.welcome.create_project_requested.connect(self.create_project)
        self.welcome.open_project_requested.connect(self.open_project_dialog)
        self.welcome.recent_project_requested.connect(self.open_recent_project)
        self.central_stack.addWidget(self.welcome)
        self.central_stack.addWidget(self.workspace)
        self.setCentralWidget(self.central_stack)

        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.pages_dock)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.world_dock)
        self.world_dock.setMinimumWidth(460)
        self.resizeDocks(
            [self.pages_dock, self.world_dock], [230, 460], Qt.Orientation.Horizontal
        )

        # The formatting palette is hosted inside WorkspaceRoot, directly
        # above/below the editor stack. It is not a main-window QDockWidget:
        # QDockWidget can only dock at the outer edges of the whole window and
        # cannot attach to the editor surface where the user expects it.
        if self._tools_docked:
            self.workspace.attach_tool_palette(self.tools_palette, self._tools_position)
        else:
            self.tools_palette.set_docked(False)
            saved_palette_geometry = self.settings.value("tools/floating_geometry")
            if saved_palette_geometry:
                self.tools_palette.restoreGeometry(saved_palette_geometry)

        self._build_menus()
        self.statusBar().showMessage("Создайте или откройте проект, чтобы начать работу")

        geometry = self.settings.value("window/geometry")
        state = self.settings.value("window/state")
        if geometry:
            self.restoreGeometry(geometry)

        # Keep the user's existing Pages/World dock layout from 0.2.4/0.2.5.
        # Old state blobs may mention toolsDock; Qt ignores that obsolete dock
        # because the new palette is hosted by WorkspaceRoot instead.
        layout_version = self.settings.value("window/layout_version", 0, type=int)
        if state and layout_version in (12, 13, 14, 15, LAYOUT_VERSION):
            self.restoreState(state, layout_version)

        self._set_project_ui_active(False)
        self._update_theme()

    def _get_recent_project_paths(self) -> list[str]:
        """Return existing recent projects, newest first, with legacy migration."""
        stored = self.settings.value("project/recent_list", [])
        if isinstance(stored, str):
            candidates = [stored] if stored else []
        else:
            try:
                candidates = [str(item) for item in stored if str(item).strip()]
            except TypeError:
                candidates = []

        # Keep compatibility with installations that only stored one path.
        legacy = str(self.settings.value("project/recent", "") or "").strip()
        if legacy:
            candidates.insert(0, legacy)

        unique: list[str] = []
        seen: set[str] = set()
        for raw in candidates:
            try:
                path = Path(raw).expanduser().resolve()
                if not path.is_file():
                    continue
                normalized = str(path)
            except (OSError, RuntimeError, ValueError):
                continue
            key = normalized.casefold()
            if key in seen:
                continue
            seen.add(key)
            unique.append(normalized)
            if len(unique) >= RECENT_PROJECTS_LIMIT:
                break
        return unique

    def _remember_recent_project(self, path: str) -> None:
        """Move a successfully opened project to the top of recent history."""
        target = Path(path).expanduser().resolve()
        candidates = [str(target), *self._get_recent_project_paths()]
        unique: list[str] = []
        seen: set[str] = set()
        for raw in candidates:
            try:
                candidate = Path(raw).expanduser().resolve()
                if not candidate.is_file():
                    continue
                normalized = str(candidate)
            except (OSError, RuntimeError, ValueError):
                continue
            key = normalized.casefold()
            if key in seen:
                continue
            seen.add(key)
            unique.append(normalized)
            if len(unique) >= RECENT_PROJECTS_LIMIT:
                break

        self.settings.setValue("project/recent_list", unique)
        if unique:
            self.settings.setValue("project/recent", unique[0])
        self.welcome.set_recent_projects(unique)

    def _make_dock(self, title: str, object_name: str, widget) -> QDockWidget:
        dock = QDockWidget(title, self)
        dock.setObjectName(object_name)
        dock.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
        # Keep dock panels movable, but remove the tiny title-bar close/float
        # controls. Visibility and floating placement are controlled centrally
        # from the View/Windows menus instead of hard-to-see title-bar glyphs.
        dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable)
        # Use a small custom titlebar with the main action beside the title.
        # It keeps the dock draggable while removing Qt's close/float buttons
        # and avoids the previous duplicate inner/outer panel headings.
        dock_title = QWidget(dock)
        dock_title.setObjectName("storyStudioDockTitleBar")
        dock_title.setFixedHeight(36)
        title_layout = QHBoxLayout(dock_title)
        # Keep the title and create action on one compact, vertically centred
        # line; the previous top/bottom padding made the action look low.
        title_layout.setContentsMargins(8, 0, 8, 0)
        title_layout.setSpacing(6)
        title_label = QLabel(title, dock_title)
        title_label.setObjectName("dockTitleLabel")
        title_label.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        title_label.setStyleSheet("background: transparent; border: none; font-weight: 700; font-size: 11pt; padding: 0;")
        title_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        title_layout.addWidget(title_label)
        title_layout.addStretch(1)
        action_widget = getattr(widget, "add_button", None)
        if action_widget is None:
            action_widget = getattr(widget, "add_category_button", None)
        if action_widget is not None:
            action_widget.setParent(dock_title)
            action_widget.setFixedHeight(28)
            action_widget.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            title_layout.addWidget(action_widget, 0, Qt.AlignmentFlag.AlignVCenter)
        dock.setTitleBarWidget(dock_title)
        dock.setWidget(widget)
        return dock

    def _build_menus(self) -> None:
        file_menu = self.menuBar().addMenu("Файл")
        new_action = QAction("Создать проект…", self)
        new_action.setShortcut(QKeySequence("Ctrl+Shift+N"))
        new_action.triggered.connect(self.create_project)
        open_action = QAction("Открыть проект…", self)
        open_action.setShortcut(QKeySequence.Open)
        open_action.triggered.connect(self.open_project_dialog)
        save_action = QAction("Сохранить всё", self)
        save_action.setShortcut(QKeySequence.Save)
        save_action.triggered.connect(self.save_all)
        self.save_action = save_action
        close_project_action = QAction("Закрыть проект", self)
        close_project_action.triggered.connect(self.close_project)
        self.close_project_action = close_project_action
        exit_action = QAction("Выход", self)
        exit_action.setShortcut(QKeySequence.Quit)
        exit_action.triggered.connect(self.close)
        file_menu.addActions([new_action, open_action])
        file_menu.addSeparator()
        file_menu.addActions([save_action, close_project_action])
        file_menu.addSeparator()
        file_menu.addAction(exit_action)

        view_menu = self.menuBar().addMenu("Вид")
        self.tools_view_action = QAction("Панель форматирования", self, checkable=True)
        self.tools_view_action.setChecked(self._tools_visible)
        self.tools_view_action.toggled.connect(self._set_tools_visible)
        self.project_view_actions = [
            self.pages_dock.toggleViewAction(),
            self.world_dock.toggleViewAction(),
            self.tools_view_action,
        ]
        for action in self.project_view_actions:
            view_menu.addAction(action)
        view_menu.addSeparator()
        reset_layout = QAction("Сбросить расположение окон", self)
        reset_layout.triggered.connect(self.reset_layout)
        self.reset_layout_action = reset_layout
        view_menu.addAction(reset_layout)
        view_menu.addSeparator()
        theme_group = QActionGroup(self)
        theme_group.setExclusive(True)
        light_action = QAction("Светлая тема", self, checkable=True)
        dark_action = QAction("Тёмная тема", self, checkable=True)
        theme_group.addAction(light_action)
        theme_group.addAction(dark_action)
        light_action.setChecked(not self.dark_mode)
        dark_action.setChecked(self.dark_mode)
        light_action.triggered.connect(lambda: self.set_theme(False))
        dark_action.triggered.connect(lambda: self.set_theme(True))
        view_menu.addActions([light_action, dark_action])
        accent_action = QAction("Акцентный цвет…", self)
        accent_action.triggered.connect(self.choose_accent)
        view_menu.addAction(accent_action)

        window_menu = self.menuBar().addMenu("Окна")
        self.fullscreen_action = QAction("Полноэкранный режим", self, checkable=True)
        self.fullscreen_action.setShortcut(QKeySequence("F11"))
        self.fullscreen_action.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)
        self.fullscreen_action.setChecked(self.isFullScreen())
        self.fullscreen_action.toggled.connect(self._set_fullscreen)
        window_menu.addAction(self.fullscreen_action)
        window_menu.addSeparator()
        for action in self.project_view_actions:
            window_menu.addAction(action)
        window_menu.addSeparator()
        palette_position_menu = window_menu.addMenu("Положение панели форматирования")
        self.tools_attach_top_action = QAction("Над редактором", self)
        self.tools_attach_top_action.triggered.connect(
            lambda _checked=False: self._attach_tools_palette("top")
        )
        self.tools_attach_bottom_action = QAction("Под редактором", self)
        self.tools_attach_bottom_action.triggered.connect(
            lambda _checked=False: self._attach_tools_palette("bottom")
        )
        self.tools_attach_left_action = QAction("Слева от редактора", self)
        self.tools_attach_left_action.triggered.connect(
            lambda _checked=False: self._attach_tools_palette("left")
        )
        self.tools_attach_right_action = QAction("Справа от редактора", self)
        self.tools_attach_right_action.triggered.connect(
            lambda _checked=False: self._attach_tools_palette("right")
        )
        palette_position_menu.addActions(
            [
                self.tools_attach_top_action,
                self.tools_attach_bottom_action,
                self.tools_attach_left_action,
                self.tools_attach_right_action,
            ]
        )
        self.tools_detach_action = QAction("Переместить в отдельное окно", self)
        self.tools_detach_action.triggered.connect(self._detach_tools_palette)
        window_menu.addAction(self.tools_detach_action)
        window_menu.addSeparator()
        window_menu.addAction(reset_layout)

        help_menu = self.menuBar().addMenu("Справка")
        a4_diagnostics = QAction("Диагностика страниц A4", self)
        a4_diagnostics.triggered.connect(self.show_a4_diagnostics)
        help_menu.addAction(a4_diagnostics)
        help_menu.addSeparator()
        about = QAction("О программе", self)
        about.triggered.connect(self.show_about)
        help_menu.addAction(about)

    def _set_fullscreen(self, enabled: bool) -> None:
        """Enter/leave fullscreen and restore the previous maximized state."""
        if bool(enabled):
            if not self.isFullScreen():
                self._fullscreen_restore_maximized = self.isMaximized()
                self.showFullScreen()
        elif self.isFullScreen():
            if self._fullscreen_restore_maximized:
                self.showMaximized()
            else:
                self.showNormal()
        self._sync_fullscreen_action()

    def _sync_fullscreen_action(self) -> None:
        action = getattr(self, "fullscreen_action", None)
        if action is None:
            return
        checked = self.isFullScreen()
        if action.isChecked() != checked:
            action.blockSignals(True)
            action.setChecked(checked)
            action.blockSignals(False)

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            self._sync_fullscreen_action()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape and self.isFullScreen():
            self.fullscreen_action.setChecked(False)
            event.accept()
            return
        super().keyPressEvent(event)

    def show_a4_diagnostics(self) -> None:
        """Show live Chromium page metrics for actionable pagination reports."""
        if self.db is None:
            StudioMessageDialog.information(self, "Диагностика A4", "Сначала откройте проект.")
            return
        document = self.workspace.editor_tabs.current_document()
        if document is None:
            StudioMessageDialog.information(
                self, "Диагностика A4", "Откройте страницу в режиме «Редактор»."
            )
            return
        metrics = document.a4_diagnostics()
        if not metrics.get("ready"):
            StudioMessageDialog.warning(
                self, "Диагностика страниц A4",
                "Редактор Chromium ещё не готов или не вернул диагностические данные."
            )
            return
        labels = {
            "pageCount": "Количество листов",
            "pageWidth": "Ширина листа (CSS px)",
            "pageHeight": "Высота листа (CSS px)",
            "expectedGap": "Ожидаемый промежуток (px)",
            "actualGap": "Фактический промежуток (px)",
            "overflowPages": "Листов с выходом текста за область",
            "characterCount": "Символов в документе",
        }
        lines = []
        for key, label in labels.items():
            value = metrics.get(key, "—")
            lines.append(f"{label}: {value}")
        for page in metrics.get("pages", []):
            lines.append(
                f"Лист {page['index']}: текст {page['contentScrollHeight']} / "
                f"{page['contentHeight']} px; символов {page['characters']}"
            )
        StudioMessageDialog.information(self, "Диагностика страниц A4", "\n".join(lines))

    def _attach_tools_palette(self, position: str = "top") -> None:
        if position not in ("top", "bottom", "left", "right"):
            position = "top"
        self.workspace.set_tool_drop_targets_visible(False)
        self.workspace.attach_tool_palette(self.tools_palette, position)
        self._tools_docked = True
        self._tools_position = position
        self.settings.setValue("tools/docked", True)
        self.settings.setValue("tools/dock_position", position)
        self.workspace.set_tool_palette_visible(
            self.tools_palette,
            self.db is not None and self.tools_view_action.isChecked(),
        )
        self._sync_palette_menu_actions()

    def _detach_tools_palette(self) -> None:
        if self.tools_palette.is_docked:
            self.workspace.detach_tool_palette(self.tools_palette)
        else:
            self.tools_palette.show()
            self.tools_palette.raise_()
        self._tools_docked = False
        self.settings.setValue("tools/docked", False)
        if self.db is not None and self.tools_view_action.isChecked():
            self.tools_palette.show()
        self._sync_palette_menu_actions()

    def _undock_tools_for_drag(self, _global_position: QPoint) -> None:
        self._detach_tools_palette()

    def _finish_tools_drag(self, global_position: QPoint) -> None:
        target = self.workspace.tool_drop_target_at(global_position)
        if target:
            self._attach_tools_palette(target)
        else:
            self.workspace.set_tool_drop_targets_visible(False)

    def _close_tools_palette(self) -> None:
        self.workspace.set_tool_palette_visible(self.tools_palette, False)
        if hasattr(self, "tools_view_action"):
            self.tools_view_action.blockSignals(True)
            self.tools_view_action.setChecked(False)
            self.tools_view_action.blockSignals(False)
        self._tools_visible = False
        self.settings.setValue("tools/visible", False)

    def _sync_palette_menu_actions(self) -> None:
        for action in (
            self.tools_attach_top_action,
            self.tools_attach_bottom_action,
            self.tools_attach_left_action,
            self.tools_attach_right_action,
        ):
            action.setEnabled(self.db is not None)
        self.tools_detach_action.setEnabled(
            self.db is not None and self.tools_palette.is_docked
        )

    def _set_tools_visible(self, visible: bool) -> None:
        visible = bool(visible) and self.db is not None
        self.workspace.set_tool_palette_visible(self.tools_palette, visible)
        self._tools_visible = bool(visible)
        self.settings.setValue("tools/visible", self._tools_visible)

    def _place_floating_palette_near_editor(self) -> None:
        if self.tools_palette.is_docked or not self.workspace.isVisible():
            return
        if self.settings.value("tools/floating_geometry"):
            return
        width = min(920, max(620, self.workspace.width() - 30))
        self.tools_palette.resize(width, 58)
        origin = self.workspace.mapToGlobal(QPoint(18, 48))
        self.tools_palette.move(origin)
        self.tools_palette.raise_()

    def _set_project_ui_active(self, active: bool) -> None:
        """Show project-only panels only while a project is open."""
        for panel in (self.pages_dock, self.world_dock):
            panel.setVisible(active)
        visible = active and self.tools_view_action.isChecked()
        self.workspace.set_tool_palette_visible(self.tools_palette, visible)

        for action in getattr(self, "project_view_actions", []):
            action.setEnabled(active)
        for action_name in (
            "tools_attach_top_action",
            "tools_attach_bottom_action",
            "tools_attach_left_action",
            "tools_attach_right_action",
            "tools_detach_action",
        ):
            action = getattr(self, action_name, None)
            if action is not None:
                action.setEnabled(active)
        if hasattr(self, "reset_layout_action"):
            self.reset_layout_action.setEnabled(active)
        if hasattr(self, "save_action"):
            self.save_action.setEnabled(active)
        if hasattr(self, "close_project_action"):
            self.close_project_action.setEnabled(active)
        if active and visible and not self.tools_palette.is_docked:
            self._place_floating_palette_near_editor()
        self._sync_palette_menu_actions()

    def create_project(self) -> None:
        path, _ = StudioFileDialog.get_save_file_name(
            self,
            "Создать проект Writer World",
            str(Path.home() / "Мой проект.storyproj"),
            "Проект Writer World (*.storyproj)",
        )
        if not path:
            return
        if not path.lower().endswith(".storyproj"):
            path += ".storyproj"
        target = Path(path)
        if target.exists():
            confirmed = StudioMessageDialog.question(
                self,
                "Проект уже существует",
                "Файл с таким именем уже существует. Открыть его?",
                default_yes=True,
            )
            if confirmed:
                self.load_project(path)
            return
        self.load_project(path)

    def open_project_dialog(self) -> None:
        path, _ = StudioFileDialog.get_open_file_name(
            self,
            "Открыть проект Writer World",
            str(Path.home()),
            "Проект Writer World (*.storyproj);;Все файлы (*.*)",
        )
        if path:
            self.load_project(path)

    def open_recent_project(self, path: str | None = None) -> None:
        selected = str(path or "").strip()
        if not selected:
            recent = self._get_recent_project_paths()
            selected = recent[0] if recent else ""
        if selected and Path(selected).expanduser().is_file():
            self.load_project(selected)
            return

        self.welcome.set_recent_projects(self._get_recent_project_paths())
        StudioMessageDialog.information(
            self,
            "Проект не найден",
            "Этот проект больше не найден по сохранённому пути. Выберите файл вручную.",
        )
        self.open_project_dialog()

    def _restore_project_ui(self, db: ProjectDatabase | None, path: str | None) -> None:
        """Rebind every project view after an unsuccessful open/close operation."""
        self.db = db
        self.project_path = path
        self.pages_panel.set_database(db)
        self.world_panel.set_database(db)
        self.workspace.set_database(db)
        if db:
            self.pages_panel.refresh()
            self.central_stack.setCurrentWidget(self.workspace)
            self.setWindowTitle(f"Writer World — {Path(path or db.path).stem}")
            self._set_project_ui_active(True)
        else:
            self.central_stack.setCurrentWidget(self.welcome)
            self.setWindowTitle("Writer World")
            self._set_project_ui_active(False)

    def load_project(self, path: str) -> None:
        target = Path(path).expanduser().resolve()
        previous_db = self.db
        previous_path = self.project_path
        previous_recent = self.settings.value("project/recent", "")
        previous_recent_list = self.settings.value("project/recent_list", [])
        new_db = None
        switch_started = False

        if previous_db and previous_path:
            try:
                if Path(previous_path).expanduser().resolve() == target:
                    self._status(f"Проект уже открыт: {target.name}")
                    return
            except OSError:
                pass

        try:
            # Flush the current editor before validating/opening another file.
            # The current DB and its views stay alive until the replacement is
            # completely loaded, so a bad file cannot close the working project.
            if previous_db:
                self.save_all()
            new_db = ProjectDatabase(target)

            self.db = new_db
            self.project_path = str(target)
            switch_started = True
            self.pages_panel.set_database(new_db)
            self.world_panel.set_database(new_db)
            self.workspace.set_database(new_db)
            self.tools_panel.reset_controls()
            self.pages_panel.refresh()
            self.central_stack.setCurrentWidget(self.workspace)
            self.setWindowTitle(f"Writer World — {target.stem}")
            self._set_project_ui_active(True)
            if not self.tools_palette.is_docked:
                self._place_floating_palette_near_editor()
            # Closing the previous database is the final fallible operation.
            # Its close() now reports commit errors instead of hiding them.
            if previous_db:
                previous_db.close()
            self._remember_recent_project(self.project_path)
            self._status(f"Открыт проект: {target.name}")
        except Exception as exc:
            recovery_error = None
            if switch_started:
                try:
                    self._restore_project_ui(previous_db, previous_path)
                except Exception as restore_exc:
                    recovery_error = restore_exc
            else:
                self.db = previous_db
                self.project_path = previous_path

            # If rebinding the views itself failed, keep the replacement
            # connection alive rather than closing a DB a partially restored
            # widget might still reference.
            if new_db is not None and new_db is not previous_db and recovery_error is None:
                try:
                    new_db.close()
                except Exception as close_exc:
                    recovery_error = close_exc

            self.settings.setValue("project/recent", previous_recent)
            self.settings.setValue("project/recent_list", previous_recent_list)
            self.welcome.set_recent_projects(self._get_recent_project_paths())
            message = str(exc)
            if recovery_error is not None:
                message += f"\n\nНе удалось полностью восстановить прежний интерфейс: {recovery_error}"
            StudioMessageDialog.critical(self, "Не удалось открыть проект", message)

    def close_project(self) -> None:
        if not self.db:
            return
        current_db = self.db
        current_path = self.project_path
        try:
            self.save_all()
            # Leave the SQLite connection alive until all views have detached
            # and pending editor contents have been written.
            self.pages_panel.set_database(None)
            self.world_panel.set_database(None)
            self.workspace.set_database(None)
            current_db.close()
        except Exception as exc:
            try:
                self._restore_project_ui(current_db, current_path)
            except Exception as restore_exc:
                exc = RuntimeError(f"{exc}\n\nНе удалось восстановить интерфейс проекта: {restore_exc}")
            StudioMessageDialog.critical(self, "Не удалось закрыть проект", str(exc))
            return

        self.db = None
        self.project_path = None
        self.central_stack.setCurrentWidget(self.welcome)
        self.setWindowTitle("Writer World")
        self._set_project_ui_active(False)
        self._status("Проект закрыт. Создайте или откройте проект, чтобы продолжить.")

    def save_all(self) -> None:
        if self.workspace:
            self.workspace.save_all()
        if self.db:
            self.db.connection.commit()
            self._status("Все изменения сохранены")

    def set_theme(self, dark: bool) -> None:
        self.dark_mode = dark
        self.settings.setValue("appearance/dark", dark)
        self._update_theme()

    def choose_accent(self) -> None:
        color = StudioColorDialog.get_color(QColor(self.accent), self, "Выберите акцентный цвет")
        if color.isValid():
            self.accent = color.name()
            self.settings.setValue("appearance/accent", self.accent)
            self._update_theme()

    def _update_theme(self) -> None:
        from PySide6.QtWidgets import QApplication

        application = QApplication.instance()
        if application:
            apply_theme(application, self.accent, self.dark_mode)
            # SVG glyphs are rasterized from the current foreground colour, so
            # rebuild them after each theme/accent switch instead of leaving
            # icons from the previous palette on screen.
            self.tools_panel.refresh_theme_icons()
            self.world_panel.refresh_theme_icons()
            self.workspace.refresh_theme()
            self.welcome.refresh_theme(self.dark_mode)

    def reset_layout(self) -> None:
        if not self.db:
            return
        self.removeDockWidget(self.pages_dock)
        self.removeDockWidget(self.world_dock)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.pages_dock)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.world_dock)
        self.pages_dock.show()
        self.world_dock.show()
        self.tools_view_action.setChecked(True)
        self._attach_tools_palette("top")
        self.world_dock.setMinimumWidth(460)
        self.resizeDocks(
            [self.pages_dock, self.world_dock], [230, 460], Qt.Orientation.Horizontal
        )
        self._status("Расположение окон сброшено")

    def show_about(self) -> None:
        StudioMessageDialog.about(
            self,
            "О Writer World",
            "Writer World · версия 0.3.32\n\n"
            "Локальная среда для написания и визуального проектирования игровых историй.\n"
            "Данные проекта хранятся в локальном файле .storyproj.",
        )

    def _status(self, message: str) -> None:
        self.statusBar().showMessage(message, 4500)

    def closeEvent(self, event) -> None:
        try:
            self.save_all()
            # Close non-modal World editors while their SQLite connection is
            # still alive. Their closeEvent performs one final debounced save.
            if self.workspace:
                self.workspace.close_floating_editors()
            self.settings.setValue("window/geometry", self.saveGeometry())
            self.settings.setValue("window/state", self.saveState(LAYOUT_VERSION))
            self.settings.setValue("window/layout_version", LAYOUT_VERSION)
            self.settings.setValue("tools/docked", self.tools_palette.is_docked)
            if self.tools_palette.is_docked:
                self.settings.setValue("tools/dock_position", self.workspace._tool_position or "top")
            else:
                self.settings.setValue("tools/floating_geometry", self.tools_palette.saveGeometry())
            if self.db:
                self.db.close()
                self.db = None
        except Exception as exc:
            StudioMessageDialog.warning(self, "Ошибка сохранения", str(exc))
            event.ignore()
            return
        event.accept()
