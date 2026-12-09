@echo off
setlocal
cd /d "%~dp0"
set "MODE=--apply"
if /i "%~1"=="--check" set "MODE=--check"
if not "%~1"=="" if /i not "%~1"=="--check" if /i not "%~1"=="--apply" goto fail
if not exist ".venv\Scripts\python.exe" goto fail
".venv\Scripts\python.exe" "_update\rtde_recovery\install.py" %MODE%
if errorlevel 1 goto fail
echo Candidate update only. No commit/push. Review test report.
pause
exit /b 0
:fail
echo BLOCKED. No forced reset. Read error above.
pause
exit /b 1
