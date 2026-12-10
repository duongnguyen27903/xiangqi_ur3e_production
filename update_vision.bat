@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
if not exist ".venv\Scripts\python.exe" (
    echo Missing project .venv. Extract these files into the repository root.
    exit /b 1
)
".venv\Scripts\python.exe" update_vision.py %*
exit /b %errorlevel%
