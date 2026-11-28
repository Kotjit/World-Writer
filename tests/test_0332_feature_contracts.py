from pathlib import Path

ROOT = Path(__file__).parents[1]


def test_map_right_click_offers_create_marker_action():
    source = (ROOT / "writer_world/ui/map_workspace.py").read_text(encoding="utf-8")
    assert 'menu.addAction("Создать метку")' in source
    assert 'self.add_marker_requested.emit(self.mapToScene(event.pos()))' in source


def test_map_pin_is_compact_until_hover_and_expanded_text_contrasts_with_fill():
    source = (ROOT / "writer_world/ui/map_workspace.py").read_text(encoding="utf-8")
    assert "self.setAcceptHoverEvents(True)" in source
    assert "def hoverEnterEvent(self, event)" in source
    assert "def hoverLeaveEvent(self, event)" in source
    assert 'return QRectF(-11, -32, 22, 35)' in source
    assert "_contrasting_text_color(accent)" in source
    assert 'data.get("coordinate_anchor") != "tip"' in source
    assert '"coordinate_anchor": "tip"' in source


def test_connection_label_uses_contrast_color_for_the_selected_color():
    source = (ROOT / "writer_world/ui/map_workspace.py").read_text(encoding="utf-8")
    assert "class MapConnectionLabelItem(QGraphicsSimpleTextItem)" in source
    assert "_contrasting_text_color(self.background_color)" in source


def test_editor_context_menu_exposes_add_blank_page():
    source = (ROOT / "writer_world/ui/paged_editor.py").read_text(encoding="utf-8")
    assert 'menu.addAction("Добавить пустую страницу")' in source
    assert 'self.page().runJavaScript("window.wwAddEmptyPage();")' in source


def test_editor_preserves_manual_blank_pages_in_saved_content_and_pagination():
    source = (ROOT / "writer_world/ui/paged_editor.py").read_text(encoding="utf-8")
    assert "window.wwAddEmptyPage = function()" in source
    assert "data-ww-manual-page-break" in source
    assert "data-ww-page-break-after-manual" in source
    assert "last.dataset.wwKeepEmpty === '1'" in source
    assert "pages[i].dataset.wwKeepEmpty === '1'" in source
