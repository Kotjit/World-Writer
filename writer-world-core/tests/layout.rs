use writer_world_core::document::{CharStyle, Document, Paragraph, TextRun};
use writer_world_core::layout::{layout_document, wrap_text, FixedMeasurer, TextMeasurer};

#[test]
fn default_character_style_uses_standard_font_values() {
    let style = CharStyle::default();
    assert_eq!(style.effective_font_family(), "Arial");
    assert_eq!(style.effective_font_size_pt(), 12.0);
}

#[test]
fn invalid_font_size_falls_back_to_default() {
    let style = CharStyle { font_size_pt: Some(f32::NAN), ..CharStyle::default() };
    assert_eq!(style.effective_font_size_pt(), 12.0);
}

#[test]
fn fixed_measurer_returns_positive_dimensions() {
    let measurer = FixedMeasurer;
    let style = CharStyle::default();
    assert!(measurer.text_width("Writer World", &style) > 0.0);
    assert!(measurer.line_height(&style) > 0.0);
}

#[test]
fn wrapping_keeps_short_text_on_one_line() {
    let measurer = FixedMeasurer;
    let style = CharStyle::default();
    let lines = wrap_text("short text", 500.0, &style, &measurer);
    assert_eq!(lines.len(), 1);
    assert_eq!(lines[0].0, "short text");
}

#[test]
fn wrapping_splits_text_at_word_boundaries() {
    let measurer = FixedMeasurer;
    let style = CharStyle::default();
    let lines = wrap_text("one two three four", 55.0, &style, &measurer);
    assert!(lines.len() > 1);
    assert!(lines.iter().all(|(line, width)| !line.is_empty() && *width <= 55.0));
}

#[test]
fn wrapping_splits_a_word_that_exceeds_the_line_width() {
    let measurer = FixedMeasurer;
    let style = CharStyle::default();
    let lines = wrap_text("supercalifragilistic", 25.0, &style, &measurer);
    assert!(lines.len() > 1);
    assert!(lines.iter().all(|(_, width)| *width <= 25.0));
}

#[test]
fn empty_text_still_produces_an_empty_line() {
    let lines = wrap_text("", 100.0, &CharStyle::default(), &FixedMeasurer);
    assert_eq!(lines.len(), 1);
    assert!(lines[0].0.is_empty());
}

#[test]
fn document_layout_tracks_paragraph_boundaries_and_height() {
    let document = Document {
        paragraphs: vec![
            Paragraph { runs: vec![TextRun { text: "first paragraph".into(), style: CharStyle::default() }], ..Paragraph::default() },
            Paragraph { runs: vec![TextRun { text: "second".into(), style: CharStyle::default() }], ..Paragraph::default() },
        ],
    };
    let layout = layout_document(&document, 500.0, &FixedMeasurer);
    assert_eq!(layout.lines.len(), 2);
    assert_eq!(layout.lines[0].paragraph_index, 0);
    assert_eq!(layout.lines[1].paragraph_index, 1);
    assert!(layout.lines[0].first_in_paragraph && layout.lines[0].last_in_paragraph);
    assert!(layout.lines[1].first_in_paragraph && layout.lines[1].last_in_paragraph);
    assert!(layout.total_height > 0.0);
}
