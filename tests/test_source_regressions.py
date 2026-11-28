from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT / "writer_world" / "ui" / "workspace.py"
PAGED = ROOT / "writer_world" / "ui" / "paged_editor.py"
THEME = ROOT / "writer_world" / "theme.py"
TOOL_PANEL = ROOT / "writer_world" / "ui" / "tool_panel.py"
WORLD_PANEL = ROOT / "writer_world" / "ui" / "world_panel.py"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def class_source(source: str, class_name: str, next_marker: str) -> str:
    start = source.index(class_name)
    end = source.index(next_marker, start)
    return source[start:end]


def test_document_editor_is_replaced_with_paginated_webengine_host():
    workspace = read(WORKSPACE)
    paged = read(PAGED)
    assert "from .paged_editor import A4_HEIGHT_PX, A4_WIDTH_PX, PaginatedDocumentWidget" in workspace
    assert "class PaginatedDocumentWidget(QWidget)" in paged
    assert "class PagedWebEngineView(QWebEngineView)" in paged
    assert "QWebChannel(self.view.page())" in paged
    assert "self.view.page().setWebChannel(self.channel)" in paged
    assert "self.view.setHtml(EDITOR_HTML, base_url)" in paged
    assert "class PageDropTextEdit" not in workspace
    assert "class A4PaperStack" not in workspace


def test_pages_are_independent_a4_surfaces_with_real_css_gap():
    paged = read(PAGED)
    assert "A4_WIDTH_PX = 794" in paged
    assert "A4_HEIGHT_PX = 1123" in paged
    assert "A4_PAGE_GAP_PX = 36" in paged
    assert ".ww-page {" in paged
    assert "width: var(--page-width); height: var(--page-height)" in paged
    assert "#page-stack" in paged and "gap: var(--page-gap)" in paged
    assert ".ww-page-content {" in paged and "height: 100%" in paged
    assert "overflow: hidden" in paged


def test_page_flow_handles_text_tables_and_ordered_lists_without_endless_pages():
    paged = read(PAGED)
    for symbol in (
        "function pushOverflow(page)",
        "function pullUnderflow()",
        "function splitTextBlock(block, body)",
        "function splitTableOverflow(table, body, nextBody)",
        "function splitSingleTableRow(table, body, nextBody, row)",
        "function moveLastListItem(list, nextBody)",
        "function orderedListStart(list)",
    ):
        assert symbol in paged
    assert "An indivisible object must not create an endless chain" in paged
    assert "const bodyBottom = body.getBoundingClientRect().bottom - 18" in paged


def test_page_flow_is_coalesced_and_runs_after_text_input_and_resize():
    paged = read(PAGED)
    assert "stack.addEventListener('input'" in paged
    assert "schedulePaginate(); saveSelection();" in paged
    assert "window.addEventListener('resize', schedulePaginate" in paged
    assert "if (isLoading || isPaginating || paginateQueued) return" in paged
    assert "requestAnimationFrame(() =>" in paged
    assert "cancelAnimationFrame(paginationRaf)" in paged
    assert "if (count !== lastPageCount)" in paged


def test_page_editor_preserves_content_on_save_and_normalizes_legacy_root_nodes():
    paged = read(PAGED)
    assert "content.dataset.writerWorldContent = '1'" in paged
    assert "window.wwGetContent = function()" in paged
    assert "window.wwLoadContent = function(content)" in paged
    assert "const blockTags = new Set([" in paged
    assert "Wrap them as paragraphs" in paged
    assert "clone.querySelectorAll('script,iframe,object,embed')" in paged
    assert "if (/^on/i.test(attr.name))" in paged


def test_page_editor_notifies_autosave_for_toolbar_mutations_and_async_content():
    paged = read(PAGED)
    assert "function notifyEdited()" in paged
    assert "saveSelection(); schedulePaginate(); notifyEdited();" in paged
    assert "stack.addEventListener('compositionend'" in paged
    assert "event.target.tagName === 'IMG'" in paged
    assert "document.addEventListener('load'" in paged
    assert "stack.addEventListener('paste'" in paged
    assert "stack.addEventListener('drop'" in paged


def test_page_editor_exposes_live_diagnostics_and_bridge_page_count():
    paged = read(PAGED)
    workspace = read(WORKSPACE)
    main = read(ROOT / "writer_world" / "main_window.py")
    assert "window.wwGetDiagnostics = function()" in paged
    for field in (
        'pageCount: pages.length',
        'pageWidth: pages.length',
        'pageHeight: pages.length',
        'expectedGap: GAP, actualGap',
        'overflowPages: pageData',
        'characterCount: pageData',
    ):
        assert field in paged
    assert "bridge.reportPageCount(count)" in paged
    assert "def a4_diagnostics(self) -> dict" in workspace
    assert 'QAction("Диагностика страниц A4"' in main
    assert "def show_a4_diagnostics" in main


def test_webengine_save_requests_are_coalesced_without_busy_loop():
    paged = read(PAGED)
    assert "self._save_in_flight = False" in paged
    assert "self._save_again = False" in paged
    assert "self._save_callbacks = []" in paged
    assert "self.db.update_page(self.page_id, content=content)" in paged
    assert "Coalesce all intervening requests into one latest DOM read" in paged
    assert "QTimer.singleShot(0, self.save_content(" not in paged


def test_document_editor_uses_debounced_save_and_fit_to_sheet_zoom():
    workspace = read(WORKSPACE)
    editor = class_source(workspace, "class DocumentEditor", "\n\nclass EditorTabs")
    assert "self.save_timer.setInterval(700)" in editor
    assert "self.resize_timer.setInterval(80)" in editor
    assert "self.paged_editor.set_zoom(scale)" in editor
    assert "self.paged_editor.save_content(saved)" in editor
    assert "Не удалось получить HTML документа" in editor


def test_board_add_card_icon_path_stays_inside_24px_viewbox():
    panel = read(TOOL_PANEL)
    icon_path = panel.split('"add_card": ', 1)[1].split(",\n", 1)[0]
    assert "M19.5 13.5V20.5M16 17H23" in icon_path
    assert "H25" not in icon_path


def test_object_editor_close_does_not_reference_document_page_timer():
    source = read(WORKSPACE)
    object_editor = class_source(source, "class ObjectEditor", "\n\nCARD_COLORS")
    close_method = object_editor.split("    def close_editor(self) -> None:", 1)[1]
    assert "page_resize_timer" not in close_method
    assert "save_timer" in close_method
    assert "save_now" in close_method
    assert "_format_selected_blocks_as_list" not in object_editor


def test_board_card_context_menu_exposes_type_specific_fields():
    source = read(WORKSPACE)
    card = class_source(source, "class BoardCardItem", "\n\nclass BoardView")
    assert '"Персонаж": [' in card
    assert '"image_path", "Добавить / изменить аватар' in card
    assert '"short_description", "Добавить краткое описание' in card
    assert '"Локация": [' in card
    assert '"Организация": [' in card


def test_application_branding_is_writer_world_and_legacy_settings_are_migrated():
    main = read(ROOT / "writer_world" / "main_window.py")
    run = read(ROOT / "run.py")
    assert 'self.setWindowTitle("Writer World")' in main
    assert 'app.setApplicationDisplayName("Writer World")' in run
    assert 'QSettings("WriterWorld", "WriterWorld")' in main
    assert 'QSettings("StoryStudio", "StoryStudio")' in run
    assert 'legacy_settings.allKeys()' in run
    assert 'settings.contains(key)' in run


def test_world_categories_pane_has_room_and_header_buttons_do_not_protrude():
    world = read(WORLD_PANEL)
    main = read(ROOT / "writer_world" / "main_window.py")
    assert "category_box.setMinimumWidth(160)" in world
    assert "objects_box.setMinimumWidth(270)" in world
    assert "self.category_title.setMinimumWidth(0)" in world
    assert "objects_header = QVBoxLayout()" in world
    assert "objects_header.addWidget(self.category_title)" in world
    assert "self.world_dock.setMinimumWidth(460)" in main
    assert "self.search_button.setFixedSize(28, 28)" in world
    assert "self.list_button.setFixedSize(28, 28)" in world
    assert "self.grid_button.setFixedSize(28, 28)" in world
    assert "self.add_object_button.setFixedSize(84, 28)" in world


def test_world_header_buttons_share_small_control_geometry_and_tonal_checked_state():
    theme = read(THEME)
    assert 'QToolButton#worldSearchButton, QToolButton[worldViewToggle="true"]' in theme
    assert "min-width: 28px; max-width: 28px; min-height: 28px; max-height: 28px;" in theme
    assert "min-width: 84px; max-width: 84px; min-height: 28px; max-height: 28px;" in theme
    assert 'QToolButton#worldSearchButton:checked' in theme
    rule = theme.split('QToolButton#worldSearchButton:checked, QToolButton[worldViewToggle="true"]:checked', 1)[1].split("}}", 1)[0]
    assert "background: {panel_alt}" in rule
    assert "border-bottom" not in rule


def test_organization_card_click_regions_do_not_overlap_territory_and_structure_links():
    source = read(WORKSPACE)
    card = class_source(source, "class BoardCardItem", "\n\nclass BoardView")
    assert 'fields["territory"] = QRectF(l + 12, bottom - 66' in card
    assert 'fields["leadership"] = QRectF(l + 12, bottom - 42' in card
    assert 'fields["departments"] = QRectF(l + 12 + col_w + gap, bottom - 42' in card
    assert 'fields["groups"] = QRectF(l + 12 + (col_w + gap) * 2, bottom - 42' in card
    assert 'self._draw_chip(painter, field_rect.adjusted(0, 0, 0, -1), label' in card


def test_global_theme_uses_shared_rounded_controls_for_fields_and_buttons():
    theme = read(THEME)
    assert "QLineEdit, QTextEdit, QPlainTextEdit, QComboBox" in theme
    assert "QDoubleSpinBox" in theme
    assert "QPushButton, QToolButton" in theme
    assert "border-radius: 7px" in theme
    assert "QPushButton:pressed" in theme


def test_atlas_hybrid_cards_have_dedicated_layouts_for_every_semantic_type():
    source = read(WORKSPACE)
    card = class_source(source, "class BoardCardItem", "\n\nclass BoardView")
    for card_type in ("Персонаж", "Локация", "Событие", "Предмет", "Организация", "Крафт", "Страница", "Заметка"):
        assert f'self.card_type == "{card_type}"' in card
    for method in ("def _interactive_field_rects", "def title_hit_rect", "def _draw_card_outline", "def _draw_photo", "def _cached_linked_pixmap"):
        assert method in card
    for field in ("ingredient_values", "territory", "rarity", "date", "region", "bookmark"):
        assert field in card
    assert "СТРАНИЦА · ПРЕВЬЮ" in card


def test_board_select_and_move_mode_uses_soft_persistent_checked_state():
    panel = read(TOOL_PANEL)
    theme = read(THEME)
    board_controls = panel.split("def _build_board_controls", 1)[1].split("def _build_map_controls", 1)[0]
    assert 'select_button.setProperty("modeAction", True)' in board_controls
    assert "select_button.setChecked(True)" in board_controls
    assert 'QToolButton[toolAction="true"][modeAction="true"]:checked' in theme
    rule = theme.split('QToolButton[toolAction="true"][modeAction="true"]:checked {{', 1)[1].split("}}", 1)[0]
    assert "background: {panel_alt}" in rule
    assert "border: 1px solid {selected_border}" in rule
    assert "border-bottom" not in rule


def test_toolbar_fields_match_font_size_and_chevrons_have_full_arrow_cells():
    panel = read(TOOL_PANEL)
    theme = read(THEME)
    assert "TOOLBAR_CONTROL_WIDTH = 152" in panel
    assert "TOOLBAR_CONTROL_SIZE = QSize(TOOLBAR_CONTROL_WIDTH, TOOLBAR_CONTROL_HEIGHT)" in panel
    assert panel.count("setFixedSize(TOOLBAR_CONTROL_SIZE)") >= 4
    assert "TOOLBAR_ARROW_CELL_WIDTH = 32" in panel
    assert 'QComboBox#paragraphStyleCombo::drop-down' in theme
    assert "width: 32px; border: none; border-left: 1px solid {control_border};" in theme
    combo = class_source(panel, "class ToolbarComboBox", "\n\nclass FontSizeControl")
    assert "def paintEvent(self, event) -> None:" in combo
    assert "AlignVCenter" in combo
    assert "self.currentText()" in combo
    assert "arrow_rect = QRect(self.width() - arrow_width - 1" in combo
    assert "QStyle.SubControl.SC_ComboBoxArrow" not in combo
    assert "def sizeHint(self) -> QSize" in panel
    assert "def minimumSizeHint(self) -> QSize" in panel
    assert "self.setFixedSize(TOOLBAR_CONTROL_SIZE)" in panel
    assert "painter.drawRoundedRect(self.rect().adjusted(0.5, 0.5, -0.5, -0.5), 2.0, 2.0)" in panel


def test_world_objects_export_drag_mime_from_both_world_views():
    world = read(WORLD_PANEL)
    assert 'WORLD_OBJECT_MIME_TYPE = "application/x-writerworld-world-object"' in world
    assert "class DraggableWorldListWidget(QListWidget)" in world
    assert "def mimeData(self, items) -> QMimeData" in world
    assert "self.list_view = DraggableWorldListWidget()" in world
    assert "self.grid_view = DraggableWorldListWidget()" in world
    assert world.count("setDragEnabled(False)") >= 3
    assert world.count("ItemIsDragEnabled") >= 2
    widget = class_source(world, "class DraggableWorldListWidget", "\n\nclass WorldObjectPreview")
    assert "QApplication.startDragDistance()" in widget
    assert "def mousePressEvent(self, event: QMouseEvent)" in widget
    assert "def mouseMoveEvent(self, event: QMouseEvent)" in widget
    assert "def mouseReleaseEvent(self, event: QMouseEvent)" in widget


def test_world_objects_can_be_dropped_on_board_as_linked_cards():
    source = read(WORKSPACE)
    board_view = class_source(source, "class BoardView", "\n\nclass BoardConnectionItem")
    board_widget = source[source.index("class BoardWidget"):]
    assert "WORLD_OBJECT_MIME_TYPE" in board_view
    assert "world_object_drop_requested = Signal(int, QPointF)" in board_view
    assert "self.view.world_object_drop_requested.connect(self.add_world_object_card)" in board_widget
    assert "linked_object_type=\"world\"" in board_widget
    assert "linked_object_id=int(object_id)" in board_widget
    assert "category_to_card_type" in board_widget
    assert "on_open_world_object=self.world_object_open_requested.emit" in board_widget


def test_world_object_links_insert_into_pages_and_open_the_source_object():
    paged = read(PAGED)
    workspace = read(WORKSPACE)
    root = read(ROOT / "writer_world" / "ui" / "workspace_root.py")
    assert "window.wwInsertWorldObjectLinkAt" in paged
    assert "float(position.x()) / zoom" in paged
    assert "float(position.y()) / zoom" in paged
    assert "writerworld-object://" in paged
    assert "requestOpenWorldObject" in paged
    assert "worldObjectOpened = Signal(int)" in paged
    assert "self.bridge.worldObjectOpened.connect(self.world_object_open_requested.emit)" in paged
    assert "editor.world_object_open_requested.connect(self.world_object_open_requested.emit)" in workspace
    assert "self.editor_tabs.world_object_open_requested.connect(self.open_object)" in root


def test_empty_page_placeholder_is_visible_and_updates_after_editing():
    paged = read(PAGED)
    assert '.ww-page-content.ww-empty::before' in paged
    assert 'content: "Начните писать здесь…"' in paged
    assert 'class="ww-page-content ww-empty"' in paged
    assert "function updateEmptyPlaceholders()" in paged
    assert "body.classList.toggle('ww-empty', !hasRealContent(body))" in paged
    assert "updateEmptyPlaceholders(); schedulePaginate(); saveSelection(); notifyEdited();" in paged


def test_vertical_toolbar_uses_micro_split_buttons_for_bullets_and_numbering():
    panel = read(TOOL_PANEL)
    theme = read(THEME)
    assert "MICRO_MENU_BUTTON_SIZE = QSize(28, 28)" in panel
    assert 'button.setProperty("compactMicroMenu", True)' in panel
    assert 'button.setProperty("menuArrowCell", 10)' in panel
    assert 'QToolButton[toolAction="true"][compactMicroMenu="true"]::menu-button' in theme
    assert "width: 10px; margin: 2px 0;" in theme
    assert "button.setIconSize(QSize(14, 14))" in panel
    assert '"bullet"' in panel and '"numbered"' in panel


def test_vertical_toolbar_keeps_matching_compact_separator_count():
    panel = read(TOOL_PANEL)
    assert "compact_separator_by_source = {" in panel
    assert "zip(self._separators, self._compact_separators)" in panel
    compact = panel.split("def _build_compact_controls", 1)[1].split("def _enforce_editor_control_geometry", 1)[0]
    assert compact.count("self._add_compact_separator()") == 5


def test_paragraph_style_label_has_room_before_the_dropdown_arrow():
    panel = read(TOOL_PANEL)
    theme = read(THEME)
    assert 'style.setObjectName("paragraphStyleCombo")' in panel
    assert "style.setMinimumContentsLength(0)" in panel
    assert "font-size: 8.5pt; padding: 1px 38px 1px 8px;" in theme
    assert "QComboBox#paragraphStyleCombo::drop-down" in theme


def test_editor_tabs_have_no_stray_top_border_under_the_tool_palette():
    workspace = read(WORKSPACE)
    root = read(ROOT / "writer_world" / "ui" / "workspace_root.py")
    theme = read(THEME)
    assert 'self.setObjectName("editorTabs")' in workspace
    assert 'QTabWidget#editorTabs::pane {{ border: 0; background: transparent; }}' in theme
    assert 'host.setFrameShape(QFrame.Shape.NoFrame)' in root
    assert 'host.setLineWidth(0)' in root
    assert 'host.setMidLineWidth(0)' in root


def test_tool_palette_and_scroll_area_have_no_docked_frame_or_scroll_border():
    panel = read(TOOL_PANEL)
    palette = read(ROOT / "writer_world" / "ui" / "tool_palette.py")
    theme = read(THEME)
    assert 'self._scroll_area.setFrameShape(QFrame.Shape.NoFrame)' in panel
    assert 'self._scroll_area.setLineWidth(0)' in panel
    assert 'self._frame.setFrameShape(QFrame.Shape.NoFrame)' in palette
    assert 'self._frame.setLineWidth(0)' in palette
    assert 'QScrollArea#toolsScrollArea::viewport' in theme
    assert 'QWidget#toolsContent {{ background: transparent; border: 0;' in theme


def test_toolbar_custom_painters_import_color_and_always_end_painter():
    panel = read(TOOL_PANEL)
    assert "from PySide6.QtGui import QByteArray, QFontDatabase" not in panel
    assert "QColor" in panel.split("from PySide6.QtGui import", 1)[1].split("from PySide6.QtSvg", 1)[0]
    assert panel.count("finally:\n            painter.end()") >= 4
    assert "class ToolbarComboBox(QComboBox)" in panel
    assert "class OutlinedToolButton(QToolButton)" in panel


def test_first_run_uses_yellow_default_and_custom_accent_is_shared_with_graphics():
    theme = read(THEME)
    first_run = read(ROOT / "writer_world" / "ui" / "first_run.py")
    run = read(ROOT / "run.py")
    workspace = read(WORKSPACE)
    map_source = read(ROOT / "writer_world" / "ui" / "map_workspace.py")
    root = read(ROOT / "writer_world" / "ui" / "workspace_root.py")
    assert 'DEFAULT_ACCENT = PRESET_ACCENTS["Жёлтый"]' in theme
    assert 'self._choose_preset("Жёлтый", self.accent)' in first_run
    assert 'PRESET_ACCENTS["Жёлтый"]' in run
    assert 'app.setProperty("writerWorldSavedAccent", saved_accent)' in theme
    assert 'app.setProperty("writerWorldAccent", effective_accent)' in theme
    assert "current_accent_color()" in workspace
    assert "current_accent_color()" in map_source
    assert "current_accent_color()" in root


def test_pages_tree_selection_covers_branch_area_and_row_end():
    source = read(ROOT / "writer_world" / "ui" / "pages_panel.py")
    delegate = class_source(source, "class PagesItemDelegate", "\n\nclass DraggablePagesTree")
    tree = class_source(source, "class DraggablePagesTree", "\n\nclass PagesPanel")
    assert "def initStyleOption(self, option, index) -> None:" in delegate
    assert "super().initStyleOption(option, index)" in delegate
    assert "State_Selected" in delegate
    assert "State_HasFocus" in delegate
    assert "State_KeyboardFocusChange" in delegate
    assert "setItemDelegate(PagesItemDelegate(self))" in source
    assert "SelectionBehavior.SelectRows" in source
    assert "def drawRow(self, painter, option, index) -> None:" in tree
    assert "def drawBranches(self, painter, rect, index) -> None:" in tree
    assert "drawRoundedRect(row_rect" in tree
    theme = read(ROOT / "writer_world" / "theme.py")
    assert "QTreeWidget::item:selected, QTreeWidget::item:selected:!active" in theme
    assert "QTreeWidget {{ show-decoration-selected: 0; }}" in theme
    assert "background: transparent; color: {text}; border: none; border-radius: 0;" in theme
    assert "QListWidget::item:selected {{" in theme
    assert "painter.setClipRect(rect)" not in tree
    assert "branch_surface" not in tree
    assert "from ..theme import current_accent_color" in source
    assert "setFocusPolicy(Qt.FocusPolicy.NoFocus)" not in source


def test_pages_tree_rejects_drop_into_current_parent_folder():
    source = read(ROOT / "writer_world" / "ui" / "pages_panel.py")
    tree = class_source(source, "class DraggablePagesTree", "\n\nclass PagesPanel")
    assert 'if source_row["parent_id"] == target_id:' in tree
    assert 'panel.status_message.emit("Элемент уже находится в этой папке.")' in tree
    assert "event.ignore()" in tree
    assert "normalized_index == source_index" in tree


def test_editor_tabs_use_neutral_custom_close_buttons():
    workspace = read(WORKSPACE)
    tabs = class_source(workspace, "class EditorTabs", "\n\nclass ObjectEditor")
    theme = read(THEME)
    assert "self.setTabsClosable(False)" in tabs
    assert "self._install_tab_close_button(index, editor)" in tabs
    assert 'button.setObjectName("editorTabClose")' in tabs
    assert "QToolButton#editorTabClose:hover" in theme
    assert "QToolButton#editorTabClose:pressed" in theme
    close_rule = theme.split("QToolButton#editorTabClose {{", 1)[1].split("}}", 1)[0]
    assert "background: transparent" in close_rule
    assert "red" not in close_rule.lower()


def test_project_open_validates_new_database_before_switching_existing_project():
    source = read(ROOT / "writer_world" / "main_window.py")
    load = source.split("    def load_project(", 1)[1].split("    def close_project(", 1)[0]
    assert load.index("new_db = ProjectDatabase(target)") < load.index("self.workspace.set_database(new_db)")
    assert "previous_db.close()" in load
    assert "self._restore_project_ui(previous_db, previous_path)" in load
    assert "previous_recent" in load


def test_closing_project_restores_views_when_commit_or_detach_fails():
    source = read(ROOT / "writer_world" / "main_window.py")
    close = source.split("    def close_project(", 1)[1].split("    def save_all(", 1)[0]
    assert "current_db.close()" in close
    assert "self._restore_project_ui(current_db, current_path)" in close
    assert "return" in close


def test_new_board_cards_use_readable_atlas_dimensions():
    storage = read(ROOT / "writer_world" / "storage.py")
    workspace = read(WORKSPACE)
    assert '(board_id, card_type, title, x, y, 360, 230)' in storage
    assert "MIN_WIDTH = 320" in workspace
    assert "MIN_HEIGHT = 220" in workspace


def test_organization_card_has_flat_bottom_and_separated_click_targets():
    source = read(WORKSPACE)
    card = class_source(source, "class BoardCardItem", "\n\nclass BoardView")
    assert "path.lineTo(r - cut, b); path.lineTo(l + cut, b)" in card
    assert 'fields["short_description"] = QRectF(detail_x, t + 68, detail_w, max(22.0, h - 142))' in card
    assert 'fields["territory"] = QRectF(l + 12, bottom - 66, w - 24, 16)' in card
    assert 'fields["leadership"] = QRectF(l + 12, bottom - 42, col_w, 22)' in card
    assert 'fields["departments"] = QRectF(l + 12 + col_w + gap, bottom - 42, col_w, 22)' in card
    assert 'fields["groups"] = QRectF(l + 12 + (col_w + gap) * 2, bottom - 42, col_w, 22)' in card


def test_event_date_rail_is_wide_enough_for_short_dates():
    source = read(WORKSPACE)
    card = class_source(source, "class BoardCardItem", "\n\nclass BoardView")
    assert 'rail_w = 82.0' in card
    assert 'fields["date"] = QRectF(l + 9, t + 16, rail_w - 18, 44)' in card
    assert 'QPointF(left + 88, top + 8)' in card
    assert 'narrative = QRectF(left + 96, top + 11' in card


def test_editor_tab_strip_and_docked_palette_have_no_native_separator_frames():
    workspace = read(WORKSPACE)
    palette = read(ROOT / "writer_world" / "ui" / "tool_palette.py")
    root = read(ROOT / "writer_world" / "ui" / "workspace_root.py")
    theme = read(THEME)
    tabs = class_source(workspace, "class EditorTabs", "\n\nclass ObjectEditor")
    assert 'self.setObjectName("editorTabs")' in tabs
    assert 'QTabWidget#editorTabs::pane { border: 0; background: transparent; margin: 0; padding: 0; }' in tabs
    assert 'self._frame.setFrameShape(QFrame.Shape.NoFrame)' in palette
    assert 'self._frame.setContentsMargins(0, 0, 0, 0)' in palette
    assert 'host.setFrameShape(QFrame.Shape.NoFrame)' in root
    assert 'QFrame#toolPaletteFrame[paletteDocked="true"]' in theme
    assert 'QFrame#toolDockHost_top, QFrame#toolDockHost_bottom' in theme


def test_vertical_toolbar_reserves_distinct_arrow_cells_for_style_and_list_controls():
    panel = read(TOOL_PANEL)
    theme = read(THEME)
    compact = panel.split("def _build_compact_controls", 1)[1].split("def _enforce_editor_control_geometry", 1)[0]
    assert 'style.setProperty("menuArrowCell", 12)' in compact
    assert 'alignment.setProperty("menuArrowCell", 12)' in compact
    assert 'button.setProperty("menuArrowCell", 10)' in panel
    assert 'button.setIconSize(QSize(14, 14))' in panel
    assert 'QToolButton[toolAction="true"][compactMenu="true"]::menu-button' in theme
    assert 'QToolButton[toolAction="true"][compactMicroMenu="true"]::menu-button' in theme
    assert 'padding: 0 12px 0 1px; text-align: left;' in theme


def test_world_header_uses_shared_toolbar_style_vector_icons():
    world = read(WORLD_PANEL)
    tools = read(TOOL_PANEL)
    assert 'from .tool_panel import make_tool_icon' in world
    assert 'make_tool_icon("search")' in world
    assert 'make_tool_icon("list")' in world
    assert 'make_tool_icon("cards")' in world
    assert world.count('setIconSize(QSize(18, 18))') >= 3
    assert 'self.list_button.setText("☷")' not in world
    assert 'self.grid_button.setText("▦")' not in world
    assert 'def make_tool_icon(name: str) -> QIcon:' in tools
    for name in ('"search":', '"list":', '"cards":'):
        assert name in tools
    assert 'QIcon.State.On, checked_color' in tools
    assert 'checked_color = "#F4F7FA" if dark else "#29313B"' in tools


def test_pagination_split_restores_the_caret_in_the_moved_text_fragment():
    paged = read(PAGED)
    assert "function textOffsetWithin(root, node, offset)" in paged
    assert "function textPointWithin(root, offset)" in paged
    assert "function restoreSelectionAfterSplit(block, continuation, splitOffset, snapshot)" in paged
    assert "pendingSplitSelections.set(continuation" in paged
    assert "restorePendingSplitSelection(tail)" in paged
    assert "preserved.startContainer.isConnected" not in paged


def test_underflow_checks_fit_with_a_clone_before_moving_a_live_caret_node():
    paged = read(PAGED)
    method = paged.split("function tryPullNextBlock(body, nextBody) {", 1)[1].split("function pullUnderflow()", 1)[0]
    assert "const probe = first.cloneNode(true)" in method
    assert "const fits = bodyFits(body)" in method
    assert "if (!fits) return false" in method
    assert "body.appendChild(first)" in method
    assert "nextBody.insertBefore(first" not in method


def test_toolbar_controls_paint_high_contrast_outlines_and_neutral_checked_icons():
    tools = read(TOOL_PANEL)
    theme = read(THEME)
    assert 'normal_color = "#D4DEE9" if dark else "#485462"' in tools
    assert 'checked_color = "#F4F7FA" if dark else "#29313B"' in tools
    assert 'painter.drawRoundedRect(self.rect().adjusted(0.5, 0.5, -0.5, -0.5), 5, 5)' in tools
    assert 'def _control_border(*, hover: bool = False)' in tools
    assert 'border: 1px solid {control_border}; border-radius: 5px;' in theme


def test_whole_block_moves_preserve_live_selection_and_do_not_delete_active_empty_paragraph():
    paged = read(PAGED)
    assert "function selectionTouches(node)" in paged
    assert "function captureLiveSelectionWithin(root)" in paged
    assert "function restoreLiveSelection(snapshot)" in paged
    assert "!selectionTouches(node)" in paged
    assert "const selectionSnapshot = captureLiveSelectionWithin(last)" in paged
    assert "restoreLiveSelection(selectionSnapshot)" in paged
    assert "const selectionSnapshot = captureLiveSelectionWithin(first)" in paged


def test_optional_browser_smoke_covers_enter_at_page_boundary():
    smoke = read(ROOT / "tests" / "pagination_browser_smoke.py")
    assert 'page.keyboard.press("Enter")' in smoke
    assert "separateParagraph" in smoke
    assert "test_continuous_typing_across_page_break" in smoke
    assert "test_page_count_shrinks_after_deleting_large_tail" in smoke



def test_new_page_creation_opens_the_page_and_centers_dialog_over_main_window():
    pages = read(ROOT / "writer_world" / "ui" / "pages_panel.py")
    create = pages.split("    def _create(self, node_type: str) -> None:", 1)[1].split("    def _context_menu", 1)[0]
    assert "dialog_parent = self.window()" in create
    assert "new_id = self.db.create_page(clean_title, node_type, self._target_parent())" in create
    assert "self.refresh(new_id)" in create
    assert 'if node_type == "page":' in create
    assert "self.open_page_requested.emit(int(new_id))" in create
    assert "StudioMessageDialog.warning(dialog_parent" in create


def test_toolbar_combo_popup_has_explicit_palette_and_legible_item_metrics():
    theme = read(THEME)
    panel = read(TOOL_PANEL)
    assert 'popup.setObjectName("toolbarComboPopupView")' in panel
    assert "QAbstractItemView#toolbarComboPopupView" in theme
    assert "QAbstractItemView#toolbarComboPopupView::item" in theme
    assert "popup.viewport().setPalette(popup_palette)" in theme
    assert "QPalette.ColorRole.HighlightedText" in theme


def test_toolbar_chevrons_share_a_larger_readable_geometry():
    panel = read(TOOL_PANEL)
    assert "self.up_button.setFixedSize(18, 14)" in panel
    assert "self.down_button.setFixedSize(18, 14)" in panel
    assert "half_width=4.0, half_height=2.35" in panel
    assert "half_width=4.2, half_height=2.6" in panel


def test_editor_tab_base_line_is_disabled_in_qt_and_stylesheet():
    workspace = read(WORKSPACE)
    theme = read(THEME)
    tabs = class_source(workspace, "class EditorTabs", "\n\nclass ObjectEditor")
    assert 'self.tabBar().setObjectName("editorTabBar")' in tabs
    assert "self.tabBar().setDrawBase(False)" in tabs
    assert "QTabBar#editorTabBar" in theme
    assert "QTabBar::base {{ border: 0; background: transparent; }}" in theme


def test_world_categories_start_explicit_qt_drags_with_world_object_mime():
    source = read(WORLD_PANEL)
    widget = class_source(source, "class DraggableWorldListWidget", "\n\nclass WorldObjectPreview")
    assert "def _start_world_drag(self, item: QListWidgetItem)" in widget
    assert "drag = QDrag(self)" in widget
    assert "drag.setMimeData(mime)" in widget
    assert "drag.exec(Qt.DropAction.CopyAction)" in widget
    assert "QApplication.startDragDistance()" in widget
    assert "self.setDragEnabled(False)" in widget
    assert "WORLD_OBJECT_MIME_TYPE" in widget
    assert "SelectionMode.SingleSelection" in source


def test_board_connection_start_preview_and_release_share_screen_space_anchor_hit_testing():
    source = read(WORKSPACE)
    board = class_source(source, "class BoardView", "\n\nclass BoardConnectionItem")
    assert "def _anchor_hit_at(" in board
    assert "radius = 14.0" in board
    assert "self._anchor_hit_at(viewport_position, exclude_card_id=source_id)" in board
    assert "hit = self._anchor_hit_at(event.position().toPoint())" in board
    assert "end = hit[0].anchor_scene_point(hit[1]) if hit else" in board
    assert "self.connection_requested.emit(source_id, target_card.card_id, source_anchor, target_anchor)" in board


def test_world_drop_is_supported_by_both_board_and_document_targets():
    board = read(WORKSPACE)
    editor = read(PAGED)
    assert "self.view.world_object_drop_requested.connect(self.add_world_object_card)" in board
    assert "def add_world_object_card(self, object_id: int, scene_position: QPointF)" in board
    assert "def _valid_world_object_drop(self, event)" in editor
    assert "def dropEvent(self, event: QDropEvent)" in editor
    assert "window.wwInsertWorldObjectLinkAt(" in editor
    assert "writerworld-object://" in editor


def test_reverse_board_arrows_are_separated_and_connections_refresh_on_add_delete():
    source = read(WORKSPACE)
    connection = class_source(source, "class BoardConnectionItem", "\n\nclass BoardWidget")
    board = source.split("class BoardWidget", 1)[1]
    assert "has_reverse = any(" in connection
    assert "lane_offset = 12.0" in connection
    assert "normal = QPointF(-uy, ux)" in connection
    assert "self._refresh_connections()" in board.split("def _add_connection", 1)[1].split("def add_card", 1)[0]
    assert "self._refresh_connections()" in board.split("def _delete_connection", 1)[1].split("def zoom", 1)[0]



def test_qwebengine_fit_uses_widget_geometry_not_a_nonexistent_viewport_method():
    workspace = read(WORKSPACE)
    editor = class_source(workspace, "class DocumentEditor", "\n\nclass EditorTabs")
    fit = editor.split("def _fit_view_to_page(self) -> None:", 1)[1].split("def refresh_theme", 1)[0]
    assert "view.contentsRect()" in fit
    assert "view.viewport()" not in fit
    assert "QWebEngineView is a QWidget" in fit
    assert "def showEvent(self, event) -> None:" in editor
    assert "QTimer.singleShot(0, self._fit_view_to_page)" in editor


def test_toolbar_buttons_and_font_stepper_always_paint_accessible_outlines():
    tools = read(TOOL_PANEL)
    button = class_source(tools, "class OutlinedToolButton", "\n\n\nclass ToolPanel")
    stepper = class_source(tools, "class ChevronButton", "\n\nclass ToolbarComboBox")
    font_size = class_source(tools, "class FontSizeControl", "\n\nclass OutlinedToolButton")
    assert "painter.drawRoundedRect(self.rect().adjusted(0.5, 0.5, -0.5, -0.5), 4.5, 4.5)" in button
    assert "if self.menu() is not None:" in button
    assert "painter.drawRoundedRect(self.rect().adjusted(0.5, 0.5, -0.5, -0.5), 2.0, 2.0)" in stepper
    assert "divider_x = self.unit_label.geometry().left() - 2" in font_size
    assert "painter.drawLine(divider_x, 6, divider_x, self.height() - 7)" in font_size


def test_light_theme_palette_is_high_contrast_and_refreshes_rasterized_icons():
    theme = read(THEME)
    main = read(ROOT / "writer_world" / "main_window.py")
    assert 'text = "#252525"' in theme
    assert 'muted = "#666666"' in theme
    assert 'control_border = "#687482" if dark else "#858585"' in theme
    assert 'app.setProperty("writerWorldControlBorder",' in theme
    update = main.split("def _update_theme(self) -> None:", 1)[1].split("def reset_layout", 1)[0]
    assert "self.tools_panel.refresh_theme_icons()" in update
    assert "self.world_panel.refresh_theme_icons()" in update
    assert "self.workspace.refresh_theme()" in update


def test_world_drag_preserves_clicks_and_has_real_targets_for_editor_and_board():
    world = read(WORLD_PANEL)
    widget = class_source(world, "class DraggableWorldListWidget", "\n\nclass WorldObjectPreview")
    assert "DragDropMode.NoDragDrop" in widget
    assert "self._drag_press_item = item" in widget
    assert "self._clear_drag_press()" in widget
    assert "self._start_world_drag(item)" in widget
    # Qt 6.12 exposes NoDragDrop (not NoDrag) in the PySide6 enum.
    assert world.count("QAbstractItemView.DragDropMode.NoDragDrop") == 3
    assert "QAbstractItemView.DragDropMode.NoDrag)" not in world
    board = read(WORKSPACE)
    paged = read(PAGED)
    assert "self.viewport().setAcceptDrops(True)" in board
    assert "def dropEvent(self, event) -> None:" in board
    assert "def _valid_world_object_drop(self, event)" in paged
    assert "window.wwInsertWorldObjectLinkAt(" in paged


def test_board_cards_keep_atlas_silhouettes_with_common_refined_surface():
    source = read(WORKSPACE)
    card = class_source(source, "class BoardCardItem", "\n\nclass BoardView")
    assert "self._draw_card_outline(painter, rect, paper, QColor(\"#A5B1BE\"))" in card
    assert "inner_path = self._card_outline_path(rect.adjusted(2.5, 2.5, -2.5, -2.5))" in card
    assert "drawPath(self._card_outline_path(rect.adjusted(1.7, 1.7, -1.7, -1.7)))" in card
    assert "drawPath(self._card_outline_path(rect.adjusted(1.8, 1.8, -1.8, -1.8)))" in card
    for marker in ("ПЕРСОНАЖ", "ПЕРИОД", "ТЕРРИТОРИЯ / ВЛИЯНИЕ", "СТРАНИЦА · ПРЕВЬЮ"):
        assert marker in card


def test_map_and_webengine_canvas_refresh_with_light_dark_theme():
    map_source = read(ROOT / "writer_world" / "ui" / "map_workspace.py")
    paged = read(PAGED)
    root = read(ROOT / "writer_world" / "ui" / "workspace_root.py")
    assert "def refresh_theme(self) -> None:" in map_source
    assert '"#20252B" if dark else "#E5E5E5"' in map_source
    assert "def refresh_theme(self) -> None:" in paged
    assert 'canvas = "#20252B"' in paged
    assert 'canvas = "#E5E5E5"' in paged
    assert '"--workspace": canvas' in paged
    assert '"--scrollbar-track": scrollbar_track' in paged
    assert "self.map_workspace.refresh_theme()" in root
    assert "self.editor_tabs.refresh_theme()" in root


def test_dialogs_use_app_chrome_except_native_explorer_file_pickers():
    dialogs = read(ROOT / "writer_world" / "ui" / "dialogs.py")
    main = read(ROOT / "writer_world" / "main_window.py")
    root_source = read(ROOT / "writer_world" / "ui" / "workspace_root.py")
    workspace = read(WORKSPACE)
    assert "Qt.WindowType.FramelessWindowHint" in dialogs
    assert "class FramelessDialog(QDialog)" in dialogs
    assert "QFileDialog.getOpenFileName(" in dialogs
    assert "QFileDialog.Option(0)" in dialogs
    board_editor = class_source(workspace, "class BoardCardEditorDialog", "\n\nclass ObjectEditor")
    object_editor = class_source(workspace, "class ObjectEditor", "\n\nCARD_COLORS")
    assert "Qt.WindowType.Window" in board_editor
    assert "class BoardCardEditorDialog(FramelessDialog)" in board_editor
    assert "self.install_title_bar(layout)" in board_editor
    assert "self.setModal(False)" in board_editor
    assert "values_changed = Signal(str, str)" in board_editor
    assert "self._change_timer.timeout.connect(self.flush_changes)" in board_editor
    assert "Qt.WindowType.Window" in object_editor
    assert "class ObjectEditor(FramelessDialog)" in object_editor
    assert "self.install_title_bar(layout)" in object_editor
    assert "self.setModal(False)" in object_editor
    assert "def close_floating_editors(self)" in root_source
    assert "self.workspace.close_floating_editors()" in main


def test_toolbar_inline_format_commands_follow_explicit_checked_state():
    tools = read(ROOT / "writer_world" / "ui" / "tool_panel.py")
    workspace_root = read(ROOT / "writer_world" / "ui" / "workspace_root.py")
    paged = read(PAGED)
    assert "formatting_action_requested = Signal(str, bool)" in tools
    assert "self.formatting_action_requested.emit(action_key, bool(checked))" in tools
    assert "self.workspace.apply_formatting_action" in read(ROOT / "writer_world" / "main_window.py")
    assert "def apply_formatting_action(self, action: str, enabled: bool)" in workspace_root
    assert "window.wwSetInlineFormat" in paged
    assert "if (current !== desired) succeeded = document.execCommand(command, false, null);" in paged


def test_board_view_handles_delete_for_selected_cards_and_connections():
    from pathlib import Path

    source = (Path(__file__).parents[1] / "writer_world" / "ui" / "workspace.py").read_text(encoding="utf-8")
    board_view = source.split("class BoardView(QGraphicsView):", 1)[1].split("class BoardConnectionItem", 1)[0]
    assert "Qt.Key.Key_Delete" in board_view
    assert "self.scene().selectedItems()" in board_view
    assert "item.on_delete(item)" in board_view
