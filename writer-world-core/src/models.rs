//! Строки таблиц проекта в виде типизированных структур.

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum PageKind {
    Page,
    Folder,
}

impl PageKind {
    pub fn as_str(self) -> &'static str {
        match self {
            PageKind::Page => "page",
            PageKind::Folder => "folder",
        }
    }
}

#[derive(Debug, Clone, PartialEq, Default)]
pub struct Page {
    pub id: i64,
    pub parent_id: Option<i64>,
    /// `"page"` или `"folder"`.
    pub node_type: String,
    pub title: String,
    pub content: String,
    pub sort_order: i64,
    pub created_at: String,
    pub updated_at: String,
}

#[derive(Debug, Clone, PartialEq, Default)]
pub struct Category {
    pub id: i64,
    pub name: String,
    pub is_default: bool,
    pub sort_order: i64,
}

#[derive(Debug, Clone, PartialEq, Default)]
pub struct WorldObject {
    pub id: i64,
    pub category_id: i64,
    pub name: String,
    pub short_description: String,
    pub description: String,
    pub image_path: String,
    pub extra_json: String,
    pub sort_order: i64,
    pub created_at: String,
    pub updated_at: String,
}

#[derive(Debug, Clone, PartialEq, Default)]
pub struct Board {
    pub id: i64,
    pub title: String,
    pub created_at: String,
}

#[derive(Debug, Clone, PartialEq, Default)]
pub struct BoardCard {
    pub id: i64,
    pub board_id: i64,
    pub card_type: String,
    pub title: String,
    pub content: String,
    pub x: f64,
    pub y: f64,
    pub width: f64,
    pub height: f64,
    pub color: String,
    pub linked_object_type: String,
    pub linked_object_id: Option<i64>,
    pub extra_json: String,
}

#[derive(Debug, Clone, PartialEq, Default)]
pub struct BoardConnection {
    pub id: i64,
    pub board_id: i64,
    pub source_card_id: i64,
    pub target_card_id: i64,
    pub connection_type: String,
    pub label: String,
    pub source_anchor: String,
    pub target_anchor: String,
}

#[derive(Debug, Clone, PartialEq, Default)]
pub struct StoryVariable {
    pub id: i64,
    pub board_id: i64,
    pub name: String,
    pub value_type: String,
    pub initial_value: String,
    pub description: String,
}

// ---- Частичные обновления (аналог `**fields` в Python-версии) -----------------
// `None` означает «не менять поле».

#[derive(Debug, Clone, Default)]
pub struct PagePatch {
    pub title: Option<String>,
    pub content: Option<String>,
    /// `Some(None)` переносит страницу в корень.
    pub parent_id: Option<Option<i64>>,
    pub sort_order: Option<i64>,
    pub node_type: Option<PageKind>,
}

#[derive(Debug, Clone, Default)]
pub struct WorldObjectPatch {
    pub name: Option<String>,
    pub short_description: Option<String>,
    pub description: Option<String>,
    pub image_path: Option<String>,
    pub extra_json: Option<String>,
}

#[derive(Debug, Clone, Default)]
pub struct BoardCardPatch {
    pub card_type: Option<String>,
    pub title: Option<String>,
    pub content: Option<String>,
    pub x: Option<f64>,
    pub y: Option<f64>,
    pub width: Option<f64>,
    pub height: Option<f64>,
    pub color: Option<String>,
    pub linked_object_type: Option<String>,
    pub linked_object_id: Option<Option<i64>>,
    pub extra_json: Option<String>,
}

#[derive(Debug, Clone, Default)]
pub struct ConnectionPatch {
    pub connection_type: Option<String>,
    pub label: Option<String>,
    pub source_anchor: Option<String>,
    pub target_anchor: Option<String>,
}

#[derive(Debug, Clone, Default)]
pub struct StoryVariablePatch {
    pub name: Option<String>,
    pub value_type: Option<String>,
    pub initial_value: Option<String>,
    pub description: Option<String>,
}

/// Параметры новой связи. По умолчанию: обычная стрелка справа налево.
#[derive(Debug, Clone)]
pub struct ConnectionSpec {
    pub connection_type: String,
    pub label: String,
    pub source_anchor: String,
    pub target_anchor: String,
}

impl Default for ConnectionSpec {
    fn default() -> Self {
        ConnectionSpec {
            connection_type: "arrow".to_string(),
            label: String::new(),
            source_anchor: "right".to_string(),
            target_anchor: "left".to_string(),
        }
    }
}
