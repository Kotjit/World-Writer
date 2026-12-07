use writer_world_core::document::{CharStyle, Document, Paragraph, ParagraphStyle, TextRun};

#[test]
fn character_style_has_expected_defaults() {
    let style = CharStyle::default();
    assert!(style.font_family.is_none());
    assert!(style.font_size_pt.is_none());
    assert!(!style.bold && !style.italic && !style.underline && !style.strike);
}

#[test]
fn effective_character_style_uses_defaults_and_valid_overrides() {
    let style = CharStyle { font_family: Some("Georgia".into()), font_size_pt: Some(14.0), ..CharStyle::default() };
    assert_eq!(style.effective_font_family(), "Georgia");
    assert_eq!(style.effective_font_size_pt(), 14.0);
}

#[test]
fn paragraph_plain_text_concatenates_runs() {
    let paragraph = Paragraph { runs: vec![
        TextRun { text: "Writer ".into(), ..TextRun::default() },
        TextRun { text: "World".into(), ..TextRun::default() },
    ], style: ParagraphStyle::default() };
    assert_eq!(paragraph.plain_text(), "Writer World");
}

#[test]
fn document_plain_text_separates_paragraphs() {
    let document = Document { paragraphs: vec![
        Paragraph { runs: vec![TextRun { text: "first".into(), ..TextRun::default() }], ..Paragraph::default() },
        Paragraph { runs: vec![TextRun { text: "second".into(), ..TextRun::default() }], ..Paragraph::default() },
    ] };
    assert_eq!(document.plain_text(), "first\nsecond");
}
