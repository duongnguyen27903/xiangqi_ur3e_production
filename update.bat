@echo off
setlocal
cd /d "%~dp0"
set "MODE=%~1"
if not defined MODE set "MODE=--apply"
where py >nul 2>nul
if errorlevel 1 (
    python "%~dp0_update\apply.py" %MODE%
) else (
    py -3 "%~dp0_update\apply.py" %MODE%
)
set "RC=%errorlevel%"
if not "%RC%"=="0" (
    echo Update failed. Exit code: %RC%
    pause
) else (
    if "%~1"=="" pause
)
exit /b %RC%
