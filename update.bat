@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
if "%~1"=="" (
  set "MODE=--check"
) else (
  set "MODE=%~1"
)
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" "_update\apply.py" %MODE%
) else (
  python "_update\apply.py" %MODE%
)
exit /b %errorlevel%
