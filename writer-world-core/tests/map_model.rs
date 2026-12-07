use writer_world_core::map_model::{MapMarker, MapViewport, Point};

#[test]
fn viewport_round_trips_map_and_screen_coordinates() {
    let viewport = MapViewport { origin: Point { x: 120.0, y: 80.0 }, zoom: 1.75, width: 900.0, height: 700.0 };
    let map = Point { x: 340.0, y: 210.0 };
    let screen = viewport.map_to_screen(map);
    let restored = viewport.screen_to_map(screen);
    assert!((restored.x - map.x).abs() < 1e-9);
    assert!((restored.y - map.y).abs() < 1e-9);
}

#[test]
fn marker_defaults_to_a_valid_accent_color() {
    assert_eq!(MapMarker::default().color, "#4D5134");
}

#[test]
fn zoom_is_clamped_to_safe_limits() {
    assert_eq!(MapViewport { zoom: 100.0, ..MapViewport::default() }.valid_zoom(), 16.0);
    assert_eq!(MapViewport { zoom: 0.0, ..MapViewport::default() }.valid_zoom(), 0.05);
}

#[test]
fn zoom_at_pointer_preserves_the_map_coordinate() {
    let mut viewport = MapViewport { origin: Point { x: 10.0, y: 10.0 }, zoom: 1.0, width: 600.0, height: 400.0 };
    let pointer = Point { x: 200.0, y: 150.0 };
    let before = viewport.screen_to_map(pointer);
    viewport.zoom_at(pointer, 2.0);
    let after = viewport.screen_to_map(pointer);
    assert!((before.x - after.x).abs() < 1e-9 && (before.y - after.y).abs() < 1e-9);
}
