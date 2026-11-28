from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

def test_font_family_combo_has_closed_field_icon():
    source = (ROOT / "writer_world/ui/tool_panel.py").read_text(encoding="utf-8")
    assert 'combo.setProperty("worldIconName", "font_family")' in source

def test_font_size_icon_is_visible():
    source = (ROOT / "writer_world/ui/tool_panel.py").read_text(encoding="utf-8")
    assert 'self.icon_label.setObjectName("fontSizeControlIcon")' in source
    assert 'self.icon_label.setVisible(True)' in source

def test_quote_removed_only_from_paragraph_style_combo():
    source = (ROOT / "writer_world/ui/tool_panel.py").read_text(encoding="utf-8")
    block = source.split('style.setObjectName("paragraphStyleCombo")', 1)[1].split('style.setMinimumWidth', 1)[0]
    assert '("Цитата", "quote")' not in block
    assert '"tool_quote"' in source or '"quote"' in source
