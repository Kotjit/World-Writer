from pathlib import Path
import os
import pytest

ROOT = Path(__file__).resolve().parents[1]


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_light_mode_replaces_saved_accent_before_building_qss():
    source = read("writer_world/theme.py")
    assert 'LIGHT_THEME_ACCENT = "#737D87"' in source
    current = source[source.index("def current_accent_color("):source.index("def make_stylesheet(")]
    assert 'app.property("writerWorldEffectiveAccent")' in current
    assert 'app.property("writerWorldSavedAccent")' not in current
    apply = source[source.index("def apply_theme("):]
    assert 'app.setProperty("writerWorldSavedAccent", saved_accent)' in apply
    assert 'app.setProperty("writerWorldAccent", effective_accent)' in apply
    assert 'effective_accent = saved_accent if is_dark else LIGHT_THEME_ACCENT' in apply


def test_light_stylesheet_and_drawn_accents_are_theme_neutral():
    theme = read("writer_world/theme.py")
    assert 'app.setProperty("writerWorldEffectiveAccent", effective_accent)' in theme
    assert 'app.setStyleSheet(make_stylesheet(effective_accent, is_dark))' in theme
    # Every custom-drawn accent surface uses this shared theme-aware accessor.
    for rel in (
        "writer_world/ui/workspace.py",
        "writer_world/ui/map_workspace.py",
        "writer_world/ui/tool_panel.py",
        "writer_world/ui/pages_panel.py",
        "writer_world/ui/workspace_root.py",
    ):
        assert "current_accent_color()" in read(rel), rel


def test_runtime_light_theme_ignores_saved_pink_but_dark_theme_keeps_it():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    from writer_world.theme import apply_theme, current_accent_color, LIGHT_THEME_ACCENT

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    apply_theme(app, "#FF69B4", dark=False)
    assert current_accent_color().name().lower() == LIGHT_THEME_ACCENT.lower()
    assert str(app.property("writerWorldAccent")).lower() == LIGHT_THEME_ACCENT.lower()
    assert str(app.property("writerWorldSavedAccent")).lower() == "#ff69b4"
    assert "#ff69b4" not in app.styleSheet().lower()

    apply_theme(app, "#FF69B4", dark=True)
    assert current_accent_color().name().lower() == "#ff69b4"
    assert str(app.property("writerWorldAccent")).lower() == "#ff69b4"
    assert "#ff69b4" in app.styleSheet().lower()


def test_welcome_screen_has_recent_projects_and_project_actions():
    source = read("writer_world/ui/welcome.py")
    assert "class WelcomeWidget(QWidget)" in source
    assert "recent_project_requested = Signal(str)" in source
    assert 'self.setObjectName("welcomeRoot")' in source
    assert 'self.recent_scroll.setObjectName("welcomeRecentScroll")' in source
    assert "Недавние проекты" in source
    assert "def set_recent_projects(" in source
    assert "def recent_projects(" in source
    assert "welcomeBrandMark" not in source
    assert "акцент" not in source.lower()
    welcome_refresh = source.split("def refresh_theme(", 1)[1].split("@staticmethod", 1)[0]
    assert "current_accent_color" not in welcome_refresh
    assert "PRESET_ACCENTS" not in welcome_refresh
    assert 'self.welcome.refresh_theme(self.dark_mode)' in read("writer_world/main_window.py")


def test_recent_project_history_is_migrated_deduplicated_and_limited():
    source = read("writer_world/main_window.py")
    assert "RECENT_PROJECTS_LIMIT = 8" in source
    assert 'self.settings.value("project/recent_list", [])' in source
    assert 'self.settings.value("project/recent", "")' in source
    assert 'self.settings.setValue("project/recent_list", unique)' in source
    assert 'self.welcome.set_recent_projects(unique)' in source
    assert "def open_recent_project(self, path: str | None = None)" in source


def test_current_release_version_is_0329():
    assert 'version = "0.3.34"' in read("pyproject.toml")
    assert '__version__ = "0.3.34"' in read("writer_world/__init__.py")
