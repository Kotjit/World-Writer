from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QPushButton, QTextEdit, QVBoxLayout,
)

from ..story_graph import (
    STORY_NODE_TYPES, STORY_CONNECTION_TYPES, STORY_NODE_DEFAULTS,
    initial_story_fields, infer_connection_type, calculate_flow_layout,
    validate_story_flow, parse_dialogue_script, normalize_choice_options,
    missing_choice_options, extract_story_variable_references,
    expression_has_balanced_parentheses,
)
from .dialogs import FramelessDialog, StudioMessageDialog


class StoryVariableEditorDialog(FramelessDialog):
    def __init__(self, parent=None, variable: dict[str, Any] | None = None):
        super().__init__(parent, title="Переменная сюжета", object_name="studioDialog", width=460)
        self.setModal(True)
        self._variable = dict(variable or {})
        root = QVBoxLayout(self)
        root.setContentsMargins(1, 1, 1, 1)
        root.setSpacing(0)
        self.install_title_bar(root)
        body = QVBoxLayout()
        body.setContentsMargins(18, 14, 18, 16)
        body.setSpacing(10)
        root.addLayout(body, 1)

        form = QFormLayout()
        self.name_edit = QLineEdit(str(self._variable.get("name") or ""), self)
        self.type_combo = QComboBox(self)
        self.type_combo.addItem("Логическая · да / нет", "boolean")
        self.type_combo.addItem("Число", "number")
        self.type_combo.addItem("Текст", "text")
        selected_type = str(self._variable.get("value_type") or "boolean")
        index = self.type_combo.findData(selected_type)
        self.type_combo.setCurrentIndex(max(0, index))
        self.value_edit = QLineEdit(str(self._variable.get("initial_value") or "false"), self)
        self.description_edit = QTextEdit(self)
        self.description_edit.setPlainText(str(self._variable.get("description") or ""))
        self.description_edit.setMaximumHeight(90)
        form.addRow("Имя", self.name_edit)
        form.addRow("Тип", self.type_combo)
        form.addRow("Начальное значение", self.value_edit)
        form.addRow("Описание", self.description_edit)
        body.addLayout(form)
        hint = QLabel("Используйте эти имена в узлах «Условие» и «Действие». Скрипты сохраняются как сценарная логика и здесь не исполняются.", self)
        hint.setWordWrap(True)
        hint.setObjectName("studioDialogHint")
        body.addWidget(hint)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Отмена", self)
        save = QPushButton("Сохранить", self)
        save.setDefault(True)
        cancel.clicked.connect(self.reject)
        save.clicked.connect(self._validate_and_accept)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        body.addLayout(buttons)
        self.resize(490, 360)
        self.center_over_parent()

    def _validate_and_accept(self) -> None:
        name = self.name_edit.text().strip()
        value_type = str(self.type_combo.currentData() or "boolean")
        value = self.value_edit.text().strip()
        if not name:
            StudioMessageDialog.warning(self, "Нужно имя", "Введите имя переменной.")
            self.name_edit.setFocus()
            return
        if value_type == "boolean" and value.lower() not in {"true", "false", "да", "нет", "1", "0"}:
            StudioMessageDialog.warning(self, "Некорректное значение", "Для логической переменной используйте true или false.")
            return
        if value_type == "number":
            try:
                float(value.replace(",", "."))
            except ValueError:
                StudioMessageDialog.warning(self, "Некорректное значение", "Для числовой переменной введите число.")
                return
        self.accept()

    def values(self) -> dict[str, str]:
        return {
            "name": self.name_edit.text().strip(),
            "value_type": str(self.type_combo.currentData() or "boolean"),
            "initial_value": self.value_edit.text().strip(),
            "description": self.description_edit.toPlainText().strip(),
        }


class StoryVariablesDialog(FramelessDialog):
    def __init__(self, parent, db, board_id: int):
        super().__init__(parent, title="Переменные сюжета", object_name="studioDialog", width=560)
        self.db = db
        self.board_id = int(board_id)
        self.setModal(True)
        root = QVBoxLayout(self)
        root.setContentsMargins(1, 1, 1, 1)
        root.setSpacing(0)
        self.install_title_bar(root)
        body = QVBoxLayout()
        body.setContentsMargins(16, 12, 16, 16)
        body.setSpacing(10)
        root.addLayout(body, 1)
        intro = QLabel("Глобальное состояние истории. Условия читают переменные, действия описывают их изменение.", self)
        intro.setWordWrap(True)
        intro.setObjectName("studioDialogHint")
        body.addWidget(intro)
        self.list_widget = QListWidget(self)
        self.list_widget.setMinimumHeight(230)
        body.addWidget(self.list_widget, 1)
        controls = QHBoxLayout()
        self.add_button = QPushButton("Добавить", self)
        self.edit_button = QPushButton("Изменить", self)
        self.delete_button = QPushButton("Удалить", self)
        controls.addWidget(self.add_button)
        controls.addWidget(self.edit_button)
        controls.addWidget(self.delete_button)
        controls.addStretch(1)
        self.close_button = QPushButton("Готово", self)
        controls.addWidget(self.close_button)
        body.addLayout(controls)
        self.add_button.clicked.connect(self._add)
        self.edit_button.clicked.connect(self._edit)
        self.delete_button.clicked.connect(self._delete)
        self.close_button.clicked.connect(self.accept)
        self.list_widget.itemDoubleClicked.connect(lambda _item: self._edit())
        self.refresh()
        self.resize(600, 470)
        self.center_over_parent()

    def refresh(self) -> None:
        self.list_widget.clear()
        for row in self.db.list_story_variables(self.board_id):
            type_label = {"boolean": "логическая", "number": "число", "text": "текст"}.get(row["value_type"], row["value_type"])
            text = f"{row['name']}   ·   {type_label} = {row['initial_value']}"
            if row.get("description"):
                text += f"\n{row['description']}"
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, int(row["id"]))
            item.setToolTip(text)
            self.list_widget.addItem(item)
        self.list_widget.setCurrentRow(0 if self.list_widget.count() else -1)

    def _selected(self) -> dict[str, Any] | None:
        item = self.list_widget.currentItem()
        if not item:
            return None
        variable_id = int(item.data(Qt.ItemDataRole.UserRole))
        return next((row for row in self.db.list_story_variables(self.board_id) if int(row["id"]) == variable_id), None)

    def _add(self) -> None:
        dialog = StoryVariableEditorDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        values = dialog.values()
        try:
            self.db.create_story_variable(self.board_id, **values)
        except Exception as exc:
            StudioMessageDialog.warning(self, "Не удалось создать переменную", str(exc))
            return
        self.refresh()

    def _edit(self) -> None:
        row = self._selected()
        if not row:
            return
        dialog = StoryVariableEditorDialog(self, row)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.db.update_story_variable(int(row["id"]), **dialog.values())
        except Exception as exc:
            StudioMessageDialog.warning(self, "Не удалось сохранить переменную", str(exc))
            return
        self.refresh()

    def _delete(self) -> None:
        row = self._selected()
        if not row:
            return
        self.db.delete_story_variable(int(row["id"]))
        self.refresh()


class StoryFlowReportDialog(FramelessDialog):
    def __init__(self, parent, findings: list[dict[str, str]]):
        super().__init__(parent, title="Проверка сюжетной схемы", object_name="studioDialog", width=560)
        self.setModal(True)
        root = QVBoxLayout(self)
        root.setContentsMargins(1, 1, 1, 1)
        root.setSpacing(0)
        self.install_title_bar(root)
        body = QVBoxLayout()
        body.setContentsMargins(16, 12, 16, 16)
        body.setSpacing(9)
        root.addLayout(body, 1)
        intro = QLabel("Проверка ищет недостающие ветки и изолированные узлы. Она не исполняет игровой скрипт.", self)
        intro.setWordWrap(True)
        intro.setObjectName("studioDialogHint")
        body.addWidget(intro)
        self.list_widget = QListWidget(self)
        for finding in findings:
            icon = {"success": "✓", "warning": "⚠", "info": "•"}.get(finding.get("level"), "•")
            item = QListWidgetItem(f"{icon}  {finding.get('message', '')}")
            item.setToolTip(item.text())
            self.list_widget.addItem(item)
        body.addWidget(self.list_widget, 1)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        close_button = QPushButton("Закрыть", self)
        close_button.clicked.connect(self.accept)
        buttons.addWidget(close_button)
        body.addLayout(buttons)
        self.resize(620, 420)
        self.center_over_parent()


class DialogueBatchDialog(FramelessDialog):
    """Paste a screenplay and create a linked dialogue/utterance sequence."""

    def __init__(self, parent=None):
        super().__init__(parent, title="Создать диалог по сценарию", object_name="studioDialog", width=650)
        self.setModal(True)
        root = QVBoxLayout(self)
        root.setContentsMargins(1, 1, 1, 1)
        root.setSpacing(0)
        self.install_title_bar(root)
        body = QVBoxLayout()
        body.setContentsMargins(18, 14, 18, 16)
        body.setSpacing(9)
        root.addLayout(body, 1)

        body.addWidget(QLabel("Название диалога", self))
        self.title_edit = QLineEdit("Новый диалог", self)
        self.title_edit.setClearButtonEnabled(True)
        body.addWidget(self.title_edit)

        body.addWidget(QLabel("Цель / контекст (необязательно)", self))
        self.purpose_edit = QLineEdit(self)
        self.purpose_edit.setPlaceholderText("Например: герой пытается получить доступ в архив")
        body.addWidget(self.purpose_edit)

        body.addWidget(QLabel("Сценарий · одна реплика на строку", self))
        self.script_edit = QTextEdit(self)
        self.script_edit.setMinimumHeight(230)
        self.script_edit.setPlaceholderText(
            "Арина: Где ты был?\n"
            "Илья: В старом порту.\n"
            "[Арина отворачивается]\n"
            "Арина: Тогда нам нужно поговорить."
        )
        body.addWidget(self.script_edit, 1)

        hint = QLabel(
            "Формат: Имя персонажа: реплика. Ремарку пишите отдельной строкой в [квадратных скобках]. "
            "Обычные строки без двоеточия тоже сохраняются как реплики.", self
        )
        hint.setWordWrap(True)
        hint.setObjectName("studioDialogHint")
        body.addWidget(hint)

        self.preview_label = QLabel("Реплик: 0", self)
        self.preview_label.setObjectName("studioDialogHint")
        body.addWidget(self.preview_label)
        self.script_edit.textChanged.connect(self._update_count)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Отмена", self)
        create = QPushButton("Создать цепочку", self)
        create.setDefault(True)
        cancel.clicked.connect(self.reject)
        create.clicked.connect(self._validate_and_accept)
        buttons.addWidget(cancel)
        buttons.addWidget(create)
        body.addLayout(buttons)
        self.resize(690, 590)
        self.center_over_parent()

    def utterances(self) -> list[dict[str, str]]:
        return parse_dialogue_script(self.script_edit.toPlainText())

    def _update_count(self) -> None:
        count = len(self.utterances())
        self.preview_label.setText(f"Реплик: {count}")

    def _validate_and_accept(self) -> None:
        if not self.title_edit.text().strip():
            StudioMessageDialog.warning(self, "Нужно название", "Введите название диалога.")
            self.title_edit.setFocus()
            return
        if not self.utterances():
            StudioMessageDialog.warning(self, "Нет реплик", "Добавьте хотя бы одну строку сценария.")
            self.script_edit.setFocus()
            return
        self.accept()

    def values(self) -> dict[str, Any]:
        return {
            "title": self.title_edit.text().strip(),
            "purpose": self.purpose_edit.text().strip(),
            "utterances": self.utterances(),
        }
