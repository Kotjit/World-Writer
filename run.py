from __future__ import annotations

import sys
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QDialog

from writer_world.main_window import WriterWorldWindow
from writer_world.theme import PRESET_ACCENTS, apply_theme
from writer_world.ui.first_run import FirstRunDialog


def main() -> int:
    # Keep Qt's platform-native dialogs enabled. On Windows this lets QFileDialog
    # use the Explorer-backed picker instead of the in-app Qt file browser.
    # Pick a deterministic palette-driven style before QApplication creates
    # its platform theme palette (Windows personalization may otherwise supply
    # an accent tint to native controls).
    QApplication.setStyle("Fusion")
    app = QApplication(sys.argv)
    app.setApplicationName("Writer World")
    app.setApplicationDisplayName("Writer World")
    app.setOrganizationName("Writer World")
    app.setApplicationVersion("0.3.34")

    # Move existing preferences to the Writer World namespace once.
    # The legacy namespace is read only for migration; new settings are
    # written exclusively under WriterWorld/WriterWorld.
    settings = QSettings("WriterWorld", "WriterWorld")
    legacy_settings = QSettings("StoryStudio", "StoryStudio")
    if legacy_settings.allKeys():
        for key in legacy_settings.allKeys():
            if not settings.contains(key):
                settings.setValue(key, legacy_settings.value(key))
        settings.sync()
    initial_accent = str(settings.value("appearance/accent", PRESET_ACCENTS["Жёлтый"]))
    initial_dark = settings.value("appearance/dark", False, type=bool)
    apply_theme(app, initial_accent, initial_dark)
    if not settings.value("setup/complete", False, type=bool):
        dialog = FirstRunDialog()
        result = dialog.exec()
        if result == QDialog.DialogCode.Accepted:
            accent, dark = dialog.values()
        else:
            accent, dark = PRESET_ACCENTS["Жёлтый"], False
        settings.setValue("appearance/accent", accent)
        settings.setValue("appearance/dark", dark)
        settings.setValue("setup/complete", True)

    accent = str(settings.value("appearance/accent", PRESET_ACCENTS["Жёлтый"]))
    dark = settings.value("appearance/dark", False, type=bool)
    apply_theme(app, accent, dark)

    window = WriterWorldWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
