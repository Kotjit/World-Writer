from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIALOGS = (ROOT / "writer_world/ui/dialogs.py").read_text(encoding="utf-8")
WORKSPACE = (ROOT / "writer_world/ui/workspace.py").read_text(encoding="utf-8")
EDITOR = (ROOT / "writer_world/ui/paged_editor.py").read_text(encoding="utf-8")
THEME = (ROOT / "writer_world/theme.py").read_text(encoding="utf-8")


def test_only_file_choosers_use_native_windows_dialogs_and_color_picker_is_frameless():
    assert "QFileDialog.getOpenFileName(" in DIALOGS
    assert "QFileDialog.getSaveFileName(" in DIALOGS
    assert "QFileDialog.Option(0)" in DIALOGS
    assert "QColorDialog.ColorDialogOption.DontUseNativeDialog" in DIALOGS
    assert "QColorDialog.ColorDialogOption.NoButtons" in DIALOGS
    assert "picker.setWindowFlags(Qt.WindowType.Widget)" in DIALOGS
    assert "class FramelessDialog(QDialog)" in DIALOGS


def test_table_picker_selects_both_axes_and_keeps_large_table_limits():
    assert "class TableSizePickerDialog" in DIALOGS
    assert "PREVIEW_ROWS = 10" in DIALOGS
    assert "PREVIEW_COLUMNS = 10" in DIALOGS
    assert "self.rows_spin.setRange(1, 30)" in DIALOGS
    assert "self.columns_spin.setRange(1, 15)" in DIALOGS
    assert "TableSizePickerDialog.get_size(self)" in WORKSPACE
    assert "window.wwInsertTable({int(rows)}, {int(columns)})" in WORKSPACE


def test_world_object_link_stores_hover_preview_metadata():
    assert "link.dataset.wwCategory" in EDITOR
    assert "link.dataset.wwDescription" in EDITOR
    assert "#ww-world-link-preview" in EDITOR
    assert "pointerover" in EDITOR and "pointerout" in EDITOR
    assert "preview.replaceChildren()" in EDITOR
    assert "metadata_json" in EDITOR


def test_board_connections_and_selected_cards_use_current_accent():
    connection_class = WORKSPACE.split("class BoardConnectionItem", 1)[1]
    assert "color = current_accent_color()" in connection_class
    assert 'QColor("#7188A3")' not in connection_class
    assert "if self.isSelected():" in WORKSPACE
    assert "QPen(accent, 2.2, Qt.PenStyle.SolidLine," in WORKSPACE


def test_tooltips_have_explicit_high_contrast_surface():
    assert "QToolTip {{" in THEME
    assert "background-color: {panel}" in THEME
    assert "border: 1px solid {control_border}" in THEME
