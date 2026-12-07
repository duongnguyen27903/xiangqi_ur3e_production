@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" _update\independent_vision.py %*
) else (
  py -3 _update\independent_vision.py %*
)
exit /b %errorlevel%
