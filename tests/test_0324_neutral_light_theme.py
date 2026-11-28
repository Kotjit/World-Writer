from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")

def test_light_palette_uses_neutral_gray_surfaces():
    theme = read("writer_world/theme.py")
    assert 'bg = "#E8E8E8"' in theme
    assert 'panel = "#F5F5F5"' in theme
    assert 'panel_alt = "#ECECEC"' in theme
    assert 'border = "#C8C8C8"' in theme
    assert 'popup_bg = QColor("#F5F5F5")' in theme
    assert 'popup_highlight = QColor("#E2E2E2")' in theme

def test_editor_workspace_is_neutral_gray_but_paper_stays_white():
    editor = read("writer_world/ui/paged_editor.py")
    assert "--workspace: #E5E5E5" in editor
    assert "--paper: #ffffff" in editor
    assert 'canvas = "#E5E5E5"' in editor

def test_board_and_map_use_same_neutral_light_canvas():
    board = read("writer_world/ui/workspace.py")
    map_view = read("writer_world/ui/map_workspace.py")
    assert '"#E5E5E5"' in board
    assert '"#E5E5E5"' in map_view

def test_release_version_is_0329():
    assert 'version = "0.3.34"' in read("pyproject.toml")
    assert '__version__ = "0.3.34"' in read("writer_world/__init__.py")
