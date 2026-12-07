use writer_world_core::models::{
    BoardCardPatch, ConnectionPatch, ConnectionSpec, PageKind, PagePatch,
    StoryVariablePatch, WorldObjectPatch,
};

#[test]
fn page_kind_uses_stable_database_values() {
    assert_eq!(PageKind::Page.as_str(), "page");
    assert_eq!(PageKind::Folder.as_str(), "folder");
}

#[test]
fn connection_spec_defaults_to_a_directed_arrow() {
    let spec = ConnectionSpec::default();
    assert_eq!(spec.connection_type, "arrow");
    assert!(spec.label.is_empty());
    assert_eq!(spec.source_anchor, "right");
    assert_eq!(spec.target_anchor, "left");
}

#[test]
fn empty_page_patch_means_no_changes() {
    let patch = PagePatch::default();
    assert!(patch.title.is_none());
    assert!(patch.content.is_none());
    assert!(patch.parent_id.is_none());
    assert!(patch.sort_order.is_none());
    assert!(patch.node_type.is_none());
}

#[test]
fn page_patch_can_explicitly_move_page_to_root() {
    let patch = PagePatch { parent_id: Some(None), ..PagePatch::default() };
    assert_eq!(patch.parent_id, Some(None));
}

#[test]
fn object_patch_only_contains_optional_fields() {
    let patch = WorldObjectPatch::default();
    assert!(patch.name.is_none());
    assert!(patch.short_description.is_none());
    assert!(patch.description.is_none());
    assert!(patch.image_path.is_none());
    assert!(patch.extra_json.is_none());
}

#[test]
fn card_patch_can_clear_linked_object() {
    let patch = BoardCardPatch { linked_object_id: Some(None), ..BoardCardPatch::default() };
    assert_eq!(patch.linked_object_id, Some(None));
}

#[test]
fn connection_patch_defaults_to_no_changes() {
    let patch = ConnectionPatch::default();
    assert!(patch.connection_type.is_none());
    assert!(patch.label.is_none());
    assert!(patch.source_anchor.is_none());
    assert!(patch.target_anchor.is_none());
}

#[test]
fn story_variable_patch_defaults_to_no_changes() {
    let patch = StoryVariablePatch::default();
    assert!(patch.name.is_none());
    assert!(patch.value_type.is_none());
    assert!(patch.initial_value.is_none());
    assert!(patch.description.is_none());
}
