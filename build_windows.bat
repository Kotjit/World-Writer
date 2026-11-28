@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Build Writer World 0.3.33 + Claude icons

if not exist ".venv\Scripts\python.exe" (
    set "PY_CMD="
    where py >nul 2>nul
    if not errorlevel 1 (
        py -3.12 -c "import struct,sys; raise SystemExit(0 if (3,11) <= sys.version_info[:2] <= (3,13) and struct.calcsize('P') == 8 else 1)" >nul 2>nul && set "PY_CMD=py -3.12"
        if not defined PY_CMD py -3.13 -c "import struct,sys; raise SystemExit(0 if (3,11) <= sys.version_info[:2] <= (3,13) and struct.calcsize('P') == 8 else 1)" >nul 2>nul && set "PY_CMD=py -3.13"
        if not defined PY_CMD py -3.11 -c "import struct,sys; raise SystemExit(0 if (3,11) <= sys.version_info[:2] <= (3,13) and struct.calcsize('P') == 8 else 1)" >nul 2>nul && set "PY_CMD=py -3.11"
    )
    if not defined PY_CMD (
        where python >nul 2>nul
        if not errorlevel 1 (
            python -c "import struct,sys; raise SystemExit(0 if (3,11) <= sys.version_info[:2] <= (3,13) and struct.calcsize('P') == 8 else 1)" >nul 2>nul && set "PY_CMD=python"
        )
    )
    if not defined PY_CMD goto python_missing
    %PY_CMD% -m venv .venv
    if errorlevel 1 goto build_error
)

set "VENV_PY=%CD%\.venv\Scripts\python.exe"
"%VENV_PY%" -m pip install --disable-pip-version-check --upgrade pip
if errorlevel 1 goto build_error
"%VENV_PY%" -m pip install --disable-pip-version-check -r requirements.txt pyinstaller
if errorlevel 1 goto build_error
"%VENV_PY%" -m PyInstaller --noconfirm --clean --windowed --name WriterWorld --collect-all PySide6 --add-data "writer_world\assets\icons;writer_world\assets\icons" run.py
if errorlevel 1 goto build_error

echo.
echo Build complete: dist\WriterWorld\WriterWorld.exe
echo Copy the whole dist\WriterWorld folder to another Windows computer.
pause
exit /b 0

:python_missing
echo.
echo Python 3.11, 3.12, or 3.13 (64-bit) was not found.
echo Download Python for Windows from:
echo https://www.python.org/downloads/windows/
echo IMPORTANT: During installation, enable "Add python.exe to PATH".
start "" "https://www.python.org/downloads/windows/"
pause
exit /b 1

:build_error
echo.
echo Build failed. Check the error details above and your internet connection.
pause
exit /b 1
