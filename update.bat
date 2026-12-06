@echo off
cd /d "%~dp0"
set "ACTION=%~1"
if "%ACTION%"=="" set "ACTION=--check"
where py >nul 2>&1
if errorlevel 1 (
  python _update\install_monitor_cleanup.py %ACTION%
) else (
  py -3 _update\install_monitor_cleanup.py %ACTION%
)
exit /b %errorlevel%
