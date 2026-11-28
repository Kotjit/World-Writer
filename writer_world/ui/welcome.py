from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal, Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


class WelcomeWidget(QWidget):
    """Compact project launcher with its own neutral palette (no accent tint)."""

    create_project_requested = Signal()
    open_project_requested = Signal()
    recent_project_requested = Signal(str)

    def __init__(self, recent_projects: list[str] | str | None = None, parent=None):
        super().__init__(parent)
        self.setObjectName("welcomeRoot")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._recent_paths: list[str] = []

        if isinstance(recent_projects, str):
            initial_recent = [recent_projects] if recent_projects else []
        else:
            initial_recent = list(recent_projects or [])

        root = QVBoxLayout(self)
        root.setContentsMargins(30, 26, 30, 26)
        root.setSpacing(14)

        title = QLabel("Writer World")
        title.setObjectName("welcomeTitle")
        root.addWidget(title)

        actions = QHBoxLayout()
        actions.setContentsMargins(0, 0, 0, 2)
        actions.setSpacing(8)
        self.create_button = QPushButton("Создать проект")
        self.create_button.setObjectName("welcomeCreateButton")
        self.create_button.setMinimumHeight(36)
        self.create_button.setMinimumWidth(142)
        self.create_button.clicked.connect(self.create_project_requested.emit)
        self.open_button = QPushButton("Открыть проект…")
        self.open_button.setObjectName("welcomeOpenButton")
        self.open_button.setMinimumHeight(36)
        self.open_button.setMinimumWidth(142)
        self.open_button.clicked.connect(self.open_project_requested.emit)
        actions.addWidget(self.create_button)
        actions.addWidget(self.open_button)
        actions.addStretch(1)
        root.addLayout(actions)

        divider = QFrame(self)
        divider.setObjectName("welcomeDivider")
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setFixedHeight(1)
        root.addWidget(divider)

        recent_heading = QLabel("Недавние проекты")
        recent_heading.setObjectName("welcomeRecentTitle")
        root.addWidget(recent_heading)

        self.recent_scroll = QScrollArea(self)
        self.recent_scroll.setObjectName("welcomeRecentScroll")
        self.recent_scroll.setWidgetResizable(True)
        self.recent_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.recent_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.recent_list_host = QWidget(self.recent_scroll)
        self.recent_list_host.setObjectName("welcomeRecentListHost")
        self.recent_list_layout = QVBoxLayout(self.recent_list_host)
        self.recent_list_layout.setContentsMargins(0, 1, 5, 1)
        self.recent_list_layout.setSpacing(6)
        self.recent_scroll.setWidget(self.recent_list_host)
        root.addWidget(self.recent_scroll, 1)

        app = __import__("PySide6.QtWidgets", fromlist=["QApplication"]).QApplication.instance()
        self.refresh_theme(bool(app.property("writerWorldDarkTheme")) if app else False)
        self.set_recent_projects(initial_recent)

    def refresh_theme(self, dark: bool) -> None:
        """Apply a neutral launcher palette independent from application colours."""
        if dark:
            bg, panel, panel_alt = "#202328", "#292D33", "#30353D"
            text, muted, border, hover = "#E7E9ED", "#A2A9B3", "#3D434C", "#383E47"
        else:
            bg, panel, panel_alt = "#E8E8E8", "#F5F5F5", "#ECECEC"
            text, muted, border, hover = "#252525", "#666666", "#C8C8C8", "#E2E2E2"

        # All welcome selectors are local to this widget and use fixed neutral
        # roles. No user colour preference or global theme token is read.
        self.setStyleSheet(f"""
            QWidget#welcomeRoot {{ background: {bg}; color: {text}; }}
            QLabel#welcomeTitle {{ color: {text}; background: transparent; font-size: 19pt; font-weight: 700; }}
            QLabel#welcomeRecentTitle {{ color: {text}; background: transparent; font-size: 11pt; font-weight: 650; }}
            QFrame#welcomeDivider {{ background: {border}; border: 0; }}
            QPushButton#welcomeCreateButton, QPushButton#welcomeOpenButton {{
                color: {text}; background: {panel_alt}; border: 1px solid {border};
                border-radius: 5px; padding: 6px 11px; font-size: 9pt; font-weight: 600;
            }}
            QPushButton#welcomeCreateButton:hover, QPushButton#welcomeOpenButton:hover {{
                background: {hover}; border-color: {border};
            }}
            QPushButton#welcomeCreateButton:pressed, QPushButton#welcomeOpenButton:pressed {{
                background: {panel}; border-color: {border};
            }}
            QPushButton#welcomeCreateButton:focus, QPushButton#welcomeOpenButton:focus,
            QPushButton#welcomeRecentProject:focus {{ outline: none; border-color: {border}; }}
            QPushButton#welcomeCreateButton:disabled, QPushButton#welcomeOpenButton:disabled {{
                color: {muted}; background: {panel_alt}; border-color: {border};
            }}
            QScrollArea#welcomeRecentScroll {{ background: transparent; border: 0; }}
            QScrollBar:vertical {{ width: 9px; background: {panel_alt}; border: 0; margin: 0; }}
            QScrollBar::handle:vertical {{ min-height: 24px; background: {border}; border-radius: 4px; }}
            QScrollBar::handle:vertical:hover {{ background: {muted}; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; border: 0; }}
            QWidget#welcomeRecentListHost {{ background: transparent; border: 0; }}
            QPushButton#welcomeRecentProject {{
                color: {text}; background: {panel}; border: 1px solid {border};
                border-radius: 5px; padding: 7px 10px; text-align: left;
                font-size: 9pt; font-weight: 600;
            }}
            QPushButton#welcomeRecentProject:hover {{ background: {hover}; border-color: {border}; }}
            QPushButton#welcomeRecentProject:pressed {{ background: {panel_alt}; }}
            QLabel#welcomeRecentEmpty {{
                color: {muted}; background: {panel}; border: 1px dashed {border};
                border-radius: 5px; padding: 12px; font-size: 9pt;
            }}
        """)
        self.setProperty("welcomeDarkTheme", bool(dark))
        self.update()

    @staticmethod
    def _project_display(path: str) -> tuple[str, str]:
        project = Path(path).expanduser()
        return project.stem or project.name, str(project.parent)

    def set_recent_projects(self, paths: list[str] | tuple[str, ...]) -> None:
        """Replace recent-project entries while retaining only unique existing files."""
        unique: list[str] = []
        seen: set[str] = set()
        for raw in paths:
            value = str(raw or "").strip()
            if not value:
                continue
            candidate = Path(value).expanduser()
            try:
                normalized = str(candidate.resolve())
                exists = candidate.is_file()
            except OSError:
                normalized = str(candidate.absolute())
                exists = False
            if not exists:
                continue
            key = normalized.casefold()
            if key in seen:
                continue
            seen.add(key)
            unique.append(normalized)
            if len(unique) >= 8:
                break

        self._recent_paths = unique
        while self.recent_list_layout.count() > 0:
            item = self.recent_list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        if not unique:
            empty = QLabel("Недавних проектов пока нет.")
            empty.setObjectName("welcomeRecentEmpty")
            empty.setWordWrap(True)
            empty.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            empty.setMinimumHeight(54)
            self.recent_list_layout.addWidget(empty)
        else:
            for index, path in enumerate(unique):
                name, parent = self._project_display(path)
                button = QPushButton(f"{name}\n{parent}")
                button.setObjectName("welcomeRecentProject")
                button.setMinimumHeight(52)
                button.setMaximumHeight(60)
                button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                button.setToolTip(path)
                button.setProperty("recentIndex", index)
                button.clicked.connect(
                    lambda checked=False, project_path=path: self.recent_project_requested.emit(project_path)
                )
                self.recent_list_layout.addWidget(button)
        self.recent_list_layout.addStretch(1)

    def recent_projects(self) -> list[str]:
        return list(self._recent_paths)
