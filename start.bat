@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m clarify_panel %*
) else (
    python -m clarify_panel %*
)
if errorlevel 1 pause
