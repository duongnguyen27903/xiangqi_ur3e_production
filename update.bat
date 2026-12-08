@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
echo CAPTURE WAYPOINT HF01 - base c79ee2b50634
set "MODE=--apply"
if /i "%~1"=="--check" set "MODE=--check"
if /i "%~1"=="--rollback" set "MODE=--rollback"
if not "%~1"=="" if /i not "%~1"=="--check" if /i not "%~1"=="--rollback" goto failed
set "SCRIPT=%~dp0_update\capture_waypoint_hf01\apply.py"
if not exist "%SCRIPT%" goto failed
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" "%SCRIPT%" --repo . %MODE%
) else (
  where py >nul 2>nul
  if not errorlevel 1 (
    py -3 "%SCRIPT%" --repo . %MODE%
  ) else (
    python "%SCRIPT%" --repo . %MODE%
  )
)
if errorlevel 1 goto failed
echo Completed. No commit or push.
pause
exit /b 0
:failed
echo BLOCKED: update refused or failed. Do not reset Git.
pause
exit /b 1
