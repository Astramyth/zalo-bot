@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "BOT_PYTHON=python"
if exist ".venv\Scripts\python.exe" set "BOT_PYTHON=.venv\Scripts\python.exe"
"%BOT_PYTHON%" -m zalo_bot.web --origin https://annhome-noti.astramyth.us
pause
