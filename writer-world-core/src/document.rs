//! Базовые типы форматирования текста документа.
//!
//! Значения по умолчанию соответствуют стандартному абзацу редактора.

pub const DEFAULT_FONT_FAMILY: &str = "Arial";
pub const DEFAULT_FONT_SIZE_PT: f32 = 12.0;

#[derive(Debug, Clone, PartialEq)]
pub struct CharStyle {
    pub font_family: Option<String>,
    pub font_size_pt: Option<f32>,
    pub bold: bool,
    pub italic: bool,
    pub underline: bool,
    pub strike: bool,
    pub color: Option<String>,
    pub background: Option<String>,
}

impl Default for CharStyle {
    fn default() -> Self {
        Self {
            font_family: None,
            font_size_pt: None,
            bold: false,
            italic: false,
            underline: false,
            strike: false,
            color: None,
            background: None,
        }
    }
}

impl CharStyle {
    /// Эффективное семейство шрифта с учётом значения по умолчанию.
    pub fn effective_font_family(&self) -> &str {
        self.font_family.as_deref().unwrap_or(DEFAULT_FONT_FAMILY)
    }

    /// Эффективный размер в пунктах с учётом значения по умолчанию.
    pub fn effective_font_size_pt(&self) -> f32 {
        self.font_size_pt
            .filter(|size| size.is_finite() && *size > 0.0)
            .unwrap_or(DEFAULT_FONT_SIZE_PT)
    }
}

#[derive(Debug, Clone, PartialEq, Default)]
pub struct TextRun {
    pub text: String,
    pub style: CharStyle,
}

#[derive(Debug, Clone, PartialEq, Default)]
pub struct ParagraphStyle {
    pub name: String,
    pub alignment: String,
    pub indent_left: f32,
    pub indent_right: f32,
    pub first_line_indent: f32,
    pub space_before: f32,
    pub space_after: f32,
    pub line_spacing: f32,
}

#[derive(Debug, Clone, PartialEq, Default)]
pub struct Paragraph {
    pub runs: Vec<TextRun>,
    pub style: ParagraphStyle,
}

impl Paragraph {
    pub fn plain_text(&self) -> String {
        let mut text = String::new();
        for run in &self.runs {
            text.push_str(&run.text);
        }
        text
    }
}

#[derive(Debug, Clone, PartialEq, Default)]
pub struct Document {
    pub paragraphs: Vec<Paragraph>,
}

impl Document {
    pub fn plain_text(&self) -> String {
        self.paragraphs
            .iter()
            .map(Paragraph::plain_text)
            .collect::<Vec<_>>()
            .join("\n")
    }
}
