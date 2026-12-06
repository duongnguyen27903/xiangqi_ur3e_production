@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run setup_once.bat once first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m ui.workbench
pause
