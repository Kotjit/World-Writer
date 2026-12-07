//! Граф связей сюжета и проверка его целостности.

use std::collections::{HashMap, HashSet, VecDeque};

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct StoryNode {
    pub id: i64,
    pub title: String,
    pub node_type: String,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct StoryEdge {
    pub from: i64,
    pub to: i64,
    pub edge_type: String,
    pub label: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct StoryGraph {
    pub nodes: Vec<StoryNode>,
    pub edges: Vec<StoryEdge>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum GraphError {
    DuplicateNode(i64),
    MissingNode(i64),
    DuplicateEdge(i64, i64),
}

impl StoryGraph {
    pub fn add_node(&mut self, node: StoryNode) -> Result<(), GraphError> {
        if self.nodes.iter().any(|existing| existing.id == node.id) {
            return Err(GraphError::DuplicateNode(node.id));
        }
        self.nodes.push(node);
        Ok(())
    }

    pub fn add_edge(&mut self, edge: StoryEdge) -> Result<(), GraphError> {
        if !self.contains_node(edge.from) { return Err(GraphError::MissingNode(edge.from)); }
        if !self.contains_node(edge.to) { return Err(GraphError::MissingNode(edge.to)); }
        if self.edges.iter().any(|existing| existing.from == edge.from && existing.to == edge.to && existing.edge_type == edge.edge_type) {
            return Err(GraphError::DuplicateEdge(edge.from, edge.to));
        }
        self.edges.push(edge);
        Ok(())
    }

    pub fn contains_node(&self, id: i64) -> bool {
        self.nodes.iter().any(|node| node.id == id)
    }

    pub fn outgoing(&self, id: i64) -> impl Iterator<Item = &StoryEdge> {
        self.edges.iter().filter(move |edge| edge.from == id)
    }

    pub fn incoming(&self, id: i64) -> impl Iterator<Item = &StoryEdge> {
        self.edges.iter().filter(move |edge| edge.to == id)
    }

    /// Возвращает все достижимые узлы в порядке обхода в ширину.
    pub fn reachable_from(&self, start: i64) -> Vec<i64> {
        if !self.contains_node(start) { return Vec::new(); }
        let mut visited = HashSet::new();
        let mut queue = VecDeque::from([start]);
        let mut result = Vec::new();
        while let Some(current) = queue.pop_front() {
            if !visited.insert(current) { continue; }
            result.push(current);
            for edge in self.outgoing(current) {
                if !visited.contains(&edge.to) { queue.push_back(edge.to); }
            }
        }
        result
    }

    /// Проверяет, существует ли ориентированный цикл в графе.
    pub fn has_cycle(&self) -> bool {
        let mut indegree: HashMap<i64, usize> = self.nodes.iter().map(|node| (node.id, 0)).collect();
        for edge in &self.edges {
            if let Some(degree) = indegree.get_mut(&edge.to) { *degree += 1; }
        }
        let mut queue: VecDeque<i64> = indegree.iter().filter_map(|(id, degree)| (*degree == 0).then_some(*id)).collect();
        let mut removed = 0usize;
        while let Some(id) = queue.pop_front() {
            removed += 1;
            for edge in self.outgoing(id) {
                if let Some(degree) = indegree.get_mut(&edge.to) {
                    *degree -= 1;
                    if *degree == 0 { queue.push_back(edge.to); }
                }
            }
        }
        removed != self.nodes.len()
    }

    pub fn remove_node(&mut self, id: i64) -> bool {
        let old_len = self.nodes.len();
        self.nodes.retain(|node| node.id != id);
        let removed = self.nodes.len() != old_len;
        if removed { self.edges.retain(|edge| edge.from != id && edge.to != id); }
        removed
    }
}
