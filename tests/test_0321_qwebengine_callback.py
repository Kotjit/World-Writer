from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "writer_world" / "ui" / "paged_editor.py").read_text(encoding="utf-8")


def test_run_javascript_omits_optional_none_callback_for_pyside():
    marker = "    def run_js(self, expression: str, callback=None) -> None:"
    assert marker in SOURCE
    section = SOURCE.split(marker, 1)[1].split("\n    def ", 1)[0]
    assert "if callback is None:" in section
    assert "self.view.page().runJavaScript(expression)" in section
    assert "self.view.page().runJavaScript(expression, callback)" in section


def test_windows_native_file_dialogs_are_not_globally_disabled():
    run = (ROOT / "run.py").read_text(encoding="utf-8")
    assert "AA_DontUseNativeDialogs" not in run
