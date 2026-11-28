from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_object_editor_save_does_not_open_overlapping_confirmation_dialog():
    source = (ROOT / "writer_world/ui/workspace.py").read_text(encoding="utf-8")
    editor = source.split("class ObjectEditor(", 1)[1].split("CARD_COLORS =", 1)[0]
    assert "self.save_button.clicked.connect(self.save)" in editor
    save_method = editor.split("    def save(self)", 1)[1].split("    def closeEvent", 1)[0]
    assert "self.save_now()" in save_method
    assert "StudioMessageDialog.information" not in save_method
    assert "self.saved.emit()" in editor
