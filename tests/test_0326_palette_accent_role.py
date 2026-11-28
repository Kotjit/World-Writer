from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_light_theme_explicitly_overrides_qt_platform_accent_role():
    source = (ROOT / "writer_world/theme.py").read_text(encoding="utf-8")
    assert 'palette_accent = QColor(LIGHT_THEME_ACCENT)' in source
    assert 'getattr(QPalette.ColorRole, "Accent", None)' in source
    assert "common_roles = common_roles + ((accent_role, palette_accent),)" in source
    assert "QPalette.ColorRole.LinkVisited" in source
    assert 'visited_link_color = QColor("#526A83")' in source


def test_apply_theme_overrides_accent_for_active_inactive_and_disabled_groups():
    source = (ROOT / "writer_world/theme.py").read_text(encoding="utf-8")
    apply = source[source.index("def apply_theme("):]
    for group in ("Active", "Inactive", "Disabled"):
        assert f"QPalette.ColorGroup.{group}" in apply
    assert "groups = (" in apply
    assert "for role, value in common_roles:" in apply


def test_light_palette_does_not_use_the_saved_accent_as_qpalette_accent():
    source = (ROOT / "writer_world/theme.py").read_text(encoding="utf-8")
    assert 'palette_accent = QColor(LIGHT_THEME_ACCENT)' in source
    assert "palette_accent = QColor(effective_accent)" in source  # Dark mode only.


def test_runtime_qpalette_accent_is_neutral_when_pyside6_is_available():
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    QtGui = pytest.importorskip("PySide6.QtGui")
    from writer_world.theme import apply_theme

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    apply_theme(app, "#FF69B4", dark=False)
    role = getattr(QtGui.QPalette.ColorRole, "Accent", None)
    if role is None:
        pytest.skip("Qt before 6.6 has no QPalette.Accent role")
    assert app.palette().color(role).name().lower() == "#737d87"
    assert app.palette().color(QtGui.QPalette.ColorRole.LinkVisited).name().lower() == "#526a83"
