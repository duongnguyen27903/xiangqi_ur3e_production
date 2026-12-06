@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" "_update\calibration_stage2\install.py"
) else (
    py -3.12 "_update\calibration_stage2\install.py"
)
if errorlevel 1 (
    echo UPDATE FAILED. Do not launch the candidate until the problem is resolved.
    pause
    exit /b 1
)
echo SUCCESS. Run run_all.bat or start_calibration.bat separately.
pause
