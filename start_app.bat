@echo off
rem Double-click this file to open Plotwise in your browser.
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" goto install
echo First start: setting things up. This takes a few minutes.
py -3 -m venv .venv 2>nul || python -m venv .venv
if not exist ".venv\Scripts\python.exe" (
    echo.
    echo Python was not found. Install it from https://www.python.org/downloads/
    echo and tick "Add python.exe to PATH", then try again.
    pause
    exit /b 1
)

:install
".venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
    echo.
    echo The setup did not finish. Check your internet connection and try again.
    pause
    exit /b 1
)

echo Opening Plotwise in your browser. Close this window to stop it.
".venv\Scripts\python.exe" -m streamlit run app.py --server.address localhost
pause
