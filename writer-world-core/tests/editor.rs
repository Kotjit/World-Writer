use writer_world_core::editor::{clamp_position, compare_positions, move_horizontal, TextPosition, TextSelection};

#[test]
fn position_order_is_lexicographic() {
    assert!(compare_positions(TextPosition { paragraph: 0, offset: 99 }, TextPosition { paragraph: 1, offset: 0 }).is_lt());
}

#[test]
fn cursor_moves_forward_and_backward_inside_paragraph() {
    let lengths = [4];
    let p = TextPosition { paragraph: 0, offset: 2 };
    assert_eq!(move_horizontal(p, true, &lengths).offset, 3);
    assert_eq!(move_horizontal(p, false, &lengths).offset, 1);
}

#[test]
fn cursor_stops_at_document_edges() {
    let lengths = [2, 1];
    assert_eq!(move_horizontal(TextPosition { paragraph: 0, offset: 0 }, false, &lengths), TextPosition { paragraph: 0, offset: 0 });
    assert_eq!(move_horizontal(TextPosition { paragraph: 1, offset: 1 }, true, &lengths), TextPosition { paragraph: 1, offset: 1 });
}

#[test]
fn empty_selection_is_collapsed() {
    let position = TextPosition { paragraph: 1, offset: 3 };
    assert!(TextSelection { anchor: position, focus: position }.is_collapsed());
}

#[test]
fn out_of_range_positions_are_clamped() {
    assert_eq!(clamp_position(TextPosition { paragraph: 7, offset: 100 }, &[2, 3]), TextPosition { paragraph: 1, offset: 3 });
}
