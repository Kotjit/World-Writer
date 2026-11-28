from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")

from PySide6.QtCore import QPoint, QPointF
from PySide6.QtGui import QColor, QContextMenuEvent
from PySide6.QtWidgets import QApplication, QGraphicsScene, QMenu

from writer_world.ui.map_workspace import (
    MapConnectionLabelItem, MapMarkerItem, MapView,
)


@pytest.fixture(scope="module")
def qt_app():
    app = QApplication.instance() or QApplication([])
    yield app


def test_marker_is_small_until_hover_and_keeps_its_anchor(qt_app):
    scene = QGraphicsScene()
    marker = MapMarkerItem(
        {"id": "pin", "title": "Северный порт", "coordinate_anchor": "tip", "x": 25, "y": 40},
        lambda _item: None, lambda _item: None,
        lambda _item: None, lambda _item: None,
    )
    scene.addItem(marker)
    anchor_before = marker.mapToScene(QPointF(0, 0))
    compact = marker.boundingRect()
    marker._set_hovered(True)
    expanded = marker.boundingRect()
    anchor_after = marker.mapToScene(QPointF(0, 0))

    assert compact.width() <= 24
    assert expanded.width() > compact.width() * 4
    assert anchor_after == anchor_before


def test_map_label_chooses_black_or_white_text_from_background(qt_app):
    bright = MapConnectionLabelItem("Яркая связь", QColor("#F6E21C"))
    dark = MapConnectionLabelItem("Тёмная связь", QColor("#18202B"))
    assert bright.brush().color() == QColor("#000000")
    assert dark.brush().color() == QColor("#FFFFFF")


def test_map_right_click_shows_create_marker_action(qt_app, monkeypatch):
    scene = QGraphicsScene()
    view = MapView(scene)
    view.resize(500, 400)
    captured = []
    view.add_marker_requested.connect(captured.append)

    def choose_create_action(menu, *_args, **_kwargs):
        assert [action.text() for action in menu.actions()] == ["Создать метку"]
        return menu.actions()[0]

    monkeypatch.setattr(QMenu, "exec", choose_create_action)
    event = QContextMenuEvent(
        QContextMenuEvent.Reason.Mouse, QPoint(80, 90), QPoint(80, 90)
    )
    view.contextMenuEvent(event)

    assert len(captured) == 1
    assert isinstance(captured[0], QPointF)
    view.close()
