@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "MODE=--apply"
if /i "%~1"=="--check" set "MODE=--check"
if /i "%~1"=="--rollback" set "MODE=--rollback"
if not "%~1"=="" if /i not "%~1"=="--check" if /i not "%~1"=="--apply" if /i not "%~1"=="--rollback" goto fail
if not exist ".venv\Scripts\python.exe" goto fail
".venv\Scripts\python.exe" "_update\calibration_max_b1c0555\install.py" %MODE%
if errorlevel 1 goto fail
pause
exit /b 0
:fail
echo BLOCKED. No forced reset. Read error above.
pause
exit /b 1
