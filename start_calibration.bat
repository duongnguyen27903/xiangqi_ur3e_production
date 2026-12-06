@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
if not exist ".venv\Scripts\python.exe" (
    echo Missing .venv. Use the existing setup_once.bat first.
    pause
    exit /b 1
)
echo Calibration only. Close runtime and other robot/gripper clients first.
echo Open http://127.0.0.1:7861 when the tool is ready.
".venv\Scripts\python.exe" -m tools.calibration.app
if errorlevel 1 pause
