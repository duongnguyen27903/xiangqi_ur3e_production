@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run setup_once.bat once first.
  pause
  exit /b 1
)
if /i "%~1"=="--headless" (
  ".venv\Scripts\python.exe" -m system.runtime
) else (
  ".venv\Scripts\python.exe" -m system.runtime --ui
)
pause
