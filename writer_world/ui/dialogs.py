from __future__ import annotations

from PySide6.QtCore import Qt, Signal, QPoint
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QColorDialog,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QGridLayout,
    QPushButton,
    QSpinBox,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)


class _DialogTitleBar(QWidget):
    """Small application-owned title bar for frameless Writer World dialogs."""

    def __init__(self, dialog: "FramelessDialog", title: str) -> None:
        super().__init__(dialog)
        self._dialog = dialog
        self._drag_offset: QPoint | None = None
        self.setObjectName("studioDialogTitleBar")
        self.setFixedHeight(38)

        row = QHBoxLayout(self)
        row.setContentsMargins(12, 4, 7, 4)
        row.setSpacing(8)

        self.title_label = QLabel(title or dialog.windowTitle(), self)
        self.title_label.setObjectName("studioDialogTitle")
        self.title_label.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        row.addWidget(self.title_label, 1)

        self.close_button = QToolButton(self)
        self.close_button.setObjectName("studioDialogClose")
        self.close_button.setText("×")
        self.close_button.setToolTip("Закрыть")
        self.close_button.setFixedSize(26, 26)
        self.close_button.clicked.connect(dialog.reject)
        row.addWidget(self.close_button, 0, Qt.AlignmentFlag.AlignVCenter)

    def set_title(self, title: str) -> None:
        self.title_label.setText(str(title or ""))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self._dialog.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self._dialog.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_offset = None
        super().mouseReleaseEvent(event)


class FramelessDialog(QDialog):
    """Common app-framed dialog. The Windows shell is reserved for file pickers."""

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        title: str = "",
        object_name: str = "studioDialog",
        window_type: Qt.WindowType = Qt.WindowType.Dialog,
    ) -> None:
        flags = window_type | Qt.WindowType.FramelessWindowHint
        super().__init__(parent, flags)
        self.setObjectName(object_name)
        self.setWindowTitle(title)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._studio_title_bar: _DialogTitleBar | None = None

    def install_title_bar(self, layout, title: str | None = None) -> None:
        """Insert a draggable title bar at the top of an existing dialog layout."""
        if self._studio_title_bar is not None:
            return
        self._studio_title_bar = _DialogTitleBar(self, title or self.windowTitle())
        layout.insertWidget(0, self._studio_title_bar)

    def set_dialog_title(self, title: str) -> None:
        self.setWindowTitle(str(title))
        if self._studio_title_bar is not None:
            self._studio_title_bar.set_title(str(title))


class _StudioDialog(FramelessDialog):
    """Shared frameless dialog shell used throughout the application."""

    def __init__(
        self,
        title: str,
        parent: QWidget | None = None,
        *,
        object_name: str = "studioDialog",
        width: int = 400,
    ) -> None:
        super().__init__(parent, title=title, object_name=object_name)
        self.setModal(True)
        self.setMinimumWidth(width)

        root = QVBoxLayout(self)
        root.setContentsMargins(1, 1, 1, 1)
        root.setSpacing(0)
        self.install_title_bar(root, title)

        content = QWidget(self)
        content.setObjectName("studioDialogContent")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(16, 12, 16, 14)
        content_layout.setSpacing(10)
        root.addWidget(content, 1)

        self.body_layout = QVBoxLayout()
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(8)
        content_layout.addLayout(self.body_layout, 1)

        self.footer_layout = QHBoxLayout()
        self.footer_layout.setContentsMargins(0, 4, 0, 0)
        self.footer_layout.addStretch(1)
        content_layout.addLayout(self.footer_layout)

    def add_standard_buttons(self, accept_text: str = "Готово", reject_text: str = "Отмена") -> None:
        cancel_button = QPushButton(reject_text, self)
        cancel_button.setObjectName("studioDialogCancel")
        cancel_button.clicked.connect(self.reject)
        accept_button = QPushButton(accept_text, self)
        accept_button.setObjectName("studioDialogAccept")
        accept_button.setDefault(True)
        accept_button.clicked.connect(self.accept)
        self.footer_layout.addWidget(cancel_button)
        self.footer_layout.addWidget(accept_button)

    def center_over_parent(self) -> None:
        parent = self.parentWidget()
        if parent is not None:
            center = parent.mapToGlobal(parent.rect().center())
            self.move(center.x() - self.width() // 2, center.y() - self.height() // 2)


class FramelessTextDialog(_StudioDialog):
    """Single-line text input retained under its legacy class name."""

    def __init__(
        self,
        title: str,
        label: str,
        text: str = "",
        parent: QWidget | None = None,
        placeholder: str = "",
        accept_text: str = "Готово",
    ) -> None:
        super().__init__(title, parent, object_name="studioInputDialog", width=380)
        field_label = QLabel(label, self)
        field_label.setObjectName("studioDialogLabel")
        self.body_layout.addWidget(field_label)

        self.edit = QLineEdit(self)
        self.edit.setObjectName("studioDialogInput")
        self.edit.setText(text)
        self.edit.setPlaceholderText(placeholder)
        self.edit.setClearButtonEnabled(True)
        self.edit.returnPressed.connect(self.accept)
        self.body_layout.addWidget(self.edit)
        self.add_standard_buttons(accept_text)
        self.adjustSize()
        self.center_over_parent()
        self.edit.setFocus()
        self.edit.selectAll()

    @classmethod
    def get_text(
        cls,
        parent: QWidget | None,
        title: str,
        label: str,
        text: str = "",
        placeholder: str = "",
        accept_text: str = "Готово",
    ) -> tuple[str, bool]:
        dialog = cls(title, label, text, parent, placeholder, accept_text)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        return dialog.edit.text(), accepted

    @classmethod
    def get_multiline_text(
        cls,
        parent: QWidget | None,
        title: str,
        label: str,
        text: str = "",
        accept_text: str = "Готово",
    ) -> tuple[str, bool]:
        dialog = _StudioDialog(title, parent, object_name="studioInputDialog", width=440)
        field_label = QLabel(label, dialog)
        field_label.setObjectName("studioDialogLabel")
        dialog.body_layout.addWidget(field_label)
        editor = QTextEdit(dialog)
        editor.setObjectName("studioDialogTextEdit")
        editor.setPlainText(text)
        editor.setMinimumHeight(150)
        dialog.body_layout.addWidget(editor, 1)
        dialog.add_standard_buttons(accept_text)
        dialog.resize(460, 270)
        dialog.center_over_parent()
        editor.setFocus()
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        return editor.toPlainText(), accepted

    @classmethod
    def get_int(
        cls,
        parent: QWidget | None,
        title: str,
        label: str,
        value: int = 0,
        minimum: int = 0,
        maximum: int = 100,
        accept_text: str = "Готово",
    ) -> tuple[int, bool]:
        dialog = _StudioDialog(title, parent, object_name="studioInputDialog", width=320)
        field_label = QLabel(label, dialog)
        field_label.setObjectName("studioDialogLabel")
        dialog.body_layout.addWidget(field_label)
        editor = QSpinBox(dialog)
        editor.setObjectName("studioDialogSpinBox")
        editor.setRange(minimum, maximum)
        editor.setValue(max(minimum, min(maximum, value)))
        dialog.body_layout.addWidget(editor)
        dialog.add_standard_buttons(accept_text)
        dialog.adjustSize()
        dialog.center_over_parent()
        editor.setFocus()
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        return editor.value(), accepted


class StudioMessageDialog(_StudioDialog):
    """Themed information/confirmation dialog; no Windows message-box chrome."""

    def __init__(
        self,
        title: str,
        message: str,
        parent: QWidget | None = None,
        kind: str = "info",
        *,
        question: bool = False,
        yes_text: str = "Да",
        no_text: str = "Нет",
        default_yes: bool = False,
    ) -> None:
        super().__init__(title, parent, object_name="studioMessageDialog", width=360)
        symbols = {"info": "i", "warning": "!", "critical": "×", "question": "?"}
        symbol = QLabel(symbols.get(kind, "i"), self)
        symbol.setObjectName(f"studioMessageIcon_{kind}")
        symbol.setAlignment(Qt.AlignmentFlag.AlignCenter)
        symbol.setFixedSize(34, 34)
        body = QLabel(message, self)
        body.setObjectName("studioDialogMessage")
        body.setWordWrap(True)
        row = QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(symbol, 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(body, 1)
        self.body_layout.addLayout(row)

        if question:
            no_button = QPushButton(no_text, self)
            no_button.setObjectName("studioDialogCancel")
            no_button.clicked.connect(self.reject)
            yes_button = QPushButton(yes_text, self)
            yes_button.setObjectName("studioDialogAccept")
            yes_button.setDefault(default_yes)
            no_button.setDefault(not default_yes)
            yes_button.clicked.connect(self.accept)
            self.footer_layout.addWidget(no_button)
            self.footer_layout.addWidget(yes_button)
        else:
            ok_button = QPushButton("ОК", self)
            ok_button.setObjectName("studioDialogAccept")
            ok_button.setDefault(True)
            ok_button.clicked.connect(self.accept)
            self.footer_layout.addWidget(ok_button)

        self.adjustSize()
        self.center_over_parent()

    @classmethod
    def information(cls, parent, title: str, message: str) -> None:
        cls(title, message, parent, "info").exec()

    @classmethod
    def warning(cls, parent, title: str, message: str) -> None:
        cls(title, message, parent, "warning").exec()

    @classmethod
    def critical(cls, parent, title: str, message: str) -> None:
        cls(title, message, parent, "critical").exec()

    @classmethod
    def about(cls, parent, title: str, message: str) -> None:
        cls(title, message, parent, "info").exec()

    @classmethod
    def question(
        cls,
        parent,
        title: str,
        message: str,
        *,
        yes_text: str = "Да",
        no_text: str = "Нет",
        default_yes: bool = False,
    ) -> bool:
        dialog = cls(
            title,
            message,
            parent,
            "question",
            question=True,
            yes_text=yes_text,
            no_text=no_text,
            default_yes=default_yes,
        )
        return dialog.exec() == QDialog.DialogCode.Accepted


class StudioFileDialog:
    """Use native platform file pickers (Windows Explorer on Windows)."""

    @classmethod
    def get_open_file_name(cls, parent, title: str, directory: str = "", name_filter: str = "Все файлы (*.*)"):
        # Leave dialog options at their platform defaults. On Windows this
        # opens the real Explorer-backed picker, not an embedded Qt browser.
        return QFileDialog.getOpenFileName(
            parent, title, directory, name_filter, "", QFileDialog.Option(0)
        )

    @classmethod
    def get_save_file_name(cls, parent, title: str, directory: str = "", name_filter: str = "Все файлы (*.*)"):
        return QFileDialog.getSaveFileName(
            parent, title, directory, name_filter, "", QFileDialog.Option(0)
        )


class StudioColorDialog:
    """Show a themed, frameless colour chooser; only file pickers stay native."""

    @classmethod
    def get_color(cls, initial: QColor, parent: QWidget | None = None, title: str = "Выберите цвет") -> QColor:
        # Embed Qt's non-native picker inside our own frameless dialog shell.
        # QFileDialog is deliberately the only dialog family that uses the
        # Windows Explorer frame; QColorDialog must follow the app's chrome.
        shell = _StudioDialog(
            title, parent, object_name="studioColorDialog", width=520
        )
        picker = QColorDialog(QColor(initial), shell)
        picker.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog, True)
        picker.setOption(QColorDialog.ColorDialogOption.NoButtons, True)
        picker.setWindowFlags(Qt.WindowType.Widget)
        picker.setSizeGripEnabled(False)
        shell.body_layout.addWidget(picker, 1)
        shell.add_standard_buttons("Выбрать", "Отмена")
        shell.resize(690, 440)
        shell.center_over_parent()
        if shell.exec() == QDialog.DialogCode.Accepted:
            return picker.currentColor()
        return QColor()


class _TablePickerCell(QToolButton):
    """A single selectable/hoverable cell in the table-size matrix."""

    hovered = Signal(int, int)

    def __init__(self, rows: int, columns: int, parent=None) -> None:
        super().__init__(parent)
        self.rows = int(rows)
        self.columns = int(columns)
        self.setObjectName("tablePickerCell")
        self.setProperty("tablePickerCell", True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFixedSize(23, 23)
        self.setToolTip(f"{self.rows} × {self.columns}")

    def enterEvent(self, event) -> None:
        self.hovered.emit(self.rows, self.columns)
        super().enterEvent(event)


class TableSizePickerDialog(_StudioDialog):
    """Live two-axis table picker, similar to office-suite table insertion.

    Hovering a matrix cell previews both dimensions at once; clicking inserts
    that exact grid. Spin boxes keep the previous larger limits available for
    tables bigger than the visible quick-pick matrix.
    """

    PREVIEW_ROWS = 10
    PREVIEW_COLUMNS = 10

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Вставить таблицу", parent, object_name="studioTablePicker", width=350)
        self._rows = 3
        self._columns = 3
        self.cells: list[list[_TablePickerCell]] = []

        intro = QLabel("Наведите на клетки и нажмите, чтобы вставить таблицу", self)
        intro.setObjectName("tablePickerHint")
        self.body_layout.addWidget(intro)

        self.size_label = QLabel("3 × 3", self)
        self.size_label.setObjectName("tablePickerSize")
        self.size_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.body_layout.addWidget(self.size_label)

        matrix_host = QWidget(self)
        matrix_host.setObjectName("tablePickerMatrixHost")
        matrix = QGridLayout(matrix_host)
        matrix.setContentsMargins(2, 2, 2, 2)
        matrix.setHorizontalSpacing(4)
        matrix.setVerticalSpacing(4)
        matrix.setAlignment(Qt.AlignmentFlag.AlignCenter)
        for row in range(1, self.PREVIEW_ROWS + 1):
            row_cells: list[_TablePickerCell] = []
            for column in range(1, self.PREVIEW_COLUMNS + 1):
                cell = _TablePickerCell(row, column, matrix_host)
                cell.hovered.connect(self._preview_size)
                cell.clicked.connect(lambda _checked=False, r=row, c=column: self._choose_size(r, c))
                matrix.addWidget(cell, row - 1, column - 1)
                row_cells.append(cell)
            self.cells.append(row_cells)
        self.body_layout.addWidget(matrix_host, 0, Qt.AlignmentFlag.AlignHCenter)

        dimensions = QHBoxLayout()
        dimensions.setContentsMargins(0, 3, 0, 0)
        dimensions.setSpacing(8)
        dimensions.addWidget(QLabel("Строки:"))
        self.rows_spin = QSpinBox(self)
        self.rows_spin.setObjectName("tablePickerRows")
        self.rows_spin.setRange(1, 30)
        self.rows_spin.setValue(3)
        dimensions.addWidget(self.rows_spin)
        dimensions.addSpacing(8)
        dimensions.addWidget(QLabel("Столбцы:"))
        self.columns_spin = QSpinBox(self)
        self.columns_spin.setObjectName("tablePickerColumns")
        self.columns_spin.setRange(1, 15)
        self.columns_spin.setValue(3)
        dimensions.addWidget(self.columns_spin)
        self.body_layout.addLayout(dimensions)

        self.rows_spin.valueChanged.connect(lambda value: self._set_size(value, self.columns_spin.value()))
        self.columns_spin.valueChanged.connect(lambda value: self._set_size(self.rows_spin.value(), value))
        self.add_standard_buttons("Вставить", "Отмена")
        self._set_size(3, 3)
        # Ten rows of square cells plus the dimension fields and footer need
        # real vertical space; do not let the bottom controls collapse.
        self.resize(430, 470)
        self.center_over_parent()

    def _set_size(self, rows: int, columns: int) -> None:
        self._rows = max(1, min(30, int(rows)))
        self._columns = max(1, min(15, int(columns)))
        self.size_label.setText(f"{self._rows} × {self._columns}")
        for row_index, row_cells in enumerate(self.cells, start=1):
            for column_index, cell in enumerate(row_cells, start=1):
                previewed = row_index <= self._rows and column_index <= self._columns
                if bool(cell.property("previewed")) != previewed:
                    cell.setProperty("previewed", previewed)
                    cell.style().unpolish(cell)
                    cell.style().polish(cell)
                cell.setAccessibleDescription(
                    f"{row_index} строк, {column_index} столбцов"
                )

    def _preview_size(self, rows: int, columns: int) -> None:
        self.rows_spin.blockSignals(True)
        self.columns_spin.blockSignals(True)
        self.rows_spin.setValue(rows)
        self.columns_spin.setValue(columns)
        self.rows_spin.blockSignals(False)
        self.columns_spin.blockSignals(False)
        self._set_size(rows, columns)

    def _choose_size(self, rows: int, columns: int) -> None:
        self._preview_size(rows, columns)
        self.accept()

    @classmethod
    def get_size(cls, parent: QWidget | None = None) -> tuple[int, int] | None:
        dialog = cls(parent)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            return dialog._rows, dialog._columns
        return None
