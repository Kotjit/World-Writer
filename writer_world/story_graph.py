from __future__ import annotations

import re
import json
from typing import Any

# Narrative node types deliberately coexist with Atlas entity cards on the same
# infinite board. Stored values are short stable identifiers so old projects do
# not need a schema migration when new flow nodes are introduced.
STORY_NODE_TYPES: dict[str, dict[str, str]] = {
    "scene": {"title": "Сцена", "color": "#E6EAF3", "badge": "СЦЕНА"},
    "dialogue": {"title": "Диалог", "color": "#E2EAF4", "badge": "ДИАЛОГ"},
    "line": {"title": "Реплика", "color": "#E5EDF2", "badge": "РЕПЛИКА"},
    "choice": {"title": "Выбор", "color": "#F1E8D8", "badge": "ВЫБОР"},
    "condition": {"title": "Условие", "color": "#E8E4F2", "badge": "УСЛОВИЕ"},
    "instruction": {"title": "Действие", "color": "#E3ECE4", "badge": "ДЕЙСТВИЕ"},
    "jump": {"title": "Переход", "color": "#E9E7E1", "badge": "ПЕРЕХОД"},
    "hub": {"title": "Хаб", "color": "#E4ECEB", "badge": "ХАБ"},
    "ending": {"title": "Финал", "color": "#E5E8EC", "badge": "ФИНАЛ"},
}

STORY_CONNECTION_TYPES: dict[str, str] = {
    "next": "Продолжение",
    "choice": "Вариант выбора",
    "true": "Условие · Да",
    "false": "Условие · Нет",
    "jump": "Переход",
    "loop": "Возврат / цикл",
}


STORY_NODE_DEFAULTS: dict[str, dict[str, Any]] = {
    "scene": {"scene_summary": "", "scene_goal": ""},
    "dialogue": {"dialogue_purpose": "", "short_description": ""},
    "line": {"speaker": "", "dialogue_text": "", "stage_direction": "", "menu_text": ""},
    "choice": {"choice_prompt": "", "choice_options": []},
    "condition": {"condition_expression": "", "condition_note": ""},
    "instruction": {"instruction_expression": "", "instruction_note": ""},
    "jump": {"jump_target": "", "jump_note": ""},
    "hub": {"hub_description": ""},
    "ending": {"ending_result": ""},
}


def initial_story_fields(node_type: str) -> dict[str, Any]:
    """Return a fresh editable metadata dict for a narrative node."""
    import copy
    return copy.deepcopy(STORY_NODE_DEFAULTS.get(str(node_type), {}))


def normalize_choice_options(options: Any) -> list[str]:
    """Normalize a multiline or iterable choice list, preserving first occurrence."""
    if isinstance(options, str):
        raw_options = options.splitlines()
    elif isinstance(options, (list, tuple)):
        raw_options = list(options)
    else:
        raw_options = []
    result: list[str] = []
    seen: set[str] = set()
    for raw in raw_options:
        value = str(raw or "").strip()
        marker = value.casefold()
        if value and marker not in seen:
            result.append(value)
            seen.add(marker)
    return result


def missing_choice_options(options: Any, outgoing_edges: list[dict[str, Any]]) -> list[str]:
    """Return player-facing choice labels that do not yet have a branch edge."""
    connected = {
        str(edge.get("label") or "").strip().casefold()
        for edge in outgoing_edges
        if str(edge.get("label") or "").strip()
    }
    return [option for option in normalize_choice_options(options) if option.casefold() not in connected]


def extract_story_variable_references(expression: str) -> set[str]:
    """Find identifiers outside quoted text without evaluating the expression."""
    source = str(expression or "")
    # Ignore quoted strings, including escaped quotes and multiline literals.
    source = re.sub(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', " ", source, flags=re.DOTALL)
    return set(re.findall(r"(?u)\b[^\W\d]\w*\b", source))


def expression_has_balanced_parentheses(expression: str) -> bool:
    """Lightweight structural check; this deliberately is not a script parser."""
    source = str(expression or "")
    source = re.sub(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', " ", source, flags=re.DOTALL)
    depth = 0
    for char in source:
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


def parse_dialogue_script(source: str) -> list[dict[str, str]]:
    """Parse a simple screenplay paste into speaker/text/stage-direction rows.

    Accepted lines are ``Speaker: spoken text``. A line enclosed in square
    brackets is treated as a stage direction for the next utterance. Plain
    lines without a colon are retained as dialogue text with an empty speaker,
    so pasted notes are not silently discarded.
    """
    utterances: list[dict[str, str]] = []
    pending_direction = ""
    for raw_line in str(source or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]") and len(line) > 2:
            pending_direction = (pending_direction + " " + line[1:-1].strip()).strip()
            continue
        if ": " in line:
            speaker, spoken = line.split(": ", 1)
            speaker = speaker.strip()
            spoken = spoken.strip()
            if speaker and spoken and len(speaker) <= 48:
                utterances.append({
                    "speaker": speaker,
                    "dialogue_text": spoken,
                    "stage_direction": pending_direction,
                })
                pending_direction = ""
                continue
        utterances.append({
            "speaker": "",
            "dialogue_text": line,
            "stage_direction": pending_direction,
        })
        pending_direction = ""
    if pending_direction and utterances:
        utterances[-1]["stage_direction"] = (
            (utterances[-1].get("stage_direction", "") + " " + pending_direction).strip()
        )
    return utterances


def infer_connection_type(source_card: dict[str, Any], existing: list[dict[str, Any]]) -> str:
    """Choose a useful default edge semantic for a dragged connection."""
    node_type = str(source_card.get("card_type") or "")
    source_id = int(source_card.get("id") or 0)
    outgoing = [edge for edge in existing if int(edge.get("source_card_id") or 0) == source_id]
    if node_type == "choice":
        return "choice"
    if node_type == "condition":
        used = {str(edge.get("connection_type") or "next") for edge in outgoing}
        if "true" not in used:
            return "true"
        if "false" not in used:
            return "false"
    if node_type == "jump":
        return "jump"
    return "next"


def calculate_flow_layout(
    cards: list[dict[str, Any]],
    connections: list[dict[str, Any]],
    *,
    start_x: float = 0.0,
    start_y: float = 0.0,
    column_gap: float = 470.0,
    row_gap: float = 290.0,
) -> dict[int, tuple[float, float]]:
    """Compute deterministic left-to-right layout for narrative nodes only.

    Edges may contain cycles and multiple incoming paths. The algorithm uses
    the shallowest discovered depth, keeps original card order inside a depth,
    and places disconnected components as additional roots. Non-story cards
    are deliberately not moved.
    """
    flow_cards = [card for card in cards if str(card.get("card_type") or "") in STORY_NODE_TYPES]
    if not flow_cards:
        return {}
    ids = [int(card["id"]) for card in flow_cards]
    id_set = set(ids)
    order = {int(card["id"]): index for index, card in enumerate(flow_cards)}
    outgoing: dict[int, list[int]] = {node_id: [] for node_id in ids}
    incoming_count: dict[int, int] = {node_id: 0 for node_id in ids}
    for edge in connections:
        source = int(edge.get("source_card_id") or 0)
        target = int(edge.get("target_card_id") or 0)
        if source in id_set and target in id_set and target not in outgoing[source]:
            outgoing[source].append(target)
            incoming_count[target] += 1
    for targets in outgoing.values():
        targets.sort(key=lambda node_id: order[node_id])

    depth: dict[int, int] = {}
    remaining = set(ids)
    while remaining:
        roots = [node_id for node_id in ids if node_id in remaining and incoming_count[node_id] == 0]
        if not roots:
            roots = [next(node_id for node_id in ids if node_id in remaining)]
        queue = [(node_id, 0) for node_id in roots]
        for node_id in roots:
            remaining.discard(node_id)
        while queue:
            current, current_depth = queue.pop(0)
            depth[current] = min(depth.get(current, current_depth), current_depth)
            for target in outgoing[current]:
                if target in remaining:
                    remaining.remove(target)
                    queue.append((target, current_depth + 1))

    columns: dict[int, list[int]] = {}
    for node_id in ids:
        columns.setdefault(depth.get(node_id, 0), []).append(node_id)
    positions: dict[int, tuple[float, float]] = {}
    for column, node_ids in columns.items():
        total_height = (len(node_ids) - 1) * row_gap
        top = start_y - total_height / 2
        for row_index, node_id in enumerate(node_ids):
            positions[node_id] = (start_x + column * column_gap, top + row_index * row_gap)
    return positions


def validate_story_flow(
    cards: list[dict[str, Any]],
    connections: list[dict[str, Any]],
    variables: list[dict[str, Any]] | None = None,
) -> list[dict[str, str]]:
    """Return actionable flow-graph diagnostics without executing user scripts."""
    flow_cards = {
        int(card["id"]): card
        for card in cards
        if str(card.get("card_type") or "") in STORY_NODE_TYPES
    }
    if not flow_cards:
        return [{"level": "info", "message": "На доске пока нет сюжетных узлов. Добавьте сцену, диалог или выбор."}]

    edges = [
        edge for edge in connections
        if int(edge.get("source_card_id") or 0) in flow_cards
        and int(edge.get("target_card_id") or 0) in flow_cards
    ]
    outgoing: dict[int, list[dict[str, Any]]] = {node_id: [] for node_id in flow_cards}
    incoming: dict[int, list[dict[str, Any]]] = {node_id: [] for node_id in flow_cards}
    for edge in edges:
        source = int(edge["source_card_id"])
        target = int(edge["target_card_id"])
        outgoing[source].append(edge)
        incoming[target].append(edge)

    findings: list[dict[str, str]] = []
    roots = [node_id for node_id, edges_in in incoming.items() if not edges_in]
    if not roots:
        findings.append({"level": "warning", "message": "Не найдено начальной точки: у каждого сюжетного узла есть входящая связь."})

    for node_id, card in flow_cards.items():
        node_type = str(card.get("card_type") or "")
        title = str(card.get("title") or STORY_NODE_TYPES.get(node_type, {}).get("title", "Узел"))
        node_edges = outgoing[node_id]
        try:
            extra = json.loads(card.get("extra_json") or "{}")
        except (TypeError, json.JSONDecodeError):
            extra = {}
        if not isinstance(extra, dict):
            extra = {}

        if node_type == "choice":
            if len(node_edges) < 2:
                findings.append({"level": "warning", "message": f"«{title}»: у выбора должно быть минимум два исхода."})
            labels = [str(edge.get("label") or "").strip() for edge in node_edges]
            unlabeled = sum(1 for label in labels if not label)
            if unlabeled:
                findings.append({"level": "warning", "message": f"«{title}»: {unlabeled} исход(а) без подписи варианта."})
            options = normalize_choice_options(extra.get("choice_options") or [])
            if len(options) < 2:
                findings.append({"level": "warning", "message": f"«{title}»: добавьте минимум два разных варианта ответа."})
            else:
                missing_options = missing_choice_options(options, node_edges)
                if missing_options:
                    findings.append({
                        "level": "warning",
                        "message": f"«{title}»: не созданы ветки для вариантов: {', '.join(missing_options[:4])}."
                    })
        elif node_type == "condition":
            edge_types = [str(edge.get("connection_type") or "next") for edge in node_edges]
            missing = []
            if "true" not in edge_types:
                missing.append("Да")
            if "false" not in edge_types:
                missing.append("Нет")
            if missing:
                findings.append({"level": "warning", "message": f"«{title}»: не настроены ветки «{'» и «'.join(missing)}»."})
            if edge_types.count("true") > 1 or edge_types.count("false") > 1:
                findings.append({"level": "warning", "message": f"«{title}»: у условия повторяется ветка «Да» или «Нет». Проверьте связи."})
            expression = str(extra.get("condition_expression") or "").strip()
            if not expression:
                findings.append({"level": "warning", "message": f"«{title}»: не задано условие проверки."})
            elif not expression_has_balanced_parentheses(expression):
                findings.append({"level": "warning", "message": f"«{title}»: проверьте скобки в условии."})
        elif node_type == "instruction":
            instruction = str(extra.get("instruction_expression") or "").strip()
            if not instruction:
                findings.append({"level": "info", "message": f"«{title}»: не описано действие над состоянием истории."})
            elif not expression_has_balanced_parentheses(instruction):
                findings.append({"level": "warning", "message": f"«{title}»: проверьте скобки в действии."})
        elif node_type == "jump" and not any(str(edge.get("connection_type") or "") == "jump" for edge in node_edges):
            findings.append({"level": "warning", "message": f"«{title}»: переходу нужна связь типа «Переход» с целевым узлом."})
        elif node_type == "ending" and node_edges:
            findings.append({"level": "warning", "message": f"«{title}»: финальный узел имеет исходящие связи. Уберите их или смените тип узла."})
        elif node_type == "hub" and not node_edges:
            findings.append({"level": "info", "message": f"«{title}»: хаб пока не имеет исходящих переходов. Подключите к нему продолжения или точки возврата."})
        elif node_type == "line" and not str(extra.get("dialogue_text") or card.get("content") or "").strip():
            findings.append({"level": "info", "message": f"«{title}»: текст реплики пока пуст."})
        elif node_type == "dialogue" and not node_edges:
            findings.append({"level": "info", "message": f"«{title}»: диалог пока не содержит связанных реплик или сцен."})

    # A breadth-first walk from every root detects isolated or unreachable nodes.
    visited: set[int] = set()
    queue = list(roots)
    while queue:
        current = queue.pop(0)
        if current in visited:
            continue
        visited.add(current)
        queue.extend(
            int(edge["target_card_id"])
            for edge in outgoing.get(current, [])
            if int(edge["target_card_id"]) not in visited
        )
    for node_id, card in flow_cards.items():
        if node_id not in visited:
            findings.append({"level": "warning", "message": f"«{card.get('title') or 'Узел'}»: узел не достижим от начальной точки."})

    variable_names = [str(row.get("name") or "") for row in (variables or []) if str(row.get("name") or "").strip()]
    if len({name.casefold() for name in variable_names}) != len(variable_names):
        findings.append({"level": "warning", "message": "В списке переменных есть имена, отличающиеся только регистром. Переименуйте дубликаты."})
    known_variables = set(variable_names)
    reserved = {
        "true", "false", "and", "or", "not", "равно", "больше", "меньше",
        "да", "нет", "истина", "ложь",
    }
    known_variable_markers = {value.casefold() for value in known_variables}
    for card in flow_cards.values():
        node_type = str(card.get("card_type") or "")
        if node_type not in {"condition", "instruction"}:
            continue
        try:
            extra = json.loads(card.get("extra_json") or "{}")
        except (TypeError, json.JSONDecodeError):
            extra = {}
        if not isinstance(extra, dict):
            extra = {}
        field = "condition_expression" if node_type == "condition" else "instruction_expression"
        expression = str(extra.get(field) or "")
        unknown = sorted(
            name for name in extract_story_variable_references(expression)
            if name.lower() not in reserved and name.casefold() not in known_variable_markers
        )
        if unknown:
            role = "Условие" if node_type == "condition" else "Действие"
            findings.append({"level": "warning", "message": f"«{card.get('title') or role}»: неизвестные переменные: {', '.join(unknown)}."})

    if not findings:
        findings.append({"level": "success", "message": f"Схема выглядит связной: {len(flow_cards)} узлов и {len(edges)} связей. Проверка не исполняет скрипты, а проверяет структуру."})
    return findings


