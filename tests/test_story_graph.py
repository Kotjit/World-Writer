from writer_world.story_graph import (
    STORY_NODE_DEFAULTS,
    calculate_flow_layout,
    infer_connection_type,
    initial_story_fields,
    parse_dialogue_script,
    validate_story_flow,
)


def test_story_node_defaults_are_independent_and_choice_starts_empty():
    first = initial_story_fields("choice")
    second = initial_story_fields("choice")
    assert first["choice_options"] == []
    first["choice_options"].append("Идти дальше")
    assert second["choice_options"] == []
    assert STORY_NODE_DEFAULTS["choice"]["choice_options"] == []


def test_dialogue_script_parser_preserves_speakers_and_stage_directions():
    parsed = parse_dialogue_script(
        "Арина: Где ты был?\n"
        "Илья: В старом порту.\n"
        "[Арина отворачивается]\n"
        "Арина: Тогда нам нужно поговорить."
    )
    assert parsed == [
        {"speaker": "Арина", "dialogue_text": "Где ты был?", "stage_direction": ""},
        {"speaker": "Илья", "dialogue_text": "В старом порту.", "stage_direction": ""},
        {"speaker": "Арина", "dialogue_text": "Тогда нам нужно поговорить.", "stage_direction": "Арина отворачивается"},
    ]


def test_dialogue_script_parser_keeps_plain_lines_and_trailing_direction():
    parsed = parse_dialogue_script("Пролог\n[Затем темнеет]")
    assert parsed == [
        {"speaker": "", "dialogue_text": "Пролог", "stage_direction": "Затем темнеет"},
    ]


def test_connection_type_inference_for_choice_condition_and_jump_nodes():
    assert infer_connection_type({"id": 4, "card_type": "choice"}, []) == "choice"
    condition = {"id": 7, "card_type": "condition"}
    assert infer_connection_type(condition, []) == "true"
    assert infer_connection_type(condition, [{"source_card_id": 7, "connection_type": "true"}]) == "false"
    assert infer_connection_type({"id": 8, "card_type": "jump"}, []) == "jump"


def test_flow_layout_places_only_story_nodes_and_handles_disconnected_chains():
    cards = [
        {"id": 1, "card_type": "scene"},
        {"id": 2, "card_type": "line"},
        {"id": 3, "card_type": "note"},
        {"id": 4, "card_type": "choice"},
        {"id": 5, "card_type": "scene"},
    ]
    edges = [
        {"source_card_id": 1, "target_card_id": 2},
        {"source_card_id": 4, "target_card_id": 5},
    ]
    positions = calculate_flow_layout(cards, edges, start_x=10, start_y=20)
    assert set(positions) == {1, 2, 4, 5}
    assert positions[2][0] > positions[1][0]
    assert positions[5][0] > positions[4][0]
    assert positions[1][0] == positions[4][0]


def test_validation_reports_missing_choice_branches_and_unknown_variables():
    cards = [
        {"id": 1, "card_type": "choice", "title": "Дверь", "extra_json": '{"choice_options":["Открыть", "Уйти"]}'},
        {"id": 2, "card_type": "scene", "title": "Внутри"},
        {"id": 3, "card_type": "condition", "title": "Ключ", "extra_json": '{"condition_expression":"has_key == true"}'},
        {"id": 4, "card_type": "scene", "title": "Проверено"},
        {"id": 5, "card_type": "scene", "title": "Не проверено"},
    ]
    edges = [
        {"source_card_id": 1, "target_card_id": 2, "connection_type": "choice", "label": "Открыть"},
        {"source_card_id": 3, "target_card_id": 4, "connection_type": "true", "label": "Да"},
        {"source_card_id": 3, "target_card_id": 5, "connection_type": "false", "label": "Нет"},
    ]
    findings = validate_story_flow(cards, edges, variables=[])
    messages = [row["message"] for row in findings]
    assert any("Уйти" in message for message in messages)
    assert any("has_key" in message for message in messages)


def test_choice_option_normalization_and_missing_branch_detection():
    from writer_world.story_graph import missing_choice_options, normalize_choice_options

    assert normalize_choice_options("Открыть\n уйти \nОТКРЫТЬ\n\n") == ["Открыть", "уйти"]
    outgoing = [
        {"label": "Открыть", "connection_type": "choice"},
        {"label": "Секретный путь", "connection_type": "choice"},
    ]
    assert missing_choice_options(["Открыть", "Уйти"], outgoing) == ["Уйти"]


def test_variable_reference_extraction_ignores_quoted_literals_and_handles_escaped_quotes():
    from writer_world.story_graph import extract_story_variable_references

    expression = 'quest_status == "HasKey" and note == "say \\\"gold\\\"" and gold >= 3'
    assert extract_story_variable_references(expression) == {
        "quest_status", "and", "note", "gold",
    }


def test_story_validation_checks_unknown_variables_in_conditions_and_instructions():
    cards = [
        {"id": 1, "card_type": "condition", "title": "Проверка", "extra_json": '{"condition_expression":"has_key == true and (route_known == false)"}'},
        {"id": 2, "card_type": "instruction", "title": "Награда", "extra_json": '{"instruction_expression":"gold += reward_bonus"}'},
    ]
    variables = [
        {"name": "has_key"},
        {"name": "route_known"},
        {"name": "gold"},
    ]
    findings = validate_story_flow(cards, [], variables)
    messages = [row["message"] for row in findings]
    assert not any("has_key" in message or "route_known" in message for message in messages)
    assert any("reward_bonus" in message for message in messages)


def test_story_validation_checks_unbalanced_expression_parentheses_and_hub_routes():
    cards = [
        {"id": 1, "card_type": "condition", "title": "Условие", "extra_json": '{"condition_expression":"(has_key == true"}'},
        {"id": 2, "card_type": "hub", "title": "Точка возврата", "extra_json": '{}'},
    ]
    findings = validate_story_flow(cards, [], variables=[{"name": "has_key"}])
    messages = [row["message"] for row in findings]
    assert any("скобки" in message for message in messages)
    assert any("хаб" in message.lower() and "исходящих" in message.lower() for message in messages)
