from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_view_menu_light_action_reaches_theme_application():
    main = read("writer_world/main_window.py")
    assert 'light_action.triggered.connect(lambda: self.set_theme(False))' in main
    assert 'def set_theme(self, dark: bool) -> None:' in main
    set_theme = main.split("    def set_theme(self, dark: bool) -> None:", 1)[1].split("    def choose_accent", 1)[0]
    assert 'self.settings.setValue("appearance/dark", dark)' in set_theme
    assert "self._update_theme()" in set_theme
    update = main.split("    def _update_theme(self) -> None:", 1)[1].split("    def reset_layout", 1)[0]
    assert "apply_theme(application, self.accent, self.dark_mode)" in update
    assert "self.workspace.refresh_theme()" in update


def test_runtime_theme_replaces_stylesheet_instead_of_appending_old_state():
    theme = read("writer_world/theme.py")
    apply = theme.split("def apply_theme(", 1)[1]
    assert 'app.setStyleSheet("")' in apply
    assert "_repolish_application_widgets(app)" in apply
    assert "style.unpolish(widget)" in theme
    assert "style.polish(widget)" in theme


def test_light_mode_neutralizes_every_public_accent_channel():
    theme = read("writer_world/theme.py")
    apply = theme.split("def apply_theme(", 1)[1]
    assert 'effective_accent = saved_accent if is_dark else LIGHT_THEME_ACCENT' in apply
    assert 'app.setProperty("writerWorldSavedAccent", saved_accent)' in apply
    assert 'app.setProperty("writerWorldAccent", effective_accent)' in apply
    assert 'app.setProperty("writerWorldEffectiveAccent", effective_accent)' in apply
    accessor = theme.split("def current_accent_color(", 1)[1].split("def make_stylesheet(", 1)[0]
    assert 'if not bool(app.property("writerWorldDarkTheme")):' in accessor
    assert "return QColor(LIGHT_THEME_ACCENT)" in accessor


def test_fusion_is_selected_before_qapplication_creation():
    run = read("run.py")
    assert run.index('QApplication.setStyle("Fusion")') < run.index("app = QApplication(sys.argv)")


def test_welcome_launcher_is_minimal_and_uses_its_own_neutral_stylesheet():
    welcome = read("writer_world/ui/welcome.py")
    assert 'QLabel("Writer World")' in welcome
    assert 'QPushButton("Создать проект")' in welcome
    assert 'QPushButton("Открыть проект…")' in welcome
    assert "Недавние проекты" in welcome
    assert "welcomeSubtitle" not in welcome
    assert "welcomeFootnote" not in welcome
    refresh = welcome.split("def refresh_theme(", 1)[1].split("@staticmethod", 1)[0]
    assert "self.setStyleSheet(f" in refresh
    assert "current_accent_color" not in refresh
    assert "PRESET_ACCENTS" not in refresh
    assert "accent" not in refresh.lower()
    assert 'self.welcome.refresh_theme(self.dark_mode)' in read("writer_world/main_window.py")


def test_theme_switch_writes_a_runtime_report_instead_of_guessing_about_pink():
    theme = read("writer_world/theme.py")
    assert "def _write_theme_diagnostic(" in theme
    assert 'theme_diagnostics.txt' in theme
    assert "pink_ui_candidates" in theme
    assert "widget palette" in theme
    assert "local QSS" in theme
    assert "graphics item" in theme
    assert "_write_theme_diagnostic(app, is_dark, saved_accent, effective_accent)" in theme


def test_theme_sources_have_no_literal_pink_ui_color():
    source_files = list((ROOT / "writer_world").rglob("*.py"))
    forbidden_active = {"#FF69B4", "magenta", "fuchsia"}
    found = []
    for path in source_files:
        content = path.read_text(encoding="utf-8").lower()
        for value in forbidden_active:
            if value.lower() in content:
                found.append(f"{path.relative_to(ROOT)}: {value}")
    assert not found, "Literal pink UI colours remain in active application source: " + ", ".join(found)
    workspace = read("writer_world/ui/workspace.py").lower()
    # Compatibility handling may recognize the old stored finale color, but
    # it must only remap that legacy value rather than use it as a new default.
    assert workspace.count("#f0e4e8") == 1
    assert 'stored_color.lower() == "#f0e4e8"' in workspace


def test_current_release_version_is_0329():
    assert 'version = "0.3.34"' in read("pyproject.toml")
    assert '__version__ = "0.3.34"' in read("writer_world/__init__.py")
    assert 'app.setApplicationVersion("0.3.34")' in read("run.py")
