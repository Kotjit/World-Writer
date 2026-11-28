from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def test_toolbar_combo_icons_restored():
    source = (ROOT / "writer_world/ui/tool_panel.py").read_text(encoding="utf-8")
    assert "selected_icon = self.itemIcon(self.currentIndex())" in source
    assert 'self.icon_label.setObjectName("fontSizeControlIcon")' in source
    assert 'style.addItem(_make_icon(style_item_icons[value]), label, value)' in source
    for key in ("font_family", "font_size", "style_normal", "style_heading1", "style_heading2", "style_heading3", "style_quote"):
        assert f'"{key}":' in source

def test_map_selection_outline_is_around_pin_not_caption():
    source = (ROOT / "writer_world/ui/map_workspace.py").read_text(encoding="utf-8")
    assert "painter.drawEllipse(QRectF(-14, -31, 28, 32))" in source
    assert "painter.drawRoundedRect(\n                    QRectF(-self._expanded_width() / 2 - 2, -73" not in source
