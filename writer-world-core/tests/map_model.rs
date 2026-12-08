use serde_json::json;
use writer_world_core::map_model::{drawing_color, drawing_points, drawing_width, MapData, DRAWING_COLOR, DRAWING_WIDTH};

#[test]
fn drawing_stroke_round_trips_with_python_compatible_fields() {
    let mut map = MapData::default();
    map.add_drawing(&[(12.5, 24.0), (18.0, 31.5), (42.0, 50.0)]);

    let value = map.to_value();
    let drawings = value["drawings"].as_array().expect("drawings array");
    assert_eq!(drawings.len(), 1);
    assert_eq!(drawings[0]["color"], DRAWING_COLOR);
    assert_eq!(drawings[0]["width"], DRAWING_WIDTH);
    assert_eq!(drawings[0]["points"], json!([[12.5, 24.0], [18.0, 31.5], [42.0, 50.0]]));

    let restored = MapData::from_value(Some(value));
    assert_eq!(drawing_points(&restored.drawings[0]), vec![(12.5, 24.0), (18.0, 31.5), (42.0, 50.0)]);
}

#[test]
fn drawing_accepts_single_point_and_ignores_empty_strokes() {
    let mut map = MapData::default();
    map.add_drawing(&[]);
    assert!(map.drawings.is_empty());

    map.add_drawing(&[(7.0, 9.0)]);
    assert_eq!(drawing_points(&map.drawings[0]), vec![(7.0, 9.0)]);
}

#[test]
fn malformed_drawing_points_are_skipped_without_panicking() {
    let value = json!({
        "points": [[1.0, 2.0], ["bad", 3.0], [4.0], null, [5.0, 6.0]]
    });
    assert_eq!(drawing_points(&value), vec![(1.0, 2.0), (5.0, 6.0)]);
}


#[test]
fn marker_properties_round_trip_and_preserve_connections() {
    let mut map = MapData::default();
    let a = map.add_marker("Город", "location", 10.0, 20.0);
    let b = map.add_marker("Герой", "character", 30.0, 40.0);
    let edge = map.add_connection(&a, &b, "встречает").expect("valid edge");

    assert!(map.set_marker_kind(&a, "organization"));
    assert!(map.set_marker_color(&a, "#12aBcF"));
    assert!(map.set_marker_image(&a, "assets/map/city.png"));
    map.set_background_asset("assets/map/world.jpg");

    let value = map.to_value();
    assert_eq!(value["background_asset"], "assets/map/world.jpg");
    assert_eq!(value["markers"][0]["kind"], "organization");
    assert_eq!(value["markers"][0]["color"], "#12aBcF");
    assert_eq!(value["markers"][0]["image_path"], "assets/map/city.png");
    assert_eq!(value["connections"][0]["id"], edge);

    let restored = MapData::from_value(Some(value));
    assert_eq!(restored.marker(&a).unwrap().kind, "organization");
    assert_eq!(restored.marker(&a).unwrap().image_path, "assets/map/city.png");
    assert_eq!(restored.connections.len(), 1);
}

#[test]
fn marker_property_updates_validate_inputs_and_allow_reset() {
    let mut map = MapData::default();
    let id = map.add_marker("Метка", "location", 0.0, 0.0);

    assert!(!map.set_marker_color("missing", "#ffffff"));
    assert!(!map.set_marker_color(&id, "not-a-color"));
    assert!(map.set_marker_color(&id, "#ffffff"));
    assert_eq!(map.marker(&id).unwrap().color, "#ffffff");
    assert!(map.set_marker_color(&id, ""));
    assert_eq!(map.marker(&id).unwrap().color, "");

    assert!(map.set_marker_kind(&id, "unknown-kind"));
    assert_eq!(map.marker(&id).unwrap().kind, "location");
    assert!(map.set_marker_image(&id, ""));
    assert_eq!(map.marker(&id).unwrap().image_path, "");
}

#[test]
fn map_connection_metadata_round_trips_with_python_field_names() {
    let mut map = MapData::default();
    let a = map.add_marker("A", "location", 0.0, 0.0);
    let b = map.add_marker("B", "event", 20.0, 20.0);
    let id = map.add_connection_with_metadata(&a, &b, "  Переход  ", "#4C91C7", Some(42)).unwrap();
    let edge = map.connection(&id).unwrap();
    assert_eq!(edge["title"], "Переход");
    assert_eq!(edge["color"], "#4C91C7");
    assert_eq!(edge["world_object_id"], 42);
    let restored = MapData::from_value(Some(map.to_value()));
    assert_eq!(restored.connection(&id).unwrap()["world_object_id"], 42);
}

#[test]
fn map_connection_can_be_renamed_recolored_and_unlinked() {
    let mut map = MapData::default();
    let a = map.add_marker("A", "location", 0.0, 0.0);
    let b = map.add_marker("B", "location", 10.0, 10.0);
    let id = map.add_connection(&a, &b, "Старая").unwrap();
    assert!(map.rename_connection(&id, "Новая"));
    assert!(!map.rename_connection(&id, "  "));
    assert!(map.set_connection_color(&id, "#aabbcc"));
    assert!(!map.set_connection_color(&id, "bad"));
    assert!(map.set_connection_world_object(&id, Some(7)));
    assert!(map.set_connection_world_object(&id, None));
    let edge = map.connection(&id).unwrap();
    assert_eq!(edge["title"], "Новая");
    assert_eq!(edge["color"], "#aabbcc");
    assert!(edge["world_object_id"].is_null());
}

#[test]
fn map_connection_can_be_retargeted_removed_and_queried_by_marker() {
    let mut map = MapData::default();
    let a = map.add_marker("A", "location", 0.0, 0.0);
    let b = map.add_marker("B", "location", 10.0, 10.0);
    let c = map.add_marker("C", "location", 20.0, 20.0);
    let id = map.add_connection(&a, &b, "Связь").unwrap();
    assert_eq!(map.connections_for_marker(&a).len(), 1);
    assert!(map.retarget_connection(&id, &a, &c));
    assert_eq!(map.connection(&id).unwrap()["target_id"], c);
    assert!(!map.retarget_connection(&id, &a, &a));
    assert_eq!(map.connections_for_marker(&b).len(), 0);
    assert!(map.remove_connection(&id));
    assert!(!map.remove_connection(&id));
}

#[test]
fn map_can_clear_connections_and_manage_individual_drawings() {
    let mut map = MapData::default();
    let a = map.add_marker("A", "location", 0.0, 0.0);
    let b = map.add_marker("B", "location", 10.0, 10.0);
    map.add_connection(&a, &b, "Связь").unwrap();
    map.add_connection(&b, &a, "Обратно").unwrap();
    assert_eq!(map.clear_connections(), 2);
    assert_eq!(map.clear_connections(), 0);

    map.add_drawing(&[(1.0, 2.0)]);
    map.add_drawing(&[(3.0, 4.0)]);
    assert!(map.remove_drawing(0));
    assert_eq!(drawing_points(&map.drawings[0]), vec![(3.0, 4.0)]);
    assert!(!map.remove_drawing(5));
    map.replace_drawings(vec![json!({"points": []}), json!({"points": [[8.0, 9.0]]})]);
    assert_eq!(map.drawings.len(), 1);
}


#[test]
fn retargeting_map_connection_preserves_title_color_and_world_link() {
    let mut map = MapData::default();
    let a = map.add_marker("A", "location", 0.0, 0.0);
    let b = map.add_marker("B", "location", 10.0, 10.0);
    let c = map.add_marker("C", "event", 20.0, 20.0);
    let id = map.add_connection_with_metadata(&a, &b, "Переход", "#aabbcc", Some(77)).unwrap();

    assert!(map.retarget_connection(&id, &c, &b));
    let connection = map.connection(&id).unwrap();
    assert_eq!(connection["source_id"], c);
    assert_eq!(connection["target_id"], b);
    assert_eq!(connection["title"], "Переход");
    assert_eq!(connection["color"], "#aabbcc");
    assert_eq!(connection["world_object_id"], 77);
    assert!(!map.retarget_connection(&id, &c, &c));
    assert!(!map.retarget_connection("missing", &a, &b));
}


#[test]
fn removing_marker_also_removes_connections_and_their_world_object_links() {
    let mut map = MapData::default();
    let source = map.add_marker("Источник", "location", 1.0, 2.0);
    let target = map.add_marker("Цель", "event", 3.0, 4.0);
    let connection = map.add_connection_with_metadata(
        &source, &target, "Связано", "#4C91C7", Some(123),
    ).expect("valid connection");

    assert_eq!(map.connections_for_marker(&source).len(), 1);
    assert!(map.remove_marker(&source));
    assert!(map.marker(&source).is_none());
    assert!(map.marker(&target).is_some());
    assert!(map.connection(&connection).is_none());
    assert!(map.connections_for_marker(&target).is_empty());
}

#[test]
fn unlinking_world_object_keeps_map_connection_and_marker_endpoints() {
    let mut map = MapData::default();
    let source = map.add_marker("Источник", "location", 1.0, 2.0);
    let target = map.add_marker("Цель", "event", 3.0, 4.0);
    let connection = map.add_connection_with_metadata(
        &source, &target, "Связано", "#4C91C7", Some(123),
    ).expect("valid connection");

    assert!(map.set_connection_world_object(&connection, None));
    let stored = map.connection(&connection).expect("connection remains");
    assert_eq!(stored["source_id"], source);
    assert_eq!(stored["target_id"], target);
    assert!(stored["world_object_id"].is_null());
    assert_eq!(map.markers.len(), 2);
}


#[test]
fn drawing_style_reads_python_compatible_color_and_width() {
    let drawing = json!({"points": [[0.0, 0.0], [1.0, 1.0]], "color": "#12aBcF", "width": 7.5});
    assert_eq!(drawing_color(&drawing), "#12aBcF");
    assert_eq!(drawing_width(&drawing), 7.5);
}

#[test]
fn malformed_drawing_style_uses_safe_defaults() {
    let drawing = json!({"color": "red", "width": -2.0});
    assert_eq!(drawing_color(&drawing), DRAWING_COLOR);
    assert_eq!(drawing_width(&drawing), DRAWING_WIDTH);
}

#[test]
fn drawing_width_is_clamped_to_a_reasonable_range() {
    assert_eq!(drawing_width(&json!({"width": 0.01})), 0.5);
    assert_eq!(drawing_width(&json!({"width": 1000.0})), 40.0);
}

#[test]
fn undo_last_drawing_removes_only_the_most_recent_stroke() {
    let mut map = MapData::default();
    map.add_drawing(&[(1.0, 2.0)]);
    map.add_drawing(&[(3.0, 4.0), (5.0, 6.0)]);
    assert!(map.remove_last_drawing());
    assert_eq!(map.drawings.len(), 1);
    assert_eq!(drawing_points(&map.drawings[0]), vec![(1.0, 2.0)]);
    assert!(!map.remove_last_drawing());
}

#[test]
fn clearing_drawings_removes_every_stroke() {
    let mut map = MapData::default();
    map.add_drawing(&[(1.0, 2.0)]);
    map.add_drawing(&[(3.0, 4.0)]);
    map.clear_drawings();
    assert!(map.drawings.is_empty());
}

#[test]
fn custom_drawing_style_survives_map_workspace_round_trip() {
    let value = json!({
        "background_asset": "",
        "markers": [],
        "connections": [],
        "drawings": [{"points": [[2.0, 3.0], [4.0, 5.0]], "color": "#abcdef", "width": 6.25}]
    });
    let map = MapData::from_value(Some(value));
    let serialized = map.to_value();
    assert_eq!(serialized["drawings"][0]["color"], "#abcdef");
    assert_eq!(serialized["drawings"][0]["width"], 6.25);
}
