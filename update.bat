@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" "_update\apply.py" %*
) else (
  python "_update\apply.py" %*
)
set "RC=%ERRORLEVEL%"
exit /b %RC%
