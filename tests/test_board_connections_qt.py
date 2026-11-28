"""Optional Qt tests for board anchor hit-testing and World MIME payloads."""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QGraphicsScene, QListWidgetItem

from writer_world.ui.workspace import BoardCardItem, BoardConnectionItem, BoardView
from writer_world.ui.world_panel import DraggableWorldListWidget, WORLD_OBJECT_MIME_TYPE


@pytest.fixture(scope="module")
def qt_app():
    app = QApplication.instance() or QApplication([])
    yield app


def make_card(card_id: int, x: float, y: float) -> BoardCardItem:
    row = {
        "id": card_id,
        "width": 360,
        "height": 230,
        "x": x,
        "y": y,
        "card_type": "note",
        "title": f"Заметка {card_id}",
        "content": "",
        "color": "#E8EDF3",
        "linked_object_type": "",
        "linked_object_id": None,
        "extra_json": "{}",
    }
    return BoardCardItem(row, lambda _item: None, lambda _item: None)


def test_board_anchor_hit_testing_works_for_every_edge_at_multiple_zoom_levels(qt_app):
    scene = QGraphicsScene()
    source = make_card(1, -400, -115)
    target = make_card(2, 80, -115)
    scene.addItem(source)
    scene.addItem(target)
    view = BoardView(scene)
    view.resize(1100, 780)
    view.show()
    qt_app.processEvents()

    for scale in (0.4, 0.75, 1.0, 1.2):
        view.resetTransform()
        view.scale(scale, scale)
        qt_app.processEvents()
        for anchor in ("left", "right", "top", "bottom"):
            viewport_point = view.mapFromScene(source.anchor_scene_point(anchor))
            hit = view._anchor_hit_at(viewport_point)
            assert hit is not None, (scale, anchor, viewport_point)
            assert hit[0] is source, (scale, anchor, hit)
            assert hit[1] == anchor, (scale, anchor, hit)

        target_point = view.mapFromScene(target.anchor_scene_point("top"))
        assert view._anchor_hit_at(target_point, exclude_card_id=source.card_id) == (target, "top")
        assert view._anchor_hit_at(view.mapFromScene(source.anchor_scene_point("right")),
                                   exclude_card_id=source.card_id) is None

    view.close()


def test_world_mime_contains_the_selected_object_id_and_plain_text(qt_app):
    view = DraggableWorldListWidget()
    item = QListWidgetItem("Северная башня")
    item.setData(Qt.ItemDataRole.UserRole, 42)
    item.setData(Qt.ItemDataRole.UserRole + 2, "Северная башня")
    mime = view.mimeData([item])
    assert mime.hasFormat(WORLD_OBJECT_MIME_TYPE)
    assert bytes(mime.data(WORLD_OBJECT_MIME_TYPE)).decode("ascii") == "42"
    assert mime.text() == "Северная башня"
    view.close()


def test_board_connection_path_tracks_card_movement_and_all_anchor_directions(qt_app):
    scene = QGraphicsScene()
    connection_holder = {}

    def refresh(_item):
        if "connection" in connection_holder:
            connection_holder["connection"].update_path()

    source = make_card(11, -250, -115)
    target = make_card(12, 150, -115)
    source.on_moved = refresh
    target.on_moved = refresh
    scene.addItem(source)
    scene.addItem(target)
    connection = BoardConnectionItem(source, target, lambda _line: None, "bottom", "top")
    connection_holder["connection"] = connection
    scene.addItem(connection)

    for source_anchor, target_anchor in (
        ("left", "right"),
        ("right", "left"),
        ("top", "bottom"),
        ("bottom", "top"),
    ):
        connection.source_anchor = source_anchor
        connection.target_anchor = target_anchor
        connection.update_path()
        assert connection.path().pointAtPercent(0) == source.anchor_scene_point(source_anchor)
        assert connection.path().pointAtPercent(1) == target.anchor_scene_point(target_anchor)
        target.setPos(target.pos().x() + 12, target.pos().y() + 8)
        assert connection.path().pointAtPercent(1) == target.anchor_scene_point(target_anchor)



def test_reverse_board_arrows_use_separate_lanes(qt_app):
    scene = QGraphicsScene()
    source = make_card(21, -180, -115)
    target = make_card(22, 180, -115)
    scene.addItem(source)
    scene.addItem(target)

    forward = BoardConnectionItem(source, target, lambda _line: None, "right", "left")
    scene.addItem(forward)
    forward.update_path()
    reverse = BoardConnectionItem(target, source, lambda _line: None, "left", "right")
    scene.addItem(reverse)
    forward.update_path()
    reverse.update_path()

    forward_middle = forward.path().pointAtPercent(0.5)
    reverse_middle = reverse.path().pointAtPercent(0.5)
    separation = ((forward_middle.x() - reverse_middle.x()) ** 2 +
                  (forward_middle.y() - reverse_middle.y()) ** 2) ** 0.5
    assert separation > 12.0

    scene.removeItem(reverse)
    forward.update_path()
    centered_middle = forward.path().pointAtPercent(0.5)
    assert centered_middle != forward_middle

