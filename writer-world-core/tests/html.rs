use writer_world_core::html::*;

#[test]
fn tokenizer_reads_tags_attributes_and_entities() {
    let tokens = tokenize("<p a=\"1\" b='2' c=3 d>x &amp; y<br/></p>");
    assert_eq!(
        tokens,
        vec![
            Token::Start {
                name: "p".into(),
                attrs: vec![
                    ("a".into(), "1".into()),
                    ("b".into(), "2".into()),
                    ("c".into(), "3".into()),
                    ("d".into(), String::new()),
                ],
                self_closing: false,
            },
            Token::Text("x & y".into()),
            Token::Start { name: "br".into(), attrs: vec![], self_closing: true },
            Token::End("p".into()),
        ]
    );
}

#[test]
fn tokenizer_skips_comments_doctype_and_style_contents() {
    let tokens = tokenize("<!DOCTYPE html><!-- c --><style>p { color: red; }</style>текст");
    assert_eq!(
        tokens,
        vec![
            Token::Start { name: "style".into(), attrs: vec![], self_closing: false },
            Token::End("style".into()),
            Token::Text("текст".into()),
        ]
    );
}

#[test]
fn tokenizer_keeps_a_lone_less_than_sign_as_text() {
    assert_eq!(tokenize("1 < 2"), vec![Token::Text("1 ".into()), Token::Text("< 2".into())]);
}

#[test]
fn entities_decode_numeric_named_and_unknown() {
    assert_eq!(decode_entities("&#1087;&#x43F;&nbsp;&bogus; &"), "пп\u{a0}&bogus; &");
}

#[test]
fn escaping_round_trips_special_characters() {
    let source = "a < b && \"c\" > d\u{a0}e";
    assert_eq!(decode_entities(&escape_text(source)), source);
    assert_eq!(decode_entities(&escape_attr(source)), source);
}

#[test]
fn css_parser_splits_declarations() {
    assert_eq!(
        parse_css(" font-weight:700; Color : #AABBCC;; broken "),
        vec![
            ("font-weight".to_string(), "700".to_string()),
            ("color".to_string(), "#AABBCC".to_string()),
        ]
    );
}
