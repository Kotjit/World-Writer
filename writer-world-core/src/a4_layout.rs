//! Геометрия A4 для постраничного редактора и диагностики.

use crate::error::{Error, Result};

pub const A4_WIDTH_PX: i64 = 794;
pub const A4_HEIGHT_PX: i64 = 1123;
pub const A4_PAGE_GAP_PX: i64 = 36;
pub const A4_PAGE_MARGIN_PX: i64 = 96;

/// Масштаб, при котором один лист A4 помещается в область просмотра
/// (поля 44 px, без увеличения выше 100%).
pub fn calculate_a4_fit_scale(viewport_width: i64, viewport_height: i64) -> f64 {
    calculate_a4_fit_scale_with(viewport_width, viewport_height, 44, 1.0)
}

pub fn calculate_a4_fit_scale_with(
    viewport_width: i64,
    viewport_height: i64,
    margin: i64,
    max_scale: f64,
) -> f64 {
    let available_width = (viewport_width - margin).max(1) as f64;
    let available_height = (viewport_height - margin).max(1) as f64;
    let scale = (available_width / A4_WIDTH_PX as f64)
        .min(available_height / A4_HEIGHT_PX as f64)
        .min(max_scale.max(0.1));
    scale.max(0.1)
}

/// Высота стопки листов с промежутками и без зазора после последнего.
pub fn calculate_page_stack_height(page_count: i64) -> i64 {
    // Константы корректны, ошибка здесь невозможна.
    calculate_page_stack_height_with(page_count, A4_HEIGHT_PX, A4_PAGE_GAP_PX).unwrap_or(A4_HEIGHT_PX)
}

pub fn calculate_page_stack_height_with(page_count: i64, page_height: i64, page_gap: i64) -> Result<i64> {
    if page_height <= 0 {
        return Err(Error::validation("page_height must be greater than zero"));
    }
    let pages = page_count.max(1);
    let gap = page_gap.max(0);
    Ok(pages * page_height + (pages - 1) * gap)
}

/// Рабочая высота страницы внутри стандартных полей.
pub fn calculate_printable_height() -> i64 {
    A4_HEIGHT_PX - 2 * A4_PAGE_MARGIN_PX
}

pub fn calculate_printable_height_with(page_height: i64, top_margin: i64, bottom_margin: i64) -> Result<i64> {
    if page_height <= 0 {
        return Err(Error::validation("page_height must be greater than zero"));
    }
    let usable = page_height - top_margin.max(0) - bottom_margin.max(0);
    if usable <= 0 {
        return Err(Error::validation("A4 margins leave no printable page area"));
    }
    Ok(usable)
}

/// Грубая оценка числа страниц для диагностики (не движок пагинации).
pub fn estimate_pages_from_content_height(content_height: f64) -> i64 {
    estimate_pages_from_content_height_with(content_height, None)
        .unwrap_or(1)
}

pub fn estimate_pages_from_content_height_with(
    content_height: f64,
    printable_height: Option<i64>,
) -> Result<i64> {
    let height = printable_height.unwrap_or(A4_HEIGHT_PX - 2 * A4_PAGE_MARGIN_PX);
    if height <= 0 {
        return Err(Error::validation("printable_height must be greater than zero"));
    }
    let pages = (content_height.max(0.0) / height as f64).ceil() as i64;
    Ok(pages.max(1))
}
