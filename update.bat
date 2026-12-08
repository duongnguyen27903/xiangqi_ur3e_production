@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "MODE=--apply"
if /i "%~1"=="--check" set "MODE=--check"
if not "%~1"=="" if /i not "%~1"=="--check" if /i not "%~1"=="--apply" goto fail
if not exist ".venv\Scripts\python.exe" goto fail
".venv\Scripts\python.exe" "_update\rtde_probe_v2\install.py" %MODE%
if errorlevel 1 goto fail
echo Diagnostic only. No production code change. No commit or push.
pause
exit /b 0
:fail
echo BLOCKED. No reset or automatic checkout. Review message above.
pause
exit /b 1
