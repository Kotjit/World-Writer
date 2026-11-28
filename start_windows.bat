@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Writer World 0.3.32

if not exist "run.py" goto files_missing
if not exist "requirements.txt" goto files_missing

rem This project is configured to use the installed Python 3.12 launcher.
py -3.12 --version >nul 2>&1
if errorlevel 1 goto python_missing

if not exist ".venv\Scripts\python.exe" (
    echo Creating Python 3.12 virtual environment...
    py -3.12 -m venv ".venv"
    if errorlevel 1 goto venv_error
)

set "VENV_PY=%CD%\.venv\Scripts\python.exe"
if not exist "%VENV_PY%" goto venv_error

"%VENV_PY%" -m pip --version >nul 2>&1
if errorlevel 1 (
    echo Preparing pip...
    "%VENV_PY%" -m ensurepip --upgrade
    if errorlevel 1 goto pip_error
)

echo.
echo Installing required packages...
"%VENV_PY%" -m pip install --disable-pip-version-check -r "requirements.txt"
if errorlevel 1 goto install_error

echo.
echo Starting Writer World...
"%VENV_PY%" "run.py"
set "APP_EXIT=%ERRORLEVEL%"
if not "%APP_EXIT%"=="0" goto app_error
exit /b 0

:files_missing
echo ERROR: run.py or requirements.txt was not found.
echo Extract the complete Writer World archive and keep this file beside run.py.
pause
exit /b 1

:python_missing
echo ERROR: Python 3.12 was not found by the Python Launcher.
echo Your earlier test should have returned Python 3.12.0 for: py -3.12 --version
echo Open Command Prompt and run that command again.
pause
exit /b 1

:venv_error
echo ERROR: Could not create the virtual environment.
echo Check that Python 3.12 is installed and that this folder is writable.
pause
exit /b 1

:pip_error
echo ERROR: Could not prepare pip in the virtual environment.
pause
exit /b 1

:install_error
echo ERROR: Could not install the required packages.
echo Check your internet connection, then run this file again.
pause
exit /b 1

:app_error
echo.
echo Writer World closed with an error. Copy the error details above.
pause
exit /b %APP_EXIT%
