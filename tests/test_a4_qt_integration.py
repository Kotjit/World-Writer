"""Real Qt WebEngine integration tests for Writer World's paginated editor.

Run on Windows inside the project venv:
    set QT_QPA_PLATFORM=offscreen
    python -m pytest -q tests\test_a4_qt_integration.py

The tests are skipped only when the PySide6 WebEngine runtime is unavailable.
"""
from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu --no-sandbox --disable-dev-shm-usage")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

import pytest

pytest.importorskip("PySide6.QtWebEngineWidgets")

from PySide6.QtCore import QEventLoop, QTimer, Qt, QSize
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QStyle, QStyleOptionComboBox, QToolButton, QTreeWidgetItem

from writer_world.ui.paged_editor import (
    A4_HEIGHT_PX,
    A4_PAGE_GAP_PX,
    A4_WIDTH_PX,
    PaginatedDocumentWidget,
)


class _MemoryPageDatabase:
    """Small in-memory project stub that follows the methods used by the widget."""

    def __init__(self):
        self.path = str(Path(tempfile.gettempdir()) / "writer-world-qt-tests" / "test.storyproj")
        self.rows = {
            1: {
                "id": 1,
                "node_type": "page",
                "title": "Qt pagination test",
                "content": "",
            }
        }

    def get_page(self, page_id):
        return self.rows.get(int(page_id))

    def update_page(self, page_id, **values):
        self.rows[int(page_id)].update(values)

    def resolve_asset_path(self, source):
        return Path(source)


def _wait_until(app: QApplication, predicate, timeout_ms: int = 15000) -> None:
    deadline = time.monotonic() + timeout_ms / 1000
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return
        QTest.qWait(20)
    raise AssertionError(f"Condition was not met within {timeout_ms} ms")


def _run_js(widget: PaginatedDocumentWidget, script: str, timeout_ms: int = 12000):
    result = {"done": False, "value": None}
    loop = QEventLoop(widget)

    def completed(value):
        result["value"] = value
        result["done"] = True
        if loop.isRunning():
            loop.quit()

    timer = QTimer(widget)
    timer.setSingleShot(True)
    timer.timeout.connect(loop.quit)
    widget.view.page().runJavaScript(script, completed)
    timer.start(timeout_ms)
    if not result["done"]:
        loop.exec()
    timer.stop()
    assert result["done"], f"JavaScript callback timed out: {script[:120]}"
    return result["value"]


def _load_html(widget: PaginatedDocumentWidget, html: str) -> dict:
    _run_js(widget, f"window.wwLoadContent({json.dumps(html, ensure_ascii=False)});")
    _run_js(widget, "window.wwSchedulePaginate();")
    diagnostics = _run_js(widget, "window.wwGetDiagnostics();")
    assert isinstance(diagnostics, dict), diagnostics
    return diagnostics


@pytest.fixture(scope="module")
def qt_app():
    app = QApplication.instance()
    if app is None:
        QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
        app = QApplication([])
    yield app


def _new_widget(qt_app, initial_html: str = ""):
    db = _MemoryPageDatabase()
    widget = PaginatedDocumentWidget(db, 1, initial_html)
    widget.resize(1000, 760)
    widget.show()
    _wait_until(qt_app, lambda: widget._ready, 20000)
    return db, widget


def _assert_page_metrics(metrics: dict, minimum_pages: int = 1) -> None:
    assert metrics["pageCount"] >= minimum_pages, metrics
    assert metrics["pageWidth"] == A4_WIDTH_PX, metrics
    assert metrics["pageHeight"] == A4_HEIGHT_PX, metrics
    assert metrics["expectedGap"] == A4_PAGE_GAP_PX, metrics
    if metrics["pageCount"] > 1:
        assert metrics["actualGap"] == A4_PAGE_GAP_PX, metrics
    assert metrics["overflowPages"] == 0, metrics
    assert all(page["height"] == A4_HEIGHT_PX for page in metrics["pages"]), metrics
    assert all(page["contentScrollHeight"] <= page["contentHeight"] + 1 for page in metrics["pages"]), metrics


def test_webengine_editor_creates_a4_pages_for_long_single_paragraph_and_preserves_all_text(qt_app):
    text = "A long continuous paragraph must be split over separate A4 sheets without dropping a character. " * 130
    db, widget = _new_widget(qt_app, f"<p>{text}</p>")
    try:
        _wait_until(qt_app, lambda: widget._ready)
        metrics = _run_js(widget, "window.wwGetDiagnostics();")
        _assert_page_metrics(metrics, minimum_pages=3)
        assert metrics["characterCount"] == len(text), metrics

        saved = _run_js(widget, "window.wwGetContent();")
        assert isinstance(saved, str)
        assert "data-writer-world-content=\"1\"" in saved
        assert text in saved

        finished = {"done": False}
        widget.save_content(lambda: finished.__setitem__("done", True))
        _wait_until(qt_app, lambda: finished["done"])
        assert text in db.rows[1]["content"]
    finally:
        widget.close()
        widget.deleteLater()


def test_webengine_editor_reflows_after_input_and_removes_pages_on_underflow(qt_app):
    db, widget = _new_widget(qt_app, "<p>Start.</p>")
    try:
        initial = _run_js(widget, "window.wwGetDiagnostics();")
        assert initial["pageCount"] == 1

        long_text = "typing-after-load " * 1200
        metrics = _load_html(widget, f"<p>{long_text}</p>")
        _assert_page_metrics(metrics, minimum_pages=2)
        assert metrics["characterCount"] == len(long_text)

        _run_js(widget, """(() => {
          const last = document.querySelector('#page-stack .ww-page:last-child .ww-page-content');
          const p = last.lastElementChild || document.createElement('p');
          p.appendChild(document.createTextNode(' EXTRA_FROM_INPUT'));
          if (!p.parentNode) last.appendChild(p);
          const event = new InputEvent('input', {bubbles:true, inputType:'insertText', data:' EXTRA_FROM_INPUT'});
          document.getElementById('page-stack').dispatchEvent(event);
          window.wwSchedulePaginate();
        })();""")
        QTest.qWait(150)
        after_input = _run_js(widget, "window.wwGetDiagnostics();")
        assert "EXTRA_FROM_INPUT" in _run_js(widget, "window.wwGetContent();")
        _assert_page_metrics(after_input, minimum_pages=2)

        short_metrics = _load_html(widget, "<p>Short text after replacing a long document.</p>")
        _assert_page_metrics(short_metrics, minimum_pages=1)
        assert short_metrics["pageCount"] == 1
    finally:
        widget.close()
        widget.deleteLater()


def test_webengine_editor_splits_tables_and_ordered_lists_without_losing_structure(qt_app):
    _db, widget = _new_widget(qt_app)
    try:
        table_html = "<table>" + "".join(
            "<tr>" + "".join(f"<td>row-{row}-col-{col} {'cell text ' * 8}</td>" for col in range(3)) + "</tr>"
            for row in range(70)
        ) + "</table>"
        table_metrics = _load_html(widget, table_html)
        _assert_page_metrics(table_metrics, minimum_pages=2)
        table_saved = _run_js(widget, "window.wwGetContent();")
        assert table_saved.count("row-") == 70 * 3
        assert table_saved.count("<table") >= 2

        list_html = "<ol>" + "".join(
            f"<li>item-{index} {'ordered text ' * 45}</li>" for index in range(1, 86)
        ) + "</ol>"
        list_metrics = _load_html(widget, list_html)
        _assert_page_metrics(list_metrics, minimum_pages=3)
        list_info = _run_js(widget, """[...document.querySelectorAll('#page-stack ol')].map(list => ({
          start: list.start,
          count: list.querySelectorAll(':scope > li').length
        }));""")
        assert sum(group["count"] for group in list_info) == 85, list_info
        assert [group["start"] for group in list_info] == sorted(group["start"] for group in list_info), list_info
        list_saved = _run_js(widget, "window.wwGetContent();")
        assert list_saved.count("item-") == 85
    finally:
        widget.close()
        widget.deleteLater()


def test_webengine_editor_preserves_rich_text_and_legacy_root_text_on_roundtrip(qt_app):
    _db, widget = _new_widget(qt_app)
    try:
        rich = "<div><p>Opening <strong>bold section</strong> and <em>italic section</em>.</p><blockquote>Quote.</blockquote><ul><li>First</li><li>Second</li></ul></div>"
        metrics = _load_html(widget, rich)
        _assert_page_metrics(metrics)
        saved = _run_js(widget, "window.wwGetContent();")
        assert "<strong>bold section</strong>" in saved
        assert "<em>italic section</em>" in saved
        assert "<blockquote>Quote.</blockquote>" in saved
        assert "<ul" in saved and "<li>First</li>" in saved

        legacy = "legacy root text " * 1500
        metrics = _load_html(widget, legacy)
        _assert_page_metrics(metrics, minimum_pages=2)
        assert metrics["characterCount"] == len(legacy)
        assert legacy in _run_js(widget, "window.wwGetContent();")
    finally:
        widget.close()
        widget.deleteLater()


def test_toolbar_fields_and_compact_vertical_controls_have_consistent_geometry(qt_app):
    from writer_world.ui.tool_panel import (
        MICRO_MENU_BUTTON_SIZE,
        TOOLBAR_ARROW_CELL_WIDTH,
        TOOLBAR_CONTROL_SIZE,
        ToolPanel,
    )

    panel = ToolPanel()
    try:
        panel.resize(500, 720)
        panel.show()
        QTest.qWait(50)
        expected = QSize(152, 32)
        assert TOOLBAR_CONTROL_SIZE == expected
        for key in ("paragraph_style", "font_family", "font_size", "alignment"):
            control = panel._controls[key]
            assert control.sizeHint() == expected
            assert control.minimumSizeHint() == expected
            assert control.size() == expected
        assert TOOLBAR_ARROW_CELL_WIDTH == 32

        panel.set_panel_orientation("vertical")
        QTest.qWait(50)
        for key in ("bullet", "numbered"):
            button = panel._compact_controls[key]
            assert button.size() == MICRO_MENU_BUTTON_SIZE == QSize(28, 28)
            assert button.iconSize() == QSize(14, 14)
            assert button.menu() is not None
        style_button = panel._compact_controls["paragraph_style"]
        assert style_button.menu() is not None
        assert style_button.property("menuArrowCell") == 12

        panel.set_mode("board")
        select = panel._actions_by_key["select"]
        assert select.isCheckable() and select.isChecked()
    finally:
        panel.close()
        panel.deleteLater()


def test_world_header_buttons_are_same_height_and_search_does_not_expand(qt_app):
    from writer_world.ui.world_panel import WorldPanel

    panel = WorldPanel()
    try:
        panel.resize(520, 720)
        panel.show()
        QTest.qWait(50)
        assert panel.search_button.size() == QSize(28, 28)
        assert panel.list_button.size() == QSize(28, 28)
        assert panel.grid_button.size() == QSize(28, 28)
        assert panel.add_object_button.height() == 28
        assert panel.add_object_button.width() == 84
    finally:
        panel.close()
        panel.deleteLater()
