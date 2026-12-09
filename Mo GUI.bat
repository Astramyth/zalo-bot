@echo off
cd /d "%~dp0"
python daily_notice_gui.py
if errorlevel 1 pause
