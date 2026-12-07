@echo off
setlocal
cd /d "%~dp0"
set "mode=%~1"
if "%mode%"=="" set "mode=check"
if "%mode%"=="--check" set "mode=check"
if "%mode%"=="--apply" set "mode=apply"
if "%mode%"=="--rollback" set "mode=rollback"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" _update\retire_calibration_ids.py %mode%
) else (
  py -3 _update\retire_calibration_ids.py %mode%
)
exit /b %errorlevel%
