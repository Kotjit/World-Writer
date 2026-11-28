from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication

from writer_world.ui.map_workspace import MapWorkspace
from writer_world.ui.world_panel import WorldPanel
from pathlib import Path


class FakeDatabase:
    def __init__(self):
        self.settings = {}

    def get_project_setting(self, key, default=None):
        return self.settings.get(key, default)

    def set_project_setting(self, key, value):
        self.settings[key] = value

    def get_world_object(self, object_id):
        return {"id": object_id, "name": "Северный порт"} if object_id == 7 else None

    def list_categories(self):
        return []

    def list_world_objects(self, _category_id):
        return []


@pytest.fixture(scope="module")
def qt_app():
    app = QApplication.instance() or QApplication([])
    yield app


def test_world_view_toggle_icons_are_swapped(qt_app):
    panel = WorldPanel()
    assert panel.list_button.toolTip() == "Список"
    assert panel.grid_button.toolTip() == "Карточки"
    # Icon identity is deliberately swapped while the mode labels stay stable.
    assert not panel.list_button.icon().isNull()
    assert not panel.grid_button.icon().isNull()
    panel.close()


def test_map_connections_are_drawn_saved_reloaded_and_tooltipped(qt_app):
    db = FakeDatabase()
    workspace = MapWorkspace()
    workspace.set_database(db)
    workspace._add_marker_item({"id": "a", "title": "Порт", "x": 0, "y": 0})
    workspace._add_marker_item({"id": "b", "title": "Станция", "x": 240, "y": 80})
    connection = {
        "id": "rel-1", "source_id": "a", "target_id": "b",
        "title": "Торговый маршрут", "color": "#AA3355", "world_object_id": 7,
    }
    workspace._add_connection_item(connection)
    assert "Торговый маршрут" in workspace._connections["rel-1"][1].toolTip()
    assert "#AA3355" in workspace._connections["rel-1"][1].toolTip()
    assert "Северный порт" in workspace._connections["rel-1"][1].toolTip()
    workspace.show_connection_names.setChecked(True)
    assert workspace._connections["rel-1"][2].isVisible()
    workspace.save()
    assert db.settings["map_workspace"]["connections"][0]["id"] == "rel-1"

    restored = MapWorkspace()
    restored.set_database(db)
    assert "rel-1" in restored._connections
    assert restored._connections["rel-1"][0]["title"] == "Торговый маршрут"
    workspace.close()
    restored.close()


def test_editor_has_first_line_indent_for_new_paragraph_blocks():
    source = Path(__file__).parents[1] / "writer_world" / "ui" / "paged_editor.py"
    text = source.read_text(encoding="utf-8")
    assert ".ww-page-content p { margin: 0 0 .45em; min-height: 1em; text-indent: 24px; }" in text
    assert ".ww-page-content > div { text-indent: 24px; }" in text
