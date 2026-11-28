from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QGraphicsScene, QGraphicsSceneContextMenuEvent, QMenu

from writer_world.ui import map_workspace as map_module
from writer_world.ui.map_workspace import (
    MapMarkerBrowserDialog, MapMarkerItem, MapView, MapWorkspace,
)


@pytest.fixture(scope="module")
def qt_app():
    app = QApplication.instance() or QApplication([])
    yield app


class FakeDatabase:
    def __init__(self, settings=None):
        self.settings = settings or {}

    def get_project_setting(self, key, default=None):
        return self.settings.get(key, default)

    def set_project_setting(self, key, value):
        self.settings[key] = value

    def resolve_asset_path(self, _stored):
        raise AssertionError("No background asset expected in this test")


def make_marker(data, *, on_color=None):
    return MapMarkerItem(
        data, lambda _item: None, lambda _item: None,
        lambda _item: None, lambda _item: None, on_color,
    )


def test_marker_custom_color_is_read_and_stored_by_workspace(qt_app):
    workspace = MapWorkspace()
    workspace.set_database(FakeDatabase())
    workspace._add_marker_item({
        "id": "blue", "title": "Станция", "coordinate_anchor": "tip",
        "x": 12, "y": 24, "color": "#2C83D5",
    })
    marker = workspace._markers["blue"]
    assert marker._marker_color() == QColor("#2C83D5")
    assert workspace._serialize_markers()[0]["color"] == "#2c83d5"
    workspace.close()


def test_marker_context_menu_exposes_color_change(qt_app, monkeypatch):
    called = []
    marker = make_marker({"id": "m", "title": "Точка", "coordinate_anchor": "tip"}, on_color=called.append)
    selected = {}

    def choose_color(menu, *_args, **_kwargs):
        selected["actions"] = [action.text() for action in menu.actions()]
        return next(action for action in menu.actions() if action.text() == "Изменить цвет метки…")

    monkeypatch.setattr(QMenu, "exec", choose_color)
    event = QGraphicsSceneContextMenuEvent()
    marker.contextMenuEvent(event)
    assert "Изменить цвет метки…" in selected["actions"]
    assert called == [marker]
    marker = None


def test_show_all_names_expands_every_marker(qt_app):
    workspace = MapWorkspace()
    workspace._add_marker_item({"id": "a", "title": "Порт", "coordinate_anchor": "tip"})
    workspace._add_marker_item({"id": "b", "title": "Город", "coordinate_anchor": "tip"})
    assert not any(marker._show_label for marker in workspace._markers.values())
    workspace.show_connection_names.setChecked(True)
    assert all(marker._show_label for marker in workspace._markers.values())
    assert all(marker.boundingRect().width() > 40 for marker in workspace._markers.values())
    workspace.show_connection_names.setChecked(False)
    assert not any(marker._show_label for marker in workspace._markers.values())
    workspace.close()


def test_map_zoom_can_exceed_previous_3_5x_limit(qt_app):
    view = MapView(QGraphicsScene())
    for _ in range(12):
        view.zoom(1)
    assert view._zoom > 3.5
    assert view._zoom <= 16.0
    view.close()


def test_initial_map_fit_is_deferred_until_map_is_visible(qt_app):
    workspace = MapWorkspace()
    workspace.resize(900, 640)
    workspace.set_database(FakeDatabase())
    assert workspace._needs_initial_fit
    workspace.show()
    workspace.activate_view()
    QTest.qWait(40)
    assert not workspace._needs_initial_fit
    assert workspace.view._base_scale < 1.0
    workspace.close()


def test_marker_browser_search_and_navigation(qt_app):
    markers = [
        make_marker({"id": "p", "title": "Северный порт", "color": "#F6E21C", "coordinate_anchor": "tip"}),
        make_marker({"id": "c", "title": "Старый город", "color": "#203040", "coordinate_anchor": "tip"}),
    ]
    visited = []
    dialog = MapMarkerBrowserDialog(markers, visited.append)
    assert dialog.items.count() == 2
    dialog.search.setText("порт")
    assert dialog.items.item(0).isHidden() is False
    assert dialog.items.item(1).isHidden() is True
    dialog._activate_item(dialog.items.item(0))
    assert visited == ["p"]
    dialog.close()


def test_delete_marker_does_not_ask_for_confirmation(qt_app, monkeypatch):
    workspace = MapWorkspace()
    workspace._add_marker_item({"id": "a", "title": "A", "coordinate_anchor": "tip"})
    marker = workspace._markers["a"]

    def unexpected_confirmation(*_args, **_kwargs):
        raise AssertionError("Delete confirmation should not be shown")

    monkeypatch.setattr(map_module.StudioMessageDialog, "question", unexpected_confirmation)
    workspace._delete_marker(marker)
    assert "a" not in workspace._markers
    workspace.close()


def test_add_marker_requests_a_colour_and_persists_it(qt_app, monkeypatch):
    workspace = MapWorkspace()
    db = FakeDatabase()
    workspace.set_database(db)
    monkeypatch.setattr(
        map_module.FramelessTextDialog, "get_text",
        lambda *_args, **_kwargs: ("Новая локация", True),
    )
    colors = []

    def choose_color(initial, parent=None, title=""):
        colors.append((QColor(initial), title))
        return QColor("#AABBCC")

    monkeypatch.setattr(map_module.StudioColorDialog, "get_color", choose_color)
    workspace.add_marker(QPointF(5, 6))
    assert colors and colors[0][1] == "Цвет новой метки"
    stored = db.settings["map_workspace"]["markers"][0]
    assert stored["color"] == "#aabbcc"
    workspace.close()
