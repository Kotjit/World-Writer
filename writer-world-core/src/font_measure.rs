//! Измерение текста по настоящим шрифтам Windows (из C:\Windows\Fonts).
//!
//! Ширина считается по сумме ширин символов без кернинга. Если шрифт не найден,
//! используется приблизительная ширина, как в `FixedMeasurer`.

use std::collections::HashMap;
use std::path::PathBuf;

use fontdue::{Font, FontSettings};

use crate::document::{CharStyle, DEFAULT_FONT_FAMILY, DEFAULT_FONT_SIZE_PT};
use crate::layout::TextMeasurer;

/// Семейство и файлы: обычный, полужирный, курсив, полужирный курсив.
const FAMILIES: [(&str, [&str; 4]); 7] = [
    ("Arial", ["arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"]),
    ("Times New Roman", ["times.ttf", "timesbd.ttf", "timesi.ttf", "timesbi.ttf"]),
    ("Calibri", ["calibri.ttf", "calibrib.ttf", "calibrii.ttf", "calibriz.ttf"]),
    ("Segoe UI", ["segoeui.ttf", "segoeuib.ttf", "segoeuii.ttf", "segoeuiz.ttf"]),
    ("Courier New", ["cour.ttf", "courbd.ttf", "couri.ttf", "courbi.ttf"]),
    ("Georgia", ["georgia.ttf", "georgiab.ttf", "georgiai.ttf", "georgiaz.ttf"]),
    ("Verdana", ["verdana.ttf", "verdanab.ttf", "verdanai.ttf", "verdanaz.ttf"]),
];

/// Все загруженные шрифты, по имени семейства и стилю.
pub struct FontSet {
    fonts: HashMap<(String, bool, bool), Font>,
}

impl FontSet {
    /// Читает шрифты из системной папки; отсутствующие файлы пропускаются.
    pub fn load() -> FontSet {
        let dir = PathBuf::from(r"C:\Windows\Fonts");
        let mut fonts = HashMap::new();
        for (family, files) in FAMILIES {
            for (index, file) in files.iter().enumerate() {
                let bold = index == 1 || index == 3;
                let italic = index == 2 || index == 3;
                let Ok(bytes) = std::fs::read(dir.join(file)) else {
                    continue;
                };
                if let Ok(font) = Font::from_bytes(bytes, FontSettings::default()) {
                    fonts.insert((family.to_string(), bold, italic), font);
                }
            }
        }
        FontSet { fonts }
    }

    /// Шрифт для стиля; если нужного начертания нет — обычный того же семейства, затем Arial.
    fn get(&self, family: &str, bold: bool, italic: bool) -> Option<&Font> {
        let candidates = [
            (family.to_string(), bold, italic),
            (family.to_string(), false, false),
            (DEFAULT_FONT_FAMILY.to_string(), false, false),
        ];
        candidates.iter().find_map(|key| self.fonts.get(key))
    }
}

/// Измеритель для раскладки: держит ссылку на загруженные шрифты.
pub struct FontMeasurer {
    fonts: std::sync::Arc<FontSet>,
}

impl FontMeasurer {
    pub fn new(fonts: std::sync::Arc<FontSet>) -> FontMeasurer {
        FontMeasurer { fonts }
    }

    fn px(style: &CharStyle) -> f32 {
        style.font_size_pt.unwrap_or(DEFAULT_FONT_SIZE_PT) * 4.0 / 3.0
    }
}

impl TextMeasurer for FontMeasurer {
    fn text_width(&self, text: &str, style: &CharStyle) -> f32 {
        let px = Self::px(style);
        let family = style.font_family.as_deref().unwrap_or(DEFAULT_FONT_FAMILY);
        match self.fonts.get(family, style.bold, style.italic) {
            Some(font) => text.chars().map(|c| font.metrics(c, px).advance_width).sum(),
            None => text.chars().count() as f32 * px * 0.5,
        }
    }

    fn line_height(&self, style: &CharStyle) -> f32 {
        let px = Self::px(style);
        let family = style.font_family.as_deref().unwrap_or(DEFAULT_FONT_FAMILY);
        match self.fonts.get(family, style.bold, style.italic) {
            Some(font) => font
                .horizontal_line_metrics(px)
                .map(|metrics| metrics.new_line_size)
                .unwrap_or(px * 1.2),
            None => px * 1.2,
        }
    }
}
