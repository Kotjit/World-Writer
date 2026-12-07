use writer_world_core::story_graph::{StoryEdge, StoryGraph, StoryNode};

fn node(id: i64) -> StoryNode { StoryNode { id, title: format!("Node {id}"), node_type: "scene".into() } }
fn edge(from: i64, to: i64) -> StoryEdge { StoryEdge { from, to, edge_type: "next".into(), label: String::new() } }

#[test]
fn graph_accepts_unique_nodes_and_edges() {
    let mut graph = StoryGraph::default();
    graph.add_node(node(1)).unwrap();
    graph.add_node(node(2)).unwrap();
    graph.add_edge(edge(1, 2)).unwrap();
    assert_eq!(graph.edges.len(), 1);
}

#[test]
fn graph_rejects_duplicate_node_ids() {
    let mut graph = StoryGraph::default();
    graph.add_node(node(1)).unwrap();
    assert!(graph.add_node(node(1)).is_err());
}

#[test]
fn graph_detects_cycles() {
    let mut graph = StoryGraph::default();
    for id in 1..=3 { graph.add_node(node(id)).unwrap(); }
    graph.add_edge(edge(1, 2)).unwrap();
    graph.add_edge(edge(2, 3)).unwrap();
    assert!(!graph.has_cycle());
    graph.add_edge(edge(3, 1)).unwrap();
    assert!(graph.has_cycle());
}

#[test]
fn removing_node_removes_incident_edges() {
    let mut graph = StoryGraph::default();
    graph.add_node(node(1)).unwrap();
    graph.add_node(node(2)).unwrap();
    graph.add_edge(edge(1, 2)).unwrap();
    assert!(graph.remove_node(2));
    assert!(graph.edges.is_empty());
}
