from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
    QToolButton,
)

from ..theme import PRESET_ACCENTS
from .dialogs import FramelessDialog, StudioColorDialog
from .tool_panel import ToolbarComboBox


class FirstRunDialog(FramelessDialog):
    def __init__(self, parent=None):
        super().__init__(
            parent, title="Первоначальная настройка", object_name="studioDialog",
            window_type=Qt.WindowType.Dialog,
        )
        self.setMinimumWidth(440)
        self.accent = PRESET_ACCENTS["Жёлтый"]
        self.theme_name = "Светлая"
        self._buttons: list[QPushButton] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(14)
        self.install_title_bar(layout)
        content_host = QWidget(self)
        content_layout = QVBoxLayout(content_host)
        content_layout.setContentsMargins(24, 12, 24, 20)
        content_layout.setSpacing(14)
        layout.addWidget(content_host, 1)

        title = QLabel("Настроим рабочее пространство")
        title.setStyleSheet("font-size: 18pt; font-weight: 650;")
        subtitle = QLabel("Выберите акцентный цвет. Его можно будет изменить в настройках позже.")
        subtitle.setWordWrap(True)
        subtitle.setObjectName("muted")
        content_layout.addWidget(title)
        content_layout.addWidget(subtitle)

        content_layout.addWidget(QLabel("Акцентный цвет"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        for index, (name, color) in enumerate(PRESET_ACCENTS.items()):
            button = QPushButton(name)
            button.setCheckable(True)
            button.setMinimumHeight(38)
            button.clicked.connect(lambda checked=False, n=name, c=color: self._choose_preset(n, c))
            self._buttons.append(button)
            grid.addWidget(button, index // 3, index % 3)
        content_layout.addLayout(grid)

        custom_row = QHBoxLayout()
        self.custom_button = QPushButton("Свой цвет…")
        self.custom_button.clicked.connect(self._choose_custom)
        self.color_preview = QLabel("     ")
        self.color_preview.setFixedWidth(40)
        self.color_preview.setFixedHeight(30)
        self.color_preview.setStyleSheet(f"background: {self.accent}; border-radius: 6px;")
        custom_row.addWidget(self.custom_button)
        custom_row.addWidget(self.color_preview)
        custom_row.addStretch(1)
        content_layout.addLayout(custom_row)

        content_layout.addWidget(QLabel("Тема интерфейса"))
        self.theme_combo = ToolbarComboBox()
        self.theme_combo.addItems(["Светлая", "Тёмная"])
        content_layout.addWidget(self.theme_combo)

        preview = QWidget()
        preview.setMinimumHeight(54)
        preview.setStyleSheet(
            f"background: {self.accent}; border-radius: 8px;"
        )
        preview_layout = QHBoxLayout(preview)
        preview_label = QLabel("Предварительный просмотр акцента")
        preview_label.setStyleSheet("color: white; font-weight: 600; background: transparent;")
        preview_layout.addWidget(preview_label)
        self.preview = preview
        content_layout.addWidget(self.preview)

        buttons = QDialogButtonBox()
        self.continue_button = buttons.addButton("Продолжить", QDialogButtonBox.AcceptRole)
        self.skip_button = buttons.addButton("Пропустить", QDialogButtonBox.RejectRole)
        self.continue_button.clicked.connect(self.accept)
        self.skip_button.clicked.connect(self.reject)
        content_layout.addWidget(buttons)
        self._choose_preset("Жёлтый", self.accent)

    def _choose_preset(self, name: str, color: str) -> None:
        self.accent = color
        for button in self._buttons:
            button.setChecked(button.text() == name)
        self._update_preview()

    def _choose_custom(self) -> None:
        color = StudioColorDialog.get_color(QColor(self.accent), self, "Выберите акцентный цвет")
        if color.isValid():
            self.accent = color.name()
            for button in self._buttons:
                button.setChecked(False)
            self._update_preview()

    def _update_preview(self) -> None:
        self.color_preview.setStyleSheet(f"background: {self.accent}; border-radius: 6px;")
        self.preview.setStyleSheet(f"background: {self.accent}; border-radius: 8px;")

    def values(self) -> tuple[str, bool]:
        return self.accent, self.theme_combo.currentText() == "Тёмная"
