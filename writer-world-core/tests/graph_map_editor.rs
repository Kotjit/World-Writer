use writer_world_core::editor::{clamp_position, move_horizontal, TextPosition, TextSelection};
use writer_world_core::map_model::{MapViewport, Point};
use writer_world_core::story_graph::{StoryEdge, StoryGraph, StoryNode};

fn node(id: i64) -> StoryNode { StoryNode { id, title: format!("Node {id}"), node_type: "event".into() } }
fn edge(from: i64, to: i64) -> StoryEdge { StoryEdge { from, to, edge_type: "next".into(), label: String::new() } }

#[test]
fn graph_rejects_duplicate_nodes_and_edges() {
    let mut graph = StoryGraph::default();
    graph.add_node(node(1)).unwrap();
    assert!(graph.add_node(node(1)).is_err());
    graph.add_node(node(2)).unwrap();
    graph.add_edge(edge(1, 2)).unwrap();
    assert!(graph.add_edge(edge(1, 2)).is_err());
}

#[test]
fn graph_rejects_edges_with_missing_endpoints() {
    let mut graph = StoryGraph::default();
    graph.add_node(node(1)).unwrap();
    assert!(graph.add_edge(edge(1, 2)).is_err());
}

#[test]
fn graph_finds_reachable_nodes_and_cycles() {
    let mut graph = StoryGraph::default();
    for id in 1..=3 { graph.add_node(node(id)).unwrap(); }
    graph.add_edge(edge(1, 2)).unwrap();
    graph.add_edge(edge(2, 3)).unwrap();
    assert_eq!(graph.reachable_from(1), vec![1, 2, 3]);
    assert!(!graph.has_cycle());
    graph.add_edge(edge(3, 1)).unwrap();
    assert!(graph.has_cycle());
}

#[test]
fn removing_graph_node_also_removes_its_edges() {
    let mut graph = StoryGraph::default();
    graph.add_node(node(1)).unwrap();
    graph.add_node(node(2)).unwrap();
    graph.add_edge(edge(1, 2)).unwrap();
    assert!(graph.remove_node(1));
    assert!(graph.edges.is_empty());
}

#[test]
fn map_coordinate_transforms_are_inverses() {
    let viewport = MapViewport { origin: Point { x: 100.0, y: 50.0 }, zoom: 2.0, width: 800.0, height: 600.0 };
    let original = Point { x: 230.0, y: 140.0 };
    let screen = viewport.map_to_screen(original);
    let restored = viewport.screen_to_map(screen);
    assert!((restored.x - original.x).abs() < 1e-9);
    assert!((restored.y - original.y).abs() < 1e-9);
}

#[test]
fn zoom_at_cursor_keeps_the_map_point_under_cursor_fixed() {
    let mut viewport = MapViewport { origin: Point { x: 10.0, y: 20.0 }, zoom: 1.0, width: 800.0, height: 600.0 };
    let cursor = Point { x: 240.0, y: 180.0 };
    let before = viewport.screen_to_map(cursor);
    viewport.zoom_at(cursor, 1.5);
    let after = viewport.screen_to_map(cursor);
    assert!((before.x - after.x).abs() < 1e-9);
    assert!((before.y - after.y).abs() < 1e-9);
}

#[test]
fn invalid_zoom_uses_a_safe_default() {
    let viewport = MapViewport { zoom: f64::NAN, ..MapViewport::default() };
    assert_eq!(viewport.valid_zoom(), 1.0);
}

#[test]
fn cursor_moves_across_paragraph_boundaries() {
    let lengths = [3, 2];
    assert_eq!(move_horizontal(TextPosition { paragraph: 0, offset: 3 }, true, &lengths), TextPosition { paragraph: 1, offset: 0 });
    assert_eq!(move_horizontal(TextPosition { paragraph: 1, offset: 0 }, false, &lengths), TextPosition { paragraph: 0, offset: 3 });
}

#[test]
fn cursor_positions_are_clamped_to_document_bounds() {
    assert_eq!(clamp_position(TextPosition { paragraph: 9, offset: 99 }, &[3, 2]), TextPosition { paragraph: 1, offset: 2 });
    assert_eq!(clamp_position(TextPosition { paragraph: 0, offset: 10 }, &[]), TextPosition::default());
}

#[test]
fn selection_reports_order_independently_of_drag_direction() {
    let selection = TextSelection { anchor: TextPosition { paragraph: 1, offset: 2 }, focus: TextPosition { paragraph: 0, offset: 4 } };
    assert_eq!(selection.ordered(), (TextPosition { paragraph: 0, offset: 4 }, TextPosition { paragraph: 1, offset: 2 }));
    assert!(!selection.is_collapsed());
}
