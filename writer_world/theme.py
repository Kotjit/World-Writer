from __future__ import annotations

from datetime import datetime
from pathlib import Path
import colorsys
import re

from PySide6.QtCore import QStandardPaths, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QComboBox, QGraphicsView


PRESET_ACCENTS = {
    "Жёлтый": "#C89B32",
    "Синий": "#4F7FB8",
    "Фиолетовый": "#8668B8",
    "Зелёный": "#4F9878",
    "Бирюзовый": "#3D9693",
    "Оранжевый": "#C9783C",
    "Монохромный": "#777F89",
}

DEFAULT_ACCENT = PRESET_ACCENTS["Жёлтый"]
# Light mode intentionally uses a neutral graphite accent throughout the UI.
# The user's saved accent is retained and becomes active again in dark mode.
LIGHT_THEME_ACCENT = "#737D87"


def current_accent_color() -> QColor:
    """Return only the effective theme accent; never expose the saved preference."""
    app = QApplication.instance()
    if app is None:
        return QColor(LIGHT_THEME_ACCENT)

    # Read the effective value, not writerWorldSavedAccent. The latter is a
    # preference kept for dark mode and may intentionally be pink/red. Keeping
    # it out of the active UI property prevents custom painters and controls
    # from accidentally bypassing the light-theme neutralization.
    value = app.property("writerWorldEffectiveAccent")
    color = QColor(str(value)) if value else QColor(LIGHT_THEME_ACCENT)
    if not color.isValid():
        return QColor(LIGHT_THEME_ACCENT)
    if not bool(app.property("writerWorldDarkTheme")):
        return QColor(LIGHT_THEME_ACCENT)
    return color


def make_stylesheet(accent: str, dark: bool = False) -> str:
    # Important: do not let the saved custom/Windows accent leak into light
    # mode through QSS selectors (focus borders, checked controls, toolbar
    # hover, tab underline, dialog buttons, etc.). Neutralize it before any
    # stylesheet interpolation, not only in QPalette.
    accent_color = QColor(accent)
    if not accent_color.isValid():
        accent = DEFAULT_ACCENT
    accent = QColor(accent).name() if dark else LIGHT_THEME_ACCENT
    accent_rgb = QColor(accent)
    accent_hover = accent_rgb.darker(112).name()
    if dark:
        bg = "#202328"
        panel = "#292D33"
        panel_alt = "#30353D"
        text = "#E7E9ED"
        muted = "#A2A9B3"
        border = "#3D434C"
        field = "#24282E"
        hover = "#383E47"
    else:
        # A genuinely high-contrast light palette. The previous muted/border
        # values were too close to white and made secondary labels and control
        # boundaries disappear on ordinary monitors.
        bg = "#E8E8E8"
        panel = "#F5F5F5"
        panel_alt = "#ECECEC"
        text = "#252525"
        muted = "#666666"
        border = "#C8C8C8"
        field = "#F5F5F5"
        hover = "#E2E2E2"

    # Persistent selection uses a clear accent-toned container rather than
    # the darker transient pressed state. The text/icon remains readable.
    def mix_color(base: str, tint: QColor, amount: float) -> str:
        source = QColor(base)
        amount = max(0.0, min(1.0, float(amount)))
        mixed = QColor(
            round(source.red() * (1.0 - amount) + tint.red() * amount),
            round(source.green() * (1.0 - amount) + tint.green() * amount),
            round(source.blue() * (1.0 - amount) + tint.blue() * amount),
        )
        return mixed.name()

    # In dark mode, a restrained accent tint helps identify selected tools.
    # In the light theme, surfaces must remain genuinely neutral grey even
    # when the user has saved a pink/red custom accent. Accent is kept for
    # small indicators and focus outlines, never washed across large surfaces.
    if dark:
        selected_bg = mix_color(panel_alt, accent_rgb, 0.14)
        selected_hover = mix_color(panel_alt, accent_rgb, 0.20)
        selected_border = mix_color(border, accent_rgb, 0.36)
        selection_fill = accent
    else:
        selected_bg = "#E2E4E6"
        selected_hover = "#D9DDE0"
        selected_border = "#AEB5BC"
        selection_fill = "#D1D6DB"
    selected_text = text
    control_border = "#687482" if dark else "#858585"
    control_border_hover = "#AAB5C1" if dark else "#686868"

    return f"""
    QWidget {{
        color: {text};
        background-color: {bg};
        font-family: 'Segoe UI', 'Inter', sans-serif;
        font-size: 10pt;
    }}
    /* Qt's default tooltip can inherit a black platform surface while its
       text role comes from the current palette. Give every hover hint an
       explicit, high-contrast surface so it never appears as an empty black
       rectangle below the toolbar. */
    QToolTip {{
        color: {text}; background-color: {panel};
        border: 1px solid {control_border}; border-radius: 5px;
        padding: 6px 9px; font-size: 9pt;
    }}
    QMainWindow {{ background: {bg}; }}

    /* The welcome screen owns a local, neutral stylesheet in WelcomeWidget.
       It is intentionally excluded from the app-wide accent stylesheet. */

    QMainWindow::separator {{
        background: transparent; width: 2px; height: 2px; border: none; margin: 0;
    }}
    QMainWindow::separator:hover {{ background: {accent}; }}
    QMenuBar {{ background: {panel}; border-bottom: 1px solid {border}; padding: 4px; }}
    QMenuBar::item {{ padding: 6px 10px; border-radius: 5px; }}
    QMenuBar::item:selected {{ background: {hover}; }}
    QMenu {{ background: {panel}; border: 1px solid {border}; padding: 5px; }}
    QMenu::item {{ padding: 7px 26px 7px 10px; border-radius: 4px; }}
    QMenu::item:selected {{ background: {hover}; }}
    QDockWidget {{ background: {panel}; border: 1px solid {border}; }}
    QWidget#storyStudioDockTitleBar {{
        background: {panel}; border: none; border-bottom: 1px solid {border};
    }}
    QLabel#dockTitleLabel {{
        background: transparent; border: none; color: {text};
        padding: 0; margin: 0; font-weight: 700; font-size: 11pt;
        selection-background-color: transparent;
    }}
    QDockWidget::title {{
        background: {panel}; color: {text}; text-align: left;
        padding: 4px 8px; border-bottom: 1px solid {border}; font-weight: 700;
    }}
    QDockWidget::close-button, QDockWidget::float-button {{
        background: transparent; border: none; border-radius: 5px;
        padding: 3px; margin: 2px;
    }}
    QDockWidget::close-button:hover, QDockWidget::float-button:hover {{
        background: {hover};
    }}
    QWidget#toolPaletteWindow {{ background: transparent; }}
    QFrame#toolPaletteFrame {{
        background: {panel}; border: 1px solid {border}; border-radius: 6px;
    }}
    QFrame#toolPaletteFrame[paletteDocked="true"] {{
        background: {panel}; border: 0; border-radius: 0; margin: 0; padding: 0;
    }}
    QWidget#formattingToolPanel {{ background: {panel}; border: 0; outline: 0; margin: 0; padding: 0; }}
    QToolButton#toolPaletteDragGrip {{
        color: {muted}; background: transparent; border: none;
        border-radius: 3px; padding: 0; min-width: 16px; min-height: 16px;
    }}
    QToolButton#toolPaletteDragGrip:hover {{
        color: {text}; background: {hover}; border-color: {border};
    }}
    QLabel#toolDockHint {{ color: {muted}; background: transparent; font-weight: 600; }}
    QFrame#toolDockHost_top, QFrame#toolDockHost_bottom,
    QFrame#toolDockHost_left, QFrame#toolDockHost_right {{
        background: transparent; border: none;
    }}
    QScrollArea#toolsScrollArea {{ background: transparent; border: 0; outline: 0; margin: 0; padding: 0; }}
    QScrollArea#toolsScrollArea::viewport,
    QScrollArea#toolsScrollArea QWidget#qt_scrollarea_viewport {{
        background: transparent; border: 0; outline: 0; margin: 0; padding: 0;
    }}
    QWidget#toolsContent {{ background: transparent; border: 0; outline: 0; margin: 0; padding: 0; }}
    QFrame#toolPanelSeparator {{ background: {border}; border: none; }}
    QToolBar::handle {{
        width: 7px; height: 7px; margin: 3px;
        background: {border}; border-radius: 3px;
    }}
    QToolBar::handle:hover {{ background: {accent}; }}
    QToolBar::separator {{ background: {border}; width: 1px; height: 1px; margin: 5px; }}
    QToolBar QToolButton {{
        background: transparent; border: 1px solid transparent;
        border-radius: 5px; padding: 0; min-width: 32px; max-width: 32px;
        min-height: 32px; max-height: 32px;
    }}
    QToolBar QToolButton:hover {{ background: {hover}; border-color: {border}; }}
    QToolBar QToolButton:checked {{
        background: {selected_bg}; color: {selected_text};
        border: 1px solid {selected_border};
    }}
    QToolBar QToolButton:checked:hover,
    QToolBar QToolButton:checked:pressed {{
        background: {selected_hover}; color: {selected_text};
        border: 1px solid {selected_border};
    }}
    QSplitter::handle {{ background: {border}; }}
    QSplitter::handle:vertical {{ height: 6px; }}
    QSplitter::handle:horizontal {{ width: 6px; }}
    QSplitter::handle:hover {{ background: {accent}; }}
    QTabWidget::pane {{ border: 1px solid {border}; background: {panel}; }}
    /* The editor surface starts directly below its own tab row. Remove both
       the pane frame and Fusion's separate tab-bar base line; either one can
       appear as a bright horizontal stripe when tools are docked vertically. */
    QTabWidget#editorTabs::pane {{ border: 0; background: transparent; }}
    QTabBar#editorTabBar {{ background: transparent; border: 0; }}
    QTabBar::base {{ border: 0; background: transparent; }}
    QTabBar::tab {{ background: {panel_alt}; padding: 8px 14px; border: 1px solid {border}; }}
    QTabBar::tab:selected {{ background: {panel}; border-bottom: 2px solid {selected_border}; }}
    QToolButton#editorTabClose {{
        color: {muted}; background: transparent; border: 1px solid transparent;
        border-radius: 4px; padding: 0; margin: 0; min-width: 22px; max-width: 22px;
        min-height: 22px; max-height: 22px; font-size: 13pt; font-weight: 400;
    }}
    QToolButton#editorTabClose:hover {{
        color: {text}; background: {hover}; border-color: {border};
    }}
    QToolButton#editorTabClose:pressed {{
        color: {accent}; background: {panel_alt}; border-color: {accent};
    }}
    QToolButton[worldViewToggle="true"], QToolButton#worldSearchButton {{
        padding: 0; min-width: 28px; max-width: 28px;
        min-height: 28px; max-height: 28px; border-radius: 5px;
    }}
    QPushButton#worldAddObjectButton {{
        padding: 1px 6px; min-width: 84px; max-width: 84px;
        min-height: 28px; max-height: 28px; font-size: 8.5pt;
    }}
    QPushButton#pagesAddButton {{
        padding: 0; min-width: 32px; max-width: 32px;
        min-height: 28px; max-height: 28px; font-size: 13pt;
    }}
    QPushButton#worldAddCategoryButton {{
        padding: 0 8px; min-height: 28px; max-height: 28px;
    }}
    /* Shared control language: the same calm inset field and fine outline as
       the custom font-size control, applied consistently across the app. */
    QLineEdit, QTextEdit, QPlainTextEdit, QComboBox,
    QSpinBox, QDoubleSpinBox, QDateEdit, QTimeEdit, QDateTimeEdit,
    QKeySequenceEdit {{
        color: {text}; background: {field};
        border: 1px solid {border}; border-radius: 7px;
        padding: 6px 9px; selection-background-color: {selection_fill};
    }}
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox,
    QDateEdit, QTimeEdit, QDateTimeEdit, QKeySequenceEdit {{
        min-height: 29px;
    }}
    QTextEdit, QPlainTextEdit {{ padding: 8px 9px; }}
    QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus,
    QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus,
    QDateEdit:focus, QTimeEdit:focus, QDateTimeEdit:focus,
    QKeySequenceEdit:focus {{ border: 1px solid {accent}; }}
    QLineEdit:read-only, QComboBox:disabled, QSpinBox:disabled,
    QDoubleSpinBox:disabled {{ background: {panel_alt}; color: {muted}; }}
    QComboBox::drop-down {{
        subcontrol-origin: padding; subcontrol-position: top right;
        width: 27px; border: none; border-left: 1px solid {border};
        border-top-right-radius: 6px; border-bottom-right-radius: 6px;
        background: {panel_alt};
    }}
    QComboBox QAbstractItemView {{
        color: {text}; background: {panel}; border: 1px solid {border};
        selection-background-color: {selected_bg}; selection-color: {text};
        outline: none; padding: 4px;
    }}
    /* Style the popup's real QListView, not only the QComboBox descendant
       selector. On Windows the popup is hosted in a private container and
       can otherwise keep the native white palette. */
    QAbstractItemView#toolbarComboPopupView {{
        color: {text}; background: {panel}; border: 1px solid {control_border};
        outline: none; padding: 4px;
        selection-background-color: {selected_bg}; selection-color: {text};
    }}
    QAbstractItemView#toolbarComboPopupView::item {{
        color: {text}; background: transparent;
        padding: 7px 12px; min-height: 24px;
    }}
    QAbstractItemView#toolbarComboPopupView::item:hover {{
        color: {text}; background: {hover};
    }}
    QAbstractItemView#toolbarComboPopupView::item:selected {{
        color: {text}; background: {selected_bg};
    }}
    QSpinBox::up-button, QDoubleSpinBox::up-button,
    QDateEdit::up-button, QTimeEdit::up-button, QDateTimeEdit::up-button,
    QSpinBox::down-button, QDoubleSpinBox::down-button,
    QDateEdit::down-button, QTimeEdit::down-button, QDateTimeEdit::down-button {{
        subcontrol-origin: border; width: 18px;
        border-left: 1px solid {border}; background: {panel_alt};
    }}
    QSpinBox::up-button, QDoubleSpinBox::up-button,
    QDateEdit::up-button, QTimeEdit::up-button, QDateTimeEdit::up-button {{
        subcontrol-position: top right; border-bottom: 1px solid {border};
        border-top-right-radius: 6px;
    }}
    QSpinBox::down-button, QDoubleSpinBox::down-button,
    QDateEdit::down-button, QTimeEdit::down-button, QDateTimeEdit::down-button {{
        subcontrol-position: bottom right; border-bottom-right-radius: 6px;
    }}
    QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
    QDateEdit::up-button:hover, QTimeEdit::up-button:hover,
    QDateTimeEdit::up-button:hover, QSpinBox::down-button:hover,
    QDoubleSpinBox::down-button:hover, QDateEdit::down-button:hover,
    QTimeEdit::down-button:hover, QDateTimeEdit::down-button:hover {{
        background: {hover};
    }}
    QPushButton, QToolButton {{
        color: {text}; background: {field}; border: 1px solid {control_border};
        border-radius: 5px; padding: 4px 9px; min-height: 30px;
    }}
    QPushButton:hover, QToolButton:hover {{
        background: {hover}; border-color: {control_border_hover};
    }}
    QPushButton:pressed, QToolButton:pressed {{
        background: {panel_alt}; border-color: {accent};
    }}
    QPushButton:checked, QToolButton:checked {{
        background: {selected_bg}; color: {selected_text};
        border: 1px solid {selected_border};
    }}
    QPushButton#workspaceModeButton {{
        color: {text}; background: transparent;
        border: 1px solid transparent; border-radius: 6px;
        padding: 4px 14px; min-height: 30px; font-weight: 500;
    }}
    QPushButton#workspaceModeButton:hover {{
        color: {text}; background: {hover}; border-color: {border};
    }}
    QPushButton#workspaceModeButton:checked {{
        color: {text}; background: {selected_bg};
        border: 1px solid {selected_border}; font-weight: 600;
    }}
    QPushButton#workspaceModeButton:checked:hover {{
        color: {text}; background: {selected_hover};
        border: 1px solid {selected_border};
    }}
    QPushButton#workspaceModeButton:checked:pressed,
    QPushButton#workspaceModeButton:checked:disabled {{
        color: {text}; background: {selected_bg};
        border: 1px solid {selected_border};
    }}
    QPushButton:disabled, QToolButton:disabled {{
        color: {muted}; background: {panel_alt}; border-color: {border};
    }}
    /* MenuButtonPopup has a dedicated ::menu-button hit area. Using
       ::menu-indicator here only draws an overlay and leaves the icon centered
       under the arrow, which cropped list icons on Windows. */
    QToolButton[toolAction="true"][wideMenuButton="true"] {{
        min-width: 42px; max-width: 42px; padding: 0 18px 0 0;
    }}
    QToolButton[toolAction="true"][wideMenuButton="true"]::menu-button {{
        subcontrol-origin: padding; subcontrol-position: right center;
        width: 18px; margin: 2px 0; border: 0;
        border-left: 1px solid {control_border};
        border-top-right-radius: 4px; border-bottom-right-radius: 4px;
        background: {panel_alt};
    }}
    QToolButton[toolAction="true"][compactMenu="true"] {{
        padding: 0 12px 0 1px; text-align: left;
    }}
    QToolButton[toolAction="true"][compactMenu="true"]::menu-button {{
        subcontrol-origin: padding; subcontrol-position: right center;
        width: 12px; margin: 2px 0; border: 0;
        border-left: 1px solid {control_border};
        border-top-right-radius: 4px; border-bottom-right-radius: 4px;
        background: {panel_alt};
    }}
    QToolButton[toolAction="true"][compactMicroMenu="true"] {{
        min-width: 28px; max-width: 28px; min-height: 28px; max-height: 28px;
        padding: 0 10px 0 0; text-align: left;
    }}
    QToolButton[toolAction="true"][compactMicroMenu="true"]::menu-button {{
        subcontrol-origin: padding; subcontrol-position: right center;
        width: 10px; margin: 2px 0; border: 0;
        border-left: 1px solid {control_border};
        border-top-right-radius: 4px; border-bottom-right-radius: 4px;
        background: {panel_alt};
    }}
    QToolButton[toolAction="true"][wideMenuButton="true"]::menu-button:hover,
    QToolButton[toolAction="true"][compactMenu="true"]::menu-button:hover,
    QToolButton[toolAction="true"][compactMicroMenu="true"]::menu-button:hover {{
        background: {hover};
    }}
    QToolButton[toolAction="true"]::menu-arrow {{ image: none; width: 0; height: 0; }}
    /* InstantPopup compact controls still use the small corner indicator. */
    QToolButton[toolAction="true"]:checked,
    QToolButton[worldViewToggle="true"]:checked {{
        background: {selected_bg}; color: {text};
        border: 1px solid {selected_border};
    }}
    QToolButton[toolAction="true"]:checked:hover,
    QToolButton[worldViewToggle="true"]:checked:hover,
    QToolButton[toolAction="true"]:checked:pressed,
    QToolButton[worldViewToggle="true"]:checked:pressed {{
        background: {selected_hover}; color: {text};
        border: 1px solid {selected_border};
    }}
    QComboBox {{
        color: {text}; background: {field}; border: 1px solid {control_border};
        border-radius: 5px; padding: 2px 29px 2px 8px; min-height: 30px;
        selection-background-color: {selection_fill};
    }}
    QComboBox:hover {{ border-color: {control_border_hover}; }}
    QComboBox:focus {{ border: 1px solid {accent}; }}
    QComboBox::drop-down {{
        subcontrol-origin: padding; subcontrol-position: top right;
        width: 32px; border: none; border-left: 1px solid {control_border};
        border-top-right-radius: 4px; border-bottom-right-radius: 4px;
        background: {panel_alt};
    }}
    QComboBox::down-arrow {{
        image: none; width: 0; height: 0;
        border-left: 5px solid transparent; border-right: 5px solid transparent;
        border-top: 6px solid {text};
    }}
    QComboBox:disabled::down-arrow {{ border-top-color: {muted}; }}
    QCheckBox, QRadioButton {{ spacing: 7px; padding: 3px 1px; }}
    QCheckBox::indicator, QRadioButton::indicator {{
        width: 16px; height: 16px; border: 1px solid {border};
        background: {field};
    }}
    QCheckBox::indicator {{ border-radius: 4px; }}
    QRadioButton::indicator {{ border-radius: 8px; }}
    QCheckBox::indicator:checked, QRadioButton::indicator:checked {{
        background: {accent}; border-color: {accent};
    }}
    QCheckBox::indicator:hover, QRadioButton::indicator:hover {{ border-color: {accent}; }}
    /* Formatting dropdowns share the exact bordered control language of the
       custom font-size field: dark inset, crisp outline, separate arrow cell. */
    QComboBox#paragraphStyleCombo, QComboBox#fontFamilyCombo,
    QComboBox#paragraphAlignmentCombo {{
        color: {text}; background: {field};
        border: 1px solid {control_border}; border-radius: 5px;
        padding: 1px 38px 1px 8px;
        min-width: 152px; max-width: 152px; width: 152px;
        min-height: 32px; max-height: 32px; height: 32px;
        selection-background-color: {selected_bg};
    }}
    QComboBox#paragraphStyleCombo {{
        font-size: 8.5pt; padding: 1px 38px 1px 8px;
    }}
    QComboBox#paragraphStyleCombo:hover, QComboBox#fontFamilyCombo:hover,
    QComboBox#paragraphAlignmentCombo:hover {{ border-color: {control_border_hover}; }}
    QComboBox#paragraphStyleCombo:focus, QComboBox#fontFamilyCombo:focus,
    QComboBox#paragraphAlignmentCombo:focus {{ border: 1px solid {accent}; }}
    QComboBox#paragraphStyleCombo::drop-down, QComboBox#fontFamilyCombo::drop-down,
    QComboBox#paragraphAlignmentCombo::drop-down {{
        subcontrol-origin: padding; subcontrol-position: top right;
        width: 32px; border: none; border-left: 1px solid {control_border};
        border-top-right-radius: 4px; border-bottom-right-radius: 4px;
        background: {panel_alt};
    }}
    QComboBox#paragraphStyleCombo::drop-down:hover,
    QComboBox#fontFamilyCombo::drop-down:hover,
    QComboBox#paragraphAlignmentCombo::drop-down:hover {{
        background: {hover}; border-left-color: {accent};
    }}
    QComboBox#paragraphStyleCombo::drop-down:pressed,
    QComboBox#fontFamilyCombo::drop-down:pressed,
    QComboBox#paragraphAlignmentCombo::drop-down:pressed {{
        background: {selected_bg}; border-left-color: {accent};
    }}
    QComboBox#paragraphStyleCombo::down-arrow, QComboBox#fontFamilyCombo::down-arrow,
    QComboBox#paragraphAlignmentCombo::down-arrow {{
        /* ToolbarComboBox paints a full-size V chevron in the measured arrow cell. */
        image: none; width: 0; height: 0; border: none;
    }}
    QComboBox#paragraphStyleCombo QAbstractItemView, QComboBox#fontFamilyCombo QAbstractItemView,
    QComboBox#paragraphAlignmentCombo QAbstractItemView {{
        color: {text}; background: {panel}; border: 1px solid {control_border};
        selection-background-color: {selected_bg}; selection-color: {text};
        outline: none; padding: 4px;
    }}
    QSpinBox#fontSizeSpinBox, QSpinBox#fontSizePopupSpinBox {{
        color: {text}; background: {field}; border: 1px solid {border};
        border-radius: 5px; padding: 1px 20px 1px 6px;
        min-height: 24px; min-width: 76px; selection-background-color: {selection_fill};
    }}
    QSpinBox#fontSizeSpinBox:focus, QSpinBox#fontSizePopupSpinBox:focus {{
        border: 1px solid {accent};
    }}
    QFrame#fontSizeControl {{
        background: {field}; border: 1px solid {control_border}; border-radius: 5px;
    }}
    QFrame#fontSizeControl:focus-within {{ border: 1px solid {accent}; }}
    QLineEdit#fontSizeControlValue {{
        color: {text}; background: {field};
        border: 1px solid {control_border}; border-radius: 4px;
        padding: 1px 4px; min-width: 0; min-height: 23px;
        font-size: 10pt; selection-background-color: {selection_fill};
    }}
    QLineEdit#fontSizeControlValue:focus {{ border: 1px solid {accent}; }}
    QLabel#fontSizeUnitLabel {{
        color: {muted}; background: transparent; border: none;
        padding: 0; margin: 0; font-size: 8pt;
    }}
    QToolButton#fontSizeIncrease, QToolButton#fontSizeDecrease {{
        color: {text}; background: {panel_alt}; border: 1px solid {control_border};
        border-radius: 2px; padding: 0; margin: 0; min-width: 0; min-height: 0;
    }}
    QToolButton#fontSizeIncrease:hover, QToolButton#fontSizeDecrease:hover {{
        color: {text}; background: {hover}; border-color: {accent};
    }}
    QToolButton#fontSizeIncrease:pressed, QToolButton#fontSizeDecrease:pressed {{
        background: {accent}; color: white;
    }}
    QSpinBox#fontSizeSpinBox QLineEdit, QSpinBox#fontSizePopupSpinBox QLineEdit {{
        color: {text}; background: transparent; border: none;
        border-radius: 0; padding: 0; min-height: 0;
        selection-background-color: {selection_fill};
    }}
    QSpinBox#fontSizeSpinBox::up-button, QSpinBox#fontSizePopupSpinBox::up-button {{
        subcontrol-origin: border; subcontrol-position: top right;
        width: 17px; border-left: 1px solid {border};
        border-bottom: 1px solid {border}; border-top-right-radius: 4px;
        background: {panel_alt};
    }}
    QSpinBox#fontSizeSpinBox::down-button, QSpinBox#fontSizePopupSpinBox::down-button {{
        subcontrol-origin: border; subcontrol-position: bottom right;
        width: 17px; border-left: 1px solid {border};
        border-bottom-right-radius: 4px; background: {panel_alt};
    }}
    QSpinBox#fontSizeSpinBox::up-button:hover, QSpinBox#fontSizeSpinBox::down-button:hover,
    QSpinBox#fontSizePopupSpinBox::up-button:hover, QSpinBox#fontSizePopupSpinBox::down-button:hover {{
        background: {hover};
    }}
    QToolButton[toolAction="true"] {{
        color: {text}; background: {field}; border: 1px solid {control_border};
        border-radius: 5px; padding: 0; min-width: 32px; max-width: 32px;
        min-height: 32px; max-height: 32px;
    }}
    QToolButton#compactTool_paragraph_style, QToolButton#compactTool_font_family,
    QToolButton#compactTool_font_size, QToolButton#compactTool_alignment {{
        font-weight: 600; color: {text};
    }}
    QToolButton[toolAction="true"]:hover {{
        background: {hover}; border-color: {control_border_hover};
    }}
    QToolButton[toolAction="true"]:pressed {{
        background: {panel_alt}; border-color: {accent};
    }}
    QToolButton[toolAction="true"]:checked {{
        background: {selected_bg}; border: 1px solid {selected_border};
        color: {selected_text};
    }}
    QToolButton[toolAction="true"]:checked:hover,
    QPushButton:checked:hover, QToolButton:checked:hover {{
        background: {selected_hover}; border: 1px solid {selected_border};
        color: {selected_text};
    }}
    QToolButton[toolAction="true"]:checked:pressed,
    QPushButton:checked:pressed, QToolButton:checked:pressed {{
        background: {selected_bg}; border: 1px solid {selected_border};
        color: {selected_text};
    }}
    /* World header controls share one square geometry and one outline. */
    QToolButton#worldSearchButton, QToolButton[worldViewToggle="true"] {{
        color: {text}; background: {field}; border: 1px solid {control_border};
        border-radius: 5px; padding: 0; margin: 0;
        min-width: 28px; max-width: 28px; min-height: 28px; max-height: 28px;
    }}
    QToolButton#worldSearchButton:hover, QToolButton[worldViewToggle="true"]:hover {{
        background: {hover}; border-color: {control_border_hover};
    }}
    QToolButton#worldSearchButton:checked, QToolButton[worldViewToggle="true"]:checked {{
        background: {panel_alt}; color: {text};
        border: 1px solid {selected_border};
    }}
    QToolButton#worldSearchButton:checked:hover, QToolButton[worldViewToggle="true"]:checked:hover {{
        background: {hover}; border-color: {accent};
    }}
    QPushButton#worldAddObjectButton {{
        color: {text}; background: {field}; border: 1px solid {control_border};
        border-radius: 5px; padding: 0 8px; margin: 0;
        min-width: 84px; max-width: 84px; min-height: 28px; max-height: 28px;
    }}
    QPushButton#worldAddObjectButton:hover {{ background: {hover}; border-color: {control_border_hover}; }}
    QTreeWidget, QListWidget {{ background: {panel}; border: none; outline: none; }}
    QTreeWidget {{ show-decoration-selected: 0; }}
    QTreeWidget::branch {{ background: transparent; border: none; }}
    QTreeWidget::item, QListWidget::item {{ padding: 5px; border-radius: 4px; }}
    QTreeWidget::item:focus, QListWidget::item:focus {{ outline: none; border: none; }}
    /* PagesItemDelegate + DraggablePagesTree.drawRow paint one unified full-width row.
       Do not let the native per-cell selected frame draw around only the icon column. */
    QTreeWidget::item:selected, QTreeWidget::item:selected:!active {{
        background: transparent; color: {text}; border: none; border-radius: 0;
    }}
    QListWidget::item:selected {{
        background: {selected_bg}; color: {text}; border: 1px solid {selected_border};
        border-radius: 4px;
    }}
    QListWidget::item:selected:!active {{
        background: {panel_alt}; color: {text}; border-color: {border};
    }}
    QHeaderView::section {{ background: {panel_alt}; border: none; padding: 6px; }}
    QStatusBar {{ background: {panel}; border-top: 1px solid {border}; color: {muted}; }}
    QScrollBar:vertical {{ background: {panel_alt}; width: 10px; margin: 0; }}
    QScrollBar::handle:vertical {{ background: {border}; min-height: 24px; border-radius: 5px; }}
    QScrollBar:horizontal {{ background: {panel_alt}; height: 10px; margin: 0; }}
    QScrollBar::handle:horizontal {{ background: {border}; min-width: 24px; border-radius: 5px; }}
    QLabel#muted {{ color: {muted}; }}
    QFrame#separator {{ background: {border}; max-height: 1px; }}
    QDialog#studioDialog, QDialog#studioInputDialog, QDialog#studioMessageDialog,
    QDialog#studioFileDialog, QDialog#studioColorDialog, QDialog#studioTablePicker {{
        background: {panel}; color: {text}; border: 1px solid {border};
        border-radius: 9px;
    }}
    QWidget#studioDialogTitleBar {{
        background: {panel_alt}; border: none;
        border-bottom: 1px solid {border};
        border-top-left-radius: 8px; border-top-right-radius: 8px;
    }}
    QWidget#studioDialogContent {{
        background: {panel}; color: {text}; border: none;
        border-bottom-left-radius: 8px; border-bottom-right-radius: 8px;
    }}
    QDialog#studioFileDialog QFileDialog, QDialog#studioColorDialog QColorDialog {{
        background: {panel}; color: {text}; border: none;
    }}
    QLabel#studioDialogMessage {{ color: {text}; padding: 2px 0; }}
    QLabel#tablePickerHint {{ color: {muted}; padding: 2px 0; }}
    QLabel#tablePickerSize {{
        color: {accent}; background: {panel_alt}; border: 1px solid {border};
        border-radius: 6px; padding: 5px 12px; font-size: 13pt; font-weight: 700;
    }}
    QWidget#tablePickerMatrixHost {{ background: transparent; border: 0; }}
    QToolButton#tablePickerCell {{
        min-width: 23px; max-width: 23px; min-height: 23px; max-height: 23px;
        padding: 0; border: 1px solid {control_border}; border-radius: 3px;
        background: {field};
    }}
    QToolButton#tablePickerCell[previewed="true"] {{
        background: {selected_bg}; border: 1px solid {accent};
    }}
    QToolButton#tablePickerCell:hover {{
        background: {selected_hover}; border: 1px solid {accent};
    }}
    QLabel#studioMessageIcon_info, QLabel#studioMessageIcon_warning,
    QLabel#studioMessageIcon_critical, QLabel#studioMessageIcon_question {{
        border-radius: 17px; background: {panel_alt}; color: {accent};
        font-size: 15pt; font-weight: 700;
    }}
    QTextEdit#studioDialogTextEdit {{ min-height: 120px; }}
    QSpinBox#studioDialogSpinBox {{ min-height: 30px; }}
    /* Persistent Select/Move mode: neutral surface, yellow lower keyline.
       Do not reuse the transient dark pressed state. */
    QToolButton[toolAction="true"][modeAction="true"]:checked {{
        color: {text}; background: {panel_alt};
        border: 1px solid {selected_border};
    }}
    QToolButton[toolAction="true"][modeAction="true"]:checked:hover {{
        color: {text}; background: {hover}; border: 1px solid {accent};
    }}
    QToolButton[toolAction="true"][modeAction="true"]:checked:pressed {{
        color: {text}; background: {panel_alt}; border: 1px solid {accent};
    }}
    QLabel#studioDialogTitle {{ color: {text}; font-size: 11pt; font-weight: 650; }}
    QLabel#studioDialogLabel {{ color: {muted}; }}
    QToolButton#studioDialogClose {{
        background: transparent; border: 1px solid transparent; color: {muted};
        min-width: 26px; min-height: 26px; padding: 0; font-size: 15pt;
    }}
    QToolButton#studioDialogClose:hover {{ background: {hover}; border-color: {border}; color: {text}; }}
    QLineEdit#studioDialogInput {{ min-height: 28px; padding: 5px 8px; }}
    QPushButton#studioDialogAccept {{ background: {accent}; color: #FFFFFF; border-color: {accent}; }}
    QPushButton#studioDialogAccept:hover {{ background: {accent}; border-color: {accent}; }}
    QPushButton#studioDialogCancel {{ background: {panel_alt}; }}
    """


def _repolish_application_widgets(app: QApplication) -> None:
    """Re-evaluate every existing widget after the global theme stylesheet changes.

    Qt wraps the active style with QStyleSheetStyle while an application-wide
    stylesheet is installed. Replacing that stylesheet in place can leave
    already-created widgets with stale style state on some platform/style
    combinations. The theme switch clears the old sheet first and this final
    pass forces every live widget to pick up the replacement immediately.
    """
    for widget in app.allWidgets():
        try:
            style = widget.style()
            style.unpolish(widget)
            style.polish(widget)
            widget.update()
        except RuntimeError:
            # A widget can be deleted by a signal while Qt enumerates widgets.
            continue


_HEX_COLOR_RE = re.compile(r"#[0-9A-Fa-f]{6}\b")
_RGB_COLOR_RE = re.compile(r"rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})")


def _looks_pink(color: QColor) -> bool:
    """Detect pink/red tint, including low-saturation pastel pinks."""
    if not color.isValid():
        return False
    hue, saturation, _value, _alpha = color.getHsv()
    if hue < 0 or saturation < 10:
        return False
    hue_fraction = hue / 359.0
    return hue_fraction >= 0.88 or hue_fraction <= 0.035


def _pink_colors_in_text(value: str) -> list[str]:
    found: list[str] = []
    for token in _HEX_COLOR_RE.findall(value or ""):
        if _looks_pink(QColor(token)):
            found.append(token.upper())
    for red, green, blue in _RGB_COLOR_RE.findall(value or ""):
        color = QColor(int(red), int(green), int(blue))
        if _looks_pink(color):
            found.append(color.name().upper())
    return found


def _write_theme_diagnostic(app: QApplication, dark: bool, saved_accent: str, effective_accent: str) -> None:
    """Write a local report of any pink colors that remain in live Qt UI state.

    This is deliberately diagnostic only: it never changes project data or
    user preferences. The report makes the next Windows-only reproduction
    actionable instead of guessing at which widget retained a tint.
    """
    try:
        base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
        if not base:
            return
        folder = Path(base)
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / "theme_diagnostics.txt"
        if target.exists() and target.stat().st_size > 1_500_000:
            target.unlink()

        style = app.style()
        lines = [
            "=" * 72,
            f"timestamp={datetime.now().astimezone().isoformat(timespec='seconds')}",
            f"dark_theme={bool(dark)}",
            f"saved_accent={saved_accent} (preference only; may be pink by user choice)",
            f"effective_accent={effective_accent}",
            f"style={style.objectName() if style else 'unknown'} / {type(style).__name__ if style else 'unknown'}",
        ]
        roles = [
            QPalette.ColorRole.Window,
            QPalette.ColorRole.Base,
            QPalette.ColorRole.Button,
            QPalette.ColorRole.Highlight,
            QPalette.ColorRole.LinkVisited,
        ]
        accent_role = getattr(QPalette.ColorRole, "Accent", None)
        if accent_role is not None:
            roles.append(accent_role)
        palette = app.palette()
        for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive, QPalette.ColorGroup.Disabled):
            for role in roles:
                color = palette.color(group, role)
                lines.append(f"app_palette[{group.name}].{role.name}={color.name().upper()}")

        candidates: list[str] = []
        app_sheet = app.styleSheet()
        for color in _pink_colors_in_text(app_sheet):
            candidates.append(f"application QSS: {color}")

        for widget in app.allWidgets():
            object_name = widget.objectName() or "<unnamed>"
            identity = f"{type(widget).__name__}#{object_name}"
            local_sheet = widget.styleSheet()
            for color in _pink_colors_in_text(local_sheet):
                candidates.append(f"local QSS {identity}: {color}")
            widget_palette = widget.palette()
            for role in roles:
                color = widget_palette.color(role)
                if _looks_pink(color):
                    candidates.append(f"widget palette {identity}.{role.name}: {color.name().upper()}")

            if isinstance(widget, QGraphicsView) and widget.scene() is not None:
                for item in widget.scene().items():
                    item_type = type(item).__name__
                    raw_color = getattr(item, "color", None)
                    if raw_color is not None:
                        item_color = raw_color if isinstance(raw_color, QColor) else QColor(str(raw_color))
                        if _looks_pink(item_color):
                            candidates.append(f"graphics item {item_type}.color: {item_color.name().upper()}")
                    for accessor_name in ("brush", "pen"):
                        accessor = getattr(item, accessor_name, None)
                        if not callable(accessor):
                            continue
                        try:
                            paint_object = accessor()
                            item_color = paint_object.color() if hasattr(paint_object, "color") else QColor()
                            if _looks_pink(item_color):
                                candidates.append(
                                    f"graphics item {item_type}.{accessor_name}: {item_color.name().upper()}"
                                )
                        except (RuntimeError, TypeError):
                            continue

        lines.append("pink_ui_candidates:")
        if candidates:
            lines.extend(f"  - {candidate}" for candidate in candidates[:100])
            if len(candidates) > 100:
                lines.append(f"  ... {len(candidates) - 100} more")
        else:
            lines.append("  none detected in app QSS, widget-local QSS, widget palettes, or visible graphics-item colors")

        with target.open("a", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    except Exception:
        # Theme application must never fail because diagnostics cannot be written.
        return


def apply_theme(app: QApplication, accent: str, dark: bool = False) -> None:
    saved_color = QColor(accent)
    if not saved_color.isValid():
        saved_color = QColor(DEFAULT_ACCENT)
    saved_accent = saved_color.name()
    is_dark = bool(dark)
    effective_accent = saved_accent if is_dark else LIGHT_THEME_ACCENT

    # Keep the stored preference distinct from the active UI colour. In light
    # mode even the legacy/public property is neutral: no painter, local QSS,
    # or future widget can accidentally pick up the saved pink Windows accent.
    app.setProperty("writerWorldSavedAccent", saved_accent)
    app.setProperty("writerWorldAccent", effective_accent)
    app.setProperty("writerWorldEffectiveAccent", effective_accent)
    app.setProperty("writerWorldDarkTheme", is_dark)
    app.setProperty("writerWorldControlBorder", "#687482" if is_dark else "#858585")
    app.setProperty("writerWorldControlBorderHover", "#AAB5C1" if is_dark else "#686868")

    # First remove the previous application stylesheet. Qt documents that
    # replacing an application stylesheet at runtime may not revert every old
    # style rule consistently. Removing the old QStyleSheetStyle wrapper before
    # applying the new palette and stylesheet prevents stale theme fragments.
    app.setStyleSheet("")

    # Fusion follows the palette we provide rather than importing Windows
    # accent/selection colours through a native themed control renderer.
    current_style = app.style()
    style_name = current_style.objectName().lower() if current_style is not None else ""
    if style_name != "fusion":
        app.setStyle("Fusion")

    if is_dark:
        bg = QColor("#202328")
        panel = QColor("#292D33")
        panel_alt = QColor("#30353D")
        field = QColor("#24282E")
        text = QColor("#E7E9ED")
        muted = QColor("#A2A9B3")
        border = QColor("#3D434C")
        selection = QColor(effective_accent)
        palette_accent = QColor(effective_accent)
        link_color = QColor(effective_accent).lighter(130)
        visited_link_color = QColor("#91A7BC")
        highlighted_text = QColor("#FFFFFF") if saved_color.lightness() < 165 else QColor("#252525")
    else:
        bg = QColor("#E8E8E8")
        panel = QColor("#F5F5F5")
        panel_alt = QColor("#ECECEC")
        field = QColor("#F5F5F5")
        text = QColor("#252525")
        muted = QColor("#666666")
        border = QColor("#C8C8C8")
        selection = QColor("#D1D6DB")
        palette_accent = QColor(LIGHT_THEME_ACCENT)
        link_color = QColor("#3975B7")
        visited_link_color = QColor("#526A83")
        highlighted_text = QColor("#252525")

    app.setProperty("writerWorldPaletteAccent", palette_accent.name())

    # Construct a fresh palette and explicitly set every meaningful role for
    # Active, Inactive and Disabled groups; do not inherit Windows' tinted roles.
    palette = QPalette()
    common_roles = (
        (QPalette.ColorRole.Window, bg),
        (QPalette.ColorRole.WindowText, text),
        (QPalette.ColorRole.Base, field),
        (QPalette.ColorRole.AlternateBase, panel_alt),
        (QPalette.ColorRole.ToolTipBase, panel),
        (QPalette.ColorRole.ToolTipText, text),
        (QPalette.ColorRole.Text, text),
        (QPalette.ColorRole.Button, panel),
        (QPalette.ColorRole.ButtonText, text),
        (QPalette.ColorRole.BrightText, QColor("#FFFFFF")),
        (QPalette.ColorRole.Light, panel),
        (QPalette.ColorRole.Midlight, panel_alt),
        (QPalette.ColorRole.Mid, muted),
        (QPalette.ColorRole.Dark, border),
        (QPalette.ColorRole.Shadow, border),
        (QPalette.ColorRole.Highlight, selection),
        (QPalette.ColorRole.HighlightedText, highlighted_text),
        (QPalette.ColorRole.Link, link_color),
        (QPalette.ColorRole.LinkVisited, visited_link_color),
        (QPalette.ColorRole.PlaceholderText, muted),
    )
    accent_role = getattr(QPalette.ColorRole, "Accent", None)
    if accent_role is not None:
        common_roles = common_roles + ((accent_role, palette_accent),)

    groups = (
        QPalette.ColorGroup.Active,
        QPalette.ColorGroup.Inactive,
        QPalette.ColorGroup.Disabled,
    )
    for group in groups:
        for role, value in common_roles:
            palette.setColor(group, role, value)

    for role in (
        QPalette.ColorRole.WindowText,
        QPalette.ColorRole.Text,
        QPalette.ColorRole.ButtonText,
        QPalette.ColorRole.PlaceholderText,
    ):
        palette.setColor(QPalette.ColorGroup.Disabled, role, muted)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Base, panel_alt)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Button, panel_alt)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.HighlightedText, muted)

    app.setPalette(palette)
    app.setStyleSheet(make_stylesheet(effective_accent, is_dark))

    # QComboBox popups are separate native windows on Windows. Set both the
    # popup and its viewport palette explicitly, then refresh their item views.
    if is_dark:
        popup_bg = QColor("#292D33")
        popup_text = QColor("#E7E9ED")
        popup_highlight = QColor("#3B4652")
    else:
        popup_bg = QColor("#F5F5F5")
        popup_text = QColor("#292929")
        popup_highlight = QColor("#E2E2E2")
    for combo in app.allWidgets():
        if not isinstance(combo, QComboBox):
            continue
        popup = combo.view()
        popup_palette = popup.palette()
        for group in groups:
            popup_palette.setColor(group, QPalette.ColorRole.Window, popup_bg)
            popup_palette.setColor(group, QPalette.ColorRole.Base, popup_bg)
            popup_palette.setColor(group, QPalette.ColorRole.Button, popup_bg)
            popup_palette.setColor(group, QPalette.ColorRole.Text, popup_text)
            popup_palette.setColor(group, QPalette.ColorRole.WindowText, popup_text)
            popup_palette.setColor(group, QPalette.ColorRole.ButtonText, popup_text)
            popup_palette.setColor(group, QPalette.ColorRole.Highlight, popup_highlight)
            popup_palette.setColor(group, QPalette.ColorRole.HighlightedText, popup_text)
            if accent_role is not None:
                popup_palette.setColor(group, accent_role, palette_accent)
        popup.setPalette(popup_palette)
        popup.viewport().setPalette(popup_palette)
        popup.setAutoFillBackground(True)
        popup.viewport().setAutoFillBackground(True)

    _repolish_application_widgets(app)
    _write_theme_diagnostic(app, is_dark, saved_accent, effective_accent)
