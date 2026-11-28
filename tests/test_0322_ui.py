from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIALOGS = (ROOT / "writer_world/ui/dialogs.py").read_text(encoding="utf-8")
FIRST_RUN = (ROOT / "writer_world/ui/first_run.py").read_text(encoding="utf-8")
WORKSPACE = (ROOT / "writer_world/ui/workspace.py").read_text(encoding="utf-8")
PAGED = (ROOT / "writer_world/ui/paged_editor.py").read_text(encoding="utf-8")
MAIN = (ROOT / "writer_world/main_window.py").read_text(encoding="utf-8")
THEME = (ROOT / "writer_world/theme.py").read_text(encoding="utf-8")


def test_every_app_dialog_family_uses_the_frameless_shell_except_file_picker():
    assert "class FramelessDialog(QDialog)" in DIALOGS
    assert "window_type | Qt.WindowType.FramelessWindowHint" in DIALOGS
    assert "def install_title_bar(self, layout" in DIALOGS
    assert "class _StudioDialog(FramelessDialog)" in DIALOGS
    assert "class BoardCardEditorDialog(FramelessDialog)" in WORKSPACE
    assert "class ObjectEditor(FramelessDialog)" in WORKSPACE
    assert "class WorldObjectPickerDialog(FramelessDialog)" in WORKSPACE
    assert "class FirstRunDialog(FramelessDialog)" in FIRST_RUN
    # The OS-native frame is still deliberately used by QFileDialog.
    assert "QFileDialog.Option(0)" in DIALOGS


def test_frameless_title_bar_is_draggable_and_has_app_owned_close_control():
    assert "class _DialogTitleBar(QWidget)" in DIALOGS
    assert "self._dialog.move(event.globalPosition().toPoint() - self._drag_offset)" in DIALOGS
    assert 'self.close_button.setText("×")' in DIALOGS
    assert "self.close_button.clicked.connect(dialog.reject)" in DIALOGS
    assert "QWidget#studioDialogTitleBar" in THEME


def test_color_dialog_is_embedded_in_frameless_app_shell():
    section = DIALOGS.split("class StudioColorDialog:", 1)[1].split("class _TablePickerCell", 1)[0]
    assert "shell = _StudioDialog(" in section
    assert "QColorDialog.ColorDialogOption.DontUseNativeDialog" in section
    assert "picker.setWindowFlags(Qt.WindowType.Widget)" in section
    assert "shell.exec()" in section


def test_editor_image_context_menu_has_exactly_three_actions_and_handlers():
    for label in ("Поменять изображение…", "Скопировать путь", "Удалить"):
        assert label in PAGED
    assert "imageContextMenuRequested = Signal(str)" in PAGED
    assert "def requestImageContextMenu(self, source: str)" in PAGED
    assert "window.wwReplaceContextImage" in PAGED
    assert "window.wwDeleteContextImage" in PAGED
    assert "self.bridge.imageContextMenuRequested.connect(self.view.show_image_context_menu)" in PAGED
    assert "stored_path = self.db.add_asset(path) if self.db else path" in PAGED
    assert "QApplication.clipboard().setText(value)" in PAGED


def test_editor_context_menus_use_dom_bridge_not_unavailable_qwebengine_request_api():
    assert "document.addEventListener('contextmenu'" in PAGED
    assert "event.preventDefault()" in PAGED
    assert "requestImageContextMenu" in PAGED
    assert "requestEditorContextMenu" in PAGED
    assert "ContextMenuPolicy.PreventContextMenu" in PAGED
    assert "lastContextMenuRequest" not in PAGED
    assert "QWebEngineContextMenuRequest" not in PAGED


def test_document_context_menu_contains_common_editing_and_formatting_groups():
    for token in (
        'menu.addMenu("История изменений")',
        'menu.addMenu("Буфер обмена")',
        'menu.addMenu("Форматирование")',
        'formatting.addMenu("Шрифт")',
        'formatting.addMenu("Размер шрифта")',
        'formatting.addAction("Цвет текста…")',
        'alignment_menu = formatting.addMenu("Выравнивание")',
        'wwApplyContextMenuCommand(\'delete\')',
    ):
        assert token in PAGED


def test_editor_workspace_canvas_uses_theme_css_variables():
    for token in (
        "--workspace: #E5E5E5",
        "--paper-edge: #B8B8B8",
        "--scrollbar-track: #D9D9D9",
        "var(--workspace)",
        "var(--paper-edge)",
        "var(--scrollbar-track)",
        '"--workspace": canvas',
        '"--paper-edge": paper_edge',
    ):
        assert token in PAGED


def test_fullscreen_action_is_at_top_of_windows_menu_and_has_f11_shortcut():
    menu = MAIN.split('window_menu = self.menuBar().addMenu("Окна")', 1)[1].split('help_menu =', 1)[0]
    assert 'QAction("Полноэкранный режим", self, checkable=True)' in menu
    assert 'QKeySequence("F11")' in menu
    assert 'window_menu.addAction(self.fullscreen_action)' in menu
    assert menu.index('window_menu.addAction(self.fullscreen_action)') < menu.index('for action in self.project_view_actions')
    assert "def _set_fullscreen(self, enabled: bool)" in MAIN
    assert "self.showFullScreen()" in MAIN
    assert "self.showNormal()" in MAIN


def test_fullscreen_restores_the_previous_maximized_window_state():
    assert "self._fullscreen_restore_maximized = False" in MAIN
    assert "self._fullscreen_restore_maximized = self.isMaximized()" in MAIN
    assert "self.showMaximized()" in MAIN
    assert "self.showNormal()" in MAIN


def test_story_choice_menu_offers_scene_and_dialogue_branches():
    assert 'Создать сцены по вариантам выбора' in WORKSPACE
    assert 'Создать диалоги по вариантам выбора' in WORKSPACE
    assert 'def create_choice_branches(' in WORKSPACE
    assert 'branch_node_type: str = "scene"' in WORKSPACE
    assert '"dialogue_purpose"' in WORKSPACE


def test_blank_board_groups_story_tools_in_its_own_submenu():
    assert 'flow_tools = menu.addMenu("Инструменты сюжетной схемы")' in WORKSPACE
    assert 'variables_action = flow_tools.addAction("Переменные сюжета…")' in WORKSPACE
    assert 'validate_action = flow_tools.addAction("Проверить сюжетную схему")' in WORKSPACE


def test_story_flow_includes_dialogue_decision_condition_hub_jump_and_ending_nodes():
    from writer_world.story_graph import STORY_NODE_TYPES
    assert {"dialogue", "line", "choice", "condition", "hub", "jump", "ending"}.issubset(STORY_NODE_TYPES)
    assert 'Диалог по сценарию…' in WORKSPACE
    assert 'Создать сцены по вариантам выбора' in WORKSPACE
    assert 'Создать диалоги по вариантам выбора' in WORKSPACE
