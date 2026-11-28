from pathlib import Path

ROOT = Path(__file__).parents[1]
MAP = (ROOT / "writer_world/ui/map_workspace.py").read_text(encoding="utf-8")
TOOLS = (ROOT / "writer_world/ui/tool_panel.py").read_text(encoding="utf-8")
ROOT_UI = (ROOT / "writer_world/ui/workspace_root.py").read_text(encoding="utf-8")


def test_new_marker_creation_opens_color_picker_and_persists_color():
    assert '"Цвет новой метки"' in MAP
    assert '"color": color.name()' in MAP
    assert '"color": marker._marker_color().name()' in MAP


def test_marker_context_menu_has_change_color_action():
    assert 'menu.addAction("Изменить цвет метки…")' in MAP
    assert 'self.on_color(self)' in MAP
    assert 'def _change_marker_color(self, marker: MapMarkerItem)' in MAP


def test_show_all_names_toggles_marker_names_and_connection_names():
    toggle = MAP.split('def _toggle_all_names', 1)[1].split('\n    def ', 1)[0]
    assert 'marker.set_show_label(visible)' in toggle
    assert 'label.setVisible(visible)' in toggle
    assert 'self.show_connection_names.toggled.connect(self._toggle_all_names)' in MAP


def test_zoom_is_fitted_when_map_view_becomes_visible_and_has_large_range():
    assert 'self._max_zoom = 16.0' in MAP
    assert 'def fit_scene(' in MAP
    assert 'def activate_view(' in MAP
    assert 'QTimer.singleShot(0, self._fit_initial_view)' in MAP
    assert 'self.map_workspace.activate_view()' in ROOT_UI


def test_deleting_marker_does_not_request_confirmation_and_removes_connections():
    method = MAP.split('def _delete_marker(self, marker: MapMarkerItem)', 1)[1].split('\n    def ', 1)[0]
    assert 'StudioMessageDialog.question' not in method
    assert 'self._connections.pop(connection_id, None)' in method
    assert 'self.scene.removeItem(line)' in method


def test_marker_browser_is_present_in_map_tools_and_is_routed_to_workspace():
    assert '"Браузер меток", "marker_browser"' in TOOLS
    assert 'self.map_workspace.open_marker_browser()' in ROOT_UI
    assert 'class MapMarkerBrowserDialog(FramelessDialog)' in MAP
    assert 'self.items.itemDoubleClicked.connect(self._activate_item)' in MAP
    assert 'self.search.textChanged.connect(self._filter_items)' in MAP
    assert 'def _navigate_to_marker(self, marker_id: str)' in MAP


def test_marker_browser_uses_a_colour_swatch_not_low_contrast_coloured_text():
    block = MAP.split('class MapMarkerBrowserDialog', 1)[1].split('class MapWorkspace', 1)[0]
    assert 'row.setIcon(QIcon(swatch))' in block
    assert 'row.setForeground(marker._marker_color())' not in block


def test_release_version_is_0334():
    assert 'version = "0.3.34"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.3.34"' in (ROOT / "writer_world/__init__.py").read_text(encoding="utf-8")
    assert 'app.setApplicationVersion("0.3.34")' in (ROOT / "run.py").read_text(encoding="utf-8")
