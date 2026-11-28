import unittest

from writer_world.a4_layout import (
    A4_HEIGHT_PX,
    A4_PAGE_GAP_PX,
    A4_WIDTH_PX,
    calculate_a4_fit_scale,
    calculate_page_stack_height,
    calculate_printable_height,
    estimate_pages_from_content_height,
)


class A4LayoutTests(unittest.TestCase):
    def test_a4_dimensions_match_the_webengine_sheet(self):
        self.assertEqual((A4_WIDTH_PX, A4_HEIGHT_PX), (794, 1123))
        self.assertEqual(A4_PAGE_GAP_PX, 36)

    def test_full_sheet_fits_without_upscaling(self):
        self.assertEqual(calculate_a4_fit_scale(900, 1200), 1.0)

    def test_portrait_sheet_is_limited_by_view_height(self):
        scale = calculate_a4_fit_scale(1000, 800)
        self.assertLess(scale, 1.0)
        self.assertAlmostEqual(scale * A4_HEIGHT_PX, 756, delta=1)

    def test_narrow_view_is_limited_by_width(self):
        scale = calculate_a4_fit_scale(500, 1200)
        self.assertAlmostEqual(scale * A4_WIDTH_PX, 456, delta=1)

    def test_tiny_view_has_safe_minimum_scale(self):
        self.assertEqual(calculate_a4_fit_scale(1, 1), 0.1)

    def test_page_stack_has_a_real_gap_and_no_trailing_gap(self):
        self.assertEqual(calculate_page_stack_height(1), 1123)
        self.assertEqual(calculate_page_stack_height(2), 2282)
        self.assertEqual(calculate_page_stack_height(3), 3441)

    def test_page_stack_supports_legacy_contiguous_geometry_when_requested(self):
        self.assertEqual(calculate_page_stack_height(2, page_gap=0), 2246)

    def test_page_stack_rejects_impossible_page_height(self):
        with self.assertRaises(ValueError):
            calculate_page_stack_height(2, page_height=0)

    def test_page_stack_never_has_zero_pages(self):
        self.assertEqual(calculate_page_stack_height(0), A4_HEIGHT_PX)

    def test_printable_height_uses_the_selected_margins(self):
        self.assertEqual(calculate_printable_height(), 931)
        self.assertEqual(calculate_printable_height(top_margin=80, bottom_margin=100), 943)

    def test_printable_height_rejects_impossible_margins(self):
        with self.assertRaises(ValueError):
            calculate_printable_height(top_margin=600, bottom_margin=600)

    def test_diagnostic_page_estimate_is_not_the_pagination_engine(self):
        self.assertEqual(estimate_pages_from_content_height(1), 1)
        self.assertEqual(estimate_pages_from_content_height(930), 1)
        self.assertEqual(estimate_pages_from_content_height(932), 2)
        self.assertEqual(estimate_pages_from_content_height(1863), 3)


if __name__ == "__main__":
    unittest.main()
