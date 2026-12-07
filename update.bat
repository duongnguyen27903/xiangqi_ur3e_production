@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" _update\d435i_auto.py %*
) else (
  py -3 _update\d435i_auto.py %*
)
exit /b %errorlevel%
