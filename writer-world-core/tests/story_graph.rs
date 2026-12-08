use std::collections::BTreeSet;

use serde_json::json;
use writer_world_core::models::{BoardCard, BoardConnection, StoryVariable};
use writer_world_core::story_graph::*;

fn card(id: i64, card_type: &str, title: &str, extra: &str) -> BoardCard {
    BoardCard {
        id,
        card_type: card_type.into(),
        title: title.into(),
        extra_json: extra.into(),
        ..Default::default()
    }
}

fn edge(source: i64, target: i64, connection_type: &str, label: &str) -> BoardConnection {
    BoardConnection {
        source_card_id: source,
        target_card_id: target,
        connection_type: connection_type.into(),
        label: label.into(),
        ..Default::default()
    }
}

fn var(name: &str) -> StoryVariable {
    StoryVariable { name: name.into(), ..Default::default() }
}

fn utterance(speaker: &str, text: &str, direction: &str) -> Utterance {
    Utterance {
        speaker: speaker.into(),
        dialogue_text: text.into(),
        stage_direction: direction.into(),
    }
}

fn messages(findings: &[Finding]) -> Vec<String> {
    findings.iter().map(|f| f.message.clone()).collect()
}

#[test]
fn story_node_defaults_are_independent_and_choice_starts_empty() {
    let mut first = initial_story_fields("choice");
    let second = initial_story_fields("choice");
    assert_eq!(first["choice_options"], json!([]));
    first
        .get_mut("choice_options")
        .unwrap()
        .as_array_mut()
        .unwrap()
        .push(json!("Идти дальше"));
    assert_eq!(second["choice_options"], json!([]));
    assert_eq!(initial_story_fields("choice")["choice_options"], json!([]));
}

#[test]
fn dialogue_script_parser_preserves_speakers_and_stage_directions() {
    let parsed = parse_dialogue_script(
        "Арина: Где ты был?\n\
         Илья: В старом порту.\n\
         [Арина отворачивается]\n\
         Арина: Тогда нам нужно поговорить.",
    );
    assert_eq!(
        parsed,
        vec![
            utterance("Арина", "Где ты был?", ""),
            utterance("Илья", "В старом порту.", ""),
            utterance("Арина", "Тогда нам нужно поговорить.", "Арина отворачивается"),
        ]
    );
}

#[test]
fn dialogue_script_parser_keeps_plain_lines_and_trailing_direction() {
    let parsed = parse_dialogue_script("Пролог\n[Затем темнеет]");
    assert_eq!(parsed, vec![utterance("", "Пролог", "Затем темнеет")]);
}

#[test]
fn connection_type_inference_for_choice_condition_and_jump_nodes() {
    let choice = card(4, "choice", "", "");
    assert_eq!(infer_connection_type(&choice, &[]), "choice");
    let condition = card(7, "condition", "", "");
    assert_eq!(infer_connection_type(&condition, &[]), "true");
    assert_eq!(infer_connection_type(&condition, &[edge(7, 1, "true", "")]), "false");
    assert_eq!(infer_connection_type(&card(8, "jump", "", ""), &[]), "jump");
}

#[test]
fn flow_layout_places_only_story_nodes_and_handles_disconnected_chains() {
    let cards = vec![
        card(1, "scene", "", ""),
        card(2, "line", "", ""),
        card(3, "note", "", ""),
        card(4, "choice", "", ""),
        card(5, "scene", "", ""),
    ];
    let edges = vec![edge(1, 2, "", ""), edge(4, 5, "", "")];
    let options = FlowLayoutOptions { start_x: 10.0, start_y: 20.0, ..Default::default() };
    let positions = calculate_flow_layout(&cards, &edges, options);
    let mut keys: Vec<i64> = positions.keys().copied().collect();
    keys.sort();
    assert_eq!(keys, vec![1, 2, 4, 5]);
    assert!(positions[&2].0 > positions[&1].0);
    assert!(positions[&5].0 > positions[&4].0);
    assert_eq!(positions[&1].0, positions[&4].0);
}

#[test]
fn validation_reports_missing_choice_branches_and_unknown_variables() {
    let cards = vec![
        card(1, "choice", "Дверь", r#"{"choice_options":["Открыть", "Уйти"]}"#),
        card(2, "scene", "Внутри", ""),
        card(3, "condition", "Ключ", r#"{"condition_expression":"has_key == true"}"#),
        card(4, "scene", "Проверено", ""),
        card(5, "scene", "Не проверено", ""),
    ];
    let edges = vec![
        edge(1, 2, "choice", "Открыть"),
        edge(3, 4, "true", "Да"),
        edge(3, 5, "false", "Нет"),
    ];
    let found = messages(&validate_story_flow(&cards, &edges, &[]));
    assert!(found.iter().any(|m| m.contains("Уйти")));
    assert!(found.iter().any(|m| m.contains("has_key")));
}

#[test]
fn choice_option_normalization_and_missing_branch_detection() {
    assert_eq!(
        normalize_choice_options(&json!("Открыть\n уйти \nОТКРЫТЬ\n\n")),
        vec!["Открыть".to_string(), "уйти".to_string()]
    );
    let outgoing = vec![
        edge(1, 2, "choice", "Открыть"),
        edge(1, 3, "choice", "Секретный путь"),
    ];
    assert_eq!(
        missing_choice_options(&json!(["Открыть", "Уйти"]), &outgoing),
        vec!["Уйти".to_string()]
    );
}

#[test]
fn variable_reference_extraction_ignores_quoted_literals_and_handles_escaped_quotes() {
    let expression = r#"quest_status == "HasKey" and note == "say \"gold\"" and gold >= 3"#;
    let expected: BTreeSet<String> = ["quest_status", "and", "note", "gold"]
        .iter()
        .map(|s| s.to_string())
        .collect();
    assert_eq!(extract_story_variable_references(expression), expected);
}

#[test]
fn variable_reference_extraction_skips_numbers_and_keeps_unicode_names() {
    let found = extract_story_variable_references("3abc + ключ_1 > 10");
    let expected: BTreeSet<String> = ["ключ_1".to_string()].into_iter().collect();
    assert_eq!(found, expected);
}

#[test]
fn story_validation_checks_unknown_variables_in_conditions_and_instructions() {
    let cards = vec![
        card(1, "condition", "Проверка", r#"{"condition_expression":"has_key == true and (route_known == false)"}"#),
        card(2, "instruction", "Награда", r#"{"instruction_expression":"gold += reward_bonus"}"#),
    ];
    let variables = vec![var("has_key"), var("route_known"), var("gold")];
    let found = messages(&validate_story_flow(&cards, &[], &variables));
    assert!(!found.iter().any(|m| m.contains("has_key") || m.contains("route_known")));
    assert!(found.iter().any(|m| m.contains("reward_bonus")));
}

#[test]
fn story_validation_checks_unbalanced_expression_parentheses_and_hub_routes() {
    let cards = vec![
        card(1, "condition", "Условие", r#"{"condition_expression":"(has_key == true"}"#),
        card(2, "hub", "Точка возврата", "{}"),
    ];
    let found = messages(&validate_story_flow(&cards, &[], &[var("has_key")]));
    assert!(found.iter().any(|m| m.contains("скобки")));
    assert!(found
        .iter()
        .any(|m| m.to_lowercase().contains("хаб") && m.to_lowercase().contains("исходящих")));
}

#[test]
fn empty_board_gives_a_single_info_finding() {
    let found = validate_story_flow(&[card(1, "note", "", "")], &[], &[]);
    assert_eq!(found.len(), 1);
    assert_eq!(found[0].level, Level::Info);
}

#[test]
fn consistent_graph_reports_success() {
    let cards = vec![card(1, "scene", "А", ""), card(2, "ending", "Б", "")];
    let found = validate_story_flow(&cards, &[edge(1, 2, "next", "")], &[]);
    assert_eq!(found.len(), 1);
    assert_eq!(found[0].level, Level::Success);
}
