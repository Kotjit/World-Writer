//! Примитивы измерения и переноса текста для постраничного редактора.

use crate::document::{CharStyle, Document, Paragraph};

/// Абстракция измерения текста. Реализация может использовать системные шрифты
/// или детерминированный измеритель для тестов.
pub trait TextMeasurer {
    fn text_width(&self, text: &str, style: &CharStyle) -> f32;
    fn line_height(&self, style: &CharStyle) -> f32;
}

/// Простая приблизительная метрика для тестов и систем без доступных шрифтов.
#[derive(Debug, Clone, Copy, Default)]
pub struct FixedMeasurer;

impl TextMeasurer for FixedMeasurer {
    fn text_width(&self, text: &str, style: &CharStyle) -> f32 {
        let size = style.effective_font_size_pt() * 4.0 / 3.0;
        text.chars().map(|ch| {
            if ch == '\t' { size * 2.0 }
            else if ch.is_ascii_whitespace() { size * 0.28 }
            else if ch.is_ascii_punctuation() { size * 0.34 }
            else if ch.is_ascii() { size * 0.52 }
            else { size * 0.58 }
        }).sum()
    }

    fn line_height(&self, style: &CharStyle) -> f32 {
        style.effective_font_size_pt() * 4.0 / 3.0 * 1.2
    }
}

#[derive(Debug, Clone, PartialEq)]
pub struct LaidOutLine {
    pub text: String,
    pub width: f32,
    pub height: f32,
    pub paragraph_index: usize,
    pub first_in_paragraph: bool,
    pub last_in_paragraph: bool,
}

#[derive(Debug, Clone, PartialEq, Default)]
pub struct TextLayout {
    pub lines: Vec<LaidOutLine>,
    pub total_height: f32,
    pub max_width: f32,
}

/// Переносит текст на строки по словам. Слово длиннее доступной ширины
/// делится по символам, чтобы ни одна строка не выходила за границу.
pub fn wrap_text<M: TextMeasurer>(text: &str, max_width: f32, style: &CharStyle, measurer: &M) -> Vec<(String, f32)> {
    let width_limit = if max_width.is_finite() { max_width.max(1.0) } else { 1.0 };
    if text.is_empty() {
        return vec![(String::new(), 0.0)];
    }
    let mut output = Vec::new();
    let mut line = String::new();
    let mut line_width = 0.0;
    for word in text.split_whitespace() {
        let word_width = measurer.text_width(word, style);
        let space_width = if line.is_empty() { 0.0 } else { measurer.text_width(" ", style) };
        if !line.is_empty() && line_width + space_width + word_width <= width_limit {
            line.push(' ');
            line.push_str(word);
            line_width += space_width + word_width;
            continue;
        }
        if !line.is_empty() {
            output.push((std::mem::take(&mut line), line_width));
            line_width = 0.0;
        }
        if word_width <= width_limit {
            line.push_str(word);
            line_width = word_width;
            continue;
        }
        let mut piece = String::new();
        let mut piece_width = 0.0;
        for ch in word.chars() {
            let char_width = measurer.text_width(&ch.to_string(), style);
            if !piece.is_empty() && piece_width + char_width > width_limit {
                output.push((std::mem::take(&mut piece), piece_width));
                piece_width = 0.0;
            }
            piece.push(ch);
            piece_width += char_width;
        }
        line = piece;
        line_width = piece_width;
    }
    if !line.is_empty() || output.is_empty() {
        output.push((line, line_width));
    }
    output
}

/// Строит базовую раскладку документа без учёта сложных HTML-вставок.
pub fn layout_document<M: TextMeasurer>(document: &Document, width: f32, measurer: &M) -> TextLayout {
    let mut result = TextLayout::default();
    for (paragraph_index, paragraph) in document.paragraphs.iter().enumerate() {
        layout_paragraph(paragraph, paragraph_index, width, measurer, &mut result);
    }
    result
}

fn layout_paragraph<M: TextMeasurer>(paragraph: &Paragraph, paragraph_index: usize, width: f32, measurer: &M, result: &mut TextLayout) {
    let text = paragraph.plain_text();
    let style = paragraph.runs.first().map(|run| &run.style).cloned().unwrap_or_default();
    let wrapped = wrap_text(&text, width, &style, measurer);
    let line_height = measurer.line_height(&style);
    let count = wrapped.len();
    for (index, (text, line_width)) in wrapped.into_iter().enumerate() {
        result.max_width = result.max_width.max(line_width);
        result.total_height += line_height;
        result.lines.push(LaidOutLine {
            text,
            width: line_width,
            height: line_height,
            paragraph_index,
            first_in_paragraph: index == 0,
            last_in_paragraph: index + 1 == count,
        });
    }
}
