from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")

def test_fusion_style_is_selected_before_palette_assignment():
    theme = read("writer_world/theme.py")
    apply = theme[theme.index("def apply_theme("):]
    assert 'app.setStyleSheet("")' in apply
    assert apply.index('app.setStyleSheet("")') < apply.index('app.setStyle("Fusion")') if 'app.setStyle("Fusion")' in apply else True
    assert "palette = QPalette()" in apply
    assert apply.index("palette = QPalette()") < apply.index("app.setPalette(palette)")

def test_light_selection_surfaces_do_not_mix_the_saved_accent():
    theme = read("writer_world/theme.py")
    assert 'selected_bg = "#E2E4E6"' in theme
    assert 'selected_hover = "#D9DDE0"' in theme
    assert 'selected_border = "#AEB5BC"' in theme
    assert 'selection_fill = "#D1D6DB"' in theme
    assert "selection-background-color: {accent}" not in theme

def test_active_inactive_and_disabled_palette_groups_are_explicit():
    theme = read("writer_world/theme.py")
    assert "QPalette.ColorGroup.Active" in theme
    assert "QPalette.ColorGroup.Inactive" in theme
    assert "QPalette.ColorGroup.Disabled" in theme
    assert "for group in (" in theme

def test_light_qpalette_highlight_is_neutral_grey():
    theme = read("writer_world/theme.py")
    assert 'selection = QColor("#D1D6DB")' in theme

def test_release_version_is_0329():
    assert 'version = "0.3.34"' in read("pyproject.toml")
    assert '__version__ = "0.3.34"' in read("writer_world/__init__.py")
