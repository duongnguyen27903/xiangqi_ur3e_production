@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
if "%~1"=="" (
  echo Close all runtime, calibration and other device clients first.
  echo Use update.bat --check or update.bat --apply explicitly.
  exit /b 1
)
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" "_update\component_folders\install.py" %*
) else (
  py -3.12 "_update\component_folders\install.py" %*
)
exit /b %errorlevel%
