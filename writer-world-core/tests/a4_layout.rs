use writer_world_core::a4_layout::*;

#[test]
fn a4_dimensions_match_the_native_sheet() {
    assert_eq!((A4_WIDTH_PX, A4_HEIGHT_PX), (794, 1123));
    assert_eq!(A4_PAGE_GAP_PX, 36);
}

#[test]
fn full_sheet_fits_without_upscaling() {
    assert_eq!(calculate_a4_fit_scale(900, 1200), 1.0);
}

#[test]
fn portrait_sheet_is_limited_by_view_height() {
    let scale = calculate_a4_fit_scale(1000, 800);
    assert!(scale < 1.0);
    assert!((scale * A4_HEIGHT_PX as f64 - 756.0).abs() <= 1.0);
}

#[test]
fn narrow_view_is_limited_by_width() {
    let scale = calculate_a4_fit_scale(500, 1200);
    assert!((scale * A4_WIDTH_PX as f64 - 456.0).abs() <= 1.0);
}

#[test]
fn tiny_view_has_safe_minimum_scale() {
    assert_eq!(calculate_a4_fit_scale(1, 1), 0.1);
}

#[test]
fn page_stack_has_a_real_gap_and_no_trailing_gap() {
    assert_eq!(calculate_page_stack_height(1), 1123);
    assert_eq!(calculate_page_stack_height(2), 2282);
    assert_eq!(calculate_page_stack_height(3), 3441);
}

#[test]
fn page_stack_supports_legacy_contiguous_geometry_when_requested() {
    assert_eq!(calculate_page_stack_height_with(2, A4_HEIGHT_PX, 0).unwrap(), 2246);
}

#[test]
fn page_stack_rejects_impossible_page_height() {
    assert!(calculate_page_stack_height_with(2, 0, A4_PAGE_GAP_PX).is_err());
}

#[test]
fn page_stack_never_has_zero_pages() {
    assert_eq!(calculate_page_stack_height(0), A4_HEIGHT_PX);
}

#[test]
fn printable_height_uses_the_selected_margins() {
    assert_eq!(calculate_printable_height(), 931);
    assert_eq!(calculate_printable_height_with(A4_HEIGHT_PX, 80, 100).unwrap(), 943);
}

#[test]
fn printable_height_rejects_impossible_margins() {
    assert!(calculate_printable_height_with(A4_HEIGHT_PX, 600, 600).is_err());
}

#[test]
fn diagnostic_page_estimate_is_not_the_pagination_engine() {
    assert_eq!(estimate_pages_from_content_height(1.0), 1);
    assert_eq!(estimate_pages_from_content_height(930.0), 1);
    assert_eq!(estimate_pages_from_content_height(932.0), 2);
    assert_eq!(estimate_pages_from_content_height(1863.0), 3);
}
