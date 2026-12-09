@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" daily_notice_gui.py
) else (
    python daily_notice_gui.py
)
if errorlevel 1 pause
