@echo off
setlocal
cd /d "%~dp0"
set "MODE=--apply"
if /i "%~1"=="--check" set "MODE=--check"
if /i "%~1"=="--rollback" set "MODE=--rollback"
if not "%~1"=="" if /i not "%~1"=="--check" if /i not "%~1"=="--apply" if /i not "%~1"=="--rollback" goto fail
if not exist ".venv\Scripts\python.exe" goto fail
".venv\Scripts\python.exe" "_update\vision_budget_5048546\install.py" %MODE%
if errorlevel 1 goto fail
echo stable_code candidate 5048546 only. No commit/push. Read staging TEST_RESULT.txt.
pause
exit /b 0
:fail
echo BLOCKED. No forced reset. Read error above.
pause
exit /b 1
