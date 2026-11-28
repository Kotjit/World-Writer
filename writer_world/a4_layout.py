"""A4 geometry helpers shared by the paged WebEngine editor and diagnostics."""
from __future__ import annotations

from math import ceil

A4_WIDTH_PX = 794
A4_HEIGHT_PX = 1123
A4_PAGE_GAP_PX = 36
A4_PAGE_MARGIN_PX = 96


def calculate_a4_fit_scale(
    viewport_width: int,
    viewport_height: int,
    margin: int = 44,
    max_scale: float = 1.0,
) -> float:
    """Return a zoom factor that fits one A4 page inside the available view."""
    available_width = max(1, int(viewport_width) - int(margin))
    available_height = max(1, int(viewport_height) - int(margin))
    scale = min(
        available_width / A4_WIDTH_PX,
        available_height / A4_HEIGHT_PX,
        max(0.1, float(max_scale)),
    )
    return max(0.1, scale)


def calculate_page_stack_height(
    page_count: int,
    page_height: int = A4_HEIGHT_PX,
    page_gap: int = A4_PAGE_GAP_PX,
) -> int:
    """Height of independent sheets with no trailing gap after the last page."""
    if int(page_height) <= 0:
        raise ValueError("page_height must be greater than zero")
    pages = max(1, int(page_count))
    gap = max(0, int(page_gap))
    return pages * int(page_height) + (pages - 1) * gap


def calculate_printable_height(
    page_height: int = A4_HEIGHT_PX,
    top_margin: int = A4_PAGE_MARGIN_PX,
    bottom_margin: int = A4_PAGE_MARGIN_PX,
) -> int:
    """Return the writable inner height of one A4 page."""
    if int(page_height) <= 0:
        raise ValueError("page_height must be greater than zero")
    usable = int(page_height) - max(0, int(top_margin)) - max(0, int(bottom_margin))
    if usable <= 0:
        raise ValueError("A4 margins leave no printable page area")
    return usable


def estimate_pages_from_content_height(
    content_height: float,
    printable_height: int | None = None,
) -> int:
    """A lightweight estimate for diagnostics; the browser DOM owns real flow."""
    height = A4_HEIGHT_PX - 2 * A4_PAGE_MARGIN_PX if printable_height is None else int(printable_height)
    if height <= 0:
        raise ValueError("printable_height must be greater than zero")
    return max(1, int(ceil(max(0.0, float(content_height)) / height)))
